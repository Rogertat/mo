import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, Mock
import json

class TestAuthEndpoints:
    """Test authentication endpoints"""
    
    def test_get_access_token_success(self, client: TestClient):
        """Test successful access token retrieval"""
        with patch('app.AdobeAuthService.get_access_token') as mock_auth:
            mock_auth.return_value = "test_token"
            
            response = client.post("/auth/token")
            
            assert response.status_code == 200
            data = response.json()
            assert data["access_token"] == "test_token"
            assert data["token_type"] == "bearer"
    
    def test_get_access_token_failure(self, client: TestClient):
        """Test access token retrieval failure"""
        with patch('app.AdobeAuthService.get_access_token') as mock_auth:
            mock_auth.side_effect = Exception("Auth failed")
            
            response = client.post("/auth/token")
            
            assert response.status_code == 500
            data = response.json()
            assert "error" in data
    
    def test_token_status_valid(self, client: TestClient):
        """Test token status when token is valid"""
        with patch('app.AdobeAuthService._is_token_valid') as mock_valid:
            mock_valid.return_value = True
            
            response = client.get("/token/status")
            
            assert response.status_code == 200
            data = response.json()
            assert data["valid"] is True
    
    def test_token_status_invalid(self, client: TestClient):
        """Test token status when token is invalid"""
        with patch('app.AdobeAuthService._is_token_valid') as mock_valid:
            mock_valid.return_value = False
            
            response = client.get("/token/status")
            
            assert response.status_code == 200
            data = response.json()
            assert data["valid"] is False

class TestPropertyEndpoints:
    """Test property management endpoints"""
    
    def test_create_property_success(self, client: TestClient):
        """Test successful property creation"""
        with patch('app.AdobePropertyService.create_property') as mock_property:
            mock_property.return_value = {
                "data": {
                    "id": "test_property_id",
                    "attributes": {
                        "name": "Test Property",
                        "domains": ["example.com"],
                        "platform": "web"
                    }
                }
            }
            
            request_data = {
                "domain": "example.com",
                "platform": "web",
                "property_name": "Test Property"
            }
            
            response = client.post("/properties", json=request_data)
            
            assert response.status_code == 201
            data = response.json()
            assert data["data"]["id"] == "test_property_id"
            assert data["data"]["attributes"]["name"] == "Test Property"
    
    def test_create_property_invalid_domain(self, client: TestClient):
        """Test property creation with invalid domain"""
        request_data = {
            "domain": "invalid-domain",
            "platform": "web"
        }
        
        response = client.post("/properties", json=request_data)
        
        assert response.status_code == 422  # Validation error
    
    def test_create_property_invalid_platform(self, client: TestClient):
        """Test property creation with invalid platform"""
        request_data = {
            "domain": "example.com",
            "platform": "invalid"
        }
        
        response = client.post("/properties", json=request_data)
        
        assert response.status_code == 422  # Validation error
    
    def test_create_property_with_company_id(self, client: TestClient):
        """Test property creation with company ID"""
        with patch('app.AdobePropertyService.create_property') as mock_property:
            mock_property.return_value = {
                "data": {
                    "id": "test_property_id",
                    "attributes": {
                        "name": "Test Property",
                        "domains": ["example.com"],
                        "platform": "web"
                    }
                }
            }
            
            request_data = {
                "data": {
                    "type": "properties",
                    "attributes": {
                        "name": "Test Property",
                        "domains": ["example.com"],
                        "platform": "web"
                    }
                }
            }
            
            response = client.post("/companies/test_company_id/properties", json=request_data)
            
            assert response.status_code == 201
            data = response.json()
            assert data["data"]["id"] == "test_property_id"

