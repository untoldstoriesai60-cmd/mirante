import { PanelsTopLeft } from "lucide-react";
import { useState, type FormEvent } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Activity, Bot, BrainCircuit, Database, FlaskConical, Globe2, LayoutDashboard, LogOut, Network, Search,
  ShieldCheck, Shapes, Workflow, BarChart3,
} from "lucide-react";
import { api } from "../lib/api";
import { AUTH_ENABLED, logout } from "../lib/auth";
import { useAsync } from "../lib/hooks";
import type { Status } from "../lib/types";

const NAV = [
  { group: "Inteligência", items: [
    { to: "/", label: "Command Center", icon: LayoutDashboard, end: true },
    { to: "/dashboards", label: "Painéis", icon: PanelsTopLeft },
    { to: "/geo", label: "Geo Intelligence", icon: Globe2 },
    { to: "/graph", label: "Knowledge Graph", icon: Network },
    { to: "/search", label: "Universal Search", icon: Search },
  ]},
  { group: "IA local", items: [
    { to: "/copilot", label: "AI Copilot", icon: BrainCircuit },
    { to: "/agents", label: "Agent Studio", icon: Bot },
  ]},
  { group: "Dados", items: [
    { to: "/data", label: "Data Hub", icon: Database },
    { to: "/ontology", label: "Ontology Engine", icon: Shapes },
    { to: "/workflows", label: "Workflow Studio", icon: Workflow },
  ]},
  { group: "Análise", items: [
    { to: "/analytics", label: "Analytics", icon: BarChart3 },
    { to: "/scenarios", label: "Scenario Lab", icon: FlaskConical },
    { to: "/governance", label: "Governance", icon: ShieldCheck },
  ]},
];

function Dot({ ok, label, title }: { ok: boolean; label: string; title?: string }) {
  return (
    <span className="status-dot" title={title}>
      <i style={{ background: ok ? "#22c55e" : "#737373" }} /> {label}
    </span>
  );
}

export default function Layout() {
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const status = useAsync(() => api.get<Status>("/status"), [], 30_000);
  const me = useAsync(() => api.get<{ username: string; roles: string[] }>("/governance/me"), []);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (q.trim()) nav(`/search?q=${encodeURIComponent(q.trim())}`);
  };

  const s = status.data;
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <img src="/mirante.svg" alt="" width={30} height={30} />
          <div>
            <strong>Mirante</strong>
            <small>inteligência estratégica</small>
          </div>
        </div>
        <nav>
          {NAV.map((g) => (
            <div key={g.group} className="nav-group">
              <span className="nav-title">{g.group}</span>
              {g.items.map(({ to, label, icon: Icon, end }) => (
                <NavLink key={to} to={to} end={end} title={label} aria-label={label} className={({ isActive }) => `nav-item${isActive ? " active" : ""}`}>
                  <Icon size={17} /> {label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-foot">
          <Activity size={14} /> 100% local · R$ 0
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <form onSubmit={submit} className="search-box">
            <Search size={16} />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Pesquisar casos, entidades, eventos…" />
          </form>
          <div className="row gap">
            {s && (
              <>
                <Dot ok label={s.database.dialect === "postgresql" ? "PostgreSQL" : "SQLite"} />
                <Dot ok={s.database.pgvector} label="pgvector" />
                <Dot ok={s.database.age} label="AGE" />
                <Dot ok={s.llm.online} label={s.llm.online ? s.llm.chat_model : "IA offline"} title={s.llm.error} />
              </>
            )}
            {me.data && (
              <span className="user-chip" title={me.data.roles.join(", ")}>
                {me.data.username} · {me.data.roles[0] ?? "sem papel"}
              </span>
            )}
            {AUTH_ENABLED && (
              <button className="btn btn-ghost btn-sm" onClick={logout} title="Sair">
                <LogOut size={15} />
              </button>
            )}
          </div>
        </header>
        <main className="content">
          <Outlet context={me.data?.roles ?? []} />
        </main>
      </div>
    </div>
  );
}
