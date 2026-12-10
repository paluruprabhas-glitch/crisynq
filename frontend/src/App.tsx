import React, { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { LoadingState } from "./components/ui/Feedback";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { DashboardLayout } from "./layouts/DashboardLayout";
import { ForgotPasswordPage, LoginPage, RegisterPage } from "./pages/AuthPages";
import { LandingPage } from "./pages/LandingPage";

const DashboardPage = lazy(() => import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const IncidentsPage = lazy(() => import("./pages/IncidentsPage").then((m) => ({ default: m.IncidentsPage })));
const MapPage = lazy(() => import("./pages/MapPage").then((m) => ({ default: m.MapPage })));
const AgentsPage = lazy(() => import("./pages/AgentsPage").then((m) => ({ default: m.AgentsPage })));
const ApprovalsPage = lazy(() => import("./pages/ApprovalsPage").then((m) => ({ default: m.ApprovalsPage })));
const SimulationPage = lazy(() => import("./pages/SimulationPage").then((m) => ({ default: m.SimulationPage })));
const WeatherPage = lazy(() => import("./pages/WeatherPage").then((m) => ({ default: m.WeatherPage })));
const InventorySuppliersPage = lazy(() =>
  import("./pages/InventorySuppliersPage").then((m) => ({ default: m.InventorySuppliersPage }))
);
const DeliveriesVehiclesPage = lazy(() =>
  import("./pages/DeliveriesVehiclesPage").then((m) => ({ default: m.DeliveriesVehiclesPage }))
);
const RequestsPage = lazy(() => import("./pages/RequestsPage").then((m) => ({ default: m.RequestsPage })));
const AnalyticsPage = lazy(() =>
  import("./pages/AnalyticsAdminPage").then((m) => ({ default: m.AnalyticsPage }))
);
const AdminAuditPage = lazy(() =>
  import("./pages/AnalyticsAdminPage").then((m) => ({ default: m.AdminAuditPage }))
);
const ProfilePage = lazy(() => import("./pages/AnalyticsAdminPage").then((m) => ({ default: m.ProfilePage })));

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen bg-[#060B18] flex items-center justify-center">
        <LoadingState label="Verifying CRISYNQ Command Credentials..." />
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
    <ErrorBoundary>
      <AuthProvider>
        <BrowserRouter>
          <Suspense
            fallback={
              <div className="min-h-screen bg-[#060B18] flex items-center justify-center">
                <LoadingState />
              </div>
            }
          >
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
          </Suspense>
        </BrowserRouter>
      </AuthProvider>
    </ErrorBoundary>
  );
}

export default App;
