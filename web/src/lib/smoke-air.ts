// The air around the smoke. A mouse that moves pushes the air in front of it, the air turns back on both
// sides, and the swirl rises with the smoke until it is gone. Kept on a small grid over the panel.

const COLUMNS = 30;
const ROWS = 36;
const WIDE = COLUMNS + 1;
const CELLS = WIDE * (ROWS + 1);

/** All lengths are in the units of the smoke's width, times in seconds. */
const REACH = 74;
/** How much of its own speed the mouse gives to the air in a second. */
const DRAG = 4.8;
/** A mouse that rests still keeps the smoke a little away. */
const PART = 60;
const FASTEST = 1100;
/** How fast a swirl goes up, and how long its speed and its bend last. */
const RISE = 62;
const SPEED_LASTS = 0.6;
const BEND_LASTS = 1.5;
/** How fast a sharp bend becomes a round one. */
const SPREAD = 6;
/** The most the smoke is moved. */
const MOST = 88;
/** The mouse's speed is taken over this time, so a jump of the hand is not a jump of the smoke. */
const STEADY = 0.09;

export type Place = { x: number; y: number };

export function smokeAir(width: number, height: number) {
  // Sideways and up: the speed of the air, and how far it has carried the smoke.
  let field = new Float32Array(CELLS * 4);
  let next = new Float32Array(CELLS * 4);
  let mouse: Place | null = null;
  let speedX = 0;
  let speedY = 0;
  let calm = true;

  const push = (x: number, y: number, tall: number, seconds: number) => {
    for (let r = 0; r <= ROWS; r++) {
      const dy = (r / ROWS) * tall - y;
      if (Math.abs(dy) > REACH * 3.5) continue;
      for (let c = 0; c < WIDE; c++) {
        const dx = (c / COLUMNS) * width - x;
        const near = Math.exp(-(dx * dx + dy * dy) / (2 * REACH * REACH));
        if (near < 0.002) continue;
        // Forward in the middle and back at the sides, so no air is made or lost.
        const turn = (speedX * dy - speedY * dx) / (REACH * REACH);
        const n = (r * WIDE + c) * 4;
        field[n] +=
          near *
          seconds *
          (DRAG * (speedX - turn * dy) + (PART * dx) / REACH);
        field[n + 1] += near * seconds * DRAG * (speedY + turn * dx);
      }
    }
  };

  /** Moves the air on. `tall` is the height of the panel in the units of its width. */
  const step = (seconds: number, target: Place | null, tall: number) => {
    if (seconds <= 0) return;
    const to = target && { x: target.x, y: (target.y / height) * tall };
    if (to) {
      const from = mouse ?? to;
      const part = 1 - Math.exp(-seconds / STEADY);
      speedX += ((to.x - from.x) / seconds - speedX) * part;
      speedY += ((to.y - from.y) / seconds - speedY) * part;
      const fast = Math.hypot(speedX, speedY);
      if (fast > FASTEST) {
        speedX *= FASTEST / fast;
        speedY *= FASTEST / fast;
      }
      // A quick hand is in many places within one frame.
      const way = Math.hypot(to.x - from.x, to.y - from.y);
      const stops = Math.min(6, Math.max(1, Math.ceil((way * 2) / REACH)));
      for (let s = 1; s <= stops; s++) {
        push(
          from.x + ((to.x - from.x) * s) / stops,
          from.y + ((to.y - from.y) * s) / stops,
          tall,
          seconds / stops,
        );
      }
      calm = false;
    } else {
      speedX = 0;
      speedY = 0;
    }
    mouse = to;
    if (calm) return;

    const slower = Math.exp(-seconds / SPEED_LASTS);
    const back = Math.exp(-seconds / BEND_LASTS);
    // What is here now was a little lower before.
    const lower = Math.min(1, (RISE * seconds * ROWS) / tall);
    const spread = Math.min(0.3, seconds * SPREAD);
    let most = 0;
    for (let r = 0; r <= ROWS; r++) {
      for (let c = 0; c < WIDE; c++) {
        const n = (r * WIDE + c) * 4;
        const below = r < ROWS ? n + WIDE * 4 : n;
        const above = r > 0 ? n - WIDE * 4 : n;
        const left = c > 0 ? n - 4 : n;
        const right = c < COLUMNS ? n + 4 : n;
        for (let part = 0; part < 4; part++) {
          const came = field[n + part] * (1 - lower) + field[below + part] * lower;
          next[n + part] =
            came * (1 - spread) +
            (field[left + part] +
              field[right + part] +
              field[above + part] +
              field[below + part]) *
              0.25 *
              spread;
        }
        next[n] *= slower;
        next[n + 1] *= slower;
        next[n + 2] = (next[n + 2] + next[n] * seconds) * back;
        next[n + 3] = (next[n + 3] + next[n + 1] * seconds) * back;
        most = Math.max(most, Math.abs(next[n + 2]), Math.abs(next[n + 3]));
      }
    }
    [field, next] = [next, field];
    if (!to && most < 0.05) {
      field.fill(0);
      calm = true;
    }
  };

  /** Moves points of the smoke by what the air did to them. `held` is how much each one gives way, 0 to 1. */
  const carry = (
    xs: Float64Array,
    ys: Float64Array,
    held: Float64Array,
    tall: number,
  ) => {
    if (calm) return;
    const unit = height / tall;
    for (let n = 0; n < xs.length; n++) {
      const gx = Math.min(COLUMNS - 0.001, Math.max(0, (xs[n] / width) * COLUMNS));
      const gy = Math.min(ROWS - 0.001, Math.max(0, (ys[n] / height) * ROWS));
      const c = Math.floor(gx);
      const r = Math.floor(gy);
      const a = gx - c;
      const b = gy - r;
      const at = (r * WIDE + c) * 4 + 2;
      const under = at + WIDE * 4;
      const sideways =
        (field[at] * (1 - a) + field[at + 4] * a) * (1 - b) +
        (field[under] * (1 - a) + field[under + 4] * a) * b;
      const upright =
        (field[at + 1] * (1 - a) + field[at + 5] * a) * (1 - b) +
        (field[under + 1] * (1 - a) + field[under + 5] * a) * b;
      const far = Math.hypot(sideways, upright);
      const give = (held[n % held.length] * MOST) / (MOST + far);
      xs[n] += sideways * give;
      ys[n] += upright * give * unit;
    }
  };

  return { step, carry };
}
