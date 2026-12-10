-- ==============================================================================
-- CRISYNQ: Complete PostgreSQL & Supabase Schema (19 Core Tables + RLS)
-- ==============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. roles
CREATE TABLE IF NOT EXISTS roles (
    id SERIAL PRIMARY KEY,
    name VARCHAR(50) UNIQUE NOT NULL CHECK (
        name IN ('super_admin', 'emergency_coordinator', 'warehouse_manager', 'logistics_operator', 'field_responder')
    ),
    display_name VARCHAR(100) NOT NULL,
    description TEXT NOT NULL,
    permissions JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. users
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) UNIQUE NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE RESTRICT,
    organization VARCHAR(150) DEFAULT 'CRISYNQ Command',
    phone VARCHAR(40),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    reset_token VARCHAR(255),
    reset_token_expires_at TIMESTAMPTZ,
    last_login_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. emergency_incidents
CREATE TABLE IF NOT EXISTS emergency_incidents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title VARCHAR(200) NOT NULL,
    disaster_type VARCHAR(50) NOT NULL CHECK (
        disaster_type IN ('flood', 'earthquake', 'cyclone', 'landslide', 'fire', 'supply_chain_disruption')
    ),
    location_name VARCHAR(200) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude DOUBLE PRECISION NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    description TEXT NOT NULL,
    affected_population INTEGER NOT NULL DEFAULT 0 CHECK (affected_population >= 0),
    severity VARCHAR(20) NOT NULL CHECK (severity IN ('low', 'moderate', 'high', 'critical')),
    status VARCHAR(30) NOT NULL DEFAULT 'reported' CHECK (
        status IN ('reported', 'analysing', 'planned', 'responding', 'resolved', 'closed')
    ),
    infrastructure_damage TEXT DEFAULT '',
    reported_road_disruptions JSONB NOT NULL DEFAULT '[]'::jsonb,
    required_supplies JSONB NOT NULL DEFAULT '[]'::jsonb,
    incident_time TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reported_by UUID REFERENCES users(id) ON DELETE SET NULL,
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    simulation_session_id VARCHAR(100),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. affected_locations
CREATE TABLE IF NOT EXISTS affected_locations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    incident_id UUID NOT NULL REFERENCES emergency_incidents(id) ON DELETE CASCADE,
    name VARCHAR(200) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude DOUBLE PRECISION NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    affected_population INTEGER NOT NULL DEFAULT 0 CHECK (affected_population >= 0),
    severity VARCHAR(20) NOT NULL CHECK (severity IN ('low', 'moderate', 'high', 'critical')),
    hazard_classification VARCHAR(30) NOT NULL DEFAULT 'reported_hazard' CHECK (
        hazard_classification IN ('confirmed_hazard', 'reported_hazard', 'estimated_risk')
    ),
    access_notes TEXT DEFAULT '',
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. weather_observations
CREATE TABLE IF NOT EXISTS weather_observations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    incident_id UUID REFERENCES emergency_incidents(id) ON DELETE SET NULL,
    location_name VARCHAR(200) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    temperature_c DOUBLE PRECISION NOT NULL,
    rainfall_mm DOUBLE PRECISION NOT NULL DEFAULT 0 CHECK (rainfall_mm >= 0),
    wind_speed_kmh DOUBLE PRECISION NOT NULL DEFAULT 0 CHECK (wind_speed_kmh >= 0),
    condition VARCHAR(120) NOT NULL,
    warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    forecast_summary JSONB NOT NULL DEFAULT '[]'::jsonb,
    risk_level VARCHAR(20) NOT NULL CHECK (risk_level IN ('low', 'moderate', 'high', 'severe')),
    data_source VARCHAR(120) NOT NULL,
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    observed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. warehouses
CREATE TABLE IF NOT EXISTS warehouses (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(180) NOT NULL,
    code VARCHAR(40) UNIQUE NOT NULL,
    location_name VARCHAR(200) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude DOUBLE PRECISION NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    capacity_units INTEGER NOT NULL DEFAULT 10000 CHECK (capacity_units > 0),
    manager_id UUID REFERENCES users(id) ON DELETE SET NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'operational' CHECK (
        status IN ('operational', 'limited', 'offline')
    ),
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. inventory
CREATE TABLE IF NOT EXISTS inventory (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    warehouse_id UUID NOT NULL REFERENCES warehouses(id) ON DELETE CASCADE,
    item_name VARCHAR(150) NOT NULL,
    category VARCHAR(60) NOT NULL CHECK (
        category IN ('drinking_water', 'food_packets', 'medical_kits', 'first_aid', 'blankets', 'shelter_materials', 'hygiene_kits')
    ),
    quantity INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    reserved_quantity INTEGER NOT NULL DEFAULT 0 CHECK (reserved_quantity >= 0),
    unit VARCHAR(40) NOT NULL DEFAULT 'units',
    min_stock_level INTEGER NOT NULL DEFAULT 50 CHECK (min_stock_level >= 0),
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    last_updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (warehouse_id, category, item_name)
);

-- 8. suppliers
CREATE TABLE IF NOT EXISTS suppliers (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(180) NOT NULL,
    location_name VARCHAR(200) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    contact_name VARCHAR(120) NOT NULL,
    contact_email VARCHAR(200) NOT NULL,
    contact_phone VARCHAR(50) NOT NULL,
    available_supplies JSONB NOT NULL DEFAULT '[]'::jsonb,
    capacity_per_day INTEGER NOT NULL DEFAULT 1000 CHECK (capacity_per_day >= 0),
    availability_status VARCHAR(30) NOT NULL DEFAULT 'available' CHECK (
        availability_status IN ('available', 'constrained', 'unavailable')
    ),
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 9. vehicles
CREATE TABLE IF NOT EXISTS vehicles (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    vehicle_code VARCHAR(50) UNIQUE NOT NULL,
    vehicle_type VARCHAR(60) NOT NULL,
    capacity_units INTEGER NOT NULL CHECK (capacity_units > 0),
    warehouse_id UUID REFERENCES warehouses(id) ON DELETE SET NULL,
    current_location_name VARCHAR(200) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    availability BOOLEAN NOT NULL DEFAULT TRUE,
    status VARCHAR(30) NOT NULL DEFAULT 'idle' CHECK (
        status IN ('idle', 'assigned', 'in_transit', 'maintenance', 'delayed')
    ),
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    gps_is_simulated BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 10. supply_requests
CREATE TABLE IF NOT EXISTS supply_requests (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    incident_id UUID NOT NULL REFERENCES emergency_incidents(id) ON DELETE CASCADE,
    location_name VARCHAR(200) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    supply_category VARCHAR(60) NOT NULL,
    required_quantity INTEGER NOT NULL CHECK (required_quantity > 0),
    allocated_quantity INTEGER NOT NULL DEFAULT 0 CHECK (allocated_quantity >= 0),
    urgency VARCHAR(20) NOT NULL CHECK (urgency IN ('low', 'medium', 'high', 'critical')),
    people_affected INTEGER NOT NULL DEFAULT 0 CHECK (people_affected >= 0),
    priority_score DOUBLE PRECISION NOT NULL DEFAULT 0,
    priority_rationale TEXT DEFAULT '',
    status VARCHAR(30) NOT NULL DEFAULT 'pending' CHECK (
        status IN ('pending', 'prioritised', 'partially_allocated', 'allocated', 'fulfilled', 'unfulfilled', 'cancelled')
    ),
    requested_by UUID REFERENCES users(id) ON DELETE SET NULL,
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    submitted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 11. agent_runs
CREATE TABLE IF NOT EXISTS agent_runs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workflow_run_id UUID NOT NULL,
    incident_id UUID REFERENCES emergency_incidents(id) ON DELETE CASCADE,
    agent_name VARCHAR(80) NOT NULL,
    status VARCHAR(30) NOT NULL CHECK (status IN ('pending', 'running', 'completed', 'failed', 'retrying')),
    current_task VARCHAR(255) NOT NULL,
    execution_mode VARCHAR(40) NOT NULL DEFAULT 'deterministic',
    execution_time_ms INTEGER NOT NULL DEFAULT 0 CHECK (execution_time_ms >= 0),
    input_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    output_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
    confidence DOUBLE PRECISION NOT NULL DEFAULT 0 CHECK (confidence BETWEEN 0 AND 1),
    error_message TEXT,
    connected_agents JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

-- 12. agent_messages
CREATE TABLE IF NOT EXISTS agent_messages (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workflow_run_id UUID NOT NULL,
    incident_id UUID REFERENCES emergency_incidents(id) ON DELETE CASCADE,
    sender_agent VARCHAR(80) NOT NULL,
    recipient_agent VARCHAR(80) NOT NULL,
    message_type VARCHAR(50) NOT NULL,
    summary TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 13. route_options
CREATE TABLE IF NOT EXISTS route_options (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    incident_id UUID NOT NULL REFERENCES emergency_incidents(id) ON DELETE CASCADE,
    origin_warehouse_id UUID REFERENCES warehouses(id) ON DELETE SET NULL,
    destination_name VARCHAR(200) NOT NULL,
    route_label VARCHAR(120) NOT NULL,
    distance_km DOUBLE PRECISION NOT NULL CHECK (distance_km >= 0),
    estimated_duration_min DOUBLE PRECISION NOT NULL CHECK (estimated_duration_min >= 0),
    geometry_geojson JSONB NOT NULL DEFAULT '{}'::jsonb,
    reported_restrictions JSONB NOT NULL DEFAULT '[]'::jsonb,
    safety_status VARCHAR(80) NOT NULL DEFAULT 'UNVERIFIED_REQUIRES_FIELD_CHECK',
    uncertainty_notes TEXT NOT NULL DEFAULT '',
    data_source VARCHAR(100) NOT NULL,
    data_freshness TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    is_recommended BOOLEAN NOT NULL DEFAULT FALSE,
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 14. resource_allocations
CREATE TABLE IF NOT EXISTS resource_allocations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workflow_run_id UUID NOT NULL,
    incident_id UUID NOT NULL REFERENCES emergency_incidents(id) ON DELETE CASCADE,
    supply_request_id UUID NOT NULL REFERENCES supply_requests(id) ON DELETE CASCADE,
    warehouse_id UUID NOT NULL REFERENCES warehouses(id) ON DELETE RESTRICT,
    inventory_id UUID NOT NULL REFERENCES inventory(id) ON DELETE RESTRICT,
    vehicle_id UUID REFERENCES vehicles(id) ON DELETE SET NULL,
    requested_quantity INTEGER NOT NULL CHECK (requested_quantity > 0),
    allocated_quantity INTEGER NOT NULL CHECK (allocated_quantity >= 0),
    unfulfilled_quantity INTEGER NOT NULL DEFAULT 0 CHECK (unfulfilled_quantity >= 0),
    explanation TEXT NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'proposed' CHECK (
        status IN ('proposed', 'reserved', 'released', 'cancelled')
    ),
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 15. delivery_orders
CREATE TABLE IF NOT EXISTS delivery_orders (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    order_code VARCHAR(50) UNIQUE NOT NULL,
    incident_id UUID NOT NULL REFERENCES emergency_incidents(id) ON DELETE CASCADE,
    warehouse_id UUID NOT NULL REFERENCES warehouses(id) ON DELETE RESTRICT,
    destination_name VARCHAR(200) NOT NULL,
    destination_lat DOUBLE PRECISION NOT NULL,
    destination_lng DOUBLE PRECISION NOT NULL,
    vehicle_id UUID REFERENCES vehicles(id) ON DELETE SET NULL,
    route_option_id UUID REFERENCES route_options(id) ON DELETE SET NULL,
    supplies JSONB NOT NULL DEFAULT '[]'::jsonb,
    estimated_distance_km DOUBLE PRECISION NOT NULL DEFAULT 0,
    estimated_duration_min DOUBLE PRECISION NOT NULL DEFAULT 0,
    approval_status VARCHAR(30) NOT NULL DEFAULT 'pending_approval' CHECK (
        approval_status IN ('pending_approval', 'approved', 'rejected')
    ),
    delivery_status VARCHAR(30) NOT NULL DEFAULT 'pending_approval' CHECK (
        delivery_status IN ('pending_approval', 'approved', 'preparing', 'dispatched', 'in_transit', 'delivered', 'delayed', 'cancelled')
    ),
    idempotency_key VARCHAR(120) UNIQUE,
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 16. delivery_tracking
CREATE TABLE IF NOT EXISTS delivery_tracking (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    delivery_order_id UUID NOT NULL REFERENCES delivery_orders(id) ON DELETE CASCADE,
    vehicle_id UUID REFERENCES vehicles(id) ON DELETE SET NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    progress_percent DOUBLE PRECISION NOT NULL DEFAULT 0 CHECK (progress_percent BETWEEN 0 AND 100),
    status_note VARCHAR(255) NOT NULL,
    is_simulated_gps BOOLEAN NOT NULL DEFAULT TRUE,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 17. approval_requests
CREATE TABLE IF NOT EXISTS approval_requests (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workflow_run_id UUID,
    incident_id UUID NOT NULL REFERENCES emergency_incidents(id) ON DELETE CASCADE,
    delivery_order_id UUID REFERENCES delivery_orders(id) ON DELETE CASCADE,
    action_type VARCHAR(60) NOT NULL CHECK (
        action_type IN ('vehicle_dispatch', 'supplier_order', 'inventory_commitment', 'delivery_change', 'operation_cancellation')
    ),
    title VARCHAR(200) NOT NULL,
    summary TEXT NOT NULL,
    ai_recommendation JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(30) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    approver_id UUID REFERENCES users(id) ON DELETE SET NULL,
    decision_comments TEXT DEFAULT '',
    decided_at TIMESTAMPTZ,
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 18. notifications
CREATE TABLE IF NOT EXISTS notifications (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    target_role VARCHAR(50),
    category VARCHAR(50) NOT NULL CHECK (
        category IN ('new_emergency', 'critical_request', 'weather_warning', 'inventory_shortage', 'route_update', 'pending_approval', 'delivery_delay', 'delivery_completed')
    ),
    severity VARCHAR(20) NOT NULL DEFAULT 'info' CHECK (severity IN ('info', 'warning', 'critical')),
    title VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    related_entity_type VARCHAR(50),
    related_entity_id VARCHAR(100),
    email_dispatched BOOLEAN NOT NULL DEFAULT FALSE,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 19. audit_logs
CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    actor_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    actor_role VARCHAR(50) NOT NULL DEFAULT 'system',
    action VARCHAR(100) NOT NULL,
    entity_type VARCHAR(60) NOT NULL,
    entity_id VARCHAR(100) NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address VARCHAR(64),
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes for query performance
CREATE INDEX IF NOT EXISTS idx_incidents_status_sim ON emergency_incidents(status, is_simulated);
CREATE INDEX IF NOT EXISTS idx_inventory_wh_cat ON inventory(warehouse_id, category);
CREATE INDEX IF NOT EXISTS idx_requests_incident_prio ON supply_requests(incident_id, priority_score DESC);
CREATE INDEX IF NOT EXISTS idx_agent_runs_workflow ON agent_runs(workflow_run_id, started_at);
CREATE INDEX IF NOT EXISTS idx_agent_msgs_workflow ON agent_messages(workflow_run_id, created_at);
CREATE INDEX IF NOT EXISTS idx_deliveries_status ON delivery_orders(delivery_status, approval_status);
CREATE INDEX IF NOT EXISTS idx_approvals_status ON approval_requests(status, created_at);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at DESC);

-- Enable Row Level Security (Supabase / PostgreSQL)
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE emergency_incidents ENABLE ROW LEVEL SECURITY;
ALTER TABLE inventory ENABLE ROW LEVEL SECURITY;
ALTER TABLE delivery_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE approval_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

-- Example RLS Policies (authenticated Supabase sessions; backend service role bypasses RLS)
CREATE POLICY users_self_select ON users FOR SELECT USING (auth.uid() = id);
CREATE POLICY incidents_auth_read ON emergency_incidents FOR SELECT USING (auth.role() = 'authenticated');
CREATE POLICY inventory_auth_read ON inventory FOR SELECT USING (auth.role() = 'authenticated');
CREATE POLICY deliveries_auth_read ON delivery_orders FOR SELECT USING (auth.role() = 'authenticated');
CREATE POLICY approvals_auth_read ON approval_requests FOR SELECT USING (auth.role() = 'authenticated');
CREATE POLICY notifications_auth_read ON notifications FOR SELECT USING (auth.role() = 'authenticated');
