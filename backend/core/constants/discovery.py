"""Interaction discovery mode constants."""
import os

VALID_DISCOVERY_MODES = frozenset({"off", "inventory_only", "prescriptive"})
DEFAULT_DISCOVERY_MODE = "prescriptive"

# AEM Core Button CTAs (citibank.com.sg Get started / Apply Now / Know More, etc.).
AEM_CMP_BUTTON_SELECTOR = (
    "a.cmp-button, a[data-cmp-clickable], a[data-ctaname], a[data-ctatype='link']"
)

# UOB DTM-style CTAs (uob.com.sg Find out more / Apply now nested buttons).
# Outer anchor carries tracking; inner <button class="btn …"> is also matched by base button rules.
UOB_DTM_BUTTON_SELECTOR = "a.dtm-button, a[button_name]"

# UOB text-style CTAs (header Apply Now / Learn more) — use on text_link / broad link nets.
UOB_DTM_LINK_SELECTOR = "a.dtm-link, a.text-link, a[anchor_name]"

# WordPress / Bootstrap hospital CTAs (kauveryhospital.com Book Appointment / Register Now).
KAUVERY_WP_BUTTON_SELECTOR = (
    "a.lnk, a.btnlink, a[data-toggle='modal'], a[data-bs-toggle='modal'], "
    "a[data-target*='pop' i], a[data-bs-target*='pop' i]"
)
KAUVERY_WP_LINK_SELECTOR = "a.rdmore, a.lnk"

# Shared by AEP / Launch / GTM CDP catalogs and Playwright collectors.
SITE_CTA_BUTTON_SELECTOR = (
    f"{AEM_CMP_BUTTON_SELECTOR}, {UOB_DTM_BUTTON_SELECTOR}, {KAUVERY_WP_BUTTON_SELECTOR}"
)
SITE_CTA_LINK_SELECTOR = f"{UOB_DTM_LINK_SELECTOR}, {KAUVERY_WP_LINK_SELECTOR}"


def interaction_discovery_limit(kind: str, default: int) -> int:
    """Return a per-collector limit; zero collects every visible match."""
    env_name = f"AUDIT_DISCOVERY_MAX_{str(kind or '').strip().upper()}"
    try:
        return max(0, int(os.getenv(env_name, str(default))))
    except (TypeError, ValueError):
        return default
