import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { RotateCw } from "lucide-react";
import { api } from "../lib/api";
import type { Origin } from "../lib/cases";
import { fmt, fmtDateTime } from "../lib/format";
import { useAsync, useCanAnalyze } from "../lib/hooks";
import type { Connector, IngestRun } from "../lib/types";
import { Badge, Button, Card, Empty, ErrorBox, Loading } from "./ui";

const statuses = { queued: "Na fila", running: "Em execução", success: "Concluída", error: "Falha" };
const colors = { queued: "#e5e5e5", running: "#eab308", success: "#22c55e", error: "#ef4444" };
const kinds = { entity: "Entidades", observation: "Observações", event: "Eventos" };
interface BatchRecord extends Origin {
  key: string;
  kind: keyof typeof kinds;
  snapshot: { name?: string; title?: string; value?: number };
  previous_value: number | null;
}
interface Batch {
  checks: { name: string; ok: boolean; detail: string }[];
  counts: Partial<Record<keyof typeof kinds, number>>;
  next: number | null;
  items: BatchRecord[];
}

export function RunStatus({ status }: { status: IngestRun["status"] }) {
  return <Badge color={colors[status]}>{statuses[status]}</Badge>;
}

function Records({ id }: { id: number }) {
  const [kind, setKind] = useState("");
  const [pages, setPages] = useState([0]);
  const after = pages[pages.length - 1];
  const batch = useAsync(() => api.get<Batch>(`/ingest/runs/${id}/records`, { kind, after }), [id, kind, after]);
  const { data } = batch;
  if (batch.error) return <ErrorBox error={batch.error} />;
  if (!data) return <Loading />;
  return (
    <Card title="Registros da coleta" extra={
      <select aria-label="Tipo de registro" value={kind} onChange={(e) => { setKind(e.target.value); setPages([0]); }}>
        <option value="">Todos os tipos</option>
        {Object.entries(kinds).map(([k, label]) => <option key={k} value={k}>{label} ({data.counts[k as keyof typeof kinds] ?? 0})</option>)}
      </select>
    }>
      <div className="row gap wrap">
        {data.checks.map((check) => (
          <Badge key={check.name} color={check.ok ? "#22c55e" : "#fbbf24"}>
            {check.ok ? "OK" : "Atenção"} · {check.name} · {check.detail}
          </Badge>
        ))}
      </div>
      {batch.loading ? <Loading /> : !data.items.length ? <Empty>Nenhuma versão registrada neste filtro.</Empty> :
        <div className="source-list stack">
          {data.items.map((row) => (
            <details key={row.id}>
              <summary>{row.snapshot.name ?? row.snapshot.title ?? row.key}
                {row.kind !== "observation" && <span className="muted small"> · {row.original_id}</span>}
                {row.snapshot.value != null && <> · {row.previous_value != null && <>{fmt(row.previous_value)} → </>}{fmt(row.snapshot.value)}</>}
              </summary>
              <div className="source small">
                <span>Identificador original · {row.original_id}</span>
                {row.fact_date && <span>Referência · {row.fact_date}</span>}
                <a href={row.url} target="_blank" rel="noreferrer">Abrir fonte ↗</a>
                {row.kind === "entity" && <Link to={`/entity/${encodeURIComponent(row.key)}`}>Ver ficha atual</Link>}
                {row.kind === "observation" && <Link to={`/analytics?indicator=${encodeURIComponent(row.key.split("|")[0])}&entity=${encodeURIComponent(row.key.split("|")[1])}`}>Ver série atual</Link>}
              </div>
              <pre className="code">{JSON.stringify(row.snapshot, null, 2)}</pre>
            </details>
          ))}
        </div>}
      <div className="row gap wrap">
        <Button small disabled={batch.loading || pages.length === 1} onClick={() => setPages(pages.slice(0, -1))}>Anterior</Button>
        <span className="small">Página {pages.length}</span>
        <Button small disabled={batch.loading || !data.next} onClick={() => data.next && setPages([...pages, data.next])}>Próxima</Button>
      </div>
    </Card>
  );
}

