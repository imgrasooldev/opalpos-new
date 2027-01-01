"use client";

import Link from "next/link";
import { useState, useSyncExternalStore, type ReactNode } from "react";

import { Icon, type IconName } from "@/components/icons";
import { Logo } from "@/components/logo";
import { Smoke } from "@/components/smoke";

/**
 * Login / sign-up layout: a plain form side; on large screens a light panel with slow smoke sits on the
 * right. `tab` adds the link to the other page: sign up, or log in. With `shop` the panel greets the people
 * of that shop; without it, it says what OpalPOS is. Empty: not known yet. Without `title` the page
 * brings its own heading (the PIN screen).
 */
export function AuthCard({
  title,
  subtitle,
  children,
  footer,
  tab,
  shop,
}: {
  title?: string;
  subtitle?: string;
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
  shop?: string;
}) {
  return (
    <main className="theme-light flex min-h-screen flex-1 bg-white">
      <div className="relative flex w-full flex-col [--field:var(--card)] px-6 py-7 sm:px-12 lg:w-[46%] lg:px-16 xl:px-20">
        <Logo />

        <div
          className={`mx-auto flex w-full ${tab === "register" ? "max-w-md" : "max-w-sm"} flex-1 flex-col justify-center py-10`}
        >
          {title && (
            <div className="mb-8">
              <h1 className="text-[28px] font-semibold tracking-tight text-navy">
                {title}
              </h1>
              <p className="mt-2 text-sm text-muted">{subtitle}</p>
            </div>
          )}
          {children}

          {tab && (
            <p className="mt-3 text-center text-sm text-muted">
              {tab === "login" ? "New to OpalPOS?" : "Already have an account?"}{" "}
              <Link
                href={tab === "login" ? "/register" : "/login"}
                className="font-semibold text-accent hover:underline"
              >
                {tab === "login" ? "Create account" : "Log in"}
              </Link>
            </p>
          )}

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
        </div>

        <p className="text-center text-xs text-slate-400 lg:hidden">
          Point of sale for smoke &amp; vape shops
        </p>
      </div>

      <Panel shop={shop} />
    </main>
  );
}

/** Right side on large screens: soft smoke on a light panel, with the shop's name or what OpalPOS is. */
function Panel({ shop }: { shop?: string }) {
  return (
    <div className="hidden flex-1 lg:block">
      <div className="relative h-full overflow-hidden bg-[linear-gradient(165deg,#f4f1ea,#dfeaee)] text-[#1b2a33]">
        <Smoke className="absolute inset-0 h-full w-full" />
        {shop === undefined ? (
          <div className="absolute bottom-12 left-12 right-12">
            <p className="max-w-xs text-3xl font-medium leading-snug tracking-tight">
              Point of sale for smoke &amp; vape shops
            </p>
            <p className="mt-3 text-[15px] text-[#55646f]">
              Sales, stock and every location in one place.
            </p>
          </div>
        ) : (
          shop && <Welcome shop={shop} />
        )}
      </div>
    </div>
  );
}

const MINUTE = 60_000;

/** The current minute, kept up to date. */
function useMinute() {
  return useSyncExternalStore(
    (changed) => {
      const timer = setInterval(changed, 1000);
      return () => clearInterval(timer);
    },
    () => Math.floor(Date.now() / MINUTE),
    () => 0,
  );
}

function greeting(hour: number) {
  if (hour >= 4 && hour < 12) return "Good morning";
  return hour >= 12 && hour < 17 ? "Good afternoon" : "Good evening";
}

/** The shop's name in large letters, with a greeting, the day and the time. */
function Welcome({ shop }: { shop: string }) {
  const now = new Date(useMinute() * MINUTE);
  // A long name gets smaller letters, so it stays within three lines.
  const size =
    shop.length > 40
      ? "text-4xl"
      : shop.length > 24
        ? "text-5xl"
        : "text-5xl xl:text-[68px]";
  return (
    <>
      <div className="absolute inset-x-10 top-1/2 -translate-y-[54%] text-center">
        <p className="text-[19px] text-[#55646f]">{greeting(now.getHours())}</p>
        <p
          className={`mx-auto mt-3 line-clamp-3 max-w-lg text-balance break-words pb-2 font-medium leading-[1.1] tracking-[-0.03em] xl:leading-[1.1] ${size}`}
        >
          {shop}
        </p>
      </div>
      <div className="absolute inset-x-12 bottom-11 flex justify-between gap-6 text-base text-[#55646f]">
        <span>
          {now.toLocaleDateString("en-US", {
            weekday: "long",
            month: "long",
            day: "numeric",
          })}
        </span>
        <span>
          {now.toLocaleTimeString("en-US", {
            hour: "numeric",
            minute: "2-digit",
          })}
        </span>
      </div>
    </>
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
      <span className="text-sm font-medium text-navy">{label}</span>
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
      className="group flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-accent font-semibold text-white transition hover:brightness-110 disabled:opacity-60"
    >
      {busy && (
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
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
