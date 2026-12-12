import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { fmt, fmtDate, fmtDateTime, RISK_COLORS } from "../lib/format";
import type { CaseRow } from "../lib/cases";
import type { IngestRun, RiskItem } from "../lib/types";
import { widgetNames, type Editor, type Widget, type Execution } from "../lib/operations";
import { EChart, axisStyle } from "./EChart";
import { RunStatus } from "./RunHistory";
import { SeriesPicker } from "./PipelineBuilder";
import { ItemButtons } from "./ViewEditor";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Stat } from "./ui";

interface Series { label: string; unit: string; source: string; points: [string, number][] }

function Chart({ widget }: { widget: Widget }) {
  const indicator = widget.indicator ?? "";
  const entity = widget.entity ?? "pais:BR";
  const series = useAsync(() => api.get<Series>("/analytics/series", { indicator, entity_id: entity }), [indicator, entity], 60000);
  if (series.error) return <ErrorBox error={series.error} />;
  const data = series.data;
  if (!data) return <Loading />;
  const latest = data.points.at(-1);
  if (!latest) return <Empty>Sem valores para {indicator} em {entity}.</Empty>;
  const qs = new URLSearchParams({ indicator, entity });
  return <div className="stack">
    <div className="row gap spread wrap"><strong>{data.label} · {entity}</strong>
      <span className="stat-value">{fmt(latest[1])} {data.unit}</span>
    </div>
    <EChart height={170} option={{
      grid: { left: 58, right: 26, bottom: 30, top: 16 },
      xAxis: { type: "category", ...axisStyle, data: data.points.map(([day]) => fmtDate(day)) },
      yAxis: { type: "value", scale: true, ...axisStyle },
      series: [{ type: "line", data: data.points.map(([, v]) => v), itemStyle: { color: "#f5a524" }, areaStyle: { opacity: 0.09 } }],
    }} />
    <div className="row gap wrap small">
      <span className="muted">{data.source} · {fmtDate(latest[0])}</span>
      <Link to={`/analytics?${qs}`}>Analytics</Link>
      <Link to={`/copilot?${qs}`}>Copilot</Link>
      <Link to={`/nucleo/linhagem?${qs}`}>Linhagem</Link>
    </div>
  </div>;
}

export default function Dashboard({ editor, project }: { editor: Editor<Widget>; project: number }) {
  const { items, change, editing } = editor;
  const [type, setType] = useState<Widget["type"]>("chart");
  const path = `/projects/${project}`;
  const cases = useAsync(() => api.get<CaseRow[]>(path + "/cases"), [project], 20000);
  const pending = useAsync(() => api.get<Execution[]>(path + "/pipelines/runs", { pending: true }), [project], 15000);
  const hasRisk = items.some((item) => item.type === "risk");
  const hasRuns = items.some((item) => item.type === "runs");
  const risks = useAsync(() => hasRisk ? api.get<RiskItem[]>("/risk/ranking", { limit: 6 }) : Promise.resolve([]),
    [hasRisk], hasRisk ? 60000 : undefined);
  const runs = useAsync(() => hasRuns ? api.get<IngestRun[]>("/ingest/runs", { limit: 6 }) : Promise.resolve([]),
    [hasRuns], hasRuns ? 10000 : undefined);
  const active = cases.data?.filter((c) => c.status === "open" || c.status === "investigating").sort((a, b) => b.score - a.score);
  const decisions = `/workflows?project=${project}&tab=pending`;

  function render(widget: Widget, replace: (v: Widget) => void) {
    switch (widget.type) {
      case "summary": return <div className="grid g3">
        <Stat label="Casos em aberto" value={fmt(active?.length)} accent="#fb923c" hint={<Link to={`/atlas?project=${project}`}>Abrir triagem</Link>} />
        <Stat label="Sem responsável" value={fmt(active?.filter((c) => !c.assignee).length)} />
        <Stat label="Aprovações" value={pending.data?.length === 30 ? "30+" : fmt(pending.data?.length)} accent="#38bdf8"
          hint={<Link to={decisions}>Revisar propostas</Link>} />
      </div>;
      case "cases": return !active ? <Loading /> : !active.length ? <Empty>Nenhum caso aberto.</Empty> :
        active.slice(0, 6).map((item) => <Link key={item.id} className="list-item" to={`/cases/${item.id}`}>
          <span>{item.asset_name} · {item.uf}</span><Badge color={RISK_COLORS[item.level]}>{fmt(item.score)}/100</Badge>
        </Link>);
      case "decisions": return !pending.data ? <Loading /> : !pending.data.length ?
        <Empty>Nenhuma proposta pendente. <Link to={`/workflows?project=${project}`}>Ver pipelines</Link></Empty> :
        pending.data.slice(0, 6).map((r) => <Link className="list-item wrap" to={decisions} key={r.id}>
          <strong>#{r.id} · {r.name}</strong><span className="muted">{r.proposal?.note}</span></Link>);
      case "chart": return <div className="stack">
        {editing && <div className="row gap wrap">
          <SeriesPicker entity={widget.entity ?? "pais:BR"} indicator={widget.indicator ?? ""}
            set={(indicator, entity) => replace({ ...widget, indicator, entity })} />
        </div>}
        {widget.indicator && widget.entity && <Chart widget={widget} />}
      </div>;
      case "runs": return !runs.data ? <Loading /> : !runs.data.length ? <Empty>Sem coletas.</Empty> :
        runs.data.map((r) => <Link key={r.id} className="list-item wrap" to={`/data?run=${r.id}`}>
          <span>#{r.id} · {r.connector}</span><span className="muted small">{fmtDateTime(r.started_at)}</span>
          <RunStatus status={r.status} />
        </Link>);
      case "risk": return !risks.data ? <Loading /> : !risks.data.some((r) => r.score != null) ?
        <Empty>Sem dados recentes de exposição.</Empty> : risks.data.filter((r) => r.score != null).map((r) =>
          <Link className="list-item" to={`/entity/${encodeURIComponent(r.id)}`} key={r.id}>
            {r.name}<Badge color={RISK_COLORS[r.nivel]}>{fmt(r.score)}/100</Badge></Link>);
    }
  }

  return <>
    <ErrorBox error={cases.error ?? pending.error ?? risks.error ?? runs.error} />
    {editing && <div className="row gap wrap">
      <select aria-label="Tipo de bloco" value={type} onChange={(e) => setType(e.target.value as Widget["type"])}>
        {Object.entries(widgetNames).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
      <Button onClick={() => change([...items, { type }])} disabled={items.length >= 12}><Plus size={14} /> Adicionar bloco</Button>
      <span className="muted small">{items.length} de 12 · Casos e decisões pertencem ao projeto. Os outros dados são globais.</span>
    </div>}
    <div className="grid g2">
      {items.map((item, i) => {
        const replace = (widget: Widget) => change(items.map((old, j) => i === j ? widget : old));
        return <Card key={i} className={item.wide ? "span2" : ""} title={widgetNames[item.type]} extra={editing && <div className="row wrap gap">
          <label className="inline"><input type="checkbox" checked={item.wide ?? false} onChange={(e) => replace({ ...item, wide: e.target.checked })} /> Largura total</label>
          <ItemButtons editor={editor} index={i} />
        </div>}>{render(item, replace)}</Card>;
      })}
    </div>
  </>;
}
