import { useState } from "react";
import { ExternalLink, Play, PlayCircle } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { fmtDateTime } from "../lib/format";
import type { Connector, IngestRun } from "../lib/types";
import { Badge, Button, Card, ErrorBox, Loading, Page } from "../components/ui";

const STATUS_COLOR: Record<string, string> = { success: "#22c55e", error: "#ef4444", running: "#eab308", queued: "#e5e5e5" };
const AVAIL: Record<string, [string, string]> = {
  ready: ["pronto", "#22c55e"],
  requires_key: ["requer chave gratuita", "#eab308"],
  planned: ["planejado", "#737373"],
};

function ConnectorCard({ c, onRun }: { c: Connector; onRun: (key: string, params: Record<string, string>) => void }) {
  const [params, setParams] = useState<Record<string, string>>({});
  const [open, setOpen] = useState(false);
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
          {c.stale && c.last_success && <Badge color="#fbbf24">Desatualizado</Badge>}
        </span>}
        {c.last_run && (
          <span className="small">
            Última coleta: <Badge color={STATUS_COLOR[c.last_run.status]}>{c.last_run.status}</Badge> {fmtDateTime(c.last_run.started_at)}
            {c.last_run.status === "error" && <span className="muted"> — {c.last_run.message.slice(0, 140)}</span>}
          </span>
        )}
        {open && Object.entries(c.params).map(([k, help]) => (
          <label key={k}>{k}<input placeholder={help} value={params[k] ?? ""} onChange={(e) => setParams({ ...params, [k]: e.target.value })} /></label>
        ))}
        <div className="row wrap gap-sm">
          <Button small variant="primary" disabled={c.status !== "ready" || c.last_run?.status === "queued" || c.last_run?.status === "running"} onClick={() => onRun(c.key, params)}><Play size={13} /> Coletar</Button>
          {Object.keys(c.params).length > 0 && c.status === "ready" && <Button small onClick={() => setOpen(!open)}>Parâmetros</Button>}
          <a className="btn btn-sm btn-ghost" href={c.homepage} target="_blank" rel="noreferrer"><ExternalLink size={13} /> Documentação</a>
          {c.schedule_hint && <span className="muted small">sugestão: {c.schedule_hint}</span>}
        </div>
      </div>
    </Card>
  );
}

export default function DataHub() {
  const connectors = useAsync(() => api.get<Connector[]>("/connectors"), [], 8000);
  const runs = useAsync(() => api.get<IngestRun[]>("/ingest/runs", { limit: 30 }), [], 4000);
  const [error, setError] = useState<string>();

  const run = async (key: string, params: Record<string, string>) => {
    setError(undefined);
    try {
      await api.post(`/connectors/${key}/run`, { params: Object.fromEntries(Object.entries(params).filter(([, v]) => v)) });
      runs.reload();
      connectors.reload();
    } catch (e) {
      setError(String(e));
    }
  };

  return (
    <Page
      title="Data Hub"
      subtitle="Integração de dados públicos e abertos. Cada coleta é registrada, auditável e respeita os limites de cada fonte."
      actions={<Button variant="primary" onClick={() => api.post("/pipelines/run", {}).then(runs.reload).catch((err) => setError(String(err)))}><PlayCircle size={15} /> Rodar pipeline padrão</Button>}
    >
      <ErrorBox error={error} />
      {connectors.loading && !connectors.data ? <Loading /> : (
        <div className="grid g3">
          {connectors.data?.map((c) => <ConnectorCard key={c.key} c={c} onRun={run} />)}
        </div>
      )}
      <Card title="Execuções recentes">
        <div className="table-wrap" style={{ maxHeight: 420 }}>
          <table>
            <thead><tr><th>#</th><th>Conector</th><th>Status</th><th>Início</th><th>Por</th><th>Resultado</th></tr></thead>
            <tbody>
              {runs.data?.map((r) => (
                <tr key={r.id}>
                  <td>{r.id}</td>
                  <td>{r.connector}</td>
                  <td><Badge color={STATUS_COLOR[r.status]}>{r.status}</Badge></td>
                  <td>{fmtDateTime(r.started_at)}</td>
                  <td>{r.triggered_by}</td>
                  <td title={r.message}>{r.status === "error" ? r.message : JSON.stringify(r.stats)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </Page>
  );
}
