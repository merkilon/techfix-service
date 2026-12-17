import re
from typing import Optional
from pydantic import BaseModel, Field, field_validator

ALLOWED_STATUSES = [
    "Прийнято в роботу",
    "Діагностика",
    "В роботі",
    "Готово до видачі",
]


def normalize_ua_phone(raw: str) -> Optional[str]:
    cleaned = re.sub(r"[\s\-\(\)]", "", raw.strip())
    if not re.match(r"^\+?3?8?0\d{9}$", cleaned):
        return None
    if cleaned.startswith("0"):
        return "+38" + cleaned
    if cleaned.startswith("380"):
        return "+" + cleaned
    return cleaned


class OrderCreate(BaseModel):
    client_name: str = Field(..., min_length=2, max_length=100)
    phone: str = Field(..., min_length=10, max_length=25)
    device_type: str = Field(..., min_length=2, max_length=80)
    issue: str = Field(..., min_length=5, max_length=500)
    estimated_price: Optional[str] = Field(default="За результатами діагностики", max_length=80)

    @field_validator("client_name", "device_type", "issue")
    @classmethod
    def strip_text(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Поле не може бути порожнім")
        return cleaned

    @field_validator("phone")
    @classmethod
    def validate_ua_phone(cls, v: str) -> str:
        normalized = normalize_ua_phone(v)
        if not normalized:
            raise ValueError("Введіть коректний номер телефону (формат +380XXXXXXXXX або 0XXXXXXXXX)")
        return normalized


class OrderUpdate(BaseModel):
    status: Optional[str] = None
    issue: Optional[str] = Field(default=None, min_length=3, max_length=500)
    estimated_price: Optional[str] = Field(default=None, min_length=1, max_length=80)
    admin_comment: Optional[str] = Field(default=None, max_length=600)

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ALLOWED_STATUSES:
            raise ValueError("Неприпустимий статус замовлення")
        return v

    @field_validator("issue", "estimated_price")
    @classmethod
    def not_blank_optional(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            cleaned = v.strip()
            if not cleaned:
                raise ValueError("Поле не може бути порожнім")
            return cleaned
        return v

    @field_validator("admin_comment")
    @classmethod
    def clean_comment(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            return v.strip()
        return v


class B2BCreate(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=120)
    contact_person: str = Field(..., min_length=2, max_length=100)
    contact_info: str = Field(..., min_length=5, max_length=120)
    cooperation_type: str = Field(..., min_length=2, max_length=100)
    details: str = Field(..., min_length=5, max_length=600)

    @field_validator("company_name", "contact_person", "cooperation_type", "details")
    @classmethod
    def not_blank(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Поле не може бути порожнім")
        return cleaned

    @field_validator("contact_info")
    @classmethod
    def validate_contact_info(cls, v: str) -> str:
        cleaned = v.strip()
        email_pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
        if re.match(email_pattern, cleaned):
            return cleaned.lower()

        normalized_phone = normalize_ua_phone(cleaned)
        if normalized_phone:
            return normalized_phone

        raise ValueError("Введіть коректний Email або номер телефону (0XXXXXXXXX)")


class AdminLoginRequest(BaseModel):
    password: str = Field(..., min_length=1)
