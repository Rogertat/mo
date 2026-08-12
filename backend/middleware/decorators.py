from __future__ import annotations

import functools
import inspect
import logging
from typing import Any, Callable, Optional, TypeVar

from fastapi import HTTPException

F = TypeVar("F", bound=Callable[..., Any])

_instrument_log = logging.getLogger("middleware.instrument")


def instrument(
    operation: str,
    logger: Optional[logging.Logger] = None,
) -> Callable[[F], F]:
    """Cross-cutting entry log for orchestrator public methods (architecture §17).

    Prefer this over inline ``logger.info`` at heal/audit/deploy/rollback boundaries.
    Does not swallow exceptions.
    """
    log = logger or _instrument_log

    def decorator(func: F) -> F:
        if inspect.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                log.info("%s start", operation)
                try:
                    result = await func(*args, **kwargs)
                except Exception:
                    log.info("%s failed", operation)
                    raise
                log.info("%s done", operation)
                return result

            return async_wrapper  # type: ignore[return-value]

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            log.info("%s start", operation)
            try:
                result = func(*args, **kwargs)
            except Exception:
                log.info("%s failed", operation)
                raise
            log.info("%s done", operation)
            return result

        return sync_wrapper  # type: ignore[return-value]

    return decorator


# Architecture §15.1 / §17 — alias names used in docs.
log_call = instrument


def route_errors(detail_prefix: str = "") -> Callable[[F], F]:
    def decorator(func: F) -> F:
        if inspect.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                try:
                    return await func(*args, **kwargs)
                except HTTPException:
                    raise
                except Exception as exc:
                    message = f"{detail_prefix}{exc}" if detail_prefix else str(exc)
                    raise HTTPException(status_code=500, detail=message) from exc

            return async_wrapper  # type: ignore[return-value]

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return func(*args, **kwargs)
            except HTTPException:
                raise
            except Exception as exc:
                message = f"{detail_prefix}{exc}" if detail_prefix else str(exc)
                raise HTTPException(status_code=500, detail=message) from exc

        return sync_wrapper  # type: ignore[return-value]

    return decorator


def log_operation(logger: logging.Logger, operation: str) -> Callable[[F], F]:
    """Legacy name — delegates to ``instrument``."""
    return instrument(operation, logger=logger)

# --- moved from middleware.decorators.py (Phase 1.3) ---
import json
import aiofiles
from datetime import datetime
from models.base import utc_now
from pathlib import Path
from typing import Dict, Any, List, Optional
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
import logging
import uuid

from monitoring.logging_config import is_response_logging_enabled

logger = logging.getLogger(__name__)

