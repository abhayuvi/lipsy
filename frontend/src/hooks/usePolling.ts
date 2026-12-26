import { useCallback, useEffect, useRef, useState } from "react";

/** Call `load` now and then every `intervalMs`; a null interval fetches once. */
export function usePolling<T>(load: () => Promise<T>, intervalMs: number | null, key: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const loader = useRef(load);
  loader.current = load;
  const generation = useRef(0);

  const refresh = useCallback(async () => {
    const mine = generation.current;
    try {
      const next = await loader.current();
      if (mine === generation.current) {
        setData(next);
        setError("");
      }
    } catch (e) {
      if (mine === generation.current) setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    generation.current += 1;
    setData(null);
  }, [key]);

  useEffect(() => {
    void refresh();
    if (intervalMs === null) return;
    const timer = window.setInterval(() => void refresh(), intervalMs);
    return () => window.clearInterval(timer);
  }, [refresh, intervalMs, key]);

  return { data, error, refresh };
}
