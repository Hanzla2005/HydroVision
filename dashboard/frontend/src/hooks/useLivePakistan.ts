import { useCallback, useRef, useState } from "react";
import { hydroApi } from "@/services/api";
import type { HistoricalSnapshotResponse } from "@/types/api";

export function useLivePakistan() {
  const [liveSnapshot, setLiveSnapshot] = useState<HistoricalSnapshotResponse | null>(null);
  const [liveLoading, setLiveLoading] = useState(false);
  const [liveError, setLiveError] = useState<string | null>(null);
  const request = useRef(0);

  const fetchLive = useCallback(async (refresh = false) => {
    const id = ++request.current;
    setLiveLoading(true);
    setLiveError(null);
    try {
      const first = await hydroApi.getLivePakistan(refresh, !refresh);
      if (request.current !== id) return first;
      setLiveSnapshot(first);
      // Show the summary immediately while the server retrieves the daily tables.
      if (!first.station_pages_loaded) {
        hydroApi.getLivePakistan()
          .then((full) => {
            if (request.current === id) setLiveSnapshot(full);
          })
          .catch(() => {
            if (request.current === id) setLiveError("Daily tables unavailable. Showing the PMD summary.");
          })
          .finally(() => {
            if (request.current === id) setLiveLoading(false);
          });
      } else {
        setLiveLoading(false);
      }
      return first;
    } catch {
      if (request.current === id) {
        setLiveError("PMD refresh failed. Please try again.");
        setLiveLoading(false);
      }
      return null;
    }
  }, []);

  return { liveSnapshot, liveLoading, liveError, fetchLive };
}
