from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field, ValidationError, EmailStr, field_validator
from datetime import datetime


class EventBase(BaseModel):
    name: Optional[str] = None
    is_active: Optional[bool] = True
    Context: Optional[str] = None
    Adobe_Analytics_Name: Optional[str] = None
    Status: Optional[str] = None
    Platforms: Optional[str] = None
    Description: Optional[str] = None
    WhereWhenToSet: Optional[str] = None
    SetExample: Optional[str] = None
    KeyNotes: Optional[str] = None
    Type: Optional[str] = None
    visibility: Optional[str] = None
    tech_spec_trigger: Optional[str] = None
    tech_spec_metric: Optional[str] = None
    tech_spec_dimension: Optional[str] = None
    datalayer_trigger: Optional[str] = None
    datalayer_event_name: Optional[str] = None
    aep_xdm_path: Optional[str] = None
    datalayer_path: Optional[Dict] = None
    unique_event_recording: Optional[str] = None
    event_scope: Optional[str] = None
    event_trigger_type: Optional[str] = None

class EventCreate(EventBase):
    pass

class EventUpdate(BaseModel):
    name: Optional[str] = None
    is_active: Optional[bool] = None
    Context: Optional[str] = None
    Adobe_Analytics_Name: Optional[str] = None
    Status: Optional[str] = None
    Platforms: Optional[str] = None
    Description: Optional[str] = None
    WhereWhenToSet: Optional[str] = None
    SetExample: Optional[str] = None
    KeyNotes: Optional[str] = None
    Type: Optional[str] = None
    visibility: Optional[str] = None
    tech_spec_trigger: Optional[str] = None
    tech_spec_metric: Optional[str] = None
    tech_spec_dimension: Optional[str] = None
    datalayer_trigger: Optional[str] = None
    datalayer_event_name: Optional[str] = None
    aep_xdm_path: Optional[str] = None
    datalayer_path: Optional[Dict] = None
    unique_event_recording: Optional[str] = None
    event_scope: Optional[str] = None
    event_trigger_type: Optional[str] = None

class Event(EventBase):
    id: int
    
    class Config:
        from_attributes = True

# Project Pydantic models

