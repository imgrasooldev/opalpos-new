"use client";

import { useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";

/** Owner: download everything about the shop as a ZIP of CSV files. */
export function DownloadDataCard() {
  const feedback = useFeedback();
  const [busy, setBusy] = useState(false);

  async function download() {
    setBusy(true);
    try {
      const response = await fetch("/api/shop/business/export");
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        feedback.toast(body?.error?.message ?? "Could not download. Please try again.", "error");
        return;
      }
      const name =
        /filename="([^"]+)"/.exec(response.headers.get("content-disposition") ?? "")?.[1] ??
        "opalpos-data.zip";
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = name;
      link.click();
      URL.revokeObjectURL(url);
    } catch {
      feedback.toast("Cannot reach the server. Check your connection.", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Your data" subtitle="A copy of everything, any time">
      <p className="text-sm text-muted">
        Shop details, branches, staff, support tickets and OpalPOS bills, as
        spreadsheet (CSV) files in one ZIP.
      </p>
      <button
        type="button"
        onClick={download}
        disabled={busy}
        className="mt-4 h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-50"
      >
        {busy ? "Preparing…" : "Download your data"}
      </button>
    </Card>
  );
}
