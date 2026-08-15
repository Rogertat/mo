"""Classify Adobe Launch deploy environment from URL token + build hints."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


ENV_ALIASES = {
    "development": "Development",
    "dev": "Development",
    "develop": "Development",
    "staging": "Staging",
    "stage": "Staging",
    "stg": "Staging",
    "production": "Production",
    "prod": "Production",
    "live": "Production",
}


@dataclass
class EnvironmentInfo:
    label: str  # Development | Staging | Production | Unknown | Default (production-like)
    token: Optional[str]
    confidence: str  # high | medium | low
    source: str
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def classify_environment(
    environment_token: Optional[str],
    *,
    build_body: str = "",
) -> EnvironmentInfo:
    """
    Map Launch archive suffix to a user-facing environment.

    Adobe Tags / Launch public archives:
      launch-{id}.min.js                 -> usually Production (no env suffix)
      launch-{id}-development.min.js     -> Development
      launch-{id}-staging.min.js         -> Staging
    """
    token = (environment_token or "").strip()
    if token:
        key = token.lower()
        if key in ENV_ALIASES:
            return EnvironmentInfo(
                label=ENV_ALIASES[key],
                token=token,
                confidence="high",
                source="filename_suffix",
                notes=f"Archive suffix '-{token}' mapped to {ENV_ALIASES[key]}.",
            )
        # Custom environment name from Launch UI
        return EnvironmentInfo(
            label=token.replace("-", " ").replace("_", " ").title(),
            token=token,
            confidence="medium",
            source="filename_suffix_custom",
            notes="Custom environment token from archive filename.",
        )

    # No suffix - Adobe's default published production archive naming
    body_l = (build_body or "").lower()
    if "environment" in body_l and "development" in body_l and "staging" in body_l:
        return EnvironmentInfo(
            label="Production",
            token=None,
            confidence="medium",
            source="filename_default",
            notes=(
                "No environment suffix on launch-*.min.js typically indicates "
                "the Production archive."
            ),
        )

    return EnvironmentInfo(
        label="Production",
        token=None,
        confidence="medium",
        source="filename_default",
        notes=(
            "No environment suffix on archive filename; treating as Production "
            "(Adobe default published library naming)."
        ),
    )
