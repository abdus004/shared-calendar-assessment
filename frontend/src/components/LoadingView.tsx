export function LoadingView() {
  return (
    <main className="grid min-h-screen place-items-center bg-canvas px-6">
      <div className="text-center" role="status" aria-live="polite">
        <span className="mx-auto block h-10 w-10 animate-spin rounded-full border-2 border-line border-t-forest" />
        <p className="mt-5 text-sm font-medium text-ink">Checking your session</p>
        <p className="mt-1 text-sm text-muted">One moment while we get your space ready.</p>
      </div>
    </main>
  );
}
