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

# Constants
REACTOR_BASE_URL = "https://reactor.adobe.io"
IMS_URL = "https://ims-na1.adobelogin.com/ims/token/v2"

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
    autotag_config_id: Optional[int] = Field(None, description="Autotag configuration ID to use")
    
    @validator('domain')
    def validate_domain(cls, v):
        if not v or not re.match(r'^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', v):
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
    bearer_token: str = Field(..., description="Adobe Bearer/Access Token")
    api_key: str = Field(..., description="Adobe API Key / Client ID")
    ims_org: str = Field(..., description="Adobe IMS Organization ID")
    
    @validator('bearer_token')
    def validate_bearer_token(cls, v):
        if not v.strip():
            raise ValueError('Bearer token cannot be empty')
        # Remove 'Bearer ' prefix if present
        return v.replace('Bearer ', '').strip()
    
    @validator('ims_org')
    def validate_ims_org(cls, v):
        if not v.strip():
            raise ValueError('IMS Organization ID cannot be empty')
        return v.strip()

class DynamicPropertyRequest(BaseModel):
    # Adobe credentials
    bearer_token: str = Field(..., description="Adobe Bearer/Access Token")
    api_key: str = Field(..., description="Adobe API Key / Client ID") 
    ims_org: str = Field(..., description="Adobe IMS Organization ID")
    
    # Property details
    domain: str = Field(..., description="Domain name (e.g., demo.xerago.com)")
    platform: str = Field(default="web", description="Platform type: web or mobile")
    property_name: Optional[str] = Field(None, description="Custom property name (optional)")
    
    @validator('bearer_token')
    def validate_bearer_token(cls, v):
        if not v.strip():
            raise ValueError('Bearer token cannot be empty')
        # Remove 'Bearer ' prefix if present
        return v.replace('Bearer ', '').strip()
    
    @validator('domain')
    def validate_domain(cls, v):
        if not v or not re.match(r'^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', v):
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
            raise ValueError('IMS Organization ID cannot be empty')
        return v.strip()

class DynamicAdobeFormatPropertyRequest(BaseModel):
    # Adobe credentials
    bearer_token: str = Field(..., description="Adobe Bearer/Access Token")
    api_key: str = Field(..., description="Adobe API Key / Client ID")
    ims_org: str = Field(..., description="Adobe IMS Organization ID")
    
    # Property data in Adobe format
    data: PropertyRequest
    
    @validator('bearer_token')
    def validate_bearer_token(cls, v):
        if not v.strip():
            raise ValueError('Bearer token cannot be empty')
        return v.replace('Bearer ', '').strip()
    
    @validator('ims_org')
    def validate_ims_org(cls, v):
        if not v.strip():
            raise ValueError('IMS Organization ID cannot be empty')
        return v.strip()

class PropertyWithExtensionsRequest(BaseModel):
    domain: str = Field(..., description="Domain name")
    platform: str = Field(default="web", description="Platform type")
    property_name: Optional[str] = Field(None, description="Custom property name")
    autotag_config_id: int = Field(..., description="Autotag configuration ID to use")
    create_extensions: bool = Field(default=True, description="Create default extensions")
    extension_types: List[str] = Field(
        default=["adobe_client_data_layer", "common_analytics_plugins"],
        description="Extension types to create"
    )

class AdobeFormatWithExtensionsRequest(BaseModel):
    data: PropertyRequest
    autotag_config_id: int = Field(..., description="Autotag configuration ID")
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
    api_key: str = Field(..., description="Adobe API Key / Client ID")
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
        # Create a unique key based on client_id for token storage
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
        """Fetch new token from Adobe IMS using dynamic parameters"""
        params = {
            "grant_type": "client_credentials",
            "client_id": token_params.api_key,
            "client_secret": token_params.client_secret,
            "scope": token_params.scopes
        }
        
        # Construct the IMS URL with /ims/token/v2 endpoint
        ims_url = f"{token_params.ims}/ims/token/v2"
        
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
        import re
        
        # Remove protocol if present
        clean_domain = re.sub(r'^https?://', '', domain)
        
        # Remove www. prefix
        clean_domain = re.sub(r'^www\.', '', clean_domain)
        
        # Clean the domain (remove any trailing slashes or paths)
        clean_domain = clean_domain.split('/')[0]
        
        # Use the new naming convention: staticvalue|domain_name without www.|platform
        return f"01|{clean_domain}|{platform}"
    
    @staticmethod
    async def create_property(
        domain: str, 
        platform: str, 
        autotag_config: AutotagDB,
        custom_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """Create a new property in Adobe AEP using autotag configuration"""
        logger.info(f"🏗️ Creating property for domain: {domain}, platform: {platform}")
        
        access_token = await AdobeAuthService.get_access_token(autotag_config)
        
        property_name = custom_name or AdobePropertyService.generate_property_name(domain, platform)
        
        property_data = {
            "data": {
                "attributes": {
                    "name": property_name,
                    "domains": [domain],
                    "platform": platform
                },
                "type": "properties"
            }
        }
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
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
            
            # ✅ LOG CREATION FOR NEW PROPERTY
            logger.info("=" * 80)
            logger.info("🎉 CREATE NEW PROPERTY - LOG CREATION SUCCESS")
            logger.info("=" * 80)
            logger.info(f"✅ Property ID: {property_id}")
            logger.info(f"📝 Property Name: {property_name}")
            logger.info(f"🌐 Domain: {domain}")
            logger.info(f"📱 Platform: {platform}")
            logger.info(f"🎫 Property Token: {property_token}")
            logger.info(f"⏰ Created At: {created_at}")
            logger.info(f"🏢 Company ID: {autotag_config.company_id}")
            logger.info(f"🔗 Property URL: https://experience.adobe.com/#/@{autotag_config.ims}/launch/properties/{property_id}")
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
        logger.info(f"🏗️ Creating property with dynamic params for domain: {domain}, platform: {platform}")
        
        property_name = custom_name or AdobePropertyService.generate_property_name(domain, platform)
        
        property_data = {
            "data": {
                "attributes": {
                    "name": property_name,
                    "domains": [domain],
                    "platform": platform
                },
                "type": "properties"
            }
        }
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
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
            
            # ✅ LOG CREATION FOR NEW PROPERTY (Dynamic)
            logger.info("=" * 80)
            logger.info("🎉 CREATE NEW PROPERTY (DYNAMIC) - LOG CREATION SUCCESS")
            logger.info("=" * 80)
            logger.info(f"✅ Property ID: {property_id}")
            logger.info(f"📝 Property Name: {property_name}")
            logger.info(f"🌐 Domain: {domain}")
            logger.info(f"📱 Platform: {platform}")
            logger.info(f"🎫 Property Token: {property_token}")
            logger.info(f"⏰ Created At: {created_at}")
            logger.info(f"🏢 Company ID: {company_id}")
            logger.info(f"🔑 API Key: {api_key}")
            logger.info(f"🏛️ IMS Org: {ims_org}")
            logger.info(f"🔗 Property URL: https://experience.adobe.com/#/@{ims_org}/launch/properties/{property_id}")
            logger.info("=" * 80)
            
            return response_data

class AdobeExtensionService:
    # Comprehensive extension templates from the original app.py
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
                    
                # If not successful and not the last attempt, wait before retrying
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt  # Exponential backoff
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
                logger.error(f"❌ Extension type '{extension_type}' not found in templates")
                return ExtensionCreationResult(
                    extension_name=extension_type,
                    success=False,
                    error_message=f"Extension type '{extension_type}' not found in templates"
                )
            
            template = templates[extension_type]
            access_token = await AdobeAuthService.get_access_token(autotag_config)
            
            logger.info(f"📋 Extension Details:")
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
                "Accept": "application/vnd.api+json;revision=1",
                "Content-Type": "application/vnd.api+json",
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
                    extension_name = response_data.get("data", {}).get("attributes", {}).get("name")
                    display_name = response_data.get("data", {}).get("attributes", {}).get("display_name")
                    version = response_data.get("data", {}).get("attributes", {}).get("version")
                    created_at = response_data.get("data", {}).get("attributes", {}).get("created_at")
                    
                    # ✅ LOG CREATION FOR EXTENSIONS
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
                    logger.error(f"❌ Extension creation failed - Status: {response.status_code}, Response: {response.text}")
                    return ExtensionCreationResult(
                        extension_name=template.name,
                        success=False,
                        error_message=f"Extension creation failed: {response.status_code} - {response.text}"
                    )
                    
        except Exception as e:
            logger.error(f"❌ Extension creation exception: {str(e)}")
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
            logger.info("🔧 CREATE NEW EXTENSIONS - LOG CREATION SUCCESS")
            logger.info("📊 Ext 2: Adobe DataLayer API Configuration - LOG CREATION FOR EXT 2 CONFIG")
            logger.info("=" * 80)
            logger.info(f"✅ Extension ID: {extension_id}")
            logger.info(f"📝 Extension Name: {display_name}")
            logger.info(f"🏷️ Extension Type: Adobe Client Data Layer")
            logger.info(f"📦 Package ID: {package_id}")
            logger.info(f"🔢 Version: {version}")
            logger.info(f"⏰ Created At: {created_at}")
            logger.info(f"🏠 Property ID: {property_id}")
            logger.info(f"⚙️ Configuration: Data Layer Name: adobeDataLayer, Inject Library: true")
            logger.info("=" * 80)
            
        elif extension_type == "common_analytics_plugins":
            logger.info("=" * 80)
            logger.info("🔧 CREATE NEW EXTENSIONS - LOG CREATION SUCCESS")
            logger.info("🔌 Ext 3: Common Analytics Plugins - LOG CREATION FOR EXT 3 CONFIG")
            logger.info("=" * 80)
            logger.info(f"✅ Extension ID: {extension_id}")
            logger.info(f"📝 Extension Name: {display_name}")
            logger.info(f"🏷️ Extension Type: Common Analytics Plugins")
            logger.info(f"📦 Package ID: {package_id}")
            logger.info(f"🔢 Version: {version}")
            logger.info(f"⏰ Created At: {created_at}")
            logger.info(f"🏠 Property ID: {property_id}")
            logger.info(f"🔌 Available Plugins: pt, apl, rfl, p_fo, inList, getQueryParam, getPageName, getVisitNum, getNewRepeat, and more")
            logger.info("=" * 80)
            
        elif extension_type == "adobe_analytics":
            logger.info("=" * 80)
            logger.info("🔧 CREATE NEW EXTENSIONS - LOG CREATION SUCCESS")
            logger.info("📈 Ext 1: Adobe Analytics API Configuration - LOG CREATION FOR EXT 1 CONFIG")
            logger.info("=" * 80)
            logger.info(f"✅ Extension ID: {extension_id}")
            logger.info(f"📝 Extension Name: {display_name}")
            logger.info(f"🏷️ Extension Type: Adobe Analytics")
            logger.info(f"📦 Package ID: {package_id}")
            logger.info(f"🔢 Version: {version}")
            logger.info(f"⏰ Created At: {created_at}")
            logger.info(f"🏠 Property ID: {property_id}")
            logger.info(f"⚙️ Configuration: Library Type: managed, Report Suites: configured")
            logger.info("=" * 80)
            
        else:
            logger.info("=" * 80)
            logger.info("🔧 CREATE NEW EXTENSIONS - LOG CREATION SUCCESS")
            logger.info(f"🔧 Extension: {display_name} - LOG CREATION SUCCESS")
            logger.info("=" * 80)
            logger.info(f"✅ Extension ID: {extension_id}")
            logger.info(f"📝 Extension Name: {display_name}")
            logger.info(f"🏷️ Extension Type: {extension_type}")
            logger.info(f"📦 Package ID: {package_id}")
            logger.info(f"🔢 Version: {version}")
            logger.info(f"⏰ Created At: {created_at}")
            logger.info(f"🏠 Property ID: {property_id}")
            logger.info("=" * 80)
    
    @staticmethod
    async def create_extensions_batch(property_id: str, extension_types: List[str], autotag_config: AutotagDB) -> List[ExtensionCreationResult]:
        """Create multiple extensions for a property sequentially with retry logic"""
        logger.info("=" * 80)
        logger.info("🚀 STARTING BATCH EXTENSION CREATION")
        logger.info("=" * 80)
        logger.info(f"🏠 Property ID: {property_id}")
        logger.info(f"🔧 Extensions to create: {', '.join(extension_types)}")
        logger.info(f"📊 Total extensions: {len(extension_types)}")
        logger.info("=" * 80)
        
        results = []
        
        for i, extension_type in enumerate(extension_types, 1):
            logger.info(f"🔄 Creating extension {i}/{len(extension_types)}: {extension_type}")
            result = await AdobeExtensionService.create_extension_with_retry(property_id, extension_type, autotag_config)
            results.append(result)
            
            if result.success:
                logger.info(f"✅ Extension {i} created successfully: {result.extension_id}")
            else:
                logger.error(f"❌ Extension {i} failed: {result.error_message}")
            
            # Add a small delay between requests to avoid rate limiting
            await asyncio.sleep(0.5)
        
        # Summary log
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]
        
        logger.info("=" * 80)
        logger.info("📊 BATCH EXTENSION CREATION SUMMARY")
        logger.info("=" * 80)
        logger.info(f"✅ Successful: {len(successful)}")
        logger.info(f"❌ Failed: {len(failed)}")
        logger.info(f"📈 Success Rate: {(len(successful)/len(extension_types)*100):.1f}%")
        
        if successful:
            logger.info("✅ Successfully created extensions:")
            for result in successful:
                logger.info(f"   - {result.extension_name} ({result.extension_id})")
        
        if failed:
            logger.error("❌ Failed extensions:")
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
                "Accept": "application/vnd.api+json;revision=1",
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

