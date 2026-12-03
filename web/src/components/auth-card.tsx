"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";

import { Icon, type IconName } from "@/components/icons";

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
    <main className="flex min-h-screen flex-1 bg-white">
      <div className="flex w-full flex-col px-6 py-8 sm:px-12 lg:w-[46%] lg:px-16 xl:px-24">
        <div className="flex items-center gap-2.5">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent text-lg font-bold text-white shadow-lg shadow-accent/30">
            O
          </span>
          <span className="text-xl font-bold text-slate-900">OpalPOS</span>
        </div>

        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-10">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">{title}</h1>
          <p className="mt-2 text-sm text-slate-500">{subtitle}</p>
          <div className="mt-8">{children}</div>
          {footer && (
            <p className="mt-8 text-center text-sm text-slate-500">
              {footer.text}{" "}
              <Link href={footer.href} className="font-semibold text-accent hover:underline">
                {footer.linkText}
              </Link>
            </p>
          )}
        </div>

        <p className="text-center text-xs text-slate-400 lg:text-left">OpalPOS · Point of sale for every shop</p>
      </div>

      <BrandPanel />
    </main>
  );
}

/** Right side on large screens: short pitch and a small preview of the dashboard. */
function BrandPanel() {
  return (
    <div className="relative hidden flex-1 overflow-hidden bg-sidebar lg:flex lg:items-center lg:justify-center lg:p-12">
      <div className="absolute -right-32 -top-32 h-[28rem] w-[28rem] rounded-full bg-accent/25 blur-3xl" />
      <div className="absolute -bottom-40 -left-20 h-[28rem] w-[28rem] rounded-full bg-brand/40 blur-3xl" />
      <div
        className="absolute inset-0 opacity-[0.07]"
        style={{
          backgroundImage: "radial-gradient(circle, white 1px, transparent 1px)",
          backgroundSize: "22px 22px",
        }}
      />

      <div className="relative w-full max-w-md">
        <h2 className="text-4xl font-bold leading-tight text-white">
          Run your shop
          <br />
          from one place
        </h2>
        <ul className="mt-6 space-y-3">
          {["Fast billing at the counter", "Stock that updates itself", "Reports for every branch"].map((text) => (
            <li key={text} className="flex items-center gap-3 text-slate-300">
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-accent/20 text-accent">
                <Icon name="check" className="h-3.5 w-3.5" />
              </span>
              {text}
            </li>
          ))}
        </ul>

        <div className="mt-10 rounded-2xl bg-white/[0.06] p-5 ring-1 ring-white/10 backdrop-blur">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs text-slate-400">Today&apos;s sales</p>
              <p className="mt-1 text-2xl font-bold text-white">Rs 48,250</p>
            </div>
            <span className="rounded-md bg-emerald-400/15 px-2 py-1 text-xs font-semibold text-emerald-300">
              +12%
            </span>
          </div>
          <div className="mt-5 flex h-20 items-end gap-2">
            {[35, 55, 40, 70, 50, 85, 65, 95].map((h, i) => (
              <div key={i} className="flex-1 rounded-t bg-accent/80" style={{ height: `${h}%`, opacity: 0.45 + i * 0.07 }} />
            ))}
          </div>
          <p className="mt-3 text-[11px] text-slate-500">Sample figures</p>
        </div>
      </div>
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