class ResponseLogger:
    """Handles response logging to files (opt-in via ENABLE_RESPONSE_LOGS)."""
    
    def __init__(self, base_log_dir: str = "logs"):
        self.base_log_dir = Path(base_log_dir)
        self.response_dir = self.base_log_dir / "responses"
        self.request_id_header = "X-Request-ID"
    
    async def log_response(self, request: Request, response: Response, response_data: Any, 
                          endpoint_type: str, execution_time: float = None):
        """Log API response to file when ENABLE_RESPONSE_LOGS is true."""
        if not is_response_logging_enabled():
            return
        try:
            # Generate timestamp and request ID
            timestamp = utc_now()
            request_id = getattr(request.state, 'request_id', str(uuid.uuid4()))
            
            # Create log entry
            log_entry = {
                "timestamp": timestamp.isoformat(),
                "request_id": request_id,
                "endpoint_type": endpoint_type,
                "method": request.method,
                "url": str(request.url),
                "status_code": response.status_code,
                "execution_time_ms": execution_time,
                "request_headers": dict(request.headers),
                "response_headers": dict(response.headers),
                "request_body": await self._extract_request_body(request),
                "response_data": response_data,
                "success": 200 <= response.status_code < 300
            }
            
            # Determine file path
            date_str = timestamp.strftime("%Y-%m-%d")
            file_path = self.response_dir / date_str / f"{endpoint_type}.json"
            
            # Save to file
            await self._append_to_file(file_path, log_entry)
            
            logger.info(f"📝 Response logged: {endpoint_type} - {request_id}")
            
        except Exception as e:
            logger.error(f"❌ Failed to log response: {str(e)}")
    
    async def _extract_request_body(self, request: Request) -> Any:
        """Extract request body safely"""
        try:
            if hasattr(request.state, 'request_body'):
                return request.state.request_body
            return None
        except Exception:
            return None
    
    async def _append_to_file(self, file_path: Path, log_entry: Dict[str, Any]):
        """Append log entry to file"""
        try:
            # Ensure directory exists
            file_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Append to file
            async with aiofiles.open(file_path, 'a', encoding='utf-8') as f:
                await f.write(json.dumps(log_entry, indent=2, default=str) + "\n" + "="*80 + "\n")
                
        except Exception as e:
            logger.error(f"❌ Failed to write to log file {file_path}: {str(e)}")
    
    async def get_recent_responses(self, limit: int = 10) -> Dict[str, Any]:
        """Get recent response logs across all files"""
        try:
            all_logs = []
            
            # Get all response log files
            if self.response_dir.exists():
                for date_dir in sorted(self.response_dir.iterdir(), reverse=True):
                    if date_dir.is_dir():
                        for log_file in date_dir.glob("*.json"):
                            logs = await self._read_log_file(log_file)
                            all_logs.extend(logs)
            
            # Sort by timestamp and limit
            all_logs.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
            recent_logs = all_logs[:limit]
            
            return {
                "logs": recent_logs,
                "total_found": len(all_logs),
                "returned": len(recent_logs),
                "limit": limit
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to get recent responses: {str(e)}")
            return {"logs": [], "error": str(e)}
    
    async def get_responses_by_date(self, date: str) -> Dict[str, Any]:
        """Get all response logs for a specific date"""
        try:
            date_dir = self.response_dir / date
            
            if not date_dir.exists():
                return {
                    "logs": [],
                    "date": date,
                    "message": f"No logs found for date {date}"
                }
            
            all_logs = []
            log_files = []
            
            for log_file in date_dir.glob("*.json"):
                logs = await self._read_log_file(log_file)
                all_logs.extend(logs)
                log_files.append(log_file.name)
            
            # Sort by timestamp
            all_logs.sort(key=lambda x: x.get('timestamp', ''))
            
            return {
                "logs": all_logs,
                "date": date,
                "total_logs": len(all_logs),
                "log_files": log_files
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to get responses by date: {str(e)}")
            return {"logs": [], "error": str(e)}
    
    async def _read_log_file(self, file_path: Path) -> List[Dict[str, Any]]:
        """Read and parse log file"""
        try:
            logs = []
            async with aiofiles.open(file_path, 'r', encoding='utf-8') as f:
                content = await f.read()
                
            # Split by separator and parse JSON
            entries = content.split("=" * 80)
            for entry in entries:
                entry = entry.strip()
                if entry:
                    try:
                        log_data = json.loads(entry)
                        logs.append(log_data)
                    except json.JSONDecodeError:
                        continue
            
            return logs
            
        except Exception as e:
            logger.error(f"❌ Failed to read log file {file_path}: {str(e)}")
            return []

class ResponseMiddleware(BaseHTTPMiddleware):
    """Middleware to capture and log API responses"""
    
    def __init__(self, app, response_logger: ResponseLogger):
        super().__init__(app)
        self.response_logger = response_logger
    
    async def dispatch(self, request: Request, call_next):
        # Generate request ID
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        
        # Capture request body
        if request.method in ["POST", "PUT", "PATCH"]:
            try:
                body = await request.body()
                if body:
                    request.state.request_body = json.loads(body.decode())
            except Exception:
                request.state.request_body = None
            
            # Recreate request for downstream processing
            async def receive():
                return {"type": "http.request", "body": body}
            request._receive = receive
        
        # Record start time
        start_time = utc_now()
        
        # Process request
        response = await call_next(request)
        
        # Calculate execution time
        execution_time = (utc_now() - start_time).total_seconds() * 1000
        
        # Determine endpoint type and log response
        endpoint_type = self._get_endpoint_type(request.url.path)
        
        # Only log for API endpoints (not static files, docs, etc.)
        if self._should_log_endpoint(request.url.path):
            try:
                # For successful responses, try to extract response data
                response_data = None
                if hasattr(response, 'body') and response.status_code < 400:
                    try:
                        response_data = "Logged separately - see response body"
                    except Exception:
                        response_data = None
                
                # Log the response
                await self.response_logger.log_response(
                    request=request,
                    response=response,
                    response_data=response_data,
                    endpoint_type=endpoint_type,
                    execution_time=execution_time
                )
                
            except Exception as e:
                logger.error(f"❌ Middleware logging error: {str(e)}")
        
        return response
    
    def _get_endpoint_type(self, path: str) -> str:
        """Determine endpoint type based on URL path"""
        if "/workflow/" in path:
            return "workflow"
        elif "/properties" in path:
            return "properties"
        elif "/extensions" in path:
            return "extensions"
        elif "/auth/" in path or "/token" in path:
            return "authentication"
        elif "/logs/" in path:
            return "logs"
        else:
            return "general"
    
    def _should_log_endpoint(self, path: str) -> bool:
        """Determine if endpoint should be logged"""
        if not is_response_logging_enabled():
            return False

        # Skip static files, docs, health checks
        skip_paths = ["/docs", "/redoc", "/openapi.json", "/favicon.ico", "/static/"]
        
        # Skip root health check
        if path == "/":
            return False
            
        # Skip if path starts with any skip_paths
        for skip_path in skip_paths:
            if path.startswith(skip_path):
                return False
        
        return True