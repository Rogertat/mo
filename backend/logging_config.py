import logging
import logging.handlers
from pathlib import Path
from datetime import datetime
import json

class ColoredFormatter(logging.Formatter):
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

class JSONFormatter(logging.Formatter):
    """JSON formatter for structured logging"""
    
    def format(self, record):
        log_entry = {
            "timestamp": datetime.fromtimestamp(record.created).isoformat(),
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
    system_dir: Path,
    system_log_name: str = "adobe_aep_integration.log",
    json_log_name: str = "adobe_aep_integration.jsonl",
) -> None:
    """Configure shared console, file, JSON, and error log handlers."""
    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    root_logger.setLevel(logging.INFO)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_formatter = ColoredFormatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)

    system_file_handler = logging.handlers.RotatingFileHandler(
        system_dir / system_log_name,
        maxBytes=50 * 1024 * 1024,
        backupCount=5,
        encoding='utf-8'
    )
    system_file_handler.setLevel(logging.INFO)
    system_file_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    system_file_handler.setFormatter(system_file_formatter)
    root_logger.addHandler(system_file_handler)

    json_file_handler = logging.handlers.RotatingFileHandler(
        system_dir / json_log_name,
        maxBytes=50 * 1024 * 1024,
        backupCount=5,
        encoding='utf-8'
    )
    json_file_handler.setLevel(logging.INFO)
    json_file_handler.setFormatter(JSONFormatter())
    root_logger.addHandler(json_file_handler)

    error_file_handler = logging.handlers.RotatingFileHandler(
        system_dir / 'errors.log',
        maxBytes=10 * 1024 * 1024,
        backupCount=3,
        encoding='utf-8'
    )
    error_file_handler.setLevel(logging.ERROR)
    error_file_handler.setFormatter(system_file_formatter)
    root_logger.addHandler(error_file_handler)


def setup_application_logging() -> None:
    """Setup structured application logging for the primary API service."""
    logs_dir = Path("logs")
    logs_dir.mkdir(exist_ok=True)
    system_dir = logs_dir / "system"
    system_dir.mkdir(exist_ok=True)
    _configure_root_logging(
        system_dir=system_dir,
        system_log_name="application.log",
        json_log_name="application.jsonl",
    )


def setup_response_logging():
    """Setup enhanced logging configuration with response logging"""
    
    # Create logs directory
    logs_dir = Path("logs")
    logs_dir.mkdir(exist_ok=True)
    
    system_dir = logs_dir / "system"
    system_dir.mkdir(exist_ok=True)
    
    responses_dir = logs_dir / "responses"
    responses_dir.mkdir(exist_ok=True)
    
    # Create today's response directory
    today = datetime.now().strftime("%Y-%m-%d")
    today_dir = responses_dir / today
    today_dir.mkdir(exist_ok=True)
    
    _configure_root_logging(system_dir=system_dir)
    
    # Performance Log Handler
    perf_logger = logging.getLogger('performance')
    perf_handler = logging.handlers.RotatingFileHandler(
        system_dir / 'performance.log',
        maxBytes=25*1024*1024,  # 25MB
        backupCount=3,
        encoding='utf-8'
    )
    perf_handler.setLevel(logging.INFO)
    perf_formatter = logging.Formatter(
        '%(asctime)s - PERFORMANCE - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    perf_handler.setFormatter(perf_formatter)
    perf_logger.addHandler(perf_handler)
    perf_logger.setLevel(logging.INFO)
    perf_logger.propagate = False  # Don't propagate to root logger
    
    # Adobe API Log Handler (for API request/response details)
    adobe_logger = logging.getLogger('adobe_api')
    adobe_handler = logging.handlers.RotatingFileHandler(
        system_dir / 'adobe_api.log',
        maxBytes=25*1024*1024,  # 25MB
        backupCount=3,
        encoding='utf-8'
    )
    adobe_handler.setLevel(logging.DEBUG)
    adobe_formatter = logging.Formatter(
        '%(asctime)s - ADOBE_API - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    adobe_handler.setFormatter(adobe_formatter)
    adobe_logger.addHandler(adobe_handler)
    adobe_logger.setLevel(logging.DEBUG)
    adobe_logger.propagate = False
    
    # Suppress noisy external library logs
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('httpcore').setLevel(logging.WARNING)
    logging.getLogger('uvicorn.access').setLevel(logging.WARNING)
    
    # Create a startup log entry
    logger = logging.getLogger(__name__)
    logger.info("=" * 80)
    logger.info("🚀 ADOBE AEP INTEGRATION SERVICE - ENHANCED LOGGING INITIALIZED")
    logger.info("=" * 80)
    logger.info(f"📁 Log Directory: {logs_dir.absolute()}")
    logger.info(f"📊 System Logs: {system_dir.absolute()}")
    logger.info(f"📋 Response Logs: {responses_dir.absolute()}")
    logger.info(f"📅 Today's Logs: {today_dir.absolute()}")
    logger.info("🔧 Log Features:")
    logger.info("   - Console logging with colors")
    logger.info("   - System log files with rotation")
    logger.info("   - JSON structured logging")
    logger.info("   - Error-specific logging")
    logger.info("   - Performance logging")
    logger.info("   - Adobe API request/response logging")
    logger.info("   - Response logs in separate files by date")
    logger.info("=" * 80)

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