import { useEffect, useState } from "react";
import { ApiError, type Envelope } from "../api/client";
import { store, useStore } from "./store";

export interface Loaded<T> {
  data: T | null;
  loading: boolean;
  error: Envelope | null;
  reload: () => void;
}

/** Fetch `key` (re-run when deps or the session epoch change); newest request wins. */
export function useApi<T>(kind: string, run: (() => Promise<T>) | null, deps: unknown[]): Loaded<T> {
  const epoch = useStore((s) => s.epoch);
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<Envelope | null>(null);
  const [tick, setTick] = useState(0);
  const loading = useStore((s) => Boolean(s.loading[kind]));
  useEffect(() => {
    if (!run) return;
    let live = true;
    store
      .latest(kind, run)
      .then((r) => {
        if (live && r !== undefined) {
          setData(r);
          setError(null);
        }
      })
      .catch((e: unknown) => {
        if (!live) return;
        if (e instanceof ApiError) setError({ code: e.code, message: e.message, action: e.action });
        else setError({ code: "network", message: "The ECW server did not answer.", action: "Check that ecw serve is still running, then retry." });
      });
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- deps are the caller's
  }, [epoch, tick, ...deps]);
  return { data, loading: loading && data === null, error, reload: () => setTick((t) => t + 1) };
}
