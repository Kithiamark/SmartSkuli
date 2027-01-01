from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.transport.models import TransportTripMode


class TransportStopCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    landmark: str | None = Field(default=None, max_length=160)
    stop_order: int = Field(default=1, ge=1, le=200)
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    pickup_time: str | None = Field(default=None, max_length=16)
    dropoff_time: str | None = Field(default=None, max_length=16)
    zone_fee_override: float | None = Field(default=None, ge=0)


class TransportStopOut(BaseModel):
    id: UUID
    route_id: UUID
    name: str
    landmark: str | None = None
    stop_order: int
    latitude: float
    longitude: float
    pickup_time: str | None = None
    dropoff_time: str | None = None
    zone_fee_override: float | None = None
    assigned_students_count: int = 0


class TransportRouteCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=1, max_length=24)
    zone_label: str | None = Field(default=None, max_length=60)
    vehicle_reg: str | None = Field(default=None, max_length=32)
    driver_name: str | None = Field(default=None, max_length=120)
    driver_phone: str | None = Field(default=None, max_length=32)
    attendant_name: str | None = Field(default=None, max_length=120)
    capacity: int = Field(default=33, ge=1, le=120)
    termly_fee_two_way: float = Field(default=0.0, ge=0)
    termly_fee_one_way: float = Field(default=0.0, ge=0)
    departure_time: str | None = Field(default=None, max_length=16)
    return_time: str | None = Field(default=None, max_length=16)
    color_hex: str = Field(default="#EA580C", max_length=16)
    notes: str | None = Field(default=None, max_length=1000)


class TransportRouteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    zone_label: str | None = Field(default=None, max_length=60)
    vehicle_reg: str | None = Field(default=None, max_length=32)
    driver_name: str | None = Field(default=None, max_length=120)
    driver_phone: str | None = Field(default=None, max_length=32)
    attendant_name: str | None = Field(default=None, max_length=120)
    capacity: int | None = Field(default=None, ge=1, le=120)
    termly_fee_two_way: float | None = Field(default=None, ge=0)
    termly_fee_one_way: float | None = Field(default=None, ge=0)
    departure_time: str | None = Field(default=None, max_length=16)
    return_time: str | None = Field(default=None, max_length=16)
    color_hex: str | None = Field(default=None, max_length=16)
    is_active: bool | None = None
    notes: str | None = Field(default=None, max_length=1000)


class TransportRouteOut(BaseModel):
    id: UUID
    name: str
    code: str
    zone_label: str | None = None
    vehicle_reg: str | None = None
    driver_name: str | None = None
    driver_phone: str | None = None
    attendant_name: str | None = None
    capacity: int
    termly_fee_two_way: float
    termly_fee_one_way: float
    departure_time: str | None = None
    return_time: str | None = None
    color_hex: str
    is_active: bool
    notes: str | None = None
    assigned_students_count: int = 0
    stops: list[TransportStopOut] = Field(default_factory=list)


class StudentTransportUpsert(BaseModel):
    student_id: UUID
    academic_year_id: UUID | None = None
    route_id: UUID
    stop_id: UUID | None = None
    trip_mode: TransportTripMode = TransportTripMode.TWO_WAY
    custom_termly_fee: float | None = Field(default=None, ge=0)
    pickup_notes: str | None = Field(default=None, max_length=255)


class StudentTransportOut(BaseModel):
    id: UUID
    student_id: UUID
    student_name: str
    admission_number: str
    academic_year_id: UUID
    academic_year_name: str
    route_id: UUID
    route_name: str
    route_code: str
    vehicle_reg: str | None = None
    driver_name: str | None = None
    driver_phone: str | None = None
    stop_id: UUID | None = None
    stop_name: str | None = None
    stop_landmark: str | None = None
    stop_latitude: float | None = None
    stop_longitude: float | None = None
    pickup_time: str | None = None
    dropoff_time: str | None = None
    trip_mode: TransportTripMode
    agreed_termly_fee: float
    pickup_notes: str | None = None
    is_active: bool
