import type { CurrentUserResponse } from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function readError(response: Response): Promise<ApiError> {
  let message = "Something went wrong. Please try again.";
  try {
    const body: unknown = await response.json();
    if (
      typeof body === "object" &&
      body !== null &&
      "detail" in body &&
      typeof body.detail === "string"
    ) {
      message = body.detail === "reauth_required"
        ? "Your session needs to be renewed. Please sign in again."
        : "We couldn't complete that request. Please try again.";
    }
  } catch {
    // Keep a safe, useful message when the server does not return JSON.
  }
  return new ApiError(message, response.status);
}

export async function getCurrentUser(): Promise<CurrentUserResponse> {
  const response = await fetch("/api/me", { credentials: "include" });
  if (!response.ok) throw await readError(response);
  return (await response.json()) as CurrentUserResponse;
}

export async function logout(): Promise<void> {
  const response = await fetch("/api/auth/logout", {
    method: "POST",
    credentials: "include",
  });
  if (!response.ok) throw await readError(response);
}
