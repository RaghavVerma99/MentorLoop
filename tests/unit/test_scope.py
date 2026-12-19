from __future__ import annotations

import pytest

from app.repo.scope import AuthorizationError, Scope, ensure_same_cohort, ensure_user_access


def test_student_scope_allows_own_user() -> None:
    scope = Scope(user_id=1, cohort_id=10, role="student")
    ensure_user_access(scope, target_user_id=1, target_cohort_id=10)


def test_student_scope_denies_other_user() -> None:
    scope = Scope(user_id=1, cohort_id=10, role="student")
    with pytest.raises(AuthorizationError):
        ensure_user_access(scope, target_user_id=2, target_cohort_id=10)


def test_cross_cohort_denied() -> None:
    scope = Scope(user_id=1, cohort_id=10, role="admin")
    with pytest.raises(AuthorizationError):
        ensure_same_cohort(scope, target_cohort_id=11)


def test_mentor_requires_assignment() -> None:
    scope = Scope(user_id=99, cohort_id=10, role="mentor", assigned_user_ids=frozenset({1}))
    ensure_user_access(scope, target_user_id=1, target_cohort_id=10)
    with pytest.raises(AuthorizationError):
        ensure_user_access(scope, target_user_id=2, target_cohort_id=10)
