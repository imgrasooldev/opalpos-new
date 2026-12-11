import { typePhone } from "@/lib/customers";

/** Same rules as the API (app/core/phones.py): US = 10 digits, other countries = "+" and 8–15 digits. */
export function phoneProblem(value: string): string | null {
  const text = value.trim();
  if (!text) return null;
  const digits = text.replace(/\D/g, "");
  if (
    text.startsWith("+") &&
    !(text.startsWith("+1") && digits.length === 11)
  ) {
    return digits.length >= 8 && digits.length <= 15
      ? null
      : "Enter a valid phone number: + country code, then 7 to 14 digits.";
  }
  const us =
    digits.length === 11 && digits.startsWith("1") ? digits.slice(1) : digits;
  if (us.length !== 10 || "01".includes(us[0]) || "01".includes(us[3])) {
    return "Enter a 10-digit US phone number, e.g. (212) 555-0123.";
  }
  return null;
}

/** As typed: US numbers take the (212) 555-0123 shape and stop at 10 digits; "+" numbers stay as typed. */
export function shapePhone(value: string): string {
  return typePhone(value);
}

const EMAIL = /^[^\s@]+@[^\s@.]+(\.[^\s@.]+)*\.[A-Za-z]{2,}$/;

/** The browser lets "name@shop" through; the API needs a full address like name@shop.com. */
export function emailProblem(value: string): string | null {
  const text = value.trim();
  if (!text) return null;
  if (text.length > 254) return "This email is too long.";
  return EMAIL.test(text) ? null : "Enter a full email, e.g. name@example.com.";
}
