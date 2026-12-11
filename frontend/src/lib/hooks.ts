import { useCallback, useEffect, useRef, useState } from "react";
import { useOutletContext } from "react-router-dom";

export function useIsAdmin() {
  return useOutletContext<string[]>().includes("admin");
}

export function useCanAnalyze() {
  const roles = useOutletContext<string[]>();
  return roles.includes("admin") || roles.includes("analyst");
}

/** Carrega dados de forma assíncrona com estado de loading/erro e função de recarga. */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = [], intervalMs?: number) {
  const [data, setData] = useState<T | undefined>();
  const [error, setError] = useState<string | undefined>();
  const [loading, setLoading] = useState(true);
  const fnRef = useRef(fn);
  fnRef.current = fn;

  const request = useRef(0);
  const reload = useCallback(async () => {
    const id = ++request.current;
    setLoading(true);
    try {
      const result = await fnRef.current();
      if (id !== request.current) return;
      setData(result);
      setError(undefined);
    } catch (e) {
      if (id !== request.current) return;
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (id === request.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    setData(undefined);
    setError(undefined);
    reload();
    return () => { request.current++; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  useEffect(() => {
    if (!intervalMs || loading) return;
    const t = setTimeout(reload, intervalMs);
    return () => clearTimeout(t);
  }, [intervalMs, loading, reload]);

  return { data, error, loading, reload, setData };
}
