import { useEffect, useRef } from "react";
import type { LogRow } from "../api";

// The per-trader activity log, coloured by row type, pinned to the newest line.
export function ActivityLog({ rows }: { rows: LogRow[] }) {
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (host.current) host.current.scrollTop = host.current.scrollHeight;
  }, [rows]);

  return (
    <div className="panel-log log" ref={host}>
      {rows.length === 0 ? (
        <div className="log-empty">Waiting for activity</div>
      ) : (
        rows.map((row, i) => (
          <div className="log-row" key={`${row.datetime}-${i}`}>
            <span className="log-time">{row.datetime.split(" ")[1] ?? row.datetime}</span>
            <span className="log-type" style={{ color: row.color }}>
              {row.type}
            </span>
            <span className="log-text">{row.message}</span>
          </div>
        ))
      )}
    </div>
  );
}
