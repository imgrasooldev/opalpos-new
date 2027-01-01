"use client";

import { useEffect, useRef } from "react";

// Each color is one thin sheet of smoke, made of many soft threads that rise side by side while
// waves bend them. Where the sheet folds, the threads lie on each other and make the bright lines
// of real smoke. The register app draws its smoke the same way.

/** The smoke is worked out in this space and drawn in the size of the panel. */
const WIDTH = 683;
const HEIGHT = 384;

const THREADS = 54;
const ROWS = 80;
const ROW = ROWS + 1;
const POINTS = THREADS * ROW;

/** The thinnest a thread can be, and the most one thread can cover. */
const THIN = 2.4;
const MOST = 0.12;

/** Where the smoke stands, 0 to 1 from the left. */
const CENTER = 0.47;
/** Slower than real time: it should not pull the eye from the form. */
const SPEED = 0.55;
/** The moment it starts at, when the smoke has a good shape. */
const START = 7.2;
const FADE_IN = 1.4;
/** A machine that needs longer than this for a frame, in ms, gets a still picture instead. */
const SLOW = 55;
const FRAMES_TO_JUDGE = 31;
/** A page that is still loading is slow on any machine: it is not judged in its first seconds. */
const SETTLE = 2000;

/** The smoke leans away from the mouse: how far at most, and how far up and across it is felt. */
const LEAN = { most: 38, up: 62, across: 120 };
/** Seconds the smoke needs to follow the mouse, and to come back when it is gone. */
const FOLLOW = 0.45;

/** Red, green, blue and strength of each sheet. */
const TONES = [
  [0x14, 0x8c, 0xa0, 0.26],
  [0x7c, 0x8a, 0xa0, 0.26],
  [0x5a, 0x6b, 0x7e, 0.165],
] as const;

/** Turns up the sheet, turns across it, how fast it rises, how far it bends, and how much it curls. */
const WAVES = [
  { up: 4.6, across: 1.9, speed: 0.5, size: 92, grow: 1.6, curl: 0.1 },
  { up: 11.5, across: 3.1, speed: 1.25, size: 40, grow: 1.5, curl: 0.55 },
  { up: 21, across: 4.2, speed: 2.3, size: 19, grow: 1.4, curl: 0.8 },
  { up: 37, across: 6.5, speed: 3.9, size: 7, grow: 1.4, curl: 0.9 },
];

const VERTEX = `attribute vec2 place; attribute float alpha; varying float cover;
uniform vec2 space;
void main() {
  cover = alpha;
  gl_Position = vec4(place.x / space.x * 2. - 1., 1. - place.y / space.y * 2., 0., 1.);
}`;

const FRAGMENT = `precision mediump float; varying float cover; uniform vec3 tone;
void main() { gl_FragColor = vec4(tone * cover, cover); }`;

/** Where the mouse is, in the space of the smoke, and how much of it is felt, 0 to 1. */
type Mouse = { x: number; y: number; felt: number };

/** 0 to 1, soft at both ends. */
function ease(x: number): number {
  const t = Math.min(1, Math.max(0, x));
  return t * t * (3 - 2 * t);
}

/** Every point of a thread has a left side, a middle and a right side. */
function triangles(): Uint16Array {
  const corners = [0, 1, 3, 1, 4, 3, 1, 2, 4, 2, 5, 4];
  const list = new Uint16Array(THREADS * ROWS * corners.length);
  let n = 0;
  for (let i = 0; i < THREADS; i++) {
    for (let j = 0; j < ROWS; j++) {
      for (const corner of corners) {
        list[n++] = (i * ROW + j) * 3 + corner;
      }
    }
  }
  return list;
}

