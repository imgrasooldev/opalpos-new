"use client";

import { Card } from "@/components/app-shell";
import { SelectInput, Toggle } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import {
  SaveBar,
  SettingsFrame,
  useSettingsSection,
  type ShopSettings,
} from "@/components/settings-frame";
import { useShop } from "@/components/shop-shell";

type AgeCheck = ShopSettings["age_check"];

export default function AgeVerificationPage() {
  const shop = useShop();
  const section = useSettingsSection(shop, "age_check");
  const a = section.draft;
  const locked = !section.canEdit;
  const set = (change: Partial<AgeCheck>) =>
    a && section.set({ ...a, ...change });

  return (
    <SettingsFrame
      shop={shop}
      active="/settings/age-verification"
      title="Age verification"
      subtitle="Check the customer's ID at checkout before selling tobacco and vape products."
    >
      <Card>
        <div className="flex items-start gap-4">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent">
            <Icon name="shield" />
          </span>
          <p className="text-sm text-muted">
            Federal law (Tobacco 21) makes 21 the minimum age for every tobacco
            and vape product in the US, and the FDA expects an ID check for
            anyone under 30. Selling to a minor can cost your shop heavy fines
            and its license. Your state may have stricter rules.
          </p>
        </div>
      </Card>

      <Card title="ID check">
        {!a ? (
          <div className="h-48 animate-pulse rounded-xl bg-slate-100" />
        ) : (
          <div className="space-y-4">
            <Toggle
              label="Check age at checkout"
              description="The cashier scans or enters the customer's date of birth before the sale can be paid."
              checked={a.enabled}
              disabled={locked}
              onChange={(enabled) => set({ enabled })}
            />
            {a.enabled && (
              <>
                <div className="grid gap-4 sm:grid-cols-2">
                  <SelectInput
                    label="Minimum age"
                    value={String(a.minimum_age)}
                    disabled={locked}
                    onChange={(e) =>
                      set({ minimum_age: Number(e.target.value) })
                    }
                    options={[18, 19, 20, 21, 22, 23, 24, 25].map((age) => [
                      String(age),
                      age === 21 ? "21 (federal law)" : String(age),
                    ])}
                  />
                  <SelectInput
                    label="When to ask"
                    value={a.when}
                    disabled={locked}
                    onChange={(e) =>
                      set({ when: e.target.value as AgeCheck["when"] })
                    }
                    options={[
                      [
                        "restricted_items",
                        "When the cart has an age-restricted product",
                      ],
                      ["every_sale", "On every sale"],
                    ]}
                    hint="Products are marked age-restricted on the product page."
                  />
                </div>
                <div className="divide-y divide-slate-100">
                  <Toggle
                    label="Allow typing the date of birth"
                    description="When the ID can't be scanned. Turn off to require a scan every time."
                    checked={a.allow_manual_entry}
                    disabled={locked}
                    onChange={(allow_manual_entry) =>
                      set({ allow_manual_entry })
                    }
                  />
                  <Toggle
                    label="Remember verified customers"
                    description="Skip the check for a saved customer whose ID was already checked."
                    checked={a.remember_verified_customers}
                    disabled={locked}
                    onChange={(remember_verified_customers) =>
                      set({ remember_verified_customers })
                    }
                  />
                </div>
              </>
            )}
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
