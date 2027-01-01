from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.core.rbac import SchoolRole
from app.modules.schools.models import School

JSONType = JSON().with_variant(JSONB(), "postgresql")


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    Global identity across the SmartSkuli central portal.
    A single user can belong to multiple schools with different roles via `school_memberships`.
    """

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_platform_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    memberships: Mapped[list["SchoolMembership"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class SchoolMembership(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Links a global User to a specific School with a school-scoped role.
    Inherits `school_id` from TenantMixin and is protected by PostgreSQL RLS.
    """

    __tablename__ = "school_memberships"
    __table_args__ = (
        UniqueConstraint("school_id", "user_id", name="uq_school_memberships_school_user"),
        UniqueConstraint("school_id", "staff_number", name="uq_school_memberships_staff_number"),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False, default=SchoolRole.STUDENT.value)
    extra_roles_json: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    duties_json: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    staff_number: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    department: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    user: Mapped[User] = relationship(back_populates="memberships")
    school: Mapped[School] = relationship()


class RefreshToken(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Revocable refresh token store. Only the SHA-256 hash is stored."""

    __tablename__ = "refresh_tokens"

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)


class PlatformSupportGrant(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Logged, time-limited support access grant allowing a Platform Admin to inspect
    a specific school's tenant data for troubleshooting. Never grants access to
    confidential Headmaster / BoM complaints.
    """

    __tablename__ = "platform_support_grants"

    platform_admin_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
