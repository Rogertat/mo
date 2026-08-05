"""Plan-path frontier facade (Phase 3 / E3-S2).

Re-exports the production frontier implementation so callers can import from
``core.audit.deep_scan.discovery.bfs_frontier`` as documented in the CDP plan.
"""

from __future__ import annotations

from core.audit.deep_scan.frontier import (
    STATE_EXCLUDED,
    STATE_FAILED,
    STATE_LEASED,
    STATE_QUEUED,
    STATE_VISITED,
    DiscoveryFrontier,
    FakeRedisClient,
    FrontierSnapshot,
    MemoryDiscoveryFrontier,
    RedisDiscoveryFrontier,
    clear_memory_frontier,
    create_frontier,
    frontier_redis_enabled,
    get_memory_frontier,
)

__all__ = [
    "STATE_EXCLUDED",
    "STATE_FAILED",
    "STATE_LEASED",
    "STATE_QUEUED",
    "STATE_VISITED",
    "DiscoveryFrontier",
    "FakeRedisClient",
    "FrontierSnapshot",
    "MemoryDiscoveryFrontier",
    "RedisDiscoveryFrontier",
    "clear_memory_frontier",
    "create_frontier",
    "frontier_redis_enabled",
    "get_memory_frontier",
]
