import { useSyncExternalStore } from "react";

/** The API runs on a free server that sleeps after 15 quiet minutes and then needs up to a minute to start (A3). */
export type ServerState = "checking" | "waking" | "awake" | "down";

const SHOW_AFTER_MS = 3000;
const RETRY_EVERY_MS = 3000;
const GIVE_UP_MS = 120_000;
const SLEEPS_AFTER_MS = 14 * 60_000;

let state: ServerState = "checking";
let running: Promise<boolean> | null = null;
let lastAnswer = 0;
const listeners = new Set<() => void>();

function set(next: ServerState) {
  if (next === state) return;
  state = next;
  listeners.forEach((l) => l());
}

/** Call after any real answer from the API. */
export function serverAnswered() {
  lastAnswer = Date.now();
  set("awake");
}

const pause = (ms: number) => new Promise((r) => window.setTimeout(r, ms));

/** Asks /api/health until it answers. Resolves true when the server is up, false after two minutes. */
export function wakeServer(): Promise<boolean> {
  running ??= (async () => {
    const started = Date.now();
    const banner = window.setTimeout(() => set("waking"), SHOW_AFTER_MS);
    try {
      while (Date.now() - started < GIVE_UP_MS) {
        try {
          const res = await fetch("/api/health", { cache: "no-store" });
          if (res.ok && (res.headers.get("Content-Type") ?? "").includes("json")) {
            serverAnswered();
            return true;
          }
        } catch { /* not up yet */ }
        await pause(RETRY_EVERY_MS);
      }
      set("down");
      return false;
    } finally {
      window.clearTimeout(banner);
      running = null;
    }
  })();
  return running;
}

/** Once on load, and again when someone returns to a tab that was left long enough for the server to sleep.
 *  Never on a timer: keeping a free server awake for nobody would use up its monthly hours. */
export function watchServer() {
  void wakeServer();
  const onVisible = () => {
    if (document.visibilityState === "visible" && Date.now() - lastAnswer > SLEEPS_AFTER_MS) void wakeServer();
  };
  document.addEventListener("visibilitychange", onVisible);
  return () => document.removeEventListener("visibilitychange", onVisible);
}

const subscribe = (l: () => void) => { listeners.add(l); return () => { listeners.delete(l); }; };
export const useServerState = () => useSyncExternalStore(subscribe, () => state);
