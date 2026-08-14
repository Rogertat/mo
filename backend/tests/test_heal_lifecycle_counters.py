"""Phase 7.2 — lifecycle counters bump on structured events."""

from __future__ import annotations

from core.heal.lifecycle_log import (
    get_heal_lifecycle_counters,
    log_heal_lifecycle,
    reset_heal_lifecycle_counters,
)


def test_lifecycle_counters_for_proof_and_rollback():
    reset_heal_lifecycle_counters()
    log_heal_lifecycle("proof_finished", verification_status="verified", platform="launch")
    log_heal_lifecycle("proof_finished", verification_status="proof_failed", platform="launch")
    log_heal_lifecycle("proof_finished", verification_status="proof_inconclusive", platform="gtm")
    log_heal_lifecycle("rollback_succeeded", platform="launch", verification_status="rolled_back")
    log_heal_lifecycle("rollback_skipped", platform="launch", extra={"reason": "missing_db"})
    log_heal_lifecycle("rollback_failed", platform="gtm")
    counters = get_heal_lifecycle_counters()
    assert counters.get("proof_pass") == 1
    assert counters.get("proof_fail") == 1
    assert counters.get("proof_inconclusive") == 1
    assert counters.get("rollback_success") >= 1
    assert counters.get("rollback_skip") == 1
    assert counters.get("rollback_error") == 1
