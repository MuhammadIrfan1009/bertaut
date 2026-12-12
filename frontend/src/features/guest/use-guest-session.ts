"use client";

import { useCallback, useEffect, useState } from "react";
import { ensureGuestSession, getStoredGuestToken } from "@/lib/api/client";

export function useGuestSession() {
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const init = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const existing = getStoredGuestToken();
      if (existing) {
        setToken(existing);
      } else {
        const fresh = await ensureGuestSession();
        setToken(fresh);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menyiapkan sesi tamu.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void init();
  }, [init]);

  return { token, loading, error, refresh: init };
}
