import asyncio

import pytest

from services.adobe_launch_copublish_session import (
    LaunchCoPublishSession,
    gather_with_concurrency_limit,
)


def test_record_extension_schedule_marks_bump_only_when_revision_changes():
    session = LaunchCoPublishSession()

    session.record_extension_schedule(
        extension_head="EX_HEAD",
        extension_ref="EX_HEAD",
        prior_revision_id="EX_REV1",
        scheduled_revision_id="EX_REV2",
    )
    assert "EX_HEAD" in session.bumped_extension_heads

    session.record_extension_schedule(
        extension_head="EX_OTHER",
        extension_ref="EX_OTHER",
        prior_revision_id="EX_REV9",
        scheduled_revision_id="EX_REV9",
    )
    assert "EX_OTHER" not in session.bumped_extension_heads


def test_extension_schedule_cache_hit_avoids_duplicate_schedule_calls():
    session = LaunchCoPublishSession()
    calls = {"count": 0}

    async def fake_schedule(*_args, **_kwargs):
        calls["count"] += 1
        return "EX_REV2"

    async def run():
        first = await session.resolve_extension_schedule(
            fake_schedule,
            "token",
            extension_ref="EX_HEAD",
            extension_head="EX_HEAD",
            prior_revision_id="EX_REV1",
        )
        second = await session.resolve_extension_schedule(
            fake_schedule,
            "token",
            extension_ref="EX_HEAD",
            extension_head="EX_HEAD",
            prior_revision_id="EX_REV1",
        )
        return first, second

    first, second = asyncio.run(run())
    assert first == "EX_REV2"
    assert second == "EX_REV2"
    assert calls["count"] == 1


def test_gather_with_concurrency_limit_runs_all_tasks():
    async def task(value: int) -> int:
        return value * 2

    results = asyncio.run(gather_with_concurrency_limit([task(1), task(2), task(3)]))
    assert sorted(results) == [2, 4, 6]


def test_extension_bump_clears_cached_rule_revisions():
    session = LaunchCoPublishSession()
    session.record_resource_revision("rules", "RL_HEAD", "RL_REV1")
    session.record_extension_schedule(
        extension_head="EX_HEAD",
        extension_ref="EX_HEAD",
        prior_revision_id="EX_REV1",
        scheduled_revision_id="EX_REV2",
    )
    assert session.rule_revisions_by_head == {}
