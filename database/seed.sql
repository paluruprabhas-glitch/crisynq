-- ==============================================================================
-- CRISYNQ: Reference Seed Data (Roles, Demo Accounts, Warehouses, Inventory, Fleet)
-- Note: Operational seed data represents realistic regional relief infrastructure.
-- Simulation datasets are kept strictly separated with is_simulated = TRUE.
-- ==============================================================================

INSERT INTO roles (name, display_name, description, permissions) VALUES
('super_admin', 'Super Administrator', 'Full platform access, user management, AI monitoring, audit logs, integrations', '["*"]'),
('emergency_coordinator', 'Emergency Coordinator', 'Create incidents, review AI assessments, approve relief plans, monitor deliveries', '["incidents:*","agents:run","approvals:decide","deliveries:read","requests:*","map:read","analytics:read"]'),
('warehouse_manager', 'Warehouse Manager', 'Manage warehouse inventory, update stock, review supply requests, prepare dispatches', '["inventory:*","warehouses:*","suppliers:*","requests:read","deliveries:prepare"]'),
('logistics_operator', 'Logistics Operator', 'Manage vehicles, view assignments, update delivery status, report road disruptions', '["vehicles:*","deliveries:transit","routes:report","map:read"]'),
('field_responder', 'Field Responder', 'Submit emergency reports, request essential supplies, report affected locations, confirm deliveries', '["incidents:create","requests:create","deliveries:confirm","map:read"]')
ON CONFLICT (name) DO NOTHING;
