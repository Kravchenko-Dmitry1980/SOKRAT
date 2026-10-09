"""Strict public identity request and response models."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginInput(StrictModel):
    login: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=12, max_length=128)


class AcceptInviteInput(StrictModel):
    token: str = Field(min_length=32, max_length=512)
    login: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=12, max_length=128)


class ResetPasswordInput(StrictModel):
    token: str = Field(min_length=32, max_length=512)
    new_password: str = Field(min_length=12, max_length=128)


class InvitationInput(StrictModel):
    subject_id: UUID
    role: Literal["reader", "author"]
    expires_at: datetime


class ResetTokenInput(StrictModel):
    subject_id: UUID
    expires_at: datetime


class CsrfView(StrictModel):
    token: str = Field(min_length=16, max_length=256)


class UserView(StrictModel):
    id: UUID
    display_name: str = Field(min_length=1, max_length=200)
    active_org_id: UUID | None
    roles: list[str]


class AdminTokenIssueView(StrictModel):
    id: UUID
    token: str = Field(min_length=32, max_length=512)
    expires_at: datetime
