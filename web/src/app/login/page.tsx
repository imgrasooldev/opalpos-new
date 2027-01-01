"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";

import {
  AuthCard,
  ErrorMessage,
  Field,
  SubmitButton,
} from "@/components/auth-card";
import { PinKeys } from "@/components/pin-switch";
import { postForm } from "@/lib/form";

type Store = { slug: string; name: string };
type Device = { register_name: string; branch_name: string; shop_name: string };

export default function LoginPage() {
  return (
    <Suspense>
      <LoginView />
    </Suspense>
  );
}

function LoginView() {
  const params = useSearchParams();
  const justReset = params.get("reset") === "1";
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Set after a right password when two-step login is on: the code step is next.
  const [ticket, setTicket] = useState<string | null>(null);
  // undefined: still checking; null: the main app address; "missing": no store at this address.
  const [store, setStore] = useState<Store | null | "missing" | undefined>(
    undefined,
  );

  // The register this browser is: staff log in with their PIN. undefined: still checking.
  const [device, setDevice] = useState<Device | null | undefined>(undefined);
  const [withPassword, setWithPassword] = useState(false);

  useEffect(() => {
    let active = true;
    fetch("/api/device")
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => active && setDevice(data?.device ?? null))
      .catch(() => active && setDevice(null));
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    fetch("/api/store")
      .then(async (response) => {
        if (!active) return;
        if (response.status === 404) {
          setStore("missing");
          return;
        }
        const data = (await response.json()) as { store: Store | null };
        setStore(data.store);
      })
      .catch(() => active && setStore(null));
    return () => {
      active = false;
    };
  }, []);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const form = new FormData(event.currentTarget);
    let reply: Response;
    try {
      reply = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          login: form.get("login"),
          password: form.get("password"),
          device_name: "Web",
        }),
      });
    } catch {
      setError("Cannot reach the server. Check your connection.");
      setBusy(false);
      return;
    }
    const data = (await reply.json().catch(() => null)) as {
      two_step_token?: string;
      error?: { message?: string; details?: { message: string }[] };
    } | null;
    if (!reply.ok) {
      setError(
        data?.error?.details?.[0]?.message ??
          data?.error?.message ??
          "Something went wrong. Please try again.",
      );
      setBusy(false);
      return;
    }
    if (data?.two_step_token) {
      setTicket(data.two_step_token);
      setBusy(false);
      return;
    }
    router.replace("/dashboard");
  }

  async function onCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const code = String(new FormData(event.currentTarget).get("code") ?? "");
    const message = await postForm("/api/auth/login/code", {
      two_step_token: ticket,
      code: code.trim(),
      device_name: "Web",
    });
    if (message) {
      setError(message);
      setBusy(false);
      // An expired ticket means starting over with the password.
      if (message.includes("took too long")) setTicket(null);
      return;
    }
    router.replace("/dashboard");
  }

  if (store === "missing") {
    return (
      <AuthCard
        title="Store not found"
        subtitle="There is no store at this address. Check the link, or ask the shop owner for the right one."
      >
        <p className="text-sm text-muted">
          The address may have changed, or the store is closed.
        </p>
      </AuthCard>
    );
  }

  // Empty while it is looked up; undefined at the main address, which belongs to no shop.
  const shop = store === undefined ? "" : store?.name;

  if (device === undefined) {
    // One quick check, so a register doesn't flash the password form before its PIN screen.
    return (
      <main
        className="theme-light min-h-screen flex-1 bg-white"
        aria-busy="true"
      />
    );
  }

  if (device && !withPassword && !justReset) {
    return (
      <AuthCard shop={device.shop_name}>
        <PinKeys
          url="/api/auth/device-pin"
          onDone={() => router.replace("/sell")}
          heading={
            <>
              <h1 className="text-2xl font-semibold tracking-tight text-navy">
                {device.shop_name}
              </h1>
              <p className="mt-2 text-sm text-muted">
                {device.register_name}
                {device.register_name.includes(device.branch_name)
                  ? ""
                  : ` · ${device.branch_name}`}
                . Type your 4-digit PIN.
              </p>
            </>
          }
        />
        <button
          type="button"
          onClick={() => setWithPassword(true)}
          className="mt-6 w-full text-sm font-semibold text-accent hover:underline"
        >
          Owner or manager? Log in with a password
        </button>
      </AuthCard>
    );
  }

  if (ticket) {
    return (
      <AuthCard
        title="Two-step login"
        shop={shop}
        subtitle="Enter the 6-digit code from your authenticator app."
      >
        <form onSubmit={onCode} className="space-y-5">
          <ErrorMessage message={error} />
          <Field
            label="Code"
            name="code"
            minLength={6}
            maxLength={20}
            required
            autoComplete="one-time-code"
            icon="lock"
            placeholder="123456"
            hint="Lost your phone? Type one of your recovery codes instead."
          />
          <SubmitButton busy={busy}>Log in</SubmitButton>
          <button
            type="button"
            onClick={() => {
              setTicket(null);
              setError(null);
            }}
            className="w-full text-sm font-semibold text-muted hover:text-navy"
          >
            Back
          </button>
        </form>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title={store ? store.name : "Welcome back"}
      subtitle={
        store
          ? "Staff log in. Use your username, email or phone number."
          : "Log in with your username, email or phone number."
      }
      tab={store === null ? "login" : undefined}
      shop={shop}
    >
      <form onSubmit={onSubmit} className="space-y-5">
        {justReset && !error && (
          <p className="rounded-xl bg-teal/10 px-4 py-3 text-sm font-medium text-teal">
            Password changed. Log in with your new password.
          </p>
        )}
        <ErrorMessage message={error} />
        <Field
          label="Username, email or phone"
          name="login"
          minLength={3}
          maxLength={255}
          required
          autoComplete="username"
          placeholder="e.g. cloud.nine"
        />
        <Field
          label="Password"
          name="password"
          maxLength={128}
          type="password"
          required
          autoComplete="current-password"
          placeholder="Your password"
        />
        <div className="-mt-2 text-right">
          <Link
            href="/forgot-password"
            className="text-sm font-semibold text-accent hover:underline"
          >
            Forgot password?
          </Link>
        </div>
        <SubmitButton busy={busy}>Log in</SubmitButton>
      </form>
      {device ? (
        <button
          type="button"
          onClick={() => setWithPassword(false)}
          className="mt-6 w-full text-sm font-semibold text-accent hover:underline"
        >
          Back to the PIN screen
        </button>
      ) : (
        <p className="mt-6 text-center text-sm text-muted">
          New register?{" "}
          <Link
            href="/activate"
            className="font-semibold text-accent hover:underline"
          >
            Set it up with an activation code
          </Link>
        </p>
      )}
    </AuthCard>
  );
}
