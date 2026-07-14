"""Tests for shared exception handlers."""

import asyncio
import json

import pytest
from fastapi import FastAPI, HTTPException, Request
from unittest.mock import Mock

from middleware.exception_handlers import (
    app_error_handler,
    global_exception_handler,
    http_exception_handler,
    register_exception_handlers,
)
from middleware.exceptions import AppError, ValidationError


@pytest.fixture
def mock_request():
    request = Mock(spec=Request)
    request.method = "GET"
    request.url = Mock()
    request.url.path = "/test"
    return request


class TestExceptionHandlers:
    def test_http_exception_handler(self, mock_request):
        exc = HTTPException(status_code=404, detail="Not found")
        response = asyncio.run(http_exception_handler(mock_request, exc))
        data = json.loads(response.body.decode())
        assert response.status_code == 404
        assert data["detail"] == "Not found"
        assert data["status_code"] == 404

    def test_app_error_handler(self, mock_request):
        exc = ValidationError("invalid payload", client_message="Invalid request body")
        response = asyncio.run(app_error_handler(mock_request, exc))
        data = json.loads(response.body.decode())
        assert response.status_code == 400
        assert data["detail"] == "Invalid request body"

    def test_global_exception_handler_hides_internal_message(self, mock_request):
        exc = RuntimeError("database password leaked")
        response = asyncio.run(global_exception_handler(mock_request, exc))
        data = json.loads(response.body.decode())
        assert response.status_code == 500
        assert data["detail"] == "An unexpected error occurred"
        assert "database password" not in json.dumps(data)

    def test_register_exception_handlers(self):
        app = FastAPI()
        register_exception_handlers(app)
        assert HTTPException in app.exception_handlers
        assert Exception in app.exception_handlers
        assert AppError in app.exception_handlers
