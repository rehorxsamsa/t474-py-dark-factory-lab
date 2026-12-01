"""Pydantic v2 schemas of the REST API."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from core.tickets import TicketStatus

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class TicketIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    description: NonEmptyText
    steps_to_reproduce: NonEmptyText
    expected_behavior: NonEmptyText


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    steps_to_reproduce: str
    expected_behavior: str
    status: TicketStatus
    created_at: datetime


class CheckOut(BaseModel):
    name: str
    ok: bool
    detail: str


class HealthOut(BaseModel):
    ok: bool
    checks: list[CheckOut]


class ErrorOut(BaseModel):
    detail: str
