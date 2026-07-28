from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, validator, field_validator

from core.constants.adobe_aep import (
    API_KEY_DESC,
    AUTOTAG_CONFIG_ID_DESC,
    BEARER_PREFIX,
    BEARER_TOKEN_DESC,
    BEARER_TOKEN_EMPTY_ERROR,
    ADOBE_DOMAIN_REGEX,
    CLEAN_TEXT_DESC,
    DATA_ELEMENT_ENABLED_DESC,
    DATA_ELEMENT_NAME_DESC,
    DEFAULT_VALUE_DESC,
    DELEGATE_DESCRIPTOR_ID_DESC,
    EXTENSION_ID_LINK_DESC,
    FORCE_LOWERCASE_DESC,
    IMS_ORG_DESC,
    IMS_ORG_EMPTY_ERROR,
    JSON_SETTINGS_DESC,
    STORAGE_DURATION_DESC,
)

class AdobeOAuthTokenResponse(BaseModel):
    access_token: str
    token_type: str
    expires_in: int

# Backward-compatible alias for Adobe IMS OAuth token payloads.
TokenResponse = AdobeOAuthTokenResponse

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
        if not v or not re.match(ADOBE_DOMAIN_REGEX, v):
            raise ValueError('Invalid domain format')
        return v.lower().strip()
    
    @validator('platform')
    def validate_platform(cls, v):
        if v.lower() not in ['web', 'mobile']:
            raise ValueError('Platform must be either "web" or "mobile"')
        return v.lower()

class AdobeFormatPropertyRequest(BaseModel):
    data: PropertyRequest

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
        if not v or not re.match(ADOBE_DOMAIN_REGEX, v):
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

class ReactorAuthBody(BaseModel):
    access_token: str = Field(..., description=BEARER_TOKEN_DESC)
    api_key: str = Field(..., description=API_KEY_DESC)
    ims_org: str = Field("", description=f"{IMS_ORG_DESC} (optional for company discovery)")


class ReactorListPropertiesBody(BaseModel):
    access_token: str = Field(..., description=BEARER_TOKEN_DESC)
    api_key: str = Field(..., description=API_KEY_DESC)
    ims_org: str = Field(..., description=IMS_ORG_DESC)


class ReactorCreatePropertyBody(ReactorListPropertiesBody):
    name: str = Field(..., description="Launch property name")
    domains: List[str] = Field(default_factory=list, description="Property domains")
    platform: str = Field(default="web", description="Property platform (web)")


class AepListSchemasBody(BaseModel):
    access_token: str = Field(..., description=BEARER_TOKEN_DESC)
    api_key: str = Field(..., description=API_KEY_DESC)
    ims_org: str = Field(..., description=IMS_ORG_DESC)
    sandbox_name: str = Field("", description="AEP sandbox (x-sandbox-name); server default when blank")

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

class RuleWithCredentialsRequest(BaseModel):
    rule_name: str = Field(..., description="Name of the rule")
    enabled: bool = Field(default=True, description="Whether the rule is enabled")
    bearer_token: str = Field(..., description=BEARER_TOKEN_DESC)
    api_key: str = Field(..., description=API_KEY_DESC)
    ims_org: str = Field(..., description=IMS_ORG_DESC)

class LaunchSetupSummaryBody(BaseModel):
    access_token: str = Field(..., description=BEARER_TOKEN_DESC)
    api_key: str = Field(..., description=API_KEY_DESC)
    ims_org: str = Field(..., description=IMS_ORG_DESC)
    report_suite_dev: str = ""
    report_suite_staging: str = ""
    report_suite_prod: str = ""
    project_id: Optional[int] = None

