from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator


# --- Auth & Users ---
RoleName = Literal[
    "super_admin",
    "emergency_coordinator",
    "warehouse_manager",
    "logistics_operator",
    "field_responder",
]


def _validate_password_strength(value: str) -> str:
    if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
        raise ValueError("Password must contain at least one letter and one digit.")
    return value


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=150)
    password: str = Field(..., min_length=8, max_length=128)
    role_name: RoleName = "field_responder"
    organization: str = Field(default="CRISYNQ Field Unit", max_length=150)
    phone: Optional[str] = Field(default=None, max_length=40)

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return _validate_password_strength(value)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    reset_token: str = Field(..., min_length=6, max_length=255)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_new_password(cls, value: str) -> str:
        return _validate_password_strength(value)


class UserRoleUpdate(BaseModel):
    role_name: RoleName
    is_active: bool = True


# --- Incidents ---
DisasterType = Literal["flood", "earthquake", "cyclone", "landslide", "fire", "supply_chain_disruption"]
SeverityLevel = Literal["low", "moderate", "high", "critical"]
IncidentStatus = Literal["reported", "analysing", "planned", "responding", "resolved", "closed"]


class IncidentCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    disaster_type: DisasterType
    location_name: str = Field(..., min_length=2, max_length=200)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    description: str = Field(..., min_length=10, max_length=4000)
    affected_population: int = Field(default=0, ge=0, le=10_000_000)
    severity: SeverityLevel = "high"
    infrastructure_damage: str = Field(default="", max_length=2000)
    reported_road_disruptions: List[Dict[str, Any]] = Field(default_factory=list)
    required_supplies: List[str] = Field(default_factory=list)
    incident_time: Optional[datetime] = None


class IncidentUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=200)
    severity: Optional[SeverityLevel] = None
    status: Optional[IncidentStatus] = None
    affected_population: Optional[int] = Field(default=None, ge=0, le=10_000_000)
    infrastructure_damage: Optional[str] = Field(default=None, max_length=2000)
    reported_road_disruptions: Optional[List[Dict[str, Any]]] = None
    required_supplies: Optional[List[str]] = None


# --- Warehouses & Inventory ---
SupplyCategory = Literal[
    "drinking_water",
    "food_packets",
    "medical_kits",
    "first_aid",
    "blankets",
    "shelter_materials",
    "hygiene_kits",
]


class InventoryCreate(BaseModel):
    warehouse_id: str
    item_name: str = Field(..., min_length=2, max_length=150)
    category: SupplyCategory
    quantity: int = Field(..., ge=0, le=1_000_000)
    unit: str = Field(default="units", min_length=1, max_length=40)
    min_stock_level: int = Field(default=50, ge=0, le=500_000)


class InventoryAdjust(BaseModel):
    delta_quantity: int = Field(..., ge=-500_000, le=500_000)
    reason: str = Field(default="Manual inventory adjustment", max_length=300)


# --- Suppliers ---
class SupplierCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    location_name: str = Field(..., min_length=2, max_length=200)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    contact_name: str = Field(..., min_length=2, max_length=120)
    contact_email: EmailStr
    contact_phone: str = Field(..., min_length=5, max_length=50)
    available_supplies: List[SupplyCategory] = Field(default_factory=list)
    capacity_per_day: int = Field(default=1000, ge=0, le=1_000_000)


# --- Vehicles ---
class VehicleCreate(BaseModel):
    vehicle_code: str = Field(..., min_length=3, max_length=50)
    vehicle_type: str = Field(..., min_length=2, max_length=60)
    capacity_units: int = Field(..., gt=0, le=100_000)
    warehouse_id: Optional[str] = None
    current_location_name: str = Field(..., min_length=2, max_length=200)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class VehicleLocationUpdate(BaseModel):
    current_location_name: str = Field(..., min_length=2, max_length=200)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    status: Optional[Literal["idle", "assigned", "in_transit", "maintenance", "delayed"]] = None


# --- Supply Requests ---
class SupplyRequestCreate(BaseModel):
    incident_id: str
    location_name: str = Field(..., min_length=2, max_length=200)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    supply_category: SupplyCategory
    required_quantity: int = Field(..., gt=0, le=500_000)
    urgency: Literal["low", "medium", "high", "critical"] = "high"
    people_affected: int = Field(default=100, ge=0, le=5_000_000)


# --- Deliveries & Approvals ---
class DeliveryStatusUpdate(BaseModel):
    delivery_status: Literal[
        "preparing",
        "dispatched",
        "in_transit",
        "delivered",
        "delayed",
        "cancelled",
    ]
    status_note: str = Field(default="Status updated by operator", max_length=255)
    progress_percent: Optional[float] = Field(default=None, ge=0, le=100)


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    comments: str = Field(default="", max_length=1000)


class WeatherFetchRequest(BaseModel):
    location_name: str = Field(..., min_length=2, max_length=200)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    incident_id: Optional[str] = None
    force_simulated: bool = False
