"use client";

import Link from "next/link";
import { useRef, useState, type MouseEvent, type ReactNode } from "react";

import { Icon, type IconName } from "@/components/icons";
import { Logo } from "@/components/logo";

/**
 * Login / sign-up layout: the shop photo fills the screen (blurred, warm light, drifting smoke and a
 * glow that follows the mouse). The form sits in a dark glass card with a moving gradient edge; on
 * large screens a pitch with sample cards fills the right side.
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
  footer?: { text: string; linkText: string; href: "/login" | "/register" };
  tab?: "login" | "register";
}) {
  const ref = useRef<HTMLElement>(null);

  function followMouse(event: MouseEvent<HTMLElement>) {
    const box = ref.current?.getBoundingClientRect();
    if (!box || !ref.current) {
      return;
    }
    ref.current.style.setProperty("--mx", `${event.clientX - box.left}px`);
    ref.current.style.setProperty("--my", `${event.clientY - box.top}px`);
  }

  return (
    <main
      ref={ref}
      onMouseMove={followMouse}
      className="relative isolate flex min-h-screen flex-1 overflow-hidden bg-[#0b0806] text-white [--mx:30%] [--my:40%]"
    >
      <Backdrop />

      <div className="relative z-10 grid w-full lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
        <div className="flex flex-col px-5 py-6 sm:px-10 lg:px-14 xl:px-20">
          <Logo />

          <div className="flex flex-1 items-center justify-center py-10 lg:justify-start">
            <div className="glow-edge relative w-full max-w-md overflow-hidden rounded-3xl p-px">
              <div className="relative rounded-[calc(1.5rem-1px)] bg-[#120d0b]/85 p-7 shadow-2xl shadow-black/60 backdrop-blur-2xl sm:p-9">
                {tab && (
                  <div className="mb-7 grid grid-cols-2 rounded-xl bg-white/5 p-1 text-sm font-semibold ring-1 ring-white/10">
                    {(["login", "register"] as const).map((key) => (
                      <Link
                        key={key}
                        href={key === "login" ? "/login" : "/register"}
                        className={`rounded-lg py-2 text-center transition ${
                          tab === key
                            ? "bg-gradient-to-r from-amber-400 to-orange-500 text-slate-950 shadow-lg shadow-orange-500/30"
                            : "text-white/60 hover:text-white"
                        }`}
                      >
                        {key === "login" ? "Log in" : "Create account"}
                      </Link>
                    ))}
                  </div>
                )}

                <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
                <p className="mt-2 text-sm text-white/55">{subtitle}</p>
                <div className="mt-7">{children}</div>

                <div className="mt-7 flex items-center gap-3 text-xs text-white/40">
                  <span className="h-px flex-1 bg-white/10" />
                  <span className="flex items-center gap-1.5">
                    <Icon name="shield" className="h-3.5 w-3.5 text-emerald-400" />
                    Secure sign-in
                  </span>
                  <span className="h-px flex-1 bg-white/10" />
                </div>

                {footer && (
                  <p className="mt-5 text-center text-sm text-white/55">
                    {footer.text}{" "}
                    <Link href={footer.href} className="font-semibold text-amber-300 hover:text-amber-200">
                      {footer.linkText}
                    </Link>
                  </p>
                )}
              </div>
            </div>
          </div>

          <p className="text-center text-xs text-white/40 lg:text-left">Point of sale for smoke &amp; vape shops</p>
        </div>

        <Pitch />
      </div>
    </main>
  );
}

/** Blurred shop photo, warm light, smoke and the mouse glow. Purely decorative. */
function Backdrop() {
  return (
    <div aria-hidden className="absolute inset-0">
      <div
        className="absolute inset-0 scale-110 bg-cover bg-[center_30%] blur-[2px]"
        style={{ backgroundImage: "url(/login-photo.jpg)" }}
      />
      <div className="absolute inset-0 bg-gradient-to-r from-black/90 via-black/50 to-black/20" />
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_75%_15%,rgba(251,146,60,0.30),transparent_55%)]" />
      <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-black/30" />
      <div className="absolute inset-0 bg-[radial-gradient(500px_circle_at_var(--mx)_var(--my),rgba(251,191,36,0.12),transparent_60%)]" />

      {[
        { left: "55%", size: 340, delay: "0s", duration: "14s" },
        { left: "70%", size: 420, delay: "4s", duration: "17s" },
        { left: "85%", size: 300, delay: "8s", duration: "15s" },
        { left: "20%", size: 260, delay: "6s", duration: "19s" },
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

const CATEGORIES = ["Vapes", "E-liquids", "Hookah", "Shisha", "Glass", "Rolling papers", "Lighters", "Coils", "Pods", "Accessories"];

/** Right side on large screens: headline, sample receipt and sales cards, and a running list of categories. */
function Pitch() {
  return (
    <div className="relative hidden flex-col justify-center py-16 pr-10 lg:flex xl:pr-20">
      <span className="inline-flex w-fit items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-amber-200 ring-1 ring-white/15 backdrop-blur">
        <Icon name="sparkles" className="h-3.5 w-3.5" />
        Built for smoke &amp; vape shops
      </span>
      <h2 className="mt-5 max-w-xl text-5xl font-extrabold leading-[1.05] tracking-tight xl:text-6xl">
        Every puff,
        <br />
        every sale,{" "}
        <span className="bg-gradient-to-r from-amber-300 via-orange-400 to-pink-500 bg-clip-text text-transparent">
          counted.
        </span>
      </h2>
      <p className="mt-5 max-w-md text-white/65">
        Ring up sales in seconds, keep every flavour and strength in stock, and see each branch at a glance.
      </p>

      <div className="relative mt-10 h-72 max-w-xl">
        <GlassCard className="float-slow absolute left-0 top-0 w-64">
          <div className="flex items-center justify-between text-xs text-white/60">
            <span className="flex items-center gap-1.5">
              <Icon name="receipt" className="h-4 w-4 text-amber-300" />
              Receipt #1042
            </span>
            <span>Counter 1</span>
          </div>
          <ul className="mt-3 space-y-2 text-sm">
            {[
              ["Mint Ice 50mg × 2", "2,400"],
              ["Glass pipe", "3,200"],
              ["Rolling papers", "750"],
            ].map(([item, price]) => (
              <li key={item} className="flex justify-between">
                <span className="text-white/80">{item}</span>
                <span className="font-medium">{price}</span>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex justify-between border-t border-dashed border-white/20 pt-3 font-bold">
            <span>Total</span>
            <span className="text-amber-300">Rs 6,350</span>
          </div>
        </GlassCard>

        <GlassCard className="float-fast absolute right-0 top-2 w-64">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs text-white/60">Today&apos;s sales</p>
              <p className="mt-1 text-2xl font-bold">Rs 48,250</p>
            </div>
            <span className="flex items-center gap-0.5 rounded-md bg-emerald-400/20 px-2 py-1 text-xs font-semibold text-emerald-300">
              <Icon name="arrowUp" className="h-3 w-3" />
              12%
            </span>
          </div>
          <Sparkline />
        </GlassCard>

        <GlassCard className="float-slow absolute bottom-0 right-16 w-60">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-rose-400/20 text-rose-300">
              <Icon name="bell" className="h-[18px] w-[18px]" />
            </span>
            <div>
              <p className="text-sm font-semibold">Low stock · Mango 50mg</p>
              <p className="text-xs text-white/60">3 left · reorder soon</p>
            </div>
          </div>
        </GlassCard>
      </div>
      <p className="mt-3 text-[11px] text-white/35">Sample figures</p>

      <div className="mt-10 max-w-xl overflow-hidden [mask-image:linear-gradient(90deg,transparent,black_15%,black_85%,transparent)]">
        <div className="marquee flex w-max gap-3">
          {[...CATEGORIES, ...CATEGORIES].map((name, index) => (
            <span
              key={index}
              className="rounded-full bg-white/5 px-4 py-1.5 text-sm text-white/70 ring-1 ring-white/10 backdrop-blur"
            >
              {name}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

function Sparkline() {
  const points = [30, 42, 35, 55, 48, 66, 58, 80];
  const path = points.map((y, i) => `${(i / (points.length - 1)) * 200},${90 - y}`).join(" L");
  return (
    <svg viewBox="0 0 200 90" className="mt-3 h-16 w-full" preserveAspectRatio="none" aria-hidden>
      <defs>
        <linearGradient id="spark-fill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fbbf24" stopOpacity="0.45" />
          <stop offset="1" stopColor="#fbbf24" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={`M${path} L200,90 L0,90 Z`} fill="url(#spark-fill)" />
      <path d={`M${path}`} fill="none" stroke="#fbbf24" strokeWidth="2.5" strokeLinejoin="round" />
    </svg>
  );
}

function GlassCard({ className = "", children }: { className?: string; children: ReactNode }) {
  return (
    <div
      className={`rounded-2xl bg-white/10 p-4 shadow-2xl shadow-black/40 ring-1 ring-white/15 backdrop-blur-xl ${className}`}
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
      <span className="text-sm font-medium text-white/75">{label}</span>
      <span className="group relative mt-1.5 block">
        {icon && (
          <Icon
            name={icon}
            className="pointer-events-none absolute left-3.5 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-white/40 transition group-focus-within:text-amber-300"
          />
        )}
        <input
          name={name}
          type={isPassword && show ? "text" : type}
          required={required}
          autoComplete={autoComplete}
          placeholder={placeholder}
          className={`h-12 w-full rounded-xl border border-white/10 bg-white/5 text-[15px] text-white outline-none transition placeholder:text-white/30 hover:border-white/20 focus:border-amber-400/70 focus:bg-white/10 focus:ring-4 focus:ring-amber-400/15 ${
            icon ? "pl-11" : "pl-4"
          } ${isPassword ? "pr-12" : "pr-4"}`}
        />
        {isPassword && (
          <button
            type="button"
            onClick={() => setShow((value) => !value)}
            className="absolute right-2 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-lg text-white/40 hover:bg-white/10 hover:text-white"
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
      className="group relative flex h-12 w-full items-center justify-center gap-2 overflow-hidden rounded-xl bg-gradient-to-r from-amber-400 via-orange-500 to-pink-500 font-semibold text-slate-950 shadow-lg shadow-orange-500/30 transition hover:shadow-orange-500/50 disabled:opacity-60"
    >
      <span className="shine absolute inset-y-0 -left-1/2 w-1/3 skew-x-[-20deg] bg-white/40" />
      {busy && <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-950/30 border-t-slate-950" />}
      <span className="relative">{busy ? "Please wait…" : children}</span>
      {!busy && <Icon name="arrowRight" className="relative h-4 w-4 transition group-hover:translate-x-1" />}
    </button>
  );
}

export function ErrorMessage({ message }: { message: string | null }) {
  if (!message) {
    return null;
  }
  return (
    <p className="rounded-xl border border-rose-400/30 bg-rose-500/15 px-4 py-3 text-sm text-rose-200" role="alert">
      {message}
    </p>
  );
}
