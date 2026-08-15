"""Tag Scan completeness gate - Phase 9 rules from CDP_SCAN_IMPLEMENTATION_PLAN."""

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
            user_message="Scan could not be completed - no GTM container was found.",
            technical_details=["Primary container discovery/fetch failed."],
        )
    if parse_fatal:
        return CompletenessResult(
            status="failed",
            reason_codes=["container_parse_failed"],
            user_message="Scan could not be completed - container parsing failed.",
            technical_details=["Fatal parse error on primary gtm.js."],
        )
    if not validation_ok:
        return CompletenessResult(
            status="failed",
            reason_codes=["not_gtm_container"],
            user_message="Scan could not be completed - content is not a GTM build.",
            technical_details=["Validator rejected the fetched gtm.js."],
        )

    reason_codes = []
    details = []
    if coverage.container_files_failed:
        reason_codes.append("referenced_resource_failed")
        details.append(f"{coverage.container_files_failed} referenced file(s) failed.")
    if coverage.interactions_unsupported:
        reason_codes.append("unsupported_container_construct")
        details.append(
            f"{coverage.interactions_unsupported} interaction(s) marked unsupported "
            "(e.g. custom HTML)."
        )
    if coverage.interactions_ambiguous:
        reason_codes.append("ambiguous_recovery")
        details.append(
            f"{coverage.interactions_ambiguous} interaction(s) recovered with ambiguity."
        )
    if coverage.firing_rules_found == 0 and coverage.tags_found > 0:
        reason_codes.append("no_firing_rules_recovered")
        details.append(
            "Tags found but no firing rules recovered - may be parser gap or empty rules."
        )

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
            "Configuration assessment complete - deployed GTM container files were checked. "
            "This does not prove tags fired on live pages."
        ),
        technical_details=[
            f"firing_rules={coverage.firing_rules_found}",
            f"interactions={coverage.interactions_discovered}",
            f"tags={coverage.tags_found}",
            f"macros={coverage.macros_found}",
        ],
    )
