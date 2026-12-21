// Applications › Sent loading, outside React so a re-render can never cause a fetch (PO E2, spec 058).
// One fetch per distinct query; a forced request refetches the same query; a slow answer for an
// older query is dropped.
import type { TrackedEnvelope } from "../../lib/api";

export interface LoaderHandlers {
  start: () => void;
  ok: (r: TrackedEnvelope, query: string) => void;
  fail: () => void;
}

export function createTrackingLoader(fetchRows: (query: string) => Promise<TrackedEnvelope>, h: LoaderHandlers) {
  let last: string | null = null;
  let seq = 0;
  return {
    request(query: string, force = false) {
      if (!force && query === last) return;
      last = query;
      const mine = ++seq;
      h.start();
      fetchRows(query)
        .then((r) => { if (mine === seq) h.ok(r, query); })
        .catch(() => { if (mine === seq) h.fail(); });
    },
  };
}
