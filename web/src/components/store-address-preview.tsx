"use client";

import { useEffect, useState } from "react";

/** "Your store: puff.opalpossystems.com" under the store address field. */
export function StoreAddressPreview({
  slug,
  className = "",
}: {
  slug: string;
  className?: string;
}) {
  // Stores live next to the app: app.example.com -> puff.example.com. Unknown on localhost.
  const [domain, setDomain] = useState<string | null>(null);
  useEffect(() => {
    const host = window.location.hostname;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read once from the browser
    setDomain(host.startsWith("app.") ? host.slice(4) : null);
  }, []);

  if (!slug) return null;
  return (
    <p className={`mt-1.5 truncate text-xs text-muted ${className}`}>
      Your store: <span className="font-semibold text-navy">{slug}</span>
      {domain && <span>.{domain}</span>}
    </p>
  );
}
