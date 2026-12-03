"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";

import { Icon, type IconName } from "@/components/icons";

/**
 * Login / sign-up layout: the shop photo fills the screen (blurred, warm overlay, drifting smoke),
 * the form sits in a white card on the left and a short pitch with sample cards floats on the right.
 */
export function AuthCard({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer?: { text: string; linkText: string; href: "/login" | "/register" };
}) {
  return (
    <main className="relative isolate flex min-h-screen flex-1 overflow-hidden bg-[#0b0806]">
      <Backdrop />

      <div className="relative z-10 grid w-full lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <div className="flex flex-col px-5 py-6 sm:px-10 lg:px-14 xl:px-20">
          <div className="flex items-center gap-2.5">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent text-lg font-bold text-white shadow-lg shadow-accent/40">
              O
            </span>
            <span className="text-xl font-bold text-white">OpalPOS</span>
          </div>

          <div className="flex flex-1 items-center justify-center py-10 lg:justify-start">
            <div className="w-full max-w-md rounded-3xl bg-white/95 p-7 shadow-2xl shadow-black/40 ring-1 ring-white/40 backdrop-blur-xl sm:p-9">
              <h1 className="text-3xl font-bold tracking-tight text-slate-900">{title}</h1>
              <p className="mt-2 text-sm text-slate-500">{subtitle}</p>
              <div className="mt-7">{children}</div>
              {footer && (
                <p className="mt-7 text-center text-sm text-slate-500">
                  {footer.text}{" "}
                  <Link href={footer.href} className="font-semibold text-accent hover:underline">
                    {footer.linkText}
                  </Link>
                </p>
              )}
            </div>
          </div>

          <p className="text-center text-xs text-white/50 lg:text-left">OpalPOS · Point of sale for smoke &amp; vape shops</p>
        </div>

        <Pitch />
      </div>
    </main>
  );
}

/** Blurred shop photo, warm light and slow smoke. Purely decorative. */
function Backdrop() {
  return (
    <div aria-hidden className="absolute inset-0 -z-0">
      <div
        className="absolute inset-0 scale-110 bg-cover bg-[center_30%] blur-[2px]"
        style={{ backgroundImage: "url(/login-photo.jpg)" }}
      />
      <div className="absolute inset-0 bg-gradient-to-r from-black/85 via-black/45 to-black/15" />
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_70%_20%,rgba(251,146,60,0.28),transparent_55%)]" />
      <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-transparent to-transparent" />

      {[
        { left: "58%", size: 340, delay: "0s", duration: "14s" },
        { left: "72%", size: 420, delay: "4s", duration: "17s" },
        { left: "86%", size: 300, delay: "8s", duration: "15s" },
      ].map((puff) => (
        <span
          key={puff.left}
          className="smoke-puff absolute bottom-[-10%] rounded-full bg-white/25 blur-3xl"
          style={{
            left: puff.left,
            width: puff.size,
            height: puff.size,
            animationDelay: puff.delay,
            animationDuration: puff.duration,
          }}
        />
      ))}
    </div>
  );
}