/** Works out the smoke of one moment. It keeps its lists, so a frame asks for no new memory. */
function smokeShape() {
  const xs = new Float64Array(POINTS);
  const ys = new Float64Array(POINTS);
  const sinUp = new Float64Array(ROW);
  const cosUp = new Float64Array(ROW);
  const out = new Float32Array(POINTS * 9);
  const bend = WAVES.map((wave) =>
    Float64Array.from(
      { length: ROW },
      (_, j) => wave.size * (j / ROWS) ** wave.grow,
    ),
  );
  // It comes in at the bottom and is gone at the top.
  const fade = Float64Array.from({ length: ROW }, (_, j) => {
    const p = j / ROWS;
    return ease(p / 0.15) * (1 - ease((p - 0.35) / 0.65)) * (0.22 + 2.6 * p);
  });
  // Thin at the two sides of a sheet, and not even in between, as smoke never is.
  const strength = TONES.map((_, k) =>
    Float64Array.from(
      { length: THREADS },
      (_, i) =>
        Math.sin((Math.PI * (i + 0.5)) / THREADS) ** 1.3 *
        (1 +
          0.4 * Math.sin(i * 0.31 + k * 2) +
          0.2 * Math.sin(i * 0.73 + k * 5)),
    ),
  );

  return (
    k: number,
    seconds: number,
    wide: number,
    strong: number,
    mouse: Mouse,
  ) => {
    for (let j = 0; j < ROW; j++) {
      const p = j / ROWS;
      const height = HEIGHT * (1.03 - p * 1.12);
      const rest =
        CENTER * WIDTH +
        Math.sin(p * 3.6 - seconds * 0.38 + k * 0.9) * p * 52 * wide;
      // Nothing when the mouse is right on the smoke, so it never jumps from one side to the other.
      const side = (rest - mouse.x) / (LEAN.across * wide);
      const near = (height - mouse.y) / LEAN.up;
      const middle =
        rest +
        mouse.felt *
          LEAN.most *
          wide *
          2.3 *
          side *
          Math.exp(-(side * side * 2 + (near * near) / 2));
      const space = ((16 + 95 * p * p) / (THREADS - 1)) * wide;
      for (let i = 0; i < THREADS; i++) {
        xs[i * ROW + j] = middle + (i - (THREADS - 1) / 2) * space;
        ys[i * ROW + j] = height;
      }
    }
    WAVES.forEach((wave, n) => {
      // sin(a + b) from the sines of a and b, so only a few are worked out.
      for (let j = 0; j < ROW; j++) {
        const a = (wave.up * j) / ROWS - wave.speed * seconds;
        sinUp[j] = bend[n][j] * Math.sin(a);
        cosUp[j] = bend[n][j] * Math.cos(a);
      }
      for (let i = 0; i < THREADS; i++) {
        const b = (wave.across * i) / (THREADS - 1) + k * (2.4 + n * 1.3);
        const sinB = Math.sin(b);
        const cosB = Math.cos(b);
        for (let j = 0; j < ROW; j++) {
          xs[i * ROW + j] += (sinUp[j] * cosB + cosUp[j] * sinB) * wide;
          ys[i * ROW + j] += (cosUp[j] * cosB - sinUp[j] * sinB) * wave.curl;
        }
      }
    });
    for (let i = 0; i < THREADS; i++) {
      const left = i === 0 ? 0 : -ROW;
      const right = i === THREADS - 1 ? 0 : ROW;
      const part = left === 0 || right === 0 ? 1 : 0.5;
      for (let j = 0; j < ROW; j++) {
        const n = i * ROW + j;
        const below = j === 0 ? n : n - 1;
        const above = j === ROWS ? n : n + 1;
        const inX = xs[n] - xs[below];
        const inY = ys[n] - ys[below];
        const outX = xs[above] - xs[n];
        const outY = ys[above] - ys[n];
        const length = Math.sqrt((inX + outX) ** 2 + (inY + outY) ** 2);
        // 1 where the thread is straight, 0 where it turns back on itself. There it fades, or its
        // corners would show.
        const straight =
          length /
          (Math.sqrt(inX * inX + inY * inY) +
            Math.sqrt(outX * outX + outY * outY) +
            0.001);
        const dx = (inX + outX) / (length + 0.001);
        const dy = (inY + outY) / (length + 0.001);
        // The space to the next threads, straight across this one.
        const space =
          ((xs[n + right] - xs[n + left]) * dy -
            (ys[n + right] - ys[n + left]) * dx) *
          part;
        const half = Math.sqrt(THIN * THIN + space * space * 2.2);
        const v = n * 9;
        out[v] = xs[n] + dy * half;
        out[v + 1] = ys[n] - dx * half;
        out[v + 3] = xs[n];
        out[v + 4] = ys[n];
        out[v + 5] =
          Math.min(
            MOST,
            (TONES[k][3] * strength[k][i] * fade[j] * straight ** 4) / half,
          ) * strong;
        out[v + 6] = xs[n] - dy * half;
        out[v + 7] = ys[n] + dx * half;
      }
    }
    return out;
  };
}

