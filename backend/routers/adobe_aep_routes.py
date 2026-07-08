from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, Header
from sqlmodel import Session, select
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, validator
import httpx
import asyncio
from datetime import datetime, timedelta
import re
import logging
import json
from pathlib import Path

from database import get_db
from models import AutotagDB, ProjectDB
from schemas import Autotag

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/adobe", tags=["Adobe AEP Integration"])

# ============================================================================
# CONSTANTS - Addressing repeated literals issue
# ============================================================================

# URL and API Constants
REACTOR_BASE_URL = "https://reactor.adobe.io"
IMS_URL = "https://ims-na1.adobelogin.com/ims/token/v2"

# Request Header Constants
ACCEPT_HEADER = "application/vnd.api+json;revision=1"
CONTENT_TYPE_HEADER = "application/vnd.api+json"

# Field Description Constants
AUTOTAG_CONFIG_ID_DESC = "Autotag configuration ID to use"
DATA_ELEMENT_NAME_DESC = "Name of the data element"
DATA_ELEMENT_ENABLED_DESC = "Whether the data element is enabled"
CLEAN_TEXT_DESC = "Whether to clean text"
FORCE_LOWERCASE_DESC = "Whether to force lowercase"
STORAGE_DURATION_DESC = "Storage duration"
DEFAULT_VALUE_DESC = "Default value"
DELEGATE_DESCRIPTOR_ID_DESC = "Delegate descriptor ID"
JSON_SETTINGS_DESC = "JSON string containing settings"
EXTENSION_ID_LINK_DESC = "Extension ID to link to"

# Adobe API Field Constants
BEARER_TOKEN_DESC = "Adobe Bearer/Access Token"
API_KEY_DESC = "Adobe API Key / Client ID"
IMS_ORG_DESC = "Adobe IMS Organization ID"

# Validation Constants
BEARER_TOKEN_EMPTY_ERROR = 'Bearer token cannot be empty'
BEARER_PREFIX = 'Bearer '
IMS_ORG_EMPTY_ERROR = 'IMS Organization ID cannot be empty'
DOMAIN_REGEX = r'^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'

# Response Constants
HIDDEN_VALUE = "***HIDDEN***"
TOKEN_SUCCESS_MESSAGE = "Token retrieved successfully"

# Adobe Delegate Descriptor Constants
DATALAYER_COMPUTED_STATE_DESC = "gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state"
CORE_PAGE_INFO_DESC = "core::dataElements::page-info"

# Log Message Constants
EXTENSION_CREATION_SUCCESS = "🔧 CREATE NEW EXTENSIONS - LOG CREATION SUCCESS"

# Error Message Constants
AUTOTAG_CONFIG_NOT_FOUND = "Autotag configuration not found"

# Comprehensive Pydantic Models for Adobe AEP API
class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    expires_in: int

# Rule Models
class RuleAttributes(BaseModel):
    name: str
    enabled: bool = True

class RuleRequest(BaseModel):
    attributes: RuleAttributes
    type: str = "rules"

class RuleData(BaseModel):
    data: RuleRequest

class PropertyAttributes(BaseModel):
    name: str
    domains: List[str]
    platform: str = "web"

class PropertyRequest(BaseModel):
    attributes: PropertyAttributes
    type: str = "properties"

class PropertyData(BaseModel):
    data: PropertyRequest

class PropertyResponseAttributes(BaseModel):
    id: str
    name: str
    domains: List[str]
    platform: str
    token: str
    created_at: str
    updated_at: str
    enabled: bool
    development: bool
    created_by_email: str
    created_by_display_name: str
    updated_by_email: str
    updated_by_display_name: str
    undefined_vars_return_empty: bool
    rule_component_sequencing_enabled: bool

class PropertyResponse(BaseModel):
    data: Dict[str, Any]

class CreatePropertyRequest(BaseModel):
    domain: str = Field(..., description="Domain name (e.g., demo.xerago.com)")
    platform: str = Field(default="web", description="Platform type: web or mobile")
    property_name: Optional[str] = Field(None, description="Custom property name (optional)")
    autotag_config_id: Optional[int] = Field(None, description=AUTOTAG_CONFIG_ID_DESC)
    
    @validator('domain')
    def validate_domain(cls, v):
        if not v or not re.match(DOMAIN_REGEX, v):
            raise ValueError('Invalid domain format')
        return v.lower().strip()
    
    @validator('platform')
    def validate_platform(cls, v):
        if v.lower() not in ['web', 'mobile']:
            raise ValueError('Platform must be either "web" or "mobile"')
        return v.lower()

class AdobeFormatPropertyRequest(BaseModel):
    data: PropertyRequest

# Pydantic Models for Dynamic Property Creation
class DynamicPropertyParams(BaseModel):
    bearer_token: str = Field(..., description=BEARER_TOKEN_DESC)
    api_key: str = Field(..., description=API_KEY_DESC)
    ims_org: str = Field(..., description=IMS_ORG_DESC)
    
    @validator('bearer_token')
    def validate_bearer_token(cls, v):
        if not v.strip():
            raise ValueError(BEARER_TOKEN_EMPTY_ERROR)
        return v.replace(BEARER_PREFIX, '').strip()
    
    @validator('ims_org')
    def validate_ims_org(cls, v):
        if not v.strip():
            raise ValueError(IMS_ORG_EMPTY_ERROR)
        return v.strip()

class DynamicPropertyRequest(BaseModel):
    bearer_token: str = Field(..., description=BEARER_TOKEN_DESC)
    api_key: str = Field(..., description=API_KEY_DESC) 
    ims_org: str = Field(..., description=IMS_ORG_DESC)
    
    domain: str = Field(..., description="Domain name (e.g., demo.xerago.com)")
    platform: str = Field(default="web", description="Platform type: web or mobile")
    property_name: Optional[str] = Field(None, description="Custom property name (optional)")
    
    @validator('bearer_token')
    def validate_bearer_token(cls, v):
        if not v.strip():
            raise ValueError(BEARER_TOKEN_EMPTY_ERROR)
        return v.replace(BEARER_PREFIX, '').strip()
    
    @validator('domain')
    def validate_domain(cls, v):
        if not v or not re.match(DOMAIN_REGEX, v):
            raise ValueError('Invalid domain format')
        return v.lower().strip()
    
    @validator('platform')
    def validate_platform(cls, v):
        if v.lower() not in ['web', 'mobile']:
            raise ValueError('Platform must be either "web" or "mobile"')
        return v.lower()
    
    @validator('ims_org')
    def validate_ims_org(cls, v):
        if not v.strip():
            raise ValueError(IMS_ORG_EMPTY_ERROR)
        return v.strip()

class DynamicAdobeFormatPropertyRequest(BaseModel):
    bearer_token: str = Field(..., description=BEARER_TOKEN_DESC)
    api_key: str = Field(..., description=API_KEY_DESC)
    ims_org: str = Field(..., description=IMS_ORG_DESC)
    
    data: PropertyRequest
    
    @validator('bearer_token')
    def validate_bearer_token(cls, v):
        if not v.strip():
            raise ValueError(BEARER_TOKEN_EMPTY_ERROR)
        return v.replace(BEARER_PREFIX, '').strip()
    
    @validator('ims_org')
    def validate_ims_org(cls, v):
        if not v.strip():
            raise ValueError(IMS_ORG_EMPTY_ERROR)
        return v.strip()

class PropertyWithExtensionsRequest(BaseModel):
    domain: str = Field(..., description="Domain name")
    platform: str = Field(default="web", description="Platform type")
    property_name: Optional[str] = Field(None, description="Custom property name")
    autotag_config_id: int = Field(..., description=AUTOTAG_CONFIG_ID_DESC)
    create_extensions: bool = Field(default=True, description="Create default extensions")
    extension_types: List[str] = Field(
        default=["adobe_client_data_layer", "common_analytics_plugins"],
        description="Extension types to create"
    )

class AdobeFormatWithExtensionsRequest(BaseModel):
    data: PropertyRequest
    autotag_config_id: int = Field(..., description=AUTOTAG_CONFIG_ID_DESC)
    create_extensions: bool = Field(default=True, description="Automatically create default extensions")
    extension_types: Optional[List[str]] = Field(
        default=["adobe_client_data_layer", "common_analytics_plugins"], 
        description="List of extension types to create"
    )

class PropertyWithExtensionsResponse(BaseModel):
    property: Dict[str, Any]
    extensions: List[Dict[str, Any]]
    summary: Dict[str, Any]
    success: bool
    message: str

# Extension Models
class ExtensionTemplate(BaseModel):
    name: str
    delegate_descriptor_id: str
    extension_package_id: str
    settings: str
    description: str = ""
    required: bool = True

class ExtensionCreationResult(BaseModel):
    extension_name: str
    extension_id: Optional[str] = None
    success: bool
    error_message: Optional[str] = None

class ExtensionBatchRequest(BaseModel):
    extension_types: List[str] = Field(default=["adobe_client_data_layer", "common_analytics_plugins"], 
                                     description="List of extension types to create")

class ExtensionBatchResponse(BaseModel):
    property_id: str
    total_requested: int
    successful: int
    failed: int
    results: List[ExtensionCreationResult]
    success: bool

# In-memory token storage (in production, use Redis or database)
token_storage: Dict[str, Any] = {}

# Pydantic Models for Dynamic Token Request
class TokenRequestParams(BaseModel):
    ims: str = Field(
        default="https://ims-na1.adobelogin.com", 
        description="IMS URL (default: https://ims-na1.adobelogin.com)"
    )
    api_key: str = Field(..., description=API_KEY_DESC)
    client_secret: str = Field(..., description="Adobe Client Secret")
    scopes: str = Field(
        default="AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
        description="OAuth Scopes (default: standard Adobe scopes)"
    )
    
    @validator('ims')
    def validate_ims(cls, v):
        if not v.startswith('http'):
            raise ValueError('IMS URL must start with http or https')
        return v.rstrip('/')
    
    @validator('scopes')
    def validate_scopes(cls, v):
        if not v.strip():
            raise ValueError('Scopes cannot be empty')
        return v.strip()


class ReactorListPropertiesBody(BaseModel):
    access_token: str = Field(..., description=BEARER_TOKEN_DESC)
    api_key: str = Field(..., description=API_KEY_DESC)
    ims_org: str = Field(..., description=IMS_ORG_DESC)


class AdobeAuthService:
    @staticmethod
    async def get_access_token(autotag_config: AutotagDB) -> str:
        """Get access token using autotag configuration"""
        if AdobeAuthService._is_token_valid(autotag_config.id):
            return token_storage[f"token_{autotag_config.id}"]["access_token"]
        
        return await AdobeAuthService._fetch_new_token(autotag_config)
    
    @staticmethod
    async def get_access_token_dynamic(token_params: TokenRequestParams) -> str:
        """Get access token using dynamic parameters from client"""
        token_key = f"dynamic_token_{token_params.api_key}"
        
        if AdobeAuthService._is_dynamic_token_valid(token_key):
            return token_storage[token_key]["access_token"]
        
        return await AdobeAuthService._fetch_new_token_dynamic(token_params)
    
    @staticmethod
    def _is_token_valid(config_id: int) -> bool:
        """Check if stored token is still valid"""
        token_key = f"token_{config_id}"
        if token_key not in token_storage:
            return False
        
        expires_at = token_storage[token_key].get("expires_at")
        if not expires_at:
            return False
        
        return datetime.now() < expires_at
    
    @staticmethod
    def _is_dynamic_token_valid(token_key: str) -> bool:
        """Check if stored dynamic token is still valid"""
        if token_key not in token_storage:
            return False
        
        expires_at = token_storage[token_key].get("expires_at")
        if not expires_at:
            return False
        
        return datetime.now() < expires_at
    
    @staticmethod
    async def _fetch_new_token(autotag_config: AutotagDB) -> str:
        """Fetch new token from Adobe IMS"""
        params = {
            "grant_type": "client_credentials",
            "client_id": autotag_config.client_id,
            "client_secret": autotag_config.client_secret,
            "scope": autotag_config.scopes
        }
        
        ims_url = "https://ims-na1.adobelogin.com/ims/token/v2"
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                ims_url,
                params=params,
                headers={"Content-Type": "application/x-www-form-urlencoded"}
            )
            
            if response.status_code != 200:
                raise HTTPException(
                    status_code=401,
                    detail=f"OAuth authentication failed: {response.text}"
                )
            
            token_data = response.json()
            
            # Store token with expiration
            expires_at = datetime.now() + timedelta(seconds=token_data["expires_in"] - 300)
            token_key = f"token_{autotag_config.id}"
            token_storage[token_key] = {
                "access_token": token_data["access_token"],
                "token_type": token_data["token_type"],
                "expires_in": token_data["expires_in"],
                "expires_at": expires_at
            }
            
            return token_data["access_token"]
    
    @staticmethod
    async def _fetch_new_token_dynamic(token_params: TokenRequestParams) -> str:
        """Fetch new token from Adobe IMS using dynamic parameters (IMS token v3, form body per AEP Postman)."""
        form_body = {
            "grant_type": "client_credentials",
            "client_id": token_params.api_key,
            "client_secret": token_params.client_secret,
            "scope": token_params.scopes,
        }
        ims_token_url = f"{token_params.ims}/ims/token/v3"
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                ims_token_url,
                data=form_body,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            if response.status_code != 200:
                raise HTTPException(
                    status_code=401,
                    detail=f"OAuth authentication failed: {response.text}",
                )
            
            token_data = response.json()
            
            # Store token with expiration
            expires_at = datetime.now() + timedelta(seconds=token_data["expires_in"] - 300)
            token_key = f"dynamic_token_{token_params.api_key}"
            token_storage[token_key] = {
                "access_token": token_data["access_token"],
                "token_type": token_data["token_type"],
                "expires_in": token_data["expires_in"],
                "expires_at": expires_at,
                "client_id": token_params.api_key,
                "ims": token_params.ims
            }
            
            return token_data["access_token"]

