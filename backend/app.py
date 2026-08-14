from fastapi import FastAPI, HTTPException, Depends, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any
import httpx
import asyncio
from datetime import datetime, timedelta
from models.base import utc_now
import re
from urllib.parse import urlparse
import logging
import json
from pathlib import Path
from contextlib import asynccontextmanager
import uuid
from fastapi.responses import JSONResponse
import os

# Import our custom modules
from middleware.decorators import ResponseLogger, ResponseMiddleware
from util.file_manager import LogFileManager
from monitoring.logging_config import setup_response_logging, get_current_run_log_path
from core.contract.data_layer_globals import acdl_extension_settings

# 🔁 Define constants at the top
DOMAIN_REGEX = r'^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
PLATFORM_VALUES = ['web', 'mobile']
EXTENSION_DESC = "List of extension types to create"

# Setup enhanced logging
setup_response_logging()
logger = logging.getLogger(__name__)

# Configure FastAPI with lifespan and better error handling
app = FastAPI(
    title="Adobe AEP API Integration",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Initialize response logging
response_logger = ResponseLogger()
file_manager = LogFileManager()

# Add CORS middleware
# Note: When allow_credentials=True, we cannot use allow_origins=["*"]
# So we specify common development origins explicitly
# For production, set CORS_ORIGINS environment variable
cors_origins = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:3000,http://localhost:3001,http://127.0.0.1:3000,http://127.0.0.1:3001,https://truemeasuredev.xerago.com,https://truemeasure.xerago.com,https://truemeasuretest.xerago.com,https://truemeasuredemo.xerago.com,http://truemeasuredemo.xerago.com"
).split(",")

trusted_origins = [origin.strip() for origin in cors_origins if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=trusted_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["Content-Type", "Authorization"],
    expose_headers=["Content-Type", "Authorization"],
)

# Add response logging middleware
app.add_middleware(ResponseMiddleware, response_logger=response_logger)

# Include base routes (login, register, etc.) if available
try:
    from controllers import base_controller as base_routes
    app.include_router(base_routes.router)
    logger.info("✅ Base routes (login, register) included successfully")
except ImportError as e:
    logger.warning(f"Base routes not available: {e}. Login endpoint will not be available.")

# Lifespan context manager to handle startup/shutdown gracefully
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    try:
        await file_manager.create_directories()
        logger.info("Adobe AEP Integration Service Started with Enhanced Logging")
        yield
    except Exception as e:
        logger.error(f"❌ Error during startup: {str(e)}")
        raise
    finally:
        # Shutdown
        try:
            logger.info("👋 Gracefully shutting down Adobe AEP Integration Service")
            # Perform any cleanup if needed
            await asyncio.sleep(1)  # Give time for ongoing requests to complete
        except Exception as e:
            logger.error(f"❌ Error during shutdown: {str(e)}")

# Add lifespan to app
app.router.lifespan_context = lifespan

# Global exception handler for unexpected errors
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"❌ Unhandled exception: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "An unexpected error occurred",
            "error_type": exc.__class__.__name__,
            "status_code": 500,
        }
    )

# HTTP exception handler for expected errors
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    logger.warning(f"HTTP exception: {exc.detail}")
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.detail,
            "status_code": exc.status_code
        }
    )

# Add request ID middleware for better tracking
@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request_id = str(uuid.uuid4())
    logger.info(f"📝 Processing request {request_id}: {request.method} {request.url.path}")
    try:
        response = await call_next(request)
        return response
    except Exception as e:
        logger.error(f"❌ Error processing request {request_id}: {str(e)}")
        raise
    finally:
        logger.info(f" Completed request {request_id}")

# Configuration
ADOBE_CONFIG = {
    "IMS_URL": "https://ims-na1.adobelogin.com/ims/token/v2",
    "REACTOR_BASE_URL": "https://reactor.adobe.io",
    "API_KEY": os.environ.get("ADOBE_API_KEY"),
    "CLIENT_SECRET": os.environ.get("ADOBE_CLIENT_SECRET", ""),
    "SCOPES": "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
    "COMPANY_ID": os.environ.get("ADOBE_COMPANY_ID", ""),
    "IMS_ORG": os.environ.get("ADOBE_IMS_ORG", "")
}

