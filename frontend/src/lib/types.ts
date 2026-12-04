export type CurrentUserResponse = {
  user: {
    email: string;
    name: string | null;
  };
  calendar: {
    access_role: string;
    can_write: boolean;
  };
  refresh_token_hours_remaining: number | null;
};

export type SessionState =
  | { status: "loading" }
  | { status: "signed-out" }
  | { status: "authenticated"; profile: CurrentUserResponse }
  | { status: "error"; message: string };
