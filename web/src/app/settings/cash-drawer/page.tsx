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

type DrawerRules = ShopSettings["drawer"];

export default function CashDrawerSettingsPage() {
  const shop = useShop();
  const section = useSettingsSection(shop, "drawer");
  const d = section.draft;
  const locked = !section.canEdit;
  const set = (change: Partial<DrawerRules>) =>
    d && section.set({ ...d, ...change });

  return (
    <SettingsFrame
      shop={shop}
      active="/settings/cash-drawer"
      title="Cash drawer"
      subtitle="Rules for the cash drawer on every register."
    >
      <Card>
        <div className="flex items-start gap-4">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent">
            <Icon name="card" />
          </span>
          <p className="text-sm text-muted">
            Each register has one drawer, shared by everyone who works on it.
            Cashiers switch in with their PIN, and every pay in, pay out, safe
            drop and count is saved with their name. When cashiers hand over,
            they can count the drawer so each shift&apos;s cash is checked.
          </p>
        </div>
      </Card>

      <Card title="Every day">
        {!d ? (
          <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
        ) : (
          <div className="space-y-4 py-2">
            <Toggle
              label="End drawers by themselves every night"
              description="A drawer nobody ended is ended for you. Its cash is counted the next day, or by a manager in Cash drawers."
              checked={d.auto_close}
              disabled={locked}
              onChange={(auto_close) => set({ auto_close })}
            />
            <div className="grid max-w-xl gap-4 sm:grid-cols-2">
              <TextInput
                label="End them at"
                type="time"
                value={d.auto_close_at}
                disabled={locked || !d.auto_close}
                onChange={(e) =>
                  e.target.value && set({ auto_close_at: e.target.value })
                }
                hint="In your shop's time zone. Open past midnight? Pick a time after you close, e.g. 3:00 AM."
              />
              <TextInput
                label="Starting cash ($)"
                type="number"
                min={0}
                step="0.01"
                placeholder="Ask every time"
                value={d.starting_cash ?? ""}
                disabled={locked}
                onChange={(e) => set({ starting_cash: e.target.value || null })}
                hint="The first PIN of the day starts the drawer with this amount. Empty = the cashier types it."
              />
            </div>
          </div>
        )}
      </Card>

      <Card title="Counting">
        {!d ? (
          <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
        ) : (
          <div className="py-2">
            <Toggle
              label="Blind count"
              description="Cashiers count the drawer without seeing how much should be in it. Managers still see the expected cash and the difference."
              checked={d.blind_count}
              disabled={locked}
              onChange={(blind_count) => set({ blind_count })}
            />
          </div>
        )}
      </Card>

      <Card title="Safe drops">
        {!d ? (
          <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
        ) : (
          <div className="max-w-xs py-2">
            <TextInput
              label="Remind to drop cash above ($)"
              type="number"
              min={0}
              step="0.01"
              value={d.drop_over}
              disabled={locked}
              onChange={(e) => set({ drop_over: e.target.value })}
              hint="The register asks to move cash to the safe once the drawer holds more than this. 0 = off."
            />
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
