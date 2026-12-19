from __future__ import annotations

import os

import pytest


@pytest.mark.chaos
def test_chaos_suite_requires_explicit_opt_in() -> None:
    # Real chaos tests will use failpoints and a fake Telegram server.
    # This smoke test documents the gate until the queue/outbox slice exists.
    assert os.environ.get("MENTORLOOP_CHAOS", "0") in {"0", "1"}