# In-memory token storage
token_storage: Dict[str, Any] = {}

# Pydantic Models for Properties
class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    expires_in: int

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
    
    @validator('domain')
    def validate_domain(cls, v):
        if not v or not re.match(DOMAIN_REGEX, v):
            raise ValueError('Invalid domain format')
        return v.lower().strip()
    
    @validator('platform')
    def validate_platform(cls, v):
        if v.lower() not in PLATFORM_VALUES:
            raise ValueError('Platform must be either "web" or "mobile"')
        return v.lower()

class AdobeFormatPropertyRequest(BaseModel):
    data: PropertyRequest

# Enhanced Pydantic Models for Workflows
class PropertyWithExtensionsRequest(BaseModel):
    domain: str = Field(..., description="Domain name (e.g., demo.xerago.com)")
    platform: str = Field(default="web", description="Platform type: web or mobile")
    property_name: Optional[str] = Field(None, description="Custom property name (optional)")
    create_extensions: bool = Field(default=True, description="Automatically create default extensions")
    extension_types: Optional[List[str]] = Field(
        default=["adobe_client_data_layer", "common_analytics_plugins"], 
        description=EXTENSION_DESC
    )
    
    @validator('domain')
    def validate_domain(cls, v):
        if not v or not re.match(DOMAIN_REGEX, v):
            raise ValueError('Invalid domain format')
        return v.lower().strip()
    
    @validator('platform')
    def validate_platform(cls, v):
        if v.lower() not in PLATFORM_VALUES:
            raise ValueError('Platform must be either "web" or "mobile"')
        return v.lower()

class AdobeFormatWithExtensionsRequest(BaseModel):
    data: PropertyRequest
    create_extensions: bool = Field(default=True, description="Automatically create default extensions")
    extension_types: Optional[List[str]] = Field(
        default=["adobe_client_data_layer", "common_analytics_plugins"], 
        description=EXTENSION_DESC
    )

class PropertyWithExtensionsResponse(BaseModel):
    property: Dict[str, Any]
    extensions: List[Dict[str, Any]]
    summary: Dict[str, Any]
    success: bool
    message: str

# Pydantic Models for Extensions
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
                                     description=EXTENSION_DESC)

class ExtensionBatchResponse(BaseModel):
    property_id: str
    total_requested: int
    successful: int
    failed: int
    results: List[ExtensionCreationResult]
    success: bool

