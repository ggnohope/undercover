import { useCallback, useEffect, useState } from "react";

// How often a view reloads: views that follow an agent at work reload often,
// the whole queue less so.
export const FOLLOW_WORK_MS = 2000;
export const QUEUE_MS = 5000;

export interface Polled<T> {
  data: T | undefined;
  failed: boolean;
  refresh: () => void;
}

export function usePolled<T>(
  load: () => Promise<T>,
  everyMs: number | null,
): Polled<T> {
  const [state, setState] = useState<{ data: T | undefined; failed: boolean }>({
    data: undefined,
    failed: false,
  });
  const [version, setVersion] = useState(0);
  const refresh = useCallback(() => {
    setVersion((previous) => previous + 1);
  }, []);

  useEffect(() => {
    let active = true;
    const reload = () => {
      load().then(
        (data) => {
          if (active) setState({ data, failed: false });
        },
        () => {
          if (active) setState((previous) => ({ ...previous, failed: true }));
        },
      );
    };
    reload();
    const timer = everyMs === null ? undefined : setInterval(reload, everyMs);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [load, everyMs, version]);

  return { ...state, refresh };
}
