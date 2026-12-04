import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const currentProfile = {
  user: { email: "alex@example.com", name: "Alex Rivera" },
  calendar: { access_role: "writer", can_write: true },
  refresh_token_hours_remaining: 10,
};

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("session application", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  it("shows the initial loading state while checking the session", () => {
    vi.mocked(fetch).mockReturnValue(new Promise(() => undefined));
    render(<App />);
    expect(screen.getByRole("status")).toHaveTextContent("Checking your session");
  });

  it("shows the sign-in screen when the API returns 401", async () => {
    vi.mocked(fetch).mockResolvedValue(jsonResponse({ detail: "authentication_required" }, 401));
    render(<App />);
    expect(await screen.findByRole("link", { name: /continue with google/i })).toHaveAttribute("href", "/api/auth/google/login");
  });

  it("renders the actual-shaped authenticated profile", async () => {
    vi.mocked(fetch).mockResolvedValue(jsonResponse(currentProfile));
    render(<App />);
    expect((await screen.findAllByText("Alex Rivera")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("alex@example.com").length).toBeGreaterThan(0);
    expect(screen.getByText("writer")).toBeInTheDocument();
    expect(screen.getByText("You can make changes to this calendar.")).toBeInTheDocument();
  });

  it("includes browser credentials when checking /api/me", async () => {
    vi.mocked(fetch).mockResolvedValue(jsonResponse(currentProfile));
    render(<App />);
    await screen.findAllByText("alex@example.com");
    expect(fetch).toHaveBeenCalledWith("/api/me", { credentials: "include" });
  });

  it("shows an error and retries the session request", async () => {
    vi.mocked(fetch)
      .mockRejectedValueOnce(new Error("Network unavailable"))
      .mockResolvedValueOnce(jsonResponse(currentProfile));
    render(<App />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Network unavailable");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect((await screen.findAllByText("Alex Rivera")).length).toBeGreaterThan(0);
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it("logs out with the existing POST endpoint and returns to sign in", async () => {
    vi.mocked(fetch)
      .mockResolvedValueOnce(jsonResponse(currentProfile))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    render(<App />);
    await screen.findAllByText("Alex Rivera");
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("link", { name: /continue with google/i })).toBeInTheDocument();
    await waitFor(() => expect(fetch).toHaveBeenNthCalledWith(2, "/api/auth/logout", {
      method: "POST",
      credentials: "include",
    }));
  });

  it("keeps the authenticated view and reports a logout failure", async () => {
    vi.mocked(fetch)
      .mockResolvedValueOnce(jsonResponse(currentProfile))
      .mockResolvedValueOnce(jsonResponse({ detail: "server_error" }, 500));
    render(<App />);
    await screen.findAllByText("Alex Rivera");
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("We couldn't sign you out");
    expect(screen.getAllByText("alex@example.com").length).toBeGreaterThan(0);
  });
});
