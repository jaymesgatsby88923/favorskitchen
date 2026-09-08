from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field

CurriculumStatus = Literal["draft", "published"]


class CurriculumCreate(BaseModel):
    name: str = Field(..., min_length=1)
    description: Optional[str] = None
    duration_weeks: Optional[int] = Field(None, ge=1)
    cover_image_url: Optional[str] = None
    status: CurriculumStatus = "draft"


class CurriculumUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1)
    description: Optional[str] = None
    duration_weeks: Optional[int] = Field(None, ge=1)
    cover_image_url: Optional[str] = None
    status: Optional[CurriculumStatus] = None


class CurriculumResponse(BaseModel):
    curriculum_id: UUID
    name: str
    description: Optional[str] = None
    duration_weeks: Optional[int] = None
    cover_image_url: Optional[str] = None
    status: CurriculumStatus
    created_at: datetime
    updated_at: datetime


class CurriculumListItem(CurriculumResponse):
    student_count: int = 0


class CurriculumListResponse(BaseModel):
    items: list[CurriculumListItem]
    total: int


SectionStatus = Literal["draft", "published"]
TopicStatus = Literal["draft", "published"]


class SectionCreate(BaseModel):
    title: str = Field(..., min_length=1)
    description: Optional[str] = None
    sort_order: int = 0
    status: SectionStatus = "draft"


class SectionUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1)
    description: Optional[str] = None
    sort_order: Optional[int] = None
    status: Optional[SectionStatus] = None


class TopicCreate(BaseModel):
    title: str = Field(..., min_length=1)
    info: Optional[str] = None
    recipe_id: Optional[UUID] = None
    sort_order: int = 0
    status: TopicStatus = "draft"


class TopicUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1)
    info: Optional[str] = None
    recipe_id: Optional[UUID] = None
    sort_order: Optional[int] = None
    status: Optional[TopicStatus] = None


class TopicResponse(BaseModel):
    topic_id: UUID
    section_id: UUID
    title: str
    info: Optional[str] = None
    recipe_id: Optional[UUID] = None
    recipe_name: Optional[str] = None
    sort_order: int
    status: TopicStatus
    created_at: datetime
    updated_at: datetime


class SectionResponse(BaseModel):
    section_id: UUID
    curriculum_id: UUID
    title: str
    description: Optional[str] = None
    sort_order: int
    status: SectionStatus
    created_at: datetime
    updated_at: datetime
    topics: list[TopicResponse] = Field(default_factory=list)
