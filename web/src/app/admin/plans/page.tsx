"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";

import {
  AdminShell,
  canBill,
  formatMoney,
  sendAdmin,
  useAdmin,
  type Plan,
} from "../admin-kit";
import { AddonPrices } from "../billing/addons";

const LIMITS: {
  key: "max_branches" | "max_users" | "max_products";
  label: string;
}[] = [
  { key: "max_branches", label: "Branches" },
  { key: "max_users", label: "Users" },
  { key: "max_products", label: "Products" },
];

export default function PlansPage() {
  const { admin, getJson, logout } = useAdmin();
  const [plans, setPlans] = useState<Plan[] | null>(null);
  const [editing, setEditing] = useState<Plan | "new" | null>(null);
  const canEdit = canBill(admin);

  useEffect(() => {
    let active = true;
    getJson<Plan[]>("plans").then((list) => active && setPlans(list ?? []));
    return () => {
      active = false;
    };
  }, [getJson]);

  async function reload() {
    setPlans((await getJson<Plan[]>("plans")) ?? []);
  }

  const [moving, setMoving] = useState(false);
  const feedback = useFeedback();

  const [dragging, setDragging] = useState<string | null>(null);

  /** Moves a plan one place; shops see the plans in this order. */
  async function move(index: number, step: -1 | 1) {
    if (!plans || moving) return;
    const order = [...plans];
    const [plan] = order.splice(index, 1);
    order.splice(index + step, 0, plan);
    setPlans(order);
    await saveOrder(order);
  }

  /** While dragging: the dragged plan takes the place of the one under the pointer. */
  function dragOver(targetId: string) {
    if (!plans || !dragging || dragging === targetId) return;
    const from = plans.findIndex((p) => p.id === dragging);
    const to = plans.findIndex((p) => p.id === targetId);
    if (from < 0 || to < 0) return;
    const order = [...plans];
    const [plan] = order.splice(from, 1);
    order.splice(to, 0, plan);
    setPlans(order);
  }

  /** Saves positions 1, 2, 3… for the plans whose place changed. */
  async function saveOrder(order: Plan[]) {
    setMoving(true);
    const changed = order
      .map((item, position) => ({ item, position: position + 1 }))
      .filter(({ item, position }) => item.sort_order !== position);
    for (const { item, position } of changed) {
      const { error } = await sendAdmin("PATCH", `plans/${item.id}`, {
        sort_order: position,
      });
      if (error) {
        feedback.toast(error, "error");
        break;
      }
    }
    setMoving(false);
    await reload();
  }

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/plans"
      title="Plans"
      subtitle="What shops pay each month and what each plan allows. Drag the cards to set the order shops see. New shops get a 14-day free trial on Growth."
      breadcrumb={["Admin", "Platform", "Plans"]}
      actions={
        canEdit && (
          <button
            onClick={() => setEditing("new")}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="plus" className="h-4 w-4" />
            Add plan
          </button>
        )
      }
    >
      <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-3">
        {!plans &&
          [0, 1, 2].map((i) => (
            <div
              key={i}
              className="h-72 animate-pulse rounded-2xl bg-white ring-1 ring-slate-200/70"
            />
          ))}
        {plans?.map((plan, index) => (
          <div
            key={plan.id}
            draggable={canEdit && !moving}
            onDragStart={(event) => {
              event.dataTransfer.effectAllowed = "move";
              event.dataTransfer.setData("text/plain", plan.id);
              setDragging(plan.id);
            }}
            onDragOver={(event) => {
              if (!dragging) return;
              event.preventDefault();
              dragOver(plan.id);
            }}
            onDrop={(event) => event.preventDefault()}
            onDragEnd={() => {
              setDragging(null);
              if (plans) void saveOrder(plans);
            }}
            className={`rounded-2xl ${
              canEdit ? "cursor-grab active:cursor-grabbing" : ""
            } ${dragging === plan.id ? "opacity-40 outline-2 outline-offset-4 outline-dashed outline-accent" : ""}`}
          >
            <Card className={plan.is_active ? "" : "opacity-70"}>
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-2">
                  {canEdit && (
                    <span
                      title="Drag to change the order"
                      className="mt-0.5 text-slate-300"
                    >
                      <Icon name="grip" className="h-4 w-4" />
                    </span>
                  )}
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                      Position {index + 1}
                    </p>
                    <p className="text-lg font-bold text-navy">{plan.name}</p>
                    <p className="font-mono text-xs text-slate-400">
                      {plan.code}
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap justify-end gap-1.5">
                  {!plan.is_public && (
                    <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-muted">
                      Hidden
                    </span>
                  )}
                  {!plan.is_active && (
                    <span className="rounded-full bg-rose-50 px-2.5 py-1 text-xs font-semibold text-rose-600">
                      Closed
                    </span>
                  )}
                </div>
              </div>
              <p className="mt-4">
                <span className="text-3xl font-bold text-navy">
                  {formatMoney(plan.price_monthly_cents)}
                </span>
                <span className="text-sm text-muted"> / month</span>
              </p>
              {plan.description && (
                <p className="mt-1 text-sm text-muted">{plan.description}</p>
              )}
              <ul className="mt-5 space-y-2 text-sm">
                {LIMITS.map((limit) => (
                  <li
                    key={limit.key}
                    className="flex items-center justify-between"
                  >
                    <span className="text-muted">{limit.label}</span>
                    <span className="font-semibold text-navy">
                      {plan[limit.key] === null
                        ? "Unlimited"
                        : plan[limit.key]?.toLocaleString("en-US")}
                    </span>
                  </li>
                ))}
              </ul>
              <div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-4">
                <span className="text-sm text-muted">
                  <span className="font-bold text-navy">{plan.shops}</span> shop
                  {plan.shops === 1 ? "" : "s"}
                </span>
                {canEdit && (
                  <div className="flex items-center gap-1.5">
                    <button
                      onClick={() => move(index, -1)}
                      disabled={index === 0 || moving}
                      title="Show earlier"
                      aria-label={`Move ${plan.name} earlier`}
                      className="rounded-lg p-1.5 text-muted ring-1 ring-slate-200 hover:bg-slate-50 hover:text-navy disabled:opacity-30 disabled:hover:bg-transparent"
                    >
                      <Icon name="chevronLeft" className="h-4 w-4" />
                    </button>
                    <button
                      onClick={() => move(index, 1)}
                      disabled={index === plans.length - 1 || moving}
                      title="Show later"
                      aria-label={`Move ${plan.name} later`}
                      className="rounded-lg p-1.5 text-muted ring-1 ring-slate-200 hover:bg-slate-50 hover:text-navy disabled:opacity-30 disabled:hover:bg-transparent"
                    >
                      <Icon name="chevronRight" className="h-4 w-4" />
                    </button>
                    <button
                      onClick={() => setEditing(plan)}
                      className="rounded-lg px-3 py-1.5 text-xs font-semibold text-accent ring-1 ring-accent/30 hover:bg-accent/5"
                    >
                      Edit
                    </button>
                  </div>
                )}
              </div>
            </Card>
          </div>
        ))}
      </div>
      <div className="mt-6">
        <Card
          title="Add-ons"
          subtitle="Extras a shop turns on over its plan; their prices are added to its monthly invoice. Trial shops get all of them."
          flush
        >
          <AddonPrices getJson={getJson} canEdit={canEdit} />
        </Card>
      </div>
      {!canEdit && admin && (
        <p className="mt-6 text-center text-xs text-muted">
          Super and billing admins can edit plans.
        </p>
      )}
      {editing && (
        <PlanDialog
          plan={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={async () => {
            setEditing(null);
            await reload();
          }}
        />
      )}
    </AdminShell>
  );
}

