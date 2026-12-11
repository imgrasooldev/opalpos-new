"use client";

import { useParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";

import { ageOn, typePhone } from "@/lib/customers";

type Info = { name: string; enabled: boolean };

export default function JoinPage() {
  return (
    <Suspense>
      <JoinView />
    </Suspense>
  );
}

const FIELD =
  "mt-1.5 h-12 w-full rounded-xl border border-slate-200 bg-white px-3 text-base text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";

function JoinView() {
  const { slug } = useParams<{ slug: string }>();
  const [info, setInfo] = useState<Info | null | "missing">(null);
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  useEffect(() => {
    let live = true;
    fetch(`/api/join/${slug}`)
      .then(async (r) => {
        if (!live) return;
        setInfo(r.ok ? ((await r.json()) as Info) : "missing");
      })
      .catch(() => live && setInfo("missing"));
    return () => {
      live = false;
    };
  }, [slug]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (k: string) => String(form.get(k) ?? "").trim();
    const birthday = text("birthday");
    if (!phone.trim() && !email.trim()) {
      setError("Give your phone number or your email.");
      return;
    }
    if (birthday && ageOn(birthday) < 21) {
      setError("Sorry, you must be 21 or older to join.");
      return;
    }
    setBusy(true);
    setError(null);
    const response = await fetch(`/api/join/${slug}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        first_name: text("first_name"),
        last_name: text("last_name") || null,
        phone: phone.trim() || null,
        email: email.trim() || null,
        birthday,
        sms_marketing: form.get("sms") === "on" && Boolean(phone.trim()),
        email_marketing: form.get("emails") === "on" && Boolean(email.trim()),
        website: text("website") || null,
      }),
    });
    setBusy(false);
    if (response.ok) {
      setDone(true);
      return;
    }
    const body = (await response.json().catch(() => null)) as {
      error?: { message?: string };
      detail?: { msg?: string }[];
    } | null;
    setError(
      body?.error?.message ??
        body?.detail?.[0]?.msg?.replace(/^Value error, /, "") ??
        "Something went wrong. Please try again.",
    );
  }

  const shopName = info && info !== "missing" ? info.name : "";

  return (
    <main className="flex min-h-screen flex-1 justify-center bg-slate-50 px-4 py-8">
      <div className="w-full max-w-md">
        {info === null ? (
          <div className="h-96 animate-pulse rounded-3xl bg-white" />
        ) : info === "missing" || !info.enabled ? (
          <div className="rounded-3xl bg-white p-8 text-center shadow-sm">
            <p className="text-lg font-bold text-navy">
              {info === "missing" ? "Store not found" : `${info.name}`}
            </p>
            <p className="mt-2 text-sm text-muted">
              {info === "missing"
                ? "Check the link or scan the code again."
                : "This store isn't taking sign-ups online right now. Ask at the counter."}
            </p>
          </div>
        ) : done ? (
          <div className="rounded-3xl bg-white p-8 text-center shadow-sm">
            <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-teal/10 text-2xl text-teal">
              ✓
            </span>
            <p className="mt-4 text-xl font-bold text-navy">You&apos;re in!</p>
            <p className="mt-2 text-sm text-muted">
              Thanks for joining {shopName}. Give your phone number at checkout
              so your visits count.
            </p>
          </div>
        ) : (
          <form
            onSubmit={submit}
            className="space-y-4 rounded-3xl bg-white p-6 shadow-sm sm:p-8"
          >
            <div className="text-center">
              <p className="text-xs font-semibold uppercase tracking-widest text-muted">
                {shopName}
              </p>
              <h1 className="mt-1 text-2xl font-extrabold text-navy">
                Join our list
              </h1>
              <p className="mt-1 text-sm text-muted">
                Deals, new arrivals and a birthday treat. 21+ only.
              </p>
            </div>
            {error && (
              <p
                role="alert"
                className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700"
              >
                {error}
              </p>
            )}
            <div className="grid grid-cols-2 gap-3">
              <label className="block">
                <span className="text-xs font-semibold text-muted">
                  First name
                </span>
                <input
                  name="first_name"
                  required
                  maxLength={80}
                  autoComplete="given-name"
                  className={FIELD}
                />
              </label>
              <label className="block">
                <span className="text-xs font-semibold text-muted">
                  Last name
                </span>
                <input
                  name="last_name"
                  maxLength={80}
                  autoComplete="family-name"
                  className={FIELD}
                />
              </label>
            </div>
            <label className="block">
              <span className="text-xs font-semibold text-muted">
                Mobile phone
              </span>
              <input
                type="tel"
                name="phone"
                maxLength={30}
                inputMode="tel"
                autoComplete="tel"
                value={phone}
                onChange={(e) => setPhone(typePhone(e.target.value))}
                placeholder="(212) 555-0123"
                className={FIELD}
              />
            </label>
            <label className="block">
              <span className="text-xs font-semibold text-muted">Email</span>
              <input
                type="email"
                name="email"
                maxLength={254}
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className={FIELD}
              />
            </label>
            <label className="block">
              <span className="text-xs font-semibold text-muted">Birthday</span>
              <input
                type="date"
                name="birthday"
                min="1900-01-01"
                required
                autoComplete="bday"
                max={new Date().toISOString().slice(0, 10)}
                className={FIELD}
              />
            </label>
            {/* Hidden from people; bots fill it in. */}
            <input
              name="website"
              tabIndex={-1}
              autoComplete="off"
              aria-hidden="true"
              className="absolute -left-[9999px] h-0 w-0 opacity-0"
            />
            <label className="flex items-start gap-3 rounded-xl bg-slate-50 p-3">
              <input
                type="checkbox"
                name="sms"
                disabled={!phone.trim()}
                className="mt-1 h-5 w-5 shrink-0 accent-[#3056d3]"
              />
              <span className="text-xs text-muted">
                <span className="block text-sm font-semibold text-navy">
                  Text me deals
                </span>
                I agree to get recurring marketing texts from {shopName} at this
                number. Agreeing isn&apos;t needed to buy anything. Msg &amp;
                data rates may apply. Reply STOP to stop, HELP for help.
              </span>
            </label>
            <label className="flex items-start gap-3 rounded-xl bg-slate-50 p-3">
              <input
                type="checkbox"
                name="emails"
                disabled={!email.trim()}
                className="mt-1 h-5 w-5 shrink-0 accent-[#3056d3]"
              />
              <span className="text-xs text-muted">
                <span className="block text-sm font-semibold text-navy">
                  Email me deals
                </span>
                News and offers from {shopName}. Unsubscribe any time.
              </span>
            </label>
            <button
              type="submit"
              disabled={busy}
              className="h-12 w-full rounded-xl bg-accent text-base font-semibold text-white shadow-lg shadow-accent/30 disabled:opacity-60"
            >
              {busy ? "Joining…" : "Join"}
            </button>
            <p className="text-center text-[11px] text-slate-400">
              Your details stay with {shopName} and are never sold.
            </p>
          </form>
        )}
      </div>
    </main>
  );
}
