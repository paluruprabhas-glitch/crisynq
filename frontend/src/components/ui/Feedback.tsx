import { AlertTriangle, CheckCircle2, Info } from "lucide-react";

type BannerTone = "success" | "error" | "warning" | "info";

const TONE_STYLES: Record<BannerTone, string> = {
  success: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  error: "border-red-500/40 bg-red-500/10 text-red-300",
  warning: "border-amber-500/35 bg-amber-500/10 text-amber-200",
  info: "border-cyan-500/30 bg-cyan-500/10 text-cyan-200",
};

export function AlertBanner({ tone, message }: { tone: BannerTone; message: string }) {
  if (!message) return null;
  const Icon = tone === "success" ? CheckCircle2 : tone === "info" ? Info : AlertTriangle;
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`rounded-xl border px-4 py-2.5 flex items-center gap-2.5 text-xs ${TONE_STYLES[tone]}`}
    >
      <Icon className="w-4 h-4 shrink-0" />
      <span>{message}</span>
    </div>
  );
}

export function LoadingState({ label = "Loading CRISYNQ telemetry..." }: { label?: string }) {
  return (
    <div role="status" className="min-h-[260px] flex items-center justify-center text-xs text-cyan-300 gap-2">
      <span className="w-2.5 h-2.5 rounded-full bg-cyan-400 animate-ping" />
      <span>{label}</span>
    </div>
  );
}
