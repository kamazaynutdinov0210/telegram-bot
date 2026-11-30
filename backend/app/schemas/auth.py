from uuid import UUID

from pydantic import BaseModel, ConfigDict


class TelegramAuthRequest(BaseModel):
    init_data: str


class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    telegram_id: int
    username: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    timezone: str
    google_calendar_connected: bool


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfile
