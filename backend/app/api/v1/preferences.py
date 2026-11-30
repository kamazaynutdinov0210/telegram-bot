"""Personalization preferences API (strict, token-based configuration)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.repositories.user_repo import UserRepository
from app.schemas.preferences import PersonalizationPreferences, PreferencesUpdate

router = APIRouter(prefix="/preferences", tags=["preferences"])


def current_preferences(user: User) -> PersonalizationPreferences:
    raw = user.ui_preferences
    if not isinstance(raw, dict):
        return PersonalizationPreferences()
    try:
        return PersonalizationPreferences.model_validate(raw)
    except Exception:  # noqa: BLE001 - corrupt/stale preferences fall back
        return PersonalizationPreferences()


@router.get("", response_model=PersonalizationPreferences)
async def get_preferences(
    current_user: User = Depends(get_current_user),
) -> PersonalizationPreferences:
    return current_preferences(current_user)


@router.patch("", response_model=PersonalizationPreferences)
async def update_preferences(
    body: PreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PersonalizationPreferences:
    merged = current_preferences(current_user).model_dump(mode="json")
    patch = body.model_dump(exclude_unset=True, exclude_none=True, mode="json")
    if "category_colors" in patch:
        # Merge nested color map so partial updates keep other categories.
        merged["category_colors"] = {
            **merged.get("category_colors", {}),
            **patch.pop("category_colors"),
        }
    merged.update(patch)
    validated = PersonalizationPreferences.model_validate(merged)
    await UserRepository(db).update_ui_preferences(current_user, validated.model_dump(mode="json"))
    return validated
