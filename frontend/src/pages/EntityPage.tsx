import { Fragment, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Network, Zap } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { EVENT_LABELS, fmtDate } from "../lib/format";
import type { EntityDetail } from "../lib/types";
import { Badge, Button, Card, ErrorBox, Loading, Page } from "../components/ui";
import { Versions } from "../components/Origins";
import { EChart, axisStyle } from "../components/EChart";

const ACTION_LABELS: Record<string, string> = {
  calcular_risco: "Calcular risco operacional",
  ativos_proximos: "Ativos próximos (300 km)",
  impacto_interrupcao: "Simular interrupção",
  resumo_indicadores: "Resumo de indicadores",
};

function IndicatorChart({ indicator, entity }: { indicator: string; entity: string }) {
  const s = useAsync(() => api.get<{ label: string; unit: string; points: [string, number][] }>("/analytics/series", { indicator, entity_id: entity }), [indicator, entity]);
  const [date, setDate] = useState("");
  if (!s.data) return <Loading />;
  const selected = date || s.data.points.at(-1)?.[0];
  return (
    <div>
      <h3>{s.data.label} <span className="muted small">({s.data.unit})</span></h3>
      <EChart height={180} option={{
        xAxis: { type: "time", ...axisStyle }, yAxis: { type: "value", scale: true, ...axisStyle },
        series: [{ type: "line", showSymbol: false, data: s.data.points, areaStyle: { opacity: 0.08 } }],
      }} />
      {selected && <details>
        <summary>Origem e revisões</summary>
        <select aria-label="Data da observação" value={selected} onChange={(e) => setDate(e.target.value)}>
          {[...s.data.points].reverse().map(([day]) => <option key={day} value={day}>{day}</option>)}
        </select>
        <Versions kind="observation" recordKey={`${indicator}|${entity}|${selected}`} />
      </details>}
    </div>
  );
}

export default function EntityPage() {
  const { id = "" } = useParams();
  const e = useAsync(() => api.get<EntityDetail>(`/entities/${encodeURIComponent(id)}`), [id]);
  const [actionOut, setActionOut] = useState<{ action: string; result: unknown } | null>(null);
  const [error, setError] = useState<string>();

  const runAction = async (action: string) => {
    setError(undefined);
    try {
      setActionOut({ action, result: await api.post(`/entities/${encodeURIComponent(id)}/actions/${action}`, {}) });
    } catch (err) {
      setError(String(err));
    }
  };

  if (e.error) return <Page title="Entidade"><ErrorBox error={e.error} /></Page>;
  if (!e.data) return <Loading />;
  const d = e.data;
  const simpleProps = Object.entries(d.properties).filter(([, v]) => typeof v !== "object" || v === null);
  const complexProps = Object.entries(d.properties).filter(([, v]) => typeof v === "object" && v !== null);
  return (
    <Page
      title={d.name}
      subtitle={`${d.type_label} · ${d.id} · fonte: ${d.source}`}
      actions={<>
        <Link className="btn" to={`/atlas/investigacao?id=${encodeURIComponent(d.id)}`}>Dossiê e vínculos</Link>
        <Link className="btn" to={`/graph?focus=${encodeURIComponent(d.id)}`}><Network size={15} /> Ver no grafo</Link>
      </>}
    >
      <ErrorBox error={error} />
      <div className="grid g-main">
        <div className="stack">
          <Card title="Propriedades">
            {d.description && <p style={{ marginTop: 0 }}>{d.description}</p>}
            <dl className="kv">
              {simpleProps.map(([k, v]) => <Fragment key={k}><dt>{k}</dt><dd>{String(v)}</dd></Fragment>)}
              {d.lat != null && <><dt>coordenadas</dt><dd>{d.lat.toFixed(4)}, {d.lon?.toFixed(4)}</dd></>}
              {d.tags.length > 0 && <><dt>tags</dt><dd>{d.tags.map((t) => <Badge key={t}>{t}</Badge>)}</dd></>}
            </dl>
            {complexProps.map(([k, v]) => (
              <details key={k} style={{ marginTop: 8 }}><summary className="muted">{k}</summary><pre className="code">{JSON.stringify(v, null, 2)}</pre></details>
            ))}
          </Card>
          {d.actions.length > 0 && (
            <Card title={<span className="row gap-sm"><Zap size={14} /> Ações da ontologia</span>}>
              <div className="row wrap gap-sm">
                {d.actions.map((a) => <Button key={a} small onClick={() => runAction(a)}>{ACTION_LABELS[a] ?? a}</Button>)}
              </div>
              {actionOut && <pre className="code" style={{ marginTop: 10 }}>{JSON.stringify(actionOut.result, null, 2)}</pre>}
            </Card>
          )}
          {d.indicators.length > 0 && (
            <Card title="Indicadores">
              <div className="grid g2">{d.indicators.slice(0, 6).map((i) => <IndicatorChart key={i} indicator={i} entity={d.id} />)}</div>
            </Card>
          )}
        </div>
        <div className="stack">
          <Card title="Origem e versões"><Versions kind="entity" recordKey={d.id} /></Card>
          <Card title={`Relações (${d.relations.length})`}>
            <div className="list" style={{ maxHeight: 420, overflowY: "auto" }}>
              {d.relations.map((r) => (
                <div key={r.id} className="list-item small">
                  <span className="muted">{r.direction === "out" ? "→" : "←"} {r.kind}</span>
                  <Link to={`/entity/${encodeURIComponent(r.other_id)}`} className="ellipsis">{r.other_name ?? r.other_id}</Link>
                </div>
              ))}
            </div>
          </Card>
          <Card title="Eventos vinculados">
            {d.events.length === 0 ? <span className="muted">Nenhum evento vinculado.</span> : (
              <div className="list">
                {d.events.map((ev) => (
                  <div key={ev.id} className="list-item small">
                    <span className="ellipsis">{ev.title}</span>
                    <span className="row gap-sm"><Badge>{EVENT_LABELS[ev.kind] ?? ev.kind}</Badge>{fmtDate(ev.occurred_at)}</span>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </div>
    </Page>
  );
}