class AdobePropertyService:
    @staticmethod
    def _extract_brand_name(domain: str) -> str:
        """Extract brand name from domain"""
        domain = re.sub(r'^https?://', '', domain)
        domain = re.sub(r'^www\.', '', domain)
        domain_parts = domain.split('.')
        
        if len(domain_parts) >= 2:
            if len(domain_parts) > 2:
                common_subdomains = ['www', 'api', 'app', 'admin', 'portal', 'demo']
                if domain_parts[0].lower() in common_subdomains:
                    brand_name = domain_parts[1]
                else:
                    brand_name = domain_parts[0]
            else:
                brand_name = domain_parts[0]
        else:
            brand_name = domain_parts[0]
        
        brand_name = re.sub(r'[^a-zA-Z0-9]', '', brand_name)
        return brand_name.capitalize()
    
    @staticmethod
    def generate_property_name(domain: str, platform: str = "web") -> str:
        """Generate property name with format: 01|domain|platform"""
        clean_domain = re.sub(r'^https?://', '', domain)
        clean_domain = re.sub(r'^www\.', '', clean_domain)
        clean_domain = clean_domain.split('/')[0]
        
        return f"01|{clean_domain}|{platform}"
    
    @staticmethod
    async def create_property(
        domain: str, 
        platform: str, 
        autotag_config: AutotagDB,
        custom_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """Create a new property in Adobe AEP using autotag configuration"""
        logger.info(f"Creating property for domain: {domain}, platform: {platform}")
        
        access_token = await AdobeAuthService.get_access_token(autotag_config)
        
        property_name = custom_name or AdobePropertyService.generate_property_name(domain, platform)
        
        # Clean domain before sending to Adobe API
        from autotag_main import AutotagService
        clean_domain = AutotagService.clean_domain(domain)
        
        property_data = {
            "data": {
                "attributes": {
                    "name": property_name,
                    "domains": [clean_domain],
                    "platform": platform
                },
                "type": "properties"
            }
        }
        
        headers = {
            "Accept": ACCEPT_HEADER,
            "Content-Type": CONTENT_TYPE_HEADER,
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": autotag_config.client_id,
            "X-Gw-Ims-Org-Id": autotag_config.ims
        }
        
        url = f"https://reactor.adobe.io/companies/{autotag_config.company_id}/properties"
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                url,
                json=property_data,
                headers=headers
            )
            
            if response.status_code not in [200, 201]:
                logger.error(f"❌ Property creation failed - Status: {response.status_code}, Response: {response.text}")
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Property creation failed: {response.text}"
                )
            
            response_data = response.json()
            property_id = response_data.get("data", {}).get("id")
            property_token = response_data.get("data", {}).get("attributes", {}).get("token")
            created_at = response_data.get("data", {}).get("attributes", {}).get("created_at")
            
            #  LOG CREATION FOR NEW PROPERTY
            logger.info("=" * 80)
            logger.info("CREATE NEW PROPERTY - LOG CREATION SUCCESS")
            logger.info("=" * 80)
            logger.info(f" Property ID: {property_id}")
            logger.info(f"📝 Property Name: {property_name}")
            logger.info(f"🌐 Domain: {domain}")
            logger.info(f"📱 Platform: {platform}")
            logger.info(f"🎫 Property Token: {property_token}")
            logger.info(f"⏰ Created At: {created_at}")
            logger.info(f"🏢 Company ID: {autotag_config.company_id}")
            logger.info(f"Property URL: https://experience.adobe.com/#/@{autotag_config.ims}/launch/properties/{property_id}")
            logger.info("=" * 80)
            
            return response_data
    
    @staticmethod
    async def create_property_dynamic(
        domain: str, 
        platform: str, 
        company_id: str,
        bearer_token: str,
        api_key: str,
        ims_org: str,
        custom_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """Create a new property in Adobe AEP using dynamic parameters"""
        logger.info(f"Creating property with dynamic params for domain: {domain}, platform: {platform}")
        
        property_name = custom_name or AdobePropertyService.generate_property_name(domain, platform)
        
        # Clean domain before sending to Adobe API
        from autotag_main import AutotagService
        clean_domain = AutotagService.clean_domain(domain)
        
        property_data = {
            "data": {
                "attributes": {
                    "name": property_name,
                    "domains": [clean_domain],
                    "platform": platform
                },
                "type": "properties"
            }
        }
        
        headers = {
            "Accept": ACCEPT_HEADER,
            "Content-Type": CONTENT_TYPE_HEADER,
            "Authorization": f"Bearer {bearer_token}",
            "X-Api-Key": api_key,
            "X-Gw-Ims-Org-Id": ims_org
        }
        
        url = f"https://reactor.adobe.io/companies/{company_id}/properties"
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                url,
                json=property_data,
                headers=headers
            )
            
            if response.status_code not in [200, 201]:
                logger.error(f"❌ Property creation failed - Status: {response.status_code}, Response: {response.text}")
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Property creation failed: {response.text}"
                )
            
            response_data = response.json()
            property_id = response_data.get("data", {}).get("id")
            property_token = response_data.get("data", {}).get("attributes", {}).get("token")
            created_at = response_data.get("data", {}).get("attributes", {}).get("created_at")
            
            #  LOG CREATION FOR NEW PROPERTY (Dynamic)
            logger.info("=" * 80)
            logger.info("CREATE NEW PROPERTY (DYNAMIC) - LOG CREATION SUCCESS")
            logger.info("=" * 80)
            logger.info(f" Property ID: {property_id}")
            logger.info(f"📝 Property Name: {property_name}")
            logger.info(f"🌐 Domain: {domain}")
            logger.info(f"📱 Platform: {platform}")
            logger.info(f"🎫 Property Token: {property_token}")
            logger.info(f"⏰ Created At: {created_at}")
            logger.info(f"🏢 Company ID: {company_id}")
            logger.info(f"🔑 API Key: {api_key}")
            logger.info(f"IMS Org: {ims_org}")
            logger.info(f"Property URL: https://experience.adobe.com/#/@{ims_org}/launch/properties/{property_id}")
            logger.info("=" * 80)
            
            return response_data

