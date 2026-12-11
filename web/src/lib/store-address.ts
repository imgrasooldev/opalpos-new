/** Shop web addresses (<slug>.<domain>) on the client: the same rules as the API. */

export const SLUG_PATTERN = "[a-zA-Z0-9][a-zA-Z0-9\\-]*[a-zA-Z0-9]";

/** "Cloud Nine Smoke Shop" -> "cloud-nine-smoke-shop", as the API makes it when none is given. */
export function suggestSlug(name: string) {
  const slug = name
    .normalize("NFKD")
    .replace(/[^\x00-\x7f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 40)
    .replace(/-+$/, "");
  if (!slug) return "";
  return slug.length < 3 ? `${slug}-store` : slug;
}
