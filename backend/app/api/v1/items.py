from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.calendar_item import ItemStatus, ItemType
from app.models.user import User
from app.schemas.calendar import (
    AssignmentWorkspaceResponse,
    CalendarItemCreate,
    CalendarItemResponse,
    CalendarItemUpdate,
    ChecklistCreateRequest,
    NaturalLanguageParseRequest,
    NaturalLanguageParseResponse,
    RecurringItemCreate,
)
from app.services.calendar_service import CalendarService
from app.services.nlp_parser import parse_natural_language
from app.services.recurrence_service import RecurrenceService

router = APIRouter(prefix="/items", tags=["items"])


def _service(db: AsyncSession, settings: Settings) -> CalendarService:
    return CalendarService(db=db, settings=settings)


@router.post(
    "/recurring",
    response_model=list[CalendarItemResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_recurring_series(
    body: RecurringItemCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[CalendarItemResponse]:
    rule = body.recurrence_rule
    payload = CalendarItemCreate(**body.model_dump(exclude={"recurrence_rule"}))
    return await RecurrenceService(db, settings).create_series(current_user, payload, rule)


@router.get("/series/{series_id}", response_model=list[CalendarItemResponse])
async def list_series(
    series_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[CalendarItemResponse]:
    return await RecurrenceService(db, settings).list_series(current_user, series_id)


@router.patch("/series/{series_id}", response_model=list[CalendarItemResponse])
async def update_series(
    series_id: UUID,
    body: CalendarItemUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[CalendarItemResponse]:
    return await RecurrenceService(db, settings).update_series(current_user, series_id, body)


@router.delete("/series/{series_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_series(
    series_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    await RecurrenceService(db, settings).delete_series(current_user, series_id)


@router.post("", response_model=CalendarItemResponse, status_code=status.HTTP_201_CREATED)
async def create_item(
    body: CalendarItemCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CalendarItemResponse:
    return await _service(db, settings).create_item(current_user, body)


@router.post("/parse", response_model=NaturalLanguageParseResponse)
async def parse_item_from_natural_language(
    body: NaturalLanguageParseRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> NaturalLanguageParseResponse:
    tz_name = body.timezone or current_user.timezone
    parsed = parse_natural_language(body.text, tz_name=tz_name)
    created = None
    if body.create:
        created = await _service(db, settings).create_item(current_user, parsed.item)
    return NaturalLanguageParseResponse(
        parsed=parsed.item,
        confidence=parsed.confidence,
        created_item=created,
    )


@router.get("", response_model=list[CalendarItemResponse])
async def list_items(
    item_type: ItemType | None = Query(default=None),
    status_filter: ItemStatus | None = Query(default=None, alias="status"),
    course_name: str | None = Query(default=None),
    search: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[CalendarItemResponse]:
    return await _service(db, settings).list_items(
        current_user,
        item_type=item_type,
        status_filter=status_filter,
        course_name=course_name,
        search=search,
    )


@router.get("/{item_id}", response_model=CalendarItemResponse)
async def get_item(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CalendarItemResponse:
    return await _service(db, settings).get_item(current_user, item_id)


@router.patch("/{item_id}", response_model=CalendarItemResponse)
async def update_item(
    item_id: UUID,
    body: CalendarItemUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CalendarItemResponse:
    return await _service(db, settings).update_item(current_user, item_id, body)


@router.post("/{item_id}/complete", response_model=CalendarItemResponse)
async def complete_item(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CalendarItemResponse:
    return await _service(db, settings).complete_item(current_user, item_id)


@router.get("/{item_id}/workspace", response_model=AssignmentWorkspaceResponse)
async def get_workspace(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AssignmentWorkspaceResponse:
    """Return an item's workspace: metadata, checklist progress, files by purpose."""
    return await _service(db, settings).get_workspace(current_user, item_id)


@router.post("/{item_id}/checklist", response_model=CalendarItemResponse)
async def add_checklist_item(
    item_id: UUID,
    body: ChecklistCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CalendarItemResponse:
    return await _service(db, settings).add_checklist_item(current_user, item_id, body.text)


@router.patch("/{item_id}/checklist/{step_id}", response_model=CalendarItemResponse)
async def toggle_checklist_item(
    item_id: UUID,
    step_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CalendarItemResponse:
    return await _service(db, settings).toggle_checklist_item(current_user, item_id, step_id)


@router.delete("/{item_id}/checklist/{step_id}", response_model=CalendarItemResponse)
async def remove_checklist_item(
    item_id: UUID,
    step_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CalendarItemResponse:
    return await _service(db, settings).remove_checklist_item(current_user, item_id, step_id)


@router.patch("/{item_id}/occurrence", response_model=CalendarItemResponse)
async def update_occurrence(
    item_id: UUID,
    body: CalendarItemUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CalendarItemResponse:
    return await RecurrenceService(db, settings).update_occurrence(current_user, item_id, body)


@router.post("/{item_id}/cancel-occurrence", response_model=CalendarItemResponse)
async def cancel_occurrence(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CalendarItemResponse:
    return await RecurrenceService(db, settings).cancel_occurrence(current_user, item_id)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    await _service(db, settings).delete_item(current_user, item_id)
