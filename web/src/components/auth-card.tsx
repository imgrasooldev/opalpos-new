import Link from "next/link";
import type { ReactNode } from "react";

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
    <AuthLayout tagline="Run your shop from one place" text="Sales, stock, customers and reports for every branch.">
      <h1 className="text-2xl font-bold text-slate-900">{title}</h1>
      <p className="mt-1 text-sm text-slate-400">{subtitle}</p>
      <div className="mt-8">{children}</div>
      {footer && (
        <p className="mt-6 text-center text-sm text-slate-500">
          {footer.text}{" "}
          <Link href={footer.href} className="font-semibold text-accent hover:underline">
            {footer.linkText}
          </Link>
        </p>
      )}
    </AuthLayout>
  );
}

/** Split screen: form on the left, brand panel on the right (hidden on small screens). */
export function AuthLayout({
  tagline,
  text,
  children,
}: {
  tagline: string;
  text: string;
  children: ReactNode;
}) {
  return (
    <main className="flex min-h-screen flex-1 bg-white">
      <div className="flex w-full flex-col justify-center px-6 py-12 lg:w-1/2 lg:px-20">
        <div className="mx-auto w-full max-w-sm">
          <div className="mb-10 flex items-center gap-2">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-accent font-bold text-white">O</span>
            <span className="text-xl font-bold text-slate-900">OpalPOS</span>
          </div>
          {children}
        </div>
      </div>
      <div className="relative hidden flex-1 overflow-hidden bg-sidebar lg:flex lg:flex-col lg:justify-center lg:px-16">
        <div className="absolute -right-24 -top-24 h-96 w-96 rounded-full bg-accent/20 blur-3xl" />
        <div className="absolute -bottom-32 left-10 h-96 w-96 rounded-full bg-brand/30 blur-3xl" />
        <div className="relative">
          <h2 className="max-w-md text-3xl font-bold leading-tight text-white">{tagline}</h2>
          <p className="mt-4 max-w-md text-slate-400">{text}</p>
          <div className="mt-10 grid max-w-md grid-cols-3 gap-3">
            {["Sales", "Stock", "Reports"].map((label) => (
              <div key={label} className="rounded-xl bg-white/5 px-4 py-5 text-center ring-1 ring-white/10">
                <p className="text-sm font-semibold text-white">{label}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </main>
  );
}

export function Field({
  label,
  name,
  type = "text",
  required = false,
  autoComplete,
}: {
  label: string;
  name: string;
  type?: string;
  required?: boolean;
  autoComplete?: string;
}) {
  return (
    <label className="block">
      <span className="text-sm font-medium text-slate-700">{label}</span>
      <input
        name={name}
        type={type}
        required={required}
        autoComplete={autoComplete}
        className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 outline-none focus:border-accent focus:ring-2 focus:ring-accent/20"
      />
    </label>
  );
}

export function SubmitButton({ busy, children }: { busy: boolean; children: ReactNode }) {
  return (
    <button
      type="submit"
      disabled={busy}
      className="w-full rounded-lg bg-accent px-4 py-2.5 font-semibold text-white hover:bg-accent/90 disabled:opacity-60"
    >
      {busy ? "Please wait…" : children}
    </button>
  );
}

export function ErrorMessage({ message }: { message: string | null }) {
  if (!message) {
    return null;
  }
  return <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{message}</p>;
}
