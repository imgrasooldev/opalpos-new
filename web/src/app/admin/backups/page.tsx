"use client";

import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";

import { AdminShell, downloadAdmin, timeAgo, useAdmin } from "../admin-kit";
import { ShopPicker, type ShopRef } from "../shop-picker";

type Entry = {
  id: string;
  admin_name: string;
  business_name: string | null;
  detail: string | null;
  created_at: string;
};

const INCLUDED = [
  "Shops, branches and settings",
  "Items, categories, brands, prices and stock",
  "Customers and groups",
  "Staff, roles, registers, drawers and time clock",
  "Plans, bills, payments and support tickets",
];

const LEFT_OUT = [
  "Passwords and PINs",
  "Two-step secrets and recovery codes",
  "Sign-in and register pairing tokens",
];

const buttonClass =
  "inline-flex h-11 items-center gap-2 rounded-xl bg-accent px-5 text-sm font-semibold text-white shadow-sm transition hover:bg-accent/90 disabled:cursor-not-allowed disabled:opacity-50";

export default function BackupsPage() {
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const [shop, setShop] = useState<ShopRef[]>([]);
  const [busy, setBusy] = useState<"" | "all" | "shop">("");
  const [recent, setRecent] = useState<Entry[] | null>(null);
  const [version, setVersion] = useState(0);
  const allowed = admin?.role === "super_admin";

  useEffect(() => {
    if (!allowed) return;
    let active = true;
    getJson<{ items: Entry[] }>(
      "audit-log?action=downloaded_backup&page=1&sort=-when",
    ).then((page) => {
      if (active) setRecent(page?.items.slice(0, 8) ?? []);
    });
    return () => {
      active = false;
    };
  }, [allowed, getJson, version]);

  async function download(kind: "all" | "shop") {
    const path =
      kind === "all" ? "backups/all" : `businesses/${shop[0]?.id}/backup`;
    if (kind === "shop" && !shop[0]) return;
    setBusy(kind);
    const error = await downloadAdmin(path);
    setBusy("");
    feedback.toast(error ?? "Backup downloaded.", error ? "error" : "success");
    if (!error) setVersion((v) => v + 1);
  }

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/backups"
      title="Backups"
      subtitle="Download a copy of every shop, or of one shop."
      breadcrumb={["Admin", "System", "Backups"]}
    >
      {admin && !allowed ? (
        <Card>
          <p className="text-sm text-muted">
            Only super admins can download backups.
          </p>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-6 lg:col-span-2">
            <Card>
              <div className="flex items-start gap-4">
                <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent">
                  <Icon name="database" className="h-5 w-5" />
                </span>
                <div className="min-w-0 flex-1">
                  <h2 className="text-base font-bold text-navy">
                    Full backup: all shops
                  </h2>
                  <p className="mt-1 text-sm text-muted">
                    Every shop and the platform&apos;s own data (plans, bills,
                    admins, settings) in one ZIP file.
                  </p>
                  <button
                    type="button"
                    onClick={() => download("all")}
                    disabled={busy !== ""}
                    className={`${buttonClass} mt-4`}
                  >
                    <Icon name="download" className="h-4 w-4" />
                    {busy === "all" ? "Making backup…" : "Download full backup"}
                  </button>
                </div>
              </div>
            </Card>

            <Card>
              <div className="flex items-start gap-4">
                <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-teal/10 text-teal">
                  <Icon name="store" className="h-5 w-5" />
                </span>
                <div className="min-w-0 flex-1">
                  <h2 className="text-base font-bold text-navy">One shop</h2>
                  <p className="mt-1 text-sm text-muted">
                    All data of one shop only. Also on each business page.
                  </p>
                  <div className="mt-4 flex flex-wrap items-end gap-3">
                    <div className="min-w-64 flex-1">
                      <ShopPicker
                        label="Shop"
                        value={shop}
                        onChange={setShop}
                        getJson={getJson}
                      />
                    </div>
                    <button
                      type="button"
                      onClick={() => download("shop")}
                      disabled={busy !== "" || !shop[0]}
                      className={buttonClass}
                    >
                      <Icon name="download" className="h-4 w-4" />
                      {busy === "shop"
                        ? "Making backup…"
                        : "Download shop backup"}
                    </button>
                  </div>
                </div>
              </div>
            </Card>

            <Card flush>
              <div className="border-b border-slate-100 px-6 py-4">
                <h2 className="text-base font-bold text-navy">
                  Recent downloads
                </h2>
              </div>
              {recent === null ? (
                <p className="px-6 py-5 text-sm text-muted">Loading…</p>
              ) : recent.length === 0 ? (
                <p className="px-6 py-5 text-sm text-muted">
                  No backups downloaded yet.
                </p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {recent.map((entry) => (
                    <li
                      key={entry.id}
                      className="flex flex-wrap items-center justify-between gap-2 px-6 py-3 text-sm"
                    >
                      <span className="min-w-0">
                        <span className="font-semibold text-navy">
                          {entry.business_name ?? "All shops"}
                        </span>
                        <span className="block text-xs text-muted">
                          {entry.detail}
                        </span>
                      </span>
                      <span className="text-xs text-muted">
                        {entry.admin_name} · {timeAgo(entry.created_at)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>

          <div className="space-y-6">
            <Card>
              <h2 className="text-base font-bold text-navy">
                What&apos;s in a backup
              </h2>
              <ul className="mt-3 space-y-2 text-sm text-navy">
                {INCLUDED.map((line) => (
                  <li key={line} className="flex gap-2">
                    <Icon
                      name="check"
                      className="mt-0.5 h-4 w-4 shrink-0 text-teal"
                    />
                    {line}
                  </li>
                ))}
              </ul>
              <p className="mt-4 text-xs font-semibold uppercase tracking-wide text-muted">
                Never included
              </p>
              <ul className="mt-2 space-y-2 text-sm text-muted">
                {LEFT_OUT.map((line) => (
                  <li key={line} className="flex gap-2">
                    <Icon name="lock" className="mt-0.5 h-4 w-4 shrink-0" />
                    {line}
                  </li>
                ))}
              </ul>
              <p className="mt-4 text-xs text-muted">
                ZIP with one file per table (JSON Lines), a manifest and a
                README. Every download is in the audit log.
              </p>
            </Card>
            <Card>
              <h2 className="text-base font-bold text-navy">
                Automatic server backup
              </h2>
              <p className="mt-2 text-sm text-muted">
                The whole database is also backed up on the server every night
                at 3:30 AM UTC and kept for 14 days. That copy is used to
                restore the server.
              </p>
            </Card>
          </div>
        </div>
      )}
    </AdminShell>
  );
}
