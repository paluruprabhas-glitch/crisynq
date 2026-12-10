import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  Bot,
  CheckCircle2,
  CloudRain,
  FlaskConical,
  LayoutDashboard,
  LogOut,
  Map,
  Menu,
  Package,
  ShieldCheck,
  Truck,
  UserCheck,
  X,
} from "lucide-react";
import { CrisynqLogo } from "../components/CrisynqLogo";
import { Badge } from "../components/ui/Badge";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../services/api";
import type { NotificationItem } from "../types";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Command Center", icon: LayoutDashboard },
  { to: "/incidents", label: "Incidents", icon: AlertTriangle },
  { to: "/map", label: "Emergency GIS Map", icon: Map },
  { to: "/agents", label: "AI Agent Swarm", icon: Bot },
  { to: "/approvals", label: "Human Approvals", icon: CheckCircle2 },
  { to: "/simulation", label: "Flood Simulation", icon: FlaskConical },
  { to: "/weather", label: "Weather Monitor", icon: CloudRain },
  { to: "/inventory", label: "Warehouses & Stock", icon: Package },
  { to: "/deliveries", label: "Vehicles & Deliveries", icon: Truck },
  { to: "/requests", label: "Supply Requests", icon: Activity },
  { to: "/analytics", label: "Analytics & Reports", icon: BarChart3 },
  { to: "/admin", label: "Security & Audit", icon: ShieldCheck, roles: ["super_admin", "emergency_coordinator"] },
];

export function DashboardLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [wsConnected, setWsConnected] = useState(false);

  const loadNotifications = async () => {
    try {
      const data = await apiRequest<NotificationItem[]>("/api/notifications?include_simulated=true");
      setNotifications(data);
    } catch {
      // ignore initial error
    }
  };

  useEffect(() => {
    loadNotifications();
    const wsBase = import.meta.env.VITE_WS_BASE_URL || `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}`;
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(`${wsBase}/ws/live`);
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => setWsConnected(false);
      ws.onmessage = () => {
        loadNotifications();
      };
    } catch {
      setWsConnected(false);
    }
    return () => {
      ws?.close();
    };
  }, []);

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const handleMarkRead = async (id: string) => {
    await apiRequest(`/api/notifications/${id}/read`, { method: "PATCH" });
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen bg-[#060B18] text-slate-100 flex">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 w-68 bg-[#091022]/95 border-r border-cyan-500/15 backdrop-blur-xl flex flex-col transition-transform duration-200 lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-800/80">
          <Link to="/" onClick={() => setSidebarOpen(false)}>
            <CrisynqLogo size={34} />
          </Link>
          <button
            type="button"
            aria-label="Close navigation sidebar"
            onClick={() => setSidebarOpen(false)}
            className="lg:hidden text-slate-400 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 rounded-lg p-1"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {NAV_ITEMS.filter((item) => !item.roles || (user && item.roles.includes(user.role))).map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all ${
                    isActive
                      ? "bg-gradient-to-r from-blue-600/30 to-cyan-500/15 text-cyan-300 border border-cyan-400/30 shadow-glow"
                      : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/50"
                  }`
                }
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-800/80 space-y-3">
          <div className="glass-panel rounded-xl p-3">
            <div className="flex items-center justify-between mb-1">
              <span className="text-xs font-semibold text-white truncate">{user?.full_name}</span>
              <Badge variant="cyan">{user?.role.replace("_", " ")}</Badge>
            </div>
            <p className="text-[11px] text-slate-400 truncate">{user?.organization}</p>
          </div>
          <div className="flex items-center gap-2">
            <Link
              to="/profile"
              className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-700/80 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800"
            >
              <UserCheck className="w-3.5 h-3.5" />
              Profile
            </Link>
            <button
              onClick={handleLogout}
              className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300 hover:bg-red-500/20"
            >
              <LogOut className="w-3.5 h-3.5" />
              Sign Out
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 h-16 bg-[#060B18]/85 backdrop-blur-md border-b border-slate-800/80 px-4 lg:px-8 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation sidebar"
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-2 rounded-lg bg-slate-800/70 text-slate-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="hidden sm:flex items-center gap-2 text-xs text-slate-400">
              <span className={`w-2 h-2 rounded-full ${wsConnected ? "bg-emerald-400 animate-pulse" : "bg-amber-400"}`} />
              <span>{wsConnected ? "Live Swarm Telemetry Connected" : "REST Sync Active"}</span>
            </div>
          </div>

          <div className="flex items-center gap-3 relative">
            <Link
              to="/simulation"
              className="hidden sm:inline-flex items-center gap-1.5 rounded-lg bg-cyan-500/15 border border-cyan-400/30 px-3 py-1.5 text-xs font-medium text-cyan-300 hover:bg-cyan-500/25 transition"
            >
              <FlaskConical className="w-3.5 h-3.5" />
              Flood Simulation
            </Link>

            <button
              onClick={() => setNotifOpen((o) => !o)}
              className="relative p-2 rounded-xl border border-slate-700/80 bg-slate-900/70 hover:border-cyan-400/40 transition"
              aria-label="Notifications"
            >
              <Bell className="w-4 h-4 text-slate-300" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-red-500 text-[10px] font-bold flex items-center justify-center text-white">
                  {unreadCount > 9 ? "9+" : unreadCount}
                </span>
              )}
            </button>

            {notifOpen && (
              <div className="absolute right-0 top-12 w-80 sm:w-96 glass-panel rounded-2xl shadow-2xl p-3 z-50 max-h-96 overflow-y-auto">
                <div className="flex items-center justify-between pb-2 mb-2 border-b border-slate-800">
                  <span className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
                    Operational Alerts ({unreadCount} unread)
                  </span>
                  <button onClick={() => setNotifOpen(false)} className="text-slate-400 hover:text-white">
                    <X className="w-4 h-4" />
                  </button>
                </div>
                {notifications.length === 0 ? (
                  <p className="text-xs text-slate-400 py-4 text-center">No operational alerts recorded.</p>
                ) : (
                  <div className="space-y-2">
                    {notifications.slice(0, 12).map((n) => (
                      <div
                        key={n.id}
                        onClick={() => handleMarkRead(n.id)}
                        className={`p-2.5 rounded-xl border cursor-pointer transition ${
                          n.is_read
                            ? "border-slate-800/60 bg-slate-900/40 opacity-70"
                            : "border-cyan-500/25 bg-slate-900/90"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2 mb-1">
                          <span className="text-xs font-semibold text-white">{n.title}</span>
                          {n.is_simulated && <Badge variant="purple">SIM</Badge>}
                        </div>
                        <p className="text-[11px] text-slate-300 leading-relaxed">{n.message}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-8 grid-backdrop">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
