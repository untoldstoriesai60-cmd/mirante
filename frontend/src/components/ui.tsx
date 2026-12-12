import type { ReactNode } from "react";
import { AlertTriangle, Loader2 } from "lucide-react";

export function Page({ title, subtitle, actions, children }: { title: string; subtitle?: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>{title}</h1>
          {subtitle && <p className="muted">{subtitle}</p>}
        </div>
        {actions && <div className="row gap">{actions}</div>}
      </header>
      {children}
    </div>
  );
}

export function Card({ title, extra, children, className = "", pad = true }: { title?: ReactNode; extra?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return (
    <section className={`card ${className}`}>
      {(title || extra) && (
        <div className="card-head">
          <h3>{title}</h3>
          {extra}
        </div>
      )}
      <div className={pad ? "card-body" : ""}>{children}</div>
    </section>
  );
}

export function Stat({ label, value, hint, accent }: { label: string; value: ReactNode; hint?: ReactNode; accent?: string }) {
  return (
    <div className="stat" style={accent ? { borderLeft: `3px solid color-mix(in srgb, ${accent} 65%, #263d52)` } : undefined}>
      <span className="stat-label">{label}</span>
      <strong className="stat-value">{value}</strong>
      {hint && <span className="stat-hint">{hint}</span>}
    </div>
  );
}

export function Button({ children, onClick, variant = "default", disabled, type = "button", title, small }: {
  children: ReactNode; onClick?: () => void; variant?: "default" | "primary" | "danger" | "ghost"; disabled?: boolean;
  type?: "button" | "submit"; title?: string; small?: boolean;
}) {
  return (
    <button type={type} title={title} className={`btn btn-${variant}${small ? " btn-sm" : ""}`} onClick={onClick} disabled={disabled}>
      {children}
    </button>
  );
}

export function Badge({ children, color }: { children: ReactNode; color?: string }) {
  return (
    <span className="badge" style={color ? {
      background: `color-mix(in srgb, ${color} 12%, white)`,
      color: `color-mix(in srgb, ${color} 38%, #0d1c2d)`,
      borderColor: `color-mix(in srgb, ${color} 30%, #d9e1ea)`,
    } : undefined}>
      {children}
    </span>
  );
}

export function Loading({ label = "Carregando…" }: { label?: string }) {
  return (
    <div className="loading">
      <Loader2 className="spin" size={18} /> {label}
    </div>
  );
}

export function ErrorBox({ error }: { error?: string }) {
  if (!error) return null;
  return (
    <div className="error-box">
      <AlertTriangle size={16} /> {error}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function DataTable({ columns, rows, maxHeight }: { columns: string[]; rows: unknown[][]; maxHeight?: number }) {
  return (
    <div className="table-wrap" style={maxHeight ? { maxHeight } : undefined}>
      <table>
        <thead>
          <tr>{columns.map((c) => <th key={c}>{c}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>{r.map((v, j) => <td key={j}>{v === null || v === undefined ? "—" : typeof v === "object" ? JSON.stringify(v) : String(v)}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
