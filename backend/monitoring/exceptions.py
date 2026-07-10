from __future__ import annotations

from typing import Any, Dict, Optional


class AppError(Exception):
    status_code: int = 500
    client_message: str = "An unexpected error occurred"

    def __init__(self, message: str, *, client_message: Optional[str] = None):
        super().__init__(message)
        self.message = message
        if client_message is not None:
            self.client_message = client_message


class NotFoundError(AppError):
    status_code = 404
    client_message = "Resource not found"


class ValidationError(AppError):
    status_code = 400
    client_message = "Invalid request"


class ConflictError(AppError):
    status_code = 409
    client_message = "Request conflicts with current state"


class ExternalServiceError(AppError):
    status_code = 502
    client_message = "External service error"


class DatabasePersistError(AppError):
    status_code = 500
    client_message = "Failed to save application state"


class AdobeRollbackDbSaveError(AppError):
    status_code = 500
    client_message = "Adobe Launch rollback completed, but saving status to the app failed."

    def __init__(self, message: str, adobe_result: Dict[str, Any]):
        super().__init__(message, client_message=message)
        self.adobe_result = adobe_result


class GtmRollbackDbSaveError(AppError):
    status_code = 500

    def __init__(self, message: str, gtm_result: Dict[str, Any]):
        super().__init__(message, client_message=message)
        self.gtm_result = gtm_result
