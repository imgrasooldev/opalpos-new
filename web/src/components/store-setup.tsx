"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Icon, type IconName } from "@/components/icons";
import { can, type Me, type Shop } from "@/components/shop-shell";

type Facts = {
  name: string;
  /** Saved already: shown as done, or asked for. */
  address: boolean;
  tax: boolean;
  products: boolean;
  register: boolean;
};

type Step = {
  title: string;
  text: string;
  done: boolean;
  button?: string;
  href?: string;
};

const hiddenKey = (me: Me) => `opalpos.setup.hidden.${me.business_id}`;

/** People who set a shop up see its steps; a cashier never does. */
function setsUp(me: Me) {
  return (
    can(me, "products.add") &&
    can(me, "registers.view") &&
    can(me, "sales.view")
  );
}

/**
 * The steps of a shop that has not sold anything yet. undefined: still checking;
 * null: nothing to set up (or hidden here), show the usual dashboard.
 */
export function useStoreSetup({ me, request }: Shop) {
  const [facts, setFacts] = useState<Facts | null | undefined>(undefined);

  useEffect(() => {
    if (!me) return;
    let active = true;
    const show = (value: Facts | null) => active && setFacts(value);
    async function check(user: Me) {
      if (!setsUp(user) || localStorage.getItem(hiddenKey(user)) === "1") {
        return show(null);
      }
      const sales = await request<{ total: number }>(
        "GET",
        "sales?page=1&page_size=1",
      );
      if (!sales.data || sales.data.total > 0) return show(null);
      const [business, branches, taxes, products, registers] =
        await Promise.all([
          request<{ name: string }>("GET", "business"),
          request<{ address: string | null; is_active: boolean }[]>(
            "GET",
            "branches",
          ),
          request<{ is_active: boolean }[]>("GET", "taxes"),
          request<{ total: number }>("GET", "products?page=1&page_size=1"),
          request<{ paired: boolean }[]>("GET", "registers"),
        ]);
      if (!business.data || !products.data || !registers.data) {
        return show(null);
      }
      show({
        name: business.data.name,
        address: (branches.data ?? []).some((b) => b.is_active && b.address),
        tax: (taxes.data ?? []).some((t) => t.is_active),
        products: products.data.total > 0,
        register: registers.data.some((r) => r.paired),
      });
    }
    void check(me);
    return () => {
      active = false;
    };
  }, [me, request]);

  function hide() {
    if (me) localStorage.setItem(hiddenKey(me), "1");
    setFacts(null);
  }

  return { facts, hide };
}

function stepsOf(facts: Facts): Step[] {
  const missing = !facts.address
    ? facts.tax
      ? "Your store is open. Add its address, so it prints on receipts."
      : "Your store is open. Add its address and sales tax."
    : "Name and address are saved. Add your sales tax.";
  return [
    {
      title: "Create your store",
      done: true,
      ...(facts.address && facts.tax
        ? { text: "Name, address and sales tax are saved." }
        : {
            text: missing,
            button: facts.address ? "Add sales tax" : "Add address",
            href: facts.address ? "/settings/taxes" : "/settings/branches",
          }),
    },
    {
      title: "Add your products",
      text: facts.products
        ? "Your products are in."
        : "Type them in, import a file, or pick from the library.",
      done: facts.products,
      button: "Add products",
      href: "/items",
    },
    {
      title: "Set up a register",
      text: facts.register
        ? "Your register is ready."
        : "Get an 8-digit code and type it on the register.",
      done: facts.register,
      button: "Set up register",
      href: "/settings/registers",
    },
    {
      title: "Ring up your first sale",
      text: "Your numbers show up here right after it.",
      done: false,
    },
  ];
}

const COUNT = ["", "One step", "Two steps", "Three steps"];

/** "Three steps and your store is ready to sell." */
export function setupSubtitle(facts: Facts) {
  const left = stepsOf(facts).filter((step) => !step.done).length;
  return `${COUNT[left]} and your store is ${left === 1 ? "up and running" : "ready to sell"}.`;
}

