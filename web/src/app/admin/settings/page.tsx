"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";

import {
  AdminShell,
  sendAdmin,
  timeAgo,
  useAdmin,
  type Plan,
} from "../admin-kit";
import { SHOW_PART_EVENT } from "../global-search";
import { ShopPicker, type ShopRef } from "../shop-picker";

type Settings = {
  signups_open: boolean;
  trial_days: number;
  trial_plan_code: string;
  past_due_after_days: number;
  block_after_days: number;
  banner_enabled: boolean;
  banner_message: string;
  banner_level: "info" | "warning" | "critical";
  banner_link: string | null;
  updated_at: string | null;
  updated_by: string | null;
};

type Rollout = "everyone" | "nobody" | "selected";

type Flag = {
  id: string;
  key: string;
  name: string;
  description: string | null;
  rollout: Rollout;
  shops: ShopRef[];
  created_at: string;
};

type Tab = "general" | "banner" | "flags";

const TABS: [Tab, string][] = [
  ["general", "Sign-ups & trial"],
  ["banner", "Maintenance banner"],
  ["flags", "Feature flags"],
];

/** Which tab holds each part the header search can open (settings#part). */
const PART_TABS: Record<string, Tab> = {
  "sign-ups": "general",
  "free-trial": "general",
  "overdue-bills": "general",
  banner: "banner",
  "feature-flags": "flags",
};

const ROLLOUTS: [Rollout, string][] = [
  ["nobody", "Off"],
  ["selected", "Selected shops"],
  ["everyone", "Every shop"],
];

