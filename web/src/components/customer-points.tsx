"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import type { useShop } from "@/components/shop-shell";
import type { ShopAddon } from "@/lib/addons";
import { money } from "@/lib/catalog";

type Entry = {
  id: string;
  created_at: string;
  kind: "earn" | "spend" | "return" | "adjust";
  points: number;
  balance: number;
  note: string | null;
  sale_id: string | null;
  sale_code: string | null;
  by: string | null;
};

type Points = {
  points: number;
  rewards: number;
  value: string;
  entries: Entry[];
};

const KIND: Record<Entry["kind"], string> = {
  earn: "Earned",
  spend: "Used",
  return: "Returned items",
  adjust: "Changed by hand",
};

/** A customer's reward points, their history, and a fix by hand (customers.edit). */
export function CustomerPointsCard({
  customerId,
  request,
  canEdit,
}: {
  customerId: string;
  request: ReturnType<typeof useShop>["request"];
  canEdit: boolean;
}) {
  const feedback = useFeedback();
  const [data, setData] = useState<Points | null>(null);
  const [usable, setUsable] = useState<boolean | null>(null);
  const [adding, setAdding] = useState(false);
  const [points, setPoints] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const [p, a] = await Promise.all([
      request<Points>("GET", `customers/${customerId}/points`),
      request<ShopAddon[]>("GET", "addons"),
    ]);
    setData(p.data);
    setUsable(a.data?.find((x) => x.code === "rewards")?.usable ?? false);
  }, [request, customerId]);

  useEffect(() => {
    const id = setTimeout(load, 0);
    return () => clearTimeout(id);
  }, [load]);

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    const result = await request<Points>(
      "POST",
      `customers/${customerId}/points`,
      { points: Number(points), note },
    );
    setBusy(false);
    if (!result.data) {
      feedback.toast(result.error ?? "Couldn't save", "error");
      return;
    }
    setData(result.data);
    setAdding(false);
    setPoints("");
    setNote("");
    feedback.toast("Points saved");
  }

  // Nothing to show for a shop without the add-on and no history.
  if (usable === false && (!data || data.entries.length === 0)) return null;

  return (
    <Card
      title="Reward points"
      toolbar={
        canEdit &&
        usable && (
          <button
            onClick={() => setAdding((v) => !v)}
            className="text-xs font-semibold text-accent hover:underline"
          >
            Add or take off
          </button>
        )
      }
    >
      {!data ? (
        <div className="h-16 animate-pulse rounded-xl bg-slate-100" />
      ) : (
        <div className="space-y-4">
          <div className="flex items-baseline gap-3">
            <span className="text-3xl font-bold tabular-nums text-navy">
              {data.points.toLocaleString("en-US")}
            </span>
            <span className="text-sm text-muted">
              points · worth {money(data.value)}
            </span>
          </div>
          {adding && (
            <form
              onSubmit={save}
              className="flex flex-wrap items-end gap-2 rounded-xl bg-slate-50 p-3"
            >
              <label className="block w-28 text-xs font-semibold text-muted">
                Points (+ or -)
                <input
                  autoFocus
                  required
                  inputMode="numeric"
                  value={points}
                  onChange={(e) =>
                    setPoints(e.target.value.replace(/[^\d-]/g, ""))
                  }
                  className="mt-1 h-10 w-full rounded-lg border border-slate-200 bg-white px-2 text-sm text-navy"
                />
              </label>
              <label className="block min-w-40 flex-1 text-xs font-semibold text-muted">
                Why
                <input
                  required
                  minLength={2}
                  maxLength={200}
                  value={note}
                  placeholder="e.g. Birthday gift"
                  onChange={(e) => setNote(e.target.value)}
                  className="mt-1 h-10 w-full rounded-lg border border-slate-200 bg-white px-2 text-sm text-navy"
                />
              </label>
              <button
                disabled={busy || !Number(points)}
                className="h-10 rounded-lg bg-accent px-4 text-sm font-semibold text-white disabled:opacity-50"
              >
                Save
              </button>
            </form>
          )}
          {data.entries.length === 0 ? (
            <p className="text-sm text-muted">
              No points yet. Add this customer to a sale to start earning.
            </p>
          ) : (
            <ul className="divide-y divide-slate-100 text-sm">
              {data.entries.slice(0, 20).map((e) => (
                <li key={e.id} className="flex items-center gap-3 py-2">
                  <div className="min-w-0 flex-1">
                    <p className="text-navy">
                      {KIND[e.kind]}
                      {e.sale_id && e.sale_code && (
                        <>
                          {" "}
                          ·{" "}
                          <Link
                            href={`/sales/${e.sale_id}`}
                            className="text-accent hover:underline"
                          >
                            {e.sale_code}
                          </Link>
                        </>
                      )}
                    </p>
                    <p className="text-xs text-muted">
                      {new Date(e.created_at).toLocaleDateString("en-US", {
                        month: "short",
                        day: "numeric",
                        year: "numeric",
                      })}
                      {e.by && ` · ${e.by}`}
                      {e.note && ` · ${e.note}`}
                    </p>
                  </div>
                  <span
                    className={`font-semibold tabular-nums ${e.points > 0 ? "text-teal" : "text-rose-600"}`}
                  >
                    {e.points > 0 ? "+" : ""}
                    {e.points}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Card>
  );
}
