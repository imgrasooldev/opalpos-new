import { Card } from "@/components/app-shell";
import { Icon } from "@/components/icons";

/** Shown instead of a page the signed-in person's role doesn't allow. */
export function NoAccess({ what }: { what: string }) {
  return (
    <Card title="No access">
      <div className="flex items-center gap-4">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-muted">
          <Icon name="lock" />
        </span>
        <p className="text-sm text-muted">
          Your role can&apos;t see {what}. Ask the shop owner if you need it.
        </p>
      </div>
    </Card>
  );
}