class AdobeExtensionService:
    EXTENSION_TEMPLATES = {
        "adobe_client_data_layer": ExtensionTemplate(
            name="Adobe Client Data Layer",
            delegate_descriptor_id="gcoe-adobe-client-data-layer::extensionConfiguration::config",
            extension_package_id="EP6e4c031a8b7640d7ac3fab013fa28b17",
            settings='{"dataLayerName":"adobeDataLayer","injectLibrary":true}',
            description="Adobe Client Data Layer Extension for data layer management",
            required=True
        ),
        "common_analytics_plugins": ExtensionTemplate(
            name="Common Analytics Plugins",
            delegate_descriptor_id="acommon-analytics-plugins::extensionConfiguration::config",
            extension_package_id="EP6e4c031a8b7640d7ac3fab013fa28b17",
            settings='{"ns":{"id":"ns","obj":"window","desc":"The Numbers Suite is a series of plugins","name":"Numbers Suite","display":true,"doclink":"//docs.adobe.com/content/help/en/analytics/implementation/vars/plugins/numberssuite.html","version":"1.0","depricated":true},"pt":{"id":"pt","obj":"tracker","desc":"Executes a function on a list of Adobe Analytics variables","name":"pt","display":true,"doclink":"//docs.adobe.com/content/help/en/analytics/implementation/vars/plugins/pt-plugin.html","version":"3.0","depricated":false},"apl":{"id":"apl","obj":"tracker","desc":"Add new values to list-delimited variables","name":"Append To List","display":true,"version":"4.0","depricated":false},"rfl":{"id":"rfl","obj":"tracker","desc":"Remove values from list-delimited variables","name":"Remove From List","display":true,"doclink":"//docs.adobe.com/content/help/en/analytics/implementation/vars/plugins/removefromlist.html","version":"2.1","depricated":false},"p_fo":{"id":"fpo","obj":"tracker","desc":"Checks for the existence of a specific JavaScript object","name":"First Page Only","display":true,"doclink":"//docs.adobe.com/content/help/en/analytics/implementation/vars/plugins/p-fo.html","version":"3.0","depricated":false},"inList":{"id":"il","obj":"tracker","desc":"Check whether a value already exists within either a delimited list of values or a JavaScript array object","name":"In List","display":true,"version":"3.0","depricated":false},"zeroPad":{"display":false,"version":"1.0","depricated":true},"cleanStr":{"id":"cs","obj":"window","desc":"Remove unnecessary characters from a string","name":"Clean String","display":true,"version":"2.0","depricated":false},"formatTime":{"id":"ft","obj":"tracker","desc":"Take a specified number of seconds and present them in a bucketed format","name":"Format Time","display":true,"version":"2.0","depricated":false},"getValOnce":{"id":"gvo","obj":"tracker","desc":"Prevents a variable from being set equal to the same value on consecutive calls","name":"Value Once","display":true,"version":"3.0","depricated":false},"manageVars":{"id":"mv","obj":"tracker","desc":"Manipulate the values of multiple Adobe Analytics variables at one time","name":"Manage Variables","display":true,"version":"3.0","depricated":false},"getPageName":{"id":"gpn","obj":"window","desc":"Creates a value that can be inserted into the Adobe Analytics pageName variable","name":"Page Name","display":true,"version":"4.2","depricated":false,"dataElement":true},"getVisitNum":{"id":"gvn","obj":"tracker","desc":"Visit number for all visitors that come to the site within a specific time period","name":"Visit Number","display":true,"version":"4.2","depricated":false,"dataElement":true},"twoDecimals":{"display":false,"version":"1.0","depricated":true},"getNewRepeat":{"id":"gnr","obj":"tracker","desc":"Determines whether a visitor to the site is a new visitor or a repeat visitor","name":"New Repeat","display":true,"version":"3.0","depricated":false,"dataElement":true},"randomNumber":{"display":false,"version":"1.0","depricated":true},"getQueryParam":{"id":"gqp","obj":"tracker","desc":"Case-insensitively extract the value of any query string parameter contained in a URL","name":"Query Parameter","display":true,"version":"4.0.1","depricated":false},"lowerCaseVars":{"display":false,"version":"1.0","depricated":false},"addProductEvar":{"id":"apv","obj":"tracker","desc":"Easily add an Adobe Analytics merchandising eVar","name":"Add Product eVar","display":true,"version":"2.0","depricated":false},"getTimeParting":{"id":"gtp","obj":"window","desc":"Capture the details of the time when any measurable activity takes place","name":"Time Parting","display":true,"version":"6.3","depricated":false,"dataElement":true},"addProductEvent":{"id":"ape","obj":"tracker","desc":"Easily add an Adobe Analytics custom numeric event or custom currency event","name":"Add Product Event","display":true,"version":"2.0","depricated":false},"endOfDatePeriod":{"id":"eodp","display":false,"version":"1.2","depricated":false},"getPageLoadTime":{"id":"gplt","obj":"tracker","desc":"Uses the JavaScript performance object to measure page load time","name":"Page Load Time","display":true,"version":"2.0","depricated":false},"handlePPVevents":{"display":false,"version":"4.0","depricated":false},"getPreviousValue":{"id":"gpv","obj":"tracker","desc":"Set an Analytics variable equal to the value of a variable from a previous page","name":"Previous Value","display":true,"version":"3.0","depricated":false},"getVisitDuration":{"id":"gvd","obj":"tracker","desc":"Amount of time that the visitor has been on the site","name":"Visit Duration","display":true,"version":"2.1","depricated":false,"dataElement":true},"performanceCheck":{"display":false,"version":"1.0","depricated":false},"getGeoCoordinates":{"id":"ggc","obj":"tracker","desc":"Returns the geographic location of the visitors device","name":"Geographic Coordinates","display":true,"version":"2.0","depricated":false,"dataElement":true},"getTimeToComplete":{"id":"gttc","obj":"tracker","desc":"Time a user takes to complete a process on a site","name":"Time To Complete","display":true,"version":"4.0","depricated":false},"getAndPersistValue":{"id":"gapv","obj":"tracker","desc":"Stores a value in a cookie that can be retrieved later during a visit","name":"Persist Value","display":true,"version":"3.0","depricated":false},"getResponsiveLayout":{"id":"grl","obj":"window","desc":"Which version of your responsive design-based website a visitor is currently looking at","name":"Responsive Layout","display":true,"version":"1.1","depricated":false,"dataElement":true},"getPercentPageViewed":{"id":"gppv","obj":"tracker","desc":"Measures a visitors scroll activity to see how much of the page they viewed","name":"Percent Page Viewed","display":true,"version":"5.0","depricated":false},"getTimeBetweenEvents":{"id":"gtbe","obj":"tracker","desc":"Amount of time between two different Adobe Analytics events","name":"Time Between Events","display":true,"version":"3.0","depricated":false},"performanceWriteFull":{"display":false,"version":"1.0","depricated":false},"performanceWritePart":{"display":false,"version":"1.0","depricated":false},"getDaysSinceLastVisit":{"id":"gdslv","obj":"tracker","desc":"Returns the number of days since the visitors last visit","name":"Days Since Last Visit","display":true,"doclink":"//docs.adobe.com/content/help/en/analytics/implementation/vars/plugins/gettimesincelastvisit.html","version":"3.0","depricated":true},"getTimeSinceLastVisit":{"id":"gtslv","obj":"tracker","desc":"Returns the time since the visitors last visit","name":"Time Since Last Visit","display":true,"version":"2.0","depricated":false}}',
            description="Common Analytics Plugins Extension with comprehensive plugin suite",
            required=True
        ),
        "adobe_analytics": ExtensionTemplate(
            name="Adobe Analytics",
            delegate_descriptor_id="adobe-analytics::extensionConfiguration::config",
            extension_package_id="EP84b2a6d8e4454a1c9e6b2d3f9b9f4a1e",
            settings='{"libraryCode":{"type":"managed"},"trackerProperties":{"trackingServer":"","trackingServerSecure":"","reportSuites":[{"staging":"","production":"","development":""}]}}',
            description="Adobe Analytics Extension for web analytics tracking",
            required=False
        )
    }
    
    @staticmethod
    def get_extension_templates() -> Dict[str, ExtensionTemplate]:
        """Get all available extension templates"""
        return AdobeExtensionService.EXTENSION_TEMPLATES
    
    @staticmethod
    async def create_extension_with_retry(property_id: str, extension_type: str, autotag_config: AutotagDB, max_retries: int = 3) -> ExtensionCreationResult:
        """Create extension with retry logic"""
        for attempt in range(max_retries):
            try:
                result = await AdobeExtensionService.create_extension(property_id, extension_type, autotag_config)
                if result.success:
                    return result
                    
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt
                    logger.warning(f"Extension {extension_type} creation failed (attempt {attempt + 1}), retrying in {wait_time}s...")
                    await asyncio.sleep(wait_time)
                else:
                    return result
                    
            except Exception as e:
                if attempt == max_retries - 1:
                    return ExtensionCreationResult(
                        extension_name=extension_type,
                        success=False,
                        error_message=f"Failed after {max_retries} attempts: {str(e)}"
                    )
                else:
                    wait_time = 2 ** attempt
                    logger.warning(f"Extension {extension_type} creation error (attempt {attempt + 1}), retrying in {wait_time}s...")
                    await asyncio.sleep(wait_time)
        
        return ExtensionCreationResult(
            extension_name=extension_type,
            success=False,
            error_message=f"Failed after {max_retries} attempts"
        )
    
    @staticmethod
    async def create_extension(property_id: str, extension_type: str, autotag_config: AutotagDB) -> ExtensionCreationResult:
        """Create a single extension for a property"""
        logger.info(f"🔧 Starting extension creation: {extension_type} for property: {property_id}")
        
        try:
            templates = AdobeExtensionService.get_extension_templates()
            
            if extension_type not in templates:
                logger.error(f"Extension type '{extension_type}' not found in templates")
                return ExtensionCreationResult(
                    extension_name=extension_type,
                    success=False,
                    error_message=f"Extension type '{extension_type}' not found in templates"
                )
            
            template = templates[extension_type]
            access_token = await AdobeAuthService.get_access_token(autotag_config)
            
            logger.info("Extension Details:")
            logger.info(f"   - Name: {template.name}")
            logger.info(f"   - Package ID: {template.extension_package_id}")
            logger.info(f"   - Descriptor: {template.delegate_descriptor_id}")
            
            extension_data = {
                "data": {
                    "type": "extensions",
                    "attributes": {
                        "delegate_descriptor_id": template.delegate_descriptor_id,
                        "revision": False,
                        "settings": template.settings
                    },
                    "relationships": {
                        "extension_package": {
                            "data": {
                                "id": template.extension_package_id,
                                "type": "extension_packages"
                            }
                        }
                    }
                }
            }
            
            headers = {
                "Accept": ACCEPT_HEADER,
                "Content-Type": CONTENT_TYPE_HEADER,
                "Authorization": f"Bearer {access_token}",
                "X-Api-Key": autotag_config.client_id,
                "X-Gw-Ims-Org-Id": autotag_config.ims
            }
            
            url = f"{REACTOR_BASE_URL}/properties/{property_id}/extensions"
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    url,
                    json=extension_data,
                    headers=headers
                )
                
                if response.status_code in [200, 201]:
                    response_data = response.json()
                    extension_id = response_data.get("data", {}).get("id")
                    display_name = response_data.get("data", {}).get("attributes", {}).get("display_name")
                    version = response_data.get("data", {}).get("attributes", {}).get("version")
                    created_at = response_data.get("data", {}).get("attributes", {}).get("created_at")
                    
                    #  LOG CREATION FOR EXTENSIONS
                    AdobeExtensionService._log_extension_creation(
                        extension_type, extension_id, display_name or template.name, 
                        version, created_at, property_id, template.extension_package_id
                    )
                    
                    return ExtensionCreationResult(
                        extension_name=template.name,
                        extension_id=extension_id,
                        success=True
                    )
                else:
                    logger.error(f"Extension creation failed - Status: {response.status_code}, Response: {response.text}")
                    return ExtensionCreationResult(
                        extension_name=template.name,
                        success=False,
                        error_message=f"Extension creation failed: {response.status_code} - {response.text}"
                    )
                    
        except Exception as e:
            logger.error(f"Extension creation exception: {str(e)}")
            return ExtensionCreationResult(
                extension_name=extension_type,
                success=False,
                error_message=f"Exception occurred: {str(e)}"
            )
    
    @staticmethod
    def _log_extension_creation(extension_type: str, extension_id: str, display_name: str, 
                              version: str, created_at: str, property_id: str, package_id: str):
        """Log extension creation details based on extension type"""
        
        if extension_type == "adobe_client_data_layer":
            logger.info("=" * 80)
            logger.info(EXTENSION_CREATION_SUCCESS)
            logger.info("Ext 2: Adobe DataLayer API Configuration - LOG CREATION FOR EXT 2 CONFIG")
            logger.info("=" * 80)
            logger.info(f" Extension ID: {extension_id}")
            logger.info(f"📝 Extension Name: {display_name}")
            logger.info("Extension Type: Adobe Client Data Layer")
            logger.info(f"📦 Package ID: {package_id}")
            logger.info(f"🔢 Version: {version}")
            logger.info(f"⏰ Created At: {created_at}")
            logger.info(f"🏠 Property ID: {property_id}")
            logger.info("Configuration: Data Layer Name: adobeDataLayer, Inject Library: true")
            logger.info("=" * 80)
            
        elif extension_type == "common_analytics_plugins":
            logger.info("=" * 80)
            logger.info(EXTENSION_CREATION_SUCCESS)
            logger.info("🔌 Ext 3: Common Analytics Plugins - LOG CREATION FOR EXT 3 CONFIG")
            logger.info("=" * 80)
            logger.info(f" Extension ID: {extension_id}")
            logger.info(f"📝 Extension Name: {display_name}")
            logger.info("Extension Type: Common Analytics Plugins")
            logger.info(f"📦 Package ID: {package_id}")
            logger.info(f"🔢 Version: {version}")
            logger.info(f"⏰ Created At: {created_at}")
            logger.info(f"🏠 Property ID: {property_id}")
            logger.info("🔌 Available Plugins: pt, apl, rfl, p_fo, inList, getQueryParam, getPageName, getVisitNum, getNewRepeat, and more")
            logger.info("=" * 80)
            
        elif extension_type == "adobe_analytics":
            logger.info("=" * 80)
            logger.info(EXTENSION_CREATION_SUCCESS)
            logger.info("Ext 1: Adobe Analytics API Configuration - LOG CREATION FOR EXT 1 CONFIG")
            logger.info("=" * 80)
            logger.info(f" Extension ID: {extension_id}")
            logger.info(f"📝 Extension Name: {display_name}")
            logger.info("Extension Type: Adobe Analytics")
            logger.info(f"📦 Package ID: {package_id}")
            logger.info(f"🔢 Version: {version}")
            logger.info(f"⏰ Created At: {created_at}")
            logger.info(f"🏠 Property ID: {property_id}")
            logger.info("Configuration: Library Type: managed, Report Suites: configured")
            logger.info("=" * 80)
            
        else:
            logger.info("=" * 80)
            logger.info(EXTENSION_CREATION_SUCCESS)
            logger.info(f"🔧 Extension: {display_name} - LOG CREATION SUCCESS")
            logger.info("=" * 80)
            logger.info(f" Extension ID: {extension_id}")
            logger.info(f"📝 Extension Name: {display_name}")
            logger.info(f"Extension Type: {extension_type}")
            logger.info(f"📦 Package ID: {package_id}")
            logger.info(f"🔢 Version: {version}")
            logger.info(f"⏰ Created At: {created_at}")
            logger.info(f"🏠 Property ID: {property_id}")
            logger.info("=" * 80)
    
    @staticmethod
    async def create_extensions_batch(property_id: str, extension_types: List[str], autotag_config: AutotagDB) -> List[ExtensionCreationResult]:
        """Create multiple extensions for a property sequentially with retry logic"""
        logger.info("=" * 80)
        logger.info("STARTING BATCH EXTENSION CREATION")
        logger.info("=" * 80)
        logger.info(f"🏠 Property ID: {property_id}")
        logger.info(f"🔧 Extensions to create: {', '.join(extension_types)}")
        logger.info(f"Total extensions: {len(extension_types)}")
        logger.info("=" * 80)
        
        results = []
        
        for i, extension_type in enumerate(extension_types, 1):
            logger.info(f"Creating extension {i}/{len(extension_types)}: {extension_type}")
            result = await AdobeExtensionService.create_extension_with_retry(property_id, extension_type, autotag_config)
            results.append(result)
            
            if result.success:
                logger.info(f" Extension {i} created successfully: {result.extension_id}")
            else:
                logger.error(f"Extension {i} failed: {result.error_message}")
            
            await asyncio.sleep(0.5)
        
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]
        
        logger.info("=" * 80)
        logger.info("BATCH EXTENSION CREATION SUMMARY")
        logger.info("=" * 80)
        logger.info(f" Successful: {len(successful)}")
        logger.info(f"Failed: {len(failed)}")
        logger.info(f"Success Rate: {(len(successful)/len(extension_types)*100):.1f}%")
        
        if successful:
            logger.info(" Successfully created extensions:")
            for result in successful:
                logger.info(f"   - {result.extension_name} ({result.extension_id})")
        
        if failed:
            logger.error("Failed extensions:")
            for result in failed:
                logger.error(f"   - {result.extension_name}: {result.error_message}")
        
        logger.info("=" * 80)
        
        return results
    
    @staticmethod
    async def get_property_extensions(property_id: str, autotag_config: AutotagDB) -> Dict[str, Any]:
        """Get all extensions for a property"""
        try:
            access_token = await AdobeAuthService.get_access_token(autotag_config)
            
            headers = {
                "Accept": ACCEPT_HEADER,
                "Authorization": f"Bearer {access_token}",
                "X-Api-Key": autotag_config.client_id,
                "X-Gw-Ims-Org-Id": autotag_config.ims
            }
            
            url = f"{REACTOR_BASE_URL}/properties/{property_id}/extensions"
            
            async with httpx.AsyncClient() as client:
                response = await client.get(url, headers=headers)
                
                if response.status_code == 200:
                    return response.json()
                else:
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=f"Failed to retrieve extensions: {response.text}"
                    )
                    
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

