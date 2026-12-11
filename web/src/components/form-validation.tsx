"use client";

import { useEffect, type KeyboardEvent as ReactKeyboardEvent } from "react";

import { emailProblem, phoneProblem, shapePhone } from "@/lib/contact-checks";
import {
  FIELD_ERRORS_EVENT,
  cleanMessage,
  type FieldError,
} from "@/lib/field-errors";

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
  if (field.validity.customError) return field.validationMessage;
  // The field's own words ("5-digit ZIP…") beat the browser's "Match the requested format".
  if (field.validity.patternMismatch && field.title) return field.title;
  if (field.validity.valueMissing) {
    return field instanceof HTMLSelectElement ||
      (field instanceof HTMLInputElement &&
        (field.type === "checkbox" || field.type === "radio"))
      ? "Please choose one."
      : "This field is required.";
  }
  return field.validationMessage;
}

/** The native value setter: React still sees a change made through it. Browser only. */
function setNativeValue(field: HTMLInputElement, value: string) {
  Object.getOwnPropertyDescriptor(
    HTMLInputElement.prototype,
    "value",
  )?.set?.call(field, value);
}

/** Our own checks the browser lacks: a real phone number, a full email. "" = fine. */
function contactProblem(field: Field): string {
  if (!(field instanceof HTMLInputElement) || field.disabled) return "";
  if (field.type === "tel") return phoneProblem(field.value) ?? "";
  if (field.type === "email" && !field.validity.typeMismatch)
    return emailProblem(field.value) ?? "";
  return "";
}

/** Before the browser checks a form: phone and email fields carry our reasons too. */
function checkContacts(form: HTMLFormElement) {
  form
    .querySelectorAll<HTMLInputElement>(
      'input[type="tel"], input[type="email"]',
    )
    .forEach((field) => {
      if (!field.validity.customError)
        field.setCustomValidity(contactProblem(field));
    });
}

const TEXT_TYPES = new Set([
  "text",
  "search",
  "email",
  "tel",
  "url",
  "password",
]);

const errors = new WeakMap<Field, HTMLElement>();

/**
 * Where the message goes: right under the field (before any hint). In a label, after the label's
 * child that holds the field; outside one, after the row the field sits in (e.g. next to a button).
 */
function placeAfter(field: Field): Element {
  const label = field.closest("label");
  let anchor: Element = field;
  if (label) {
    while (anchor.parentElement && anchor.parentElement !== label) {
      anchor = anchor.parentElement;
    }
    return anchor;
  }
  while (anchor.parentElement) {
    const style = getComputedStyle(anchor.parentElement);
    if (!style.display.includes("flex") || style.flexDirection !== "row") break;
    anchor = anchor.parentElement;
  }
  return anchor;
}

function errorFor(field: Field, create: boolean): HTMLElement | null {
  const existing = errors.get(field);
  if (existing?.isConnected) return existing;
  if (!create) return null;
  const element = document.createElement("span");
  element.setAttribute(ERROR_ATTR, "");
  element.setAttribute("role", "alert");
  placeAfter(field).insertAdjacentElement("afterend", element);
  errors.set(field, element);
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
  errors.delete(field);
}

/**
 * Every form in the app: a field left empty (or wrong) on submit turns red and says why under itself,
 * instead of the browser's bubble. The message goes away as soon as the field is filled in.
 */
