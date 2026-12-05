import { BrandMark } from "./BrandMark";

export function SignInView({ reauthRequired = false }: { reauthRequired?: boolean }) {
  return (
    <main className="grid min-h-screen bg-canvas lg:grid-cols-[1.08fr_0.92fr]">
      <section className="relative hidden overflow-hidden bg-[#173d30] px-12 py-10 text-white lg:flex lg:flex-col lg:justify-between xl:px-20">
        <div className="absolute -right-28 top-24 h-96 w-96 rounded-full border border-white/10" />
        <div className="absolute -right-12 top-40 h-64 w-64 rounded-full border border-white/10" />
        <div className="relative z-10"><BrandMark /></div>
        <div className="relative z-10 max-w-xl pb-8">
          <p className="mb-5 text-xs font-semibold uppercase tracking-[0.22em] text-[#b6d6c3]">Make room for what matters</p>
          <h1 className="max-w-lg text-5xl font-semibold leading-[1.08] tracking-[-0.045em] xl:text-6xl">Good plans start with a shared view.</h1>
          <p className="mt-6 max-w-md text-base leading-7 text-white/70">A quieter way to see the time you have together and make it count.</p>
          <div className="mt-12 flex items-center gap-3 text-sm text-white/65"><span className="h-px w-10 bg-[#b6d6c3]/60" /> Thoughtful time, in one place</div>
        </div>
        <p className="relative z-10 text-xs text-white/45">A shared calendar for your circle.</p>
      </section>

      <section className="flex min-h-screen flex-col px-6 py-7 sm:px-10 lg:px-14 xl:px-20">
        <div className="lg:hidden"><BrandMark /></div>
        <div className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-16">
          <div className="mb-10 inline-flex w-fit items-center gap-2 rounded-full border border-line bg-white px-3 py-1.5 text-xs font-medium text-forest"><span className="h-1.5 w-1.5 rounded-full bg-forest" /> Your shared space begins here</div>
          <h2 className="text-3xl font-semibold tracking-[-0.04em] text-ink sm:text-4xl">{reauthRequired ? "Sign in again to continue." : "Welcome to your calendar."}</h2>
          <p className="mt-4 text-base leading-7 text-muted">{reauthRequired ? "Your Google session expired or needs renewal. Sign in again to reconnect your shared calendar." : "Sign in with your Google account to view and manage your shared calendar."}</p>
          <a className="mt-9 flex min-h-[52px] items-center justify-center gap-3 rounded-xl bg-forest px-5 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-[#20563f] focus:outline-none focus:ring-4 focus:ring-forest/20" href="/api/auth/google/login"><GoogleMark /> Continue with Google</a>
          <p className="mt-4 text-center text-xs leading-5 text-muted">Your sign-in is handled securely by Google and your calendar.</p>
          <div className="my-9 h-px bg-line" />
          <div className="rounded-2xl border border-line bg-white/70 p-5"><p className="text-sm font-semibold text-ink">A little more in sync</p><p className="mt-1.5 text-sm leading-6 text-muted">See your shared calendar access and keep your plans connected in one calm, clear space.</p></div>
        </div>
        <footer className="pb-2 text-center text-xs text-muted">Private by design · Shared with your circle</footer>
      </section>
    </main>
  );
}

function GoogleMark() {
  return <svg viewBox="0 0 24 24" className="h-5 w-5" aria-hidden="true"><path fill="#4285F4" d="M21.6 12.23c0-.71-.06-1.39-.18-2.05H12v3.88h5.38a4.6 4.6 0 0 1-2 3.02v2.52h3.25c1.9-1.75 2.97-4.34 2.97-7.37Z"/><path fill="#34A853" d="M12 22c2.7 0 4.97-.9 6.63-2.4l-3.25-2.52c-.9.6-2.05.96-3.38.96-2.6 0-4.8-1.75-5.59-4.1H3.06v2.6A10 10 0 0 0 12 22Z"/><path fill="#FBBC05" d="M6.41 13.94A6 6 0 0 1 6.1 12c0-.67.12-1.32.31-1.94v-2.6H3.06A10 10 0 0 0 2 12c0 1.63.39 3.17 1.06 4.54l3.35-2.6Z"/><path fill="#EA4335" d="M12 5.96c1.47 0 2.78.5 3.82 1.5l2.87-2.87C16.96 2.98 14.7 2 12 2a10 10 0 0 0-8.94 5.46l3.35 2.6C7.2 7.71 9.4 5.96 12 5.96Z"/></svg>;
}
