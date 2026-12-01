"""Typed views of WooCommerce REST v3 payloads. Only the fields the CRM uses are modelled; unknown fields
are ignored, so additive API changes never break parsing. Field names follow the official v3 docs."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, field_validator


class _WooModel(BaseModel):
    model_config = ConfigDict(extra="ignore")


class WooAddress(_WooModel):
    first_name: str = ""
    last_name: str = ""
    company: str = ""
    city: str = ""
    country: str = ""
    email: str | None = None
    phone: str | None = None

    @field_validator("*", mode="before")
    @classmethod
    def _none_to_empty(cls, v, info):  # WooCommerce sometimes sends null for blank strings
        if v is None and info.field_name not in ("email", "phone"):
            return ""
        return v


class WooCustomer(_WooModel):
    id: int
    email: str = ""
    first_name: str = ""
    last_name: str = ""
    username: str = ""
    role: str = ""
    date_created_gmt: str | None = None
    date_modified_gmt: str | None = None
    billing: WooAddress = WooAddress()
    shipping: WooAddress = WooAddress()
    is_paying_customer: bool = False


class WooLineItem(_WooModel):
    id: int
    name: str = ""
    product_id: int | None = None
    variation_id: int | None = None
    quantity: int = 0
    total: str = "0"
    sku: str | None = None


class WooOrder(_WooModel):
    id: int
    number: str = ""
    status: str
    currency: str = "USD"
    date_created_gmt: str | None = None
    date_modified_gmt: str | None = None
    date_paid_gmt: str | None = None
    date_completed_gmt: str | None = None
    total: str = "0"
    total_tax: str = "0"
    discount_total: str = "0"
    shipping_total: str = "0"
    customer_id: int = 0  # official docs: "0 for guests"
    customer_note: str = ""
    billing: WooAddress = WooAddress()
    shipping: WooAddress = WooAddress()
    payment_method_title: str = ""
    line_items: list[WooLineItem] = []

    @field_validator("number", mode="before")
    @classmethod
    def _number_as_str(cls, v):
        return "" if v is None else str(v)


class WooOrderNote(_WooModel):
    id: int
    note: str = ""
    customer_note: bool = False
    date_created_gmt: str | None = None
