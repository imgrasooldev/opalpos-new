"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";

import { Icon, type IconName } from "@/components/icons";
import { Logo } from "@/components/logo";

/**
 * Login / sign-up layout: white form side with a soft blue glow; on large screens the shop photo
 * sits on the right under a navy tint, with the pitch and two sample cards.
 */
export function AuthCard({
  title,
  subtitle,
  children,
  footer,
  tab,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer?: {
    text: string;
    linkText: string;
    href:
      | "/login"
      | "/register"
      | "/forgot-password"
      | "/admin/login"
      | "/admin/forgot-password";
  };
  tab?: "login" | "register";
}) {
  return (
    <main className="flex min-h-screen flex-1 bg-white">
      <div className="relative flex w-full flex-col bg-[radial-gradient(900px_400px_at_0%_0%,#e9efff,transparent_60%)] px-6 py-7 sm:px-12 lg:w-[46%] lg:px-16 xl:px-20">
        <Logo dark />

        <div
          className={`mx-auto flex w-full ${tab === "register" ? "max-w-md" : "max-w-sm"} flex-1 flex-col justify-center py-10`}
        >
          {tab && (
            <div className="mb-8 grid grid-cols-2 rounded-xl bg-slate-100 p-1 text-sm font-semibold">
              {(["login", "register"] as const).map((key) => (
                <Link
                  key={key}
                  href={key === "login" ? "/login" : "/register"}
                  className={`rounded-lg py-2 text-center transition ${
                    tab === key
                      ? "bg-white text-navy shadow-sm"
                      : "text-muted hover:text-navy"
                  }`}
                >
                  {key === "login" ? "Log in" : "Create account"}
                </Link>
              ))}
            </div>
          )}

          <h1 className="text-3xl font-extrabold tracking-tight text-navy">
            {title}
          </h1>
          <p className="mt-2 text-sm text-muted">{subtitle}</p>
          <div className="mt-8">{children}</div>

          {footer && (
            <p className="mt-6 text-center text-sm text-muted">
              {footer.text}{" "}
              <Link
                href={footer.href}
                className="font-semibold text-accent hover:underline"
              >
                {footer.linkText}
              </Link>
            </p>
          )}

          <p className="mt-8 flex items-center justify-center gap-1.5 text-xs text-slate-400">
            <Icon name="shield" className="h-3.5 w-3.5 text-teal" />
            Secure sign-in
          </p>
        </div>

        <p className="text-center text-xs text-slate-400 lg:text-left">
          Point of sale for smoke &amp; vape shops
        </p>
      </div>

      <Pitch />
    </main>
  );
}

