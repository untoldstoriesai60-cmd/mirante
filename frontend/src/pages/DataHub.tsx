import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import ImportWizard from "../components/ImportWizard";
import { RunDetail, RunHistory, RunStatus } from "../components/RunHistory";
import { ExternalLink, Play, PlayCircle } from "lucide-react";
import { api } from "../lib/api";
import { useAsync, useCanAnalyze } from "../lib/hooks";
import { fmtDateTime } from "../lib/format";
import type { Connector, IngestRun } from "../lib/types";
import { Badge, Button, Card, ErrorBox, Loading, Page } from "../components/ui";

const AVAIL: Record<string, [string, string]> = {
  ready: ["pronto", "#22c55e"],
  requires_key: ["requer chave gratuita", "#eab308"],
  planned: ["planejado", "#737373"],
};

function ConnectorCard({ c, onRun, busy }: { c: Connector; busy: boolean; onRun: (key: string, params: Record<string, string>) => void }) {
  const canAnalyze = useCanAnalyze();
  const [params, setParams] = useState<Record<string, string>>({});
  const bids = c.key === "pncp_editais";
  const [open, setOpen] = useState(bids && canAnalyze);
  const [label, color] = AVAIL[c.status];
  return (
    <Card
      title={c.name}
      extra={<Badge color={color}>{label}</Badge>}
    >
      <div className="stack" style={{ gap: 8 }}>
        <span className="muted small">{c.provider} · {c.category} · {c.license}</span>
        <span>{c.description}</span>
        {c.status === "ready" && <span className="small muted">
          {c.last_success ? `Última atualização · ${fmtDateTime(c.last_success)}` : "Sem atualização regular"}
          {c.stale && c.last_success && <Badge color="#8d5015">Desatualizado</Badge>}
        </span>}
        {c.last_run && (
          <span className="small">
            <Link to={`/data?run=${c.last_run.id}`}>Coleta #{c.last_run.id}</Link> <RunStatus status={c.last_run.status} /> {fmtDateTime(c.last_run.started_at)}
            {c.last_run.status === "error" && <span className="muted"> — {c.last_run.message.slice(0, 140)}</span>}
          </span>
        )}
        {open && Object.entries(c.params).map(([k, help]) => (
          <label key={k}>{k}<input placeholder={help} value={params[k] ?? ""} onChange={(e) => setParams({ ...params, [k]: e.target.value })} /></label>
        ))}
        <div className="row wrap gap-sm">
          {bids && <Link className="btn btn-sm" to={"/atlas/linha-do-tempo?kind=bid" + (params.uf ? "&uf=" + encodeURIComponent(params.uf.trim().toUpperCase()) : "")}>Ver pregões</Link>}
          <Button small variant="primary" disabled={(bids && !params.uf?.trim()) || busy || !canAnalyze || c.status !== "ready" || c.last_run?.status === "queued" || c.last_run?.status === "running"} onClick={() => onRun(c.key, Object.fromEntries(Object.entries(params).filter(([, v]) => v !== "")))}><Play size={13} /> Coletar</Button>
          {Object.keys(c.params).length > 0 && c.status === "ready" && canAnalyze && <Button small onClick={() => setOpen(!open)}>Parâmetros</Button>}
          <a className="btn btn-sm btn-ghost" href={c.homepage} target="_blank" rel="noreferrer"><ExternalLink size={13} /> Documentação</a>
          {c.schedule_hint && <span className="muted small">sugestão: {c.schedule_hint}</span>}
        </div>
      </div>
    </Card>
  );
}

export default function DataHub() {
  const [params, setParams] = useSearchParams();
  const id = Number(params.get("run"));
  const history = params.get("view") === "runs" || id > 0;
  const connectors = useAsync(() => api.get<Connector[]>("/connectors"), [], history ? undefined : 8000);
  const canAnalyze = useCanAnalyze();
  const importing = params.get("view") === "import" && canAnalyze && !id;
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const list = new URLSearchParams(params);
  list.delete("run");
  list.set("view", "runs");

  const run = async (key?: string, input?: Record<string, unknown>) => {
    setError(undefined);
    setNotice("");
    setBusy(true);
    try {
      if (key) {
        const params = input ?? {};
        const item = await api.post<IngestRun>(`/connectors/${encodeURIComponent(key)}/run`, { params });
        setParams({ view: "runs", run: String(item.id) });
      } else {
        const items = await api.post<IngestRun[]>("/pipelines/run", {});
        setNotice(`Pipeline solicitado · ${items.length} coletas`);
        setParams({ view: "runs" });
      }
      connectors.reload();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const all = connectors.data ?? [];
  const failures = all.filter((c) => c.last_run?.status === "error").length;
  return (
    <Page title="Catálogo de dados"
      subtitle="Consulte as fontes públicas, acompanhe as coletas e confira a origem dos dados."
      actions={canAnalyze && <Button variant="primary" disabled={busy} onClick={() => run()}><PlayCircle size={15} /> Rodar pipeline padrão</Button>}
    >
      <div className="tabs">
        <Link className={history || importing ? "tab" : "tab active"} to="/data">Conectores ({all.length})</Link>
        <Link className={history ? "tab active" : "tab"} to={`/data?${list}`}>Execuções</Link>
        <Link className="tab" to="/nucleo/contratos">Painel do PNCP</Link>
        <Link className="tab" to="/nucleo/precos">Preços por item</Link>
        {canAnalyze && <Link className={importing ? "tab active" : "tab"} to="/data?view=import">Importar série</Link>}
      </div>
      <ErrorBox error={error ?? connectors.error} />
      {!canAnalyze && <span className="small muted">Somente analistas e administradores podem iniciar coletas.</span>}
      {importing ? <ImportWizard /> : id > 0 ? (
        <>
          <Link to={`/data?${list}`}>← Voltar ao histórico</Link>
          <RunDetail key={id} id={id} busy={busy} retry={(r) => run(r.connector, r.params)} />
        </>
      ) : history ? (
        <>
          {notice && <span role="status">{notice}</span>}
          <RunHistory connectors={all} />
        </>
      ) : connectors.loading && !all.length ? <Loading /> : (
        <>
          {failures > 0 && <Link to="/data?view=runs&status=error" style={{ color: "#8d5015" }}>
            Falha na última coleta de {failures} conector(es) · Consultar falhas
          </Link>}
          <div className="grid g3">
            {all.map((c) => <ConnectorCard key={c.key} c={c} onRun={run} busy={busy} />)}
          </div>
        </>
      )}
    </Page>
  );
}
