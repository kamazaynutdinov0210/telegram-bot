from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.security import (
    SecurityError,
    create_access_token,
    verify_telegram_init_data,
)
from app.db.session import get_db
from app.models.user import User
from app.repositories.user_repo import UserRepository
from app.schemas.auth import AuthTokenResponse, TelegramAuthRequest, UserProfile
from app.schemas.calendar import UserUpdateRequest

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/telegram", response_model=AuthTokenResponse)
async def authenticate_telegram_mini_app(
    body: TelegramAuthRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    """Validate Telegram Mini App initData server-side and issue a session JWT."""
    try:
        verified = verify_telegram_init_data(
            init_data=body.init_data,
            bot_token=settings.TELEGRAM_BOT_TOKEN,
            max_age_seconds=settings.TELEGRAM_INIT_DATA_MAX_AGE_SECONDS,
        )
    except SecurityError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    tg_user = verified.get("user")
    if not isinstance(tg_user, dict) or "id" not in tg_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Telegram user payload in initData.",
        )

    repo = UserRepository(db)
    user = await repo.upsert_from_telegram(
        telegram_id=int(tg_user["id"]),
        username=tg_user.get("username"),
        first_name=tg_user.get("first_name"),
        last_name=tg_user.get("last_name"),
    )

    token = create_access_token(
        subject=str(user.id),
        secret_key=settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
        expires_minutes=settings.JWT_EXPIRE_MINUTES,
        extra_claims={"tg_id": user.telegram_id},
    )
    return AuthTokenResponse(access_token=token, user=UserProfile.model_validate(user))


@router.get("/me", response_model=UserProfile)
async def get_me(current_user: User = Depends(get_current_user)) -> UserProfile:
    return UserProfile.model_validate(current_user)


@router.patch("/me", response_model=UserProfile)
async def update_me(
    body: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfile:
    repo = UserRepository(db)
    updated = await repo.update_timezone(current_user, body.timezone)
    return UserProfile.model_validate(updated)
