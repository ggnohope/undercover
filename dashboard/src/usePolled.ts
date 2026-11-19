import { useEffect, useState } from "react";

export interface Polled<T> {
  data: T | undefined;
  failed: boolean;
}

export function usePolled<T>(
  load: () => Promise<T>,
  everyMs: number | null,
): Polled<T> {
  const [polled, setPolled] = useState<Polled<T>>({
    data: undefined,
    failed: false,
  });

  useEffect(() => {
    let active = true;
    const refresh = () => {
      load().then(
        (data) => {
          if (active) setPolled({ data, failed: false });
        },
        () => {
          if (active) setPolled((previous) => ({ ...previous, failed: true }));
        },
      );
    };
    refresh();
    const timer = everyMs === null ? undefined : setInterval(refresh, everyMs);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [load, everyMs]);

  return polled;
}
