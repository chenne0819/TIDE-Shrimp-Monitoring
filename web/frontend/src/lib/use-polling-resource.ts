"use client";
import { useCallback, useEffect, useEffectEvent, useState } from "react";
import { errorMessage } from "@/lib/api";

type Options<T> = {
  enabled: boolean;
  pollAfter?: number | ((value: T) => number | undefined);
  retryAfter?: number;
  refreshOnFocus?: boolean;
  showLoadingOnRefresh?: boolean;
  onData?: (value: T) => void;
};

export function usePollingResource<T>(
  fetchData: (signal: AbortSignal) => Promise<T>,
  {
    enabled,
    pollAfter,
    retryAfter,
    refreshOnFocus,
    showLoadingOnRefresh = true,
    onData,
  }: Options<T>,
) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const reload = useCallback(() => setRevision((value) => value + 1), []);
  const accept = useEffectEvent((value: T) => {
    setData(value);
    setError("");
    onData?.(value);
    return typeof pollAfter === "function" ? pollAfter(value) : pollAfter;
  });

  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let inFlight = false;
    let queued = false;
    async function load(initial = false) {
      if (inFlight) {
        queued = true;
        return;
      }
      clearTimeout(timer);
      inFlight = true;
      if (initial && showLoadingOnRefresh) setLoading(true);
      let delay;
      try {
        const value = await fetchData(controller.signal);
        if (!controller.signal.aborted) delay = accept(value);
      } catch (reason) {
        if (!controller.signal.aborted) setError(errorMessage(reason));
        delay = retryAfter;
      } finally {
        inFlight = false;
        if (!controller.signal.aborted) {
          setLoading(false);
          if (queued || delay !== undefined)
            timer = setTimeout(load, queued ? 0 : delay);
          queued = false;
        }
      }
    }
    const refresh = () => {
      void load();
    };
    if (refreshOnFocus) window.addEventListener("focus", refresh);
    void load(true);
    return () => {
      controller.abort();
      clearTimeout(timer);
      if (refreshOnFocus) window.removeEventListener("focus", refresh);
    };
  }, [
    enabled,
    fetchData,
    refreshOnFocus,
    retryAfter,
    revision,
    showLoadingOnRefresh,
  ]);

  return { data, loading, error, setError, reload };
}
