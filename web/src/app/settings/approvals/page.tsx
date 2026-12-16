"use client";

import { Card } from "@/components/app-shell";
import { TextInput, Toggle } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import {
  SaveBar,
  SettingsFrame,
  useSettingsSection,
  type ShopSettings,
} from "@/components/settings-frame";
import { useShop } from "@/components/shop-shell";

type Approvals = ShopSettings["approvals"];

export default function ApprovalsPage() {
  const shop = useShop();
  const section = useSettingsSection(shop, "approvals");
  const a = section.draft;
  const locked = !section.canEdit;
  const set = (change: Partial<Approvals>) =>
    a && section.set({ ...a, ...change });

  return (
    <SettingsFrame
      shop={shop}
      active="/settings/approvals"
      title="Manager approval"
      subtitle="Choose which register actions a cashier can't do alone. A manager types their own PIN on the register to approve."
    >
      <Card>
        <div className="flex items-start gap-4">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent">
            <Icon name="key" />
          </span>
          <p className="text-sm text-muted">
            Anyone whose role has <b>Manager approval</b> (User management →
            Roles) can approve, and never needs a second PIN themselves. Each
            approval is saved with the action, so the drawer history shows who
            approved it. Refunds, voids and discounts are added here when Sales
            is ready.
          </p>
        </div>
      </Card>

      <Card title="Cash drawer">
        {!a ? (
          <div className="h-40 animate-pulse rounded-xl bg-slate-100" />
        ) : (
          <div className="divide-y divide-slate-100">
            <div className="py-2">
              <Toggle
                label="Pay outs"
                description="Taking cash out of the drawer, e.g. to pay a supplier."
                checked={a.pay_out}
                disabled={locked}
                onChange={(pay_out) => set({ pay_out })}
              />
              {a.pay_out && (
                <div className="mt-3 max-w-xs">
                  <TextInput
                    label="Only when more than ($)"
                    type="number"
                    min={0}
                    step="0.01"
                    value={a.pay_out_over}
                    disabled={locked}
                    onChange={(e) => set({ pay_out_over: e.target.value })}
                    hint="0 = every pay out."
                  />
                </div>
              )}
            </div>
            <div className="py-2">
              <Toggle
                label="Ending a drawer that is over or short"
                description="When the cash counted doesn't match what should be in the drawer."
                checked={a.cash_difference}
                disabled={locked}
                onChange={(cash_difference) => set({ cash_difference })}
              />
              {a.cash_difference && (
                <div className="mt-3 max-w-xs">
                  <TextInput
                    label="By more than ($)"
                    type="number"
                    min={0}
                    step="0.01"
                    value={a.cash_difference_over}
                    disabled={locked}
                    onChange={(e) =>
                      set({ cash_difference_over: e.target.value })
                    }
                  />
                </div>
              )}
            </div>
          </div>
        )}
      </Card>

      <SaveBar
        dirty={section.dirty}
        busy={section.busy}
        onSave={section.save}
        onReset={section.reset}
      />
    </SettingsFrame>
  );
}
