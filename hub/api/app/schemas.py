from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .models import ITEM_KINDS, ITEM_STATUSES

Kind = Literal["bug", "broken", "slow", "confusing", "idea", "feedback", "unanswered_ask"]
UserKind = Literal["bug", "broken", "slow", "confusing", "idea", "feedback"]
Status = Literal["new", "in_progress", "planned", "closed"]
assert set(Kind.__args__) == set(ITEM_KINDS) and set(Status.__args__) == set(ITEM_STATUSES)


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class ForgotIn(BaseModel):
    email: str = Field(max_length=254)


class ResetIn(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(min_length=12, max_length=200)


class FeedbackIn(BaseModel):
    kind: UserKind
    message: str = Field(min_length=3, max_length=4000)
    page: str | None = Field(default=None, max_length=300)
    screen: str | None = Field(default=None, max_length=40)


class ServerFeedbackIn(FeedbackIn):
    """Sent by an app's own backend with its secret, so it names the person itself."""
    user_email: str = Field(max_length=254)
    user_name: str | None = Field(default=None, max_length=120)


class AskMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=4000)


class AskIn(BaseModel):
    messages: list[AskMessage] = Field(min_length=1, max_length=20)
    page: str | None = Field(default=None, max_length=300)

    @field_validator("messages")
    @classmethod
    def last_is_user(cls, v: list[AskMessage]) -> list[AskMessage]:
        if v[-1].role != "user":
            raise ValueError("the last message must be the question")
        return v


class HeartbeatIn(BaseModel):
    version: str | None = Field(default=None, max_length=60)
    url: str | None = Field(default=None, max_length=300)


class AppIn(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,58}[a-z0-9]$")
    name: str = Field(min_length=2, max_length=120)
    url: str | None = Field(default=None, max_length=300)
    repo: str | None = Field(default=None, max_length=200)
    owner: str | None = Field(default=None, max_length=120)
    allowed_origins: str = Field(default="", max_length=4000)
    help_guide: str = Field(default="", max_length=200_000)
    suggested_questions: str = Field(default="", max_length=4000)
    install_dir: str | None = Field(default=None, max_length=120, pattern=r"^([A-Za-z0-9][A-Za-z0-9._-]{0,119})?$")
    map_url: str | None = Field(default=None, max_length=300)
    ask_enabled: bool = True


class AppUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    url: str | None = Field(default=None, max_length=300)
    repo: str | None = Field(default=None, max_length=200)
    owner: str | None = Field(default=None, max_length=120)
    allowed_origins: str | None = Field(default=None, max_length=4000)
    help_guide: str | None = Field(default=None, max_length=200_000)
    suggested_questions: str | None = Field(default=None, max_length=4000)
    install_dir: str | None = Field(default=None, max_length=120, pattern=r"^([A-Za-z0-9][A-Za-z0-9._-]{0,119})?$")
    map_url: str | None = Field(default=None, max_length=300)
    ask_enabled: bool | None = None
    active: bool | None = None
    in_production: bool | None = None


class ItemUpdate(BaseModel):
    status: Status | None = None
    reply: str | None = Field(default=None, max_length=4000)


class UserIn(BaseModel):
    email: str = Field(max_length=254)
    full_name: str = Field(min_length=2, max_length=120)
    role: Literal["admin", "staff"] = "staff"


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: Literal["admin", "staff"] | None = None
    active: bool | None = None


class SettingsIn(BaseModel):
    values: dict[str, str]