/** Right side on large screens: shop photo under a navy tint, headline and two sample cards. */
function Pitch() {
  return (
    <div className="relative hidden flex-1 p-4 lg:block">
      <div className="relative flex h-full flex-col justify-center overflow-hidden rounded-[2rem] px-12 py-16 text-white xl:px-16">
        <div
          aria-hidden
          className="absolute inset-0 scale-105 bg-cover bg-[center_30%] blur-[2px]"
          style={{ backgroundImage: "url(/login-photo.jpg)" }}
        />
        <div
          aria-hidden
          className="absolute inset-0 bg-gradient-to-br from-navy/95 via-navy/75 to-accent/50"
        />
        {[
          { left: "60%", size: 340, delay: "0s", duration: "14s" },
          { left: "80%", size: 300, delay: "7s", duration: "16s" },
        ].map((puff) => (
          <span
            key={puff.left}
            aria-hidden
            className="smoke-puff absolute bottom-[-10%] rounded-full bg-white/20 blur-3xl"
            style={{
              left: puff.left,
              width: puff.size,
              height: puff.size,
              animationDelay: puff.delay,
              animationDuration: puff.duration,
            }}
          />
        ))}

        <div className="relative">
          <span className="rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-white/85 ring-1 ring-white/20">
            Built for smoke &amp; vape shops
          </span>
          <h2 className="mt-6 max-w-lg text-5xl font-extrabold leading-[1.08] tracking-tight">
            Every puff, every sale,
            <br />
            <span className="text-[#8fa8ff]">counted.</span>
          </h2>
          <p className="mt-5 max-w-md text-white/70">
            Ring up sales in seconds, keep every flavor and strength in stock,
            and see each branch at a glance.
          </p>

          <div className="mt-12 flex max-w-xl flex-wrap items-start gap-5">
            <GlassCard className="float-slow w-64">
              <div className="flex items-center justify-between text-xs text-white/60">
                <span className="flex items-center gap-1.5">
                  <Icon name="receipt" className="h-4 w-4" />
                  Receipt #1042
                </span>
                <span>Counter 1</span>
              </div>
              <ul className="mt-3 space-y-2 text-sm">
                {[
                  ["Mint Ice 5% × 2", "$39.98"],
                  ["Glass pipe", "$24.99"],
                  ["Rolling papers", "$2.99"],
                ].map(([item, price]) => (
                  <li key={item} className="flex justify-between">
                    <span className="text-white/80">{item}</span>
                    <span className="font-medium">{price}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-3 flex justify-between border-t border-dashed border-white/20 pt-3 font-bold">
                <span>Total</span>
                <span>$67.96</span>
              </div>
            </GlassCard>

            <GlassCard className="float-fast mt-8 w-60">
              <p className="text-xs text-white/60">Today&apos;s sales</p>
              <div className="mt-1 flex items-center justify-between">
                <p className="text-2xl font-bold">$4,825</p>
                <span className="flex items-center gap-0.5 rounded-md bg-teal/25 px-2 py-1 text-xs font-semibold text-[#7ff0cf]">
                  <Icon name="arrowUp" className="h-3 w-3" />
                  12%
                </span>
              </div>
              <Sparkline />
            </GlassCard>
          </div>
          <p className="mt-4 text-[11px] text-white/40">Sample figures</p>
        </div>
      </div>
    </div>
  );
}

function Sparkline() {
  const points = [30, 42, 35, 55, 48, 66, 58, 80];
  const path = points
    .map((y, i) => `${(i / (points.length - 1)) * 200},${90 - y}`)
    .join(" L");
  return (
    <svg
      viewBox="0 0 200 90"
      className="mt-3 h-14 w-full"
      preserveAspectRatio="none"
      aria-hidden
    >
      <defs>
        <linearGradient id="spark-fill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#8fa8ff" stopOpacity="0.4" />
          <stop offset="1" stopColor="#8fa8ff" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={`M${path} L200,90 L0,90 Z`} fill="url(#spark-fill)" />
      <path
        d={`M${path}`}
        fill="none"
        stroke="#8fa8ff"
        strokeWidth="2.5"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function GlassCard({
  className = "",
  children,
}: {
  className?: string;
  children: ReactNode;
}) {
  return (
    <div
      className={`rounded-2xl bg-white/10 p-4 shadow-xl shadow-black/20 ring-1 ring-white/20 backdrop-blur-xl ${className}`}
    >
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
  hint,
  minLength,
  defaultValue,
  inputMode,
  pattern,
  maxLength,
  title,
  onValueChange,
}: {
  label: string;
  name: string;
  type?: string;
  required?: boolean;
  autoComplete?: string;
  icon?: IconName;
  placeholder?: string;
  hint?: string;
  minLength?: number;
  defaultValue?: string;
  inputMode?: "numeric" | "text" | "email";
  pattern?: string;
  maxLength?: number;
  /** Shown when the value does not match `pattern`. */
  title?: string;
  onValueChange?: (value: string) => void;
}) {
  const [show, setShow] = useState(false);
  const isPassword = type === "password";

  return (
    <label className="block">
      <span className="text-sm font-semibold text-navy">{label}</span>
      <span className="group relative mt-1.5 block">
        {icon && (
          <Icon
            name={icon}
            className="pointer-events-none absolute left-3.5 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-slate-400 transition group-focus-within:text-accent"
          />
        )}
        <input
          name={name}
          type={isPassword && show ? "text" : type}
          required={required}
          autoComplete={autoComplete}
          placeholder={placeholder}
          minLength={minLength}
          maxLength={maxLength}
          defaultValue={defaultValue}
          inputMode={inputMode}
          pattern={pattern}
          title={title}
          onChange={
            onValueChange
              ? (event) => onValueChange(event.target.value)
              : undefined
          }
          className={`h-12 w-full rounded-xl border border-slate-200 bg-white text-[15px] text-navy outline-none transition placeholder:text-slate-400 hover:border-slate-300 focus:border-accent focus:ring-4 focus:ring-accent/10 ${
            icon ? "pl-11" : "pl-4"
          } ${isPassword ? "pr-12" : "pr-4"}`}
        />
        {isPassword && (
          <button
            type="button"
            onClick={() => setShow((value) => !value)}
            className="absolute right-2 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-lg text-slate-400 hover:bg-slate-100 hover:text-navy"
            aria-label={show ? "Hide password" : "Show password"}
          >
            <Icon
              name={show ? "eyeOff" : "eye"}
              className="h-[18px] w-[18px]"
            />
          </button>
        )}
      </span>
      {hint && <span className="mt-1 block text-xs text-muted">{hint}</span>}
    </label>
  );
}

/** Rough strength guide shown under a new password: length plus a mix of character kinds. */
export function PasswordMeter({ password }: { password: string }) {
  if (!password) {
    return null;
  }
  const kinds = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((re) =>
    re.test(password),
  ).length;
  const score =
    password.length < 8
      ? 1
      : Math.min(4, kinds + (password.length >= 12 ? 1 : 0));
  const levels = [
    { label: "Too short", bar: "bg-rose-500", text: "text-rose-600" },
    { label: "Weak", bar: "bg-rose-500", text: "text-rose-600" },
    { label: "Okay", bar: "bg-accent", text: "text-accent" },
    { label: "Strong", bar: "bg-teal", text: "text-teal" },
  ];
  const level = levels[Math.max(0, score - 1)];
  return (
    <div className="-mt-1 flex items-center gap-3" aria-live="polite">
      <div className="flex flex-1 gap-1">
        {[1, 2, 3, 4].map((step) => (
          <span
            key={step}
            className={`h-1.5 flex-1 rounded-full ${step <= score ? level.bar : "bg-slate-200"}`}
          />
        ))}
      </div>
      <span className={`w-16 text-right text-xs font-semibold ${level.text}`}>
        {level.label}
      </span>
    </div>
  );
}

export function SubmitButton({
  busy,
  children,
}: {
  busy: boolean;
  children: ReactNode;
}) {
  return (
    <button
      type="submit"
      disabled={busy}
      className="group flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-accent to-accent-2 font-semibold text-white shadow-lg shadow-accent/25 transition hover:shadow-accent/40 disabled:opacity-60"
    >
      {busy && (
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
      )}
      <span>{busy ? "Please wait…" : children}</span>
      {!busy && (
        <Icon
          name="arrowRight"
          className="h-4 w-4 transition group-hover:translate-x-0.5"
        />
      )}
    </button>
  );
}

export function ErrorMessage({ message }: { message: string | null }) {
  if (!message) {
    return null;
  }
  return (
    <p
      className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700"
      role="alert"
    >
      {message}
    </p>
  );
}
