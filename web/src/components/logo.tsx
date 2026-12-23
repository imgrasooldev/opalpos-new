import { useId } from "react";

/** OpalPOS mark: a faceted opal stone in a rounded tile. */
export function LogoMark({ className = "h-10 w-10" }: { className?: string }) {
  // Unique gradient ids: a second (or hidden) logo on the page must not borrow the first one's.
  const id = useId();
  const tile = `${id}-tile`;
  const gem = `${id}-gem`;
  return (
    <svg viewBox="0 0 40 40" className={className} aria-hidden>
      <defs>
        <linearGradient id={tile} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#42b9cb" />
          <stop offset="1" stopColor="#0c7a8d" />
        </linearGradient>
        <linearGradient id={gem} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset="1" stopColor="#d3edf1" />
        </linearGradient>
      </defs>
      <rect width="40" height="40" rx="11" fill={`url(#${tile})`} />
      <path d="M20 8 30 16 20 32 10 16Z" fill={`url(#${gem})`} />
      <path d="M10 16h20M20 8l-4 8 4 16 4-16-4-8Z" fill="none" stroke="#0c7a8d" strokeOpacity="0.45" strokeWidth="1.2" />
    </svg>
  );
}

export function Logo() {
  return (
    <span className="flex items-center gap-2.5">
      <LogoMark />
      <span className="text-xl font-extrabold tracking-tight text-navy">
        Opal<span className="text-accent">POS</span>
      </span>
    </span>
  );
}