export function RunDetail({ id, retry, busy }: { id: number; retry: (run: IngestRun) => void; busy: boolean }) {
  const canAnalyze = useCanAnalyze();
  const [poll, setPoll] = useState(true);
  const run = useAsync(async () => {
    const result = await api.get<IngestRun>(`/ingest/runs/${id}`);
    if (result.finished_at) setPoll(false);
    return result;
  }, [id], poll ? 3000 : undefined);
  const r = run.data;
  if (run.error) return <ErrorBox error={run.error} />;
  if (!r) return <Loading />;
  return (
    <>
      <Card title={`Coleta #${r.id} · ${r.connector}`} extra={<RunStatus status={r.status} />}>
        <div className="stack run-detail">
          <span className="muted small">Solicitada por {r.triggered_by} em {fmtDateTime(r.started_at)}
            {r.finished_at && <> · Fim em {fmtDateTime(r.finished_at)}</>}
          </span>
          {r.status === "success" && r.connector === "pncp_editais" &&
            <Link to={`/atlas/linha-do-tempo?kind=bid&uf=${r.stats.uf}&map=0`}>Ver pregões da UF no Atlas →</Link>}
          {r.status === "success" && r.connector === "pncp_contratos" &&
            <Link to={`/nucleo/contratos?day=${r.stats.data}`}>Abrir publicações do dia no Núcleo →</Link>}
          {r.status === "success" && r.connector === "inpe_queimadas" && Array.isArray(r.stats.dias) &&
            <Link to={`/atlas/linha-do-tempo?kind=fire&map=1&start=${r.stats.dias.at(-1)}&end=${r.stats.dias[0]}`}>Explorar período no Atlas →</Link>}
          {r.message && <span className={r.status === "error" ? "error-box" : "small"}>{r.message}</span>}
          <div className="grid g2">
            <div><h3>Parâmetros</h3><pre className="code">{Object.keys(r.params).length ? JSON.stringify(r.params, null, 2) : "Padrão do conector"}</pre></div>
            <div><h3>Resultado</h3><pre className="code">{Object.keys(r.stats).length ? JSON.stringify(r.stats, null, 2) : "Sem resultados publicados"}</pre></div>
          </div>
          {canAnalyze && r.status === "error" && <div>
            <Button variant="primary" disabled={busy} onClick={() => retry(r)}><RotateCw size={14} /> Repetir com os mesmos parâmetros</Button>
          </div>}
        </div>
      </Card>
      {r.status === "success" && <Records id={r.id} />}
    </>
  );
}

const pageSize = 20;

export function RunHistory({ connectors }: { connectors: Connector[] }) {
  const [params, setParams] = useSearchParams();
  const connector = params.get("connector") ?? "";
  const status = params.get("status") ?? "";
  const before = params.get("before") ?? "";
  const runs = useAsync(() => api.get<IngestRun[]>("/ingest/runs", { connector, status, before, limit: pageSize + 1 }),
    [connector, status, before], before ? undefined : 4000);
  const filter = (fields: Record<string, string>) => setParams({ view: "runs", connector, status, ...fields });
  return (
    <Card title="Histórico de execuções" extra={<div className="row gap wrap">
      <select value={connector} aria-label="Filtrar conector" onChange={(e) => filter({ connector: e.target.value })}>
        <option value="">Todos os conectores</option>
        {connectors.map((c) => <option value={c.key} key={c.key}>{c.name}</option>)}
      </select>
      <select value={status} aria-label="Filtrar execução" onChange={(e) => filter({ status: e.target.value })}>
        <option value="">Todos os estados</option>
        {Object.entries(statuses).map(([key, name]) => <option value={key} key={key}>{name}</option>)}
      </select>
    </div>}>
      <ErrorBox error={runs.error} />
      {!runs.data ? runs.loading && <Loading /> : !runs.data.length ? <Empty>Nenhuma execução encontrada.</Empty> :
        <div className="list">
          {runs.data.slice(0, pageSize).map((r) => (
            <Link key={r.id} to={`/data?${params}&run=${r.id}`} className="list-item wrap">
              <span>#{r.id} · {r.connector}</span>
              <span className="row gap wrap small"><span className="muted">{fmtDateTime(r.started_at)} · {r.triggered_by}</span><RunStatus status={r.status} /></span>
            </Link>
          ))}
        </div>}
      <div className="row gap">
        {before && <Button small onClick={() => filter({})}>Mais recentes</Button>}
        {runs.data && runs.data.length > pageSize && <Button small onClick={() => filter({ before: String(runs.data![pageSize - 1].id) })}>Mais antigas</Button>}
      </div>
    </Card>
  );
}
