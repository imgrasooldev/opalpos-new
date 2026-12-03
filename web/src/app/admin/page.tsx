"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { AppShell, Card, StatTile, type NavSection } from "@/components/app-shell";
import { Icon } from "@/components/icons";

type Stats = {
  businesses_total: number;
  businesses_active: number;
  businesses_suspended: number;
  users_total: number;
  new_businesses_7d: number;
  new_businesses_30d: number;
  signups_last_14_days: { day: string; count: number }[];
};

type BusinessRow = {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  owner_name: string | null;
  owner_username: string | null;
  users_count: number;
  branches_count: number;
  is_active: boolean;
  created_at: string;
};

type BusinessPage = { items: BusinessRow[]; total: number; page: number; page_size: number };
type Status = "" | "active" | "suspended";

const PAGE_SIZE = 20;

const NAV: NavSection[] = [
  { items: [{ label: "Dashboard", icon: "dashboard", href: "/admin" }] },
  {
    title: "Platform",
    items: [
      { label: "Businesses", icon: "store", href: "/admin#businesses" },
      { label: "Plans", icon: "layers", soon: true },
      { label: "Billing", icon: "card", soon: true },
      { label: "Reports", icon: "chart", soon: true },
    ],
  },
  { title: "System", items: [{ label: "Settings", icon: "settings", soon: true }] },
];

