from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz

from models.base import utc_now

class Industry(SQLModel, table=True):
    """Industry table with minimal fields."""
    
    __tablename__ = "industries"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=100, unique=True, index=True)
    is_active: bool = Field(default=True)
    
    industry_goals: List["MapGoalIndustryDB"] = Relationship(back_populates="industry")
    projects: List["ProjectDB"] = Relationship(back_populates="industry")
    
    class Config:
        from_attributes = True
    
    def __repr__(self) -> str:
        return f"<Industry(id={self.id}, name='{self.name}', active={self.is_active})>"

    def __str__(self):
        return self.name

class MapGoalIndustryDB(SQLModel, table=True):
    """Mapping table between Goals and Industries."""
    
    __tablename__ = "map_goal_industry"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    goal_id_bigint: int = Field(foreign_key="goals.id", description="Foreign key to goals table")
    industry_id_bigint: int = Field(foreign_key="industries.id", description="Foreign key to industries table")
    is_active: bool = Field(default=True, description="Whether this mapping is active")
    created_date: datetime = Field(
        default_factory=lambda: datetime.now(pytz.UTC),
        description="When this mapping was created"
    )
    
    goal: Optional["GoalDB"] = Relationship(back_populates="goal_industries")
    industry: Optional["Industry"] = Relationship(back_populates="industry_goals")
    
    class Config:
        from_attributes = True
    
    def __repr__(self) -> str:
        return f"<MapGoalIndustryDB(id={self.id}, goal_id={self.goal_id_bigint}, industry_id={self.industry_id_bigint}, active={self.is_active})>"


# AutoTag Configuration Model

