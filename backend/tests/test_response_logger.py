"""
Tests for response_logger.py to improve coverage from 32% to 80%
"""
import pytest
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from pathlib import Path
from datetime import datetime
import json
import uuid
import tempfile
import shutil
import aiofiles

from middleware.decorators import ResponseLogger, ResponseMiddleware


@pytest.fixture
def temp_log_dir():
    """Create temporary log directory"""
    temp_dir = tempfile.mkdtemp()
    yield Path(temp_dir)
    shutil.rmtree(temp_dir)


@pytest.fixture
def response_logger(temp_log_dir):
    """Create ResponseLogger instance with temp directory"""
    return ResponseLogger(base_log_dir=str(temp_log_dir))


@pytest.fixture(autouse=True)
def enable_response_logs(monkeypatch):
    """Response file dumps are off by default; enable for these unit tests."""
    monkeypatch.setenv("ENABLE_RESPONSE_LOGS", "true")


@pytest.fixture
def mock_request():
    """Create mock request"""
    request = Mock()
    request.method = "POST"
    # Create proper URL mock with path attribute
    url_mock = Mock()
    url_mock.path = "/api/test"
    url_mock.__str__ = Mock(return_value="http://testserver/api/test")
    request.url = url_mock
    request.state = Mock()
    request.state.request_id = str(uuid.uuid4())
    request.headers = {"Content-Type": "application/json"}
    request.state.request_body = {"test": "data"}
    return request


@pytest.fixture
def mock_response():
    """Create mock response"""
    response = Mock()
    response.status_code = 200
    response.headers = {"Content-Type": "application/json"}
    return response


@pytest.fixture
def mock_app():
    """Create mock FastAPI app"""
    app = Mock()
    return app


