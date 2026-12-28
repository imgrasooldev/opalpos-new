/** When a register was last touched, shared by its tabs, and whether this tab is locked now. */

/** A register nobody touches this long locks itself. */
export const LOCK_AFTER_MS = 5 * 60_000;

const KEY = "opalpos_last_touch";
let locked = false;
let writtenAt = 0;

/** Someone is here. */
export function markActive(): void {
  if (Date.now() - writtenAt < 5_000) return;
  writtenAt = Date.now();
  try {
    localStorage.setItem(KEY, String(writtenAt));
  } catch {
    // No storage: this tab still counts by itself (writtenAt).
  }
}

/** A PIN was just accepted: starts the clock again even if the last touch was a moment ago. */
export function startClock(): void {
  writtenAt = 0;
  markActive();
}

export function isIdle(): boolean {
  let last = writtenAt;
  try {
    last = Math.max(last, Number(localStorage.getItem(KEY)) || 0);
  } catch {
    // See markActive.
  }
  if (!last) {
    markActive();
    return false;
  }
  return Date.now() - last > LOCK_AFTER_MS;
}

/** While locked the session is over but the page stays, so its open sale isn't lost. */
export function setScreenLocked(value: boolean): void {
  locked = value;
}

export function isScreenLocked(): boolean {
  return locked;
}
