import { useCallback, useEffect, useState } from "react";
import { getCurrentUser, logout } from "../lib/api";
import type { SessionState } from "../lib/types";

export function useSession() {
  const [session, setSession] = useState<SessionState>({ status: "loading" });
  const [checking, setChecking] = useState(false);

  const refresh = useCallback(async () => {
    setChecking(true);
    setSession({ status: "loading" });
    try {
      const profile = await getCurrentUser();
      setSession({ status: "authenticated", profile });
    } catch (error) {
      if (error instanceof Error && "status" in error && error.status === 401) {
        setSession({ status: "signed-out" });
      } else {
        setSession({
          status: "error",
          message: error instanceof Error ? error.message : "Unable to check your session.",
        });
      }
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const signOut = useCallback(async () => {
    await logout();
    setSession({ status: "signed-out" });
  }, []);

  return { session, refresh, signOut, checking };
}
