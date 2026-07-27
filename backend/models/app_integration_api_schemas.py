"""Pydantic request/response schemas for App Integrations APIs."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class IntegrationCatalogItem(BaseModel):
    id: str
    name: str
    category: str
    auth: str
    desc: str
    logo_bg: str = Field(alias="logoBg")
    status: str = "available"
    badge_text: Optional[str] = Field(default=None, alias="badgeText")

    class Config:
        populate_by_name = True


class IntegrationCatalogGroup(BaseModel):
    key: str
    label: str
    items: List[IntegrationCatalogItem]


class IntegrationCatalogResponse(BaseModel):
    groups: List[IntegrationCatalogGroup]


class IntegrationConnectionRow(BaseModel):
    integration: str
    status: str
    last_updated: Optional[str] = Field(default=None, alias="lastUpdated")
    meta: Optional[Any] = None
    enabled: bool = True

    class Config:
        populate_by_name = True


class IntegrationConnectionsResponse(BaseModel):
    integration_connections: List[IntegrationConnectionRow] = Field(
        alias="integrationConnections"
    )

    class Config:
        populate_by_name = True


class IntegrationLogRow(BaseModel):
    id: int
    ts: str
    integration: str
    level: str
    message: str


class IntegrationLogsResponse(BaseModel):
    integration_logs: List[IntegrationLogRow] = Field(alias="integrationLogs")

    class Config:
        populate_by_name = True


class ConnectIntegrationRequest(BaseModel):
    credentials: Dict[str, Any] = Field(default_factory=dict)


class ConnectPostgresRequest(BaseModel):
    url: str


class ConnectDrupalRequest(BaseModel):
    login_url: str = Field(alias="loginUrl")
    username: str
    password: str

    class Config:
        populate_by_name = True


class ConnectTrueNasRequest(BaseModel):
    base_url: str = Field(alias="baseUrl")
    api_key: str = Field(alias="apiKey")

    class Config:
        populate_by_name = True


class ConnectPrometheusRequest(BaseModel):
    base_url: str = Field(alias="baseUrl")
    api_key: Optional[str] = Field(default=None, alias="apiKey")

    class Config:
        populate_by_name = True


class SetIntegrationEnabledRequest(BaseModel):
    enabled: bool


class EnsureHealConfigRequest(BaseModel):
    project_id: int
    platform: str = "adobe_launch"


class IntegrationActionResponse(BaseModel):
    ok: bool
    message: str
    status: Optional[str] = None


class IntegrationCredentialsResponse(BaseModel):
    integration_credentials: Dict[str, Any] = Field(alias="integrationCredentials")

    class Config:
        populate_by_name = True
