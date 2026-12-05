import { lazy, Suspense } from "react";
import type { CurrentUserResponse } from "../lib/types";
import { BrandMark } from "./BrandMark";

const CalendarWorkspace = lazy(() => import("./CalendarWorkspace").then((module) => ({ default: module.CalendarWorkspace })));
type Props = {
  profile: CurrentUserResponse;
  onLogout: () => void;
  loggingOut: boolean;
  logoutError: string | null;
  onUnauthorized: () => void;
};

export function SessionWorkspace({ profile, onLogout, loggingOut, logoutError, onUnauthorized }: Props) {
  const displayName = profile.user.name?.trim() || profile.user.email;
  const initials = displayName.slice(0, 1).toUpperCase();
  return (
    <main className="min-h-screen bg-canvas">
      <header className="border-b border-line bg-white/90">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-4 sm:px-8 sm:py-5">
          <BrandMark />
          <div className="flex items-center gap-2 sm:gap-3">
            <div className="hidden text-right sm:block"><p className="max-w-[16rem] truncate text-sm font-medium text-ink">{displayName}</p><p className="max-w-[16rem] truncate text-xs text-muted">{profile.user.email}</p><p className="text-[11px] text-muted">{profile.calendar.access_role} access</p></div>
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-mint text-sm font-semibold text-forest" aria-hidden="true">{initials}</span>
            <button className="rounded-lg px-3 py-2 text-sm font-medium text-muted transition hover:bg-canvas hover:text-ink focus:outline-none focus:ring-2 focus:ring-forest/30 disabled:opacity-60" onClick={onLogout} disabled={loggingOut}>{loggingOut ? "Signing out…" : "Sign out"}</button>
          </div>
        </div>
      </header>
      <section className="mx-auto max-w-7xl px-4 py-6 sm:px-8 sm:py-10">
        {logoutError && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{logoutError}</p>}
        <Suspense fallback={<p role="status" className="mt-8 text-center text-sm text-muted">Loading your calendar…</p>}>
          <CalendarWorkspace profile={profile} onUnauthorized={onUnauthorized} />
        </Suspense>
      </section>
    </main>
  );
}
