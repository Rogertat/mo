from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field, ValidationError, EmailStr, field_validator
from datetime import datetime


class Platform(BaseModel):
    id: int
    name: str

class IndustryCreateRequest(BaseModel):
    name: str
    is_active: bool = True

class MapGoalIndustryBase(BaseModel):
    goal_id_bigint: int = Field(..., description="Goal ID")
    industry_id_bigint: int = Field(..., description="Industry ID")
    is_active: Optional[bool] = Field(True, description="Whether the mapping is active")

class MapGoalIndustryCreate(MapGoalIndustryBase):
    pass

class MapGoalIndustryUpdate(BaseModel):
    goal_id_bigint: Optional[int] = None
    industry_id_bigint: Optional[int] = None
    is_active: Optional[bool] = None

class MapGoalIndustryResponse(MapGoalIndustryBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True

class GoalIndustryMappingRequest(BaseModel):
    """Request model for adding industries to goals"""
    goal_ids: List[int] = Field(..., description="List of goal IDs", min_length=1)
    industry_ids: List[int] = Field(..., description="List of industry IDs", min_length=1)
    
    class Config:
        json_schema_extra = {
            "example": {
                "goal_ids": [1, 2, 3],
                "industry_ids": [1, 2]
            }
        }

class Environment(BaseModel):
    id: int
    name: str

class AnalyticsTool(BaseModel):
    id: int
    name: str

class IndustryBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=100, description="Industry name")
    is_active: Optional[bool] = Field(True, description="Whether the industry is active")

class IndustryCreate(IndustryBase):
    # @validator('name')
    def validate_name(cls, v):
        if not v or not v.strip():
            raise ValueError('Industry name cannot be empty')
        return v.strip().title()

class IndustryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    is_active: Optional[bool] = None
    
    # @validator('name')
    def validate_name(cls, v):
        if v is not None:
            if not v or not v.strip():
                raise ValueError('Industry name cannot be empty')
            return v.strip().title()
        return v

class IndustryResponse(IndustryBase):
    id: int

    class Config:
        from_attributes = True

