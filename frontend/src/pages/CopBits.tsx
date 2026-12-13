import type { ReactNode } from "react";

/** Peças pequenas compartilhadas pelos painéis do quadro operacional. */
export function Kv({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="cop-kv">
      {rows.filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => (
        <div key={k} style={{ display: "contents" }}><dt>{k}</dt><dd>{v}</dd></div>
      ))}
    </dl>
  );
}

export function Marks({ markings, simulated }: { markings: string[]; simulated?: boolean }) {
  if (!markings.length && !simulated) return null;
  return (
    <div className="cop-row">
      {simulated && <span className="cop-mark sim">EXERCÍCIO</span>}
      {markings.map((m) => <span key={m} className="cop-mark">{m}</span>)}
    </div>
  );
}

export function Header({ title, sub, close }: { title: ReactNode; sub?: ReactNode; close: ReactNode }) {
  return (
    <div className="cop-row" style={{ justifyContent: "space-between", alignItems: "flex-start", flexWrap: "nowrap" }}>
      <div><div className="cop-title">{title}</div>{sub && <div className="muted small">{sub}</div>}</div>
      {close}
    </div>
  );
}