# Services
class AdobeAuthService:
    @staticmethod
    async def get_access_token() -> str:
        if AdobeAuthService._is_token_valid():
            return token_storage["access_token"]
        
        return await AdobeAuthService._fetch_new_token()
    
    @staticmethod
    def _is_token_valid() -> bool:
        if not token_storage:
            return False
        
        expires_at = token_storage.get("expires_at")
        if not expires_at:
            return False
        
        return utc_now() < expires_at
    
    @staticmethod
    async def _fetch_new_token() -> str:
        params = {
            "grant_type": "client_credentials",
            "client_id": ADOBE_CONFIG["API_KEY"],
            "client_secret": ADOBE_CONFIG["CLIENT_SECRET"],
            "scope": ADOBE_CONFIG["SCOPES"]
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                ADOBE_CONFIG["IMS_URL"],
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
            expires_at = utc_now() + timedelta(seconds=token_data["expires_in"] - 300)
            token_storage.update({
                "access_token": token_data["access_token"],
                "token_type": token_data["token_type"],
                "expires_in": token_data["expires_in"],
                "expires_at": expires_at
            })
            
            return token_data["access_token"]

class AdobePropertyService:
    @staticmethod
    def _extract_brand_name(domain: str) -> str:
        """Extract brand name from domain with enhanced logic"""
        # Remove protocol if present
        domain = re.sub(r'^https?://', '', domain)
        
        # Remove www. prefix
        domain = re.sub(r'^www\.', '', domain)
        
        # Split domain parts
        domain_parts = domain.split('.')
        
        # Handle different domain structures
        if len(domain_parts) >= 2:
            # For subdomains like demo.xerago.com, take the main domain (xerago)
            if len(domain_parts) > 2:
                # Check if first part is a common subdomain
                common_subdomains = ['www', 'api', 'app', 'admin', 'portal', 'shop', 'store', 'blog', 'news', 'support', 'help', 'docs', 'dev', 'test', 'staging', 'demo']
                if domain_parts[0].lower() in common_subdomains:
                    brand_name = domain_parts[1]
                else:
                    # If it's not a common subdomain, use it as brand name
                    brand_name = domain_parts[0]
            else:
                # For simple domains like xerago.com
                brand_name = domain_parts[0]
        else:
            # Fallback for edge cases
            brand_name = domain_parts[0]
        
        # Clean and capitalize brand name
        brand_name = re.sub(r'[^a-zA-Z0-9]', '', brand_name)
        return brand_name.capitalize()
    
    @staticmethod
    def generate_property_name(domain: str, platform: str = "web") -> str:
        """Generate property name with format: 01|domain|platform"""
        # Remove protocol if present
        clean_domain = re.sub(r'^https?://', '', domain)
        
        # Remove www. prefix
        clean_domain = re.sub(r'^www\.', '', clean_domain)
        
        # Clean the domain (remove any trailing slashes or paths)
        clean_domain = clean_domain.split('/')[0]
        
        # Use the new naming convention: staticvalue|domain_name without www.|platform
        return f"01|{clean_domain}|{platform}"
    
    @staticmethod
    async def create_property(domain: str, platform: str = "web", custom_name: Optional[str] = None, company_id: Optional[str] = None) -> Dict[str, Any]:
        """Create a new property in Adobe AEP"""
        logger.info(f"Starting property creation for domain: {domain}, platform: {platform}")
        
        access_token = await AdobeAuthService.get_access_token()
        
        # Use provided company_id or default from config
        target_company_id = company_id or ADOBE_CONFIG["COMPANY_ID"]
        
        # Use custom name if provided, otherwise generate one
        if custom_name:
            property_name = custom_name
        else:
            property_name = AdobePropertyService.generate_property_name(domain, platform)
        
        logger.info(f"📝 Property name: {property_name}")
        logger.info(f"🏢 Company ID: {target_company_id}")
        
        # Clean domain before sending to Adobe API
        from core.deploy.orchestrator import AutotagService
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
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": ADOBE_CONFIG["API_KEY"],
            "X-Gw-Ims-Org-Id": ADOBE_CONFIG["IMS_ORG"]
        }
        
        url = f"{ADOBE_CONFIG['REACTOR_BASE_URL']}/companies/{target_company_id}/properties"
        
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
            logger.info(f"🏢 Company ID: {target_company_id}")
            logger.info(f"Property URL: https://experience.adobe.com/#/@{ADOBE_CONFIG['IMS_ORG']}/launch/properties/{property_id}")
            logger.info("=" * 80)
            
            return response_data