class AdobeRuleService:
    @staticmethod
    async def create_rule(
        property_id: str,
        rule_name: str,
        enabled: bool,
        autotag_config: AutotagDB
    ) -> Dict[str, Any]:
        """Create a rule in a property"""
        try:
            access_token = await AdobeAuthService.get_access_token(autotag_config)
            
            headers = {
                "Content-Type": CONTENT_TYPE_HEADER,
                "Accept": ACCEPT_HEADER,
                "Authorization": f"Bearer {access_token}",
                "X-Api-Key": autotag_config.client_id,
                "X-Gw-Ims-Org-Id": autotag_config.ims
            }
            
            url = f"{REACTOR_BASE_URL}/properties/{property_id}/rules"
            
            payload = {
                "data": {
                    "attributes": {
                        "name": rule_name,
                        "enabled": enabled
                    },
                    "type": "rules"
                }
            }
            
            logger.info(f"Creating rule '{rule_name}' for property {property_id}")
            logger.info(f"Request URL: {url}")
            logger.info(f"Request payload: {json.dumps(payload, indent=2)}")
            
            async with httpx.AsyncClient() as client:
                response = await client.post(url, headers=headers, json=payload)
                
                if response.status_code in [200, 201]:
                    rule_data = response.json()
                    rule_id = rule_data.get("data", {}).get("id")
                    logger.info(f" Rule created successfully: {rule_id}")
                    return rule_data
                else:
                    error_msg = f"Failed to create rule: {response.text}"
                    logger.error(f"{error_msg}")
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=error_msg
                    )
                    
        except Exception as e:
            logger.error(f"Error creating rule: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Error creating rule: {str(e)}")

    @staticmethod
    async def create_rule_dynamic(
        property_id: str,
        rule_name: str,
        enabled: bool,
        bearer_token: str,
        api_key: str,
        ims_org: str
    ) -> Dict[str, Any]:
        """Create a rule in a property using dynamic credentials"""
        try:
            headers = {
                "Content-Type": CONTENT_TYPE_HEADER,
                "Accept": ACCEPT_HEADER,
                "Authorization": f"Bearer {bearer_token}",
                "X-Api-Key": api_key,
                "X-Gw-Ims-Org-Id": ims_org
            }
            
            url = f"{REACTOR_BASE_URL}/properties/{property_id}/rules"
            
            payload = {
                "data": {
                    "attributes": {
                        "name": rule_name,
                        "enabled": enabled
                    },
                    "type": "rules"
                }
            }
            
            logger.info(f"Creating rule '{rule_name}' for property {property_id} with dynamic credentials")
            logger.info(f"Request URL: {url}")
            logger.info(f"Request payload: {json.dumps(payload, indent=2)}")
            
            async with httpx.AsyncClient() as client:
                response = await client.post(url, headers=headers, json=payload)
                
                if response.status_code in [200, 201]:
                    rule_data = response.json()
                    rule_id = rule_data.get("data", {}).get("id")
                    logger.info(f" Rule created successfully: {rule_id}")
                    return rule_data
                else:
                    error_msg = f"Failed to create rule: {response.text}"
                    logger.error(f"{error_msg}")
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=error_msg
                    )
                    
        except Exception as e:
            logger.error(f"Error creating rule: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Error creating rule: {str(e)}")

# ============================================================================
# WORKFLOW SERVICE - Reduced Cognitive Complexity
# ============================================================================

class WorkflowStepResult:
    """Container for workflow step results"""
    def __init__(self, success: bool, data: Any = None, error: str = None):
        self.success = success
        self.data = data
        self.error = error

class AdobeWorkflowService:
    @staticmethod
    async def _create_property_step(
        domain: str, 
        platform: str, 
        property_name: Optional[str], 
        autotag_config: AutotagDB
    ) -> WorkflowStepResult:
        """Step 1: Create property"""
        try:
            logger.info("STEP 1: Creating Adobe Launch Property...")
            property_result = await AdobePropertyService.create_property(
                domain=domain,
                platform=platform,
                autotag_config=autotag_config,
                custom_name=property_name
            )
            
            property_id = property_result.get("data", {}).get("id")
            if not property_id:
                return WorkflowStepResult(False, error="Failed to extract property ID from response")
            
            return WorkflowStepResult(True, property_result)
            
        except Exception as e:
            return WorkflowStepResult(False, error=str(e))
    
    @staticmethod
    async def _create_extensions_step(
        property_id: str, 
        extension_types: List[str], 
        autotag_config: AutotagDB
    ) -> WorkflowStepResult:
        """Step 2: Create extensions"""
        try:
            logger.info("STEP 2: Creating Extensions for Property...")
            extension_results = await AdobeExtensionService.create_extensions_batch(
                property_id, extension_types, autotag_config
            )
            
            successful_extensions = [r for r in extension_results if r.success]
            failed_extensions = [r for r in extension_results if not r.success]
            
            logger.info(f"Extension creation completed: {len(successful_extensions)} successful, {len(failed_extensions)} failed")
            
            for failed in failed_extensions:
                logger.error(f"Failed to create extension {failed.extension_name}: {failed.error_message}")
            
            return WorkflowStepResult(True, extension_results)
            
        except Exception as e:
            return WorkflowStepResult(False, error=str(e))
    
    @staticmethod
    def _generate_workflow_summary(
        property_result: Dict[str, Any],
        extension_results: List[ExtensionCreationResult],
        domain: str,
        platform: str
    ) -> Dict[str, Any]:
        """Generate workflow summary"""
        property_id = property_result.get("data", {}).get("id")
        
        return {
            "property_id": property_id,
            "property_name": property_result.get("data", {}).get("attributes", {}).get("name"),
            "domain": domain,
            "platform": platform,
            "extensions_requested": len(extension_results),
            "extensions_successful": len([r for r in extension_results if r.success]),
            "extensions_failed": len([r for r in extension_results if not r.success]),
            "total_time": "N/A"
        }
    
    @staticmethod
    def _determine_workflow_success(
        property_result: Dict[str, Any],
        extension_results: List[ExtensionCreationResult],
        extension_types: List[str]
    ) -> tuple[bool, str]:
        """Determine overall workflow success and message"""
        property_id = property_result.get("data", {}).get("id")
        
        overall_success = (
            property_result is not None and 
            (not extension_types or len([r for r in extension_results if not r.success]) == 0)
        )
        
        message = f"Property '{property_id}' created successfully"
        if extension_types:
            successful_count = len([r for r in extension_results if r.success])
            if len([r for r in extension_results if not r.success]) == 0:
                message += f" with all {successful_count} extensions"
            else:
                message += f" with {successful_count} of {len(extension_types)} extensions"
        
        return overall_success, message
    
    @staticmethod
    async def create_property_with_extensions(
        domain: str, 
        platform: str = "web", 
        property_name: Optional[str] = None, 
        extension_types: List[str] = ["adobe_client_data_layer", "common_analytics_plugins"],
        autotag_config: AutotagDB = None
    ) -> Dict[str, Any]:
        """Complete workflow: Create property and extensions in one operation"""
        
        try:
            logger.info("=" * 80)
            logger.info("STARTING COMPLETE ADOBE AEP WORKFLOW")
            logger.info("=" * 80)
            logger.info(f"🌐 Domain: {domain}")
            logger.info(f"📱 Platform: {platform}")
            logger.info(f"📝 Property Name: {property_name or 'Auto-generated'}")
            logger.info(f"🔧 Extensions: {', '.join(extension_types)}")
            logger.info("=" * 80)
            
            # Step 1: Create property
            property_step = await AdobeWorkflowService._create_property_step(
                domain, platform, property_name, autotag_config
            )
            
            if not property_step.success:
                raise HTTPException(400, property_step.error)
            
            property_result = property_step.data
            property_id = property_result.get("data", {}).get("id")
            
            # Step 2: Create extensions
            extension_results = []
            if extension_types:
                extension_step = await AdobeWorkflowService._create_extensions_step(
                    property_id, extension_types, autotag_config
                )
                
                if extension_step.success:
                    extension_results = extension_step.data
                else:
                    logger.error(f"Extension creation failed: {extension_step.error}")
            
            # Step 3: Generate summary and result
            summary = AdobeWorkflowService._generate_workflow_summary(
                property_result, extension_results, domain, platform
            )
            
            overall_success, message = AdobeWorkflowService._determine_workflow_success(
                property_result, extension_results, extension_types
            )
            
            # Final success log
            logger.info("=" * 80)
            logger.info("ADOBE AEP WORKFLOW COMPLETED SUCCESSFULLY")
            logger.info("=" * 80)
            logger.info(f" Property ID: {property_id}")
            logger.info(f" Extensions Created: {summary['extensions_successful']}/{summary['extensions_requested']}")
            logger.info(f" Overall Success: {overall_success}")
            logger.info(f"Message: {message}")
            logger.info("=" * 80)
            
            return {
                "property": property_result,
                "extensions": [r.dict() for r in extension_results],
                "summary": summary,
                "success": overall_success,
                "message": message
            }
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error("=" * 80)
            logger.error("ADOBE AEP WORKFLOW FAILED")
            logger.error("=" * 80)
            logger.error(f"Error: {str(e)}")
            logger.error("=" * 80)
            raise HTTPException(500, f"Property creation workflow failed: {str(e)}")

# Helper function to get autotag config
def get_autotag_config(autotag_id: int, db: Session) -> AutotagDB:
    """Get autotag configuration by ID"""
    config = db.get(AutotagDB, autotag_id)
    if not config:
        raise HTTPException(status_code=404, detail=AUTOTAG_CONFIG_NOT_FOUND)
    if not config.is_active:
        raise HTTPException(status_code=400, detail=f"Autotag configuration {autotag_id} is not active")
    return config

# =============================================================================
# API ENDPOINTS - COMPREHENSIVE ADOBE AEP INTEGRATION
# =============================================================================

