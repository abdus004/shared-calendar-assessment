export type CurrentUserResponse = {
  user: { email: string; name: string | null };
  calendar: { access_role: string; can_write: boolean };
  refresh_token_hours_remaining: number | null;
};

export type CalendarEvent = {
  id: string;
  title: string;
  description: string | null;
  start: string;
  end: string;
  time_zone: string;
  all_day: boolean;
  status: string;
  created_by: string;
  updated_by: string;
  is_mine: boolean;
};

export type EventWritePayload = {
  title: string;
  description: string | null;
  start: string;
  end: string;
  time_zone: string;
};

export type EventPatchPayload = Partial<EventWritePayload>;

export type ConflictEvent = {
  event_id: string;
  title: string;
  owner_name: string;
  owner_email: string | null;
  start: string;
  end: string;
  all_day: boolean;
  date_range?: { start: string; end: string } | null;
};

export type TimeAlternative = { start: string; end: string };

export type ConflictResponse = {
  error: "conflict";
  message: string;
  conflicts: ConflictEvent[];
  alternatives: TimeAlternative[];
  insufficient_slots: boolean;
  next_day_alternatives?: TimeAlternative[];
  working_hours?: { start: string; end: string; time_zone: string };
};

export type SessionState =
  | { status: "loading" }
  | { status: "signed-out"; reauthRequired?: boolean }
  | { status: "authenticated"; profile: CurrentUserResponse }
  | { status: "error"; message: string };
