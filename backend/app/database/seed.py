from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.models.db_models import (
    AffectedLocation,
    EmergencyIncident,
    Inventory,
    Role,
    Supplier,
    SupplyRequest,
    User,
    Vehicle,
    Warehouse,
    WeatherObservation,
)
from app.security.auth import hash_password


ROLE_DEFINITIONS = [
    {
        "name": "super_admin",
        "display_name": "Super Administrator",
        "description": "Full platform access, manage users, monitor AI agents, manage incidents, view audit logs, configure integrations.",
        "permissions": ["*"],
    },
    {
        "name": "emergency_coordinator",
        "display_name": "Emergency Coordinator",
        "description": "Create incidents, review AI assessments, approve relief plans, coordinate operations, monitor deliveries.",
        "permissions": ["incidents:*", "agents:run", "approvals:decide", "deliveries:read", "requests:*", "analytics:read"],
    },
    {
        "name": "warehouse_manager",
        "display_name": "Warehouse Manager",
        "description": "Manage inventory, update stock, review supply requests, prepare dispatch orders.",
        "permissions": ["inventory:*", "warehouses:*", "suppliers:*", "requests:read", "deliveries:prepare"],
    },
    {
        "name": "logistics_operator",
        "display_name": "Logistics Operator",
        "description": "Manage vehicles, view delivery assignments, update delivery status, report road disruptions.",
        "permissions": ["vehicles:*", "deliveries:transit", "routes:report"],
    },
    {
        "name": "field_responder",
        "display_name": "Field Responder",
        "description": "Submit emergency reports, request essential supplies, report affected locations, confirm deliveries.",
        "permissions": ["incidents:create", "requests:create", "deliveries:confirm"],
    },
]