# Authentication Endpoints
@router.post("/auth/token/dynamic", response_model=dict)
async def get_access_token_dynamic(token_params: TokenRequestParams):
    """🔑 Get OAuth access token from Adobe IMS using dynamic client parameters"""
    try:
        access_token = await AdobeAuthService.get_access_token_dynamic(token_params)
        
        final_url_hint = f"{token_params.ims}/ims/token/v3 (POST, application/x-www-form-urlencoded)"

        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "message": TOKEN_SUCCESS_MESSAGE + " using dynamic parameters",
            "final_api_url": final_url_hint,
            "parameters_used": {
                "ims": token_params.ims,
                "api_key": token_params.api_key,
                "scopes": token_params.scopes,
                "client_secret": HIDDEN_VALUE
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


async def _reactor_list_company_properties(
    company_id: str,
    token_val: str,
    api_key: str,
    ims_org: str,
) -> Dict[str, Any]:
    cid = (company_id or "").strip()
    if not cid:
        raise HTTPException(status_code=400, detail="company_id is required")

    t = (token_val or "").strip()
    if t.startswith(BEARER_PREFIX):
        t = t[len(BEARER_PREFIX) :].strip()
    if not t:
        raise HTTPException(status_code=400, detail=BEARER_TOKEN_EMPTY_ERROR)

    api_key = (api_key or "").strip()
    ims_org = (ims_org or "").strip()
    if not api_key or not ims_org:
        raise HTTPException(status_code=400, detail="api_key and ims_org are required")

    list_path = f"{REACTOR_BASE_URL}/companies/{cid}/properties"
    headers = {
        "Accept": ACCEPT_HEADER,
        "Content-Type": CONTENT_TYPE_HEADER,
        "Authorization": f"Bearer {t}",
        "X-Api-Key": api_key,
        "X-Gw-Ims-Org-Id": ims_org,
    }

    merged: List[Any] = []
    next_url: Optional[str] = None
    page_num = 0
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            while page_num < 80:
                page_num += 1
                if next_url:
                    r = await client.get(next_url, headers=headers)
                else:
                    r = await client.get(
                        list_path,
                        headers=headers,
                        params={"page[number]": 1, "page[size]": 100},
                    )
                if r.status_code != 200:
                    from autotag_main import format_reactor_api_error

                    logger.warning(
                        "Reactor list properties failed: status=%s body=%s",
                        r.status_code,
                        (r.text or "")[:800],
                    )
                    raise HTTPException(
                        status_code=r.status_code,
                        detail=format_reactor_api_error(
                            "Failed to list Adobe Launch properties", r.text or ""
                        ),
                    )
                try:
                    payload = r.json()
                except Exception as exc:
                    logger.error("Reactor list properties invalid JSON: %s", exc)
                    raise HTTPException(status_code=502, detail="Invalid JSON from Reactor")
                chunk = payload.get("data")
                if isinstance(chunk, list):
                    merged.extend(chunk)
                elif isinstance(chunk, dict) and chunk.get("id"):
                    merged.append(chunk)
                links_obj = payload.get("links") if isinstance(payload, dict) else None
                next_url = None
                if isinstance(links_obj, dict):
                    nxt = links_obj.get("next")
                    if isinstance(nxt, str) and nxt.strip():
                        next_url = nxt.strip()
                if not next_url:
                    logger.info(
                        "Reactor properties list merged: count=%s pages=%s",
                        len(merged),
                        page_num,
                    )
                    return {"data": merged, "meta": payload.get("meta"), "links": {}}
            logger.warning(
                "Reactor properties list hit page cap: count=%s pages=%s",
                len(merged),
                page_num,
            )
            return {"data": merged, "meta": {}, "links": {}}
    except HTTPException:
        raise
    except httpx.RequestError as exc:
        logger.error("Reactor list properties connection error: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/reactor/companies/{company_id}/properties/list")
async def list_reactor_company_properties_get(
    company_id: str,
    authorization: str = Header("", alias="Authorization"),
    api_key: str = Header("", alias="X-Api-Key"),
    ims_org: str = Header("", alias="X-Gw-Ims-Org-Id"),
):
    """
    GET variant for listing Reactor properties.
    Accepts credentials via headers so simple browser/fetch GET calls work.
    """
    return await _reactor_list_company_properties(company_id, authorization, api_key, ims_org)


@router.post("/reactor/companies/{company_id}/properties/list")
async def list_reactor_company_properties(
    company_id: str,
    body: ReactorListPropertiesBody,
):
    """Proxy GET Reactor properties list for the deploy UI (avoids browser CORS to reactor.adobe.io)."""
    return await _reactor_list_company_properties(
        company_id,
        body.access_token,
        body.api_key,
        body.ims_org,
    )


# ============================================================================
# AEP connect-form auto-fetch (schemas / tenant / environments / datastreams)
# ============================================================================

class AepListSchemasBody(BaseModel):
    access_token: str = Field(..., description=BEARER_TOKEN_DESC)
    api_key: str = Field(..., description=API_KEY_DESC)
    ims_org: str = Field(..., description=IMS_ORG_DESC)
    sandbox_name: str = Field("", description="AEP sandbox (x-sandbox-name); server default when blank")


def _bearer_value(token_val: str) -> str:
    t = (token_val or "").strip()
    if t.startswith(BEARER_PREFIX):
        t = t[len(BEARER_PREFIX):].strip()
    if not t:
        raise HTTPException(status_code=400, detail=BEARER_TOKEN_EMPTY_ERROR)
    return t


@router.post("/aep/schemas/list")
async def list_aep_tenant_schemas(body: AepListSchemasBody):
    """List the sandbox's tenant XDM schemas (+ tenant id) for the connect-form dropdown.

    A live deploy REQUIRES a real schema binding on every XDM data element (Reactor 409s an
    empty ``schema`` block — live-verified 2026-07-04), so the form auto-fetches the schemas
    and lets the user pick instead of typing an id. Read-only Platform GETs.
    """
    from services.aep_config import resolve_sandbox_name
    from services.aep_connect_options import (
        SCHEMA_LIST_ACCEPT,
        next_schemas_page_start,
        parse_tenant_schemas,
    )

    token_val = _bearer_value(body.access_token)
    api_key = (body.api_key or "").strip()
    ims_org = (body.ims_org or "").strip()
    if not api_key or not ims_org:
        raise HTTPException(status_code=400, detail="api_key and ims_org are required")
    sandbox = resolve_sandbox_name({"x_sandbox_name": body.sandbox_name})

    base_headers = {
        "Authorization": f"Bearer {token_val}",
        "x-api-key": api_key,
        "x-gw-ims-org-id": ims_org,
        "x-sandbox-name": sandbox,
    }

    tenant_id = ""
    schemas: List[Dict[str, str]] = []
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            # Tenant id (best-effort — the schema list is still useful without it).
            stats = await client.get(
                "https://platform.adobe.io/data/foundation/schemaregistry/stats",
                headers={**base_headers, "Accept": "application/json"},
            )
            if stats.status_code == 200:
                payload = stats.json() if stats.text else {}
                tenant_id = str(payload.get("tenantId") or payload.get("tenantID") or "").strip()

            # Paginated schema list (the wanted schema may not be on page 1).
            start_token = ""
            for _ in range(6):
                params: Dict[str, Any] = {"limit": 100}
                if start_token:
                    params["start"] = start_token
                resp = await client.get(
                    "https://platform.adobe.io/data/foundation/schemaregistry/tenant/schemas",
                    headers={**base_headers, "Accept": SCHEMA_LIST_ACCEPT},
                    params=params,
                )
                if resp.status_code != 200:
                    raise HTTPException(
                        status_code=resp.status_code,
                        detail=f"Failed to list AEP schemas (sandbox '{sandbox}'): {(resp.text or '')[:500]}",
                    )
                page_body = resp.json() if resp.text else {}
                schemas.extend(parse_tenant_schemas(page_body))
                start_token = next_schemas_page_start(page_body)
                if not start_token:
                    break
    except HTTPException:
        raise
    except httpx.RequestError as exc:
        logger.error("AEP schema list connection error: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc))

    schemas.sort(key=lambda s: s.get("title", "").lower())
    return {"tenant_id": tenant_id, "sandbox_name": sandbox, "schemas": schemas}


def _aep_upstream_error(prefix: str, resp: httpx.Response) -> str:
    """Human-readable upstream error (never dump raw HTML into the UI)."""
    text = (resp.text or "").strip()
    if text.startswith("<"):
        return f"{prefix}: Adobe Edge API returned HTTP {resp.status_code}."
    try:
        payload = resp.json()
        if isinstance(payload, dict):
            detail = payload.get("detail") or payload.get("title") or payload.get("message")
            if detail:
                return f"{prefix}: {detail}"
    except ValueError:
        pass
    snippet = text[:200].replace("\n", " ").strip()
    return f"{prefix}: HTTP {resp.status_code}" + (f" — {snippet}" if snippet else "")


@router.post("/aep/datastreams/list")
async def list_aep_datastreams(body: AepListSchemasBody):
    """List sandbox datastreams (friendly name + id) for the connect-form dropdown.

    Read-only GET against ``edge.adobe.io/.../datastreams/records/`` — the same list the
    Data Collection UI and alloy extension use (not ``platform.adobe.io/data/core/edge/configs``).
    """
    from services.aep_config import resolve_sandbox_name
    from services.aep_datastream import (
        DATASTREAM_LIST_ENDPOINT,
        build_edge_metadata_list_headers,
        next_datastreams_page_start,
        parse_platform_datastreams,
    )

    token_val = _bearer_value(body.access_token)
    api_key = (body.api_key or "").strip()
    ims_org = (body.ims_org or "").strip()
    if not api_key or not ims_org:
        raise HTTPException(status_code=400, detail="api_key and ims_org are required")
    sandbox = resolve_sandbox_name({"x_sandbox_name": body.sandbox_name})

    base_headers = build_edge_metadata_list_headers(token_val, ims_org, sandbox)

    datastreams: List[Dict[str, str]] = []
    prefix = f"Failed to list AEP datastreams (sandbox '{sandbox}')"
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            start_token = ""
            for _ in range(6):
                params: Dict[str, Any] = {"orderby": "title", "limit": 100}
                if start_token:
                    params["start"] = start_token
                resp = await client.get(
                    DATASTREAM_LIST_ENDPOINT,
                    headers=base_headers,
                    params=params,
                )
                if resp.status_code != 200:
                    status = 502 if resp.status_code >= 500 else resp.status_code
                    raise HTTPException(
                        status_code=status,
                        detail=_aep_upstream_error(prefix, resp),
                    )
                page_body = resp.json() if resp.text else {}
                datastreams.extend(parse_platform_datastreams(page_body))
                start_token = next_datastreams_page_start(page_body)
                if not start_token:
                    break
    except HTTPException:
        raise
    except httpx.RequestError as exc:
        logger.error("AEP datastream list connection error: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc))

    datastreams.sort(key=lambda d: d.get("name", "").lower())
    return {"sandbox_name": sandbox, "datastreams": datastreams}


@router.post("/reactor/properties/{property_id}/aep-setup")
async def get_property_aep_setup(property_id: str, body: ReactorListPropertiesBody):
    """The selected property's publish environments + Web SDK (alloy) install status.

    Backs the **publish environment** dropdown and the read-only **datastream** display
    (edgeConfigId values from the property's alloy extension settings). A property can
    carry several same-stage environments and the deploy refuses to guess between them.
    Read-only Reactor GETs.
    """
    from services.aep_connect_options import parse_property_environments, parse_websdk_setup

    pid = (property_id or "").strip()
    if not pid:
        raise HTTPException(status_code=400, detail="property_id is required")
    token_val = _bearer_value(body.access_token)
    api_key = (body.api_key or "").strip()
    ims_org = (body.ims_org or "").strip()
    if not api_key or not ims_org:
        raise HTTPException(status_code=400, detail="api_key and ims_org are required")

    headers = {
        "Accept": ACCEPT_HEADER,
        "Authorization": f"Bearer {token_val}",
        "X-Api-Key": api_key,
        "X-Gw-Ims-Org-Id": ims_org,
    }

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            env_resp = await client.get(
                f"{REACTOR_BASE_URL}/properties/{pid}/environments",
                headers=headers,
                params={"page[size]": 100},
            )
            if env_resp.status_code != 200:
                from autotag_main import format_reactor_api_error

                raise HTTPException(
                    status_code=env_resp.status_code,
                    detail=format_reactor_api_error(
                        "Failed to list property environments", env_resp.text or ""
                    ),
                )
            environments = parse_property_environments(env_resp.json() if env_resp.text else {})

            # Extensions are best-effort: a property without alloy still has environments.
            ext_resp = await client.get(
                f"{REACTOR_BASE_URL}/properties/{pid}/extensions",
                headers=headers,
                params={"page[size]": 100},
            )
            websdk = parse_websdk_setup(
                ext_resp.json() if ext_resp.status_code == 200 and ext_resp.text else {}
            )
    except HTTPException:
        raise
    except httpx.RequestError as exc:
        logger.error("Property AEP setup connection error: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc))

    return {"property_id": pid, "environments": environments, "websdk": websdk}


@router.post("/auth/token/{autotag_id}", response_model=dict)
async def get_access_token_for_config(autotag_id: int, db: Session = Depends(get_db)):
    """Get OAuth access token from Adobe IMS using autotag configuration"""
    try:
        config = get_autotag_config(autotag_id, db)
        access_token = await AdobeAuthService.get_access_token(config)
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "message": TOKEN_SUCCESS_MESSAGE,
            "autotag_config_id": autotag_id
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/token/status/dynamic/{api_key}")
async def token_status_for_dynamic(api_key: str):
    """Check current token status for dynamic token by API key"""
    token_key = f"dynamic_token_{api_key}"
    
    if token_key not in token_storage:
        return {"status": "No token available", "api_key": api_key}
    
    is_valid = AdobeAuthService._is_dynamic_token_valid(token_key)
    expires_at = token_storage[token_key].get("expires_at")
    
    return {
        "status": "Valid" if is_valid else "Expired",
        "expires_at": expires_at.isoformat() if expires_at else None,
        "token_type": token_storage[token_key].get("token_type"),
        "api_key": api_key,
        "ims": token_storage[token_key].get("ims")
    }

@router.get("/token/status/{autotag_id}")
async def token_status_for_config(autotag_id: int, db: Session = Depends(get_db)):
    """Check current token status for specific autotag configuration"""
    get_autotag_config(autotag_id, db)
    token_key = f"token_{autotag_id}"
    
    if token_key not in token_storage:
        return {"status": "No token available", "autotag_config_id": autotag_id}
    
    is_valid = AdobeAuthService._is_token_valid(autotag_id)
    expires_at = token_storage[token_key].get("expires_at")
    
    return {
        "status": "Valid" if is_valid else "Expired",
        "expires_at": expires_at.isoformat() if expires_at else None,
        "token_type": token_storage[token_key].get("token_type"),
        "autotag_config_id": autotag_id
    }

# Workflow Endpoints (Main functionality)
@router.post("/workflow/property-with-extensions", response_model=PropertyWithExtensionsResponse)
async def create_property_with_extensions_workflow(request: PropertyWithExtensionsRequest, db: Session = Depends(get_db)):
    """🚀 MAIN WORKFLOW: Create property and extensions in one API call"""
    try:
        config = get_autotag_config(request.autotag_config_id, db)
        
        if not request.create_extensions:
            property_result = await AdobePropertyService.create_property(
                domain=request.domain,
                platform=request.platform,
                autotag_config=config,
                custom_name=request.property_name
            )
            
            return PropertyWithExtensionsResponse(
                property=property_result,
                extensions=[],
                summary={
                    "property_id": property_result.get("data", {}).get("id"),
                    "extensions_requested": 0,
                    "extensions_successful": 0,
                    "extensions_failed": 0
                },
                success=True,
                message="Property created successfully (no extensions requested)"
            )
        
        result = await AdobeWorkflowService.create_property_with_extensions(
            domain=request.domain,
            platform=request.platform,
            property_name=request.property_name,
            extension_types=request.extension_types or ["adobe_client_data_layer", "common_analytics_plugins"],
            autotag_config=config
        )
        
        return PropertyWithExtensionsResponse(**result)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/workflow/companies/{company_id}/property-with-extensions", response_model=PropertyWithExtensionsResponse)
async def create_property_with_extensions_adobe_format(company_id: str, request: AdobeFormatWithExtensionsRequest, db: Session = Depends(get_db)):
    """🚀 ADOBE FORMAT WORKFLOW: Create property and extensions using Adobe API format"""
    try:
        config = get_autotag_config(request.autotag_config_id, db)
        
        if company_id != config.company_id:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid company ID. Expected: {config.company_id}"
            )
        
        if not request.data.attributes.domains:
            raise HTTPException(status_code=400, detail="At least one domain is required")
        
        domain = request.data.attributes.domains[0]
        platform = request.data.attributes.platform
        custom_name = request.data.attributes.name
        
        if not domain or not re.match(DOMAIN_REGEX, domain):
            raise HTTPException(status_code=400, detail="Invalid domain format")
        
        if platform.lower() not in ['web', 'mobile']:
            raise HTTPException(status_code=400, detail="Platform must be either 'web' or 'mobile'")
        
        if not request.create_extensions:
            property_result = await AdobePropertyService.create_property(
                domain=domain.lower().strip(),
                platform=platform.lower(),
                autotag_config=config,
                custom_name=custom_name
            )
            
            return PropertyWithExtensionsResponse(
                property=property_result,
                extensions=[],
                summary={
                    "property_id": property_result.get("data", {}).get("id"),
                    "extensions_requested": 0,
                    "extensions_successful": 0,
                    "extensions_failed": 0
                },
                success=True,
                message="Property created successfully (no extensions requested)"
            )
        
        result = await AdobeWorkflowService.create_property_with_extensions(
            domain=domain.lower().strip(),
            platform=platform.lower(),
            property_name=custom_name,
            extension_types=request.extension_types or ["adobe_client_data_layer", "common_analytics_plugins"],
            autotag_config=config
        )
        
        return PropertyWithExtensionsResponse(**result)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Property Management Endpoints
@router.post("/properties/dynamic/{company_id}", response_model=dict)
async def create_property_dynamic_endpoint(company_id: str, request: DynamicPropertyRequest):
    """🏗️ Create a new property using dynamic parameters"""
    try:
        result = await AdobePropertyService.create_property_dynamic(
            domain=request.domain,
            platform=request.platform,
            company_id=company_id,
            bearer_token=request.bearer_token,
            api_key=request.api_key,
            ims_org=request.ims_org,
            custom_name=request.property_name
        )
        
        return {
            "property": result,
            "parameters_used": {
                "company_id": company_id,
                "api_key": request.api_key,
                "ims_org": request.ims_org,
                "bearer_token": HIDDEN_VALUE,
                "domain": request.domain,
                "platform": request.platform
            },
            "success": True,
            "message": "Property created successfully using dynamic parameters"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/companies/{company_id}/properties/dynamic", response_model=Dict)
async def create_adobe_property(
    company_id: str,
    property_data: PropertyAttributes,
    request: Request,
    authorization: Optional[str] = Header(None),
    x_api_key: Optional[str] = Header(None),
    x_gw_ims_org_id: Optional[str] = Header(None),
    db: Session = Depends(get_db)
):
    """Create a new Adobe Launch property"""
    try:
        bearer_token = None
        api_key = None
        
        if hasattr(request.session, "adobe_tokens") and request.session["adobe_tokens"].get("access_token"):
            bearer_token = request.session["adobe_tokens"].get("access_token")
            api_key = request.session["adobe_tokens"].get("api_key")
        elif authorization and x_api_key:
            bearer_token = authorization.replace(BEARER_PREFIX, "")
            api_key = x_api_key
        else:
            raise HTTPException(
                status_code=401,
                detail="No authentication token found. Please authenticate first."
            )
            
        api_url = f"https://reactor.adobe.io/companies/{company_id}/properties"
        
        headers = {
            "Authorization": f"Bearer {bearer_token}",
            "X-Api-Key": api_key,
            "Content-Type": CONTENT_TYPE_HEADER,
            "Accept": ACCEPT_HEADER
        }
        
        if x_gw_ims_org_id:
            headers["X-Gw-Ims-Org-Id"] = x_gw_ims_org_id
        
        # Clean domains before sending to Adobe API
        from autotag_main import AutotagService
        cleaned_domains = [AutotagService.clean_domain(domain) for domain in property_data.domains]
        
        payload = {
            "data": {
                "attributes": {
                    "name": property_data.name,
                    "domains": cleaned_domains,
                    "platform": property_data.platform
                },
                "type": "properties"
            }
        }
        
        logger.info(f"Making request to Adobe API: {api_url}")
        logger.info(f"Headers: {headers}")
        logger.info(f"Payload: {payload}")
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                api_url, 
                headers=headers,
                json=payload,
                timeout=30.0
            )
            
            logger.info(f"Adobe API response status: {response.status_code}")
            logger.info(f"Adobe API response: {response.text}")
            
            if response.status_code not in (200, 201):
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Adobe Launch API error: {response.text}"
                )
            
            property_response = response.json()
            
            if not hasattr(request.session, "adobe_properties"):
                request.session["adobe_properties"] = {}
                
            property_id = property_response.get("data", {}).get("id")
            if property_id:
                request.session["adobe_properties"]["property_id"] = property_id
                
            return property_response
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating Adobe property: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Error creating Adobe property: {str(e)}"
        )

@router.post("/companies/{company_id}/properties", response_model=dict)
async def create_property_with_company_id(company_id: str, request: AdobeFormatPropertyRequest, autotag_config_id: int = Query(...), db: Session = Depends(get_db)):
    """Create a new property using Adobe API format with company ID in path"""
    try:
        config = get_autotag_config(autotag_config_id, db)
        
        if company_id != config.company_id:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid company ID. Expected: {config.company_id}"
            )
        
        if not request.data.attributes.domains:
            raise HTTPException(status_code=400, detail="At least one domain is required")
        
        domain = request.data.attributes.domains[0]
        platform = request.data.attributes.platform
        custom_name = request.data.attributes.name
        
        if not domain or not re.match(DOMAIN_REGEX, domain):
            raise HTTPException(status_code=400, detail="Invalid domain format")
        
        if platform.lower() not in ['web', 'mobile']:
            raise HTTPException(status_code=400, detail="Platform must be either 'web' or 'mobile'")
        
        result = await AdobePropertyService.create_property(
            domain=domain.lower().strip(),
            platform=platform.lower(),
            autotag_config=config,
            custom_name=custom_name
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/properties", response_model=dict)
async def create_property_endpoint(request: CreatePropertyRequest, db: Session = Depends(get_db)):
    """Create a new property using simplified request body"""
    try:
        config = None
        if request.autotag_config_id:
            config = get_autotag_config(request.autotag_config_id, db)
        else:
            statement = select(AutotagDB).where(AutotagDB.is_active == True)
            config = db.exec(statement).first()
            if not config:
                raise HTTPException(status_code=400, detail="No active autotag configuration found. Please specify autotag_config_id.")
        
        result = await AdobePropertyService.create_property(
            domain=request.domain,
            platform=request.platform,
            autotag_config=config,
            custom_name=request.property_name
        )
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Extension Management Endpoints
@router.get("/extensions/templates", response_model=dict)
async def get_available_extension_templates():
    """Get all available extension templates"""
    try:
        templates = AdobeExtensionService.get_extension_templates()
        
        template_info = {}
        for key, template in templates.items():
            template_info[key] = {
                "name": template.name,
                "description": template.description,
                "delegate_descriptor_id": template.delegate_descriptor_id,
                "extension_package_id": template.extension_package_id,
                "required": template.required
            }
        
        return {
            "available_extensions": template_info,
            "total_count": len(templates),
            "extension_types": list(templates.keys())
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/properties/{property_id}/extensions/{extension_type}", response_model=ExtensionCreationResult)
async def create_single_extension(property_id: str, extension_type: str, autotag_config_id: int = Query(...), db: Session = Depends(get_db)):
    """Create a single extension for an existing property using predefined templates"""
    try:
        config = get_autotag_config(autotag_config_id, db)
        result = await AdobeExtensionService.create_extension_with_retry(property_id, extension_type, config)
        
        if not result.success:
            raise HTTPException(
                status_code=400,
                detail=result.error_message
            )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/properties/{property_id}/extensions/batch", response_model=ExtensionBatchResponse)
async def create_extensions_batch_endpoint(property_id: str, request: ExtensionBatchRequest, autotag_config_id: int = Query(...), db: Session = Depends(get_db)):
    """Create multiple extensions for an existing property"""
    try:
        config = get_autotag_config(autotag_config_id, db)
        results = await AdobeExtensionService.create_extensions_batch(
            property_id, request.extension_types, config
        )
        
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]
        
        return ExtensionBatchResponse(
            property_id=property_id,
            total_requested=len(request.extension_types),
            successful=len(successful),
            failed=len(failed),
            results=results,
            success=len(failed) == 0
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/properties/{property_id}/extensions/all", response_model=ExtensionBatchResponse)
async def create_all_default_extensions(property_id: str, autotag_config_id: int = Query(...), db: Session = Depends(get_db)):
    """Create all default extensions for a property"""
    try:
        config = get_autotag_config(autotag_config_id, db)
        default_extensions = ["adobe_client_data_layer", "common_analytics_plugins"]
        
        results = await AdobeExtensionService.create_extensions_batch(
            property_id, default_extensions, config
        )
        
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]
        
        return ExtensionBatchResponse(
            property_id=property_id,
            total_requested=len(default_extensions),
            successful=len(successful),
            failed=len(failed),
            results=results,
            success=len(failed) == 0
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/properties/{property_id}/extensions", response_model=dict)
async def get_property_extensions_endpoint(property_id: str, autotag_config_id: int = Query(...), db: Session = Depends(get_db)):
    """Get all extensions for a property"""
    try:
        config = get_autotag_config(autotag_config_id, db)
        return await AdobeExtensionService.get_property_extensions(property_id, config)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# =============================================================================
# DATA ELEMENT MODELS AND SERVICES
# =============================================================================

class DataElementAttributes(BaseModel):
    delegate_descriptor_id: str = Field(..., description=DELEGATE_DESCRIPTOR_ID_DESC)
    name: str = Field(..., description=DATA_ELEMENT_NAME_DESC)
    settings: str = Field(..., description=JSON_SETTINGS_DESC)
    enabled: bool = Field(default=True, description=DATA_ELEMENT_ENABLED_DESC)
    clean_text: bool = Field(default=False, description=CLEAN_TEXT_DESC)
    force_lowercase: bool = Field(default=False, description=FORCE_LOWERCASE_DESC)
    default_value: Optional[str] = Field(None, description=DEFAULT_VALUE_DESC)
    storage_duration: Optional[str] = Field(None, description=STORAGE_DURATION_DESC)

class DataElementRelationshipExtension(BaseModel):
    id: str = Field(..., description="Extension ID")
    type: str = Field(default="extensions", description="Type should be extensions")

class DataElementRelationships(BaseModel):
    extension: Dict[str, DataElementRelationshipExtension] = Field(..., description="Extension relationship")

class DataElementRequest(BaseModel):
    attributes: DataElementAttributes
    relationships: DataElementRelationships
    type: str = Field(default="data_elements", description="Type should be data_elements")

class DataElementData(BaseModel):
    data: DataElementRequest

class SimpleDataElementRequest(BaseModel):
    name: str = Field(..., description=DATA_ELEMENT_NAME_DESC)
    delegate_descriptor_id: str = Field(..., description=DELEGATE_DESCRIPTOR_ID_DESC)
    settings: str = Field(..., description=JSON_SETTINGS_DESC)
    extension_id: str = Field(..., description=EXTENSION_ID_LINK_DESC)
    enabled: bool = Field(default=True, description=DATA_ELEMENT_ENABLED_DESC)
    clean_text: bool = Field(default=False, description=CLEAN_TEXT_DESC)
    force_lowercase: bool = Field(default=False, description=FORCE_LOWERCASE_DESC)
    default_value: Optional[str] = Field(None, description=DEFAULT_VALUE_DESC)
    storage_duration: Optional[str] = Field(None, description=STORAGE_DURATION_DESC)

class DynamicDataElementRequest(BaseModel):
    bearer_token: str = Field(..., description=BEARER_TOKEN_DESC)
    api_key: str = Field(..., description=API_KEY_DESC)
    ims_org: str = Field(..., description=IMS_ORG_DESC)
    
    name: str = Field(..., description=DATA_ELEMENT_NAME_DESC)
    delegate_descriptor_id: str = Field(..., description=DELEGATE_DESCRIPTOR_ID_DESC)
    settings: str = Field(..., description=JSON_SETTINGS_DESC)
    extension_id: str = Field(..., description=EXTENSION_ID_LINK_DESC)
    enabled: bool = Field(default=True, description=DATA_ELEMENT_ENABLED_DESC)
    clean_text: bool = Field(default=False, description=CLEAN_TEXT_DESC)
    force_lowercase: bool = Field(default=False, description=FORCE_LOWERCASE_DESC)
    default_value: Optional[str] = Field(None, description=DEFAULT_VALUE_DESC)
    storage_duration: Optional[str] = Field(None, description=STORAGE_DURATION_DESC)
    
    @validator('bearer_token')
    def validate_bearer_token(cls, v):
        if not v.strip():
            raise ValueError(BEARER_TOKEN_EMPTY_ERROR)
        return v.replace(BEARER_PREFIX, '').strip()
    
    @validator('ims_org')
    def validate_ims_org(cls, v):
        if not v.strip():
            raise ValueError(IMS_ORG_EMPTY_ERROR)
        return v.strip()

class BulkDataElementItem(BaseModel):
    name: str = Field(..., description=DATA_ELEMENT_NAME_DESC)
    delegate_descriptor_id: str = Field(..., description=DELEGATE_DESCRIPTOR_ID_DESC)
    settings: str = Field(..., description=JSON_SETTINGS_DESC)
    extension_id: str = Field(..., description=EXTENSION_ID_LINK_DESC)
    enabled: bool = Field(default=True, description=DATA_ELEMENT_ENABLED_DESC)
    clean_text: bool = Field(default=False, description=CLEAN_TEXT_DESC)
    force_lowercase: bool = Field(default=False, description=FORCE_LOWERCASE_DESC)
    default_value: Optional[str] = Field(None, description=DEFAULT_VALUE_DESC)
    storage_duration: Optional[str] = Field(None, description=STORAGE_DURATION_DESC)

class BulkDataElementRequest(BaseModel):
    data_elements: List[BulkDataElementItem] = Field(..., description="List of data elements to create")
    autotag_config_id: int = Field(..., description=AUTOTAG_CONFIG_ID_DESC)

class BulkDataElementDynamicRequest(BaseModel):
    bearer_token: str = Field(..., description=BEARER_TOKEN_DESC)
    api_key: str = Field(..., description=API_KEY_DESC)
    ims_org: str = Field(..., description=IMS_ORG_DESC)
    
    data_elements: List[BulkDataElementItem] = Field(..., description="List of data elements to create")
    
    @validator('bearer_token')
    def validate_bearer_token(cls, v):
        if not v.strip():
            raise ValueError(BEARER_TOKEN_EMPTY_ERROR)
        return v.replace(BEARER_PREFIX, '').strip()

class DataElementCreationResult(BaseModel):
    data_element_name: str
    data_element_id: Optional[str] = None
    extension_id: str
    success: bool
    error_message: Optional[str] = None

class BulkDataElementResponse(BaseModel):
    property_id: str
    total_requested: int
    successful: int
    failed: int
    results: List[DataElementCreationResult]
    success: bool

class DataElementTemplate(BaseModel):
    name: str
    delegate_descriptor_id: str
    settings: str
    description: str
    extension_type: str
    category: str

class AdobeDataElementService:
    DATA_ELEMENT_TEMPLATES = {
        "datalayer_computed_state": DataElementTemplate(
            name="Data Layer - Computed State",
            delegate_descriptor_id=DATALAYER_COMPUTED_STATE_DESC,
            settings='{"path":"form.name"}',
            description="Adobe Client Data Layer computed state data element",
            extension_type="adobe_client_data_layer",
            category="datalayer"
        ),
        "datalayer_form_name": DataElementTemplate(
            name="Form Name",
            delegate_descriptor_id=DATALAYER_COMPUTED_STATE_DESC,
            settings='{"path":"form.name"}',
            description="Form name from data layer",
            extension_type="adobe_client_data_layer",
            category="datalayer"
        ),
        "datalayer_page_name": DataElementTemplate(
            name="Page Name",
            delegate_descriptor_id=DATALAYER_COMPUTED_STATE_DESC,
            settings='{"path":"page.name"}',
            description="Page name from data layer",
            extension_type="adobe_client_data_layer",
            category="datalayer"
        ),
        "datalayer_user_id": DataElementTemplate(
            name="User ID",
            delegate_descriptor_id=DATALAYER_COMPUTED_STATE_DESC,
            settings='{"path":"user.id"}',
            description="User ID from data layer",
            extension_type="adobe_client_data_layer",
            category="datalayer"
        ),
        "page_info_url": DataElementTemplate(
            name="Page Info - URL",
            delegate_descriptor_id=CORE_PAGE_INFO_DESC,
            settings='{"attribute":"url"}',
            description="Current page URL",
            extension_type="core",
            category="page_info"
        ),
        "page_info_hostname": DataElementTemplate(
            name="Page Info - Hostname",
            delegate_descriptor_id=CORE_PAGE_INFO_DESC,
            settings='{"attribute":"hostname"}',
            description="Current page hostname",
            extension_type="core",
            category="page_info"
        ),
        "page_info_pathname": DataElementTemplate(
            name="Page Info - Pathname",
            delegate_descriptor_id=CORE_PAGE_INFO_DESC,
            settings='{"attribute":"pathname"}',
            description="Current page pathname",
            extension_type="core",
            category="page_info"
        ),
        "page_info_protocol": DataElementTemplate(
            name="Page Info - Protocol",
            delegate_descriptor_id=CORE_PAGE_INFO_DESC,
            settings='{"attribute":"protocol"}',
            description="Current page protocol",
            extension_type="core",
            category="page_info"
        ),
        "page_info_title": DataElementTemplate(
            name="Page Info - Title",
            delegate_descriptor_id=CORE_PAGE_INFO_DESC,
            settings='{"attribute":"title"}',
            description="Current page title",
            extension_type="core",
            category="page_info"
        ),
        "query_param": DataElementTemplate(
            name="Query Parameter",
            delegate_descriptor_id="core::dataElements::query-string-parameter",
            settings='{"name":"utm_source","caseInsensitive":true}',
            description="Query string parameter value",
            extension_type="core",
            category="page_info"
        ),
        "cookie": DataElementTemplate(
            name="Cookie",
            delegate_descriptor_id="core::dataElements::cookie",
            settings='{"name":"sessionId"}',
            description="Cookie value",
            extension_type="core",
            category="page_info"
        ),
        "local_storage": DataElementTemplate(
            name="Local Storage",
            delegate_descriptor_id="core::dataElements::local-storage",
            settings='{"name":"userPreferences"}',
            description="Local storage value",
            extension_type="core",
            category="page_info"
        ),
        "session_storage": DataElementTemplate(
            name="Session Storage",
            delegate_descriptor_id="core::dataElements::session-storage",
            settings='{"name":"sessionData"}',
            description="Session storage value",
            extension_type="core",
            category="page_info"
        ),
        "javascript_variable": DataElementTemplate(
            name="JavaScript Variable",
            delegate_descriptor_id="core::dataElements::javascript-variable",
            settings='{"path":"window.dataLayer"}',
            description="JavaScript variable value",
            extension_type="core",
            category="page_info"
        ),
        "custom_code": DataElementTemplate(
            name="Custom Code",
            delegate_descriptor_id="core::dataElements::custom-code",
            settings='{"source":"return document.title;","language":"javascript"}',
            description="Custom JavaScript code",
            extension_type="core",
            category="page_info"
        )
    }
    
    @staticmethod
    def get_data_element_templates() -> Dict[str, DataElementTemplate]:
        """Get all available data element templates"""
        return AdobeDataElementService.DATA_ELEMENT_TEMPLATES
    
    @staticmethod
    def get_templates_by_category(category: str) -> Dict[str, DataElementTemplate]:
        """Get templates filtered by category"""
        return {
            key: template for key, template in AdobeDataElementService.DATA_ELEMENT_TEMPLATES.items()
            if template.category == category
        }
    
    @staticmethod
    def get_templates_by_extension_type(extension_type: str) -> Dict[str, DataElementTemplate]:
        """Get templates filtered by extension type"""
        return {
            key: template for key, template in AdobeDataElementService.DATA_ELEMENT_TEMPLATES.items()
            if template.extension_type == extension_type
        }
    
    @staticmethod
    async def create_data_element(
        property_id: str,
        data_element_request: SimpleDataElementRequest,
        autotag_config: AutotagDB
    ) -> DataElementCreationResult:
        """Create a single data element for a property using autotag configuration"""
        logger.info(f"🔧 Creating data element: {data_element_request.name} for property: {property_id}")
        
        try:
            access_token = await AdobeAuthService.get_access_token(autotag_config)
            
            data_element_data = {
                "data": {
                    "type": "data_elements",
                    "attributes": {
                        "delegate_descriptor_id": data_element_request.delegate_descriptor_id,
                        "name": data_element_request.name,
                        "settings": data_element_request.settings,
                        "enabled": data_element_request.enabled,
                        "clean_text": data_element_request.clean_text,
                        "force_lowercase": data_element_request.force_lowercase
                    },
                    "relationships": {
                        "extension": {
                            "data": {
                                "id": data_element_request.extension_id,
                                "type": "extensions"
                            }
                        }
                    }
                }
            }
            
            if data_element_request.default_value is not None:
                data_element_data["data"]["attributes"]["default_value"] = data_element_request.default_value
            
            if data_element_request.storage_duration is not None:
                data_element_data["data"]["attributes"]["storage_duration"] = data_element_request.storage_duration
            
            headers = {
                "Accept": ACCEPT_HEADER,
                "Content-Type": CONTENT_TYPE_HEADER,
                "Authorization": f"Bearer {access_token}",
                "X-Api-Key": autotag_config.client_id,
                "X-Gw-Ims-Org-Id": autotag_config.ims
            }
            
            url = f"{REACTOR_BASE_URL}/properties/{property_id}/data_elements"
            
            logger.info("Data Element Details:")
            logger.info(f"   - Name: {data_element_request.name}")
            logger.info(f"   - Descriptor: {data_element_request.delegate_descriptor_id}")
            logger.info(f"   - Extension ID: {data_element_request.extension_id}")
            logger.info(f"   - Settings: {data_element_request.settings}")
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    url,
                    json=data_element_data,
                    headers=headers
                )
                
                if response.status_code in [200, 201]:
                    response_data = response.json()
                    data_element_id = response_data.get("data", {}).get("id")
                    created_at = response_data.get("data", {}).get("attributes", {}).get("created_at")
                    
                    AdobeDataElementService._log_data_element_creation(
                        data_element_request.name, data_element_id, data_element_request.delegate_descriptor_id,
                        created_at, property_id, data_element_request.extension_id, data_element_request.settings
                    )
                    
                    return DataElementCreationResult(
                        data_element_name=data_element_request.name,
                        data_element_id=data_element_id,
                        extension_id=data_element_request.extension_id,
                        success=True
                    )
                else:
                    logger.error(f"Data element creation failed - Status: {response.status_code}, Response: {response.text}")
                    return DataElementCreationResult(
                        data_element_name=data_element_request.name,
                        extension_id=data_element_request.extension_id,
                        success=False,
                        error_message=f"Data element creation failed: {response.status_code} - {response.text}"
                    )
                    
        except Exception as e:
            logger.error(f"Data element creation exception: {str(e)}")
            return DataElementCreationResult(
                data_element_name=data_element_request.name,
                extension_id=data_element_request.extension_id,
                success=False,
                error_message=f"Exception occurred: {str(e)}"
            )
    
    @staticmethod
    async def create_data_element_dynamic(
        property_id: str,
        data_element_request: DynamicDataElementRequest
    ) -> DataElementCreationResult:
        """Create a single data element for a property using dynamic credentials"""
        logger.info(f"🔧 Creating data element (dynamic): {data_element_request.name} for property: {property_id}")
        
        try:
            data_element_data = {
                "data": {
                    "type": "data_elements",
                    "attributes": {
                        "delegate_descriptor_id": data_element_request.delegate_descriptor_id,
                        "name": data_element_request.name,
                        "settings": data_element_request.settings,
                        "enabled": data_element_request.enabled,
                        "clean_text": data_element_request.clean_text,
                        "force_lowercase": data_element_request.force_lowercase
                    },
                    "relationships": {
                        "extension": {
                            "data": {
                                "id": data_element_request.extension_id,
                                "type": "extensions"
                            }
                        }
                    }
                }
            }
            
            if data_element_request.default_value is not None:
                data_element_data["data"]["attributes"]["default_value"] = data_element_request.default_value
            
            if data_element_request.storage_duration is not None:
                data_element_data["data"]["attributes"]["storage_duration"] = data_element_request.storage_duration
            
            headers = {
                "Accept": ACCEPT_HEADER,
                "Content-Type": CONTENT_TYPE_HEADER,
                "Authorization": f"Bearer {data_element_request.bearer_token}",
                "X-Api-Key": data_element_request.api_key,
                "X-Gw-Ims-Org-Id": data_element_request.ims_org
            }
            
            url = f"{REACTOR_BASE_URL}/properties/{property_id}/data_elements"
            
            logger.info("📋 Data Element Details (Dynamic):")
            logger.info(f"   - Name: {data_element_request.name}")
            logger.info(f"   - Descriptor: {data_element_request.delegate_descriptor_id}")
            logger.info(f"   - Extension ID: {data_element_request.extension_id}")
            logger.info(f"   - Settings: {data_element_request.settings}")
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    url,
                    json=data_element_data,
                    headers=headers
                )
                
                if response.status_code in [200, 201]:
                    response_data = response.json()
                    data_element_id = response_data.get("data", {}).get("id")
                    created_at = response_data.get("data", {}).get("attributes", {}).get("created_at")
                    
                    AdobeDataElementService._log_data_element_creation(
                        data_element_request.name, data_element_id, data_element_request.delegate_descriptor_id,
                        created_at, property_id, data_element_request.extension_id, data_element_request.settings
                    )
                    
                    return DataElementCreationResult(
                        data_element_name=data_element_request.name,
                        data_element_id=data_element_id,
                        extension_id=data_element_request.extension_id,
                        success=True
                    )
                else:
                    logger.error(f"Data element creation failed - Status: {response.status_code}, Response: {response.text}")
                    return DataElementCreationResult(
                        data_element_name=data_element_request.name,
                        extension_id=data_element_request.extension_id,
                        success=False,
                        error_message=f"Data element creation failed: {response.status_code} - {response.text}"
                    )
                    
        except Exception as e:
            logger.error(f"Data element creation exception: {str(e)}")
            return DataElementCreationResult(
                data_element_name=data_element_request.name,
                extension_id=data_element_request.extension_id,
                success=False,
                error_message=f"Exception occurred: {str(e)}"
            )
    
    @staticmethod
    def _log_data_element_creation(
        data_element_name: str, data_element_id: str, delegate_descriptor_id: str,
        created_at: str, property_id: str, extension_id: str, settings: str
    ):
        """Log data element creation details"""
        logger.info("=" * 80)
        logger.info("🔧 CREATE NEW DATA ELEMENT - LOG CREATION SUCCESS")
        logger.info("=" * 80)
        logger.info(f" Data Element ID: {data_element_id}")
        logger.info(f"📝 Data Element Name: {data_element_name}")
        logger.info(f"🔧 Delegate Descriptor: {delegate_descriptor_id}")
        logger.info(f"Settings: {settings}")
        logger.info(f"Extension ID: {extension_id}")
        logger.info(f"⏰ Created At: {created_at}")
        logger.info(f"🏠 Property ID: {property_id}")
        logger.info("=" * 80)
    
    @staticmethod
    async def get_property_data_elements(property_id: str, autotag_config: AutotagDB) -> Dict[str, Any]:
        """Get all data elements for a property"""
        try:
            access_token = await AdobeAuthService.get_access_token(autotag_config)
            
            headers = {
                "Accept": ACCEPT_HEADER,
                "Authorization": f"Bearer {access_token}",
                "X-Api-Key": autotag_config.client_id,
                "X-Gw-Ims-Org-Id": autotag_config.ims
            }
            
            url = f"{REACTOR_BASE_URL}/properties/{property_id}/data_elements"
            
            async with httpx.AsyncClient() as client:
                response = await client.get(url, headers=headers)
                
                if response.status_code == 200:
                    return response.json()
                else:
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=f"Failed to retrieve data elements: {response.text}"
                    )
                    
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