class AdobeExtensionService:
    # Predefined extension templates based on your provided JSON bodies
    EXTENSION_TEMPLATES = {
        "adobe_client_data_layer": ExtensionTemplate(
            name="Adobe Client Data Layer",
            delegate_descriptor_id="gcoe-adobe-client-data-layer::extensionConfiguration::config",
            extension_package_id="EP6e4c031a8b7640d7ac3fab013fa28b17",
            settings=json.dumps(acdl_extension_settings(), separators=(",", ":")),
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
    async def create_extension_with_retry(property_id: str, extension_type: str, max_retries: int = 3) -> ExtensionCreationResult:
        """Create extension with retry logic"""
        for attempt in range(max_retries):
            try:
                result = await AdobeExtensionService.create_extension(property_id, extension_type)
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
    async def create_extension(property_id: str, extension_type: str) -> ExtensionCreationResult:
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
            access_token = await AdobeAuthService.get_access_token()
            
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
                "Accept": "application/vnd.api+json;revision=1",
                "Content-Type": "application/vnd.api+json",
                "Authorization": f"Bearer {access_token}",
                "X-Api-Key": ADOBE_CONFIG["API_KEY"],
                "X-Gw-Ims-Org-Id": ADOBE_CONFIG["IMS_ORG"]
            }
            
            url = f"{ADOBE_CONFIG['REACTOR_BASE_URL']}/properties/{property_id}/extensions"
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    url,
                    json=extension_data,
                    headers=headers
                )
                
                if response.status_code in [200, 201]:
                    response_data = response.json()
                    extension_id = response_data.get("data", {}).get("id")
                    display_name = response_data.get("data", {}).get("attributes", {}).get("name")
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
            logger.info("Ext 2: Adobe DataLayer API Configuration - LOG CREATION FOR EXT 2 CONFIG")
            logger.info("=" * 80)
            logger.info(f" Extension ID: {extension_id}")
            logger.info(f"📝 Extension Name: {display_name}")
            logger.info("Extension Type: Adobe Client Data Layer")
            logger.info(f"📦 Package ID: {package_id}")
            logger.info(f"🔢 Version: {version}")
            logger.info(f"⏰ Created At: {created_at}")
            logger.info(f"🏠 Property ID: {property_id}")
            logger.info(
                "Configuration: Data Layer Name: %s, Inject Library: true",
                acdl_extension_settings()["dataLayerName"],
            )
            logger.info("=" * 80)
            
        elif extension_type == "common_analytics_plugins":
            logger.info("=" * 80)
            logger.info("🔧 CREATE NEW EXTENSIONS - LOG CREATION SUCCESS")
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
            logger.info("🔧 CREATE NEW EXTENSIONS - LOG CREATION SUCCESS")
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
            logger.info("🔧 CREATE NEW EXTENSIONS - LOG CREATION SUCCESS")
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
    async def create_extensions_batch(property_id: str, extension_types: List[str]) -> List[ExtensionCreationResult]:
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
            result = await AdobeExtensionService.create_extension_with_retry(property_id, extension_type)
            results.append(result)
            
            if result.success:
                logger.info(f" Extension {i} created successfully: {result.extension_id}")
            else:
                logger.error(f"❌ Extension {i} failed: {result.error_message}")
            
            # Add a small delay between requests to avoid rate limiting
            await asyncio.sleep(0.5)
        
        # Summary log
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]
        
        logger.info("=" * 80)
        logger.info("BATCH EXTENSION CREATION SUMMARY")
        logger.info("=" * 80)
        logger.info(f" Successful: {len(successful)}")
        logger.info(f"❌ Failed: {len(failed)}")
        logger.info(f"Success Rate: {(len(successful)/len(extension_types)*100):.1f}%")
        
        if successful:
            logger.info(" Successfully created extensions:")
            for result in successful:
                logger.info(f"   - {result.extension_name} ({result.extension_id})")
        
        if failed:
            logger.error("❌ Failed extensions:")
            for result in failed:
                logger.error(f"   - {result.extension_name}: {result.error_message}")
        
        logger.info("=" * 80)
        
        return results
    
    @staticmethod
    async def get_property_extensions(property_id: str) -> Dict[str, Any]:
        """Get all extensions for a property"""
        try:
            access_token = await AdobeAuthService.get_access_token()
            
            headers = {
                "Accept": "application/vnd.api+json;revision=1",
                "Authorization": f"Bearer {access_token}",
                "X-Api-Key": ADOBE_CONFIG["API_KEY"],
                "X-Gw-Ims-Org-Id": ADOBE_CONFIG["IMS_ORG"]
            }
            
            url = f"{ADOBE_CONFIG['REACTOR_BASE_URL']}/properties/{property_id}/extensions"
            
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
class AdobeWorkflowService:
    @staticmethod
    async def create_property_with_extensions(
        domain: str, 
        platform: str = "web", 
        property_name: Optional[str] = None, 
        extension_types: List[str] = ["adobe_client_data_layer", "common_analytics_plugins"],
        company_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Complete workflow: Create property and extensions in one operation"""
        property_result = None
        extension_results = []
        
        try:
            logger.info("=" * 80)
            logger.info("STARTING COMPLETE ADOBE AEP WORKFLOW")
            logger.info("=" * 80)
            logger.info(f"🌐 Domain: {domain}")
            logger.info(f"📱 Platform: {platform}")
            logger.info(f"📝 Property Name: {property_name or 'Auto-generated'}")
            logger.info(f"🔧 Extensions: {', '.join(extension_types)}")
            logger.info("=" * 80)
            
            # Step 1: Create the property
            logger.info("STEP 1: Creating Adobe Launch Property...")
            property_result = await AdobePropertyService.create_property(
                domain=domain,
                platform=platform,
                custom_name=property_name,
                company_id=company_id
            )
            
            # Extract property ID
            property_id = property_result.get("data", {}).get("id")
            if not property_id:
                raise HTTPException(400, "Failed to extract property ID from response")
            
            # Step 2: Create extensions using the same property ID
            if extension_types:
                logger.info("STEP 2: Creating Extensions for Property...")
                extension_results = await AdobeExtensionService.create_extensions_batch(
                    property_id, extension_types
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
            logger.info("=" * 80)
            logger.info("ADOBE AEP WORKFLOW COMPLETED SUCCESSFULLY")
            logger.info("=" * 80)
            logger.info(f"Property ID: {property_id}")
            logger.info(f"Extensions Created: {summary['extensions_successful']}/{summary['extensions_requested']}")
            logger.info(f"Overall Success: {overall_success}")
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

# API Endpoints for Authentication
@app.post("/auth/token", response_model=dict)
async def get_access_token():
    """Get OAuth access token from Adobe IMS"""
    try:
        access_token = await AdobeAuthService.get_access_token()
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "message": "Token retrieved successfully"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/token/status")
async def token_status():
    """Check current token status"""
    if not token_storage:
        return {"status": "No token available"}
    
    is_valid = AdobeAuthService._is_token_valid()
    expires_at = token_storage.get("expires_at")
    
    return {
        "status": "Valid" if is_valid else "Expired",
        "expires_at": expires_at.isoformat() if expires_at else None,
        "token_type": token_storage.get("token_type")
    }

# Enhanced API Endpoints for Automated Workflows
@app.post("/workflow/property-with-extensions", response_model=PropertyWithExtensionsResponse)
async def create_property_with_extensions_workflow(request: PropertyWithExtensionsRequest):
    """🚀 MAIN WORKFLOW: Create property and extensions in one API call"""
    try:
        if not request.create_extensions:
            # Just create property without extensions
            property_result = await AdobePropertyService.create_property(
                domain=request.domain,
                platform=request.platform,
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
            extension_types=request.extension_types or ["adobe_client_data_layer", "common_analytics_plugins"]
        )
        
        return PropertyWithExtensionsResponse(**result)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/workflow/companies/{company_id}/property-with-extensions", response_model=PropertyWithExtensionsResponse)
async def create_property_with_extensions_adobe_format(company_id: str, request: AdobeFormatWithExtensionsRequest):
    """🚀 ADOBE FORMAT WORKFLOW: Create property and extensions using Adobe API format"""
    try:
        # Validate company ID
        if company_id != ADOBE_CONFIG["COMPANY_ID"]:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid company ID. Expected: {ADOBE_CONFIG['COMPANY_ID']}"
            )
        
        # Extract data from Adobe format
        if not request.data.attributes.domains:
            raise HTTPException(status_code=400, detail="At least one domain is required")
        
        domain = request.data.attributes.domains[0]
        platform = request.data.attributes.platform
        custom_name = request.data.attributes.name
        
        # Validate inputs
        if not domain or not re.match(DOMAIN_REGEX, domain):
            raise HTTPException(status_code=400, detail="Invalid domain format")
        
        if platform.lower() not in PLATFORM_VALUES:
            raise HTTPException(status_code=400, detail="Platform must be either 'web' or 'mobile'")
        
        if not request.create_extensions:
            # Just create property without extensions
            property_result = await AdobePropertyService.create_property(
                domain=domain.lower().strip(),
                platform=platform.lower(),
                custom_name=custom_name,
                company_id=company_id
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
            company_id=company_id
        )
        
        return PropertyWithExtensionsResponse(**result)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Original API Endpoints for Properties (Maintained for backward compatibility)
@app.post("/companies/{company_id}/properties", response_model=dict)
async def create_property_with_company_id(company_id: str, request: AdobeFormatPropertyRequest):
    """Create a new property using Adobe API format with company ID in path"""
    try:
        # Validate company ID matches configuration
        if company_id != ADOBE_CONFIG["COMPANY_ID"]:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid company ID. Expected: {ADOBE_CONFIG['COMPANY_ID']}"
            )
        
        # Extract domain from the domains array
        if not request.data.attributes.domains:
            raise HTTPException(status_code=400, detail="At least one domain is required")
        
        domain = request.data.attributes.domains[0]  # Take first domain
        platform = request.data.attributes.platform
        custom_name = request.data.attributes.name
        
        # Validate domain
        if not domain or not re.match(DOMAIN_REGEX, domain):
            raise HTTPException(status_code=400, detail="Invalid domain format")
        
        # Validate platform
        if platform.lower() not in PLATFORM_VALUES:
            raise HTTPException(status_code=400, detail="Platform must be either 'web' or 'mobile'")
        
        result = await AdobePropertyService.create_property(
            domain=domain.lower().strip(),
            platform=platform.lower(),
            custom_name=custom_name,
            company_id=company_id
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/properties", response_model=dict)
async def create_property_endpoint(request: CreatePropertyRequest):
    """Create a new property using simplified request body"""
    try:
        result = await AdobePropertyService.create_property(
            domain=request.domain,
            platform=request.platform,
            custom_name=request.property_name
        )
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# API Endpoints for Extensions
@app.post("/properties/{property_id}/extensions", response_model=dict)
async def create_extension_adobe_format(property_id: str, extension_data: dict):
    """Create extension using Adobe API format - Direct API matching Adobe's format"""
    try:
        access_token = await AdobeAuthService.get_access_token()
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": ADOBE_CONFIG["API_KEY"],
            "X-Gw-Ims-Org-Id": ADOBE_CONFIG["IMS_ORG"]
        }
        
        url = f"{ADOBE_CONFIG['REACTOR_BASE_URL']}/properties/{property_id}/extensions"
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                url,
                json=extension_data,
                headers=headers
            )
            
            if response.status_code not in [200, 201]:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Extension creation failed: {response.text}"
                )
            
            return response.json()
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/properties/{property_id}/extensions", response_model=dict)
async def get_property_extensions(property_id: str):
    """Get all extensions for a property"""
    try:
        return await AdobeExtensionService.get_property_extensions(property_id)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/properties/{property_id}/extensions/{extension_type}", response_model=ExtensionCreationResult)
