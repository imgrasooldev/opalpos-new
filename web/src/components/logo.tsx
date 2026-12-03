/** OpalPOS mark: a faceted opal stone in a rounded tile. */
export function LogoMark({ className = "h-10 w-10" }: { className?: string }) {
  return (
    <svg viewBox="0 0 40 40" className={className} aria-hidden>
      <defs>
        <linearGradient id="opal-tile" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#3b82f6" />
          <stop offset="0.55" stopColor="#6366f1" />
          <stop offset="1" stopColor="#ec4899" />
        </linearGradient>
        <linearGradient id="opal-gem" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset="1" stopColor="#c7d2fe" />
        </linearGradient>
      </defs>
      <rect width="40" height="40" rx="11" fill="url(#opal-tile)" />
      <path d="M20 8 30 16 20 32 10 16Z" fill="url(#opal-gem)" />
      <path d="M10 16h20M20 8l-4 8 4 16 4-16-4-8Z" fill="none" stroke="#6366f1" strokeOpacity="0.45" strokeWidth="1.2" />
    </svg>
  );
}

export function Logo({ dark = false }: { dark?: boolean }) {
  return (
    <span className="flex items-center gap-2.5">
      <LogoMark />
      <span className={`text-xl font-extrabold tracking-tight ${dark ? "text-slate-900" : "text-white"}`}>
        Opal<span className="bg-gradient-to-r from-sky-400 to-pink-400 bg-clip-text text-transparent">POS</span>
      </span>
    </span>
  );
}
