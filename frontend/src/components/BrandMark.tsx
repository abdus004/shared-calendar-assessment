export function BrandMark() {
  return (
    <div className="flex items-center gap-3" aria-label="Commonplace Shared Calendar">
      <span className="grid h-10 w-10 place-items-center rounded-2xl bg-forest text-white shadow-sm">
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" aria-hidden="true">
          <rect x="3.5" y="5" width="17" height="15.5" rx="3" stroke="currentColor" strokeWidth="1.7" />
          <path d="M7.5 3.5v3M16.5 3.5v3M4 9.5h16M8 13h3m2 0h3M8 16.5h3" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
        </svg>
      </span>
      <span>
        <span className="block text-[15px] font-semibold tracking-tight text-ink">Commonplace</span>
        <span className="block text-[11px] tracking-wide text-muted">SHARED CALENDAR</span>
      </span>
    </div>
  );
}