export function FormValidation() {
  useEffect(() => {
    let focused = false;
    let lastForm: HTMLFormElement | null = null;

    /** Runs before the page's own submit handler: also refuse required text that is only spaces. */
    /** A click on a submit button (or Enter in a box) comes before the browser's own checks. */
    function onClick(event: Event) {
      const target = event.target;
      if (!(target instanceof Element)) return;
      const button = target.closest<HTMLButtonElement | HTMLInputElement>(
        'button:not([type="button"]):not([type="reset"]), input[type="submit"]',
      );
      if (button?.form) checkContacts(button.form);
    }

    function onSubmit(event: Event) {
      const form = event.target;
      if (!(form instanceof HTMLFormElement)) return;
      lastForm = form;
      const blank = Array.from(
        form.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>(
          "input[required], textarea[required]",
        ),
      ).filter(
        (field) =>
          !field.disabled &&
          field.value !== "" &&
          field.value.trim() === "" &&
          (field instanceof HTMLTextAreaElement || TEXT_TYPES.has(field.type)),
      );
      if (!blank.length) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      blank.forEach((field) =>
        field.setCustomValidity("This field is required."),
      );
      form.reportValidity();
    }

    /** The server refused some fields: mark them in the form just sent (matched by `name`). */
    function onServerErrors(event: Event) {
      const form = lastForm?.isConnected ? lastForm : null;
      if (!form) return;
      let first: Field | null = null;
      for (const { field, message } of (event as CustomEvent<FieldError[]>)
        .detail) {
        const parts = field.split(".");
        const names = [field, parts[parts.length - 1]];
        const target = names
          .map((name) =>
            form.querySelector<Field>(`[name="${CSS.escape(name)}"]`),
          )
          .find(Boolean);
        if (!target) continue;
        target.setCustomValidity(cleanMessage(message));
        showError(target);
        first ??= target;
      }
      first?.focus({ preventScroll: true });
      first?.scrollIntoView({ behavior: "smooth", block: "center" });
    }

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
      if (!isField(field)) return;
      if (
        event.type === "input" &&
        field instanceof HTMLInputElement &&
        field.type === "tel"
      ) {
        const shaped = shapePhone(field.value);
        // The native setter, so React still sees the change and keeps it.
        if (shaped !== field.value) setNativeValue(field, shaped);
      }
      const own = contactProblem(field);
      if (own || field.validity.customError) field.setCustomValidity(own); // edited: an old reason no longer applies
      if (!field.hasAttribute("aria-invalid")) return;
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
    document.addEventListener("submit", onSubmit, true);
    document.addEventListener("click", onClick, true);
    window.addEventListener(FIELD_ERRORS_EVENT, onServerErrors);
    document.addEventListener("input", onChange, true);
    document.addEventListener("change", onChange, true);
    document.addEventListener("reset", onReset, true);
    return () => {
      document.removeEventListener("invalid", onInvalid, true);
      document.removeEventListener("submit", onSubmit, true);
      document.removeEventListener("click", onClick, true);
      window.removeEventListener(FIELD_ERRORS_EVENT, onServerErrors);
      document.removeEventListener("input", onChange, true);
      document.removeEventListener("change", onChange, true);
      document.removeEventListener("reset", onReset, true);
    };
  }, []);

  return null;
}

/**
 * Small app-wide behaviour: Escape closes the dialog on top (as a click outside it would), and the
 * mouse wheel never changes a number field by accident (it scrolls the page instead).
 */
export function UiHelpers() {
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      const dialogs = document.querySelectorAll<HTMLElement>(
        '[aria-modal="true"]',
      );
      const top = dialogs[dialogs.length - 1];
      const backdrop = top?.firstElementChild;
      if (
        backdrop instanceof HTMLElement &&
        backdrop.classList.contains("absolute") &&
        backdrop.classList.contains("inset-0")
      ) {
        backdrop.click();
      }
    }

    function onWheel() {
      const field = document.activeElement;
      if (field instanceof HTMLInputElement && field.type === "number") {
        field.blur();
      }
    }

    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("wheel", onWheel, { passive: true });
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("wheel", onWheel);
    };
  }, []);

  return null;
}

/**
 * For big editors: Enter in a text box (a barcode scanner ends with Enter) must not save the whole
 * form. Only the Save button does.
 */
export function blockEnterSubmit(event: ReactKeyboardEvent<HTMLFormElement>) {
  if (
    event.key === "Enter" &&
    event.target instanceof HTMLInputElement &&
    event.target.type !== "submit"
  ) {
    event.preventDefault();
  }
}