# Enhanced Workflow Service
# Adobe Rule Service for managing rules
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
                "Content-Type": "application/vnd.api+json",
                "Accept": "application/vnd.api+json;revision=1",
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
                    logger.info(f"✅ Rule created successfully: {rule_id}")
                    return rule_data
                else:
                    error_msg = f"Failed to create rule: {response.text}"
                    logger.error(f"❌ {error_msg}")
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=error_msg
                    )
                    
        except Exception as e:
            logger.error(f"❌ Error creating rule: {str(e)}")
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
                "Content-Type": "application/vnd.api+json",
                "Accept": "application/vnd.api+json;revision=1",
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
                    logger.info(f"✅ Rule created successfully: {rule_id}")
                    return rule_data
                else:
                    error_msg = f"Failed to create rule: {response.text}"
                    logger.error(f"❌ {error_msg}")
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=error_msg
                    )
                    
        except Exception as e:
            logger.error(f"❌ Error creating rule: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Error creating rule: {str(e)}")

class AdobeWorkflowService:
    @staticmethod
    async def create_property_with_extensions(
        domain: str, 
        platform: str = "web", 
        property_name: Optional[str] = None, 
        extension_types: List[str] = ["adobe_client_data_layer", "common_analytics_plugins"],
        autotag_config: AutotagDB = None
    ) -> Dict[str, Any]:
        """Complete workflow: Create property and extensions in one operation"""
        property_result = None
        extension_results = []
        
        try:
            logger.info("🚀" * 20)
            logger.info("🚀 STARTING COMPLETE ADOBE AEP WORKFLOW")
            logger.info("🚀" * 20)
            logger.info(f"🌐 Domain: {domain}")
            logger.info(f"📱 Platform: {platform}")
            logger.info(f"📝 Property Name: {property_name or 'Auto-generated'}")
            logger.info(f"🔧 Extensions: {', '.join(extension_types)}")
            logger.info("🚀" * 20)
            
            # Step 1: Create the property
            logger.info("📋 STEP 1: Creating Adobe Launch Property...")
            property_result = await AdobePropertyService.create_property(
                domain=domain,
                platform=platform,
                autotag_config=autotag_config,
                custom_name=property_name
            )
            
            # Extract property ID
            property_id = property_result.get("data", {}).get("id")
            if not property_id:
                raise HTTPException(400, "Failed to extract property ID from response")
            
            # Step 2: Create extensions using the same property ID
            if extension_types:
                logger.info("📋 STEP 2: Creating Extensions for Property...")
                extension_results = await AdobeExtensionService.create_extensions_batch(
                    property_id, extension_types, autotag_config
                )
                
                # Log extension creation results
                successful_extensions = [r for r in extension_results if r.success]
                failed_extensions = [r for r in extension_results if not r.success]
                
                logger.info(f"Extension creation completed: {len(successful_extensions)} successful, {len(failed_extensions)} failed")
                
                for failed in failed_extensions:
                    logger.error(f"Failed to create extension {failed.extension_name}: {failed.error_message}")
            
            # Step 3: Generate summary
            summary = {
                "property_id": property_id,
                "property_name": property_result.get("data", {}).get("attributes", {}).get("name"),
                "domain": domain,
                "platform": platform,
                "extensions_requested": len(extension_types),
                "extensions_successful": len([r for r in extension_results if r.success]),
                "extensions_failed": len([r for r in extension_results if not r.success]),
                "total_time": "N/A"  # Could add timing if needed
            }
            
            # Determine overall success
            overall_success = (
                property_result is not None and 
                (not extension_types or len([r for r in extension_results if not r.success]) == 0)
            )
            
            message = f"Property '{property_id}' created successfully"
            if extension_types:
                if summary["extensions_failed"] == 0:
                    message += f" with all {summary['extensions_successful']} extensions"
                else:
                    message += f" with {summary['extensions_successful']} of {summary['extensions_requested']} extensions"
            
            # Final success log
            logger.info("🎉" * 20)
            logger.info("🎉 ADOBE AEP WORKFLOW COMPLETED SUCCESSFULLY")
            logger.info("🎉" * 20)
            logger.info(f"✅ Property ID: {property_id}")
            logger.info(f"✅ Extensions Created: {summary['extensions_successful']}/{summary['extensions_requested']}")
            logger.info(f"✅ Overall Success: {overall_success}")
            logger.info(f"💬 Message: {message}")
            logger.info("🎉" * 20)
            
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
            logger.error("💥" * 20)
            logger.error("💥 ADOBE AEP WORKFLOW FAILED")
            logger.error("💥" * 20)
            logger.error(f"❌ Error: {str(e)}")
            logger.error("💥" * 20)
            raise HTTPException(500, f"Property creation workflow failed: {str(e)}")

