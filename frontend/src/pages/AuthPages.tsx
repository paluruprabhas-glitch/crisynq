import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { KeyRound, Shield, UserPlus } from "lucide-react";
import { CrisynqLogo } from "../components/CrisynqLogo";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../services/api";

const DEMO_ACCOUNTS = [
  { role: "Emergency Coordinator", email: "coordinator@crisynq.org", pass: "CrisynqCoord!2026" },
  { role: "Super Administrator", email: "admin@crisynq.org", pass: "CrisynqAdmin!2026" },
  { role: "Warehouse Manager", email: "warehouse@crisynq.org", pass: "CrisynqWare!2026" },
  { role: "Logistics Operator", email: "logistics@crisynq.org", pass: "CrisynqLog!2026" },
  { role: "Field Responder", email: "responder@crisynq.org", pass: "CrisynqField!2026" },
];

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("coordinator@crisynq.org");
  const [password, setPassword] = useState("CrisynqCoord!2026");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(email, password);
      navigate("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#060B18] grid-backdrop flex items-center justify-center p-4">
      <div className="w-full max-w-4xl grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="glass-panel rounded-2xl p-8">
          <Link to="/" className="inline-block mb-6">
            <CrisynqLogo size={36} />
          </Link>
          <h1 className="font-display text-2xl font-bold text-white">Command Center Sign In</h1>
          <p className="text-sm text-slate-400 mt-1">Authenticate with role-based access control.</p>

          {error && (
            <div className="mt-4 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-xs text-red-300">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl bg-slate-900/90 border border-slate-700 px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-cyan-400"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl bg-slate-900/90 border border-slate-700 px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-cyan-400"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 py-2.5 text-sm font-semibold text-white shadow-glow-blue hover:brightness-110 transition disabled:opacity-50"
            >
              {loading ? "Authenticating..." : "Sign In to Command Center"}
            </button>
          </form>

          <div className="mt-5 flex items-center justify-between text-xs text-slate-400">
            <Link to="/register" className="text-cyan-400 hover:underline">Create account</Link>
            <Link to="/forgot-password" className="text-slate-300 hover:underline">Forgot password?</Link>
          </div>
        </div>

        {/* Role Quick-Switch Panel for Hackathon Testing */}
        <div className="glass-panel rounded-2xl p-8 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 text-cyan-400 text-xs font-semibold uppercase tracking-wider mb-3">
              <Shield className="w-4 h-4" />
              Role-Based Access Test Accounts
            </div>
            <p className="text-xs text-slate-400 mb-4">
              Click any role below to populate its credentials and verify backend RBAC enforcement across all 5 operational roles.
            </p>
            <div className="space-y-2.5">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => {
                    setEmail(acc.email);
                    setPassword(acc.pass);
                  }}
                  className="w-full text-left rounded-xl border border-slate-800 bg-slate-900/70 hover:border-cyan-400/40 px-4 py-2.5 transition"
                >
                  <div className="text-xs font-semibold text-white">{acc.role}</div>
                  <div className="text-[11px] font-mono text-cyan-300/80">{acc.email}</div>
                </button>
              ))}
            </div>
          </div>
          <p className="text-[11px] text-slate-500 mt-4">
            Protected by PBKDF2-HMAC-SHA256 password hashing, JWT Bearer auth, and server-side RBAC decorators.
          </p>
        </div>
      </div>
    </div>
  );
}

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    email: "",
    full_name: "",
    password: "",
    role_name: "field_responder",
    organization: "Regional Relief Unit",
  });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await register(form);
      navigate("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#060B18] grid-backdrop flex items-center justify-center p-4">
      <div className="w-full max-w-md glass-panel rounded-2xl p-8">
        <div className="flex items-center gap-2 text-cyan-400 mb-4">
          <UserPlus className="w-5 h-5" />
          <span className="text-xs font-semibold uppercase tracking-wider">Responder Onboarding</span>
        </div>
        <h1 className="font-display text-2xl font-bold text-white">Create CRISYNQ Account</h1>
        {error && <div className="mt-4 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-2 text-xs text-red-300">{error}</div>}
        <form onSubmit={handleSubmit} className="mt-5 space-y-3.5">
          <input
            type="text"
            required
            placeholder="Full Name"
            value={form.full_name}
            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
            className="w-full rounded-xl bg-slate-900/90 border border-slate-700 px-3.5 py-2.5 text-sm text-white"
          />
          <input
            type="email"
            required
            placeholder="Email Address"
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
            className="w-full rounded-xl bg-slate-900/90 border border-slate-700 px-3.5 py-2.5 text-sm text-white"
          />
          <input
            type="password"
            required
            minLength={8}
            placeholder="Password (min 8 chars)"
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
            className="w-full rounded-xl bg-slate-900/90 border border-slate-700 px-3.5 py-2.5 text-sm text-white"
          />
          <input
            type="text"
            required
            placeholder="Organization"
            value={form.organization}
            onChange={(e) => setForm({ ...form, organization: e.target.value })}
            className="w-full rounded-xl bg-slate-900/90 border border-slate-700 px-3.5 py-2.5 text-sm text-white"
          />
          <select
            value={form.role_name}
            onChange={(e) => setForm({ ...form, role_name: e.target.value })}
            className="w-full rounded-xl bg-slate-900/90 border border-slate-700 px-3.5 py-2.5 text-sm text-white"
          >
            <option value="field_responder">Field Responder</option>
            <option value="logistics_operator">Logistics Operator</option>
            <option value="warehouse_manager">Warehouse Manager</option>
            <option value="emergency_coordinator">Emergency Coordinator</option>
          </select>
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 py-2.5 text-sm font-semibold text-white"
          >
            {loading ? "Creating Account..." : "Register & Enter"}
          </button>
        </form>
        <p className="mt-4 text-xs text-slate-400 text-center">
          Already registered? <Link to="/login" className="text-cyan-400 hover:underline">Sign In</Link>
        </p>
      </div>
    </div>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const requestReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      const res = await apiRequest<{ message: string; demo_reset_token?: string }>("/api/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setMsg(res.demo_reset_token ? `${res.message} Demo token: ${res.demo_reset_token}` : res.message);
      if (res.demo_reset_token) setToken(res.demo_reset_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed");
    }
  };

  const confirmReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiRequest("/api/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ email, reset_token: token, new_password: newPassword }),
      });
      setMsg("Password successfully updated! You may now sign in.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed");
    }
  };

  return (
    <div className="min-h-screen bg-[#060B18] grid-backdrop flex items-center justify-center p-4">
      <div className="w-full max-w-md glass-panel rounded-2xl p-8 space-y-5">
        <div className="flex items-center gap-2 text-cyan-400">
          <KeyRound className="w-5 h-5" />
          <h1 className="font-display text-xl font-bold text-white">Password Recovery</h1>
        </div>
        {msg && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300 break-all">{msg}</div>}
        {error && <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">{error}</div>}

        <form onSubmit={requestReset} className="space-y-3">
          <input
            type="email"
            required
            placeholder="Registered Email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3.5 py-2 text-sm text-white"
          />
          <button type="submit" className="w-full rounded-xl bg-blue-600 py-2 text-xs font-semibold text-white">
            Request Reset Token
          </button>
        </form>

        <form onSubmit={confirmReset} className="space-y-3 pt-4 border-t border-slate-800">
          <input
            type="text"
            required
            placeholder="Reset Token"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3.5 py-2 text-sm text-white"
          />
          <input
            type="password"
            required
            minLength={8}
            placeholder="New Password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3.5 py-2 text-sm text-white"
          />
          <button type="submit" className="w-full rounded-xl bg-cyan-600 py-2 text-xs font-semibold text-white">
            Confirm New Password
          </button>
        </form>
        <div className="text-center text-xs">
          <Link to="/login" className="text-cyan-400 hover:underline">Back to Sign In</Link>
        </div>
      </div>
    </div>
  );
}
