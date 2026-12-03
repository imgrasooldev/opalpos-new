"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

type Me = { id: string; name: string; email: string | null; phone: string | null; role: string };

export default function DashboardPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);

  useEffect(() => {
    let active = true;
    fetch("/api/auth/me")
      .then(async (response) => {
        if (response.status === 401) {
          router.replace("/login");
          return;
        }
        const user = (await response.json()) as Me;
        if (active) {
          setMe(user);
        }
      })
      .catch(() => router.replace("/login"));
    return () => {
      active = false;
    };
  }, [router]);

  async function logout() {
    await fetch("/api/auth/logout", { method: "POST" });
    router.replace("/login");
  }

  return (
    <div className="flex flex-1 flex-col">
      <header className="flex items-center justify-between bg-brand px-6 py-4 text-white">
        <span className="text-lg font-bold">OpalPOS</span>
        <button onClick={logout} className="rounded-lg bg-white/15 px-3 py-1.5 text-sm hover:bg-white/25">
          Log out
        </button>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-10">
        {me ? (
          <>
            <h1 className="text-2xl font-bold text-brand">Welcome, {me.name}</h1>
            <p className="mt-1 text-slate-500">
              Role: <span className="font-medium capitalize">{me.role}</span> · {me.email ?? me.phone}
            </p>
            <p className="mt-8 rounded-xl bg-white p-6 text-slate-600 shadow-sm ring-1 ring-black/5">
              Dashboard cards come in the next milestones.
            </p>
          </>
        ) : (
          <p className="text-slate-500">Loading…</p>
        )}
      </main>
    </div>
  );
}
