import React from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

/**
 * Top-level React error boundary preventing unrecovered UI crashes during live operations.
 */
export class ErrorBoundary extends React.Component<{ children: React.ReactNode }, ErrorBoundaryState> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, message: error.message || "Unexpected rendering error" };
  }

  override componentDidCatch(error: Error, info: React.ErrorInfo): void {
    console.error("CRISYNQ UI ErrorBoundary caught:", error, info.componentStack);
  }

  override render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-[#060B18] flex items-center justify-center p-6">
          <div className="glass-panel max-w-md rounded-2xl p-6 text-center space-y-4 border border-red-500/30">
            <AlertTriangle className="w-8 h-8 text-red-400 mx-auto" />
            <h2 className="font-display text-lg font-bold text-white">Interface Recovery Mode</h2>
            <p className="text-xs text-slate-300">{this.state.message}</p>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="inline-flex items-center gap-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 px-4 py-2 text-xs font-semibold text-white"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Reload Command Center
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
