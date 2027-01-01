from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class TransportTripMode(StrEnum):
    TWO_WAY = "two_way"
    MORNING_ONLY = "morning_only"
    EVENING_ONLY = "evening_only"


class TransportRoute(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """School bus / van route with Kenyan transport zone pricing and driver details."""

    __tablename__ = "transport_routes"
    __table_args__ = (UniqueConstraint("school_id", "code", name="uq_transport_routes_code"),)

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str] = mapped_column(String(24), nullable=False)
    zone_label: Mapped[str | None] = mapped_column(String(60), nullable=True)
    vehicle_reg: Mapped[str | None] = mapped_column(String(32), nullable=True)
    driver_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    driver_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    attendant_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=33)
    termly_fee_two_way: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    termly_fee_one_way: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    departure_time: Mapped[str | None] = mapped_column(String(16), nullable=True)
    return_time: Mapped[str | None] = mapped_column(String(16), nullable=True)
    color_hex: Mapped[str] = mapped_column(String(16), nullable=False, default="#EA580C")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    stops: Mapped[list["TransportStop"]] = relationship(
        back_populates="route",
        cascade="all, delete-orphan",
        order_by="TransportStop.stop_order.asc()",
    )


class TransportStop(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Geo-located pick-up / drop-off point along a school transport route."""

    __tablename__ = "transport_stops"

    route_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("transport_routes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    landmark: Mapped[str | None] = mapped_column(String(160), nullable=True)
    stop_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    pickup_time: Mapped[str | None] = mapped_column(String(16), nullable=True)
    dropoff_time: Mapped[str | None] = mapped_column(String(16), nullable=True)
    zone_fee_override: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)

    route: Mapped[TransportRoute] = relationship(back_populates="stops")


class StudentTransportAssignment(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Links a learner to a route & drop-off point for an academic year (feeds Bursar billing)."""

    __tablename__ = "student_transport_assignments"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "student_id",
            "academic_year_id",
            name="uq_student_transport_year",
        ),
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    route_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("transport_routes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    stop_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("transport_stops.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    trip_mode: Mapped[str] = mapped_column(
        String(20), nullable=False, default=TransportTripMode.TWO_WAY.value
    )
    agreed_termly_fee: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    pickup_notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
