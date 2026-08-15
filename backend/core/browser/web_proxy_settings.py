import logging
import random
from typing import Dict, List, Optional

from sqlmodel import Session, select

from database import engine
from models import IntegrationSettingDB

logger = logging.getLogger(__name__)

WEB_PROXY_SETTING_KEY = "web_proxy"


def _read_web_proxy_row() -> Optional[IntegrationSettingDB]:
    try:
        with Session(engine) as db:
            return db.exec(
                select(IntegrationSettingDB).where(
                    IntegrationSettingDB.key == WEB_PROXY_SETTING_KEY
                )
            ).first()
    except Exception as exc:
        logger.warning(
            "Failed to read integration setting '%s'; defaulting disabled. error=%s",
            WEB_PROXY_SETTING_KEY,
            exc,
        )
        return None


def get_web_proxy_enabled() -> bool:
    row = _read_web_proxy_row()
    return bool(row.is_enabled) if row else False


def get_web_proxy_entries_raw() -> str:
    row = _read_web_proxy_row()
    if not row or not row.proxy_entries:
        return ""
    return str(row.proxy_entries).strip()


def parse_proxy_entries(raw: str) -> List[Dict[str, str]]:
    proxies: List[Dict[str, str]] = []
    entries = [e.strip() for e in (raw or "").split(",") if e.strip()]
    for entry in entries:
        parts = entry.split(":")
        if len(parts) != 4:
            logger.warning(
                "Invalid proxy entry in saved Web Proxy settings "
                "(expected host:port:user:pass): %s",
                entry,
            )
            continue
        host, port, user, pwd = parts
        proxies.append(
            {
                "server": f"http://{host}:{port}",
                "username": user,
                "password": pwd,
            }
        )
    return proxies


def choose_random_proxy_from_settings() -> Optional[Dict[str, str]]:
    if not get_web_proxy_enabled():
        return None
    proxies = parse_proxy_entries(get_web_proxy_entries_raw())
    if not proxies:
        return None
    return random.choice(proxies)
