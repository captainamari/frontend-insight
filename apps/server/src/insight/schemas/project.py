from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from insight.schemas.auth import GlobalRole, IntranetEmail

ProjectRole = Literal["owner", "admin", "viewer"]
EffectiveProjectRole = Literal["platform_admin", "owner", "admin", "viewer"]
HealthStatus = Literal["healthy", "warning", "critical", "unknown"]

_APP_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
_MODULE_KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,99}$")


class ProjectSummary(BaseModel):
    id: UUID
    app_id: str
    name: str
    timezone: str
    is_active: bool
    created_at: datetime
    my_role: EffectiveProjectRole
    can_manage: bool
    can_read_diagnostics: bool
    module_count: int
    page_count: int
    member_count: int
    health_status: HealthStatus = "unknown"


class ProjectDetail(ProjectSummary):
    allowed_origins: list[str]
    raw_retention_days: int
    diag_retention_days: int
    diag_daily_quota_mb: int
    health_thresholds: dict[str, Any]


class ProjectListResponse(BaseModel):
    items: list[ProjectSummary]
    total: int
    page: int
    page_size: int


class CreateProjectRequest(BaseModel):
    app_id: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    timezone: str = Field(default="Asia/Shanghai", min_length=1, max_length=64)
    allowed_origins: list[str] = Field(default_factory=list, max_length=50)
    raw_retention_days: int = Field(default=90, ge=7, le=365)
    diag_retention_days: int = Field(default=14, ge=1, le=90)
    diag_daily_quota_mb: int = Field(default=200, ge=10, le=5000)
    health_thresholds: dict[str, Any] = Field(default_factory=dict)

    @field_validator("app_id")
    @classmethod
    def _validate_app_id(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not _APP_ID_PATTERN.match(normalized):
            raise ValueError("app_id must be 2-64 chars of lowercase letters, digits, '-' or '_'")
        return normalized


class UpdateProjectRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    allowed_origins: list[str] | None = Field(default=None, max_length=50)
    raw_retention_days: int | None = Field(default=None, ge=7, le=365)
    diag_retention_days: int | None = Field(default=None, ge=1, le=90)
    diag_daily_quota_mb: int | None = Field(default=None, ge=10, le=5000)
    health_thresholds: dict[str, Any] | None = None
    is_active: bool | None = None


class ModuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    module_key: str
    name: str
    display_order: int
    is_active: bool


class CreateModuleRequest(BaseModel):
    module_key: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=120)
    display_order: int = Field(default=0, ge=0, le=10000)
    is_active: bool = True

    @field_validator("module_key")
    @classmethod
    def _validate_module_key(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not _MODULE_KEY_PATTERN.match(normalized):
            raise ValueError("module_key must start with [a-z0-9] and contain only [a-z0-9_-]")
        return normalized


class UpdateModuleRequest(BaseModel):
    module_key: str | None = Field(default=None, min_length=1, max_length=100)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    display_order: int | None = Field(default=None, ge=0, le=10000)
    is_active: bool | None = None

    @field_validator("module_key")
    @classmethod
    def _validate_module_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        if not _MODULE_KEY_PATTERN.match(normalized):
            raise ValueError("module_key must start with [a-z0-9] and contain only [a-z0-9_-]")
        return normalized


class PageResponse(BaseModel):
    id: UUID
    project_id: UUID
    module_id: UUID | None
    module_name: str | None
    page_route: str
    name: str
    is_core: bool
    is_active: bool


class CreatePageRequest(BaseModel):
    page_route: str = Field(min_length=1, max_length=512)
    name: str = Field(min_length=1, max_length=120)
    module_id: UUID | None = None
    is_core: bool = False
    is_active: bool = True

    @field_validator("page_route")
    @classmethod
    def _validate_page_route(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.startswith("/"):
            raise ValueError("page_route must start with '/'")
        return cleaned


class UpdatePageRequest(BaseModel):
    page_route: str | None = Field(default=None, min_length=1, max_length=512)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    module_id: UUID | None = None
    clear_module: bool = False
    is_core: bool | None = None
    is_active: bool | None = None

    @field_validator("page_route")
    @classmethod
    def _validate_page_route(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned.startswith("/"):
            raise ValueError("page_route must start with '/'")
        return cleaned


class ProjectMemberResponse(BaseModel):
    project_id: UUID
    user_id: UUID
    email: str
    display_name: str
    global_role: GlobalRole
    is_active: bool
    role: ProjectRole
    can_read_diagnostics: bool
    created_at: datetime


class AddProjectMemberRequest(BaseModel):
    email: IntranetEmail | None = None
    user_id: UUID | None = None
    role: ProjectRole = "viewer"
    can_read_diagnostics: bool = False

    @model_validator(mode="after")
    def _validate_identifier(self) -> AddProjectMemberRequest:
        if self.email is None and self.user_id is None:
            raise ValueError("Either email or user_id must be provided")
        return self


class UpdateProjectMemberRequest(BaseModel):
    role: ProjectRole | None = None
    can_read_diagnostics: bool | None = None
