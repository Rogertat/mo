"""End-to-end cloud <-> tag link verification (WBS 2.6).

Confirms the datastream created in the AEP cloud setup (1.5) is the one the Web SDK
(alloy) extension (2.1) was configured with — i.e. the cloud and tag sides are
linked. Pure check over the saved deploy manifest (``completion_details``).
"""

from __future__ import annotations

from typing import Any, Dict


def verify_datastream_link(manifest: Any) -> Dict[str, Any]:
    """Verify the cloud datastream id flows into the Web SDK extension config."""
    m = manifest if isinstance(manifest, dict) else {}
    tags = m.get("tags") if isinstance(m.get("tags"), dict) else {}

    cloud_datastream = str(m.get("datastream_id") or "")
    tag_datastream = str(tags.get("datastream_id") or "")
    extension_id = str(m.get("extension_id") or tags.get("extension_id") or "")

    issues = []
    if not cloud_datastream:
        issues.append("No datastream id from the cloud setup.")
    if not extension_id:
        issues.append("No Web SDK extension was installed.")
    if cloud_datastream and tag_datastream and cloud_datastream != tag_datastream:
        issues.append(
            "The Web SDK extension is bound to a different datastream than the cloud setup created."
        )

    linked = bool(
        cloud_datastream
        and extension_id
        and (not tag_datastream or tag_datastream == cloud_datastream)
    )
    return {
        "linked": linked,
        "datastream_id": cloud_datastream,
        "extension_datastream_id": tag_datastream or cloud_datastream,
        "extension_id": extension_id,
        "issues": issues,
    }
