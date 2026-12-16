"use client";

import { useEffect, useState } from "react";

type State = "operational" | "degraded" | "outage" | "unknown";
type DayState = "operational" | "degraded" | "outage" | "none";

type PublicStatus = {
  overall: "operational" | "degraded" | "outage";
  updated_at: string;
  components: {
    key: string;
    label: string;
    status: State;
    uptime: number | null;
    days: { day: string; status: DayState }[];
  }[];
  incidents: {
    title: string;
    started_at: string;
    resolved_at: string | null;
  }[];
};

const LABEL: Record<State, string> = {
  operational: "Operational",
  degraded: "Degraded",
  outage: "Outage",
  unknown: "No data",
};
const TEXT: Record<State, string> = {
  operational: "text-teal",
  degraded: "text-amber-600",
  outage: "text-rose-600",
  unknown: "text-muted",
};
const BAR: Record<DayState, string> = {
  operational: "bg-teal",
  degraded: "bg-amber-400",
  outage: "bg-rose-500",
  none: "bg-slate-200",
};
const DAY_LABEL: Record<DayState, string> = {
  operational: "No problems",
  degraded: "Some problems",
  outage: "Outage",
  none: "No data",
};
const BANNER = {
  operational: ["All systems operational", "bg-teal text-white"],
  degraded: ["Some systems are slow or partly down", "bg-amber-500 text-white"],
  outage: ["We're having an outage. We're on it.", "bg-rose-600 text-white"],
} as const;

function when(iso: string) {
  return new Date(iso).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export default function StatusPage() {
  const [data, setData] = useState<PublicStatus | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const response = await fetch("/api/status", { cache: "no-store" });
        const json = await response.json();
        if (!active) return;
        if (json?.components) {
          setData(json);
          setFailed(false);
        } else setFailed(true);
      } catch {
        if (active) setFailed(true);
      }
    }
    load();
    const timer = setInterval(load, 60_000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-10 sm:py-16">
      <div className="mx-auto max-w-3xl">
        <div className="flex items-center justify-between">
          <p className="text-xl font-extrabold text-navy">
            Opal<span className="text-accent">POS</span>{" "}
            <span className="font-semibold text-muted">status</span>
          </p>
          <a
            href="/login"
            className="text-sm font-semibold text-accent hover:underline"
          >
            Sign in
          </a>
        </div>

        {failed && !data ? (
          <div className="mt-8 rounded-2xl bg-rose-600 px-6 py-5 text-lg font-bold text-white">
            We can&apos;t reach the server right now. We&apos;re on it.
          </div>
        ) : !data ? (
          <div className="mt-8 h-16 animate-pulse rounded-2xl bg-slate-200" />
        ) : (
          <div
            className={`mt-8 rounded-2xl px-6 py-5 text-lg font-bold ${BANNER[data.overall][1]}`}
          >
            {BANNER[data.overall][0]}
          </div>
        )}

        <section className="mt-6 divide-y divide-slate-100 rounded-2xl bg-white shadow-sm ring-1 ring-slate-200">
          {(data?.components ?? []).map((c) => (
            <div key={c.key} className="px-6 py-5">
              <div className="flex items-baseline justify-between gap-4">
                <h2 className="font-semibold text-navy">{c.label}</h2>
                <span className={`text-sm font-semibold ${TEXT[c.status]}`}>
                  {LABEL[c.status]}
                </span>
              </div>
              <div
                className="mt-3 flex h-8 gap-px"
                role="img"
                aria-label={`${c.label}: last 90 days`}
              >
                {c.days.map((d) => (
                  <span
                    key={d.day}
                    title={`${new Date(`${d.day}T12:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric" })}: ${DAY_LABEL[d.status]}`}
                    className={`flex-1 rounded-sm ${BAR[d.status]} hover:opacity-70`}
                  />
                ))}
              </div>
              <div className="mt-2 flex justify-between text-xs text-muted">
                <span>90 days ago</span>
                <span>
                  {c.uptime === null ? "No data yet" : `${c.uptime}% uptime`}
                </span>
                <span>Today</span>
              </div>
            </div>
          ))}
        </section>

        <section className="mt-8">
          <h2 className="text-lg font-bold text-navy">Past 14 days</h2>
          {data && data.incidents.length === 0 && (
            <p className="mt-2 text-sm text-muted">No incidents reported.</p>
          )}
          <ul className="mt-3 space-y-3">
            {data?.incidents.map((i) => (
              <li
                key={`${i.title}-${i.started_at}`}
                className="rounded-2xl bg-white px-6 py-4 shadow-sm ring-1 ring-slate-200"
              >
                <p className="font-semibold text-navy">{i.title}</p>
                <p className="mt-1 text-sm text-muted">
                  {when(i.started_at)} ·{" "}
                  {i.resolved_at ? (
                    <span className="text-teal">
                      Resolved {when(i.resolved_at)}
                    </span>
                  ) : (
                    <span className="font-semibold text-rose-600">Ongoing</span>
                  )}
                </p>
              </li>
            ))}
          </ul>
        </section>

        <p className="mt-10 text-center text-xs text-muted">
          {data ? `Updated ${when(data.updated_at)}. ` : ""}Refreshes every
          minute. Times are in your time zone.
        </p>
      </div>
    </main>
  );
}
