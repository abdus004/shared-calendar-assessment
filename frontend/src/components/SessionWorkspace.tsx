import type { CurrentUserResponse } from "../lib/types";
import { BrandMark } from "./BrandMark";

type Props = {
  profile: CurrentUserResponse;
  onLogout: () => void;
  loggingOut: boolean;
  logoutError: string | null;
};

export function SessionWorkspace({ profile, onLogout, loggingOut, logoutError }: Props) {
  const displayName = profile.user.name?.trim() || profile.user.email;
  const initials = displayName.slice(0, 1).toUpperCase();

  return (
    <main className="min-h-screen bg-canvas">
      <header className="border-b border-line bg-white/80">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-5 sm:px-8">
          <BrandMark />
          <div className="flex items-center gap-3">
            <div className="hidden text-right sm:block">
              <p className="text-sm font-medium text-ink">{displayName}</p>
              <p className="text-xs text-muted">Connected account</p>
            </div>
            <span className="grid h-10 w-10 place-items-center rounded-full bg-mint text-sm font-semibold text-forest" aria-hidden="true">{initials}</span>
            <button className="ml-1 rounded-lg px-3 py-2 text-sm font-medium text-muted transition hover:bg-canvas hover:text-ink focus:outline-none focus:ring-2 focus:ring-forest/30 disabled:opacity-60" onClick={onLogout} disabled={loggingOut}>
              {loggingOut ? "Signing out…" : "Sign out"}
            </button>
          </div>
        </div>
      </header>
      <section className="mx-auto max-w-7xl px-5 py-10 sm:px-8 sm:py-14">
        <div className="max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-forest">Your shared space</p>
          <h1 className="mt-3 text-3xl font-semibold tracking-[-0.04em] text-ink sm:text-4xl">A little more in sync.</h1>
          <p className="mt-3 max-w-xl text-base leading-7 text-muted">Your account is connected. This space is ready for your shared calendar.</p>
        </div>
        {logoutError && <p role="alert" className="mt-6 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{logoutError}</p>}
        <div className="mt-10 grid gap-5 md:grid-cols-[1.5fr_1fr]">
          <article className="rounded-3xl border border-line bg-white p-6 shadow-card sm:p-8">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-sm font-semibold text-ink">Calendar connection</p>
                <p className="mt-1 text-sm text-muted">Your access to the shared calendar</p>
              </div>
              <span className="rounded-full bg-mint px-3 py-1 text-xs font-semibold text-forest">Connected</span>
            </div>
            <div className="mt-8 rounded-2xl bg-canvas p-5">
              <p className="text-xs font-medium uppercase tracking-wide text-muted">Access level</p>
              <p className="mt-2 text-xl font-semibold capitalize text-ink">{profile.calendar.access_role}</p>
              <p className="mt-1 text-sm text-muted">{profile.calendar.can_write ? "You can make changes to this calendar." : "You have view-only access to this calendar."}</p>
            </div>
          </article>
          <article className="rounded-3xl border border-line bg-white p-6 shadow-card sm:p-8">
            <p className="text-sm font-semibold text-ink">Signed in as</p>
            <div className="mt-6 flex items-center gap-4">
              <span className="grid h-12 w-12 place-items-center rounded-2xl bg-mint text-lg font-semibold text-forest">{initials}</span>
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-ink">{displayName}</p>
                <p className="truncate text-sm text-muted">{profile.user.email}</p>
              </div>
            </div>
            <div className="mt-7 border-t border-line pt-5">
              <p className="text-xs font-medium uppercase tracking-wide text-muted">Account status</p>
              <p className="mt-2 flex items-center gap-2 text-sm font-medium text-ink"><span className="h-2 w-2 rounded-full bg-forest" /> Session active</p>
            </div>
          </article>
        </div>
        <div className="mt-6 rounded-2xl border border-dashed border-[#cbd8cf] bg-[#f0f5f1] px-6 py-8 text-center">
          <div className="mx-auto grid h-11 w-11 place-items-center rounded-2xl bg-white text-forest shadow-sm">
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" aria-hidden="true"><rect x="3.5" y="5" width="17" height="15.5" rx="3" stroke="currentColor" strokeWidth="1.6"/><path d="M7.5 3.5v3M16.5 3.5v3M4 9.5h16" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"/></svg>
          </div>
          <h2 className="mt-4 text-sm font-semibold text-ink">Your calendar workspace</h2>
          <p className="mx-auto mt-1 max-w-md text-sm leading-6 text-muted">Your shared calendar is connected and ready. Calendar planning will appear here.</p>
        </div>
      </section>
    </main>
  );
}