# API Endpoints
@router.get("/autotag-configs", response_model=List[Autotag])
async def get_adobe_ready_configs(db: Session = Depends(get_db)):
    """Get autotag configurations that are ready for Adobe AEP integration"""
    statement = select(AutotagDB).where(
        AutotagDB.is_active == True,
        AutotagDB.ims.is_not(None),
        AutotagDB.client_id.is_not(None),
        AutotagDB.client_secret.is_not(None),
        AutotagDB.company_id.is_not(None)
    )
    
    configs = db.exec(statement).all()
    return configs

@router.post("/token/{autotag_id}")
async def get_access_token(autotag_id: int, db: Session = Depends(get_db)):
    """Get OAuth access token using autotag configuration"""
    config = db.get(AutotagDB, autotag_id)
    if not config:
        raise HTTPException(status_code=404, detail=AUTOTAG_CONFIG_NOT_FOUND)
    
    if not config.is_active:
        raise HTTPException(status_code=400, detail="Autotag configuration is not active")
    
    try:
        access_token = await AdobeAuthService.get_access_token(config)
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "autotag_id": autotag_id,
            "message": TOKEN_SUCCESS_MESSAGE
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/config/{autotag_id}/status")
async def check_autotag_adobe_status(autotag_id: int, db: Session = Depends(get_db)):
    """Check if autotag configuration is ready for Adobe AEP integration"""
    config = db.get(AutotagDB, autotag_id)
    if not config:
        raise HTTPException(status_code=404, detail=AUTOTAG_CONFIG_NOT_FOUND)
    
    required_fields = {
        "ims": config.ims,
        "client_id": config.client_id,
        "client_secret": config.client_secret,
        "company_id": config.company_id,
        "scopes": config.scopes
    }
    
    missing_fields = [field for field, value in required_fields.items() if not value]
    is_ready = len(missing_fields) == 0 and config.is_active
    
    return {
        "autotag_id": autotag_id,
        "is_ready": is_ready,
        "is_active": config.is_active,
        "missing_fields": missing_fields,
        "status": "ready" if is_ready else "incomplete",
        "message": "Configuration ready for Adobe AEP integration" if is_ready else f"Missing required fields: {', '.join(missing_fields)}"
    }

