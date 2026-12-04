type Props = { message: string; onRetry: () => void; checking: boolean };

export function ErrorView({ message, onRetry, checking }: Props) {
  return (
    <main className="grid min-h-screen place-items-center bg-canvas px-6">
      <section className="w-full max-w-md rounded-3xl border border-line bg-white p-8 text-center shadow-card">
        <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-[#fff3e8] text-[#a45d1b]" aria-hidden="true">!</span>
        <h1 className="mt-5 text-xl font-semibold tracking-tight text-ink">We couldn't check your session</h1>
        <p role="alert" className="mt-2 text-sm leading-6 text-muted">{message}</p>
        <button onClick={onRetry} disabled={checking} className="mt-6 rounded-xl bg-forest px-5 py-3 text-sm font-semibold text-white transition hover:bg-[#20563f] focus:outline-none focus:ring-4 focus:ring-forest/20 disabled:opacity-60">
          {checking ? "Trying again…" : "Try again"}
        </button>
      </section>
    </main>
  );
}
