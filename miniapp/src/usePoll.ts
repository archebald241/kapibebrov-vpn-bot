import { useEffect, useRef } from "react";

export function usePoll(callback: () => void, ms = 15000, deps: unknown[] = []) {
  const saved = useRef(callback);
  saved.current = callback;
  useEffect(() => {
    const tick = () => saved.current();
    tick();
    const id = window.setInterval(tick, ms);
    return () => window.clearInterval(id);
    // The caller lists values that should restart the poll.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ms, ...deps]);
}