export default function AdminDashboardPage() {
  const router = useRouter();
  const [admin, setAdmin] = useState<{ name: string; email: string } | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [page, setPage] = useState<BusinessPage | null>(null);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<Status>("");
  const [pageNumber, setPageNumber] = useState(1);
  const [savingId, setSavingId] = useState<string | null>(null);

  const getJson = useCallback(
    async <T,>(path: string): Promise<T | null> => {
      const response = await fetch(`/api/admin/${path}`);
      if (response.status === 401) {
        router.replace("/admin/login");
        return null;
      }
      return response.ok ? ((await response.json()) as T) : null;
    },
    [router],
  );

  useEffect(() => {
    getJson<{ name: string; email: string }>("auth/me").then(setAdmin);
    getJson<Stats>("stats").then(setStats);
  }, [getJson]);

  useEffect(() => {
    const query = new URLSearchParams({ page: String(pageNumber), page_size: String(PAGE_SIZE) });
    if (search.trim()) {
      query.set("search", search.trim());
    }
    if (status) {
      query.set("status", status);
    }
    const timer = setTimeout(() => {
      getJson<BusinessPage>(`businesses?${query}`).then(setPage);
    }, 250);
    return () => clearTimeout(timer);
  }, [getJson, search, status, pageNumber]);

  async function toggle(business: BusinessRow) {
    const action = business.is_active ? "Suspend" : "Activate";
    if (!window.confirm(`${action} "${business.name}"?`)) {
      return;
    }
    setSavingId(business.id);
    const response = await fetch(`/api/admin/businesses/${business.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ is_active: !business.is_active }),
    });
    setSavingId(null);
    if (!response.ok) {
      window.alert("Could not save. Please try again.");
      return;
    }
    const updated = (await response.json()) as BusinessRow;
    setPage((current) =>
      current ? { ...current, items: current.items.map((b) => (b.id === updated.id ? updated : b)) } : current,
    );
    getJson<Stats>("stats").then(setStats);
  }

  async function logout() {
    await fetch("/api/admin/logout", { method: "POST" });
    router.replace("/admin/login");
  }

  const pages = page ? Math.max(1, Math.ceil(page.total / PAGE_SIZE)) : 1;
  const days = stats?.signups_last_14_days ?? [];
  const series = days.map((d) => d.count);

  return (
    <AppShell
      badge="Admin"
      nav={NAV}
      active="/admin"
      user={admin ? { name: admin.name, detail: admin.email } : null}
      onLogout={logout}
      title="SaaS Dashboard"
      subtitle="Every shop on OpalPOS, at a glance."
      breadcrumb={["Admin", "Dashboard"]}
      actions={
        <div className="flex gap-3">
          <HeroStat label="New this week" value={stats?.new_businesses_7d} />
          <HeroStat label="New this month" value={stats?.new_businesses_30d} />
        </div>
      }
    >
      <div className="space-y-6">
        <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
          <StatTile label="Businesses" value={stats?.businesses_total} icon="store" series={series} />
          <StatTile label="Active" value={stats?.businesses_active} icon="check" tone="green" />
          <StatTile label="Suspended" value={stats?.businesses_suspended} icon="pause" tone="red" />
          <StatTile label="Users" value={stats?.users_total} icon="users" tone="violet" />
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          <Card
            title="Sign-ups"
            subtitle="New businesses per day, last 14 days"
            className="lg:col-span-2"
            toolbar={
              <span className="rounded-lg bg-accent/10 px-2.5 py-1 text-xs font-semibold text-accent">
                {series.reduce((a, b) => a + b, 0)} in 14 days
              </span>
            }
          >
            <AreaChart days={days} />
          </Card>

          <Card title="Business status" subtitle="Active vs suspended">
            <Donut active={stats?.businesses_active ?? 0} suspended={stats?.businesses_suspended ?? 0} />
          </Card>
        </div>

        <Card
          id="businesses"
          title="Businesses"
          subtitle={page ? `${page.total} in total` : "Loading…"}
          flush
          toolbar={
            <div className="flex w-full gap-2 sm:w-auto">
              <div className="relative min-w-0 flex-1 sm:w-72 sm:flex-none">
                <Icon name="search" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPageNumber(1);
                  }}
                  placeholder="Search name, email, phone, owner"
                  className="h-10 w-full rounded-xl border-0 bg-slate-100 pl-9 pr-3 text-sm outline-none focus:ring-2 focus:ring-accent/30"
                />
              </div>
              <select
                value={status}
                onChange={(e) => {
                  setStatus(e.target.value as Status);
                  setPageNumber(1);
                }}
                className="h-10 rounded-xl border-0 bg-slate-100 px-3 text-sm outline-none"
              >
                <option value="">All</option>
                <option value="active">Active</option>
                <option value="suspended">Suspended</option>
              </select>
            </div>
          }
        >
          <div className="overflow-x-auto">
            <table className="w-full whitespace-nowrap text-left text-sm">
              <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-6 py-3">Business</th>
                  <th className="px-6 py-3">Owner</th>
                  <th className="hidden px-6 py-3 xl:table-cell">Contact</th>
                  <th className="px-6 py-3 text-center">Users</th>
                  <th className="hidden px-6 py-3 text-center xl:table-cell">Branches</th>
                  <th className="hidden px-6 py-3 lg:table-cell">Joined</th>
                  <th className="px-6 py-3">Status</th>
                  <th className="px-6 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {page?.items.map((b) => (
                  <tr key={b.id} className="transition hover:bg-slate-50/80">
                    <td className="px-6 py-4">
                      <div className="flex items-center gap-3">
                        <Avatar name={b.name} />
                        <span className="max-w-48 truncate font-semibold text-slate-800">{b.name}</span>
                      </div>
                    </td>
                    <td className="px-6 py-4">
                      <span className="font-medium text-slate-700">{b.owner_name}</span>
                      {b.owner_username && <div className="text-xs text-slate-400">@{b.owner_username}</div>}
                    </td>
                    <td className="hidden px-6 py-4 text-slate-600 xl:table-cell">
                      {b.email}
                      {b.phone && <div className="text-xs text-slate-400">{b.phone}</div>}
                    </td>
                    <td className="px-6 py-4 text-center font-semibold text-slate-700">{b.users_count}</td>
                    <td className="hidden px-6 py-4 text-center font-semibold text-slate-700 xl:table-cell">{b.branches_count}</td>
                    <td className="hidden px-6 py-4 text-slate-500 lg:table-cell">
                      {new Date(b.created_at).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}
                    </td>
                    <td className="px-6 py-4">
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${
                          b.is_active ? "bg-emerald-50 text-emerald-600" : "bg-rose-50 text-rose-600"
                        }`}
                      >
                        <span className={`h-1.5 w-1.5 rounded-full ${b.is_active ? "bg-emerald-500" : "bg-rose-500"}`} />
                        {b.is_active ? "Active" : "Suspended"}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-right">
                      <button
                        onClick={() => toggle(b)}
                        disabled={savingId === b.id}
                        className={`rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 transition disabled:opacity-50 ${
                          b.is_active
                            ? "text-rose-600 ring-rose-200 hover:bg-rose-50"
                            : "text-emerald-600 ring-emerald-200 hover:bg-emerald-50"
                        }`}
                      >
                        {b.is_active ? "Suspend" : "Activate"}
                      </button>
                    </td>
                  </tr>
                ))}
                {page && page.items.length === 0 && (
                  <tr>
                    <td colSpan={8} className="px-6 py-16 text-center">
                      <Icon name="store" className="mx-auto h-8 w-8 text-slate-300" />
                      <p className="mt-2 text-sm text-slate-400">No businesses found.</p>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between border-t border-slate-100 px-6 py-4 text-sm">
            <span className="text-slate-500">
              Page {pageNumber} of {pages}
            </span>
            <div className="flex gap-2">
              <button
                disabled={pageNumber <= 1}
                onClick={() => setPageNumber((n) => n - 1)}
                className="rounded-lg px-3 py-1.5 font-medium text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                disabled={pageNumber >= pages}
                onClick={() => setPageNumber((n) => n + 1)}
                className="rounded-lg px-3 py-1.5 font-medium text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </Card>
      </div>
    </AppShell>
  );
}

function HeroStat({ label, value }: { label: string; value: number | undefined }) {
  return (
    <div className="rounded-xl bg-white/5 px-4 py-2.5 ring-1 ring-white/10 backdrop-blur">
      <p className="text-[11px] text-slate-400">{label}</p>
      <p className="text-lg font-bold text-white">{value ?? "–"}</p>
    </div>
  );
}