def seed_database(db: Session) -> None:
    """Idempotently seed roles, demo role users, operational warehouses, inventory, suppliers, vehicles, and initial incident."""
    role_map: dict[str, Role] = {}
    for rdef in ROLE_DEFINITIONS:
        role = db.query(Role).filter(Role.name == rdef["name"]).first()
        if not role:
            role = Role(**rdef)
            db.add(role)
            db.flush()
        role_map[rdef["name"]] = role

    demo_users = [
        ("admin@crisynq.org", "Dr. Elena Vance", "CrisynqAdmin!2026", "super_admin", "CRISYNQ Global Command"),
        ("coordinator@crisynq.org", "Marcus Chen", "CrisynqCoord!2026", "emergency_coordinator", "Regional EOC Alpha"),
        ("warehouse@crisynq.org", "Priya Nair", "CrisynqWare!2026", "warehouse_manager", "Central Relief Depot"),
        ("logistics@crisynq.org", "David Morales", "CrisynqLog!2026", "logistics_operator", "Rapid Transit Fleet"),
        ("responder@crisynq.org", "Aisha Rahman", "CrisynqField!2026", "field_responder", "Coastal Rescue Unit 4"),
    ]
    user_map: dict[str, User] = {}
    for email, full_name, pwd, role_name, org in demo_users:
        user = db.query(User).filter(User.email == email).first()
        if not user:
            user = User(
                email=email,
                full_name=full_name,
                password_hash=hash_password(pwd),
                role_id=role_map[role_name].id,
                organization=org,
                is_active=True,
            )
            db.add(user)
            db.flush()
        user_map[role_name] = user

    if db.query(Warehouse).filter(Warehouse.is_simulated.is_(False)).count() == 0:
        wh1 = Warehouse(
            name="Metro North Regional Hub",
            code="WH-NORTH-01",
            location_name="Chennai North Logistics Park",
            latitude=13.1480,
            longitude=80.2650,
            capacity_units=25000,
            manager_id=user_map["warehouse_manager"].id,
            status="operational",
            is_simulated=False,
        )
        wh2 = Warehouse(
            name="West Highland Relief Depot",
            code="WH-WEST-02",
            location_name="Sriperumbudur Industrial Hub",
            latitude=12.9675,
            longitude=79.9419,
            capacity_units=18000,
            manager_id=user_map["warehouse_manager"].id,
            status="operational",
            is_simulated=False,
        )
        wh3 = Warehouse(
            name="South Corridor Staging Base",
            code="WH-SOUTH-03",
            location_name="Chengalpattu Relief Base",
            latitude=12.6921,
            longitude=79.9756,
            capacity_units=15000,
            manager_id=user_map["warehouse_manager"].id,
            status="operational",
            is_simulated=False,
        )
        db.add_all([wh1, wh2, wh3])
        db.flush()

        inv_rows = [
            (wh1.id, "Purified Drinking Water (10L)", "drinking_water", 1800, "litres", 250),
            (wh1.id, "Emergency Meal Ration Pack", "food_packets", 1400, "packs", 200),
            (wh1.id, "Trauma & Medical Relief Kit", "medical_kits", 320, "kits", 60),
            (wh1.id, "Thermal Emergency Blanket", "blankets", 900, "units", 150),
            (wh1.id, "Field First-Aid Pouch", "first_aid", 420, "kits", 80),
            (wh1.id, "Rapid Hygiene & Sanitation Kit", "hygiene_kits", 650, "kits", 100),
            (wh2.id, "Purified Drinking Water (10L)", "drinking_water", 2400, "litres", 300),
            (wh2.id, "Emergency Meal Ration Pack", "food_packets", 2100, "packs", 250),
            (wh2.id, "Trauma & Medical Relief Kit", "medical_kits", 480, "kits", 75),
            (wh2.id, "Rapid Deploy Shelter Tarp", "shelter_materials", 340, "units", 50),
            (wh2.id, "Thermal Emergency Blanket", "blankets", 1200, "units", 200),
            (wh3.id, "Purified Drinking Water (10L)", "drinking_water", 950, "litres", 200),
            (wh3.id, "Emergency Meal Ration Pack", "food_packets", 820, "packs", 150),
            (wh3.id, "Trauma & Medical Relief Kit", "medical_kits", 190, "kits", 50),
            (wh3.id, "Thermal Emergency Blanket", "blankets", 45, "units", 100),
        ]
        for wid, name, cat, qty, unit, min_lvl in inv_rows:
            db.add(
                Inventory(
                    warehouse_id=wid,
                    item_name=name,
                    category=cat,
                    quantity=qty,
                    reserved_quantity=0,
                    unit=unit,
                    min_stock_level=min_lvl,
                    is_simulated=False,
                )
            )

        suppliers = [
            Supplier(
                name="AquaPure Emergency Hydration Ltd.",
                location_name="Ambattur Industrial Estate",
                latitude=13.1143,
                longitude=80.1548,
                contact_name="Ramesh Sundaram",
                contact_email="dispatch@aquapure-relief.example",
                contact_phone="+91-44-5550-1044",
                available_supplies=["drinking_water", "hygiene_kits"],
                capacity_per_day=5000,
                availability_status="available",
                is_simulated=False,
            ),
            Supplier(
                name="MedLine Critical Care Logistics",
                location_name="Guindy Pharma Zone",
                latitude=13.0067,
                longitude=80.2206,
                contact_name="Dr. Kavita Rao",
                contact_email="emergency@medline-care.example",
                contact_phone="+91-44-5550-2099",
                available_supplies=["medical_kits", "first_aid"],
                capacity_per_day=1200,
                availability_status="available",
                is_simulated=False,
            ),
            Supplier(
                name="NutriPack Rapid Rations Co.",
                location_name="Oragadam Logistics Corridor",
                latitude=12.8364,
                longitude=79.9482,
                contact_name="Vikram Sethi",
                contact_email="orders@nutripack.example",
                contact_phone="+91-44-5550-3310",
                available_supplies=["food_packets", "blankets", "shelter_materials"],
                capacity_per_day=4200,
                availability_status="available",
                is_simulated=False,
            ),
        ]
        db.add_all(suppliers)

        vehicles = [
            Vehicle(
                vehicle_code="CRQ-TRK-101",
                vehicle_type="Heavy Relief Truck (4x4)",
                capacity_units=1200,
                warehouse_id=wh1.id,
                current_location_name="Metro North Regional Hub",
                latitude=13.1480,
                longitude=80.2650,
                availability=True,
                status="idle",
                is_simulated=False,
                gps_is_simulated=True,
            ),
            Vehicle(
                vehicle_code="CRQ-TRK-102",
                vehicle_type="Medium Cargo Carrier",
                capacity_units=850,
                warehouse_id=wh2.id,
                current_location_name="West Highland Relief Depot",
                latitude=12.9675,
                longitude=79.9419,
                availability=True,
                status="idle",
                is_simulated=False,
                gps_is_simulated=True,
            ),
            Vehicle(
                vehicle_code="CRQ-AMB-204",
                vehicle_type="Medical Rapid Response Van",
                capacity_units=450,
                warehouse_id=wh2.id,
                current_location_name="West Highland Relief Depot",
                latitude=12.9685,
                longitude=79.9445,
                availability=True,
                status="idle",
                is_simulated=False,
                gps_is_simulated=True,
            ),
            Vehicle(
                vehicle_code="CRQ-TRK-305",
                vehicle_type="All-Terrain Flood Support Truck",
                capacity_units=1000,
                warehouse_id=wh3.id,
                current_location_name="South Corridor Staging Base",
                latitude=12.6921,
                longitude=79.9756,
                availability=True,
                status="idle",
                is_simulated=False,
                gps_is_simulated=True,
            ),
        ]
        db.add_all(vehicles)
        db.flush()

        # One baseline operational incident for initial dashboard inspection
        inc = EmergencyIncident(
            title="Adyar Basin Monsoon Surge Alert",
            disaster_type="flood",
            location_name="Adyar & Saidapet River Basin",
            latitude=13.0012,
            longitude=80.2565,
            description="Rising river embankment levels following sustained 92mm rainfall. Low-lying shelters require drinking water, meal packets, and trauma first-aid kits.",
            affected_population=4200,
            severity="high",
            status="reported",
            infrastructure_damage="Substation B2 offline; low-bridge underpass waterlogged",
            reported_road_disruptions=[
                {
                    "road": "Maraimalai Adigal Bridge Approach",
                    "status": "waterlogged_restricted",
                    "confidence": "reported_by_field_unit",
                }
            ],
            required_supplies=["drinking_water", "food_packets", "medical_kits"],
            incident_time=datetime.now(timezone.utc),
            reported_by=user_map["field_responder"].id,
            is_simulated=False,
        )
        db.add(inc)
        db.flush()

        db.add(
            AffectedLocation(
                incident_id=inc.id,
                name="Saidapet East Shelter Zone",
                latitude=13.0213,
                longitude=80.2231,
                affected_population=2400,
                severity="high",
                hazard_classification="reported_hazard",
                access_notes="Eastern service lane passable for high-clearance vehicles only",
                is_simulated=False,
            )
        )
        db.add(
            SupplyRequest(
                incident_id=inc.id,
                location_name="Saidapet East Shelter Zone",
                latitude=13.0213,
                longitude=80.2231,
                supply_category="drinking_water",
                required_quantity=600,
                urgency="high",
                people_affected=2400,
                priority_score=84.0,
                priority_rationale="High urgency flood shelter water demand for 2,400 residents",
                status="pending",
                requested_by=user_map["field_responder"].id,
                is_simulated=False,
            )
        )
        db.add(
            SupplyRequest(
                incident_id=inc.id,
                location_name="Adyar Coastal Relief Camp",
                latitude=13.0012,
                longitude=80.2565,
                supply_category="food_packets",
                required_quantity=500,
                urgency="high",
                people_affected=1800,
                priority_score=78.0,
                priority_rationale="Displaced families awaiting evening meal rations",
                status="pending",
                requested_by=user_map["field_responder"].id,
                is_simulated=False,
            )
        )
        db.add(
            WeatherObservation(
                incident_id=inc.id,
                location_name="Adyar & Saidapet River Basin",
                latitude=13.0012,
                longitude=80.2565,
                temperature_c=27.4,
                rainfall_mm=68.5,
                wind_speed_kmh=41.2,
                condition="Heavy Monsoon Rain",
                warnings=["Urban Flood Advisory", "Low-lying Road Waterlogging Risk"],
                forecast_summary=[
                    {"horizon": "+3h", "rainfall_mm": 24.0, "wind_kmh": 38.0},
                    {"horizon": "+6h", "rainfall_mm": 18.5, "wind_kmh": 32.0},
                ],
                risk_level="high",
                data_source="Demonstration Weather Adapter (Baseline)",
                is_simulated=True,
            )
        )
    db.commit()
