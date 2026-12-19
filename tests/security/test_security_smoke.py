from __future__ import annotations

import pytest

from app.obs.redaction import redact_text
from app.repo.scope import AuthorizationError, Scope, ensure_user_access


@pytest.mark.security
def test_scope_blocks_cross_user_access() -> None:
    scope = Scope(user_id=1, cohort_id=10, role="student")
    with pytest.raises(AuthorizationError):
        ensure_user_access(scope, target_user_id=2, target_cohort_id=10)


@pytest.mark.security
def test_redaction_does_not_leak_secret() -> None:
    secret = "123456789:ABCdefGhIjKlmNoPQRstuVWXyz123456789"
    rendered = redact_text(f"error sending with {secret}")
    assert secret not in rendered
