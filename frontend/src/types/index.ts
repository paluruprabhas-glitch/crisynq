export type RoleName =
  | "super_admin"
  | "emergency_coordinator"
  | "warehouse_manager"
  | "logistics_operator"
  | "field_responder";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: RoleName;
  role_display_name: string;
  organization: string;
  phone?: string | null;
  is_active: boolean;
  created_at?: string;
}

export interface AffectedLocation {
  id: string;
  name: string;
  latitude: number;
  longitude: number;
  affected_population: number;
  severity: "low" | "moderate" | "high" | "critical";
  hazard_classification: "confirmed_hazard" | "reported_hazard" | "estimated_risk";
  access_notes: string;
}

export interface EmergencyIncident {
  id: string;
  title: string;
  disaster_type: "flood" | "earthquake" | "cyclone" | "landslide" | "fire" | "supply_chain_disruption";
  location_name: string;
  latitude: number;
  longitude: number;
  description: string;
  affected_population: number;
  severity: "low" | "moderate" | "high" | "critical";
  status: string;
  infrastructure_damage: string;
  reported_road_disruptions: Array<Record<string, unknown>>;
  required_supplies: string[];
  incident_time: string;
  is_simulated: boolean;
  affected_locations: AffectedLocation[];
}

export interface Warehouse {
  id: string;
  name: string;
  code: string;
  location_name: string;
  latitude: number;
  longitude: number;
  capacity_units: number;
  status: string;
  is_simulated: boolean;
}

export interface InventoryItem {
  id: string;
  warehouse_id: string;
  warehouse_name: string;
  item_name: string;
  category: string;
  quantity: number;
  reserved_quantity: number;
  available_quantity: number;
  unit: string;
  min_stock_level: number;
  low_stock: boolean;
  is_simulated: boolean;
  last_updated_at?: string;
}

export interface Supplier {
  id: string;
  name: string;
  location_name: string;
  latitude: number;
  longitude: number;
  contact_name: string;
  contact_email: string;
  contact_phone: string;
  available_supplies: string[];
  capacity_per_day: number;
  availability_status: string;
  is_simulated: boolean;
}

export interface Vehicle {
  id: string;
  vehicle_code: string;
  vehicle_type: string;
  capacity_units: number;
  warehouse_id?: string | null;
  current_location_name: string;
  latitude: number;
  longitude: number;
  availability: boolean;
  status: string;
  is_simulated: boolean;
  gps_is_simulated: boolean;
}

export interface SupplyRequest {
  id: string;
  incident_id: string;
  location_name: string;
  latitude: number;
  longitude: number;
  supply_category: string;
  required_quantity: number;
  allocated_quantity: number;
  urgency: "low" | "medium" | "high" | "critical";
  people_affected: number;
  priority_score: number;
  priority_rationale: string;
  status: string;
  is_simulated: boolean;
  submitted_at?: string;
}

export interface WeatherObservation {
  id: string;
  incident_id?: string | null;
  location_name: string;
  latitude: number;
  longitude: number;
  temperature_c: number;
  rainfall_mm: number;
  wind_speed_kmh: number;
  condition: string;
  warnings: string[];
  forecast_summary: Array<{ horizon: string; rainfall_mm: number; wind_kmh: number }>;
  risk_level: "low" | "moderate" | "high" | "severe";
  data_source: string;
  is_simulated: boolean;
  observed_at: string;
}

export interface RouteOption {
  id: string;
  incident_id: string;
  origin_warehouse_id?: string | null;
  destination_name: string;
  route_label: string;
  distance_km: number;
  estimated_duration_min: number;
  geometry_geojson: { type?: string; coordinates?: number[][] };
  reported_restrictions: string[];
  safety_status: string;
  uncertainty_notes: string;
  data_source: string;
  data_freshness: string;
  is_recommended: boolean;
  is_simulated: boolean;
}

export interface AgentRun {
  id: string;
  workflow_run_id: string;
  incident_id?: string | null;
  agent_name: string;
  status: string;
  current_task: string;
  execution_mode: string;
  execution_time_ms: number;
  input_payload: Record<string, unknown>;
  output_payload: Record<string, unknown>;
  evidence: string[];
  confidence: number;
  error_message?: string | null;
  connected_agents: string[];
  is_simulated: boolean;
  started_at: string;
  completed_at?: string | null;
}

export interface AgentMessage {
  id: string;
  workflow_run_id: string;
  incident_id?: string | null;
  sender_agent: string;
  recipient_agent: string;
  message_type: string;
  summary: string;
  payload: Record<string, unknown>;
  is_simulated: boolean;
  created_at: string;
}

export interface ApprovalRequest {
  id: string;
  workflow_run_id?: string | null;
  incident_id: string;
  delivery_order_id?: string | null;
  action_type: string;
  title: string;
  summary: string;
  ai_recommendation: Record<string, unknown>;
  status: "pending" | "approved" | "rejected";
  approver_id?: string | null;
  decision_comments: string;
  decided_at?: string | null;
  is_simulated: boolean;
  created_at: string;
}

export interface DeliveryOrder {
  id: string;
  order_code: string;
  incident_id: string;
  warehouse_id: string;
  warehouse_name: string;
  destination_name: string;
  destination_lat: number;
  destination_lng: number;
  vehicle_id?: string | null;
  vehicle_code: string;
  route_option_id?: string | null;
  supplies: Array<{
    supply_request_id: string;
    inventory_id: string;
    category: string;
    item_name: string;
    quantity: number;
  }>;
  estimated_distance_km: number;
  estimated_duration_min: number;
  approval_status: "pending_approval" | "approved" | "rejected";
  delivery_status: string;
  is_simulated: boolean;
  created_at: string;
  latest_tracking?: {
    progress_percent: number;
    status_note: string;
    latitude: number;
    longitude: number;
    is_simulated_gps: boolean;
  } | null;
}

export interface NotificationItem {
  id: string;
  category: string;
  severity: "info" | "warning" | "critical";
  title: string;
  message: string;
  is_read: boolean;
  is_simulated: boolean;
  created_at: string;
}
