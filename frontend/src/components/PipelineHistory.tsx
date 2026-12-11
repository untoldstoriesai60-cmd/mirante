import { useState } from "react";
import { Link } from "react-router-dom";
import { Check, X } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { fmtDateTime } from "../lib/format";
import { runLabels, stepNames, type Execution } from "../lib/operations";
import { describeStep } from "./PipelineBuilder";
import { Badge, Button, Card, Empty, ErrorBox, Loading } from "./ui";

function Entry({ run, project, reload }: { run: Execution; project: number; reload: () => void }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const decide = async (approve: boolean) => {
    setBusy(true);
    setError(undefined);
    try {
      await api.post(`/projects/${project}/pipelines/runs/${run.id}/decision`, { approve, note, version: run.version });
      setNote("");
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); reload(); }
  };
  const proposal = run.proposal;
  const colors = { pending: "#fbbf24", success: "#22c55e", running: "#38bdf8", blocked: "#fbbf24", rejected: "#fb7185", error: "#ef4444" };
  return <Card title={`#${run.id} · ${run.name}`} extra={<Badge color={colors[run.status]}>{runLabels[run.status]}</Badge>}>
    <div className="stack">
      <span className="muted small">{run.actor} · {fmtDateTime(run.started_at)}</span>
      <ol className="execution">
        {run.steps.map((step, i) => {
          const event = run.history[i];
          const batch = event?.batch_id ?? (i === run.history.length ? run.batch_id : undefined);
          return <li key={i} className={i > run.history.length ? "muted" : ""}>
            <strong>{stepNames[step.type]}</strong> · {describeStep(step)}
            {event && <div className="muted small">{fmtDateTime(event.at)} · {event.detail}
              {event.actor && <> · {event.actor} · {event.note}</>}
              {event.proposal?.case && <> · <Link to={`/cases/${event.proposal.case.id}`}>Caso #{event.proposal.case.id}</Link></>}
              {event.indicator && event.entity && <> · <Link to={`/analytics?${new URLSearchParams({ indicator: event.indicator, entity: event.entity })}`}>Ver série atual</Link></>}
            </div>}
            {batch && <Link className="small" to={`/data?run=${batch}`}>Conferir coleta #{batch}</Link>}
          </li>;
        })}
      </ol>
      {proposal && <div className="stack proposal">
        <strong>{proposal.note}</strong>
        {proposal.case && <>
          <Link to={`/cases/${proposal.case.id}`}>#{proposal.case.id} · {proposal.case.asset_name} · {proposal.case.score}/100 · {proposal.case.count} focos</Link>
          <span className="small">Ao aprovar, você assume este caso.</span>
        </>}
        {run.can_decide ? <>
          <label>Justificativa da decisão<textarea value={note} rows={2} maxLength={800} onChange={(e) => setNote(e.target.value)} /></label>
          <div className="row gap wrap">
            <Button variant="primary" disabled={busy || !note.trim()} onClick={() => decide(true)}>
              <Check size={14} />{proposal.case ? "Aprovar e assumir" : "Aprovar"}
            </Button>
            <Button disabled={busy || !note.trim()} onClick={() => decide(false)}><X size={14} />Recusar</Button>
          </div>
        </> : <span>Aguardando revisão de outro analista do projeto.</span>}
      </div>}
      <ErrorBox error={error} />
    </div>
  </Card>;
}

export default function PipelineHistory({ project, pending }: { project: number; pending: boolean }) {
  const [before, setBefore] = useState<number>();
  const runs = useAsync(() => api.get<Execution[]>(`/projects/${project}/pipelines/runs`, { pending, before }), [project, pending, before], 5000);
  return <div className="stack">
    <ErrorBox error={runs.error} />
    {!runs.data && runs.loading && <Loading />}
    {runs.data?.length === 0 && <Empty>{pending ? "Nenhuma decisão pendente." : "Nenhum pipeline executado nesta página."}</Empty>}
    {runs.data?.map((r) => <Entry key={r.id + "-" + r.version} run={r} project={project} reload={runs.reload} />)}
    <div className="row gap wrap">
      {before && <Button small onClick={() => setBefore(undefined)}>Mais recentes</Button>}
      {runs.data?.length === 30 && <Button small onClick={() => setBefore(runs.data?.at(-1)?.id)}>Mais antigas</Button>}
    </div>
  </div>;
}
