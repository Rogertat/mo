"""Deep Scan discovery package (Phase 3)."""

from core.audit.deep_scan.discovery.bfs_frontier import (
    DiscoveryFrontier,
    FakeRedisClient,
    FrontierSnapshot,
    create_frontier,
    frontier_redis_enabled,
)

__all__ = [
    "DiscoveryFrontier",
    "FakeRedisClient",
    "FrontierSnapshot",
    "create_frontier",
    "frontier_redis_enabled",
]
