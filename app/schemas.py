"""Pydantic request/response schemas."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator

from .enums import BoardType, JobStatus, PlanStatus
from .services import rebook

# --- auth ---


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    plan_status: PlanStatus
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class Attribution(BaseModel):
    """Ad attribution captured in the browser and sent with the magic-link
    request. Everything optional; unknown keys are ignored; values are clipped
    and stripped of control characters server-side. Never used for auth."""

    model_config = ConfigDict(extra="ignore")

    utm_source: str | None = None
    utm_medium: str | None = None
    utm_campaign: str | None = None
    utm_content: str | None = None
    utm_term: str | None = None
    fbclid: str | None = None
    gclid: str | None = None
    fbp: str | None = None
    fbc: str | None = None
    ga_client_id: str | None = None
    referrer: str | None = None
    landing_url: str | None = None
    captured_at: str | None = None

    @field_validator("*", mode="before")
    @classmethod
    def _clip(cls, v, info):
        if v is None or not isinstance(v, str):
            return v if isinstance(v, str) or v is None else None
        v = "".join(ch for ch in v if ch >= " " and ch != "\x7f").strip()
        limit = 2048 if info.field_name in ("referrer", "landing_url") else 512
        return v[:limit] or None


class MagicLinkRequest(BaseModel):
    email: EmailStr
    # Explicit, default-off consent; the timestamp is stored server-side.
    marketing_opt_in: bool = False
    # Browser-captured ad attribution (optional, additive — see Attribution).
    attribution: Attribution | None = None
    # The browser's Meta Lead event id (dedup with the pixel); accepted for
    # forward compatibility, not yet consumed server-side.
    event_id: str | None = Field(default=None, max_length=64)
    # Marks a resend of an existing request: the server behaves identically,
    # the browser uses it to suppress marketing events.
    resend: bool = False


class PasswordForgot(BaseModel):
    email: EmailStr


class PasswordReset(BaseModel):
    token: str
    # Same bounds as UserCreate.password — a reset must not accept a password
    # that registration would refuse.
    password: str = Field(min_length=8, max_length=128)


# --- monitoring jobs ---


class MonitoringJobCreate(BaseModel):
    hotel_name_raw: str
    city: str | None = None
    country: str | None = None
    lat: float | None = None
    lng: float | None = None

    check_in: date
    check_out: date

    room_type_raw: str | None = None
    board_type: BoardType | None = None
    adults: int | None = None
    children: int | None = None

    original_price: Decimal
    currency: str = Field(min_length=3, max_length=3)
    original_ota: str | None = None

    refundable: bool = False
    cancellation_deadline: datetime | None = None
    cancellation_terms_raw: str | None = None


class MonitoringJobUpdate(BaseModel):
    """Partial update — all fields optional."""

    hotel_id: str | None = None
    city: str | None = None
    country: str | None = None
    lat: float | None = None
    lng: float | None = None
    room_type_raw: str | None = None
    board_type: BoardType | None = None
    adults: int | None = None
    children: int | None = None
    refundable: bool | None = None
    cancellation_deadline: datetime | None = None
    cancellation_terms_raw: str | None = None
    status: JobStatus | None = None


class MonitoringJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    status: JobStatus

    hotel_name_raw: str
    hotel_id: str | None
    hotel_candidates: str | None
    city: str | None
    country: str | None

    check_in: date
    check_out: date
    nights: int

    room_type_raw: str | None
    board_type: BoardType | None
    adults: int | None
    children: int | None

    original_price: Decimal
    currency: str
    original_ota: str | None

    refundable: bool
    cancellation_deadline: datetime | None

    created_at: datetime
    last_checked_at: datetime | None
    next_check_at: datetime | None
    check_count: int
    current_best_price: Decimal | None
    current_best_ota: str | None
    current_best_url: str | None
    lowest_seen_price: Decimal | None

    # Where the user can go and look at today's price for this stay (§9 mode A).
    # Derived, not stored: it's built from the booking itself, so it stays right
    # if the search base or the affiliate params change. The dashboard needs the
    # same link the deadline email sends — a screen that says "rates moved" with
    # nothing to click is a dead end.
    @computed_field  # type: ignore[prop-decorator]
    @property
    def check_url(self) -> str | None:
        return rebook.check_prices_url(self)
