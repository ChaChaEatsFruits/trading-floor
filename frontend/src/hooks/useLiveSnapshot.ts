import { useEffect, useState } from "react";
import type { Snapshot } from "../api";

// One Server-Sent Events connection for the whole page; the server pushes only on change.
export function useLiveSnapshot(): Snapshot | null {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);

  useEffect(() => {
    const stream = new EventSource("/api/stream");
    stream.onmessage = (event) => setSnapshot(JSON.parse(event.data) as Snapshot);
    // EventSource reconnects by itself; just record that the connection dropped.
    stream.onerror = () => console.warn("live stream disconnected, retrying");
    return () => stream.close();
  }, []);

  return snapshot;
}
