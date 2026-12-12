import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CalendarRange, Download, ExternalLink, MapPinned } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { EVENT_LABELS, fmtBRL, fmtDate, fmtInt } from "../lib/format";
import { statuses, type Projects } from "../lib/cases";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Page } from "../components/ui";
import SavedTerritories from "../components/SavedTerritories";
import TerritoryMap from "../components/TerritoryMap";

interface EventRow {
  id: string; kind: string; title: string; at: string; entity?: string;
  source: string; url?: string; run_id?: number; valor_global?: number;
  situacao?: string; abertura?: string; encerramento?: string; municipio?: string; valor_estimado?: number;
  cases: { id: number; name: string; status: keyof typeof statuses }[];
}
interface Events {
  states: Record<string, string>; counts: Record<string, number>; total: number; page_size: number; items: EventRow[];
  geo_limit: number; by_state: Record<string, number>;
  period: { start: string | null; end: string | null };
}
type Scope = Record<string, string | number>;
type Collection = GeoJSON.FeatureCollection<GeoJSON.Point | null, { entity: string | null; registros?: number }>;
const fetchMap = (scope: Scope) => api.get<Collection>("/atlas/events.geojson", scope);

function MapPanel({ data, geo, scope, select }: { data: Events; geo?: Collection; scope: Scope; select: (uf: string) => void }) {
  const values: Record<string, number> = geo ? {} : data.by_state;
  const points: number[][] = [];
  const contracts = scope.kind === "procurement";
  for (const f of geo?.features ?? []) {
    if (f.geometry) points.push(f.geometry.coordinates);
    if (f.properties.entity?.startsWith("uf:")) {
      const code = f.properties.entity.slice(3);
      values[code] = (values[code] ?? 0) + (contracts ? f.properties.registros ?? 0 : 1);
    }
  }
  return <Card className="timeline-map" title={scope.uf ? `Recorte · ${scope.uf}` : "Distribuição por UF"} extra={scope.uf ?
    <Button small onClick={() => select("")}>Ver Brasil</Button> : <Badge>Malha local</Badge>}>
    <TerritoryMap uf={String(scope.uf ?? "")} select={select} values={values} points={points} format={fmtInt}
      legend={contracts ? "Publicações" : "Eventos associados"} zoom={!contracts} />
    <p className="small muted">{contracts ? "Cada boletim reúne as publicações de uma UF em um dia, inclusive quando o total é zero." :
      "A cor usa a UF de associação. Os pontos indicam coordenadas registradas."}</p>
    {!geo && <p className="small">Mostrando totais por UF. Para ver os pontos e baixar o GeoJSON, reduza a seleção a {fmtInt(data.geo_limit)} eventos.</p>}
    {geo && points.length < geo.features.length && <span className="small muted">{fmtInt(geo.features.length - points.length)} sem coordenadas · incluídos na exportação</span>}
  </Card>;
}

function Period({ filters }: { filters: Record<string, string> }) {
  const [days, setDays] = useState(filters.days);
  return <>
    <label>Período<select name="days" value={days} onChange={(e) => setDays(e.target.value)}>
      <option value="">Datas fixas</option>
      {[7, 30, 90].map((n) => <option key={n} value={n}>Últimos {n} dias</option>)}
    </select></label>
    {!days && <>
      <label>De<input type="date" name="start" defaultValue={filters.start} /></label>
      <label>Até<input type="date" name="end" defaultValue={filters.end} /></label>
    </>}
  </>;
}

