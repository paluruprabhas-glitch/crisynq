import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import {
  Activity,
  ArrowRight,
  Bot,
  CheckCircle2,
  CloudRain,
  Cpu,
  Database,
  Globe,
  Layers,
  MapPin,
  Package,
  Route,
  ShieldCheck,
  Truck,
} from "lucide-react";
import { CrisynqLogo } from "../components/CrisynqLogo";

const AGENTS = [
  {
    id: 1,
    name: "Emergency Intelligence Agent",
    role: "Report Analysis & Severity Triage",
    desc: "Parses incident reports, evaluates severity against documented rubrics, identifies risks, and flags missing field intelligence.",
    icon: Activity,
    color: "text-red-400 border-red-500/30 bg-red-500/10",
  },
  {
    id: 2,
    name: "Weather Monitoring Agent",
    role: "Meteorological Risk Telemetry",
    desc: "Queries live Open-Meteo / WeatherAPI observations, evaluates rainfall and wind thresholds, and flags flood-corridor hazards.",
    icon: CloudRain,
    color: "text-cyan-400 border-cyan-500/30 bg-cyan-500/10",
  },
  {
    id: 3,
    name: "Supply Chain Intelligence Agent",
    role: "Regional Stock & Supplier Audit",
    desc: "Inspects live warehouse inventory, computes unreserved deficits, and identifies backup regional suppliers when shortages arise.",
    icon: Package,
    color: "text-amber-400 border-amber-500/30 bg-amber-500/10",
  },
  {
    id: 4,
    name: "Route Intelligence Agent",
    role: "Corridor Comparison & Uncertainty",
    desc: "Evaluates OSRM and geometric corridors, applies reported road closures, and enforces safety uncertainty until field check.",
    icon: Route,
    color: "text-blue-400 border-blue-500/30 bg-blue-500/10",
  },
  {
    id: 5,
    name: "Resource Optimisation Agent",
    role: "Deterministic Google OR-Tools MILP",
    desc: "Solves mathematical supply allocation and vehicle capacity matching constraints with zero inventory over-allocation.",
    icon: Cpu,
    color: "text-emerald-400 border-emerald-500/30 bg-emerald-500/10",
  },
  {
    id: 6,
    name: "Emergency Coordination Agent",
    role: "Swarm Synthesis & Human Gate",
    desc: "Detects cross-agent conflicts, compiles delivery schedules, and issues approval-gated operational plans to coordinators.",
    icon: ShieldCheck,
    color: "text-purple-400 border-purple-500/30 bg-purple-500/10",
  },
];

const WORKFLOW_STEPS = [
  "Emergency Incident Reported",
  "Agent 1: Disaster Triage & Severity",
  "Agents 2–4: Weather, Stock & Route Checks",
  "Agent 5: OR-Tools Constraint Optimisation",
  "Agent 6: Conflict Check & Plan Synthesis",
  "Human Coordinator Approval Gate",
  "Transactional Stock Lock & Live Dispatch",
];

