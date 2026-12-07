from datetime import datetime
from typing import List, Optional
from zoneinfo import ZoneInfo
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from apiSEC.database import UserRole

WIB = ZoneInfo("Asia/Jakarta")


class RegisterRequest(BaseModel):
    email: EmailStr = Field(description="User email address")
    password: str = Field(min_length=8, max_length=128, description="Password (min 8 characters)")
    full_name: Optional[str] = Field(default=None, description="Full name")
    birth_place: Optional[str] = Field(default=None, description="Birth place")
    birth_date: Optional[datetime] = Field(default=None, description="Birth date (ISO date)")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "email": "user@example.com",
                "password": "securepassword123",
                "full_name": "John Doe",
                "birth_place": "Jakarta",
                "birth_date": "2000-01-01T00:00:00",
            }
        }
    )


class RegisterResponse(BaseModel):
    message: str = "Registration successful"

    model_config = ConfigDict(
        json_schema_extra={"example": {"message": "Registration successful"}}
    )


class AddUserRequest(BaseModel):
    email: EmailStr = Field(description="User email address")
    password: str = Field(min_length=8, max_length=128, description="Password (min 8 characters)")
    role: UserRole = Field(default=UserRole.user, description="User role: user, admin, or superadmin")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"email": "newuser@example.com", "password": "securepassword123", "role": "user"}
        }
    )


class LoginRequest(BaseModel):
    email: EmailStr = Field(description="Registered email address")
    password: str = Field(description="User password")

    model_config = ConfigDict(
        json_schema_extra={"example": {"email": "user@example.com", "password": "securepassword123"}}
    )


class LoginResponse(BaseModel):
    access_token: str = Field(description="JWT access token")
    token_type: str = Field(default="bearer", description="Token type")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                "token_type": "bearer",
            }
        }
    )


class LogoutResponse(BaseModel):
    message: str = "Logged out successfully"

    model_config = ConfigDict(
        json_schema_extra={"example": {"message": "Logged out successfully"}}
    )


class LogoutRequest(BaseModel):
    token: str = Field(description="JWT access token to invalidate (optional, currently unused)")

    model_config = ConfigDict(
        json_schema_extra={"example": {"token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."}}
    )


class TokenData(BaseModel):
    sub: str
    role: UserRole
    exp: Optional[int] = None


class UserResponse(BaseModel):
    id: uuid.UUID = Field(description="Unique user identifier")
    email: str = Field(description="User email address")
    role: UserRole = Field(description="User role: user or admin")
    is_active: bool = Field(description="Account status")
    full_name: Optional[str] = Field(default=None, description="Full name")
    birth_place: Optional[str] = Field(default=None, description="Birth place")
    birth_date: Optional[datetime] = Field(default=None, description="Birth date")
    created_at: datetime = Field(description="Account creation timestamp")

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": "550e8400-e29b-41d4-a716-446655440000",
                "email": "user@example.com",
                "role": "user",
                "is_active": True,
                "created_at": "2026-09-16T09:00:00",
            }
        },
    )


class AddUserResponse(BaseModel):
    message: str = "User created successfully"
    user: Optional[UserResponse] = None

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "message": "User created successfully",
                "user": {
                    "id": "550e8400-e29b-41d4-a716-446655440000",
                    "email": "newuser@example.com",
                    "role": "user",
                    "is_active": True,
                    "created_at": "2026-09-16T09:00:00",
                },
            }
        }
    )


class UpdateRoleRequest(BaseModel):
    user_id: str = Field(description="UUID of user to update role")
    new_role: UserRole = Field(description="New role: user, admin, or superadmin")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"user_id": "550e8400-e29b-41d4-a716-446655440000", "new_role": "admin"}
        }
    )


class DeleteUserRequest(BaseModel):
    user_id: str = Field(description="UUID of user to delete (string format)")

    model_config = ConfigDict(
        json_schema_extra={"example": {"user_id": "550e8400-e29b-41d4-a716-446655440000"}}
    )


class UpdateRolePermissionsRequest(BaseModel):
    role: UserRole = Field(description="Role to update permissions for")
    permissions: List[str] = Field(description="List of permission names to assign")

    model_config = ConfigDict(
        json_schema_extra={"example": {"role": "admin", "permissions": ["user:read", "user:suspend", "log:read"]}}
    )


class UpdateRolePermissionsResponse(BaseModel):
    message: str = "Role permissions updated"
    role: UserRole
    permissions: List[str]

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "message": "Role permissions updated",
                "role": "admin",
                "permissions": ["user:read", "user:suspend", "log:read"],
            }
        }
    )


class DeleteUserResponse(BaseModel):
    message: str = "User deleted successfully"
    user_id: str


class SuspendUserRequest(BaseModel):
    user_id: str = Field(description="UUID of user to suspend")


class SuspendUserResponse(BaseModel):
    message: str
    user_id: str


class HealthResponse(BaseModel):
    status: str
    uptime_seconds: float
    cpu_percent: float
    memory_percent: float
    memory_available_mb: float


class ThreatLogEntry(BaseModel):
    ip: str
    jail: str
    timestamp: str
    failures: int


class ThreatLogsResponse(BaseModel):
    threats: List[ThreatLogEntry]
    total: int


class LoginLogResponse(BaseModel):
    id: int
    user_id: Optional[str]
    email: Optional[str]
    ip_address: Optional[str]
    user_agent: Optional[str]
    success: bool
    failure_reason: Optional[str]
    timestamp: datetime

    model_config = ConfigDict(from_attributes=True)


class UFWLogEntry(BaseModel):
    timestamp: str
    ip: str
    action: str
    interface: str


class UFWLogsResponse(BaseModel):
    logs: List[UFWLogEntry]
    total: int
