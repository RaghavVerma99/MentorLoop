"""initial core tables

Revision ID: 0001_initial_core
Revises: 
Create Date: 2026-12-20
"""

from __future__ import annotations

from alembic import op

revision = "0001_initial_core"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.execute(
        """
        CREATE TABLE users (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          telegram_id bigint UNIQUE,
          role text NOT NULL DEFAULT 'student' CHECK (role IN ('student','mentor','admin')),
          cohort_id bigint NULL,
          timezone text NOT NULL DEFAULT 'Asia/Kolkata',
          quiet_from time NOT NULL DEFAULT '22:00',
          quiet_to time NOT NULL DEFAULT '08:00',
          nudges_paused boolean NOT NULL DEFAULT false,
          status text NOT NULL DEFAULT 'pending_consent'
            CHECK (status IN ('pending_consent','active','inactive','deleting','deleted')),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )

    op.execute(
        """
        CREATE TABLE consents (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          user_id bigint NOT NULL REFERENCES users(id),
          cohort_id bigint NULL,
          purpose text NOT NULL CHECK (purpose IN ('core_service','mentor_insights')),
          notice_version text NOT NULL,
          granted_at timestamptz NOT NULL DEFAULT now(),
          withdrawn_at timestamptz NULL,
          created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX consents_active_purpose
        ON consents (user_id, purpose)
        WHERE withdrawn_at IS NULL
        """
    )

    op.execute(
        """
        CREATE TABLE telegram_updates (
          update_id bigint PRIMARY KEY,
          user_id bigint NULL REFERENCES users(id),
          telegram_id bigint NULL,
          kind text NOT NULL,
          received_at timestamptz NOT NULL DEFAULT now(),
          expires_at timestamptz NOT NULL DEFAULT now() + interval '48 hours'
        )
        """
    )

    op.execute(
        """
        CREATE TABLE messages (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          user_id bigint NOT NULL REFERENCES users(id),
          cohort_id bigint NULL,
          direction text NOT NULL CHECK (direction IN ('inbound','outbound')),
          kind text NOT NULL,
          text text NULL,
          telegram_update_id bigint UNIQUE NULL,
          telegram_message_id bigint NULL,
          trace_id bigint NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          expires_at timestamptz NOT NULL DEFAULT now() + interval '90 days'
        )
        """
    )
    op.execute("CREATE INDEX messages_user_created ON messages (user_id, created_at DESC)")

    op.execute(
        """
        CREATE TABLE pending_actions (
          id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          user_id bigint NOT NULL REFERENCES users(id),
          cohort_id bigint NULL,
          tool text NOT NULL,
          args jsonb NOT NULL,
          expires_at timestamptz NOT NULL,
          consumed_at timestamptz NULL,
          created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX pending_actions_user_expires ON pending_actions (user_id, expires_at)")

    op.execute(
        """
        CREATE TABLE jobs (
          id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          type            text NOT NULL,
          payload         jsonb NOT NULL,
          partition_key   text,
          priority        smallint NOT NULL DEFAULT 5,
          state           text NOT NULL DEFAULT 'ready'
                          CHECK (state IN ('ready','leased','succeeded','dead')),
          run_at          timestamptz NOT NULL DEFAULT now(),
          attempts        smallint NOT NULL DEFAULT 0,
          lease_until     timestamptz,
          lease_token     uuid,
          idempotency_key text NOT NULL UNIQUE,
          last_error      text
        )
        """
    )
    op.execute("CREATE INDEX jobs_ready ON jobs (priority, run_at) WHERE state = 'ready'")
    op.execute(
        """
        CREATE INDEX jobs_partition ON jobs (partition_key, id)
        WHERE state IN ('ready','leased')
        """
    )
    op.execute("CREATE INDEX jobs_lease ON jobs (lease_until) WHERE state = 'leased'")

    op.execute(
        """
        CREATE TABLE outbox (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          user_id bigint NULL REFERENCES users(id),
          cohort_id bigint NULL,
          chat_id bigint NOT NULL,
          kind text NOT NULL,
          body text NOT NULL,
          parse_mode text NOT NULL DEFAULT 'plain' CHECK (parse_mode IN ('plain','HTML')),
          state text NOT NULL DEFAULT 'pending'
            CHECK (state IN ('pending','sending','sent','failed','unknown')),
          idempotency_key text NOT NULL UNIQUE,
          attempts smallint NOT NULL DEFAULT 0,
          next_attempt_at timestamptz NOT NULL DEFAULT now(),
          lease_token uuid NULL,
          lease_until timestamptz NULL,
          telegram_message_id bigint NULL,
          last_error text NULL,
          failed_reason text NULL,
          unknown_retried_at timestamptz NULL,
          context jsonb NOT NULL DEFAULT '{}',
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          sent_at timestamptz NULL
        )
        """
    )
    op.execute(
        """
        CREATE INDEX outbox_pending ON outbox (state, next_attempt_at, id)
        WHERE state = 'pending'
        """
    )
    op.execute("CREATE INDEX outbox_sending_chat ON outbox (chat_id) WHERE state = 'sending'")
    op.execute("CREATE INDEX outbox_lease ON outbox (lease_until) WHERE state = 'sending'")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS outbox")
    op.execute("DROP TABLE IF EXISTS jobs")
    op.execute("DROP TABLE IF EXISTS pending_actions")
    op.execute("DROP TABLE IF EXISTS messages")
    op.execute("DROP TABLE IF EXISTS telegram_updates")
    op.execute("DROP TABLE IF EXISTS consents")
    op.execute("DROP TABLE IF EXISTS users")