export function LandingPage() {
  return (
    <div className="min-h-screen bg-[#060B18] text-slate-100">
      {/* Navigation */}
      <header className="sticky top-0 z-40 border-b border-cyan-500/10 bg-[#060B18]/80 backdrop-blur-xl">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <CrisynqLogo size={36} />
          <nav className="hidden md:flex items-center gap-7 text-sm text-slate-300">
            <a href="#network" className="hover:text-cyan-300 transition">Intelligence Network</a>
            <a href="#workflow" className="hover:text-cyan-300 transition">Workflow</a>
            <a href="#capabilities" className="hover:text-cyan-300 transition">Capabilities</a>
            <a href="#stack" className="hover:text-cyan-300 transition">Architecture</a>
          </nav>
          <div className="flex items-center gap-3">
            <Link to="/login" className="text-sm font-medium text-slate-300 hover:text-white px-3 py-1.5">
              Sign In
            </Link>
            <Link
              to="/simulation"
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-2 text-sm font-semibold text-white shadow-glow-blue hover:brightness-110 transition"
            >
              Launch Command
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        </div>
      </header>

      {/* Hero Section with 3D illustration */}
      <section className="relative overflow-hidden border-b border-slate-800/70">
        <div className="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16 lg:py-24">
          {/* Background 16:9 3D Hero Visual */}
          <div className="lg:absolute lg:inset-y-0 lg:right-0 lg:w-[66%] pointer-events-none">
            <img
              src="/hero-crisis-network.jpg"
              alt="CRISYNQ 3D Holographic Emergency Response Network"
              className="w-full h-72 sm:h-96 lg:h-full object-cover object-right rounded-2xl lg:rounded-none opacity-90"
            />
            <div className="hidden lg:block absolute inset-0 bg-gradient-to-r from-[#060B18] via-[#060B18]/70 to-transparent" />
            <div className="hidden lg:block absolute inset-0 bg-gradient-to-t from-[#060B18] via-transparent to-[#060B18]/40" />
          </div>

          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6 }}
            className="relative z-10 max-w-xl mt-6 lg:mt-0"
          >
            <div className="inline-flex items-center gap-2 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3.5 py-1 text-xs font-medium text-cyan-300 mb-6">
              <span className="w-2 h-2 rounded-full bg-cyan-400 animate-ping" />
              Autonomous 6-Agent Emergency Logistics Ecosystem
            </div>

            <h1 className="font-display text-4xl sm:text-5xl lg:text-[54px] font-bold tracking-tight leading-[1.08] text-white">
              Intelligence That Connects.{" "}
              <span className="bg-gradient-to-r from-cyan-300 via-blue-400 to-cyan-400 bg-clip-text text-transparent">
                Coordination That Saves.
              </span>
            </h1>

            <p className="mt-5 text-base sm:text-lg text-slate-300 leading-relaxed">
              An autonomous AI-powered emergency response ecosystem connecting disaster intelligence, essential resources
              and logistics through specialised collaborating AI agents — governed by deterministic optimisation and
              human-in-the-loop approval.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-4">
              <Link
                to="/simulation"
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-6 py-3.5 text-sm font-semibold text-white shadow-glow-blue hover:brightness-110 transition"
              >
                Launch Emergency Simulation
                <ArrowRight className="w-4 h-4" />
              </Link>
              <a
                href="#network"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900/70 px-6 py-3.5 text-sm font-semibold text-slate-200 hover:border-cyan-400/50 transition"
              >
                Explore Intelligence Network
              </a>
            </div>

            <div className="mt-10 grid grid-cols-3 gap-4 border-t border-slate-800/90 pt-6">
              <div>
                <p className="font-display text-2xl font-bold text-cyan-300">6 Agents</p>
                <p className="text-xs text-slate-400">LangGraph Swarm</p>
              </div>
              <div>
                <p className="font-display text-2xl font-bold text-blue-400">OR-Tools</p>
                <p className="text-xs text-slate-400">MILP Constraint Solver</p>
              </div>
              <div>
                <p className="font-display text-2xl font-bold text-emerald-400">100% Gated</p>
                <p className="text-xs text-slate-400">Human Dispatch Approval</p>
              </div>
            </div>
          </motion.div>
        </div>
      </section>

      {/* Six AI Agent Cards */}
      <section id="network" className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-20">
        <div className="max-w-2xl mb-12">
          <span className="text-xs font-semibold uppercase tracking-widest text-cyan-400">
            Multi-Agent Swarm Architecture
          </span>
          <h2 className="font-display text-3xl sm:text-4xl font-bold text-white mt-2">
            Six Specialised Collaborating AI Agents
          </h2>
          <p className="text-slate-400 mt-3">
            Every agent executes independently with structured JSON outputs, explicit evidence logs, confidence metrics,
            and persistent inter-agent messages.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {AGENTS.map((agent) => {
            const Icon = agent.icon;
            return (
              <div key={agent.id} className="glass-panel rounded-2xl p-6 hover:border-cyan-400/35 transition group">
                <div className="flex items-center justify-between mb-4">
                  <div className={`w-11 h-11 rounded-xl border flex items-center justify-center ${agent.color}`}>
                    <Icon className="w-5 h-5" />
                  </div>
                  <span className="font-mono text-xs text-slate-500">AGENT 0{agent.id}</span>
                </div>
                <h3 className="font-display text-lg font-bold text-white group-hover:text-cyan-300 transition">
                  {agent.name}
                </h3>
                <p className="text-xs font-medium text-cyan-400/90 mt-1">{agent.role}</p>
                <p className="text-sm text-slate-300 mt-3 leading-relaxed">{agent.desc}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* How It Works / Workflow */}
      <section id="workflow" className="border-y border-slate-800/80 bg-[#091022]/60 py-20">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto mb-12">
            <span className="text-xs font-semibold uppercase tracking-widest text-cyan-400">How It Works</span>
            <h2 className="font-display text-3xl font-bold text-white mt-2">
              End-to-End Human-Governed Relief Orchestration
            </h2>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-7 gap-3">
            {WORKFLOW_STEPS.map((step, i) => (
              <div key={step} className="glass-panel rounded-xl p-4 flex flex-col justify-between">
                <span className="font-mono text-xs text-cyan-400 mb-2">STEP 0{i + 1}</span>
                <p className="text-sm font-semibold text-white leading-snug">{step}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Key Capabilities */}
      <section id="capabilities" className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-20">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {[
            { icon: MapPin, title: "Interactive GIS Map", text: "MapLibre GL layers distinguishing confirmed hazards, reported disruptions, and unverified corridors." },
            { icon: Truck, title: "Safe Fleet Dispatch", text: "Vehicle capacity enforcement and strict backend lock preventing unapproved dispatches." },
            { icon: Database, title: "Transactional Stock", text: "Atomic inventory reservation ensures zero negative stock and prevents double-allocation." },
            { icon: CheckCircle2, title: "Auditability & RBAC", text: "Five role-based dashboards with immutable audit logs and transparent AI rationale." },
          ].map((cap) => {
            const Icon = cap.icon;
            return (
              <div key={cap.title} className="glass-panel rounded-2xl p-6">
                <Icon className="w-6 h-6 text-cyan-400 mb-3" />
                <h3 className="font-display text-base font-bold text-white">{cap.title}</h3>
                <p className="text-sm text-slate-400 mt-2 leading-relaxed">{cap.text}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* Tech Stack */}
      <section id="stack" className="border-t border-slate-800/80 py-14 bg-[#080E1E]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col md:flex-row items-center justify-between gap-6">
          <div className="flex items-center gap-3">
            <Layers className="w-6 h-6 text-cyan-400" />
            <div>
              <h3 className="font-display font-bold text-white">Enterprise Technology Stack</h3>
              <p className="text-xs text-slate-400">
                React · TypeScript · Tailwind · MapLibre GL · FastAPI · LangGraph · Google Gemini · Google OR-Tools · PostgreSQL / Supabase
              </p>
            </div>
          </div>
          <div className="flex items-center gap-4 text-xs text-slate-400">
            <span className="inline-flex items-center gap-1.5"><Bot className="w-4 h-4 text-cyan-400" /> Multi-Agent AI</span>
            <span className="inline-flex items-center gap-1.5"><Globe className="w-4 h-4 text-blue-400" /> Open-Meteo & OSRM</span>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-slate-800/80 py-8 text-center text-xs text-slate-500">
        CRISYNQ — Autonomous AI-Powered Emergency Response & Supply Chain Logistics Swarm · "Intelligence That Connects. Coordination That Saves."
      </footer>
    </div>
  );
}
