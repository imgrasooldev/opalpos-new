"use client";

import { useEffect, useRef, useState } from "react";

import { Icon } from "@/components/icons";

/** Times a second the picture is read. */
const LOOKS = 8;
/** The same barcode counts again only after it was out of sight this long. */
const AWAY_MS = 1200;

type Reader = (picture: ImageData) => Promise<string | null>;

/** The reader comes from our own site, the first time it is needed (about 1 MB, then kept). */
async function loadReader(): Promise<Reader> {
  const zxing = await import("zxing-wasm/reader");
  const file = new URL("zxing-wasm/reader/zxing_reader.wasm", import.meta.url)
    .href;
  await zxing.prepareZXingModule({
    overrides: { locateFile: () => file },
    fireImmediately: true,
  });
  return async (picture) => {
    const [found] = await zxing.readBarcodes(picture, {
      formats: ["EANUPC", "Code128", "Code39", "Code93", "ITF", "QRCode"],
      tryHarder: true,
      maxNumberOfSymbols: 1,
    });
    return found?.isValid ? found.text.trim() || null : null;
  };
}

function whyNot(error: unknown): string {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError")
    return "The camera is blocked. Allow it for this site in your browser's settings, then try again.";
  if (name === "NotFoundError" || name === "OverconstrainedError")
    return "No camera was found on this device.";
  if (name === "NotReadableError")
    return "Another app is using the camera. Close it, then try again.";
  return "The camera didn't start. Try again, or search for the item below.";
}

/** A short beep and a buzz: eyes can stay on the shelf. */
function tell(audio: AudioContext | null, good: boolean) {
  navigator.vibrate?.(good ? 60 : [80, 60, 80]);
  if (!audio) return;
  const tone = audio.createOscillator();
  const volume = audio.createGain();
  tone.frequency.value = good ? 1400 : 300;
  volume.gain.value = 0.12;
  tone.connect(volume).connect(audio.destination);
  tone.start();
  tone.stop(audio.currentTime + (good ? 0.08 : 0.3));
}

/** The phone's back camera, calling `onCode` once for each barcode shown to it. */
export function BarcodeCamera({
  onCode,
  paused = false,
}: {
  /** Answers if it was known, for the sound. */
  onCode: (code: string) => Promise<boolean>;
  paused?: boolean;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const latest = useRef({ onCode, paused });
  const audio = useRef<AudioContext | null>(null);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [starting, setStarting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [light, setLight] = useState<boolean | null>(null);

  useEffect(() => {
    latest.current = { onCode, paused };
  }, [onCode, paused]);

  async function start() {
    setStarting(true);
    setProblem(null);
    try {
      // Sound may only be opened by a tap.
      audio.current ??= new AudioContext();
      const opened = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: {
          facingMode: { ideal: "environment" },
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
      });
      const track = opened.getVideoTracks()[0];
      const can = track.getCapabilities?.() as { torch?: boolean } | undefined;
      setLight(can?.torch ? false : null);
      setStream(opened);
    } catch (error) {
      setProblem(whyNot(error));
    }
    setStarting(false);
  }

  useEffect(() => {
    const player = video.current;
    if (!stream || !player) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout>;
    const canvas = document.createElement("canvas");
    const pen = canvas.getContext("2d", { willReadFrequently: true });
    // Read twice in a row before it counts: no misreads from a blurred picture.
    let before: string | null = null;
    let counted = { code: "", seen: 0 };

    player.srcObject = stream;
    void player.play().catch(() => {});
    stream.getVideoTracks()[0].onended = () => setStream(null);

    async function look(read: Reader) {
      if (!live || !player || !pen) return;
      try {
        const { videoWidth: w, videoHeight: h } = player;
        if (w && !latest.current.paused && !document.hidden) {
          canvas.width = w;
          canvas.height = h;
          pen.drawImage(player, 0, 0);
          const code = await read(pen.getImageData(0, 0, w, h));
          const now = Date.now();
          if (live && code) {
            if (code === counted.code && now - counted.seen < AWAY_MS)
              counted.seen = now;
            else if (code === before) {
              counted = { code, seen: now };
              void latest.current
                .onCode(code)
                .then((good) => tell(audio.current, good));
            }
          }
          before = code;
        } else if (latest.current.paused) {
          // Still in sight after the question was answered: not one more.
          counted.seen = Date.now();
        }
      } catch {
        // One bad picture: the next one is a moment away.
      }
      if (live) timer = setTimeout(() => void look(read), 1000 / LOOKS);
    }

    loadReader()
      .then((read) => look(read))
      .catch(() => {
        if (live) {
          setProblem(
            "The barcode reader didn't load. Check your connection, then try again.",
          );
          setStream(null);
        }
      });
    return () => {
      live = false;
      clearTimeout(timer);
      stream.getTracks().forEach((track) => track.stop());
    };
  }, [stream]);

  useEffect(
    () => () => {
      void audio.current?.close();
      audio.current = null;
    },
    [],
  );

  async function toggleLight() {
    const next = !light;
    try {
      await stream?.getVideoTracks()[0].applyConstraints({
        advanced: [{ torch: next } as MediaTrackConstraintSet],
      });
      setLight(next);
    } catch {
      setLight(null);
    }
  }

  return (
    <div className="relative h-60 overflow-hidden rounded-2xl bg-slate-900 sm:h-72">
      {stream ? (
        <>
          <video
            ref={video}
            playsInline
            muted
            className="h-full w-full object-cover"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-x-8 top-1/2 h-28 -translate-y-1/2 rounded-xl border-2 border-white/80"
          />
          <div className="absolute inset-x-3 bottom-3 flex justify-between">
            {light === null ? (
              <span />
            ) : (
              <button
                type="button"
                aria-pressed={light}
                onClick={toggleLight}
                className="h-9 rounded-lg bg-black/60 px-3 text-xs font-semibold text-white"
              >
                {light ? "Light off" : "Light on"}
              </button>
            )}
            <button
              type="button"
              onClick={() => setStream(null)}
              className="h-9 rounded-lg bg-black/60 px-3 text-xs font-semibold text-white"
            >
              Stop camera
            </button>
          </div>
        </>
      ) : (
        <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
          <p className="text-sm text-white/80">
            {problem ??
              "Point the camera at a barcode. Each scan adds 1, a carton what it holds."}
          </p>
          <button
            type="button"
            onClick={start}
            disabled={starting}
            className="inline-flex h-12 items-center gap-2 rounded-xl bg-accent px-6 text-sm font-semibold text-white disabled:opacity-60"
          >
            <Icon name="camera" className="h-5 w-5" />
            {starting ? "Starting…" : problem ? "Try again" : "Start camera"}
          </button>
        </div>
      )}
    </div>
  );
}