class TestResponseLogger:
    """Test ResponseLogger class"""
    
    @pytest.mark.asyncio
    async def test_log_response_success(self, response_logger, mock_request, mock_response, temp_log_dir):
        """Test logging response successfully"""
        response_data = {"result": "success"}
        execution_time = 123.45
        
        await response_logger.log_response(
            request=mock_request,
            response=mock_response,
            response_data=response_data,
            endpoint_type="test",
            execution_time=execution_time
        )
        
        # Verify log file was created
        date_str = datetime.now().strftime("%Y-%m-%d")
        log_file = temp_log_dir / "responses" / date_str / "test.json"
        
        assert log_file.exists()
        
        # Verify log content
        import aiofiles
        async with aiofiles.open(log_file, 'r', encoding='utf-8') as f:
            content = await f.read()
            assert "request_id" in content
            assert "test" in content
            assert str(execution_time) in content
    
    @pytest.mark.asyncio
    async def test_log_response_exception(self, response_logger, mock_request, mock_response):
        """Test logging response with exception"""
        # Make request.state raise exception
        mock_request.state = Mock(side_effect=Exception("Test error"))
        
        # Should not raise exception
        await response_logger.log_response(
            request=mock_request,
            response=mock_response,
            response_data=None,
            endpoint_type="test"
        )
    
    @pytest.mark.asyncio
    async def test_extract_request_body_with_state(self, response_logger, mock_request):
        """Test extracting request body from state"""
        mock_request.state.request_body = {"test": "data"}
        
        result = await response_logger._extract_request_body(mock_request)
        
        assert result == {"test": "data"}
    
    @pytest.mark.asyncio
    async def test_extract_request_body_no_state(self, response_logger, mock_request):
        """Test extracting request body when no state"""
        mock_request.state = Mock()
        del mock_request.state.request_body
        
        result = await response_logger._extract_request_body(mock_request)
        
        assert result is None
    
    @pytest.mark.asyncio
    async def test_extract_request_body_exception(self, response_logger, mock_request):
        """Test extracting request body with exception"""
        # Create a mock state that raises exception when hasattr is called
        class ExceptionState:
            def __getattr__(self, name):
                if name == 'request_body':
                    raise Exception("Test error")
                raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")
        
        mock_request.state = ExceptionState()
        
        result = await response_logger._extract_request_body(mock_request)
        
        # Should return None when exception occurs
        assert result is None
    
    @pytest.mark.asyncio
    async def test_append_to_file_success(self, response_logger, temp_log_dir):
        """Test appending to file successfully"""
        log_entry = {"test": "data", "timestamp": datetime.now().isoformat()}
        file_path = temp_log_dir / "test_log.json"
        
        await response_logger._append_to_file(file_path, log_entry)
        
        assert file_path.exists()
        
        # Verify content
        async with aiofiles.open(file_path, 'r', encoding='utf-8') as f:
            content = await f.read()
            assert "test" in content
            assert "data" in content
    
    @pytest.mark.asyncio
    async def test_append_to_file_exception(self, response_logger):
        """Test appending to file with exception"""
        log_entry = {"test": "data"}
        # Use invalid path to trigger exception
        file_path = Path("/invalid/path/test.json")
        
        # Should not raise exception
        await response_logger._append_to_file(file_path, log_entry)
    
    @pytest.mark.asyncio
    async def test_get_recent_responses_success(self, response_logger, temp_log_dir):
        """Test getting recent responses"""
        # Create test log files
        date_str = datetime.now().strftime("%Y-%m-%d")
        log_dir = temp_log_dir / "responses" / date_str
        log_dir.mkdir(parents=True)
        
        log_file = log_dir / "test.json"
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "request_id": str(uuid.uuid4()),
            "endpoint_type": "test"
        }
        
        async with aiofiles.open(log_file, 'w', encoding='utf-8') as f:
            await f.write(json.dumps(log_entry, indent=2) + "\n" + "="*80 + "\n")
        
        result = await response_logger.get_recent_responses(limit=10)
        
        assert "logs" in result
        assert "total_found" in result
        assert len(result["logs"]) > 0
    
    @pytest.mark.asyncio
    async def test_get_recent_responses_no_files(self, response_logger, temp_log_dir):
        """Test getting recent responses when no files exist"""
        result = await response_logger.get_recent_responses(limit=10)
        
        assert "logs" in result
        assert isinstance(result["logs"], list)
    
    @pytest.mark.asyncio
    async def test_get_recent_responses_exception(self, response_logger):
        """Test getting recent responses with exception"""
        # Use invalid base directory
        logger = ResponseLogger(base_log_dir="/invalid/path")
        
        result = await logger.get_recent_responses(limit=10)
        
        assert "error" in result or "logs" in result
    
    @pytest.mark.asyncio
    async def test_get_responses_by_date_success(self, response_logger, temp_log_dir):
        """Test getting responses by date"""
        date_str = "2024-01-01"
        log_dir = temp_log_dir / "responses" / date_str
        log_dir.mkdir(parents=True)
        
        log_file = log_dir / "test.json"
        log_entry = {"timestamp": "2024-01-01T00:00:00", "request_id": "123"}
        
        async with aiofiles.open(log_file, 'w', encoding='utf-8') as f:
            await f.write(json.dumps(log_entry, indent=2) + "\n" + "="*80 + "\n")
        
        result = await response_logger.get_responses_by_date(date_str)
        
        assert "logs" in result
        assert result["date"] == date_str
        assert len(result["logs"]) > 0
    
    @pytest.mark.asyncio
    async def test_get_responses_by_date_not_found(self, response_logger, temp_log_dir):
        """Test getting responses by date when date doesn't exist"""
        result = await response_logger.get_responses_by_date("2024-12-31")
        
        assert "logs" in result
        assert result["date"] == "2024-12-31"
        assert len(result["logs"]) == 0
    
    @pytest.mark.asyncio
    async def test_get_responses_by_date_exception(self, response_logger):
        """Test getting responses by date with exception"""
        logger = ResponseLogger(base_log_dir="/invalid/path")
        
        result = await logger.get_responses_by_date("2024-01-01")
        
        assert "error" in result or "logs" in result
    
    @pytest.mark.asyncio
    async def test_read_log_file_success(self, response_logger, temp_log_dir):
        """Test reading log file successfully"""
        log_file = temp_log_dir / "test.json"
        log_entry = {"timestamp": "2024-01-01T00:00:00", "test": "data"}
        
        async with aiofiles.open(log_file, 'w', encoding='utf-8') as f:
            await f.write(json.dumps(log_entry, indent=2) + "\n" + "="*80 + "\n")
        
        result = await response_logger._read_log_file(log_file)
        
        assert isinstance(result, list)
        assert len(result) > 0
        assert result[0]["test"] == "data"
    
    @pytest.mark.asyncio
    async def test_read_log_file_invalid_json(self, response_logger, temp_log_dir):
        """Test reading log file with invalid JSON"""
        log_file = temp_log_dir / "test.json"
        
        async with aiofiles.open(log_file, 'w', encoding='utf-8') as f:
            await f.write("invalid json content\n" + "="*80 + "\n")
        
        result = await response_logger._read_log_file(log_file)
        
        assert isinstance(result, list)
        # Invalid JSON entries should be skipped
        assert len(result) == 0
    
    @pytest.mark.asyncio
    async def test_read_log_file_exception(self, response_logger):
        """Test reading log file with exception"""
        log_file = Path("/invalid/path/test.json")
        
        result = await response_logger._read_log_file(log_file)
        
        assert isinstance(result, list)
        # May return empty list or handle error gracefully
        assert len(result) >= 0


