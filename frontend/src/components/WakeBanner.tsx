import { useEffect } from "react";
import { AlertTriangle, Loader2 } from "lucide-react";
import { useServerState, wakeServer, watchServer } from "../lib/server";

export function WakeBanner() {
  const state = useServerState();
  useEffect(() => watchServer(), []);
  if (state === "waking") {
    return (
      <div className="wake" role="status">
        <Loader2 className="spin" aria-hidden />
        Waking up the free server, this can take up to a minute…
      </div>
    );
  }
  if (state === "down") {
    return (
      <div className="wake down" role="alert">
        <AlertTriangle aria-hidden />
        The server isn't answering.
        <button className="linklike" onClick={() => void wakeServer()}>Try again</button>
      </div>
    );
  }
  return null;
}