async def create_single_extension(property_id: str, extension_type: str):
    """Create a single extension for an existing property using predefined templates"""
    try:
        result = await AdobeExtensionService.create_extension_with_retry(property_id, extension_type)
        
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

@app.post("/properties/{property_id}/extensions/batch", response_model=ExtensionBatchResponse)
async def create_extensions_batch(property_id: str, request: ExtensionBatchRequest):
    """Create multiple extensions for an existing property"""
    try:
        results = await AdobeExtensionService.create_extensions_batch(
            property_id, request.extension_types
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

@app.post("/properties/{property_id}/extensions/all", response_model=ExtensionBatchResponse)
async def create_all_default_extensions(property_id: str):
    """Create all default extensions (adobe_client_data_layer and common_analytics_plugins) for a property"""
    try:
        default_extensions = ["adobe_client_data_layer", "common_analytics_plugins"]
        
        results = await AdobeExtensionService.create_extensions_batch(
            property_id, default_extensions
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

@app.get("/extensions/templates", response_model=dict)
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

# Company-based extension endpoints (treating property_id as company_id for compatibility)
@app.get("/companies/{property_id}/extensions", response_model=dict)
async def get_company_extensions(property_id: str):
    """Get all extensions for a property using company-style URL pattern"""
    try:
        return await AdobeExtensionService.get_property_extensions(property_id)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/companies/{property_id}/extensions", response_model=dict)
async def create_company_extension_adobe_format(property_id: str, extension_data: dict):
    """Create extension using company-style URL pattern - Direct API matching Adobe's format"""
    try:
        access_token = await AdobeAuthService.get_access_token()
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": ADOBE_CONFIG["API_KEY"],
            "X-Gw-Ims-Org-Id": ADOBE_CONFIG["IMS_ORG"]
        }
        
        url = f"{ADOBE_CONFIG['REACTOR_BASE_URL']}/properties/{property_id}/extensions"
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                url,
                json=extension_data,
                headers=headers
            )
            
            if response.status_code not in [200, 201]:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Extension creation failed: {response.text}"
                )
            
            return response.json()
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Logging endpoints for retrieving stored logs
@app.get("/logs/recent")
async def get_recent_logs(lines: int = 50):
    """Get recent log entries from the current run log file."""
    try:
        log_path = get_current_run_log_path()
        if log_path is None or not log_path.exists():
            return {"logs": [], "message": "Logging disabled or log file not found"}

        with open(log_path, "r", encoding="utf-8") as f:
            all_lines = f.readlines()
            recent_lines = all_lines[-lines:] if len(all_lines) > lines else all_lines

        return {
            "logs": [line.strip() for line in recent_lines],
            "log_file": str(log_path),
            "total_lines": len(all_lines),
            "returned_lines": len(recent_lines),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/logs/responses/recent")
async def get_recent_response_logs(limit: int = 10):
    """Get recent response logs from response log files"""
    try:
        return await response_logger.get_recent_responses(limit)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/logs/responses/{date}")
async def get_response_logs_by_date(date: str):
    """Get response logs for a specific date (YYYY-MM-DD format)"""
    try:
        return await response_logger.get_responses_by_date(date)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Health Check Endpoint
@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "message": "Adobe AEP API Integration Service with Enhanced File Logging",
        "version": "2.1.0",
        "status": "Running",
        "features": [
            "Property Management",
            "Extension Management", 
            "OAuth Token Management",
            "Automated Workflows",
            "Batch Processing",
            "Retry Logic",
            "Enhanced File Logging",
            "Response Log Storage",
            "Database Connection Pool Management",
            "Production-Ready Configuration"
        ],
        "logging_features": [
            "📝 Response logs stored in separate files",
            "📁 Organized by date and endpoint type",
            "📊 JSON formatted response data",
            "🔍 Log retrieval endpoints",
            "📈 Request/response tracking"
        ],
        "database_features": [
            "🔧 Production-optimized connection pooling",
            "📊 Real-time pool monitoring",
            "🛡️ Connection leak prevention",
            "⚡ Automatic connection recycling",
            "📈 Health monitoring endpoints"
        ],
        "log_endpoints": [
            "GET /logs/recent - Get recent system logs",
            "GET /logs/responses/recent - Get recent response logs", 
            "GET /logs/responses/{date} - Get logs by date"
        ],
        "monitoring_endpoints": [
            "GET /health/database - Database health check",
            "GET /health/pool - Connection pool status"
        ]
    }

# Database Health Monitoring Endpoints
@app.get("/health/database")
async def database_health_check():
    """Database health check endpoint"""
    try:
        from database import health_check
        return health_check()
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        return {
            "database": "unhealthy",
            "error": str(e),
            "timestamp": utc_now().isoformat()
        }

@app.get("/health/pool")
async def connection_pool_status():
    """Connection pool status endpoint"""
    try:
        from database import get_connection_pool_status
        return get_connection_pool_status()
    except Exception as e:
        logger.error(f"Pool status check failed: {e}")
        return {
            "status": "error",
            "error": str(e),
            "timestamp": utc_now().isoformat()
        }

if __name__ == "__main__":
    import uvicorn
    import os
    
    # Get port from environment variable
    PORT = int(os.getenv('PORT', '8000'))
    
    logger.info(f"Starting Adobe AEP Integration Service on port {PORT}...")
    
    uvicorn.run(app, host="0.0.0.0", port=PORT)