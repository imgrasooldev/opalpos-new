"use client";

import { useEffect } from "react";

type Field = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement;

const ERROR_ATTR = "data-field-error";

function isField(target: EventTarget | null): target is Field {
  return (
    target instanceof HTMLInputElement ||
    target instanceof HTMLSelectElement ||
    target instanceof HTMLTextAreaElement
  );
}

function messageFor(field: Field) {
  if (field.validity.valueMissing) {
    return field instanceof HTMLSelectElement ||
      (field instanceof HTMLInputElement &&
        (field.type === "checkbox" || field.type === "radio"))
      ? "Please choose one."
      : "This field is required.";
  }
  return field.validationMessage;
}

/** Where the message goes: the end of the field's label, or right after the field. */
function errorFor(field: Field, create: boolean): HTMLElement | null {
  const holder = field.closest("label");
  const existing = holder
    ? holder.querySelector<HTMLElement>(`[${ERROR_ATTR}]`)
    : field.nextElementSibling?.hasAttribute(ERROR_ATTR)
      ? (field.nextElementSibling as HTMLElement)
      : null;
  if (existing || !create) return existing;
  const element = document.createElement("span");
  element.setAttribute(ERROR_ATTR, "");
  element.setAttribute("role", "alert");
  element.className = "mt-1 block text-xs font-medium text-rose-600";
  if (holder) holder.appendChild(element);
  else field.insertAdjacentElement("afterend", element);
  return element;
}

function showError(field: Field) {
  field.setAttribute("aria-invalid", "true");
  const element = errorFor(field, true);
  if (element) element.textContent = messageFor(field);
}

function clearError(field: Field) {
  field.removeAttribute("aria-invalid");
  errorFor(field, false)?.remove();
}

/**
 * Every form in the app: a field left empty (or wrong) on submit turns red and says why under itself,
 * instead of the browser's bubble. The message goes away as soon as the field is filled in.
 */
export function FormValidation() {
  useEffect(() => {
    let focused = false;

    function onInvalid(event: Event) {
      if (!isField(event.target)) return;
      event.preventDefault(); // no browser bubble: the message shows under the field
      const field = event.target;
      field.form?.setAttribute("data-tried", "");
      showError(field);
      if (!focused) {
        focused = true;
        field.focus({ preventScroll: true });
        field.scrollIntoView({ behavior: "smooth", block: "center" });
        // Next submit can focus its first wrong field again.
        window.setTimeout(() => (focused = false), 0);
      }
    }

    function onChange(event: Event) {
      const field = event.target;
      if (!isField(field) || !field.hasAttribute("aria-invalid")) return;
      if (field.checkValidity()) clearError(field);
      else showError(field);
    }

    function onReset(event: Event) {
      const form = event.target;
      if (!(form instanceof HTMLFormElement)) return;
      form.removeAttribute("data-tried");
      form
        .querySelectorAll<Field>("[aria-invalid]")
        .forEach((field) => clearError(field));
    }

    document.addEventListener("invalid", onInvalid, true);
    document.addEventListener("input", onChange, true);
    document.addEventListener("change", onChange, true);
    document.addEventListener("reset", onReset, true);
    return () => {
      document.removeEventListener("invalid", onInvalid, true);
      document.removeEventListener("input", onChange, true);
      document.removeEventListener("change", onChange, true);
      document.removeEventListener("reset", onReset, true);
    };
  }, []);

  return null;
}
