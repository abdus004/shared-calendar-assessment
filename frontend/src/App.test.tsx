import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const currentProfile = {
  user: { email: "alex@example.com", name: "Alex Rivera" },
  calendar: { access_role: "writer", can_write: true },
  refresh_token_hours_remaining: 10,
};
function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}
function mockAuthenticatedFetch() {
  vi.mocked(fetch).mockImplementation(async (input) => {
    const url = String(input);
    if (url === "/api/me") return jsonResponse(currentProfile);
    if (url.startsWith("/api/events?")) return jsonResponse([]);
    if (url === "/api/auth/logout") return new Response(null, { status: 204 });
    return jsonResponse({ detail: "not_found" }, 404);
  });
}

describe("session application", () => {
  beforeEach(() => vi.stubGlobal("fetch", vi.fn()));

  it("shows the loading state while checking the session", () => {
    vi.mocked(fetch).mockReturnValue(new Promise(() => undefined));
    render(<App />);
    expect(screen.getByRole("status")).toHaveTextContent("Checking your session");
  });

  it("shows sign-in after a 401 and explains reauthentication when required", async () => {
    vi.mocked(fetch).mockResolvedValue(jsonResponse({ detail: "reauth_required" }, 401));
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Sign in again to continue." })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /continue with google/i })).toHaveAttribute("href", "/api/auth/google/login");
  });

  it("renders the actual-shaped profile and calendar empty state", async () => {
    mockAuthenticatedFetch();
    render(<App />);
    expect((await screen.findAllByText("Alex Rivera")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("alex@example.com").length).toBeGreaterThan(0);
    expect(screen.getByText("writer access")).toBeInTheDocument();
    expect(await screen.findByText(/No events in this date range/)).toBeInTheDocument();
    expect(screen.getByText("Shared calendar · Asia/Kolkata")).toBeInTheDocument();
  });

  it("includes browser credentials when checking the session and listing events", async () => {
    mockAuthenticatedFetch();
    render(<App />);
    await screen.findAllByText("Alex Rivera");
    await waitFor(() => expect(fetch).toHaveBeenCalledWith("/api/me", { credentials: "include" }));
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).startsWith("/api/events?"))).toBe(true));
    const eventCall = vi.mocked(fetch).mock.calls.find(([url]) => String(url).startsWith("/api/events?"));
    expect(eventCall?.[1]).toMatchObject({ credentials: "include" });
  });

  it("shows an error and retries the session request", async () => {
    vi.mocked(fetch).mockImplementation(async (input) => {
      if (String(input) === "/api/me") {
        if (vi.mocked(fetch).mock.calls.filter(([url]) => String(url) === "/api/me").length === 1) throw new Error("Network unavailable");
        return jsonResponse(currentProfile);
      }
      return jsonResponse([]);
    });
    render(<App />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Network unavailable");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect((await screen.findAllByText("Alex Rivera")).length).toBeGreaterThan(0);
  });

  it("logs out with the existing POST endpoint and returns to sign in", async () => {
    mockAuthenticatedFetch();
    render(<App />);
    await screen.findAllByText("Alex Rivera");
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("link", { name: /continue with google/i })).toBeInTheDocument();
    await waitFor(() => expect(fetch).toHaveBeenCalledWith("/api/auth/logout", { method: "POST", credentials: "include" }));
  });

  it("keeps the authenticated view and reports a logout failure", async () => {
    vi.mocked(fetch).mockImplementation(async (input) => String(input) === "/api/me"
      ? jsonResponse(currentProfile)
      : String(input) === "/api/auth/logout"
        ? jsonResponse({ detail: "server_error" }, 500)
        : jsonResponse([]));
    render(<App />);
    await screen.findAllByText("Alex Rivera");
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("We couldn't sign you out");
    expect(screen.getAllByText("alex@example.com").length).toBeGreaterThan(0);
  });
});