# Helper function to get autotag config
def get_autotag_config(autotag_id: int, db: Session) -> AutotagDB:
    """Get autotag configuration by ID"""
    autotag_config = db.get(AutotagDB, autotag_id)
    if not autotag_config:
        raise HTTPException(status_code=404, detail=f"Autotag configuration {autotag_id} not found")
    if not autotag_config.is_active:
        raise HTTPException(status_code=400, detail=f"Autotag configuration {autotag_id} is not active")
    return autotag_config

# =============================================================================
# API ENDPOINTS - COMPREHENSIVE ADOBE AEP INTEGRATION
# =============================================================================

# Authentication Endpoints
@router.post("/auth/token/dynamic", response_model=dict)
async def get_access_token_dynamic(token_params: TokenRequestParams):
    """🔑 Get OAuth access token from Adobe IMS using dynamic client parameters
    
    Creates token using the URL format: https://{{IMS}}/ims/token/v2?grant_type=client_credentials&client_id={{API_KEY}}&client_secret={{CLIENT_SECRET}}&scope={{SCOPES}}
    
    Required parameters:
    - api_key: Adobe API Key / Client ID
    - client_secret: Adobe Client Secret
    
    Optional parameters (with defaults):
    - ims: IMS URL (default: https://ims-na1.adobelogin.com)
    - scopes: OAuth Scopes (default: standard Adobe scopes)
    """
    try:
        access_token = await AdobeAuthService.get_access_token_dynamic(token_params)
        
        # Build the final API URL for reference
        final_url = f"{token_params.ims}/ims/token/v2?grant_type=client_credentials&client_id={token_params.api_key}&client_secret={token_params.client_secret}&scope={token_params.scopes}"
        
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "message": "Token retrieved successfully using dynamic parameters",
            "final_api_url": final_url,
            "parameters_used": {
                "ims": token_params.ims,
                "api_key": token_params.api_key,
                "scopes": token_params.scopes,
                "client_secret": "***HIDDEN***"
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/auth/token/{autotag_id}", response_model=dict)
async def get_access_token_for_config(autotag_id: int, db: Session = Depends(get_db)):
    """Get OAuth access token from Adobe IMS using autotag configuration"""
    try:
        autotag_config = get_autotag_config(autotag_id, db)
        access_token = await AdobeAuthService.get_access_token(autotag_config)
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "message": "Token retrieved successfully",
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
    autotag_config = get_autotag_config(autotag_id, db)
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
        autotag_config = get_autotag_config(request.autotag_config_id, db)
        
        if not request.create_extensions:
            # Just create property without extensions
            property_result = await AdobePropertyService.create_property(
                domain=request.domain,
                platform=request.platform,
                autotag_config=autotag_config,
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
        
        # Create property with extensions
        result = await AdobeWorkflowService.create_property_with_extensions(
            domain=request.domain,
            platform=request.platform,
            property_name=request.property_name,
            extension_types=request.extension_types or ["adobe_client_data_layer", "common_analytics_plugins"],
            autotag_config=autotag_config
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
        autotag_config = get_autotag_config(request.autotag_config_id, db)
        
        # Validate company ID
        if company_id != autotag_config.company_id:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid company ID. Expected: {autotag_config.company_id}"
            )
        
        # Extract data from Adobe format
        if not request.data.attributes.domains:
            raise HTTPException(status_code=400, detail="At least one domain is required")
        
        domain = request.data.attributes.domains[0]
        platform = request.data.attributes.platform
        custom_name = request.data.attributes.name
        
        # Validate inputs
        if not domain or not re.match(r'^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', domain):
            raise HTTPException(status_code=400, detail="Invalid domain format")
        
        if platform.lower() not in ['web', 'mobile']:
            raise HTTPException(status_code=400, detail="Platform must be either 'web' or 'mobile'")
        
        if not request.create_extensions:
            # Just create property without extensions
            property_result = await AdobePropertyService.create_property(
                domain=domain.lower().strip(),
                platform=platform.lower(),
                autotag_config=autotag_config,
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
        
        # Create property with extensions
        result = await AdobeWorkflowService.create_property_with_extensions(
            domain=domain.lower().strip(),
            platform=platform.lower(),
            property_name=custom_name,
            extension_types=request.extension_types or ["adobe_client_data_layer", "common_analytics_plugins"],
            autotag_config=autotag_config
        )
        
        return PropertyWithExtensionsResponse(**result)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Property Management Endpoints
@router.post("/properties/dynamic/{company_id}", response_model=dict)
async def create_property_dynamic_endpoint(company_id: str, request: DynamicPropertyRequest):
    """🏗️ Create a new property using dynamic parameters (Bearer token, API key, IMS org)
    
    Request body includes:
    - bearer_token: Adobe Bearer/Access Token
    - api_key: Adobe API Key / Client ID
    - ims_org: Adobe IMS Organization ID
    - domain: Domain name for the property
    - platform: Platform type (web/mobile)
    - property_name: Optional custom property name
    
    Company ID is passed as path parameter.
    """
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
                "bearer_token": "***HIDDEN***",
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
        # Check if we have the token in the session or use the provided header
        bearer_token = None
        api_key = None
        
        if hasattr(request.session, "adobe_tokens") and request.session["adobe_tokens"].get("access_token"):
            bearer_token = request.session["adobe_tokens"].get("access_token")
            api_key = request.session["adobe_tokens"].get("api_key")
        elif authorization and x_api_key:
            bearer_token = authorization.replace("Bearer ", "")
            api_key = x_api_key
        else:
            raise HTTPException(
                status_code=401,
                detail="No authentication token found. Please authenticate first."
            )
            
        # Construct the Adobe Launch API URL
        api_url = f"https://reactor.adobe.io/companies/{company_id}/properties"
        
        # Prepare the request headers
        headers = {
            "Authorization": f"Bearer {bearer_token}",
            "X-Api-Key": api_key,
            "Content-Type": "application/vnd.api+json",
            "Accept": "application/vnd.api+json;revision=1"
        }
        
        if x_gw_ims_org_id:
            headers["X-Gw-Ims-Org-Id"] = x_gw_ims_org_id
        
        # Prepare the request payload
        payload = {
            "data": {
                "attributes": {
                    "name": property_data.name,
                    "domains": property_data.domains,
                    "platform": property_data.platform
                },
                "type": "properties"
            }
        }
        
        # Log the request for debugging
        logger.info(f"Making request to Adobe API: {api_url}")
        logger.info(f"Headers: {headers}")
        logger.info(f"Payload: {payload}")
        
        # Make the actual request to Adobe Launch API
        async with httpx.AsyncClient() as client:
            response = await client.post(
                api_url, 
                headers=headers,
                json=payload,
                timeout=30.0  # Increase timeout to 30 seconds
            )
            
            # Log the response for debugging
            logger.info(f"Adobe API response status: {response.status_code}")
            logger.info(f"Adobe API response: {response.text}")
            
            if response.status_code not in (200, 201):
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Adobe Launch API error: {response.text}"
                )
            
            property_response = response.json()
            
            # Store the property ID in the session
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
        autotag_config = get_autotag_config(autotag_config_id, db)
        
        # Validate company ID matches configuration
        if company_id != autotag_config.company_id:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid company ID. Expected: {autotag_config.company_id}"
            )
        
        # Extract domain from the domains array
        if not request.data.attributes.domains:
            raise HTTPException(status_code=400, detail="At least one domain is required")
        
        domain = request.data.attributes.domains[0]  # Take first domain
        platform = request.data.attributes.platform
        custom_name = request.data.attributes.name
        
        # Validate domain
        if not domain or not re.match(r'^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', domain):
            raise HTTPException(status_code=400, detail="Invalid domain format")
        
        # Validate platform
        if platform.lower() not in ['web', 'mobile']:
            raise HTTPException(status_code=400, detail="Platform must be either 'web' or 'mobile'")
        
        result = await AdobePropertyService.create_property(
            domain=domain.lower().strip(),
            platform=platform.lower(),
            autotag_config=autotag_config,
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
        autotag_config = None
        if request.autotag_config_id:
            autotag_config = get_autotag_config(request.autotag_config_id, db)
        else:
            # Get first active autotag config if none specified
            statement = select(AutotagDB).where(AutotagDB.is_active == True)
            autotag_config = db.exec(statement).first()
            if not autotag_config:
                raise HTTPException(status_code=400, detail="No active autotag configuration found. Please specify autotag_config_id.")
        
        result = await AdobePropertyService.create_property(
            domain=request.domain,
            platform=request.platform,
            autotag_config=autotag_config,
            custom_name=request.property_name
        )
        return result
        
    except HTTPException:
        raise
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
    autotag = db.get(AutotagDB, autotag_id)
    if not autotag:
        raise HTTPException(status_code=404, detail="Autotag configuration not found")
    
    if not autotag.is_active:
        raise HTTPException(status_code=400, detail="Autotag configuration is not active")
    
    try:
        access_token = await AdobeAuthService.get_access_token(autotag)
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "autotag_id": autotag_id,
            "message": "Token retrieved successfully"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/properties")
async def create_property(
    request: CreatePropertyRequest,
    db: Session = Depends(get_db)
):
    """Create a new Adobe AEP property using autotag configuration"""
    # Get autotag configuration
    if request.autotag_config_id:
        autotag = db.get(AutotagDB, request.autotag_config_id)
        if not autotag:
            raise HTTPException(status_code=404, detail="Autotag configuration not found")
    else:
        # Get first active autotag config
        statement = select(AutotagDB).where(AutotagDB.is_active == True)
        autotag = db.exec(statement).first()
        if not autotag:
            raise HTTPException(status_code=404, detail="No active autotag configuration found")
    
    try:
        result = await AdobePropertyService.create_property(
            domain=request.domain,
            platform=request.platform,
            autotag_config=autotag,
            custom_name=request.property_name
        )
        
        return {
            "property": result,
            "autotag_config_used": {
                "id": autotag.id,
                "ims": autotag.ims,
                "company_id": autotag.company_id
            },
            "success": True,
            "message": "Property created successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/workflow/property-with-extensions")
async def create_property_with_extensions_workflow(
    request: PropertyWithExtensionsRequest,
    db: Session = Depends(get_db)
):
    """Complete workflow: Create property and extensions using autotag configuration"""
    # Get autotag configuration
    autotag = db.get(AutotagDB, request.autotag_config_id)
    if not autotag:
        raise HTTPException(status_code=404, detail="Autotag configuration not found")
    
    if not autotag.is_active:
        raise HTTPException(status_code=400, detail="Autotag configuration is not active")
    
    try:
        # Step 1: Create property
        property_result = await AdobePropertyService.create_property(
            domain=request.domain,
            platform=request.platform,
            autotag_config=autotag,
            custom_name=request.property_name
        )
        
        property_id = property_result.get("data", {}).get("id")
        
        # For now, just return property creation result
        # Extension creation would require additional Adobe API integration
        
        return {
            "property": property_result,
            "extensions": [],  # Would be implemented with extension creation logic
            "autotag_config_used": {
                "id": autotag.id,
                "ims": autotag.ims,
                "company_id": autotag.company_id,
                "property_id": autotag.property_id
            },
            "summary": {
                "property_id": property_id,
                "domain": request.domain,
                "platform": request.platform,
                "extensions_requested": len(request.extension_types) if request.create_extensions else 0,
                "extensions_created": 0  # Would be updated when extensions are implemented
            },
            "success": True,
            "message": f"Property '{property_id}' created successfully using autotag configuration {autotag.id}"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/config/{autotag_id}/status")
async def check_autotag_adobe_status(autotag_id: int, db: Session = Depends(get_db)):
    """Check if autotag configuration is ready for Adobe AEP integration"""
    autotag = db.get(AutotagDB, autotag_id)
    if not autotag:
        raise HTTPException(status_code=404, detail="Autotag configuration not found")
    
    required_fields = {
        "ims": autotag.ims,
        "client_id": autotag.client_id,
        "client_secret": autotag.client_secret,
        "company_id": autotag.company_id,
        "scopes": autotag.scopes
    }
    
    missing_fields = [field for field, value in required_fields.items() if not value]
    is_ready = len(missing_fields) == 0 and autotag.is_active
    
    return {
        "autotag_id": autotag_id,
        "is_ready": is_ready,
        "is_active": autotag.is_active,
        "missing_fields": missing_fields,
        "status": "ready" if is_ready else "incomplete",
        "message": "Configuration ready for Adobe AEP integration" if is_ready else f"Missing required fields: {', '.join(missing_fields)}"
    }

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
        autotag_config = get_autotag_config(autotag_config_id, db)
        result = await AdobeExtensionService.create_extension_with_retry(property_id, extension_type, autotag_config)
        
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
        autotag_config = get_autotag_config(autotag_config_id, db)
        results = await AdobeExtensionService.create_extensions_batch(
            property_id, request.extension_types, autotag_config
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
    """Create all default extensions (adobe_client_data_layer and common_analytics_plugins) for a property"""
    try:
        autotag_config = get_autotag_config(autotag_config_id, db)
        default_extensions = ["adobe_client_data_layer", "common_analytics_plugins"]
        
        results = await AdobeExtensionService.create_extensions_batch(
            property_id, default_extensions, autotag_config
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
        autotag_config = get_autotag_config(autotag_config_id, db)
        return await AdobeExtensionService.get_property_extensions(property_id, autotag_config)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Logging endpoints
@router.get("/logs/recent")
async def get_recent_logs(lines: int = 50):
    """Get recent log entries from system log file"""
    try:
        log_path = Path("adobe_aep_integration.log")
        if not log_path.exists():
            return {"logs": [], "message": "Log file not found"}
        
        with open(log_path, 'r') as f:
            all_lines = f.readlines()
            recent_lines = all_lines[-lines:] if len(all_lines) > lines else all_lines
        
        return {
            "logs": [line.strip() for line in recent_lines],
            "total_lines": len(all_lines),
            "returned_lines": len(recent_lines)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/health")
async def adobe_aep_health():
    """Adobe AEP integration health check with comprehensive endpoint listing"""
    return {
        "service": "Adobe AEP Integration API",
        "status": "healthy",
        "version": "3.0.0",
        "features": [
            "Property Management",
            "Extension Management", 
            "Rule Management",
            "Data Element Management",
            "OAuth Token Management with Dynamic Parameters",
            "Client-Side Parameter Support",
            "Automated Workflows",
            "Batch Processing",
            "Retry Logic",
            "Enhanced Logging",
            "Autotag Configuration Integration",
            "Template-based Creation",
            "Bulk Operations"
        ],
        "main_endpoints": {
            "dynamic_auth": "/api/adobe/auth/token/dynamic",
            "dynamic_property": "/api/adobe/properties/dynamic/{company_id}",
            "dynamic_property_adobe_format": "/api/adobe/companies/{company_id}/properties/dynamic",
            "workflow": "/api/adobe/workflow/property-with-extensions",
            "adobe_format_workflow": "/api/adobe/workflow/companies/{company_id}/property-with-extensions",
            "properties": "/api/adobe/properties",
            "extensions": "/api/adobe/properties/{property_id}/extensions",
            "extension_templates": "/api/adobe/extensions/templates",
            "data_elements": "/api/adobe/properties/{property_id}/data-elements",
            "data_element_templates": "/api/adobe/data-elements/templates",
            "rules": "/api/adobe/properties/{property_id}/rules",
            "rules_dynamic": "/api/adobe/properties/{property_id}/rules/dynamic",
            "rules_simple": "/api/adobe/properties/{property_id}/rules/simple",
            "rules_fallback": "/api/adobe/properties/{property_id}/rules/fallback",
            "token_autotag": "/api/adobe/auth/token/{autotag_id}",
            "configs": "/api/adobe/autotag-configs"
        },
        "authentication": [
            "POST /api/adobe/auth/token/dynamic - Get OAuth token with dynamic parameters",
            "GET /api/adobe/token/status/dynamic/{api_key} - Check dynamic token status",
            "POST /api/adobe/auth/token/{autotag_id} - Get OAuth token with autotag config",
            "GET /api/adobe/token/status/{autotag_id} - Check autotag token status"
        ],
        "property_management": [
            "POST /api/adobe/properties/dynamic/{company_id} - Create property (dynamic params)",
            "POST /api/adobe/companies/{company_id}/properties/dynamic - Create property (Adobe format + dynamic)",
            "POST /api/adobe/properties - Create property (simplified with autotag)",
            "POST /api/adobe/companies/{company_id}/properties - Create property (Adobe format with autotag)",
            "POST /api/adobe/workflow/property-with-extensions - Complete workflow"
        ],
        "extension_management": [
            "GET /api/adobe/extensions/templates - Get available templates",
            "GET /api/adobe/properties/{property_id}/extensions - Get property extensions",
            "POST /api/adobe/properties/{property_id}/extensions/{type} - Create single extension",
            "POST /api/adobe/properties/{property_id}/extensions/batch - Create multiple extensions",
            "POST /api/adobe/properties/{property_id}/extensions/all - Create default extensions"
        ],
        "data_element_management": [
            "GET /api/adobe/data-elements/templates - Get all data element templates",
            "GET /api/adobe/data-elements/templates/category/{category} - Get templates by category",
            "GET /api/adobe/data-elements/templates/extension/{extension_type} - Get templates by extension type",
            "GET /api/adobe/properties/{property_id}/data-elements - Get property data elements",
            "POST /api/adobe/properties/{property_id}/data-elements - Create single data element (autotag)",
            "POST /api/adobe/properties/{property_id}/data-elements/adobe-format - Create data element (Adobe format)",
            "POST /api/adobe/properties/{property_id}/data-elements/dynamic - Create data element (dynamic credentials)",
            "POST /api/adobe/properties/{property_id}/data-elements/batch - Create multiple data elements (autotag)",
            "POST /api/adobe/properties/{property_id}/data-elements/batch-dynamic - Create multiple data elements (dynamic)",
            "POST /api/adobe/properties/{property_id}/data-elements/from-template/{template_key} - Create from template"
        ],
        "rule_management": [
            "POST /api/adobe/properties/{property_id}/rules - Create rule with autotag config",
            "POST /api/adobe/properties/{property_id}/rules/dynamic - Create rule with dynamic credentials",
            "POST /api/adobe/properties/{property_id}/rules/simple - Create rule with credentials in body",
            "POST /api/adobe/properties/{property_id}/rules/fallback - Super flexible rule creation (JSON, form, headers)"
        ],
        "templates_and_utilities": [
            "GET /api/adobe/data-elements/templates - Available data element templates",
            "GET /api/adobe/extensions/templates - Available extension templates",
            "Categories: datalayer, page_info, analytics",
            "Extension Types: adobe_client_data_layer, core, common_analytics_plugins"
        ],
        "bulk_operations": [
            "POST /api/adobe/properties/{property_id}/data-elements/batch - Bulk data element creation",
            "POST /api/adobe/properties/{property_id}/data-elements/batch-dynamic - Bulk data element creation (dynamic)",
            "POST /api/adobe/properties/{property_id}/extensions/batch - Bulk extension creation",
            "Support for 6+ data elements in single request"
        ],
        "logging": [
            "GET /api/adobe/logs/recent - Get recent system logs"
        ],
        "message": "Adobe AEP API Integration with comprehensive property, extension, data element, and rule management using autotag configurations and dynamic credentials. Full support for bulk operations and template-based creation."
    } 

class AdobeAuthRequest(BaseModel):
    ims: str
    api_key: str
    client_secret: str
    scopes: str

@router.post("/auth/token/dynamic", response_model=Dict)
async def get_adobe_auth_token(
    auth_data: AdobeAuthRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """Generate Adobe authentication token using provided credentials"""
    try:
        # Construct the actual Adobe IMS API URL
        ims_url = f"{auth_data.ims}/ims/token/v2"
        
        # Prepare the request parameters
        params = {
            "grant_type": "client_credentials",
            "client_id": auth_data.api_key,
            "client_secret": auth_data.client_secret,
            "scope": auth_data.scopes
        }
        
        # Make the actual request to Adobe IMS API
        async with httpx.AsyncClient() as client:
            response = await client.post(ims_url, params=params)
            
            if response.status_code != 200:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Adobe IMS API error: {response.text}"
                )
            
            token_data = response.json()
            
            # Store the token in the session
            if not hasattr(request.session, "adobe_tokens"):
                request.session["adobe_tokens"] = {}
                
            request.session["adobe_tokens"]["access_token"] = token_data.get("access_token")
            request.session["adobe_tokens"]["token_type"] = token_data.get("token_type")
            request.session["adobe_tokens"]["api_key"] = auth_data.api_key
            request.session["adobe_tokens"]["expires_at"] = datetime.now().timestamp() + token_data.get("expires_in", 86400)
            
            # Return the token response with additional information
            return {
                "access_token": token_data.get("access_token"),
                "token_type": token_data.get("token_type", "Bearer"),
                "message": "Token retrieved successfully using dynamic parameters",
                "final_api_url": f"{ims_url}?grant_type=client_credentials&client_id={auth_data.api_key}&client_secret=***HIDDEN***&scope={auth_data.scopes}",
                "parameters_used": {
                    "ims": auth_data.ims,
                    "api_key": auth_data.api_key,
                    "scopes": auth_data.scopes,
                    "client_secret": "***HIDDEN***"
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error generating Adobe authentication token: {str(e)}"
        )

@router.post("/auth", response_model=Dict)
async def get_adobe_auth_token(
    auth_data: AdobeAuthRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """Get Adobe Auth Token using client credentials"""
    try:
        # Create token params
        token_params = TokenRequestParams(
            ims=auth_data.ims,
            api_key=auth_data.api_key,
            client_secret=auth_data.client_secret,
            scopes=auth_data.scopes
        )
        
        access_token = await AdobeAuthService.get_access_token_dynamic(token_params)
        
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "message": "Token retrieved successfully",
            "api_key": auth_data.api_key
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting Adobe auth token: {str(e)}")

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
        autotag_config = get_autotag_config(autotag_config_id, db)
        
        rule_name = rule_data.data.attributes.name
        enabled = rule_data.data.attributes.enabled
        
        result = await AdobeRuleService.create_rule(
            property_id=property_id,
            rule_name=rule_name,
            enabled=enabled,
            autotag_config=autotag_config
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
        # Log all headers for debugging
        logger.info("Received headers:")
        for header_name, header_value in request.headers.items():
            # Mask sensitive values
            if header_name.lower() in ['authorization', 'x-api-key', 'bearer-token']:
                logger.info(f"  {header_name}: {'*' * 10}")
            else:
                logger.info(f"  {header_name}: {header_value}")
        
        # Use bearer_token directly from header
        bearer_token_val = bearer_token
        if bearer_token_val and bearer_token_val.startswith("Bearer "):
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

# New model for simplified rule creation with credentials in body
class RuleWithCredentialsRequest(BaseModel):
    rule_name: str = Field(..., description="Name of the rule")
    enabled: bool = Field(default=True, description="Whether the rule is enabled")
    bearer_token: str = Field(..., description="Adobe Bearer/Access Token")
    api_key: str = Field(..., description="Adobe API Key / Client ID")
    ims_org: str = Field(..., description="Adobe IMS Organization ID")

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
        
        # Extract bearer token if it has Bearer prefix
        bearer_token = request_data.bearer_token
        if bearer_token and bearer_token.startswith("Bearer "):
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

@router.post("/properties/{property_id}/rules/fallback", response_model=Dict)
async def create_rule_fallback(
    request: Request,
    property_id: str
):
    """Fallback endpoint for creating rules that accepts any form of input (JSON, form, headers)"""
    try:
        logger.info(f"Creating rule for property {property_id} with fallback endpoint")
        
        # Initialize variables
        rule_name = None
        enabled = True
        bearer_token = None
        api_key = None
        ims_org = None
        
        # Try to get data from headers
        headers = {k.lower(): v for k, v in request.headers.items()}
        
        # Get authorization from header
        authorization = headers.get('authorization') or headers.get('bearer')
        if authorization:
            logger.info("Found authorization in headers")
            bearer_token = authorization
            if bearer_token.startswith("Bearer "):
                bearer_token = bearer_token[7:]
        
        # Get API key from header
        api_key_header = headers.get('x-api-key')
        if api_key_header:
            logger.info("Found API key in headers")
            api_key = api_key_header
            
        # Get IMS org from header
        ims_org_header = headers.get('x-gw-ims-org-id')
        if ims_org_header:
            logger.info("Found IMS org ID in headers")
            ims_org = ims_org_header
        
        # Try to get data from body (JSON)
        try:
            content_type = headers.get('content-type', '')
            
            if 'application/json' in content_type:
                # Parse JSON body
                body = await request.json()
                logger.info(f"Parsed JSON body: {body}")
                
                # Extract fields from various possible formats
                if isinstance(body, dict):
                    # Direct fields
                    if 'rule_name' in body:
                        rule_name = body['rule_name']
                    elif 'name' in body:
                        rule_name = body['name']
                        
                    if 'enabled' in body:
                        enabled = body['enabled']
                        
                    if 'bearer_token' in body and not bearer_token:
                        bearer_token = body['bearer_token']
                    elif 'access_token' in body and not bearer_token:
                        bearer_token = body['access_token']
                        
                    if 'api_key' in body and not api_key:
                        api_key = body['api_key']
                    elif 'client_id' in body and not api_key:
                        api_key = body['client_id']
                        
                    if 'ims_org' in body and not ims_org:
                        ims_org = body['ims_org']
                    elif 'organization_id' in body and not ims_org:
                        ims_org = body['organization_id']
                    
                    # Adobe API format
                    if 'data' in body and isinstance(body['data'], dict):
                        data = body['data']
                        
                        if 'attributes' in data and isinstance(data['attributes'], dict):
                            attributes = data['attributes']
                            
                            if 'name' in attributes and not rule_name:
                                rule_name = attributes['name']
                                
                            if 'enabled' in attributes:
                                enabled = attributes['enabled']
            
            elif 'application/x-www-form-urlencoded' in content_type or 'multipart/form-data' in content_type:
                # Parse form data
                form = await request.form()
                logger.info(f"Parsed form data: {form}")
                
                if 'rule_name' in form:
                    rule_name = form['rule_name']
                elif 'name' in form:
                    rule_name = form['name']
                    
                if 'enabled' in form:
                    enabled_val = form['enabled']
                    enabled = enabled_val.lower() in ['true', '1', 'yes', 'y']
                    
                if 'bearer_token' in form and not bearer_token:
                    bearer_token = form['bearer_token']
                elif 'access_token' in form and not bearer_token:
                    bearer_token = form['access_token']
                    
                if 'api_key' in form and not api_key:
                    api_key = form['api_key']
                elif 'client_id' in form and not api_key:
                    api_key = form['client_id']
                    
                if 'ims_org' in form and not ims_org:
                    ims_org = form['ims_org']
                elif 'organization_id' in form and not ims_org:
                    ims_org = form['organization_id']
                
        except Exception as e:
            logger.error(f"Error parsing request body: {str(e)}")
            # Continue with what we have from headers
        
        # Validate required fields
        if not rule_name:
            rule_name = f"Rule created via fallback API - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            logger.info(f"No rule name provided, using default: {rule_name}")
            
        if not bearer_token:
            raise HTTPException(
                status_code=400,
                detail="Bearer token is required. Provide it in the Authorization header or in the request body."
            )
            
        if not api_key:
            raise HTTPException(
                status_code=400,
                detail="API key is required. Provide it in the X-Api-Key header or in the request body."
            )
            
        if not ims_org:
            raise HTTPException(
                status_code=400,
                detail="IMS organization ID is required. Provide it in the X-Gw-Ims-Org-Id header or in the request body."
            )
        
        # Log the final values
        logger.info(f"Creating rule with the following parameters:")
        logger.info(f"  Property ID: {property_id}")
        logger.info(f"  Rule Name: {rule_name}")
        logger.info(f"  Enabled: {enabled}")
        logger.info(f"  API Key: {api_key}")
        logger.info(f"  IMS Org: {ims_org}")
        
        # Create the rule
        result = await AdobeRuleService.create_rule_dynamic(
            property_id=property_id,
            rule_name=rule_name,
            enabled=enabled,
            bearer_token=bearer_token,
            api_key=api_key,
            ims_org=ims_org
        )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating rule: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error creating rule: {str(e)}")

# =============================================================================
# DATA ELEMENT MODELS AND SERVICES
# =============================================================================

# Data Element Models
class DataElementAttributes(BaseModel):
    delegate_descriptor_id: str = Field(..., description="Delegate descriptor ID for the data element")
    name: str = Field(..., description="Name of the data element")
    settings: str = Field(..., description="JSON string containing data element settings")
    enabled: bool = Field(default=True, description="Whether the data element is enabled")
    clean_text: bool = Field(default=False, description="Whether to clean text")
    force_lowercase: bool = Field(default=False, description="Whether to force lowercase")
    default_value: Optional[str] = Field(None, description="Default value for the data element")
    storage_duration: Optional[str] = Field(None, description="Storage duration")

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

# Simplified Data Element Request Models
class SimpleDataElementRequest(BaseModel):
    name: str = Field(..., description="Name of the data element")
    delegate_descriptor_id: str = Field(..., description="Delegate descriptor ID")
    settings: str = Field(..., description="JSON string containing settings")
    extension_id: str = Field(..., description="Extension ID to link to")
    enabled: bool = Field(default=True, description="Whether the data element is enabled")
    clean_text: bool = Field(default=False, description="Whether to clean text")
    force_lowercase: bool = Field(default=False, description="Whether to force lowercase")
    default_value: Optional[str] = Field(None, description="Default value")
    storage_duration: Optional[str] = Field(None, description="Storage duration")

# Dynamic Data Element Request with Credentials
class DynamicDataElementRequest(BaseModel):
    # Adobe credentials
    bearer_token: str = Field(..., description="Adobe Bearer/Access Token")
    api_key: str = Field(..., description="Adobe API Key / Client ID")
    ims_org: str = Field(..., description="Adobe IMS Organization ID")
    
    # Data element details
    name: str = Field(..., description="Name of the data element")
    delegate_descriptor_id: str = Field(..., description="Delegate descriptor ID")
    settings: str = Field(..., description="JSON string containing settings")
    extension_id: str = Field(..., description="Extension ID to link to")
    enabled: bool = Field(default=True, description="Whether the data element is enabled")
    clean_text: bool = Field(default=False, description="Whether to clean text")
    force_lowercase: bool = Field(default=False, description="Whether to force lowercase")
    default_value: Optional[str] = Field(None, description="Default value")
    storage_duration: Optional[str] = Field(None, description="Storage duration")
    
    @validator('bearer_token')
    def validate_bearer_token(cls, v):
        if not v.strip():
            raise ValueError('Bearer token cannot be empty')
        return v.replace('Bearer ', '').strip()
    
    @validator('ims_org')
    def validate_ims_org(cls, v):
        if not v.strip():
            raise ValueError('IMS Organization ID cannot be empty')
        return v.strip()

# Bulk Data Element Creation Models
class BulkDataElementItem(BaseModel):
    name: str = Field(..., description="Name of the data element")
    delegate_descriptor_id: str = Field(..., description="Delegate descriptor ID")
    settings: str = Field(..., description="JSON string containing settings")
    extension_id: str = Field(..., description="Extension ID to link to")
    enabled: bool = Field(default=True, description="Whether the data element is enabled")
    clean_text: bool = Field(default=False, description="Whether to clean text")
    force_lowercase: bool = Field(default=False, description="Whether to force lowercase")
    default_value: Optional[str] = Field(None, description="Default value")
    storage_duration: Optional[str] = Field(None, description="Storage duration")

class BulkDataElementRequest(BaseModel):
    data_elements: List[BulkDataElementItem] = Field(..., description="List of data elements to create")
    autotag_config_id: int = Field(..., description="Autotag configuration ID to use")

class BulkDataElementDynamicRequest(BaseModel):
    # Adobe credentials
    bearer_token: str = Field(..., description="Adobe Bearer/Access Token")
    api_key: str = Field(..., description="Adobe API Key / Client ID")
    ims_org: str = Field(..., description="Adobe IMS Organization ID")
    
    # Data elements list
    data_elements: List[BulkDataElementItem] = Field(..., description="List of data elements to create")
    
    @validator('bearer_token')
    def validate_bearer_token(cls, v):
        if not v.strip():
            raise ValueError('Bearer token cannot be empty')
        return v.replace('Bearer ', '').strip()

# Data Element Creation Result Models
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

# Predefined Data Element Templates
class DataElementTemplate(BaseModel):
    name: str
    delegate_descriptor_id: str
    settings: str
    description: str
    extension_type: str  # Which extension this belongs to
    category: str  # e.g., "datalayer", "page_info", "analytics"

class AdobeDataElementService:
    # Comprehensive data element templates based on your cURL examples
    DATA_ELEMENT_TEMPLATES = {
        # Adobe Client Data Layer Templates
        "datalayer_computed_state": DataElementTemplate(
            name="Data Layer - Computed State",
            delegate_descriptor_id="gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
            settings='{"path":"form.name"}',
            description="Adobe Client Data Layer computed state data element",
            extension_type="adobe_client_data_layer",
            category="datalayer"
        ),
        "datalayer_form_name": DataElementTemplate(
            name="Form Name",
            delegate_descriptor_id="gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
            settings='{"path":"form.name"}',
            description="Form name from data layer",
            extension_type="adobe_client_data_layer",
            category="datalayer"
        ),
        "datalayer_page_name": DataElementTemplate(
            name="Page Name",
            delegate_descriptor_id="gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
            settings='{"path":"page.name"}',
            description="Page name from data layer",
            extension_type="adobe_client_data_layer",
            category="datalayer"
        ),
        "datalayer_user_id": DataElementTemplate(
            name="User ID",
            delegate_descriptor_id="gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
            settings='{"path":"user.id"}',
            description="User ID from data layer",
            extension_type="adobe_client_data_layer",
            category="datalayer"
        ),
        
        # Core Extension Templates (Page Info)
        "page_info_url": DataElementTemplate(
            name="Page Info - URL",
            delegate_descriptor_id="core::dataElements::page-info",
            settings='{"attribute":"url"}',
            description="Current page URL",
            extension_type="core",
            category="page_info"
        ),
        "page_info_hostname": DataElementTemplate(
            name="Page Info - Hostname",
            delegate_descriptor_id="core::dataElements::page-info",
            settings='{"attribute":"hostname"}',
            description="Current page hostname",
            extension_type="core",
            category="page_info"
        ),
        "page_info_pathname": DataElementTemplate(
            name="Page Info - Pathname",
            delegate_descriptor_id="core::dataElements::page-info",
            settings='{"attribute":"pathname"}',
            description="Current page pathname",
            extension_type="core",
            category="page_info"
        ),
        "page_info_protocol": DataElementTemplate(
            name="Page Info - Protocol",
            delegate_descriptor_id="core::dataElements::page-info",
            settings='{"attribute":"protocol"}',
            description="Current page protocol",
            extension_type="core",
            category="page_info"
        ),
        "page_info_title": DataElementTemplate(
            name="Page Info - Title",
            delegate_descriptor_id="core::dataElements::page-info",
            settings='{"attribute":"title"}',
            description="Current page title",
            extension_type="core",
            category="page_info"
        ),
        
        # Query String Parameter
        "query_param": DataElementTemplate(
            name="Query Parameter",
            delegate_descriptor_id="core::dataElements::query-string-parameter",
            settings='{"name":"utm_source","caseInsensitive":true}',
            description="Query string parameter value",
            extension_type="core",
            category="page_info"
        ),
        
        # Cookie
        "cookie": DataElementTemplate(
            name="Cookie",
            delegate_descriptor_id="core::dataElements::cookie",
            settings='{"name":"sessionId"}',
            description="Cookie value",
            extension_type="core",
            category="page_info"
        ),
        
        # Local Storage
        "local_storage": DataElementTemplate(
            name="Local Storage",
            delegate_descriptor_id="core::dataElements::local-storage",
            settings='{"name":"userPreferences"}',
            description="Local storage value",
            extension_type="core",
            category="page_info"
        ),
        
        # Session Storage
        "session_storage": DataElementTemplate(
            name="Session Storage",
            delegate_descriptor_id="core::dataElements::session-storage",
            settings='{"name":"sessionData"}',
            description="Session storage value",
            extension_type="core",
            category="page_info"
        ),
        
        # JavaScript Variable
        "javascript_variable": DataElementTemplate(
            name="JavaScript Variable",
            delegate_descriptor_id="core::dataElements::javascript-variable",
            settings='{"path":"window.dataLayer"}',
            description="JavaScript variable value",
            extension_type="core",
            category="page_info"
        ),
        
        # Custom Code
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
            
            # Build the data element payload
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
            
            # Add optional attributes if provided
            if data_element_request.default_value is not None:
                data_element_data["data"]["attributes"]["default_value"] = data_element_request.default_value
            
            if data_element_request.storage_duration is not None:
                data_element_data["data"]["attributes"]["storage_duration"] = data_element_request.storage_duration
            
            headers = {
                "Accept": "application/vnd.api+json;revision=1",
                "Content-Type": "application/vnd.api+json",
                "Authorization": f"Bearer {access_token}",
                "X-Api-Key": autotag_config.client_id,
                "X-Gw-Ims-Org-Id": autotag_config.ims
            }
            
            url = f"{REACTOR_BASE_URL}/properties/{property_id}/data_elements"
            
            logger.info(f"📋 Data Element Details:")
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
                    data_element_name = response_data.get("data", {}).get("attributes", {}).get("name")
                    created_at = response_data.get("data", {}).get("attributes", {}).get("created_at")
                    
                    # ✅ LOG CREATION FOR DATA ELEMENTS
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
                    logger.error(f"❌ Data element creation failed - Status: {response.status_code}, Response: {response.text}")
                    return DataElementCreationResult(
                        data_element_name=data_element_request.name,
                        extension_id=data_element_request.extension_id,
                        success=False,
                        error_message=f"Data element creation failed: {response.status_code} - {response.text}"
                    )
                    
        except Exception as e:
            logger.error(f"❌ Data element creation exception: {str(e)}")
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
            # Build the data element payload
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
            
            # Add optional attributes if provided
            if data_element_request.default_value is not None:
                data_element_data["data"]["attributes"]["default_value"] = data_element_request.default_value
            
            if data_element_request.storage_duration is not None:
                data_element_data["data"]["attributes"]["storage_duration"] = data_element_request.storage_duration
            
            headers = {
                "Accept": "application/vnd.api+json;revision=1",
                "Content-Type": "application/vnd.api+json",
                "Authorization": f"Bearer {data_element_request.bearer_token}",
                "X-Api-Key": data_element_request.api_key,
                "X-Gw-Ims-Org-Id": data_element_request.ims_org
            }
            
            url = f"{REACTOR_BASE_URL}/properties/{property_id}/data_elements"
            
            logger.info(f"📋 Data Element Details (Dynamic):")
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
                    data_element_name = response_data.get("data", {}).get("attributes", {}).get("name")
                    created_at = response_data.get("data", {}).get("attributes", {}).get("created_at")
                    
                    # ✅ LOG CREATION FOR DATA ELEMENTS (Dynamic)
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
                    logger.error(f"❌ Data element creation failed - Status: {response.status_code}, Response: {response.text}")
                    return DataElementCreationResult(
                        data_element_name=data_element_request.name,
                        extension_id=data_element_request.extension_id,
                        success=False,
                        error_message=f"Data element creation failed: {response.status_code} - {response.text}"
                    )
                    
        except Exception as e:
            logger.error(f"❌ Data element creation exception: {str(e)}")
            return DataElementCreationResult(
                data_element_name=data_element_request.name,
                extension_id=data_element_request.extension_id,
                success=False,
                error_message=f"Exception occurred: {str(e)}"
            )
    
    @staticmethod
    async def create_data_elements_batch(
        property_id: str,
        data_elements: List[BulkDataElementItem],
        autotag_config: AutotagDB
    ) -> List[DataElementCreationResult]:
        """Create multiple data elements for a property sequentially"""
        logger.info("=" * 80)
        logger.info("🚀 STARTING BATCH DATA ELEMENT CREATION")
        logger.info("=" * 80)
        logger.info(f"🏠 Property ID: {property_id}")
        logger.info(f"🔧 Data elements to create: {len(data_elements)}")
        logger.info("=" * 80)
        
        results = []
        
        for i, data_element_item in enumerate(data_elements, 1):
            logger.info(f"🔄 Creating data element {i}/{len(data_elements)}: {data_element_item.name}")
            
            # Convert to SimpleDataElementRequest
            simple_request = SimpleDataElementRequest(
                name=data_element_item.name,
                delegate_descriptor_id=data_element_item.delegate_descriptor_id,
                settings=data_element_item.settings,
                extension_id=data_element_item.extension_id,
                enabled=data_element_item.enabled,
                clean_text=data_element_item.clean_text,
                force_lowercase=data_element_item.force_lowercase,
                default_value=data_element_item.default_value,
                storage_duration=data_element_item.storage_duration
            )
            
            result = await AdobeDataElementService.create_data_element(property_id, simple_request, autotag_config)
            results.append(result)
            
            if result.success:
                logger.info(f"✅ Data element {i} created successfully: {result.data_element_id}")
            else:
                logger.error(f"❌ Data element {i} failed: {result.error_message}")
            
            # Add a small delay between requests to avoid rate limiting
            await asyncio.sleep(0.5)
        
        # Summary log
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]
        
        logger.info("=" * 80)
        logger.info("📊 BATCH DATA ELEMENT CREATION SUMMARY")
        logger.info("=" * 80)
        logger.info(f"✅ Successful: {len(successful)}")
        logger.info(f"❌ Failed: {len(failed)}")
        logger.info(f"📈 Success Rate: {(len(successful)/len(data_elements)*100):.1f}%")
        
        if successful:
            logger.info("✅ Successfully created data elements:")
            for result in successful:
                logger.info(f"   - {result.data_element_name} ({result.data_element_id})")
        
        if failed:
            logger.error("❌ Failed data elements:")
            for result in failed:
                logger.error(f"   - {result.data_element_name}: {result.error_message}")
        
        logger.info("=" * 80)
        
        return results
    
    @staticmethod
    async def create_data_elements_batch_dynamic(
        property_id: str,
        data_elements: List[BulkDataElementItem],
        bearer_token: str,
        api_key: str,
        ims_org: str
    ) -> List[DataElementCreationResult]:
        """Create multiple data elements for a property using dynamic credentials"""
        logger.info("=" * 80)
        logger.info("🚀 STARTING BATCH DATA ELEMENT CREATION (DYNAMIC)")
        logger.info("=" * 80)
        logger.info(f"🏠 Property ID: {property_id}")
        logger.info(f"🔧 Data elements to create: {len(data_elements)}")
        logger.info(f"🔑 API Key: {api_key}")
        logger.info(f"🏛️ IMS Org: {ims_org}")
        logger.info("=" * 80)
        
        results = []
        
        for i, data_element_item in enumerate(data_elements, 1):
            logger.info(f"🔄 Creating data element {i}/{len(data_elements)}: {data_element_item.name}")
            
            # Convert to DynamicDataElementRequest
            dynamic_request = DynamicDataElementRequest(
                bearer_token=bearer_token,
                api_key=api_key,
                ims_org=ims_org,
                name=data_element_item.name,
                delegate_descriptor_id=data_element_item.delegate_descriptor_id,
                settings=data_element_item.settings,
                extension_id=data_element_item.extension_id,
                enabled=data_element_item.enabled,
                clean_text=data_element_item.clean_text,
                force_lowercase=data_element_item.force_lowercase,
                default_value=data_element_item.default_value,
                storage_duration=data_element_item.storage_duration
            )
            
            result = await AdobeDataElementService.create_data_element_dynamic(property_id, dynamic_request)
            results.append(result)
            
            if result.success:
                logger.info(f"✅ Data element {i} created successfully: {result.data_element_id}")
            else:
                logger.error(f"❌ Data element {i} failed: {result.error_message}")
            
            # Add a small delay between requests to avoid rate limiting
            await asyncio.sleep(0.5)
        
        # Summary log
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]
        
        logger.info("=" * 80)
        logger.info("📊 BATCH DATA ELEMENT CREATION SUMMARY (DYNAMIC)")
        logger.info("=" * 80)
        logger.info(f"✅ Successful: {len(successful)}")
        logger.info(f"❌ Failed: {len(failed)}")
        logger.info(f"📈 Success Rate: {(len(successful)/len(data_elements)*100):.1f}%")
        
        if successful:
            logger.info("✅ Successfully created data elements:")
            for result in successful:
                logger.info(f"   - {result.data_element_name} ({result.data_element_id})")
        
        if failed:
            logger.error("❌ Failed data elements:")
            for result in failed:
                logger.error(f"   - {result.data_element_name}: {result.error_message}")
        
        logger.info("=" * 80)
        
        return results
    
    @staticmethod
    def _log_data_element_creation(
        data_element_name: str, data_element_id: str, delegate_descriptor_id: str,
        created_at: str, property_id: str, extension_id: str, settings: str
    ):
        """Log data element creation details"""
        logger.info("=" * 80)
        logger.info("🔧 CREATE NEW DATA ELEMENT - LOG CREATION SUCCESS")
        logger.info("=" * 80)
        logger.info(f"✅ Data Element ID: {data_element_id}")
        logger.info(f"📝 Data Element Name: {data_element_name}")
        logger.info(f"🔧 Delegate Descriptor: {delegate_descriptor_id}")
        logger.info(f"⚙️ Settings: {settings}")
        logger.info(f"🔗 Extension ID: {extension_id}")
        logger.info(f"⏰ Created At: {created_at}")
        logger.info(f"🏠 Property ID: {property_id}")
        logger.info("=" * 80)
    
    @staticmethod
    async def get_property_data_elements(property_id: str, autotag_config: AutotagDB) -> Dict[str, Any]:
        """Get all data elements for a property"""
        try:
            access_token = await AdobeAuthService.get_access_token(autotag_config)
            
            headers = {
                "Accept": "application/vnd.api+json;revision=1",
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

# =============================================================================
# DATA ELEMENT API ENDPOINTS
# =============================================================================

# Data Element Templates Endpoint
@router.get("/data-elements/templates", response_model=dict)
async def get_available_data_element_templates():
    """🔧 Get all available data element templates"""
    try:
        templates = AdobeDataElementService.get_data_element_templates()
        
        template_info = {}
        for key, template in templates.items():
            template_info[key] = {
                "name": template.name,
                "delegate_descriptor_id": template.delegate_descriptor_id,
                "settings": template.settings,
                "description": template.description,
                "extension_type": template.extension_type,
                "category": template.category
            }
        
        # Group by categories
        categories = {}
        for key, template in templates.items():
            category = template.category
            if category not in categories:
                categories[category] = []
            categories[category].append(key)
        
        return {
            "available_templates": template_info,
            "total_count": len(templates),
            "template_keys": list(templates.keys()),
            "categories": categories,
            "extension_types": list(set(template.extension_type for template in templates.values()))
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/data-elements/templates/category/{category}", response_model=dict)
async def get_data_element_templates_by_category(category: str):
    """🔧 Get data element templates filtered by category"""
    try:
        templates = AdobeDataElementService.get_templates_by_category(category)
        
        if not templates:
            raise HTTPException(
                status_code=404,
                detail=f"No templates found for category: {category}"
            )
        
        template_info = {}
        for key, template in templates.items():
            template_info[key] = {
                "name": template.name,
                "delegate_descriptor_id": template.delegate_descriptor_id,
                "settings": template.settings,
                "description": template.description,
                "extension_type": template.extension_type,
                "category": template.category
            }
        
        return {
            "category": category,
            "templates": template_info,
            "count": len(templates)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/data-elements/templates/extension/{extension_type}", response_model=dict)
async def get_data_element_templates_by_extension(extension_type: str):
    """🔧 Get data element templates filtered by extension type"""
    try:
        templates = AdobeDataElementService.get_templates_by_extension_type(extension_type)
        
        if not templates:
            raise HTTPException(
                status_code=404,
                detail=f"No templates found for extension type: {extension_type}"
            )
        
        template_info = {}
        for key, template in templates.items():
            template_info[key] = {
                "name": template.name,
                "delegate_descriptor_id": template.delegate_descriptor_id,
                "settings": template.settings,
                "description": template.description,
                "extension_type": template.extension_type,
                "category": template.category
            }
        
        return {
            "extension_type": extension_type,
            "templates": template_info,
            "count": len(templates)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Single Data Element Creation Endpoints
@router.post("/properties/{property_id}/data-elements", response_model=DataElementCreationResult)
async def create_data_element_endpoint(
    property_id: str, 
    request: SimpleDataElementRequest, 
    autotag_config_id: int = Query(...), 
    db: Session = Depends(get_db)
):
    """🔧 Create a single data element for a property using autotag configuration"""
    try:
        autotag_config = get_autotag_config(autotag_config_id, db)
        result = await AdobeDataElementService.create_data_element(property_id, request, autotag_config)
        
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

@router.post("/properties/{property_id}/data-elements/adobe-format", response_model=DataElementCreationResult)
async def create_data_element_adobe_format(
    property_id: str, 
    request: DataElementData, 
    autotag_config_id: int = Query(...), 
    db: Session = Depends(get_db)
):
    """🔧 Create a single data element using Adobe API format"""
    try:
        autotag_config = get_autotag_config(autotag_config_id, db)
        
        # Extract extension ID from the relationships
        extension_id = request.data.relationships.extension["data"].id
        
        # Convert Adobe format to SimpleDataElementRequest
        simple_request = SimpleDataElementRequest(
            name=request.data.attributes.name,
            delegate_descriptor_id=request.data.attributes.delegate_descriptor_id,
            settings=request.data.attributes.settings,
            extension_id=extension_id,
            enabled=request.data.attributes.enabled,
            clean_text=request.data.attributes.clean_text,
            force_lowercase=request.data.attributes.force_lowercase,
            default_value=request.data.attributes.default_value,
            storage_duration=request.data.attributes.storage_duration
        )
        
        result = await AdobeDataElementService.create_data_element(property_id, simple_request, autotag_config)
        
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

@router.post("/properties/{property_id}/data-elements/dynamic", response_model=DataElementCreationResult)
async def create_data_element_dynamic_endpoint(
    property_id: str, 
    request: DynamicDataElementRequest
):
    """🔧 Create a single data element using dynamic credentials"""
    try:
        result = await AdobeDataElementService.create_data_element_dynamic(property_id, request)
        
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

# Bulk Data Element Creation Endpoints
@router.post("/properties/{property_id}/data-elements/batch", response_model=BulkDataElementResponse)
async def create_data_elements_batch_endpoint(
    property_id: str, 
    request: BulkDataElementRequest, 
    db: Session = Depends(get_db)
):
    """🔧 Create multiple data elements for a property using autotag configuration"""
    try:
        autotag_config = get_autotag_config(request.autotag_config_id, db)
        results = await AdobeDataElementService.create_data_elements_batch(
            property_id, request.data_elements, autotag_config
        )
        
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]
        
        return BulkDataElementResponse(
            property_id=property_id,
            total_requested=len(request.data_elements),
            successful=len(successful),
            failed=len(failed),
            results=results,
            success=len(failed) == 0
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/properties/{property_id}/data-elements/batch-dynamic", response_model=BulkDataElementResponse)
async def create_data_elements_batch_dynamic_endpoint(
    property_id: str, 
    request: BulkDataElementDynamicRequest
):
    """🔧 Create multiple data elements for a property using dynamic credentials"""
    try:
        results = await AdobeDataElementService.create_data_elements_batch_dynamic(
            property_id, request.data_elements, request.bearer_token, request.api_key, request.ims_org
        )
        
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]
        
        return BulkDataElementResponse(
            property_id=property_id,
            total_requested=len(request.data_elements),
            successful=len(successful),
            failed=len(failed),
            results=results,
            success=len(failed) == 0
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Data Element Retrieval Endpoints
@router.get("/properties/{property_id}/data-elements", response_model=dict)
async def get_property_data_elements_endpoint(
    property_id: str, 
    autotag_config_id: int = Query(...), 
    db: Session = Depends(get_db)
):
    """🔧 Get all data elements for a property"""
    try:
        autotag_config = get_autotag_config(autotag_config_id, db)
        return await AdobeDataElementService.get_property_data_elements(property_id, autotag_config)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Utility endpoint for creating data elements from templates
@router.post("/properties/{property_id}/data-elements/from-template/{template_key}", response_model=DataElementCreationResult)
async def create_data_element_from_template(
    property_id: str,
    template_key: str,
    extension_id: str = Query(..., description="Extension ID to link the data element to"),
    custom_name: Optional[str] = Query(None, description="Custom name for the data element"),
    custom_settings: Optional[str] = Query(None, description="Custom settings JSON string"),
    autotag_config_id: int = Query(...),
    db: Session = Depends(get_db)
):
    """🔧 Create a data element from a predefined template"""
    try:
        autotag_config = get_autotag_config(autotag_config_id, db)
        templates = AdobeDataElementService.get_data_element_templates()
        
        if template_key not in templates:
            raise HTTPException(
                status_code=404,
                detail=f"Template '{template_key}' not found. Available templates: {list(templates.keys())}"
            )
        
        template = templates[template_key]
        
        # Create request from template
        request = SimpleDataElementRequest(
            name=custom_name or template.name,
            delegate_descriptor_id=template.delegate_descriptor_id,
            settings=custom_settings or template.settings,
            extension_id=extension_id,
            enabled=True,
            clean_text=False,
            force_lowercase=False
        )
        
        result = await AdobeDataElementService.create_data_element(property_id, request, autotag_config)
        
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

# =============================================================================
# UPDATED HEALTH CHECK WITH DATA ELEMENT SUPPORT
# =============================================================================