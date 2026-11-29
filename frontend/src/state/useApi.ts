import { useEffect, useState } from "react";
import { ApiError, type Envelope } from "../api/client";
import { store, useStore } from "./store";

export interface Loaded<T> {
  data: T | null;
  loading: boolean;
  /** Showing data from before the latest change while the new answer is on its way. */
  refreshing: boolean;
  error: Envelope | null;
  reload: () => void;
}

/** Retries of a request another client superseded before its error is shown. */
const SUPERSEDED_RETRIES = 3;

function depsKey(deps: unknown[]): string {
  try {
    return JSON.stringify(deps);
  } catch {
    return deps.map(String).join("|");
  }
}

/** Fetch `kind` (re-run when deps or the session epoch change); newest request wins.
 *
 * Data is returned only for the dependencies and epoch it was fetched with, so a view never
 * shows the previous feature's (or the undone state's) values under a new label; while the
 * new answer is on its way the view shows its loading state (spec §10.4). With
 * `keepAcrossDeps` the previous data stays up, flagged `refreshing`, so the view can label
 * it with inline progress instead of disappearing (the ranking, which holds the screen).
 */
export function useApi<T>(
  kind: string,
  run: (() => Promise<T>) | null,
  deps: unknown[],
  opts: { keepAcrossDeps?: boolean } = {},
): Loaded<T> {
  const epoch = useStore((s) => s.epoch);
  const key = `${epoch}|${depsKey(deps)}`;
  const [held, setHeld] = useState<{ key: string; epoch: number; data: T } | null>(null);
  const [failed, setFailed] = useState<{ key: string; error: Envelope } | null>(null);
  const [tick, setTick] = useState(0);
  const loadingFlag = useStore((s) => Boolean(s.loading[kind]));
  useEffect(() => {
    if (!run) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const attempt = (n: number) => {
      store
        .latest(kind, run)
        .then((r) => {
          if (live && r !== undefined) {
            setHeld({ key, epoch, data: r });
            setFailed(null);
          }
        })
        .catch((e: unknown) => {
          if (!live) return;
          // still the newest request here, yet superseded: another tab or client asked for
          // the same intervals. Ask again shortly (its answer is then usually cached).
          if (e instanceof ApiError && e.code === "superseded" && n < SUPERSEDED_RETRIES) {
            timer = setTimeout(() => attempt(n + 1), 150 * (n + 1));
            return;
          }
          const error = e instanceof ApiError ? { code: e.code, message: e.message, action: e.action }
            : { code: "network", message: "The ECW server did not answer.", action: "Check that ecw serve is still running, then retry." };
          setFailed({ key, error });
        });
    };
    attempt(0);
    return () => {
      live = false;
      if (timer !== undefined) clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- deps are the caller's
  }, [epoch, tick, ...deps]);
  const exact = held !== null && held.key === key;
  const kept = held !== null && !exact && opts.keepAcrossDeps === true;
  const data = run && (exact || kept) ? held.data : null;
  const error = run && failed?.key === key ? failed.error : null;
  return {
    data,
    loading: Boolean(run) && data === null && error === null && (loadingFlag || !exact),
    refreshing: Boolean(run) && kept && error === null,
    error,
    reload: () => setTick((t) => t + 1),
  };
}
