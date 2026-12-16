"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { dayLabel, type Move } from "@/lib/staff";

export default function TransfersPage() {
  return (
    <Suspense>
      <Transfers />
    </Suspense>
  );
}

function Transfers() {
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const person = useSearchParams().get("user");
  const [moves, setMoves] = useState<Move[] | null>(null);
  const canView = can(me, "users.view");
  const canEdit = can(me, "users.edit");
  const path = person ? `team/transfers?user_id=${person}` : "team/transfers";

  const load = useCallback(async () => {
    const { data } = await request<Move[]>("GET", path);
    setMoves(data ?? []);
  }, [request, path]);

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    request<Move[]>("GET", path).then(
      ({ data }) => live && setMoves(data ?? []),
    );
    return () => {
      live = false;
    };
  }, [me, canView, request, path]);

  async function cancel(move: Move) {
    const ok = await feedback.confirm({
      title: `Cancel ${move.user_name}'s transfer?`,
      message: `They stay where they are instead of moving to ${move.to_place}.`,
      confirmLabel: "Cancel transfer",
      danger: true,
    });
    if (!ok) return;
    const { error } = await request("POST", `team/transfers/${move.id}/cancel`);
    if (error) feedback.toast(error, "error");
    else await load();
  }

  const name = person && moves?.[0]?.user_name;

  return (
    <ShopShell
      shop={shop}
      active="/users/transfers"
      title={name ? `${name}'s transfers` : "Transfers"}
      subtitle="Who moved between locations and departments, when, why and who did it. Transfer someone from the Users page."
      breadcrumb={["Home", "User management", "Transfers"]}
    >
      {me && !canView ? (
        <NoAccess what="transfers" />
      ) : (
        <Card flush>
          {person && (
            <div className="border-b border-slate-100 px-6 py-3 text-sm">
              <Link
                href="/users/transfers"
                className="font-semibold text-accent hover:underline"
              >
                Show everyone
              </Link>
            </div>
          )}
          <ul className="divide-y divide-slate-100">
            {moves === null && (
              <li className="px-6 py-6">
                <div className="h-10 animate-pulse rounded-xl bg-slate-100" />
              </li>
            )}
            {moves?.length === 0 && (
              <li className="px-6 py-12 text-center text-sm text-muted">
                No transfers yet. Use Transfer next to a person on the Users
                page.
              </li>
            )}
            {moves?.map((m) => (
              <li
                key={m.id}
                className="flex flex-wrap items-start gap-x-4 gap-y-2 px-6 py-4 text-sm"
              >
                <div className="min-w-0 flex-1">
                  <p className="font-semibold text-navy">
                    {m.user_name}
                    <span className="font-normal text-muted">
                      {m.from_place
                        ? ` · ${m.from_place} → ${m.to_place}`
                        : ` · to ${m.to_place}`}
                    </span>
                  </p>
                  <p className="mt-0.5 text-xs text-muted">
                    {m.status === "scheduled" ? "From " : ""}
                    {dayLabel(m.effective_on)}
                    {m.by_name && ` · by ${m.by_name}`}
                    {m.keep_access && " · kept access to the old location"}
                    {m.reason && ` · ${m.reason}`}
                  </p>
                  {m.held_reason && (
                    <p className="mt-1 text-xs text-amber-700">
                      Waiting: {m.held_reason}
                    </p>
                  )}
                </div>
                <div className="flex items-center gap-3">
                  <span
                    className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                      m.status === "done"
                        ? "bg-teal/10 text-teal"
                        : m.status === "scheduled"
                          ? "bg-amber-50 text-amber-700"
                          : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {m.status === "done"
                      ? "Done"
                      : m.status === "scheduled"
                        ? "Scheduled"
                        : "Cancelled"}
                  </span>
                  {canEdit && m.status === "scheduled" && (
                    <button
                      onClick={() => cancel(m)}
                      className="text-sm font-semibold text-muted hover:text-rose-600"
                    >
                      Cancel
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </ShopShell>
  );
}