const PANEL = "rounded-2xl bg-white ring-1 ring-slate-100";

export function StoreSetup({
  me,
  facts,
  onHide,
}: {
  me: Me;
  facts: Facts;
  onHide: () => void;
}) {
  const steps = stepsOf(facts);
  const done = steps.filter((step) => step.done).length;
  const current = steps.findIndex((step) => !step.done);
  return (
    <div className="space-y-5">
      <section className={`${PANEL} overflow-hidden`}>
        <div className="flex items-center gap-5 border-b border-slate-100 px-5 py-5 sm:px-7">
          <p className="whitespace-nowrap text-sm font-semibold text-navy">
            {done} of {steps.length} done
          </p>
          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-50">
            <div
              className="h-full rounded-full bg-accent"
              style={{ width: `${(done / steps.length) * 100}%` }}
            />
          </div>
        </div>
        <ol className="divide-y divide-slate-100">
          {steps.map((step, index) => {
            const now = index === current;
            return (
              <li
                key={step.title}
                aria-current={now ? "step" : undefined}
                className={`flex flex-wrap items-center gap-x-5 gap-y-3 px-5 py-5 sm:flex-nowrap sm:px-7 ${now ? "bg-active/25" : ""}`}
              >
                <span
                  className={`flex h-[38px] w-[38px] shrink-0 items-center justify-center rounded-full text-sm font-semibold ${
                    step.done
                      ? "bg-emerald-50 text-emerald-700"
                      : now
                        ? "bg-accent text-white"
                        : "text-muted ring-1 ring-slate-200"
                  }`}
                >
                  {step.done ? (
                    <Icon name="check" className="h-[18px] w-[18px]" />
                  ) : (
                    index + 1
                  )}
                </span>
                {/* On a phone the button goes under the words. */}
                <div className="min-w-0 flex-[1_0_calc(100%-58px)] sm:flex-1">
                  <p
                    className={`font-semibold ${step.done ? "text-slate-400" : "text-navy"}`}
                  >
                    {step.title}
                  </p>
                  <p className="mt-0.5 text-sm text-muted">{step.text}</p>
                </div>
                {step.href && (!step.done || index === 0) && (
                  <Link
                    href={step.href}
                    className={`ml-[58px] inline-flex h-[42px] shrink-0 items-center rounded-xl px-4 text-sm font-semibold sm:ml-0 ${
                      now
                        ? "bg-accent text-white hover:bg-accent/90"
                        : "text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50 hover:text-navy"
                    }`}
                  >
                    {step.button}
                  </Link>
                )}
              </li>
            );
          })}
        </ol>
      </section>

      <div className="grid gap-5 md:grid-cols-2">
        <Shortcut
          href="/items/library"
          icon="box"
          title="Product library"
          text="Thousands of smoke and vape items, ready to add with their variations."
        />
        {can(me, "users.view") && (
          <Shortcut
            href="/users"
            icon="user"
            title="Add your cashiers"
            text="Each one gets a 4-digit PIN for the register."
          />
        )}
      </div>

      <p className="text-center">
        <button
          type="button"
          onClick={onHide}
          className="text-sm font-medium text-muted hover:text-navy hover:underline"
        >
          Show the full dashboard
        </button>
      </p>
    </div>
  );
}

function Shortcut({
  href,
  icon,
  title,
  text,
}: {
  href: string;
  icon: IconName;
  title: string;
  text: string;
}) {
  return (
    <Link
      href={href}
      className={`${PANEL} flex items-center gap-4 px-6 py-5 transition hover:ring-accent/40`}
    >
      <Icon name={icon} className="h-[22px] w-[22px] shrink-0 text-accent" />
      <span className="min-w-0 flex-1">
        <span className="block font-semibold text-navy">{title}</span>
        <span className="mt-0.5 block text-sm text-muted">{text}</span>
      </span>
      <Icon
        name="chevronRight"
        className="h-[18px] w-[18px] shrink-0 text-slate-400"
      />
    </Link>
  );
}
