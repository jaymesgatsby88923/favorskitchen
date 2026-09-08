from uuid import UUID

from fastapi import APIRouter, Depends, Response

from dependencies.dependencies import require_admin
from models.curriculum import (
    SectionCreate,
    SectionResponse,
    SectionUpdate,
    TopicCreate,
    TopicResponse,
    TopicUpdate,
)
from services import curriculum_content_service

router = APIRouter(tags=["Curriculum Content"])


@router.get("/curricula/{curriculum_id}/sections", response_model=list[SectionResponse])
def list_sections(
    curriculum_id: UUID,
    _admin=Depends(require_admin),
):
    return curriculum_content_service.list_sections(curriculum_id)


@router.post(
    "/curricula/{curriculum_id}/sections",
    response_model=SectionResponse,
    status_code=201,
)
def create_section(
    curriculum_id: UUID,
    payload: SectionCreate,
    _admin=Depends(require_admin),
):
    return curriculum_content_service.create_section(curriculum_id, payload)


@router.patch("/sections/{section_id}", response_model=SectionResponse)
def update_section(
    section_id: UUID,
    payload: SectionUpdate,
    _admin=Depends(require_admin),
):
    return curriculum_content_service.update_section(section_id, payload)


@router.delete("/sections/{section_id}", status_code=204)
def delete_section(
    section_id: UUID,
    _admin=Depends(require_admin),
):
    curriculum_content_service.delete_section(section_id)
    return Response(status_code=204)


@router.post(
    "/sections/{section_id}/topics",
    response_model=TopicResponse,
    status_code=201,
)
def create_topic(
    section_id: UUID,
    payload: TopicCreate,
    _admin=Depends(require_admin),
):
    return curriculum_content_service.create_topic(section_id, payload)


@router.patch("/topics/{topic_id}", response_model=TopicResponse)
def update_topic(
    topic_id: UUID,
    payload: TopicUpdate,
    _admin=Depends(require_admin),
):
    return curriculum_content_service.update_topic(topic_id, payload)


@router.delete("/topics/{topic_id}", status_code=204)
def delete_topic(
    topic_id: UUID,
    _admin=Depends(require_admin),
):
    curriculum_content_service.delete_topic(topic_id)
    return Response(status_code=204)