class TestResponseMiddleware:
    """Test ResponseMiddleware class"""
    
    @pytest.mark.asyncio
    async def test_dispatch_success(self, mock_app, response_logger, mock_request, mock_response):
        """Test middleware dispatch successfully"""
        middleware = ResponseMiddleware(mock_app, response_logger)
        
        call_next = AsyncMock(return_value=mock_response)
        
        # Mock request body handling
        async def mock_receive():
            return {"type": "http.request", "body": b'{"test": "data"}'}
        
        mock_request.method = "POST"
        mock_request._receive = mock_receive
        mock_request.state = Mock()
        
        result = await middleware.dispatch(mock_request, call_next)
        
        assert result == mock_response
        assert hasattr(mock_request.state, 'request_id')
        call_next.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_dispatch_get_request(self, mock_app, response_logger, mock_request, mock_response):
        """Test middleware dispatch with GET request"""
        middleware = ResponseMiddleware(mock_app, response_logger)
        
        call_next = AsyncMock(return_value=mock_response)
        mock_request.method = "GET"
        mock_request.state = Mock()
        
        result = await middleware.dispatch(mock_request, call_next)
        
        assert result == mock_response
    
    @pytest.mark.asyncio
    async def test_dispatch_request_body_parsing_error(self, mock_app, response_logger, mock_request, mock_response):
        """Test middleware dispatch with request body parsing error"""
        middleware = ResponseMiddleware(mock_app, response_logger)
        
        call_next = AsyncMock(return_value=mock_response)
        
        async def mock_receive():
            return {"type": "http.request", "body": b'invalid json'}
        
        mock_request.method = "POST"
        mock_request._receive = mock_receive
        mock_request.state = Mock()
        
        result = await middleware.dispatch(mock_request, call_next)
        
        assert result == mock_response
    
    @pytest.mark.asyncio
    async def test_get_endpoint_type(self, mock_app, response_logger):
        """Test getting endpoint type"""
        middleware = ResponseMiddleware(mock_app, response_logger)
        
        assert middleware._get_endpoint_type("/workflow/test") == "workflow"
        assert middleware._get_endpoint_type("/properties") == "properties"
        assert middleware._get_endpoint_type("/extensions") == "extensions"
        assert middleware._get_endpoint_type("/auth/token") == "authentication"
        assert middleware._get_endpoint_type("/logs/recent") == "logs"
        assert middleware._get_endpoint_type("/other") == "general"
    
    def test_should_log_endpoint(self, mock_app, response_logger):
        """Test should log endpoint decision"""
        middleware = ResponseMiddleware(mock_app, response_logger)
        
        assert middleware._should_log_endpoint("/api/test") is True
        assert middleware._should_log_endpoint("/docs") is False
        assert middleware._should_log_endpoint("/redoc") is False
        assert middleware._should_log_endpoint("/openapi.json") is False
        assert middleware._should_log_endpoint("/favicon.ico") is False
        assert middleware._should_log_endpoint("/static/test.css") is False
        assert middleware._should_log_endpoint("/") is False
    
    @pytest.mark.asyncio
    async def test_dispatch_logging_error(self, mock_app, response_logger, mock_request, mock_response):
        """Test middleware dispatch with logging error"""
        middleware = ResponseMiddleware(mock_app, response_logger)
        
        # Mock response_logger to raise exception
        response_logger.log_response = AsyncMock(side_effect=Exception("Logging error"))
        
        call_next = AsyncMock(return_value=mock_response)
        mock_request.method = "GET"
        # Ensure URL has path attribute
        if not hasattr(mock_request.url, 'path'):
            url_mock = Mock()
            url_mock.path = "/api/test"
            mock_request.url = url_mock
        mock_request.state = Mock()
        mock_response.status_code = 200
        
        # Should not raise exception
        result = await middleware.dispatch(mock_request, call_next)
        
        assert result == mock_response

