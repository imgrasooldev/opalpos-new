/** Light, dark or auto (follows the computer). Kept per browser; the colors are in app/globals.css. */

export type Theme = "light" | "dark" | "auto";

export const THEME_KEY = "opalpos-theme";

/** Runs in <head> before the first paint, so a dark screen never flashes white. */
export const THEME_SCRIPT = `(function(){var m=matchMedia("(prefers-color-scheme: dark)");function a(){var t="light";try{t=localStorage.getItem("${THEME_KEY}")||t}catch(e){}document.documentElement.dataset.theme=t==="dark"||(t==="auto"&&m.matches)?"dark":"light"}a();m.addEventListener("change",a);addEventListener("storage",a);addEventListener("${THEME_KEY}",a)})()`;

export function readTheme(): Theme {
  try {
    const saved = localStorage.getItem(THEME_KEY);
    return saved === "dark" || saved === "auto" ? saved : "light";
  } catch {
    return "light";
  }
}

export function setTheme(theme: Theme) {
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {
    // Storage blocked: the choice can't be kept.
  }
  window.dispatchEvent(new Event(THEME_KEY));
}

export function subscribeTheme(onChange: () => void) {
  window.addEventListener(THEME_KEY, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(THEME_KEY, onChange);
    window.removeEventListener("storage", onChange);
  };
}