export default function SettingsPage() {
  const { admin, getJson, logout } = useAdmin();
  const [tab, setTab] = useState<Tab>("general");
  const [settings, setSettings] = useState<Settings | null>(null);
  const canEdit = admin?.role === "super_admin";

  useEffect(() => {
    getJson<Settings>("settings").then(setSettings);
  }, [getJson]);

  // Open the tab the header search (or a link) points at, then let the search scroll to it.
  useEffect(() => {
    function showPart() {
      const part = PART_TABS[window.location.hash.slice(1)];
      if (part) setTab(part);
    }
    showPart();
    window.addEventListener("hashchange", showPart);
    window.addEventListener(SHOW_PART_EVENT, showPart);
    return () => {
      window.removeEventListener("hashchange", showPart);
      window.removeEventListener(SHOW_PART_EVENT, showPart);
    };
  }, []);

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/settings"
      title="Settings"
      subtitle="Platform-wide switches: sign-ups, free trial, the banner every shop sees, and feature flags."
      breadcrumb={["Admin", "System", "Settings"]}
    >
      <div className="mb-6 flex flex-wrap gap-2">
        {TABS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`h-10 rounded-xl px-4 text-sm font-semibold transition ${
              tab === key
                ? "bg-accent text-white"
                : "bg-white text-navy ring-1 ring-slate-200 hover:bg-slate-50"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      {admin && !canEdit && (
        <p className="mb-6 rounded-xl bg-slate-100 px-4 py-3 text-sm text-muted">
          Only super admins can change these settings. You can look.
        </p>
      )}
      {tab === "general" && (
        <GeneralTab
          settings={settings}
          onSaved={setSettings}
          canEdit={canEdit}
          getJson={getJson}
        />
      )}
      {tab === "banner" && (
        <BannerTab
          settings={settings}
          onSaved={setSettings}
          canEdit={canEdit}
        />
      )}
      {tab === "flags" && <FlagsTab canEdit={canEdit} getJson={getJson} />}
    </AdminShell>
  );
}

function useSave(onSaved: (s: Settings) => void) {
  const feedback = useFeedback();
  const [busy, setBusy] = useState(false);
  async function save(body: Partial<Settings>, message: string) {
    setBusy(true);
    const { data, error } = await sendAdmin<Settings>(
      "PATCH",
      "settings",
      body,
    );
    setBusy(false);
    if (!data) {
      feedback.toast(error ?? "Could not save.", "error");
      return false;
    }
    onSaved(data);
    feedback.toast(message);
    return true;
  }
  return { busy, save, feedback };
}

function LastChange({ settings }: { settings: Settings }) {
  if (!settings.updated_at) return null;
  return (
    <p className="text-xs text-slate-400">
      Last changed {timeAgo(settings.updated_at)}
      {settings.updated_by && ` by ${settings.updated_by}`}
    </p>
  );
}

function GeneralTab({
  settings,
  onSaved,
  canEdit,
  getJson,
}: {
  settings: Settings | null;
  onSaved: (s: Settings) => void;
  canEdit: boolean;
  getJson: <T>(path: string) => Promise<T | null>;
}) {
  const { busy, save, feedback } = useSave(onSaved);
  const [plans, setPlans] = useState<Plan[] | null>(null);

  useEffect(() => {
    getJson<Plan[]>("plans").then(setPlans);
  }, [getJson]);

  async function toggleSignups() {
    if (!settings) return;
    const closing = settings.signups_open;
    const ok = await feedback.confirm({
      title: closing ? "Pause new sign-ups?" : "Open sign-ups again?",
      message: closing
        ? "Nobody can create a new shop from the sign-up page. Existing shops are not affected, and admins can still add businesses."
        : "Anyone can create a new shop from the sign-up page again.",
      confirmLabel: closing ? "Pause sign-ups" : "Open sign-ups",
      danger: closing,
    });
    if (ok) {
      await save(
        { signups_open: !closing },
        closing ? "Sign-ups paused" : "Sign-ups are open",
      );
    }
  }

  async function submitTrial(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await save(
      {
        trial_days: Number(form.get("trial_days")),
        trial_plan_code: String(form.get("trial_plan_code")),
      },
      "Trial settings saved",
    );
  }

  async function submitOverdue(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await save(
      {
        past_due_after_days: Number(form.get("past_due_after_days")),
        block_after_days: Number(form.get("block_after_days")),
      },
      "Overdue settings saved",
    );
  }

  if (!settings) {
    return <div className="h-64 animate-pulse rounded-2xl bg-slate-100" />;
  }

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card
        id="sign-ups"
        title="New sign-ups"
        subtitle="The public “Create account” page"
      >
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="flex items-center gap-2 text-sm font-semibold text-navy">
              <span
                className={`h-2 w-2 rounded-full ${settings.signups_open ? "bg-teal" : "bg-rose-500"}`}
              />
              {settings.signups_open ? "Open" : "Paused"}
            </p>
            <p className="mt-1 text-sm text-muted">
              {settings.signups_open
                ? "Anyone can start a free trial."
                : "The sign-up page says sign-ups are paused."}
            </p>
          </div>
          {canEdit && (
            <button
              type="button"
              disabled={busy}
              onClick={toggleSignups}
              className="h-10 shrink-0 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-50"
            >
              {settings.signups_open ? "Pause sign-ups" : "Open sign-ups"}
            </button>
          )}
        </div>
      </Card>

      <Card
        id="free-trial"
        title="Free trial"
        subtitle="For every new sign-up from now on"
      >
        <form
          key={`${settings.trial_days}-${settings.trial_plan_code}-${plans?.length}`}
          onSubmit={submitTrial}
          className="space-y-4"
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <TextInput
              label="Trial length (days)"
              name="trial_days"
              step={1}
              type="number"
              min={0}
              max={365}
              required
              defaultValue={settings.trial_days}
              disabled={!canEdit}
              hint="0 means no trial"
            />
            <label className="block">
              <span className="text-xs font-semibold text-muted">
                Trial plan
              </span>
              <select
                name="trial_plan_code"
                defaultValue={settings.trial_plan_code}
                disabled={!canEdit}
                className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10 disabled:bg-slate-50 disabled:text-muted"
              >
                {!plans?.some((p) => p.code === settings.trial_plan_code) && (
                  <option value={settings.trial_plan_code}>
                    {settings.trial_plan_code}
                  </option>
                )}
                {plans?.map((plan) => (
                  <option key={plan.id} value={plan.code}>
                    {plan.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="flex items-center justify-between gap-3">
            <LastChange settings={settings} />
            {canEdit && <SaveButton busy={busy} />}
          </div>
        </form>
      </Card>

      <Card
        id="overdue-bills"
        title="Overdue bills"
        subtitle="Checked every hour. The owner gets an email at each step."
      >
        <form
          key={`${settings.past_due_after_days}-${settings.block_after_days}`}
          onSubmit={submitOverdue}
          className="space-y-4"
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <TextInput
              label="“Payment due” after (days late)"
              name="past_due_after_days"
              step={1}
              type="number"
              min={0}
              max={60}
              required
              defaultValue={settings.past_due_after_days}
              disabled={!canEdit}
              hint="The shop still works; reminders at 7 and 14 days"
            />
            <TextInput
              label="Block the shop after (days late)"
              name="block_after_days"
              step={1}
              type="number"
              min={1}
              max={180}
              required
              defaultValue={settings.block_after_days}
              disabled={!canEdit}
              hint="Last notice a week before. Paying opens it again."
            />
          </div>
          <div className="flex items-center justify-between gap-3">
            <LastChange settings={settings} />
            {canEdit && <SaveButton busy={busy} />}
          </div>
        </form>
      </Card>
    </div>
  );
}

const LEVELS: [Settings["banner_level"], string, string][] = [
  ["info", "Info", "bg-accent/10 text-accent ring-accent/20"],
  ["warning", "Heads-up", "bg-amber-50 text-amber-700 ring-amber-200"],
  ["critical", "Outage", "bg-rose-50 text-rose-700 ring-rose-200"],
];

function BannerTab({
  settings,
  onSaved,
  canEdit,
}: {
  settings: Settings | null;
  onSaved: (s: Settings) => void;
  canEdit: boolean;
}) {
  const { busy, save } = useSave(onSaved);
  const [message, setMessage] = useState<string | null>(null);
  const [level, setLevel] = useState<Settings["banner_level"] | null>(null);

  if (!settings) {
    return <div className="h-64 animate-pulse rounded-2xl bg-slate-100" />;
  }
  const shownMessage = message ?? settings.banner_message;
  const shownLevel = level ?? settings.banner_level;
  const tone = LEVELS.find(([key]) => key === shownLevel)?.[2] ?? "";

  async function submit(event: FormEvent<HTMLFormElement>, enabled: boolean) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const ok = await save(
      {
        banner_enabled: enabled,
        banner_message: shownMessage,
        banner_level: shownLevel,
        banner_link: String(form.get("banner_link") ?? "") || null,
      },
      enabled ? "Banner is showing to every shop" : "Banner saved (hidden)",
    );
    if (ok) {
      setMessage(null);
      setLevel(null);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-5">
      <Card
        id="banner"
        title="Maintenance banner"
        subtitle="A strip across the top of every shop's screens"
        className="lg:col-span-3"
      >
        <form
          onSubmit={(event) => submit(event, settings.banner_enabled)}
          className="space-y-4"
        >
          <label className="block">
            <span className="text-xs font-semibold text-muted">Message</span>
            <textarea
              value={shownMessage}
              onChange={(event) => setMessage(event.target.value)}
              maxLength={300}
              required={settings.banner_enabled}
              rows={3}
              disabled={!canEdit}
              placeholder="e.g. OpalPOS will be updated tonight from 11 PM to 11:30 PM ET."
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10 disabled:bg-slate-50"
            />
          </label>
          <div>
            <span className="text-xs font-semibold text-muted">Type</span>
            <div className="mt-1.5 flex flex-wrap gap-2">
              {LEVELS.map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  disabled={!canEdit}
                  onClick={() => setLevel(key)}
                  className={`h-9 rounded-lg px-3 text-sm font-semibold ring-1 ${
                    shownLevel === key
                      ? "bg-active text-on-active ring-active"
                      : "bg-white text-navy ring-slate-200 hover:bg-slate-50"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
          <TextInput
            label="Link (optional)"
            name="banner_link"
            pattern="(https://\S+|/(?![\/\\])\S*)"
            title="A full https:// address, or a page of the app that starts with /"
            defaultValue={settings.banner_link ?? ""}
            maxLength={255}
            disabled={!canEdit}
            placeholder="https://status.example.com"
          />
          {canEdit && (
            <div className="flex flex-wrap items-center justify-end gap-3">
              {settings.banner_enabled ? (
                <button
                  type="button"
                  disabled={busy}
                  onClick={(event) => {
                    const form = event.currentTarget.form;
                    if (form)
                      submit(
                        {
                          preventDefault() {},
                          currentTarget: form,
                        } as unknown as FormEvent<HTMLFormElement>,
                        false,
                      );
                  }}
                  className="h-10 rounded-xl px-4 text-sm font-semibold text-rose-600 ring-1 ring-slate-200 hover:bg-rose-50 disabled:opacity-50"
                >
                  Hide banner
                </button>
              ) : null}
              {settings.banner_enabled ? (
                <SaveButton busy={busy}>Update banner</SaveButton>
              ) : (
                <button
                  type="button"
                  disabled={busy || !shownMessage.trim()}
                  onClick={(event) => {
                    const form = event.currentTarget.form;
                    if (form)
                      submit(
                        {
                          preventDefault() {},
                          currentTarget: form,
                        } as unknown as FormEvent<HTMLFormElement>,
                        true,
                      );
                  }}
                  className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
                >
                  Show banner
                </button>
              )}
            </div>
          )}
        </form>
      </Card>

      <Card title="Preview" className="lg:col-span-2">
        <p className="mb-3 flex items-center gap-2 text-sm font-semibold text-navy">
          <span
            className={`h-2 w-2 rounded-full ${settings.banner_enabled ? "bg-teal" : "bg-slate-300"}`}
          />
          {settings.banner_enabled ? "Showing now" : "Not showing"}
        </p>
        {shownMessage.trim() ? (
          <div
            className={`flex items-start gap-2 rounded-xl px-4 py-3 text-sm font-medium ring-1 ${tone}`}
          >
            <Icon name="bell" className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{shownMessage}</span>
          </div>
        ) : (
          <p className="text-sm text-muted">Write a message to see it here.</p>
        )}
        <div className="mt-4">
          <LastChange settings={settings} />
        </div>
      </Card>
    </div>
  );
}

function FlagsTab({
  canEdit,
  getJson,
}: {
  canEdit: boolean;
  getJson: <T>(path: string) => Promise<T | null>;
}) {
  const feedback = useFeedback();
  const [flags, setFlags] = useState<Flag[] | null>(null);
  const [editing, setEditing] = useState<Flag | "new" | null>(null);

  useEffect(() => {
    getJson<Flag[]>("feature-flags").then((list) => setFlags(list ?? []));
  }, [getJson]);

  async function remove(flag: Flag) {
    const ok = await feedback.confirm({
      title: `Delete “${flag.name}”?`,
      message:
        "The feature turns off for every shop. Code that checks this key will treat it as off.",
      confirmLabel: "Delete",
      danger: true,
    });
    if (!ok) return;
    const { error } = await sendAdmin("DELETE", `feature-flags/${flag.id}`);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    setFlags((list) => list?.filter((f) => f.id !== flag.id) ?? null);
    feedback.toast("Feature flag deleted");
  }

  return (
    <>
      <Card
        id="feature-flags"
        title="Feature flags"
        subtitle="Turn a feature on for every shop, no shop, or only the shops you pick"
        flush
        toolbar={
          canEdit && (
            <button
              type="button"
              onClick={() => setEditing("new")}
              className="inline-flex h-10 items-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90"
            >
              <Icon name="plus" className="h-4 w-4" />
              Add flag
            </button>
          )
        }
      >
        {!flags && (
          <div className="p-6">
            <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
          </div>
        )}
        {flags?.length === 0 && (
          <div className="flex flex-col items-center gap-2 px-6 py-12 text-center">
            <span className="flex h-10 w-10 items-center justify-center rounded-full bg-slate-100 text-slate-400">
              <Icon name="sparkles" className="h-5 w-5" />
            </span>
            <p className="text-sm font-semibold text-navy">
              No feature flags yet
            </p>
            <p className="max-w-sm text-sm text-muted">
              Add one to try a new feature with a few shops before everyone gets
              it.
            </p>
          </div>
        )}
        {flags && flags.length > 0 && (
          <ul className="divide-y divide-slate-100">
            {flags.map((flag) => (
              <li
                key={flag.id}
                className="flex flex-col gap-3 px-6 py-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-navy">
                    {flag.name}{" "}
                    <code className="ml-1 rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-muted">
                      {flag.key}
                    </code>
                  </p>
                  {flag.description && (
                    <p className="mt-1 text-sm text-muted">
                      {flag.description}
                    </p>
                  )}
                  {flag.rollout === "selected" && (
                    <p className="mt-1 text-xs text-slate-400">
                      {flag.shops.length
                        ? flag.shops.map((s) => s.name).join(", ")
                        : "No shops picked yet"}
                    </p>
                  )}
                </div>
                <div className="flex shrink-0 items-center gap-3">
                  <RolloutPill flag={flag} />
                  {canEdit && (
                    <>
                      <button
                        type="button"
                        onClick={() => setEditing(flag)}
                        className="text-sm font-semibold text-navy hover:text-accent"
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        aria-label={`Delete ${flag.name}`}
                        onClick={() => remove(flag)}
                        className="text-slate-400 hover:text-rose-600"
                      >
                        <Icon name="trash" className="h-4 w-4" />
                      </button>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
      {editing && (
        <FlagDialog
          flag={editing === "new" ? null : editing}
          getJson={getJson}
          onClose={() => setEditing(null)}
          onSaved={(saved) => {
            setFlags((list) => {
              const rest = (list ?? []).filter((f) => f.id !== saved.id);
              return [...rest, saved].sort((a, b) =>
                a.name.localeCompare(b.name),
              );
            });
            setEditing(null);
          }}
        />
      )}
    </>
  );
}

function RolloutPill({ flag }: { flag: Flag }) {
  const text =
    flag.rollout === "everyone"
      ? "Every shop"
      : flag.rollout === "selected"
        ? `${flag.shops.length} shop${flag.shops.length === 1 ? "" : "s"}`
        : "Off";
  const tone =
    flag.rollout === "nobody"
      ? "bg-slate-100 text-muted"
      : "bg-accent/10 text-accent";
  return (
    <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${tone}`}>
      {text}
    </span>
  );
}

function FlagDialog({
  flag,
  getJson,
  onClose,
  onSaved,
}: {
  flag: Flag | null;
  getJson: <T>(path: string) => Promise<T | null>;
  onClose: () => void;
  onSaved: (flag: Flag) => void;
}) {
  const feedback = useFeedback();
  const [rollout, setRollout] = useState<Rollout>(flag?.rollout ?? "nobody");
  const [shops, setShops] = useState<ShopRef[]>(flag?.shops ?? []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = {
      ...(flag ? {} : { key: String(form.get("key")).trim() }),
      name: String(form.get("name")).trim(),
      description: String(form.get("description")).trim() || null,
      rollout,
      shop_ids: shops.map((s) => s.id),
    };
    setBusy(true);
    setError(null);
    const { data, error: failed } = await sendAdmin<Flag>(
      flag ? "PATCH" : "POST",
      flag ? `feature-flags/${flag.id}` : "feature-flags",
      body,
    );
    setBusy(false);
    if (!data) {
      setError(failed);
      return;
    }
    feedback.toast(flag ? "Feature flag saved" : "Feature flag added");
    onSaved(data);
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-overlay p-4">
      <form
        onSubmit={submit}
        className="w-full max-w-lg space-y-4 rounded-2xl bg-white p-6 shadow-xl"
      >
        <h2 className="text-lg font-bold text-navy">
          {flag ? `Edit ${flag.name}` : "Add feature flag"}
        </h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextInput
            label="Name"
            name="name"
            required
            minLength={2}
            maxLength={80}
            defaultValue={flag?.name}
            placeholder="Loyalty points"
          />
          <TextInput
            label="Key (used in code)"
            name="key"
            maxLength={40}
            title="2–40 small letters, numbers or _"
            required={!flag}
            pattern="[a-z0-9_]{2,40}"
            defaultValue={flag?.key}
            disabled={Boolean(flag)}
            placeholder="loyalty_points"
            hint="Small letters, numbers and _"
          />
        </div>
        <TextInput
          label="Description (optional)"
          name="description"
          maxLength={255}
          defaultValue={flag?.description ?? ""}
        />
        <div>
          <span className="text-xs font-semibold text-muted">Who gets it</span>
          <div className="mt-1.5 grid grid-cols-3 gap-2">
            {ROLLOUTS.map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setRollout(key)}
                className={`h-10 rounded-xl text-sm font-semibold ring-1 ${
                  rollout === key
                    ? "bg-active text-on-active ring-active"
                    : "bg-white text-navy ring-slate-200 hover:bg-slate-50"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        {rollout === "selected" && (
          <ShopPicker
            label="Shops"
            value={shops}
            onChange={setShops}
            getJson={getJson}
            multiple
          />
        )}
        <div className="flex justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-muted hover:bg-slate-100"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>{flag ? "Save" : "Add flag"}</SaveButton>
        </div>
      </form>
    </div>
  );
}