# Rule Endpoints
@router.post("/properties/{property_id}/rules", response_model=Dict)
async def create_rule(
    property_id: str, 
    rule_data: RuleData, 
    autotag_config_id: int = Query(...), 
    db: Session = Depends(get_db)
):
    """Create a new rule for a property using autotag configuration"""
    try:
        config = get_autotag_config(autotag_config_id, db)
        
        rule_name = rule_data.data.attributes.name
        enabled = rule_data.data.attributes.enabled
        
        result = await AdobeRuleService.create_rule(
            property_id=property_id,
            rule_name=rule_name,
            enabled=enabled,
            autotag_config=config
        )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating rule: {str(e)}")

@router.post("/properties/{property_id}/rules/dynamic", response_model=Dict)
async def create_rule_dynamic(
    request: Request,
    property_id: str,
    rule_data: RuleData,
    bearer_token: str = Header(..., alias="Bearer-Token"),
    x_api_key: str = Header(..., alias="X-Api-Key"),
    x_gw_ims_org_id: str = Header(..., alias="X-Gw-Ims-Org-Id")
):
    """Create a new rule for a property using dynamic credentials from headers"""
    try:
        logger.info("Received headers:")
        for header_name, header_value in request.headers.items():
            if header_name.lower() in ['authorization', 'x-api-key', 'bearer-token']:
                logger.info(f"  {header_name}: {'*' * 10}")
            else:
                logger.info(f"  {header_name}: {header_value}")
        
        bearer_token_val = bearer_token
        if bearer_token_val and bearer_token_val.startswith(BEARER_PREFIX):
            bearer_token_val = bearer_token_val[7:]
        
        rule_name = rule_data.data.attributes.name
        enabled = rule_data.data.attributes.enabled
        
        logger.info(f"Creating rule '{rule_name}' for property {property_id} with dynamic credentials")
        logger.info(f"API Key: {x_api_key}")
        logger.info(f"IMS Org: {x_gw_ims_org_id}")
        
        result = await AdobeRuleService.create_rule_dynamic(
            property_id=property_id,
            rule_name=rule_name,
            enabled=enabled,
            bearer_token=bearer_token_val,
            api_key=x_api_key,
            ims_org=x_gw_ims_org_id
        )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating rule: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error creating rule: {str(e)}")

