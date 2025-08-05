import pytest
from unittest.mock import Mock, patch, AsyncMock
import httpx
from app import (
    AdobeAuthService, AdobePropertyService, AdobeExtensionService, AdobeWorkflowService,
    CreatePropertyRequest, PropertyWithExtensionsRequest, ExtensionTemplate
)

class TestAdobeAuthService:
    """Test AdobeAuthService class"""
    
    @pytest.mark.asyncio
    async def test_get_access_token_success(self):
        """Test successful token retrieval"""
        with patch('app.httpx.AsyncClient') as mock_client:
            mock_response = Mock()
            mock_response.json.return_value = {
                "access_token": "test_token",
                "expires_in": 3600
            }
            mock_response.status_code = 200
            
            mock_client.return_value.__aenter__.return_value.post.return_value = mock_response
            
            token = await AdobeAuthService.get_access_token()
            
            assert token == "test_token"
    
    @pytest.mark.asyncio
    async def test_get_access_token_failure(self):
        """Test token retrieval failure"""
        with patch('app.httpx.AsyncClient') as mock_client:
            mock_response = Mock()
            mock_response.status_code = 401
            mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
                "Unauthorized", request=Mock(), response=mock_response
            )
            
            mock_client.return_value.__aenter__.return_value.post.return_value = mock_response
            
            with pytest.raises(httpx.HTTPStatusError):
                await AdobeAuthService.get_access_token()
    
    def test_is_token_valid_true(self):
        """Test token validation when token is valid"""
        with patch('app.AdobeAuthService._token_data', {'expires_at': 9999999999}):
            result = AdobeAuthService._is_token_valid()
            assert result is True
    
    def test_is_token_valid_false(self):
        """Test token validation when token is expired"""
        with patch('app.AdobeAuthService._token_data', {'expires_at': 0}):
            result = AdobeAuthService._is_token_valid()
            assert result is False
    
    @pytest.mark.asyncio
    async def test_fetch_new_token(self):
        """Test fetching new token"""
        with patch('app.httpx.AsyncClient') as mock_client:
            mock_response = Mock()
            mock_response.json.return_value = {
                "access_token": "new_token",
                "expires_in": 3600
            }
            mock_response.status_code = 200
            
            mock_client.return_value.__aenter__.return_value.post.return_value = mock_response
            
            token = await AdobeAuthService._fetch_new_token()
            
            assert token == "new_token"

class TestAdobePropertyService:
    """Test AdobePropertyService class"""
    
    def test_extract_brand_name_simple(self):
        """Test brand name extraction from simple domain"""
        result = AdobePropertyService._extract_brand_name("example.com")
        assert result == "Example"
    
    def test_extract_brand_name_with_subdomain(self):
        """Test brand name extraction from domain with subdomain"""
        result = AdobePropertyService._extract_brand_name("www.example.com")
        assert result == "Example"
    
    def test_extract_brand_name_with_path(self):
        """Test brand name extraction from domain with path"""
        result = AdobePropertyService._extract_brand_name("example.com/path")
        assert result == "Example"
    
    def test_extract_brand_name_complex(self):
        """Test brand name extraction from complex domain"""
        result = AdobePropertyService._extract_brand_name("sub.example-company.co.uk")
        assert result == "Example-company"
    
    def test_generate_property_name_web(self):
        """Test property name generation for web platform"""
        result = AdobePropertyService.generate_property_name("example.com", "web")
        assert result == "Example - Web"
    
    def test_generate_property_name_mobile(self):
        """Test property name generation for mobile platform"""
        result = AdobePropertyService.generate_property_name("example.com", "mobile")
        assert result == "Example - Mobile"
    
    @pytest.mark.asyncio
    async def test_create_property_success(self):
        """Test successful property creation"""
        with patch('app.AdobeAuthService.get_access_token') as mock_auth, \
             patch('app.httpx.AsyncClient') as mock_client:
            
            mock_auth.return_value = "test_token"
            
            mock_response = Mock()
            mock_response.json.return_value = {
                "data": {
                    "id": "test_property_id",
                    "attributes": {
                        "name": "Test Property",
                        "domains": ["example.com"],
                        "platform": "web"
                    }
                }
            }
            mock_response.status_code = 201
            
            mock_client.return_value.__aenter__.return_value.post.return_value = mock_response
            
            result = await AdobePropertyService.create_property("example.com", "web")
            
            assert result["data"]["id"] == "test_property_id"
            assert result["data"]["attributes"]["name"] == "Test Property"
    
    @pytest.mark.asyncio
    async def test_create_property_with_custom_name(self):
        """Test property creation with custom name"""
        with patch('app.AdobeAuthService.get_access_token') as mock_auth, \
             patch('app.httpx.AsyncClient') as mock_client:
            
            mock_auth.return_value = "test_token"
            
            mock_response = Mock()
            mock_response.json.return_value = {
                "data": {
                    "id": "test_property_id",
                    "attributes": {
                        "name": "Custom Property Name",
                        "domains": ["example.com"],
                        "platform": "web"
                    }
                }
            }
            mock_response.status_code = 201
            
            mock_client.return_value.__aenter__.return_value.post.return_value = mock_response
            
            result = await AdobePropertyService.create_property(
                "example.com", "web", custom_name="Custom Property Name"
            )
            
            assert result["data"]["attributes"]["name"] == "Custom Property Name"

