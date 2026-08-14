import logging
import logging.handlers
import os
from pathlib import Path
from datetime import datetime, timezone
import json

from util.utc_time import ensure_process_utc, utc_filename_stamp

ensure_process_utc()

LOG_FORMAT_STANDARD = "%(asctime)s UTC - %(name)s - %(levelname)s - %(message)s"
LOG_DATEFMT_UTC = "%Y-%m-%d %H:%M:%S"

# Set ENABLE_LOGS=true to emit logs to console and a per-run text file (default: false).
# Set INTERACTION_LOG=true (with ENABLE_LOGS) to emit crawl/heal .txt run files (default: false).
# Set ENABLE_RESPONSE_LOGS=true to dump HTTP responses under logs/responses/ (default: false).
# Set ENABLE_CELERY_LOGS=true to write Celery worker/beat logs under logs/celery/ (default: false).
_ENABLE_LOGS_VALUES = frozenset({"true", "1", "yes"})
INTERACTION_LOG_ENV = "INTERACTION_LOG"
RESPONSE_LOG_ENV = "ENABLE_RESPONSE_LOGS"
CELERY_LOG_ENV = "ENABLE_CELERY_LOGS"

_current_run_log_path: Path | None = None
_current_celery_log_path: Path | None = None
_celery_file_handler: logging.Handler | None = None

# Per-platform crawl / heal logs live under logs/main/<folder>/.
CRAWL_LOG_FOLDERS = {
    "launch": "adobe_crawl",
    "adobe_launch": "adobe_crawl",
    "gtm": "gtm_crawl",
    "aep_websdk": "aep_crawl",
}
HEAL_LOG_FOLDERS = {
    "launch": "adobe_heal",
    "adobe_launch": "adobe_heal",
    "gtm": "gtm_heal",
    "aep_websdk": "aep_heal",
    "aep": "aep_heal",
}
# Legacy alias — prefer HEAL_LOG_FOLDERS / get_heal_logs_dir.
AUTO_HEAL_LOG_FOLDER = "auto_heal"


def is_logs_enabled() -> bool:
    """Return True when ENABLE_LOGS is set to a truthy value."""
    return os.getenv("ENABLE_LOGS", "false").strip().lower() in _ENABLE_LOGS_VALUES


def is_interaction_log_enabled() -> bool:
    """Return True when INTERACTION_LOG is set to a truthy value (default: false)."""
    return os.getenv(INTERACTION_LOG_ENV, "false").strip().lower() in _ENABLE_LOGS_VALUES


def is_detail_file_logging_enabled() -> bool:
    """True only when both ENABLE_LOGS and INTERACTION_LOG are true (default: false).

    Gates creation of adobe/gtm/aep crawl and heal .txt run files under logs/main/.
    """
    return is_logs_enabled() and is_interaction_log_enabled()


def get_current_run_log_path() -> Path | None:
    """Return the text log file path for the current process, if logging is enabled."""
    return _current_run_log_path


def get_main_logs_dir(base_logs_dir: Path | None = None) -> Path:
    """Return the directory used for primary application run logs (logs/main/)."""
    logs_dir = base_logs_dir or Path("logs")
    logs_dir.mkdir(exist_ok=True)
    main_dir = logs_dir / "main"
    main_dir.mkdir(exist_ok=True)
    return main_dir


def ensure_platform_log_folders(base_logs_dir: Path | None = None) -> Path:
    """Create logs/main crawl + heal/rollback folders for launch, GTM, and AEP.

    Layout::

        logs/main/adobe_crawl/
        logs/main/gtm_crawl/
        logs/main/aep_crawl/
        logs/main/adobe_heal/{deploy,rollback}/
        logs/main/gtm_heal/{deploy,rollback}/
        logs/main/aep_heal/{deploy,rollback}/
    """
    main_dir = get_main_logs_dir(base_logs_dir)
    for folder in sorted(set(CRAWL_LOG_FOLDERS.values())):
        (main_dir / folder).mkdir(parents=True, exist_ok=True)
    for folder in sorted(set(HEAL_LOG_FOLDERS.values())):
        for kind in ("deploy", "rollback"):
            (main_dir / folder / kind).mkdir(parents=True, exist_ok=True)
    return main_dir


def crawl_log_folder_for_audit_type(audit_type: str | None) -> str:
    """Map audit_type to a logs/main/<folder> name (adobe_crawl / gtm_crawl / aep_crawl)."""
    key = str(audit_type or "launch").strip().lower()
    return CRAWL_LOG_FOLDERS.get(key, "adobe_crawl")


def get_crawl_logs_dir(
    audit_type: str | None = None,
    *,
    base_dir: Path | None = None,
) -> Path:
    """Return logs/main/<adobe|gtm|aep>_crawl/ (or base_dir/<folder>/ when overridden)."""
    folder = crawl_log_folder_for_audit_type(audit_type)
    root = Path(base_dir) if base_dir is not None else get_main_logs_dir()
    path = root / folder
    path.mkdir(parents=True, exist_ok=True)
    return path