/** Draws on the canvas until the returned function is called. Null when the browser has no WebGL. */
function startSmoke(canvas: HTMLCanvasElement): (() => void) | null {
  const gl = canvas.getContext("webgl", { powerPreference: "low-power" });
  const program = gl?.createProgram();
  if (!gl || !program) {
    return null;
  }
  for (const [type, source] of [
    [gl.VERTEX_SHADER, VERTEX],
    [gl.FRAGMENT_SHADER, FRAGMENT],
  ] as const) {
    const shader = gl.createShader(type);
    if (!shader) {
      return null;
    }
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    return null;
  }
  gl.useProgram(program);
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

  const indices = triangles();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  const place = gl.getAttribLocation(program, "place");
  const alpha = gl.getAttribLocation(program, "alpha");
  gl.enableVertexAttribArray(place);
  gl.enableVertexAttribArray(alpha);
  gl.vertexAttribPointer(place, 2, gl.FLOAT, false, 12, 0);
  gl.vertexAttribPointer(alpha, 1, gl.FLOAT, false, 12, 8);
  const tone = gl.getUniformLocation(program, "tone");
  gl.uniform2f(gl.getUniformLocation(program, "space"), WIDTH, HEIGHT);
  const shape = smokeShape();

  const mouse: Mouse = { x: 0, y: 0, felt: 0 };
  const draw = (passed: number, strong: number) => {
    gl.clear(gl.COLOR_BUFFER_BIT);
    // As wide as in a panel that is a little taller than wide, whatever the screen.
    const wide = Math.min(
      1.8,
      Math.max(0.8, (1.49 * canvas.height) / canvas.width),
    );
    TONES.forEach(([red, green, blue], k) => {
      gl.bufferData(
        gl.ARRAY_BUFFER,
        shape(k, START + passed * SPEED, wide, strong, mouse),
        gl.DYNAMIC_DRAW,
      );
      gl.uniform3f(tone, red / 255, green / 255, blue / 255);
      gl.drawElements(gl.TRIANGLES, indices.length, gl.UNSIGNED_SHORT, 0);
    });
  };

  const still = window.matchMedia("(prefers-reduced-motion: reduce)");
  let frame = 0;
  let passed = 0;
  let last: number | null = null;
  let slow = false;
  let began: number | null = null;
  const gaps: number[] = [];
  /** The place the mouse is at now; the smoke follows it slowly. Null when it is not on the panel. */
  let target: { x: number; y: number } | null = null;

  const follow = (seconds: number) => {
    const part = 1 - Math.exp(-seconds / FOLLOW);
    if (target) {
      // Just came in: start from there, not from where it left.
      const step = mouse.felt < 0.02 ? 1 : part;
      mouse.x += (target.x - mouse.x) * step;
      mouse.y += (target.y - mouse.y) * step;
    }
    mouse.felt += ((target ? 1 : 0) - mouse.felt) * part;
  };
  // On the window: the words on the panel lie over the canvas.
  const moved = (event: PointerEvent) => {
    const box = canvas.getBoundingClientRect();
    const x = (event.clientX - box.left) / box.width;
    const y = (event.clientY - box.top) / box.height;
    // A finger has no place to be when it is not pressing.
    const inside =
      event.pointerType !== "touch" && x >= 0 && x <= 1 && y >= 0 && y <= 1;
    target = inside ? { x: x * WIDTH, y: y * HEIGHT } : null;
  };
  const left = () => {
    target = null;
  };

  const tick = (now: number) => {
    // A tab that was in the background goes on where it was.
    const gap = last === null ? 0 : now - last;
    passed += Math.min(0.1, gap / 1000);
    follow(Math.min(0.1, gap / 1000));
    last = now;
    began ??= now;
    // Long gaps are a tab in the background, not a slow machine.
    if (
      now - began > SETTLE &&
      gap > 0 &&
      gap < 1000 &&
      gaps.length < FRAMES_TO_JUDGE
    ) {
      gaps.push(gap);
      // The middle one: a few slow frames don't stop the smoke.
      slow =
        gaps.length === FRAMES_TO_JUDGE &&
        gaps.toSorted((a, b) => a - b)[FRAMES_TO_JUDGE >> 1] > SLOW;
      if (slow) {
        draw(passed, 1);
        return;
      }
    }
    draw(passed, ease(passed / FADE_IN));
    frame = requestAnimationFrame(tick);
  };
  const restart = () => {
    cancelAnimationFrame(frame);
    last = null;
    // Small screens hide the panel: nothing to draw.
    if (canvas.clientWidth === 0 || canvas.clientHeight === 0) {
      return;
    }
    const sharp = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.round(canvas.clientWidth * sharp);
    canvas.height = Math.round(canvas.clientHeight * sharp);
    gl.viewport(0, 0, canvas.width, canvas.height);
    if (still.matches || slow) {
      draw(passed, 1);
    } else {
      draw(passed, ease(passed / FADE_IN));
      frame = requestAnimationFrame(tick);
    }
  };
  const stop = (event: Event) => {
    event.preventDefault();
    cancelAnimationFrame(frame);
  };

  const sizes = new ResizeObserver(restart);
  sizes.observe(canvas);
  still.addEventListener("change", restart);
  canvas.addEventListener("webglcontextlost", stop);
  window.addEventListener("pointermove", moved, { passive: true });
  document.documentElement.addEventListener("pointerleave", left);
  return () => {
    cancelAnimationFrame(frame);
    sizes.disconnect();
    still.removeEventListener("change", restart);
    canvas.removeEventListener("webglcontextlost", stop);
    window.removeEventListener("pointermove", moved);
    document.documentElement.removeEventListener("pointerleave", left);
  };
}

/**
 * Soft smoke that slowly rises, for a light panel, and leans a little away from the mouse. It stands still for
 * people who want less motion.
 */
export function Smoke({ className = "" }: { className?: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const stop = canvas.current && startSmoke(canvas.current);
    return () => stop?.();
  }, []);
  return <canvas ref={canvas} aria-hidden className={className} />;
}
