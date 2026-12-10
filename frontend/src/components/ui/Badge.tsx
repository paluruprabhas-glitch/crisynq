import React from "react";

type Variant = "default" | "cyan" | "blue" | "red" | "amber" | "emerald" | "purple";

const STYLES: Record<Variant, string> = {
  default: "bg-slate-800/80 text-slate-300 border-slate-700",
  cyan: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
  blue: "bg-blue-500/15 text-blue-300 border-blue-500/30",
  red: "bg-red-500/15 text-red-300 border-red-500/35",
  amber: "bg-amber-500/15 text-amber-300 border-amber-500/35",
  emerald: "bg-emerald-500/15 text-emerald-300 border-emerald-500/35",
  purple: "bg-purple-500/15 text-purple-300 border-purple-500/30",
};

export function Badge({
  children,
  variant = "default",
  className = "",
}: {
  children: React.ReactNode;
  variant?: Variant;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-wide ${STYLES[variant]} ${className}`}
    >
      {children}
    </span>
  );
}

export function severityVariant(severity: string): Variant {
  switch (severity.toLowerCase()) {
    case "critical":
    case "severe":
      return "red";
    case "high":
      return "amber";
    case "moderate":
    case "medium":
      return "blue";
    default:
      return "emerald";
  }
}