def heal_log_folder_for_platform(platform: str | None) -> str:
    """Map platform key to logs/main/<adobe|gtm|aep>_heal/ folder name."""
    key = str(platform or "launch").strip().lower()
    return HEAL_LOG_FOLDERS.get(key, "adobe_heal")


def get_heal_logs_dir(
    platform: str | None = None,
    kind: str = "deploy",
    *,
    base_dir: Path | None = None,
) -> Path:
    """Return logs/main/<adobe|gtm|aep>_heal/<deploy|rollback>/.

    Mirrors crawl layout (``adobe_crawl`` / ``gtm_crawl`` / ``aep_crawl``) with a
    deploy|rollback subfolder so heal vs rollback runs stay separate.
    """
    folder = heal_log_folder_for_platform(platform)
    heal_kind = "rollback" if str(kind).strip().lower() == "rollback" else "deploy"
    root = Path(base_dir) if base_dir is not None else get_main_logs_dir()
    path = root / folder / heal_kind
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_auto_heal_logs_dir(
    kind: str = "deploy",
    *,
    platform: str | None = "aep_websdk",
    base_dir: Path | None = None,
) -> Path:
    """Return per-platform heal log dir (compat wrapper around ``get_heal_logs_dir``)."""
    return get_heal_logs_dir(platform, kind=kind, base_dir=base_dir)


def get_adobe_aep_logs_dir(base_logs_dir: Path | None = None) -> Path:
    """Deprecated: Adobe AEP integration no longer writes a separate log folder.

    Kept for callers/tests; returns logs/main/ so nothing creates adobe_aep_integration/.
    """
    return get_main_logs_dir(base_logs_dir)


def is_response_logging_enabled() -> bool:
    """Return True when ENABLE_RESPONSE_LOGS is set (default: false).

    Gates HTTP response dumps under logs/responses/.
    """
    return os.getenv(RESPONSE_LOG_ENV, "false").strip().lower() in _ENABLE_LOGS_VALUES


def is_celery_logging_enabled() -> bool:
    """Return True when ENABLE_CELERY_LOGS is set (default: false).

    Gates Celery worker/beat text files under logs/celery/.
    """
    return os.getenv(CELERY_LOG_ENV, "false").strip().lower() in _ENABLE_LOGS_VALUES


def get_celery_logs_dir(base_logs_dir: Path | None = None) -> Path:
    """Return logs/celery/ (creates the directory)."""
    logs_dir = base_logs_dir or Path("logs")
    celery_dir = logs_dir / "celery"
    celery_dir.mkdir(parents=True, exist_ok=True)
    return celery_dir


def get_current_celery_log_path() -> Path | None:
    """Return the Celery log file for this process, if ENABLE_CELERY_LOGS is on."""
    return _current_celery_log_path


def _generate_run_log_path(logs_dir: Path, prefix: str = "application") -> Path:
    timestamp = utc_filename_stamp()
    return logs_dir / f"{prefix}_{timestamp}.log"


def _generate_celery_log_path(logs_dir: Path) -> Path:
    """Unique per process so concurrent solo workers do not clobber one file."""
    timestamp = utc_filename_stamp()
    return logs_dir / f"celery_{timestamp}_{os.getpid()}.log"


class UtcFormatter(logging.Formatter):
    """Format log record timestamps in UTC."""

    def formatTime(self, record, datefmt=None):
        dt = datetime.fromtimestamp(record.created, tz=timezone.utc)
        if datefmt:
            return dt.strftime(datefmt)
        return dt.isoformat(timespec="seconds")


def _make_utc_formatter(fmt: str) -> UtcFormatter:
    return UtcFormatter(fmt, datefmt=LOG_DATEFMT_UTC)


def attach_celery_file_handler(logger: logging.Logger | None = None) -> Path | None:
    """Attach a shared FileHandler under logs/celery/ when ENABLE_CELERY_LOGS is true.

    Default false: no directory created, no file. Idempotent per process.
    Does not replace Celery console handlers.
    """
    global _current_celery_log_path, _celery_file_handler

    if not is_celery_logging_enabled():
        return None

    target = logger if logger is not None else logging.getLogger()
    if _celery_file_handler is not None:
        if _celery_file_handler not in target.handlers:
            target.addHandler(_celery_file_handler)
        return _current_celery_log_path

    celery_dir = get_celery_logs_dir()
    path = _generate_celery_log_path(celery_dir)
    handler = logging.FileHandler(path, mode="w", encoding="utf-8")
    handler.setLevel(logging.INFO)
    handler.setFormatter(_make_utc_formatter(LOG_FORMAT_STANDARD))
    target.addHandler(handler)
    _celery_file_handler = handler
    _current_celery_log_path = path
    return path


