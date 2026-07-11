"""Repository layer for autotag configuration persistence."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.exc import OperationalError
from sqlmodel import Session, select

from db.engine import engine
from models import AutotagConfigureDB
from services.launch_auto_heal.core.history import (
    load_adobe_manifest_from_config,
    materialize_adobe_heal_manifest_from_completion,
)

logger = logging.getLogger(__name__)

DB_PERSIST_MAX_RETRIES = 3
DB_PERSIST_RETRY_DELAY_SEC = 1.5


def is_transient_db_error(exc: BaseException) -> bool:
    message = str(exc).lower()
    if isinstance(exc, OperationalError):
        return True
    return any(
        token in message
        for token in (
            "lost connection",
            "mysql server has gone away",
            "connection reset",
            "can't connect",
            "2013",
            "2006",
        )
    )


def find_config_by_implementation_id(
    db: Session,
    implementation_id: str,
    project_id: Optional[int] = None,
) -> Optional[AutotagConfigureDB]:
    impl_id = str(implementation_id or "").strip()
    if not impl_id:
        return None

    direct_query = select(AutotagConfigureDB).where(
        AutotagConfigureDB.implementation_id == impl_id
    )
    if project_id is not None:
        direct_query = direct_query.where(AutotagConfigureDB.project_id == project_id)
    direct = db.exec(direct_query).first()
    if direct:
        return direct

    config_query = select(AutotagConfigureDB)
    if project_id is not None:
        config_query = config_query.where(AutotagConfigureDB.project_id == project_id)
    configs = db.exec(config_query).all()
    for cfg in configs:
        if load_adobe_manifest_from_config(cfg, impl_id):
            return cfg

    for cfg in configs:
        raw_results = getattr(cfg, "implementation_results", None)
        if isinstance(raw_results, str):
            try:
                results = json.loads(raw_results)
            except json.JSONDecodeError:
                results = {}
        elif isinstance(raw_results, dict):
            results = raw_results
        else:
            results = {}
        if str(results.get("implementation_id") or "").strip() == impl_id:
            return cfg

    for cfg in configs:
        if materialize_adobe_heal_manifest_from_completion(cfg, impl_id):
            return cfg

    return None


def persist_schema_details_on_session(
    db: Session,
    config: AutotagConfigureDB,
    auto_tag_schema_details: str,
) -> None:
    config.auto_tag_schema_details = auto_tag_schema_details
    config.updated_at = datetime.now(timezone.utc)
    db.add(config)


def persist_schema_details_fresh_session(
    config_id: int,
    *,
    auto_tag_schema_details: str,
    max_retries: int = DB_PERSIST_MAX_RETRIES,
) -> None:
    """Persist schema details in a dedicated session with transient-DB retries."""
    last_error: Optional[BaseException] = None
    for attempt in range(max_retries):
        session: Optional[Session] = None
        try:
            session = Session(engine)
            config = session.get(AutotagConfigureDB, config_id)
            if not config:
                raise ValueError(f"Configuration {config_id} not found")
            persist_schema_details_on_session(session, config, auto_tag_schema_details)
            session.commit()
            logger.info(
                "Persisted autotag schema details",
                extra={"config_id": config_id, "attempt": attempt + 1},
            )
            return
        except Exception as exc:
            last_error = exc
            if session is not None:
                try:
                    session.rollback()
                except Exception as rollback_exc:
                    logger.warning(
                        "Schema persist rollback failed for config %s: %s",
                        config_id,
                        rollback_exc,
                        exc_info=True,
                    )
            if attempt + 1 < max_retries and is_transient_db_error(exc):
                delay = DB_PERSIST_RETRY_DELAY_SEC * (attempt + 1)
                logger.warning(
                    "Transient DB error persisting schema for config %s; retrying in %ss",
                    config_id,
                    delay,
                    extra={"attempt": attempt + 1, "error": str(exc)},
                )
                time.sleep(delay)
                continue
            logger.error(
                "Failed to persist schema details for config %s",
                config_id,
                exc_info=True,
                extra={"attempt": attempt + 1},
            )
            raise
        finally:
            if session is not None:
                try:
                    session.close()
                except Exception as close_exc:
                    logger.warning(
                        "Failed to close schema persist session for config %s: %s",
                        config_id,
                        close_exc,
                    )
    if last_error:
        raise last_error


def close_read_session(db: Session, *, context: str) -> None:
    """Rollback and close a read-only request session before long external work."""
    try:
        db.rollback()
        db.close()
        logger.debug("Closed read session before %s", context)
    except Exception as exc:
        logger.warning(
            "Read-session cleanup failed before %s: %s",
            context,
            exc,
            exc_info=True,
        )