export default function Timeline() {
  const [params, setParams] = useSearchParams();
  const [error, setError] = useState("");
  const [reset, setReset] = useState(0);
  const [downloading, setDownloading] = useState(false);
  const page = Math.max(1, Number(params.get("page")) || 1);
  const map = params.get("map") !== "0";
  const projects = useAsync(() => api.get<Projects>("/projects"));
  const list = projects.data?.projects ?? [];
  const project = params.has("project") ? list.find((p) => p.id === Number(params.get("project"))) : list[0];
  const filters = Object.fromEntries(["kind", "uf", "start", "end", "days"].map((k) => [k, params.get(k) ?? ""]));
  const scope = Object.fromEntries(Object.entries(filters).filter(([, v]) => v));
  const key = JSON.stringify(scope);
  const queryKey = JSON.stringify([key, page, project?.id]);
  const query = useAsync(async () => {
    if (!projects.loading) {
      const data = await api.get<Events>("/atlas/timeline", { ...scope, page, project: project?.id });
      return { queryKey, data };
    }
  }, [queryKey, projects.loading]);
  const data = query.data?.queryKey === queryKey ? query.data.data : undefined;
  const aggregated = data && data.total > data.geo_limit;
  const ready = !!data && !aggregated && map;
  const geometry = useAsync(() => ready ? fetchMap(scope) : Promise.resolve(undefined), [ready ? key : null]);

  function apply(next: Scope, pid = project?.id) {
    const search = new URLSearchParams();
    for (const [k, v] of Object.entries(next)) if (v) search.set(k, String(v));
    if (pid) search.set("project", String(pid));
    if (!map) search.set("map", "0");
    setError("");
    setParams(search);
  }
  const change = (n: number) => apply({ ...scope, page: n });
  function filter(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const next = new FormData(e.currentTarget);
    if (next.get("start") && next.get("end") && String(next.get("start")) > String(next.get("end"))) {
      return setError("Escolha uma data final igual ou posterior à inicial.");
    }
    apply(Object.fromEntries([...next].map(([k, v]) => [k, String(v)])));
  }
  async function download() {
    setError("");
    setDownloading(true);
    try {
      const geo = geometry.data ?? await fetchMap(scope);
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([JSON.stringify(geo)], { type: "application/geo+json" }));
      link.download = `mirante-${scope.uf || "eventos"}-${scope.kind || "recorte"}.geojson`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (e) { setError(String(e)); } finally { setDownloading(false); }
  }

  return <Page title="Linha do tempo" subtitle="Explore eventos por data, tipo e UF de associação. Horários em UTC."
    actions={<>
      <Button onClick={() => { const p = new URLSearchParams(params); p.set("map", map ? "0" : "1"); setParams(p); }}>
        <MapPinned size={15} />{map ? "Ocultar mapa" : "Exibir mapa"}</Button>
      <Button onClick={download} disabled={downloading || aggregated || !data?.total || geometry.loading || !!geometry.error}
        title="Exportar todas as páginas do recorte, sem dados privados dos casos"><Download size={15} />Baixar GeoJSON</Button>
    </>}>
    <Card>
      <form key={key + reset} id="timeline-filters" onSubmit={filter} className="row wrap gap controls">
        <label>Tipo de evento<select name="kind" defaultValue={filters.kind}>
          <option value="">Todos os eventos</option>
          {Object.entries(EVENT_LABELS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label>
        <label>UF associada<select name="uf" defaultValue={filters.uf} key={String(!!data)}>
          <option value="">Todas as regiões</option>
          {Object.entries(data?.states ?? {}).map(([code, state]) => <option value={code} key={code}>{code} · {state}</option>)}
        </select></label>
        <Period filters={filters} />
        <Button variant="primary" type="submit" disabled={query.loading}>Filtrar</Button>
        <Button onClick={() => { apply({}); setReset((n) => n + 1); }}>Limpar</Button>
      </form>
      <div className="row gap wrap saved-territories">
        {!!list.length && <select aria-label="Projeto dos recortes" value={project?.id ?? ""} onChange={(e) => apply(scope, +e.target.value)}>
          {!project && <option value="">Selecione um projeto</option>}
          {list.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>}
        {project && <SavedTerritories key={project.id} project={project} scope={scope} open={apply} />}
        {project?.can_edit && <Link className="btn btn-sm" to={`/nucleo/monitores?${new URLSearchParams({ ...scope, project: String(project.id), new: "1" })}`}>Monitorar recorte</Link>}
        {!project && !list.length && <Link to="/governance">Configure um projeto para salvar recortes</Link>}
        {data && scope.days && <Badge>{fmtDate(data.period.start)} a {fmtDate(data.period.end)}</Badge>}
      </div>
      <ErrorBox error={error || projects.error} />
    </Card>
    <ErrorBox error={query.error || geometry.error} />
    {!data && query.loading && <Loading />}
    {data && <div className={map && (geometry.data || aggregated) ? "territory-grid" : ""}>
      {map && (geometry.data || aggregated) && <MapPanel data={data} geo={geometry.data} scope={scope} select={(uf) => apply({ ...scope, uf })} />}
      {ready && geometry.loading && <Loading label="Localizando eventos…" />}
      <Card title={<span className="row gap"><CalendarRange size={17} />{fmtInt(data.total)} eventos</span>}
        extra={<div className="row wrap gap-sm">{Object.entries(data.counts).map(([key, n]) =>
          <Badge key={key}>{EVENT_LABELS[key] ?? key} · {fmtInt(n)}</Badge>)}</div>}>
      {!data.items.length && <Empty>Sem eventos nesta seleção. Ajuste os filtros ou rode um conector no Núcleo.</Empty>}
      {data.items.map((item, i) => {
        const day = item.at.slice(0, 10);
        return <div key={item.id}>
          {day !== data.items[i - 1]?.at.slice(0, 10) && <h3 className="day">{fmtDate(day)}</h3>}
          <article className="timeline-row">
            <time dateTime={item.at}>{["holiday", "procurement"].includes(item.kind) ? "Dia todo" : item.at.slice(11, 16)}</time>
            <div className="stack"><strong>{item.title}</strong>
              {item.kind === "bid" && item.encerramento && <div className="stack small">
                <span>{item.municipio} · {item.situacao} na coleta · Prazo de {fmtDate(item.encerramento.slice(0,10))} às {item.encerramento.slice(11,16)} (Brasília)</span>
                <div className="row gap wrap"><Badge>{item.situacao !== "Divulgada" ? "Revisar situação" :
                  Date.parse(item.encerramento) <= Date.now() ? "Prazo encerrado" :
                  Date.parse(item.abertura!) > Date.now() ? "Aguardando abertura" : "No prazo cadastrado"}</Badge>
                  {item.valor_estimado ? `Estimativa · ${fmtBRL(item.valor_estimado)}` : "Sem estimativa"}
                  <Link to="/ia/documentos">Ler edital em PDF</Link>
                </div>
              </div>}
              {item.kind === "procurement" && <Link to={`/nucleo/contratos?day=${day}&uf=${item.entity?.slice(3)}`}>
                Valor global · {fmtBRL(item.valor_global!)} · Ver municípios no Núcleo</Link>}
              {item.cases.map((c) => <Link className="small" key={c.id} to={`/cases/${c.id}`}>Caso #{c.id} · {c.name} · {statuses[c.status]}</Link>)}
              <div className="row gap wrap small muted">
                <span>{EVENT_LABELS[item.kind] ?? item.kind} · {item.source}</span>
                {item.entity && <Link to={`/entity/${encodeURIComponent(item.entity)}`}>{item.entity}</Link>}
                {item.run_id && <Link to={`/data?run=${item.run_id}`}>Coleta #{item.run_id}</Link>}
                {item.url && /^https?:\/\//i.test(item.url) && <a href={item.url} target="_blank" rel="noreferrer">Fonte externa <ExternalLink size={11} /></a>}
              </div>
            </div>
          </article>
        </div>;
      })}
      {(page > 1 || data.total > data.page_size) && <div className="row gap wrap">
        <Button disabled={page === 1} onClick={() => change(page - 1)}>Anterior</Button>
        <span>Página {page}</span>
        <Button disabled={page * data.page_size >= data.total} onClick={() => change(page + 1)}>Próxima</Button>
      </div>}
      </Card>
    </div>}
  </Page>;
}