def _clear_root_handlers(root_logger: logging.Logger) -> None:
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
        handler.close()


def _suppress_noisy_loggers() -> None:
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    # Keep uvicorn access at INFO when application logging is enabled.
    if is_logs_enabled():
        logging.getLogger("uvicorn.access").setLevel(logging.INFO)
    else:
        logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def _configure_heal_domain_logging(logger_name: str) -> None:
    """Emit heal.* lines to console and application log file."""
    heal_logger = logging.getLogger(logger_name)
    heal_logger.setLevel(logging.INFO)
    if is_logs_enabled():
        heal_logger.propagate = True
        return
    heal_logger.propagate = False
    if heal_logger.handlers:
        return
    handler = SafeUnicodeStreamHandler()
    handler.setLevel(logging.INFO)
    handler.setFormatter(
        _make_utc_formatter("%(asctime)s UTC - HEAL - %(levelname)s - %(message)s")
    )
    heal_logger.addHandler(handler)


def _configure_heal_validation_logging() -> None:
    """Emit heal validation lines to console and application log file."""
    _configure_heal_domain_logging("heal.validation")


def _configure_heal_status_logging() -> None:
    """Emit heal verification / proof status lines to console and application log file."""
    _configure_heal_domain_logging("heal.status")


def _configure_api_access_logging() -> None:
    """
    Always emit one-line API access logs to the console for /api/* routes,
    even when ENABLE_LOGS is false (full application logging stays gated).
    """
    api_logger = logging.getLogger("api.access")
    api_logger.setLevel(logging.INFO)
    api_logger.propagate = False
    if api_logger.handlers:
        return
    handler = SafeUnicodeStreamHandler()
    handler.setLevel(logging.INFO)
    handler.setFormatter(
        _make_utc_formatter("%(asctime)s UTC - API - %(levelname)s - %(message)s")
    )
    api_logger.addHandler(handler)