class TestAdobeExtensionService:
    """Test AdobeExtensionService class"""
    
    def test_get_extension_templates(self):
        """Test getting extension templates"""
        templates = AdobeExtensionService.get_extension_templates()
        
        assert "adobe_client_data_layer" in templates
        assert "common_analytics_plugins" in templates
        
        # Check template structure
        template = templates["adobe_client_data_layer"]
        assert isinstance(template, ExtensionTemplate)
        assert template.name == "Adobe Client Data Layer"
        assert template.required is True
    
    @pytest.mark.asyncio
    async def test_create_extension_with_retry_success(self):
        """Test successful extension creation with retry"""
        with patch('app.AdobeExtensionService.create_extension') as mock_create:
            mock_create.return_value = Mock(
                extension_name="Test Extension",
                extension_id="test_extension_id",
                success=True
            )
            
            result = await AdobeExtensionService.create_extension_with_retry(
                "test_property_id", "adobe_client_data_layer"
            )
            
            assert result.success is True
            assert result.extension_id == "test_extension_id"
            mock_create.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_create_extension_with_retry_failure_then_success(self):
        """Test extension creation with retry after initial failure"""
        with patch('app.AdobeExtensionService.create_extension') as mock_create, \
             patch('app.asyncio.sleep') as mock_sleep:
            
            # First call fails, second succeeds
            mock_create.side_effect = [
                Mock(success=False, error_message="Temporary error"),
                Mock(success=True, extension_id="test_extension_id")
            ]
            
            result = await AdobeExtensionService.create_extension_with_retry(
                "test_property_id", "adobe_client_data_layer", max_retries=2
            )
            
            assert result.success is True
            assert mock_create.call_count == 2
            mock_sleep.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_create_extension_with_retry_max_failures(self):
        """Test extension creation with max retries exceeded"""
        with patch('app.AdobeExtensionService.create_extension') as mock_create:
            mock_create.return_value = Mock(
                success=False, 
                error_message="Persistent error"
            )
            
            result = await AdobeExtensionService.create_extension_with_retry(
                "test_property_id", "adobe_client_data_layer", max_retries=2
            )
            
            assert result.success is False
            assert mock_create.call_count == 3  # Initial + 2 retries
    
    @pytest.mark.asyncio
    async def test_create_extension_success(self):
        """Test successful extension creation"""
        with patch('app.AdobeAuthService.get_access_token') as mock_auth, \
             patch('app.httpx.AsyncClient') as mock_client:
            
            mock_auth.return_value = "test_token"
            
            mock_response = Mock()
            mock_response.json.return_value = {
                "data": {
                    "id": "test_extension_id",
                    "attributes": {
                        "name": "Test Extension",
                        "display_name": "Test Extension",
                        "version": "1.0.0"
                    }
                }
            }
            mock_response.status_code = 201
            
            mock_client.return_value.__aenter__.return_value.post.return_value = mock_response
            
            result = await AdobeExtensionService.create_extension(
                "test_property_id", "adobe_client_data_layer"
            )
            
            assert result.success is True
            assert result.extension_id == "test_extension_id"
            assert result.extension_name == "Test Extension"
    
    @pytest.mark.asyncio
    async def test_create_extension_failure(self):
        """Test extension creation failure"""
        with patch('app.AdobeAuthService.get_access_token') as mock_auth, \
             patch('app.httpx.AsyncClient') as mock_client:
            
            mock_auth.return_value = "test_token"
            
            mock_response = Mock()
            mock_response.status_code = 400
            mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
                "Bad Request", request=Mock(), response=mock_response
            )
            
            mock_client.return_value.__aenter__.return_value.post.return_value = mock_response
            
            result = await AdobeExtensionService.create_extension(
                "test_property_id", "invalid_extension"
            )
            
            assert result.success is False
            assert "Bad Request" in result.error_message
    
    @pytest.mark.asyncio
    async def test_create_extensions_batch_success(self):
        """Test successful batch extension creation"""
        with patch('app.AdobeExtensionService.create_extension') as mock_create:
            mock_create.side_effect = [
                Mock(success=True, extension_id="ext1", extension_name="Extension 1"),
                Mock(success=True, extension_id="ext2", extension_name="Extension 2"),
                Mock(success=False, error_message="Failed", extension_name="Extension 3")
            ]
            
            results = await AdobeExtensionService.create_extensions_batch(
                "test_property_id", 
                ["ext1", "ext2", "ext3"]
            )
            
            assert len(results) == 3
            assert results[0].success is True
            assert results[1].success is True
            assert results[2].success is False
    
    @pytest.mark.asyncio
    async def test_get_property_extensions_success(self):
        """Test successful property extensions retrieval"""
        with patch('app.AdobeAuthService.get_access_token') as mock_auth, \
             patch('app.httpx.AsyncClient') as mock_client:
            
            mock_auth.return_value = "test_token"
            
            mock_response = Mock()
            mock_response.json.return_value = {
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
            mock_response.status_code = 200
            
            mock_client.return_value.__aenter__.return_value.get.return_value = mock_response
            
            result = await AdobeExtensionService.get_property_extensions("test_property_id")
            
            assert len(result["data"]) == 2
            assert result["data"][0]["id"] == "ext1"
            assert result["data"][1]["id"] == "ext2"

class TestAdobeWorkflowService:
    """Test AdobeWorkflowService class"""
    
    @pytest.mark.asyncio
    async def test_create_property_with_extensions_success(self):
        """Test successful property creation with extensions"""
        with patch('app.AdobePropertyService.create_property') as mock_property, \
             patch('app.AdobeExtensionService.create_extensions_batch') as mock_extensions:
            
            # Mock property creation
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
            
            # Mock extension creation
            mock_extensions.return_value = [
                Mock(success=True, extension_id="ext1", extension_name="Extension 1"),
                Mock(success=True, extension_id="ext2", extension_name="Extension 2")
            ]
            
            result = await AdobeWorkflowService.create_property_with_extensions(
                domain="example.com",
                platform="web",
                property_name="Test Property",
                extension_types=["adobe_client_data_layer", "common_analytics_plugins"]
            )
            
            assert result["property"]["data"]["id"] == "test_property_id"
            assert len(result["extensions"]) == 2
            assert result["success"] is True
            assert "Property and extensions created successfully" in result["message"]
    
    @pytest.mark.asyncio
    async def test_create_property_with_extensions_property_failure(self):
        """Test property creation failure in workflow"""
        with patch('app.AdobePropertyService.create_property') as mock_property:
            mock_property.side_effect = Exception("Property creation failed")
            
            result = await AdobeWorkflowService.create_property_with_extensions(
                domain="example.com",
                platform="web"
            )
            
            assert result["success"] is False
            assert "Property creation failed" in result["message"]
            assert result["property"] is None
            assert result["extensions"] == []
    
    @pytest.mark.asyncio
    async def test_create_property_with_extensions_extension_failure(self):
        """Test extension creation failure in workflow"""
        with patch('app.AdobePropertyService.create_property') as mock_property, \
             patch('app.AdobeExtensionService.create_extensions_batch') as mock_extensions:
            
            # Mock successful property creation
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
            
            # Mock extension creation failure
            mock_extensions.side_effect = Exception("Extension creation failed")
            
            result = await AdobeWorkflowService.create_property_with_extensions(
                domain="example.com",
                platform="web"
            )
            
            assert result["success"] is False
            assert "Extension creation failed" in result["message"]
            assert result["property"]["data"]["id"] == "test_property_id"
            assert result["extensions"] == []

class TestRequestModels:
    """Test request models validation"""
    
    def test_create_property_request_valid(self):
        """Test valid CreatePropertyRequest"""
        request = CreatePropertyRequest(
            domain="example.com",
            platform="web",
            property_name="Test Property"
        )
        
        assert request.domain == "example.com"
        assert request.platform == "web"
        assert request.property_name == "Test Property"
    
    def test_create_property_request_invalid_domain(self):
        """Test CreatePropertyRequest with invalid domain"""
        with pytest.raises(ValueError):
            CreatePropertyRequest(
                domain="invalid-domain",
                platform="web"
            )
    
    def test_create_property_request_invalid_platform(self):
        """Test CreatePropertyRequest with invalid platform"""
        with pytest.raises(ValueError):
            CreatePropertyRequest(
                domain="example.com",
                platform="invalid"
            )
    
    def test_property_with_extensions_request_valid(self):
        """Test valid PropertyWithExtensionsRequest"""
        request = PropertyWithExtensionsRequest(
            domain="example.com",
            platform="web",
            property_name="Test Property",
            create_extensions=True,
            extension_types=["adobe_client_data_layer"]
        )
        
        assert request.domain == "example.com"
        assert request.platform == "web"
        assert request.create_extensions is True
        assert request.extension_types == ["adobe_client_data_layer"]
    
    def test_property_with_extensions_request_defaults(self):
        """Test PropertyWithExtensionsRequest defaults"""
        request = PropertyWithExtensionsRequest(domain="example.com")
        
        assert request.platform == "web"
        assert request.create_extensions is True
        assert request.extension_types == ["adobe_client_data_layer", "common_analytics_plugins"] 