class TestExtensionEndpoints:
    """Test extension management endpoints"""
    
    def test_create_single_extension_success(self, client: TestClient):
        """Test successful single extension creation"""
        with patch('app.AdobeExtensionService.create_extension') as mock_extension:
            mock_extension.return_value = Mock(
                extension_name="Test Extension",
                extension_id="test_extension_id",
                success=True,
                error_message=None
            )
            
            response = client.post("/properties/test_property_id/extensions/adobe_client_data_layer")
            
            assert response.status_code == 201
            data = response.json()
            assert data["extension_name"] == "Test Extension"
            assert data["extension_id"] == "test_extension_id"
            assert data["success"] is True
    
    def test_create_single_extension_failure(self, client: TestClient):
        """Test single extension creation failure"""
        with patch('app.AdobeExtensionService.create_extension') as mock_extension:
            mock_extension.return_value = Mock(
                extension_name="Test Extension",
                extension_id=None,
                success=False,
                error_message="Extension creation failed"
            )
            
            response = client.post("/properties/test_property_id/extensions/invalid_extension")
            
            assert response.status_code == 201
            data = response.json()
            assert data["success"] is False
            assert "Extension creation failed" in data["error_message"]
    
    def test_create_extensions_batch_success(self, client: TestClient):
        """Test successful batch extension creation"""
        with patch('app.AdobeExtensionService.create_extensions_batch') as mock_batch:
            mock_batch.return_value = [
                Mock(success=True, extension_id="ext1", extension_name="Extension 1"),
                Mock(success=True, extension_id="ext2", extension_name="Extension 2")
            ]
            
            request_data = {
                "extension_types": ["adobe_client_data_layer", "common_analytics_plugins"]
            }
            
            response = client.post("/properties/test_property_id/extensions/batch", json=request_data)
            
            assert response.status_code == 201
            data = response.json()
            assert data["property_id"] == "test_property_id"
            assert data["total_requested"] == 2
            assert data["successful"] == 2
            assert data["failed"] == 0
            assert len(data["results"]) == 2
    
    def test_create_all_default_extensions(self, client: TestClient):
        """Test creating all default extensions"""
        with patch('app.AdobeExtensionService.create_extensions_batch') as mock_batch:
            mock_batch.return_value = [
                Mock(success=True, extension_id="ext1", extension_name="Extension 1"),
                Mock(success=True, extension_id="ext2", extension_name="Extension 2")
            ]
            
            response = client.post("/properties/test_property_id/extensions/all")
            
            assert response.status_code == 201
            data = response.json()
            assert data["property_id"] == "test_property_id"
            assert data["successful"] == 2
    
    def test_get_property_extensions_success(self, client: TestClient):
        """Test successful property extensions retrieval"""
        with patch('app.AdobeExtensionService.get_property_extensions') as mock_get:
            mock_get.return_value = {
                "data": [
                    {
                        "id": "ext1",
                        "attributes": {
                            "name": "Extension 1",
                            "display_name": "Extension 1"
                        }
                    },
                    {
                        "id": "ext2",
                        "attributes": {
                            "name": "Extension 2",
                            "display_name": "Extension 2"
                        }
                    }
                ]
            }
            
            response = client.get("/properties/test_property_id/extensions")
            
            assert response.status_code == 200
            data = response.json()
            assert len(data["data"]) == 2
            assert data["data"][0]["id"] == "ext1"
            assert data["data"][1]["id"] == "ext2"
    
    def test_get_available_extension_templates(self, client: TestClient):
        """Test getting available extension templates"""
        with patch('app.AdobeExtensionService.get_extension_templates') as mock_templates:
            mock_templates.return_value = {
                "adobe_client_data_layer": Mock(
                    name="Adobe Client Data Layer",
                    delegate_descriptor_id="test_id",
                    extension_package_id="test_package",
                    settings="{}",
                    description="Test description",
                    required=True
                )
            }
            
            response = client.get("/extensions/templates")
            
            assert response.status_code == 200
            data = response.json()
            assert "adobe_client_data_layer" in data["templates"]

class TestWorkflowEndpoints:
    """Test workflow endpoints"""
    
    def test_create_property_with_extensions_workflow_success(self, client: TestClient):
        """Test successful property with extensions workflow"""
        with patch('app.AdobeWorkflowService.create_property_with_extensions') as mock_workflow:
            mock_workflow.return_value = {
                "property": {
                    "data": {
                        "id": "test_property_id",
                        "attributes": {
                            "name": "Test Property",
                            "domains": ["example.com"],
                            "platform": "web"
                        }
                    }
                },
                "extensions": [
                    Mock(success=True, extension_id="ext1", extension_name="Extension 1"),
                    Mock(success=True, extension_id="ext2", extension_name="Extension 2")
                ],
                "summary": {
                    "property_created": True,
                    "extensions_created": 2,
                    "extensions_failed": 0
                },
                "success": True,
                "message": "Property and extensions created successfully"
            }
            
            request_data = {
                "domain": "example.com",
                "platform": "web",
                "property_name": "Test Property",
                "create_extensions": True,
                "extension_types": ["adobe_client_data_layer", "common_analytics_plugins"]
            }
            
            response = client.post("/workflow/property-with-extensions", json=request_data)
            
            assert response.status_code == 201
            data = response.json()
            assert data["success"] is True
            assert data["property"]["data"]["id"] == "test_property_id"
            assert len(data["extensions"]) == 2
            assert "Property and extensions created successfully" in data["message"]
    
    def test_create_property_with_extensions_workflow_failure(self, client: TestClient):
        """Test property with extensions workflow failure"""
        with patch('app.AdobeWorkflowService.create_property_with_extensions') as mock_workflow:
            mock_workflow.return_value = {
                "property": None,
                "extensions": [],
                "summary": {
                    "property_created": False,
                    "extensions_created": 0,
                    "extensions_failed": 0
                },
                "success": False,
                "message": "Property creation failed"
            }
            
            request_data = {
                "domain": "example.com",
                "platform": "web"
            }
            
            response = client.post("/workflow/property-with-extensions", json=request_data)
            
            assert response.status_code == 201
            data = response.json()
            assert data["success"] is False
            assert data["property"] is None
            assert "Property creation failed" in data["message"]
    
    def test_create_property_with_extensions_adobe_format(self, client: TestClient):
        """Test property with extensions workflow in Adobe format"""
        with patch('app.AdobeWorkflowService.create_property_with_extensions') as mock_workflow:
            mock_workflow.return_value = {
                "property": {
                    "data": {
                        "id": "test_property_id",
                        "attributes": {
                            "name": "Test Property",
                            "domains": ["example.com"],
                            "platform": "web"
                        }
                    }
                },
                "extensions": [],
                "summary": {
                    "property_created": True,
                    "extensions_created": 0,
                    "extensions_failed": 0
                },
                "success": True,
                "message": "Property created successfully"
            }
            
            request_data = {
                "data": {
                    "type": "properties",
                    "attributes": {
                        "name": "Test Property",
                        "domains": ["example.com"],
                        "platform": "web"
                    }
                },
                "create_extensions": True,
                "extension_types": ["adobe_client_data_layer"]
            }
            
            response = client.post("/workflow/companies/test_company_id/property-with-extensions", json=request_data)
            
            assert response.status_code == 201
            data = response.json()
            assert data["success"] is True
            assert data["property"]["data"]["id"] == "test_property_id"

