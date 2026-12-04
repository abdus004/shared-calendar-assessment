import { useState } from "react";
import { ErrorView } from "./components/ErrorView";
import { LoadingView } from "./components/LoadingView";
import { SessionWorkspace } from "./components/SessionWorkspace";
import { SignInView } from "./components/SignInView";
import { useSession } from "./hooks/useSession";

export default function App() {
  const { session, refresh, signOut, checking, requireReauth } = useSession();
  const [loggingOut, setLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState<string | null>(null);

  async function handleLogout() {
    setLoggingOut(true);
    setLogoutError(null);
    try {
      await signOut();
    } catch {
      setLogoutError("We couldn't sign you out. Please try again.");
    } finally {
      setLoggingOut(false);
    }
  }

  if (session.status === "loading") return <LoadingView />;
  if (session.status === "signed-out") return <SignInView reauthRequired={session.reauthRequired ?? false} />;
  if (session.status === "error") return <ErrorView message={session.message} onRetry={() => void refresh()} checking={checking} />;
  return <SessionWorkspace profile={session.profile} onLogout={() => void handleLogout()} loggingOut={loggingOut} logoutError={logoutError} onUnauthorized={requireReauth} />;
}