class SafeUnicodeStreamHandler(logging.StreamHandler):
    """Stream handler that avoids UnicodeEncodeError on narrow Windows consoles (cp1252)."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            stream = self.stream
            if stream is None:
                return
            try:
                stream.write(msg + self.terminator)
            except UnicodeEncodeError:
                encoding = getattr(stream, "encoding", None) or "utf-8"
                safe = msg.encode(encoding, errors="replace").decode(encoding, errors="replace")
                stream.write(safe + self.terminator)
            self.flush()
        except Exception:
            self.handleError(record)


class ColoredFormatter(UtcFormatter):
    """Colored formatter for console output"""
    
    # ANSI color codes
    COLORS = {
        'DEBUG': '\033[36m',      # Cyan
        'INFO': '\033[32m',       # Green
        'WARNING': '\033[33m',    # Yellow
        'ERROR': '\033[31m',      # Red
        'CRITICAL': '\033[35m',   # Magenta
        'RESET': '\033[0m'        # Reset
    }
    
    def format(self, record):
        # Add color to levelname
        levelname = record.levelname
        if levelname in self.COLORS:
            record.levelname = f"{self.COLORS[levelname]}{levelname}{self.COLORS['RESET']}"
        
        # Format the message
        formatted = super().format(record)
        
        # Reset levelname for other formatters
        record.levelname = levelname
        
        return formatted

class JSONFormatter(UtcFormatter):
    """JSON formatter for structured logging"""
    
    def format(self, record):
        log_entry = {
            "timestamp": datetime.fromtimestamp(
                record.created, tz=timezone.utc
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno
        }
        
        # Add exception info if present
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)
        
        # Add extra fields
        for key, value in record.__dict__.items():
            if key not in ['name', 'msg', 'args', 'levelname', 'levelno', 'pathname', 
                          'filename', 'module', 'lineno', 'funcName', 'created', 
                          'msecs', 'relativeCreated', 'thread', 'threadName', 
                          'processName', 'process', 'getMessage', 'exc_info', 'exc_text', 'stack_info']:
                log_entry[key] = value
        
        return json.dumps(log_entry, default=str)

class ResponseLogFilter(logging.Filter):
    """Filter for response-specific logs"""
    
    def filter(self, record):
        # Only allow response-related logs
        return hasattr(record, 'response_data') or 'response' in record.getMessage().lower()

def _configure_root_logging(
    *,
    logs_dir: Path,
    log_prefix: str = "application",
) -> None:
    """Configure console and per-run text file handlers when ENABLE_LOGS is true."""
    global _current_run_log_path

    root_logger = logging.getLogger()
    _clear_root_handlers(root_logger)

    if not is_logs_enabled():
        # Do not call logging.disable() — it silences all loggers globally, including
        # api.access and uvicorn. Raise the root threshold instead.
        root_logger.setLevel(logging.ERROR)
        _current_run_log_path = None
        _configure_api_access_logging()
        _configure_heal_validation_logging()
        _configure_heal_status_logging()
        _suppress_noisy_loggers()
        return

    logging.disable(logging.NOTSET)
    root_logger.setLevel(logging.INFO)

    text_formatter = _make_utc_formatter(LOG_FORMAT_STANDARD)

    console_handler = SafeUnicodeStreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(
        ColoredFormatter(
            LOG_FORMAT_STANDARD,
            datefmt=LOG_DATEFMT_UTC,
        )
    )
    root_logger.addHandler(console_handler)

    run_log_path = _generate_run_log_path(logs_dir, prefix=log_prefix)
    _current_run_log_path = run_log_path
    file_handler = logging.FileHandler(run_log_path, mode="w", encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(text_formatter)
    root_logger.addHandler(file_handler)

    _suppress_noisy_loggers()
    _configure_api_access_logging()
    _configure_heal_validation_logging()
    _configure_heal_status_logging()


def setup_application_logging() -> None:
    """Setup application logging for the primary API service."""
    main_logs_dir = ensure_platform_log_folders()
    _configure_root_logging(logs_dir=main_logs_dir, log_prefix="application")


def setup_response_logging():
    """Setup logging for the Adobe AEP FastAPI app.

    Does not create logs/adobe_aep_integration/ or logs/responses/.
    When already configured (e.g. main.py mounted /adobe), leave handlers alone
    so application run logs stay under logs/main/.
    """
    if get_current_run_log_path() is not None:
        return
    setup_application_logging()

def get_performance_logger():
    """Get the performance logger instance"""
    return logging.getLogger('performance')

def get_adobe_api_logger():
    """Get the Adobe API logger instance"""
    return logging.getLogger('adobe_api')

def log_api_request(url: str, method: str, headers: dict, data: dict = None):
    """Log Adobe API request details"""
    adobe_logger = get_adobe_api_logger()
    adobe_logger.info(f"🌐 API REQUEST - {method} {url}")
    adobe_logger.debug(f"📤 Headers: {json.dumps(dict(headers), indent=2)}")
    if data:
        adobe_logger.debug(f"📤 Request Data: {json.dumps(data, indent=2, default=str)}")

def log_api_response(url: str, status_code: int, response_data: dict = None, execution_time: float = None):
    """Log Adobe API response details"""
    adobe_logger = get_adobe_api_logger()
    perf_logger = get_performance_logger()
    
    status_emoji = "" if 200 <= status_code < 300 else "❌"
    adobe_logger.info(f"📥 API RESPONSE - {status_emoji} {status_code} - {url}")
    
    if execution_time:
        perf_logger.info(f"⏱️ API_CALL - {url} - {execution_time:.2f}ms - {status_code}")
    
    if response_data:
        adobe_logger.debug(f"📥 Response Data: {json.dumps(response_data, indent=2, default=str)}")

def log_workflow_start(workflow_name: str, parameters: dict):
    """Log workflow start"""
    logger = logging.getLogger(__name__)
    perf_logger = get_performance_logger()
    
    logger.info(f"🚀 WORKFLOW START: {workflow_name}")
    logger.info(f"📋 Parameters: {json.dumps(parameters, indent=2, default=str)}")
    perf_logger.info(f"WORKFLOW_START - {workflow_name} - {json.dumps(parameters, default=str)}")

def log_workflow_end(workflow_name: str, success: bool, execution_time: float, results: dict = None):
    """Log workflow completion"""
    logger = logging.getLogger(__name__)
    perf_logger = get_performance_logger()
    
    status_emoji = "✅" if success else "❌"
    status_text = "SUCCESS" if success else "FAILED"
    
    logger.info(f"{status_emoji} WORKFLOW {status_text}: {workflow_name} - {execution_time:.2f}ms")
    perf_logger.info(f"WORKFLOW_END - {workflow_name} - {status_text} - {execution_time:.2f}ms")
    
    if results:
        logger.info(f"📊 Results: {json.dumps(results, indent=2, default=str)}")

class ContextFilter(logging.Filter):
    """Add contextual information to log records"""
    
    def __init__(self):
        super().__init__()
        self.request_id = None
        self.user_id = None
    
    def filter(self, record):
        record.request_id = getattr(self, 'request_id', 'N/A')
        record.user_id = getattr(self, 'user_id', 'N/A')
        return True
    
    def set_context(self, request_id: str = None, user_id: str = None):
        if request_id:
            self.request_id = request_id
        if user_id:
            self.user_id = user_id

# Global context filter instance
context_filter = ContextFilter()

def set_log_context(request_id: str = None, user_id: str = None):
    """Set logging context for current request"""
    context_filter.set_context(request_id, user_id)