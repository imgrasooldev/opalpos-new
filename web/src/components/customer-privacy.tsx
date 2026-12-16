"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";

/** Customer page: a customer's "right to know" and "right to delete" requests (CCPA). */
export function CustomerPrivacyCard({
  id,
  name,
}: {
  id: string;
  name: string;
}) {
  const feedback = useFeedback();
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  async function download() {
    setBusy(true);
    try {
      const response = await fetch(`/api/shop/customers/${id}/privacy-export`);
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        feedback.toast(body?.error?.message ?? "Could not download.", "error");
        return;
      }
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = "customer-data.json";
      link.click();
      URL.revokeObjectURL(url);
      feedback.toast("Downloaded. Send this file to the customer.");
    } catch {
      feedback.toast(
        "Cannot reach the server. Check your connection.",
        "error",
      );
    } finally {
      setBusy(false);
    }
  }

  async function erase() {
    const ok = await feedback.confirm({
      title: `Delete all of ${name}'s personal data?`,
      message:
        "Use this when the customer asks you to delete their data. Their name, contact details, notes and consent are deleted for good, and the request is recorded (without their details). This can't be undone.",
      confirmLabel: "Delete their data",
      danger: true,
    });
    if (!ok) return;
    setBusy(true);
    const response = await fetch(`/api/shop/customers/${id}/privacy-delete`, {
      method: "POST",
    }).catch(() => null);
    setBusy(false);
    if (!response?.ok) {
      const body = await response?.json().catch(() => null);
      feedback.toast(body?.error?.message ?? "Could not delete.", "error");
      return;
    }
    feedback.toast("Their data was deleted and the request recorded.");
    router.push("/customers");
  }

  return (
    <Card
      title="Privacy request"
      subtitle="When the customer asks about their data"
    >
      <div className="space-y-3 text-sm">
        <button
          type="button"
          onClick={download}
          disabled={busy}
          className="w-full rounded-xl px-3 py-2 text-left font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-50"
        >
          Download their data
          <span className="block text-xs font-normal text-muted">
            A file with everything kept about them.
          </span>
        </button>
        <button
          type="button"
          onClick={erase}
          disabled={busy}
          className="w-full rounded-xl px-3 py-2 text-left font-semibold text-rose-600 ring-1 ring-rose-100 hover:bg-rose-50 disabled:opacity-50"
        >
          Delete their personal data
          <span className="block text-xs font-normal text-muted">
            For good. The request is recorded.
          </span>
        </button>
        <Link
          href="/customers/privacy"
          className="block text-xs font-semibold text-accent hover:underline"
        >
          Past privacy requests
        </Link>
      </div>
    </Card>
  );
}
