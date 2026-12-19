from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Role = Literal["student", "mentor", "admin", "system"]


class AuthorizationError(PermissionError):
    """Raised when a scoped access check fails."""


@dataclass(frozen=True)
class Scope:
    user_id: int | None
    cohort_id: int
    role: Role
    assigned_user_ids: frozenset[int] = field(default_factory=frozenset)


def ensure_same_cohort(scope: Scope, *, target_cohort_id: int) -> None:
    if scope.role != "system" and scope.cohort_id != target_cohort_id:
        raise AuthorizationError("cross-cohort access denied")


def ensure_user_access(scope: Scope, *, target_user_id: int, target_cohort_id: int) -> None:
    """Validate access to a student-owned row.

    Repository methods must still filter in SQL; this guard is defense-in-depth and
    is used by handlers/services for explicit checks.
    """
    ensure_same_cohort(scope, target_cohort_id=target_cohort_id)

    if scope.role == "admin" or scope.role == "system":
        return
    if scope.role == "student":
        if scope.user_id != target_user_id:
            raise AuthorizationError("cross-user access denied")
        return
    if scope.role == "mentor":
        if target_user_id not in scope.assigned_user_ids:
            raise AuthorizationError("mentor not assigned to user")
        return

    raise AuthorizationError("unknown role")