function PlanDialog({
  plan,
  onClose,
  onSaved,
}: {
  plan: Plan | null;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const feedback = useFeedback();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  function limit(value: FormDataEntryValue | null) {
    const text = String(value ?? "").trim();
    return text ? Number(text) : null;
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body: Record<string, unknown> = {
      name: String(form.get("name")).trim(),
      description: String(form.get("description") ?? "").trim() || null,
      price_monthly_cents: Math.round(Number(form.get("price")) * 100),
      max_branches: limit(form.get("max_branches")),
      max_users: limit(form.get("max_users")),
      max_products: limit(form.get("max_products")),
      is_public: form.get("is_public") === "on",
      sort_order: Number(form.get("sort_order") || 0),
    };
    if (plan) {
      body.is_active = form.get("is_active") === "on";
    } else {
      body.code = String(form.get("code")).trim().toLowerCase();
    }
    setBusy(true);
    setError(null);
    const { error: failed } = plan
      ? await sendAdmin("PATCH", `plans/${plan.id}`, body)
      : await sendAdmin("POST", "plans", body);
    setBusy(false);
    if (failed) {
      setError(failed);
      return;
    }
    feedback.toast(plan ? `${body.name} saved` : `${body.name} added`);
    await onSaved();
  }

  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
    >
      <div
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <form
        onSubmit={submit}
        className="dialog-in relative max-h-[90vh] w-full max-w-lg space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
      >
        <h2 className="text-lg font-bold text-navy">
          {plan ? `Edit ${plan.name}` : "Add plan"}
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
            maxLength={60}
            required
            minLength={2}
            defaultValue={plan?.name}
            autoFocus
          />
          {plan ? (
            <TextInput
              label="Code"
              name="code_view"
              defaultValue={plan.code}
              disabled
            />
          ) : (
            <TextInput
              label="Code"
              name="code"
              maxLength={30}
              title="2–30 small letters, numbers or dashes"
              required
              pattern="[a-z0-9-]{2,30}"
              placeholder="e.g. enterprise"
              hint="Lowercase, can't change later"
            />
          )}
          <TextInput
            label="Price per month (USD)"
            name="price"
            max={100000}
            type="number"
            required
            min={0}
            step="0.01"
            defaultValue={
              plan ? (plan.price_monthly_cents / 100).toString() : ""
            }
          />
          <TextInput
            label="Order on the plans page"
            name="sort_order"
            min={0}
            max={10000}
            step={1}
            type="number"
            defaultValue={String(plan?.sort_order ?? 0)}
          />
        </div>
        <TextInput
          label="Short description"
          name="description"
          maxLength={255}
          defaultValue={plan?.description ?? ""}
        />
        <div>
          <p className="text-xs font-semibold text-muted">
            Limits (leave empty for unlimited)
          </p>
          <div className="mt-1.5 grid grid-cols-3 gap-3">
            {LIMITS.map((l) => (
              <TextInput
                key={l.key}
                label={l.label}
                name={l.key}
                step={1}
                type="number"
                min={1}
                placeholder="Unlimited"
                defaultValue={plan?.[l.key]?.toString() ?? ""}
              />
            ))}
          </div>
        </div>
        <label className="flex items-center gap-3 text-sm text-navy">
          <input
            type="checkbox"
            name="is_public"
            defaultChecked={plan?.is_public ?? true}
            className="accent-accent"
          />
          Show on the shops&apos; plans page
        </label>
        {plan && (
          <label className="flex items-center gap-3 text-sm text-navy">
            <input
              type="checkbox"
              name="is_active"
              defaultChecked={plan.is_active}
              className="accent-accent"
            />
            Open for new shops (shops already on it keep it)
          </label>
        )}
        <div className="flex justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>{plan ? "Save plan" : "Add plan"}</SaveButton>
        </div>
      </form>
    </div>
  );
}