class TestLoggingEndpoints:
    """Test logging endpoints"""
    
    def test_get_recent_logs(self, client: TestClient):
        """Test getting recent logs"""
        with patch('app.file_manager.get_recent_logs') as mock_logs:
            mock_logs.return_value = [
                "2024-01-01 10:00:00 - INFO: Test log 1",
                "2024-01-01 10:01:00 - INFO: Test log 2"
            ]
            
            response = client.get("/logs/recent?lines=10")
            
            assert response.status_code == 200
            data = response.json()
            assert "logs" in data
            assert len(data["logs"]) == 2
    
    def test_get_recent_response_logs(self, client: TestClient):
        """Test getting recent response logs"""
        with patch('app.response_logger.get_recent_logs') as mock_logs:
            mock_logs.return_value = [
                {"timestamp": "2024-01-01 10:00:00", "method": "GET", "path": "/test", "status_code": 200},
                {"timestamp": "2024-01-01 10:01:00", "method": "POST", "path": "/test", "status_code": 201}
            ]
            
            response = client.get("/logs/responses/recent?limit=5")
            
            assert response.status_code == 200
            data = response.json()
            assert "logs" in data
            assert len(data["logs"]) == 2
    
    def test_get_response_logs_by_date(self, client: TestClient):
        """Test getting response logs by date"""
        with patch('app.response_logger.get_logs_by_date') as mock_logs:
            mock_logs.return_value = [
                {"timestamp": "2024-01-01 10:00:00", "method": "GET", "path": "/test", "status_code": 200}
            ]
            
            response = client.get("/logs/responses/2024-01-01")
            
            assert response.status_code == 200
            data = response.json()
            assert "logs" in data
            assert len(data["logs"]) == 1

class TestRootEndpoint:
    """Test root endpoint"""
    
    def test_root_endpoint(self, client: TestClient):
        """Test root endpoint"""
        response = client.get("/")
        
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert "Adobe AEP Integration Service" in data["message"]

class TestErrorHandling:
    """Test error handling"""
    
    def test_global_exception_handler(self, client: TestClient):
        """Test global exception handler"""
        with patch('app.AdobeAuthService.get_access_token') as mock_auth:
            mock_auth.side_effect = Exception("Test exception")
            
            response = client.post("/auth/token")
            
            assert response.status_code == 500
            data = response.json()
            assert "detail" in data
            assert "An unexpected error occurred" in data["detail"]
    
    def test_http_exception_handler(self, client: TestClient):
        """Test HTTP exception handler"""
        # This would be tested by endpoints that raise HTTPException
        # For now, we'll test with a non-existent endpoint
        response = client.get("/nonexistent")
        
        assert response.status_code == 404
        data = response.json()
        assert "detail" in data

class TestMiddleware:
    """Test middleware functionality"""
    
    def test_request_id_middleware(self, client: TestClient):
        """Test request ID middleware"""
        response = client.get("/")
        
        # The middleware should add request ID logging
        # We can't directly test the logging, but we can ensure the request completes
        assert response.status_code == 200
    
    def test_response_logging_middleware(self, client: TestClient):
        """Test response logging middleware"""
        with patch('app.response_logger.log_response') as mock_log:
            response = client.get("/")
            
            # The middleware should log the response
            # We can't directly test the logging, but we can ensure the request completes
            assert response.status_code == 200 