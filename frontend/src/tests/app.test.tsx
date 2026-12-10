import "@testing-library/jest-dom/vitest";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { CrisynqLogo } from "../components/CrisynqLogo";
import { ErrorBoundary } from "../components/ErrorBoundary";
import { AlertBanner, LoadingState } from "../components/ui/Feedback";
import { AuthProvider } from "../context/AuthContext";
import { LoginPage } from "../pages/AuthPages";
import { LandingPage } from "../pages/LandingPage";

describe("CRISYNQ Frontend Components & Pages", () => {
  it("renders CrisynqLogo wordmark and SVG", () => {
    render(<CrisynqLogo size={36} />);
    expect(screen.getByText(/SYNQ/i)).toBeInTheDocument();
    expect(screen.getByText(/Crisis Logistics Swarm/i)).toBeInTheDocument();
  });

  it("renders accessible AlertBanner and LoadingState", () => {
    render(
      <div>
        <AlertBanner tone="error" message="Unapproved dispatch blocked" />
        <LoadingState label="Syncing Swarm..." />
      </div>
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Unapproved dispatch blocked");
    expect(screen.getByRole("status")).toHaveTextContent("Syncing Swarm...");
  });

  it("renders ErrorBoundary recovery UI when a child throws", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    function BrokenWidget(): JSX.Element {
      throw new Error("Telemetry crash");
    }
    render(
      <ErrorBoundary>
        <BrokenWidget />
      </ErrorBoundary>
    );
    expect(screen.getByText(/Interface Recovery Mode/i)).toBeInTheDocument();
    expect(screen.getByText(/Telemetry crash/i)).toBeInTheDocument();
    spy.mockRestore();
  });

  it("renders LandingPage hero tagline and all 6 AI agent cards", () => {
    render(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/Intelligence That Connects\./i);
    expect(screen.getByText(/Emergency Intelligence Agent/i)).toBeInTheDocument();
    expect(screen.getByText(/Weather Monitoring Agent/i)).toBeInTheDocument();
    expect(screen.getByText(/Supply Chain Intelligence Agent/i)).toBeInTheDocument();
    expect(screen.getByText(/Route Intelligence Agent/i)).toBeInTheDocument();
    expect(screen.getByText(/Resource Optimisation Agent/i)).toBeInTheDocument();
    expect(screen.getByText(/Emergency Coordination Agent/i)).toBeInTheDocument();
  });

  it("renders LoginPage RBAC role quick-fill buttons", () => {
    render(
      <MemoryRouter>
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      </MemoryRouter>
    );
    const adminBtn = screen.getByText(/Super Administrator/i);
    fireEvent.click(adminBtn);
    const emailInput = screen.getByDisplayValue("admin@crisynq.org");
    expect(emailInput).toBeInTheDocument();
  });
});
