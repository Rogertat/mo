"""Launch deploy / configure clients (Step 2 — extracted from adobe_aep_controller).

Copy-paste move of Adobe*Service classes; no logic rewrite.
``LaunchDeployClient`` satisfies IDeployClient for PlatformRegistry.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional

import httpx
from fastapi import HTTPException

from models import AutotagDB
from models.adobe_aep_schemas import (
    DataElementCreationResult,
    DataElementTemplate,
    DynamicDataElementRequest,
    ExtensionCreationResult,
    ExtensionTemplate,
    SimpleDataElementRequest,
)
from core.contract.data_layer_globals import (
    NAMESPACE_DATA_LAYER,
    acdl_extension_settings,
)
from core.constants.adobe_aep import (
    ACCEPT_HEADER,
    CONTENT_TYPE_HEADER,
    CORE_PAGE_INFO_DESC,
    DATALAYER_COMPUTED_STATE_DESC,
    EXTENSION_CREATION_SUCCESS,
    REACTOR_BASE_URL,
)
from core.platform.launch.auth_client import AdobeAuthService, LaunchAuthClient

logger = logging.getLogger(__name__)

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
            logger.info(
                "Configuration: Data Layer Name: %s, Inject Library: true",
                acdl_extension_settings()["dataLayerName"],
            )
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
            settings=json.dumps(
                {"path": f"window.{NAMESPACE_DATA_LAYER}"},
                separators=(",", ":"),
            ),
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


class LaunchDeployClient:
    """IDeployClient — configure credentials / token for Launch Reactor flows."""

    def configure(self, credentials: dict) -> Any:
        """Validate credentials and return a ready auth handle.

        Production property/extension/rule create still uses Adobe*Service
        classmethods; this slot exposes a registry-friendly configure surface.
        """
        creds = dict(credentials or {})
        if not creds:
            return {"status": "error", "reason": "missing_credentials"}
        if creds.get("access_token") or creds.get("bearer_token"):
            return {
                "status": "configured",
                "platform": "launch",
                "auth_mode": "bearer",
                "access_token": creds.get("access_token") or creds.get("bearer_token"),
                "client": self,
            }
        return {
            "status": "configured",
            "platform": "launch",
            "auth_mode": "client_credentials",
            "credentials": {
                k: creds.get(k)
                for k in (
                    "client_id",
                    "client_secret",
                    "scopes",
                    "ims_org",
                    "api_key",
                    "company_id",
                )
                if creds.get(k) is not None
            },
            "auth_client": LaunchAuthClient,
            "client": self,
        }


# Architecture aliases (optional preferred names)
LaunchPropertyService = AdobePropertyService
LaunchExtensionService = AdobeExtensionService
LaunchRuleService = AdobeRuleService
LaunchWorkflowService = AdobeWorkflowService
LaunchDataElementService = AdobeDataElementService

__all__ = [
    "AdobePropertyService",
    "AdobeExtensionService",
    "AdobeRuleService",
    "AdobeWorkflowService",
    "AdobeDataElementService",
    "WorkflowStepResult",
    "LaunchDeployClient",
    "LaunchPropertyService",
    "LaunchExtensionService",
    "LaunchRuleService",
    "LaunchWorkflowService",
    "LaunchDataElementService",
]
