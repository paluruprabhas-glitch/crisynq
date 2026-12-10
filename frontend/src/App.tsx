import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { DashboardLayout } from "./layouts/DashboardLayout";
import { AgentsPage } from "./pages/AgentsPage";
import { AdminAuditPage, AnalyticsPage, ProfilePage } from "./pages/AnalyticsAdminPage";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { ForgotPasswordPage, LoginPage, RegisterPage } from "./pages/AuthPages";
import { DashboardPage } from "./pages/DashboardPage";
import { DeliveriesVehiclesPage } from "./pages/DeliveriesVehiclesPage";
import { IncidentsPage } from "./pages/IncidentsPage";
import { InventorySuppliersPage } from "./pages/InventorySuppliersPage";
import { LandingPage } from "./pages/LandingPage";
import { MapPage } from "./pages/MapPage";
import { RequestsPage } from "./pages/RequestsPage";
import { SimulationPage } from "./pages/SimulationPage";
import { WeatherPage } from "./pages/WeatherPage";

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen bg-[#060B18] flex items-center justify-center text-cyan-300 text-sm">
        Verifying CRISYNQ Command Credentials...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />

          <Route
            element={
              <ProtectedRoute>
                <DashboardLayout />
              </ProtectedRoute>
            }
          >
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/incidents" element={<IncidentsPage />} />
            <Route path="/map" element={<MapPage />} />
            <Route path="/agents" element={<AgentsPage />} />
            <Route path="/approvals" element={<ApprovalsPage />} />
            <Route path="/simulation" element={<SimulationPage />} />
            <Route path="/weather" element={<WeatherPage />} />
            <Route path="/inventory" element={<InventorySuppliersPage />} />
            <Route path="/deliveries" element={<DeliveriesVehiclesPage />} />
            <Route path="/requests" element={<RequestsPage />} />
            <Route path="/analytics" element={<AnalyticsPage />} />
            <Route path="/admin" element={<AdminAuditPage />} />
            <Route path="/profile" element={<ProfilePage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
