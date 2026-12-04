/**
 * Shop web addresses: <slug>.<STORE_DOMAIN> (e.g. cloud-nine.opalpossystems.com).
 * Server only: STORE_DOMAIN is read at run time, so one Docker image works on any domain.
 */

const NOT_STORES = new Set(["app", "api", "www"]);
const SLUG = /^[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])$/;

/** The store slug of a Host header, or null for the main app address and anything else. */
export function storeFromHost(host: string | null): string | null {
  const domain = (process.env.STORE_DOMAIN ?? "")
    .toLowerCase()
    .replace(/^\.|\.$/g, "");
  if (!host || !domain) return null;
  const name = host.toLowerCase().split(":")[0];
  if (!name.endsWith(`.${domain}`)) return null;
  const slug = name.slice(0, -(domain.length + 1));
  return SLUG.test(slug) && !NOT_STORES.has(slug) ? slug : null;
}