class RuleWithCredentialsRequest(BaseModel):
    rule_name: str = Field(..., description="Name of the rule")
    enabled: bool = Field(default=True, description="Whether the rule is enabled")
    bearer_token: str = Field(..., description=BEARER_TOKEN_DESC)
    api_key: str = Field(..., description=API_KEY_DESC)
    ims_org: str = Field(..., description=IMS_ORG_DESC)

@router.post("/properties/{property_id}/rules/simple", response_model=Dict)
async def create_rule_simple(
    property_id: str,
    request_data: RuleWithCredentialsRequest
):
    """Create a new rule for a property using credentials provided in the request body"""
    try:
        logger.info(f"Creating rule '{request_data.rule_name}' for property {property_id} with simplified endpoint")
        logger.info(f"API Key: {request_data.api_key}")
        logger.info(f"IMS Org: {request_data.ims_org}")
        
        bearer_token = request_data.bearer_token
        if bearer_token and bearer_token.startswith(BEARER_PREFIX):
            bearer_token = bearer_token[7:]
        
        result = await AdobeRuleService.create_rule_dynamic(
            property_id=property_id,
            rule_name=request_data.rule_name,
            enabled=request_data.enabled,
            bearer_token=bearer_token,
            api_key=request_data.api_key,
            ims_org=request_data.ims_org
        )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating rule: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error creating rule: {str(e)}")

class LaunchSetupSummaryBody(BaseModel):
    access_token: str = Field(..., description=BEARER_TOKEN_DESC)
    api_key: str = Field(..., description=API_KEY_DESC)
    ims_org: str = Field(..., description=IMS_ORG_DESC)
    report_suite_dev: str = ""
    report_suite_staging: str = ""
    report_suite_prod: str = ""
    project_id: Optional[int] = None


@router.post("/reactor/properties/{property_id}/launch-setup-summary")
async def get_launch_setup_summary(
    property_id: str,
    body: LaunchSetupSummaryBody,
    db: Session = Depends(get_db),
):
    """Return extensions, environments, analytics mapping, and Define Goals deploy catalog."""
    from models import ProjectCompleteDetailsDB
    from services.adobe_launch_setup_summary import build_launch_setup_summary

    project_data: Optional[Dict[str, Any]] = None
    if body.project_id is not None:
        row = db.exec(
            select(ProjectCompleteDetailsDB).where(
                ProjectCompleteDetailsDB.project_id == body.project_id,
                ProjectCompleteDetailsDB.is_active == True,
            )
        ).first()
        if row and isinstance(row.project_data, dict):
            project_data = row.project_data
        elif row and isinstance(row.project_data, str):
            try:
                project_data = json.loads(row.project_data)
            except json.JSONDecodeError:
                project_data = None

    try:
        return await build_launch_setup_summary(
            access_token=body.access_token.strip(),
            api_key=body.api_key.strip(),
            ims_org=body.ims_org.strip(),
            property_id=property_id.strip(),
            report_suite_dev=body.report_suite_dev,
            report_suite_staging=body.report_suite_staging,
            report_suite_prod=body.report_suite_prod,
            project_data=project_data,
        )
    except Exception as exc:
        logger.error("Launch setup summary failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/health")
async def adobe_aep_health():
    """Adobe AEP integration health check"""
    return {
        "service": "Adobe AEP Integration API",
        "status": "healthy",
        "version": "3.0.0",
        "message": "Adobe AEP API Integration with comprehensive property, extension, data element, and rule management"
    }