/** Right side on large screens: headline, three points and floating sample cards. */
function Pitch() {
  return (
    <div className="relative hidden flex-col justify-center px-10 py-16 lg:flex xl:px-20">
      <span className="inline-flex w-fit items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-amber-200 ring-1 ring-white/15 backdrop-blur">
        <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-amber-400" />
        Smoke &amp; vape shops
      </span>
      <h2 className="mt-5 max-w-lg text-5xl font-bold leading-[1.1] tracking-tight text-white">
        Every puff,
        <br />
        every sale,{" "}
        <span className="bg-gradient-to-r from-amber-300 via-orange-400 to-rose-400 bg-clip-text text-transparent">
          counted.
        </span>
      </h2>
      <ul className="mt-7 space-y-3">
        {["Fast billing at the counter", "Flavours, strengths and sizes in one list", "Low-stock alerts before you run out"].map(
          (text) => (
            <li key={text} className="flex items-center gap-3 text-white/80">
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-amber-400/20 text-amber-300">
                <Icon name="check" className="h-3.5 w-3.5" />
              </span>
              {text}
            </li>
          ),
        )}
      </ul>

      <div className="relative mt-12 h-56 max-w-lg">
        <GlassCard className="float-slow absolute left-0 top-0 w-72">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs text-white/60">Today&apos;s sales</p>
              <p className="mt-1 text-2xl font-bold text-white">Rs 48,250</p>
            </div>
            <span className="rounded-md bg-emerald-400/20 px-2 py-1 text-xs font-semibold text-emerald-300">+12%</span>
          </div>
          <div className="mt-4 flex h-14 items-end gap-1.5">
            {[35, 55, 40, 70, 50, 85, 65, 95].map((h, i) => (
              <div
                key={i}
                className="flex-1 rounded-t bg-gradient-to-t from-orange-500/60 to-amber-300/90"
                style={{ height: `${h}%` }}
              />
            ))}
          </div>
        </GlassCard>

        <GlassCard className="float-fast absolute right-0 top-6 w-60">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-400/20 text-emerald-300">
              <Icon name="cart" className="h-[18px] w-[18px]" />
            </span>
            <div>
              <p className="text-sm font-semibold text-white">New sale · Rs 2,450</p>
              <p className="text-xs text-white/60">Counter 1 · just now</p>
            </div>
          </div>
        </GlassCard>

        <GlassCard className="float-slow absolute bottom-0 right-10 w-64 [animation-delay:1.5s]">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-rose-400/20 text-rose-300">
              <Icon name="box" className="h-[18px] w-[18px]" />
            </span>
            <div>
              <p className="text-sm font-semibold text-white">Low stock · Mint 50mg</p>
              <p className="text-xs text-white/60">3 left · reorder soon</p>
            </div>
          </div>
        </GlassCard>
      </div>
      <p className="mt-4 text-[11px] text-white/40">Sample figures</p>
    </div>
  );
}

function GlassCard({ className = "", children }: { className?: string; children: ReactNode }) {
  return (
    <div className={`rounded-2xl bg-white/10 p-4 shadow-xl shadow-black/30 ring-1 ring-white/15 backdrop-blur-md ${className}`}>
      {children}
    </div>
  );
}

export function Field({
  label,
  name,
  type = "text",
  required = false,
  autoComplete,
  icon,
  placeholder,
}: {
  label: string;
  name: string;
  type?: string;
  required?: boolean;
  autoComplete?: string;
  icon?: IconName;
  placeholder?: string;
}) {
  const [show, setShow] = useState(false);
  const isPassword = type === "password";

  return (
    <label className="block">
      <span className="text-sm font-semibold text-slate-700">{label}</span>
      <span className="relative mt-1.5 block">
        {icon && (
          <Icon name={icon} className="pointer-events-none absolute left-3.5 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-slate-400" />
        )}
        <input
          name={name}
          type={isPassword && show ? "text" : type}
          required={required}
          autoComplete={autoComplete}
          placeholder={placeholder}
          className={`h-12 w-full rounded-xl border border-slate-200 bg-slate-50 text-[15px] text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-accent focus:bg-white focus:ring-4 focus:ring-accent/10 ${
            icon ? "pl-11" : "pl-4"
          } ${isPassword ? "pr-12" : "pr-4"}`}
        />
        {isPassword && (
          <button
            type="button"
            onClick={() => setShow((value) => !value)}
            className="absolute right-2 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-lg text-slate-400 hover:bg-slate-100 hover:text-slate-600"
            aria-label={show ? "Hide password" : "Show password"}
          >
            <Icon name={show ? "eyeOff" : "eye"} className="h-[18px] w-[18px]" />
          </button>
        )}
      </span>
    </label>
  );
}

export function SubmitButton({ busy, children }: { busy: boolean; children: ReactNode }) {
  return (
    <button
      type="submit"
      disabled={busy}
      className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-accent font-semibold text-white shadow-lg shadow-accent/25 transition hover:bg-accent/90 disabled:opacity-60"
    >
      {busy && <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />}
      {busy ? "Please wait…" : children}
    </button>
  );
}

export function ErrorMessage({ message }: { message: string | null }) {
  if (!message) {
    return null;
  }
  return (
    <p className="rounded-xl border border-red-100 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
      {message}
    </p>
  );
}
