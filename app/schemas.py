"""Schemas Pydantic de entrada e saída da API."""

import re
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_serializer,
    field_validator,
)

CENT = Decimal("0.01")

SUGGESTED_CATEGORIES = [
    "eletrônicos",
    "roupas",
    "alimentos",
    "livros",
    "casa",
    "esporte",
    "beleza",
    "outros",
]

_CATEGORY_RE = re.compile(r"^[a-zà-ÿ0-9][a-zà-ÿ0-9 \-]*$")


def money(value: Decimal | int | float | str) -> Decimal:
    """Normaliza um valor monetário para exatamente 2 casas decimais."""
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def _strip(value: object) -> object:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def _normalize_category(value: object) -> object:
    if isinstance(value, str):
        value = re.sub(r"\s+", " ", value.strip().lower())
        if value and not _CATEGORY_RE.match(value):
            raise ValueError(
                "Categoria deve conter apenas letras, números, "
                "espaços e hífen."
            )
    return value


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ProductBase(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    # Sempre positivo, no máximo 2 casas: centavos, sem fração.
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    stock: int = Field(default=0, ge=0, le=1_000_000)
    category: str = Field(min_length=2, max_length=40)
    active: bool = True

    @field_validator("name", "description", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> object:
        return _strip(value)

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, value: object) -> object:
        return _normalize_category(value)


class ProductCreate(ProductBase):
    pass


class ProductUpdate(ProductBase):
    """Atualização completa (PUT): todos os campos são reenviados."""


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    seller_id: int
    name: str
    description: str | None
    price: Decimal
    stock: int
    category: str
    active: bool
    created_at: datetime
    updated_at: datetime

    @field_serializer("price")
    def _serialize_price(self, value: Decimal) -> str:
        return str(money(value))


class OrderItemIn(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=1000)


class OrderCreate(BaseModel):
    items: list[OrderItemIn] = Field(min_length=1, max_length=100)


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    product_name: str
    unit_price: Decimal
    quantity: int
    subtotal: Decimal

    @field_serializer("unit_price", "subtotal")
    def _serialize_money(self, value: Decimal) -> str:
        return str(money(value))


class OrderStatus(str, Enum):
    pending = "pending"
    paid = "paid"
    shipped = "shipped"
    delivered = "delivered"
    cancelled = "cancelled"


class OrderStatusUpdate(BaseModel):
    status: OrderStatus


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    buyer_id: int
    status: OrderStatus
    total: Decimal
    items: list[OrderItemOut]
    created_at: datetime
    updated_at: datetime

    @field_serializer("total")
    def _serialize_total(self, value: Decimal) -> str:
        return str(money(value))
