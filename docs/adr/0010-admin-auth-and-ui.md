# ADR-0010: Admin/mentor authentication and Jinja + HTMX UI

- Status: Accepted (implementation details Proposed)
- Date: 2026-12-17
- Source: build spec HTTP API, security checklist; `AGENTS.md` stack and security tests.

## Context

Admins upload documents, approve broadcasts, retry dead jobs and view traces; mentors
see assigned students only. The admin UI is server-rendered Jinja + HTMX. The spec
lists login/refresh/logout and requires argon2 passwords, short access tokens, refresh
rotation, CSRF, and refresh-token reuse revoking the session family, but the data model
and cookie mechanics were missing.

## Decision

- No self-signup. Admins/mentors are provisioned by a CLI/bootstrap command with an
  invite or initial admin env/secret; roles are `admin` and `mentor`, bound to a cohort
  (mentors additionally bound to assigned students via `mentor_assignments`).
- Passwords hashed with argon2id. Login rate-limited. Access token short-lived
  (15 min), refresh token rotating (30 days idle expiry), both in `HttpOnly`, `Secure`,
  `SameSite=Lax` cookies in production; CSRF token double-submit/header for all
  state-changing requests; `SameSite` plus origin check as defence in depth.
- Refresh tokens are stored hashed in `refresh_tokens` with `family_id`, `replaced_by`,
  `revoked_at`. Refresh rotates: old token marked used/revoked, new token in same
  family. Presenting an already-used/revoked token revokes the entire family and
  forces re-login. Logout revokes family.
- RBAC enforced server-side in dependencies and repositories via `Scope`; template
  hiding is never the only check. Every admin view of a trace writes an audit row.
- All POSTs are CSRF-protected; uploads check type, magic bytes, size and private
  storage path; templates autoescape; no raw markdown/HTML from documents rendered
  unescaped.

## Consequences

- Tests cover login/refresh rotation/reuse-revokes-family, CSRF, role and
  cross-cohort access, and trace-view audit.
- Cookie approach avoids storing access tokens in JS; HTMX requests include CSRF header
  via a meta tag/base config.
- Bootstrap admin credentials live only in env/secret store and must be rotated after
  first login.

## Alternatives rejected

- SPA with localStorage JWTs: XSS token theft risk and adds a JS build chain.
- Session cookie without rotation: doesn't satisfy spec's refresh reuse test.
- Relying on Telegram identity for admins: spec requires separate admin auth.
