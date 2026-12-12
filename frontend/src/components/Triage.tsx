import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ChevronRight, Flame, Settings2 } from "lucide-react";
import { api } from "../lib/api";
import { statuses, type CaseRow, type Project, type Projects } from "../lib/cases";
import { fmt, fmtDateTime, RISK_COLORS } from "../lib/format";
import { useAsync } from "../lib/hooks";
import { Badge, Button, Card, ErrorBox, Loading } from "./ui";

function Queue({ project, sources }: { project: Project; sources: Projects["sources"] }) {
  const cases = useAsync(() => api.get<CaseRow[]>(`/projects/${project.id}/cases`), [], 15000);
  const [archive, setArchive] = useState(false);
  const [collecting, setCollecting] = useState(false);
  const [notice, setNotice] = useState("");
  const collect = async () => {
    setCollecting(true);
    try {
      const result = await api.post<{ runs: number[] }>(`/projects/${project.id}/collect`);
      setNotice("Coletas solicitadas · " + result.runs.map((id) => "#" + id).join(", "));
    } catch (err) {
      setNotice(String(err));
    } finally {
      setCollecting(false);
    }
  };
  if (cases.error) return <ErrorBox error={cases.error} />;
  if (!cases.data) return <Loading />;
  const active = cases.data.filter((row) => row.status === "open" || row.status === "investigating");
  const rows = archive ? cases.data.filter((row) => !active.includes(row)) : active.sort((a, b) => b.score - a.score);
  const period = new URLSearchParams({ project: String(project.id), kind: "fire", map: "1" });
  if (project.uf) period.set("uf", project.uf);
  if (project.reference_date) {
    const end = new Date(project.reference_date);
    period.set("end", project.reference_date);
    end.setUTCDate(end.getUTCDate() - 6);
    period.set("start", end.toISOString().slice(0, 10));
  } else period.set("days", "7");
  const missing = !project.reference_date && sources.inpe_queimadas.stale;
  return (
    <>
      <div className="triage-toolbar">
        <div className="tabs">
          <button className={archive ? "tab" : "tab active"} onClick={() => setArchive(false)}>Em aberto ({active.length})</button>
          <button className={archive ? "tab active" : "tab"} onClick={() => setArchive(true)}>Finalizados ({cases.data.length - active.length})</button>
        </div>
        {project.reference_date ? (
          <Badge color="#fbbf24">{project.demo ? "Simulação" : "Histórico"} · {project.reference_date.split("-").reverse().join("/")}</Badge>
        ) : (
          <Link to="/data" className="row wrap gap small">
            {Object.entries(sources).map(([key, source]) => (
              <span key={key} style={{ color: source.stale ? "var(--accent-2)" : "var(--muted)" }}>
                {key === "inpe_queimadas" ? "INPE" : "ANEEL"} · {source.last_success ? fmtDateTime(source.last_success) : "sem coleta"}
                {source.stale && source.last_success && " · desatualizado"}
              </span>
            ))}
          </Link>
        )}
      </div>
      {!project.demo && <div className="row wrap gap small coverage">
        <span className="muted">INPE · {project.covered_days} de 7 dias disponíveis</span>
        {missing && <span>Sem coleta recente. A fila pode estar incompleta.</span>}
        <Link to={`/atlas/linha-do-tempo?${period}`}>Ver focos e casos no mapa</Link>
        {project.can_edit && <Button small onClick={collect} disabled={collecting}>Coletar ANEEL e INPE</Button>}
        {notice && <Link to="/data" role="status">{notice}</Link>}
      </div>}
      {!rows.length ? (
        <div className="queue-empty">
          {archive ? "Nenhuma decisão registrada." : missing || project.reference_date
            ? "Nenhum caso aberto com os dados disponíveis." : "Nenhum caso em aberto."}
          {!archive && !project.demo && <Link to="/data">Consultar coletas</Link>}
        </div>
      ) : (
        <div className="case-rows">
          {rows.map((row) => (
            <Link key={row.id} to={`/cases/${row.id}`} className="case-row">
              <strong>{row.asset_name} <span className="muted">{row.uf}</span></strong>
              <span>{row.count} {row.count === 1 ? "foco" : "focos"} · mín. {fmt(row.distance)} km</span>
              <span><Badge color={RISK_COLORS[row.level]}>{fmt(row.score)} · {row.level}</Badge></span>
              <span>{statuses[row.status]}{row.assignee && " · " + row.assignee}</span>
              <ChevronRight size={16} />
            </Link>
          ))}
        </div>
      )}
    </>
  );
}

export default function Triage() {
  const [params, setParams] = useSearchParams();
  const projects = useAsync(() => api.get<Projects>("/projects"), [], 30000);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const data = projects.data;
  const project = data?.projects.find((p) => p.id === Number(params.get("project"))) ?? data?.projects[0];
  const showDemo = async () => {
    setBusy(true);
    setError(undefined);
    try {
      let demo = data?.projects.find((p) => p.demo);
      if (!demo) {
        demo = await api.post<Project>("/projects", { name: "Pará · demonstração", demo: true });
        await projects.reload();
      }
      setParams({ project: String(demo.id) });
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card className="triage" title={<span className="row gap"><Flame size={18} color="var(--accent-2)" /> Triagem de queimadas</span>}
      extra={<div className="row wrap gap">
        {data?.admin && !project?.demo && <Button small disabled={busy} onClick={showDemo}>Abrir demonstração</Button>}
        {project && <select aria-label="Projeto" value={project.id} onChange={(e) => setParams({ project: e.target.value })}>
          {data?.projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>}
        {project && <Link className="btn btn-sm" to={`/dashboards?project=${project.id}`}>Painéis</Link>}
        {data?.admin && <Link className="btn btn-sm" to="/governance"><Settings2 size={14} /> Projetos</Link>}
      </div>}>
      <ErrorBox error={error || projects.error} />
      {data && project ? <Queue key={project.id} project={project} sources={data.sources} /> :
        data ? "Sem acesso a projetos de triagem." : !projects.error && <Loading />}
    </Card>
  );
}