const AVATAR_GRADIENTS = [
  "from-sky-500 to-blue-600",
  "from-violet-500 to-indigo-600",
  "from-pink-500 to-rose-600",
  "from-amber-400 to-orange-500",
  "from-emerald-400 to-teal-600",
];

function Avatar({ name }: { name: string }) {
  const index = [...name].reduce((sum, ch) => sum + ch.charCodeAt(0), 0) % AVATAR_GRADIENTS.length;
  return (
    <span
      className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br text-sm font-bold text-white ${AVATAR_GRADIENTS[index]}`}
    >
      {name[0]?.toUpperCase()}
    </span>
  );
}

/** Smooth area chart with gradient fill; one point per day. */
function AreaChart({ days }: { days: { day: string; count: number }[] }) {
  if (days.length < 2) {
    return <div className="h-56 animate-pulse rounded-xl bg-slate-100" />;
  }
  const width = 640;
  const height = 220;
  const top = 16;
  const bottom = 28;
  const max = Math.max(1, ...days.map((d) => d.count));
  const x = (i: number) => (i / (days.length - 1)) * width;
  const y = (v: number) => top + (1 - v / max) * (height - top - bottom);
  const points = days.map((d, i) => [x(i), y(d.count)] as const);
  const line = points
    .map(([px, py], i) => {
      if (i === 0) {
        return `M${px},${py}`;
      }
      const [qx, qy] = points[i - 1];
      const mid = (qx + px) / 2;
      return `C${mid},${qy} ${mid},${py} ${px},${py}`;
    })
    .join(" ");
  const base = height - bottom;

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="h-auto w-full overflow-visible">
      <defs>
        <linearGradient id="area-fill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#3b82f6" stopOpacity="0.35" />
          <stop offset="1" stopColor="#3b82f6" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="area-line" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#3b82f6" />
          <stop offset="1" stopColor="#ec4899" />
        </linearGradient>
      </defs>
      {[0, 0.5, 1].map((f) => (
        <line key={f} x1="0" x2={width} y1={top + f * (base - top)} y2={top + f * (base - top)} stroke="#e2e8f0" strokeDasharray="4 6" />
      ))}
      <path d={`${line} L${width},${base} L0,${base} Z`} fill="url(#area-fill)" />
      <path d={line} fill="none" stroke="url(#area-line)" strokeWidth="3" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
      {points.map(([px, py], i) => (
        <g key={days[i].day}>
          <circle cx={px} cy={py} r={days[i].count ? 4.5 : 0} fill="#fff" stroke="#6366f1" strokeWidth="2.5" vectorEffect="non-scaling-stroke">
            <title>{`${days[i].day}: ${days[i].count}`}</title>
          </circle>
          <text x={px} y={height - 6} textAnchor="middle" className="fill-slate-400 text-[11px]">
            {days[i].day.slice(8)}
          </text>
        </g>
      ))}
    </svg>
  );
}

/** Ring chart of active vs suspended businesses. */
function Donut({ active, suspended }: { active: number; suspended: number }) {
  const total = active + suspended;
  const r = 52;
  const c = 2 * Math.PI * r;
  const activeShare = total ? active / total : 0;
  return (
    <div className="flex flex-col items-center">
      <div className="relative">
        <svg viewBox="0 0 140 140" className="h-44 w-44 -rotate-90">
          <circle cx="70" cy="70" r={r} fill="none" stroke="#fee2e2" strokeWidth="16" />
          <circle
            cx="70"
            cy="70"
            r={r}
            fill="none"
            stroke="url(#donut-green)"
            strokeWidth="16"
            strokeLinecap="round"
            strokeDasharray={`${activeShare * c} ${c}`}
          />
          <defs>
            <linearGradient id="donut-green" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="#34d399" />
              <stop offset="1" stopColor="#0d9488" />
            </linearGradient>
          </defs>
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-3xl font-extrabold text-slate-900">{total ? Math.round(activeShare * 100) : 0}%</span>
          <span className="text-xs text-slate-400">active</span>
        </div>
      </div>
      <div className="mt-5 grid w-full grid-cols-2 gap-3">
        <div className="rounded-xl bg-emerald-50 px-4 py-3">
          <p className="flex items-center gap-1.5 text-xs font-medium text-emerald-700">
            <span className="h-2 w-2 rounded-full bg-emerald-500" /> Active
          </p>
          <p className="mt-1 text-xl font-bold text-slate-900">{active}</p>
        </div>
        <div className="rounded-xl bg-rose-50 px-4 py-3">
          <p className="flex items-center gap-1.5 text-xs font-medium text-rose-700">
            <span className="h-2 w-2 rounded-full bg-rose-500" /> Suspended
          </p>
          <p className="mt-1 text-xl font-bold text-slate-900">{suspended}</p>
        </div>
      </div>
    </div>
  );
}
