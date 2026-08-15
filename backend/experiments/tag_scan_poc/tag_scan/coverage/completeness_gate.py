"""Tag Scan completeness gate - Phase 9 (AEP/Launch)."""

from __future__ import annotations

from .ledger import TagScanLedger
from .schemas import CompletenessResult, CoverageSummary


def evaluate_tag_scan_completeness(
    *,
    container_found: bool,
    parse_fatal: bool,
    ledger: TagScanLedger,
    coverage: CoverageSummary,
    validation_ok: bool,
) -> CompletenessResult:
    if not container_found:
        return CompletenessResult(
            status="failed",
            reason_codes=["container_not_found"],
            user_message="Scan could not be completed - no Launch/AEP container was found.",
            technical_details=["Primary container discovery/fetch failed."],
        )
    if parse_fatal:
        return CompletenessResult(
            status="failed",
            reason_codes=["container_parse_failed"],
            user_message="Scan could not be completed - container parsing failed.",
            technical_details=["Fatal parse error on primary container."],
        )
    if not validation_ok:
        return CompletenessResult(
            status="failed",
            reason_codes=["not_launch_container"],
            user_message="Scan could not be completed - content is not a Launch/AEP build.",
            technical_details=["No Launch/AEP markers recovered."],
        )

    reason_codes: list[str] = []
    details: list[str] = []
    if coverage.container_files_failed:
        reason_codes.append("referenced_resource_failed")
        details.append(f"{coverage.container_files_failed} referenced file(s) failed.")
    if coverage.interactions_unsupported:
        reason_codes.append("unsupported_container_construct")
        details.append(
            f"{coverage.interactions_unsupported} interaction(s) marked unsupported."
        )
    if coverage.interactions_ambiguous:
        reason_codes.append("ambiguous_recovery")
        details.append(
            f"{coverage.interactions_ambiguous} interaction(s) recovered with ambiguity."
        )
    # AEP often has empty rules with alloy auto-collection / XDM DEs - not a failure.
    if (
        coverage.rules_found == 0
        and coverage.platform_guess in {"aep_websdk", "mixed"}
        and coverage.interactions_discovered == 0
        and coverage.datastream_ids_found == 0
    ):
        reason_codes.append("no_aep_config_recovered")
        details.append("AEP markers weak and no interactions/datastream recovered.")

    missing_disposition = [i.item_id for i in ledger.all_items() if not i.disposition]
    if missing_disposition:
        return CompletenessResult(
            status="failed",
            reason_codes=["ledger_incomplete"],
            user_message="Scan could not be completed - coverage ledger is incomplete.",
            technical_details=[f"Items without disposition: {missing_disposition[:10]}"],
        )

    if reason_codes:
        return CompletenessResult(
            status="partial",
            reason_codes=reason_codes,
            user_message=(
                "Scan completed with gaps - some configuration items are ambiguous, "
                "unsupported, or incomplete."
            ),
            technical_details=details,
        )

    return CompletenessResult(
        status="complete",
        reason_codes=[],
        user_message=(
            "Configuration assessment complete - deployed container files were checked. "
            "This does not prove tags fired on live pages."
        ),
        technical_details=[
            f"platform={coverage.platform_guess}",
            f"rules={coverage.rules_found}",
            f"interactions={coverage.interactions_discovered}",
            f"datastreams={coverage.datastream_ids_found}",
            f"xdm_event_types={coverage.xdm_event_types_found}",
        ],
    )
