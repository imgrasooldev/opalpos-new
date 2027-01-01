import { useId } from "react";

/** The OpalPOS mark. The same shape is in app/icon.svg, app/apple-icon.png and public/logo-email.png. */
const MARK =
  "M41.82 81.12C41.96 81.12 42.25 81.03 42.43 81.03C42.8 81.03 43.17 81.18 43.53 81.24C44.89 81.47 46.31 81.66 47.66 81.76C51.59 82.06 55.69 81.59 59.49 80.63C71.44 77.61 80.35 70.39 85.86 59.38C87.95 55.2 89.43 50.62 89.86 45.89C90.31 40.89 89.7 35.82 88.34 31.03C84.9 19.03 77.34 10.25 65.82 5.26C63.59 4.29 61.33 3.43 58.94 2.87C54.8 1.9 50.49 1.82 46.28 2.23C41.9 2.65 37.67 3.63 33.63 5.36C22.63 10.08 14.09 20.63 11.26 32.13C10.04 37.11 10.1 42.17 10.1 47.27C10.1 51.95 10.16 56.63 10.1 61.31C10.03 66.26 10.05 71.21 10.05 76.17C10.05 78.9 9.86 81.71 10.18 84.42C10.41 86.4 11.08 88.49 12.07 90.2C14.71 94.77 19.16 97.23 24.27 97.85C31.16 98.69 38.31 94.41 40.54 87.73C40.83 86.84 41.05 85.9 41.19 84.97C41.34 84.01 41.1 82.2 41.5 81.4C41.56 81.27 41.76 81.25 41.82 81.12ZM30.87 63.94C30.9 63.79 31.03 63.66 31.06 63.51C31.23 62.57 31.06 61.43 31.06 60.48C31.06 57.36 31.01 54.24 31.01 51.12C31.01 46.25 30.9 41.34 31.62 36.54C33.03 27.27 39.54 19.27 47.94 15.21C50.06 14.18 52.26 13.65 54.48 12.87C52.06 12.5 49.59 12.29 47.11 12.5C42.29 12.91 37.61 14.69 33.63 17.37C21.3 25.65 16.86 41.62 23.54 54.98C25.25 58.41 27.65 61.79 30.87 63.94ZM41.33 42.59C41.25 44.51 41.33 46.45 41.33 48.37C41.33 52.41 41.33 56.44 41.33 60.48C41.33 62.5 41.33 64.52 41.33 66.53C41.33 67.33 41.22 68.23 41.33 69.01C41.37 69.28 41.46 69.59 41.58 69.84C42 70.71 44.84 70.99 45.73 71.14C50.57 71.92 54.89 71.4 59.49 69.76C68.9 66.42 75.12 60.12 78.1 50.57C79.07 47.47 79.75 44.24 79.58 40.94C79.38 36.99 77.86 33.26 75.38 30.21C66.14 18.8 48.5 21.1 42.86 34.61C41.81 37.14 41.45 39.86 41.33 42.59ZM20.69 68.96C20.67 69.08 20.53 69.16 20.51 69.29C20.28 70.41 20.36 81.96 20.56 83.32C20.61 83.67 20.75 84.1 20.87 84.42C22.67 88.97 29.98 88.49 30.95 83.32C31.12 82.42 31.07 81.48 31.06 80.57C31.04 79.46 31.29 77.96 30.7 76.99C30.28 76.29 29.07 75.89 28.4 75.48C25.33 73.59 23.31 71.34 20.69 68.96Z";

export function LogoMark({ className = "h-10 w-10" }: { className?: string }) {
  // Unique gradient id: a second (or hidden) logo on the page must not borrow the first one's.
  const id = `${useId()}-mark`;
  return (
    <svg viewBox="0 0 100 100" className={className} aria-hidden>
      <defs>
        <linearGradient id={id} gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="100" y2="0">
          <stop offset="10.4%" stopColor="#43bacb" />
          <stop offset="25%" stopColor="#43aac6" />
          <stop offset="40%" stopColor="#4a95bd" />
          <stop offset="55%" stopColor="#4d7bb4" />
          <stop offset="74%" stopColor="#4e57a6" />
        </linearGradient>
      </defs>
      <path d={MARK} fill={`url(#${id})`} fillRule="evenodd" />
    </svg>
  );
}

/** One line that runs along the mark: inner stem and arc, left stem, then the ring. */
const STROKE =
  "M284 122C264 88 246 76 222 76C172 80 140 118 140 165L140 310C140 361 64 361 64 310L64 165C64 92 118 38 190 38C262 38 316 95 316 165C316 238 262 290 190 290C122 290 64 232 64 165";

/** The mark in grey, filled with its colors a quarter at a time: one for each digit of a PIN. */
export function FillingMark({
  filled,
  className = "h-24 w-24",
}: {
  filled: number;
  className?: string;
}) {
  const id = `${useId()}-fill`;
  return (
    <span className={`relative block ${className}`} aria-hidden>
      <svg viewBox="0 0 100 100" className="absolute inset-0 h-full w-full">
        <path d={MARK} className="fill-slate-100" fillRule="evenodd" />
      </svg>
      <svg viewBox="0 0 100 100" className="absolute inset-0 h-full w-full">
        <defs>
          <linearGradient id={id} gradientUnits="userSpaceOnUse" x1="10" y1="0" x2="76" y2="0">
            <stop offset="0" stopColor="#42bbcb" />
            <stop offset="1" stopColor="#7480d8" />
          </linearGradient>
          <mask id={`${id}-mask`} maskUnits="userSpaceOnUse" x="0" y="0" width="100" height="100">
            <path
              d={STROKE}
              transform="translate(10.05 2) scale(.275) translate(-45 -19)"
              pathLength={100}
              stroke="#fff"
              strokeWidth={50}
              fill="none"
              style={{ strokeDasharray: `${filled * 25} 200` }}
              className="transition-[stroke-dasharray] duration-500 ease-out motion-reduce:transition-none"
            />
          </mask>
        </defs>
        <path d={MARK} fill={`url(#${id})`} fillRule="evenodd" mask={`url(#${id}-mask)`} />
      </svg>
    </span>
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
