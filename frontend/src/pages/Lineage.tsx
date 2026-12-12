import { Link, useSearchParams } from "react-router-dom";
import { ArrowRight, Database, Network, ChartNoAxesCombined } from "lucide-react";
import { api } from "../lib/api";
import { useAsync, useCanAnalyze } from "../lib/hooks";
import { fmt, fmtDate, fmtDateTime } from "../lib/format";
import type { Origin } from "../lib/cases";
import type { SeriesInfo } from "../lib/operations";
import SeriesEntity from "../components/SeriesEntity";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Page } from "../components/ui";

interface LineageData {
  point: { value: number; date: string } | null;
  revisions: (Origin & { value: number; previous_value: number | null })[];
  uses: { id: number; kind: string; name: string; project: string; project_id: number; blocks: number[]; shared: boolean }[];
}

export default function Lineage() {
  const analyst = useCanAnalyze();
  const [params, setParams] = useSearchParams();
  const indicators = useAsync(() => api.get<SeriesInfo[]>("/analytics/indicators"));
  const indicator = params.get("indicator") ?? indicators.data?.[0]?.key ?? "";
  const entity = params.get("entity") || "pais:BR";
  const series = indicators.data?.find((s) => s.key === indicator);
  const day = params.get("day") ?? "";
  const qs = new URLSearchParams({ indicator, entity });
  const result = useAsync(() => indicator ? api.get<LineageData>("/analytics/lineage", { indicator, entity, day }) :
    Promise.resolve(undefined), [indicator, entity, day]);
  const data = result.data;
  const origin = data?.revisions[0];
  return <Page title="Linhagem de dados" subtitle="Rastreie a observação até a coleta e confira quais painéis e regras usam a série."
    actions={<Button onClick={() => { indicators.reload(); result.reload(); }}>Atualizar</Button>}>
    <ErrorBox error={indicators.error ?? result.error} />
    <Card><div className="row gap wrap controls">
      <label className="grow">Indicador<select value={indicator} onChange={(e) => setParams({ indicator: e.target.value })}>
        {!series && <option value={indicator}>{indicator || "Escolha uma série"}</option>}
        {indicators.data?.map((s) => <option key={s.key} value={s.key}>{s.label} · {s.key}</option>)}
      </select></label>
      <SeriesEntity indicators={[indicator]} entity={entity} change={(entity) => setParams({ indicator, entity })} />
      {analyst && indicator && <Link className="btn" to={`/nucleo/monitores?new=1&${qs}`}>Monitorar série</Link>}
      {day && <Link className="btn" to={`/nucleo/linhagem?${qs}`}>Mais recente</Link>}
      <Link className="btn" to="/data">Catálogo de dados</Link>
    </div></Card>
    {!indicator && !indicators.loading && <Empty>Importe uma série ou colete dados no Catálogo de dados para começar.</Empty>}
    {result.loading && !data && <Loading />}
    {data && <>
      <div className="lineage">
        <section><h3><Database size={17} /> Origem</h3>
          <strong>{series?.source ?? "Origem desconhecida"}</strong>
          {origin ? <>
            <Link to={`/data?run=${origin.run_id}`}>Coleta #{origin.run_id} · {origin.source}</Link>
            <span className="small muted">{fmtDateTime(origin.collected_at)}</span>
          </> : <span className="muted">Sem coleta vinculada.</span>}
        </section>
        <ArrowRight />
        <section><h3><ChartNoAxesCombined size={17} /> Indicador</h3>
          <strong>{series?.label ?? indicator} · {entity}</strong>
          {data.point ? <>
            <span className="stat-value">{fmt(data.point.value, 8)} {series?.unit}</span>
            <small>{fmtDate(data.point.date)}</small>
            <div className="row gap wrap"><Link to={`/analytics?${qs}`}>Análise de séries</Link><Link to={`/copilot?${qs}`}>Assistente</Link>
              <Link to={`/ia/avaliacoes?${qs}`}>Testar busca</Link></div>
          </> : <span className="muted">Sem dados. Confira a entidade selecionada.</span>}
        </section>
        <ArrowRight />
        <section><h3><Network size={17} /> Uso direto · {data.uses.length}</h3>
          {!data.uses.length && <span className="muted">Nenhum painel ou pipeline visível usa esta série.</span>}
          {data.uses.map((v) => <div key={v.id} className="stack">
            <Link to={`/${v.kind === "dashboard" ? "dashboards" : "workflows"}?project=${v.project_id}&view=${v.id}`}>{v.name}</Link>
            <span className="small muted">{v.kind === "dashboard" ? "Painel" : "Pipeline"} · {v.project} · {v.blocks.length === 1 ? "Bloco" : "Blocos"} {v.blocks.join(", ")} {!v.shared && "· Privado"}</span>
          </div>)}
        </section>
      </div>
      <Card title={day ? `Revisões de ${fmtDate(day)}` : "Revisões da última observação"} extra={<Badge>Até 10 versões</Badge>}>
        {!origin && <Empty>Sem revisões rastreáveis para esta seleção.</Empty>}
        {data.revisions.map((r) => <div key={r.id} className="list-item wrap">
          <Link to={`/data?run=${r.run_id}`}>Coleta #{r.run_id}</Link>
          <span>{fmtDateTime(r.collected_at)}</span>
          <span>{r.previous_value !== null && `${fmt(r.previous_value, 8)} → `}{fmt(r.value, 8)} {series?.unit}</span>
        </div>)}
      </Card>
    </>}
  </Page>;
}
