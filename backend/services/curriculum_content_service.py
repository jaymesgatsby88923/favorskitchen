from uuid import UUID

from fastapi import HTTPException

from database.supabase import admin_supabase
from models.curriculum import (
    SectionCreate,
    SectionResponse,
    SectionUpdate,
    TopicCreate,
    TopicResponse,
    TopicUpdate,
)

SECTION_FIELDS = (
    "section_id, curriculum_id, title, description, sort_order, status, "
    "created_at, updated_at"
)
TOPIC_FIELDS = (
    "topic_id, section_id, title, info, recipe_id, sort_order, status, "
    "created_at, updated_at, recipes(name)"
)


def _ensure_curriculum_exists(curriculum_id: UUID) -> None:
    response = (
        admin_supabase
        .table("curricula")
        .select("curriculum_id")
        .eq("curriculum_id", str(curriculum_id))
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=404, detail="Curriculum not found")


def _ensure_section_exists(section_id: UUID) -> None:
    response = (
        admin_supabase
        .table("curriculum_sections")
        .select("section_id")
        .eq("section_id", str(section_id))
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=404, detail="Section not found")


def _ensure_recipe_exists(recipe_id: UUID) -> None:
    response = (
        admin_supabase
        .table("recipes")
        .select("recipe_id")
        .eq("recipe_id", str(recipe_id))
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=404, detail="Recipe not found")


def _build_topic_response(row: dict) -> TopicResponse:
    recipe = row.pop("recipes") or {}
    return TopicResponse(**row, recipe_name=recipe.get("name"))


def _fetch_topics_by_section(section_ids: list[UUID]) -> dict[str, list[TopicResponse]]:
    grouped: dict[str, list[TopicResponse]] = {str(section_id): [] for section_id in section_ids}
    if not section_ids:
        return grouped

    response = (
        admin_supabase
        .table("curriculum_topics")
        .select(TOPIC_FIELDS)
        .in_("section_id", [str(section_id) for section_id in section_ids])
        .order("sort_order")
        .execute()
    )

    for row in response.data:
        topic = _build_topic_response(row)
        grouped.setdefault(str(topic.section_id), []).append(topic)

    return grouped


def _build_section_response(row: dict, topics: list[TopicResponse]) -> SectionResponse:
    return SectionResponse(**row, topics=topics)


def list_sections(curriculum_id: UUID) -> list[SectionResponse]:
    _ensure_curriculum_exists(curriculum_id)

    response = (
        admin_supabase
        .table("curriculum_sections")
        .select(SECTION_FIELDS)
        .eq("curriculum_id", str(curriculum_id))
        .order("sort_order")
        .execute()
    )

    section_ids = [row["section_id"] for row in response.data]
    topics_by_section = _fetch_topics_by_section(section_ids)

    return [
        _build_section_response(row, topics_by_section.get(row["section_id"], []))
        for row in response.data
    ]


def create_section(curriculum_id: UUID, payload: SectionCreate) -> SectionResponse:
    _ensure_curriculum_exists(curriculum_id)

    data = payload.model_dump()
    data["curriculum_id"] = str(curriculum_id)

    response = admin_supabase.table("curriculum_sections").insert(data).execute()
    if not response.data:
        raise HTTPException(status_code=400, detail="Failed to create section")

    return _build_section_response(response.data[0], [])


def get_section(section_id: UUID) -> SectionResponse:
    response = (
        admin_supabase
        .table("curriculum_sections")
        .select(SECTION_FIELDS)
        .eq("section_id", str(section_id))
        .execute()
    )

    if not response.data:
        raise HTTPException(status_code=404, detail="Section not found")

    topics = _fetch_topics_by_section([section_id])[str(section_id)]
    return _build_section_response(response.data[0], topics)


def update_section(section_id: UUID, payload: SectionUpdate) -> SectionResponse:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return get_section(section_id)

    response = (
        admin_supabase
        .table("curriculum_sections")
        .update(updates)
        .eq("section_id", str(section_id))
        .execute()
    )

    if not response.data:
        raise HTTPException(status_code=404, detail="Section not found")

    return get_section(section_id)


def delete_section(section_id: UUID) -> None:
    _ensure_section_exists(section_id)
    admin_supabase.table("curriculum_sections").delete().eq(
        "section_id",
        str(section_id),
    ).execute()


def create_topic(section_id: UUID, payload: TopicCreate) -> TopicResponse:
    _ensure_section_exists(section_id)
    if payload.recipe_id is not None:
        _ensure_recipe_exists(payload.recipe_id)

    data = payload.model_dump()
    data["section_id"] = str(section_id)
    if data.get("recipe_id") is not None:
        data["recipe_id"] = str(data["recipe_id"])

    response = admin_supabase.table("curriculum_topics").insert(data).execute()
    if not response.data:
        raise HTTPException(status_code=400, detail="Failed to create topic")

    return get_topic(response.data[0]["topic_id"])


def get_topic(topic_id: UUID) -> TopicResponse:
    response = (
        admin_supabase
        .table("curriculum_topics")
        .select(TOPIC_FIELDS)
        .eq("topic_id", str(topic_id))
        .execute()
    )

    if not response.data:
        raise HTTPException(status_code=404, detail="Topic not found")

    return _build_topic_response(response.data[0])


def update_topic(topic_id: UUID, payload: TopicUpdate) -> TopicResponse:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return get_topic(topic_id)

    if updates.get("recipe_id") is not None:
        _ensure_recipe_exists(updates["recipe_id"])
        updates["recipe_id"] = str(updates["recipe_id"])

    response = (
        admin_supabase
        .table("curriculum_topics")
        .update(updates)
        .eq("topic_id", str(topic_id))
        .execute()
    )

    if not response.data:
        raise HTTPException(status_code=404, detail="Topic not found")

    return get_topic(topic_id)


def delete_topic(topic_id: UUID) -> None:
    existing = (
        admin_supabase
        .table("curriculum_topics")
        .select("topic_id")
        .eq("topic_id", str(topic_id))
        .execute()
    )
    if not existing.data:
        raise HTTPException(status_code=404, detail="Topic not found")

    admin_supabase.table("curriculum_topics").delete().eq(
        "topic_id",
        str(topic_id),
    ).execute()
