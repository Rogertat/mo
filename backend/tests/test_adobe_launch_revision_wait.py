import asyncio

from services.adobe_launch_revision_wait import (
    pick_library_ready_revision_id,
    wait_for_launch_library_ready_revision,
)


def test_pick_library_ready_revision_id_uses_patched_revision_when_clean():
    revisions = [
        {"id": "REV2", "attributes": {"dirty": False, "revision_number": 2}},
    ]
    assert pick_library_ready_revision_id(
        revisions,
        patched_revision_id="REV2",
    ) == "REV2"


def test_pick_library_ready_revision_id_waits_when_patched_still_dirty():
    revisions = [
        {"id": "REV2", "attributes": {"dirty": True, "revision_number": 2}},
    ]
    assert pick_library_ready_revision_id(
        revisions,
        patched_revision_id="REV2",
        prior_revision_id="REV1",
        min_revision_number=1,
    ) == ""


def test_pick_library_ready_revision_id_requires_revision_bump():
    revisions = [
        {"id": "REV1", "attributes": {"dirty": False, "revision_number": 1}},
        {"id": "REV2", "attributes": {"dirty": False, "revision_number": 2}},
    ]
    assert pick_library_ready_revision_id(
        revisions,
        prior_revision_id="REV1",
        min_revision_number=1,
    ) == "REV2"
    assert pick_library_ready_revision_id(
        revisions,
        prior_revision_id="REV2",
        min_revision_number=2,
    ) == ""


def test_wait_for_launch_library_ready_revision_retries_until_visible():
    calls = {"count": 0}

    async def fetch():
        calls["count"] += 1
        if calls["count"] < 3:
            return [{"id": "REV1", "attributes": {"dirty": False, "revision_number": 1}}]
        return [
            {"id": "REV1", "attributes": {"dirty": False, "revision_number": 1}},
            {"id": "REV2", "attributes": {"dirty": False, "revision_number": 2}},
        ]

    revision_id = asyncio.run(
        wait_for_launch_library_ready_revision(
            fetch,
            prior_revision_id="REV1",
            min_revision_number=1,
            attempts=5,
            initial_delay_sec=0.01,
            backoff_factor=1.0,
        )
    )
    assert revision_id == "REV2"
    assert calls["count"] == 3
