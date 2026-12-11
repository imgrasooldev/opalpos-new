/** A server "validation_error" detail: which field (dotted path) and why. */
export type FieldError = { field: string; message: string };

export const FIELD_ERRORS_EVENT = "opal:field-errors";

/**
 * Tell the form that was just submitted which fields the server refused. FormValidation (in the root
 * layout) marks each matching field (by `name`) red with the message under it, like a browser check.
 */
export function announceFieldErrors(details: unknown) {
  if (typeof window === "undefined" || !Array.isArray(details)) return;
  const errors = details.filter(
    (d): d is FieldError =>
      !!d && typeof d.field === "string" && typeof d.message === "string",
  );
  if (errors.length) {
    window.dispatchEvent(
      new CustomEvent<FieldError[]>(FIELD_ERRORS_EVENT, { detail: errors }),
    );
  }
}

/** Pydantic's "Value error, Enter a valid zip" → "Enter a valid zip"; first letter upper-case. */
export function cleanMessage(message: string) {
  const text = message.replace(/^(Value|Assertion) error,\s*/i, "").trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/**
 * "Give at least one of these" (e.g. email or phone): when all are empty, mark the first field like a
 * browser check and return false. Typing in any of them clears it.
 */
export function requireOneOf(
  form: HTMLFormElement,
  names: string[],
  message: string,
): boolean {
  const fields = names
    .map((name) => form.elements.namedItem(name))
    .filter(
      (field): field is HTMLInputElement => field instanceof HTMLInputElement,
    );
  if (!fields.length || fields.some((field) => field.value.trim())) return true;
  const [first] = fields;
  first.setCustomValidity(message);
  const clear = () => {
    first.setCustomValidity("");
    // Lets FormValidation take the message away.
    first.dispatchEvent(new Event("change", { bubbles: true }));
    fields.forEach((field) => field.removeEventListener("input", clear));
  };
  fields.forEach((field) => field.addEventListener("input", clear));
  first.reportValidity();
  return false;
}
