import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CalendarRange, ExternalLink } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { EVENT_LABELS, fmtDate, fmtInt } from "../lib/format";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Page } from "../components/ui";

interface EventRow {
  id: string; kind: string; title: string; at: string; entity?: string;
  source: string; url?: string; run_id?: number;
}
interface Events {
  states: Record<string, string>; counts: Record<string, number>; total: number; page_size: number; items: EventRow[];
}

export default function Timeline() {
  const [params, setParams] = useSearchParams();
  const [error, setError] = useState("");
  const page = Math.max(1, Number(params.get("page")) || 1);
  const filters = Object.fromEntries(["kind", "uf", "start", "end"].map((k) => [k, params.get(k) ?? ""]));
  const query = useAsync(() => api.get<Events>("/atlas/timeline", { ...filters, page }), [params.toString()]);
  const data = query.data;
  const change = (n: number) => setParams({ ...filters, page: String(n) });
  function filter(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const inputs = new FormData(e.currentTarget);
    const next = new URLSearchParams();
    inputs.forEach((v, k) => { if (v) next.set(k, String(v)); });
    const start = next.get("start"), end = next.get("end");
    if (start && end && start > end) return setError("Escolha uma data final igual ou posterior à inicial.");
    setError("");
    setParams(next);
  }

  return <Page title="Linha do tempo" subtitle="Explore os eventos registrados por data, tipo e UF de associação. Horários em UTC."
    actions={<Link className="btn" to="/data">Consultar fontes</Link>}>
    <Card>
      <form key={params.toString()} id="timeline-filters" onSubmit={filter} className="row wrap gap controls">
        <label>Tipo de evento<select name="kind" defaultValue={filters.kind}>
          <option value="">Todos os eventos</option>
          {Object.entries(EVENT_LABELS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label>
        <label>UF associada<select name="uf" defaultValue={filters.uf} key={String(!!data)}>
          <option value="">Todas as regiões</option>
          {Object.entries(data?.states ?? {}).map(([code, state]) => <option value={code} key={code}>{code} · {state}</option>)}
        </select></label>
        <label>De<input type="date" name="start" defaultValue={filters.start} /></label>
        <label>Até<input type="date" name="end" defaultValue={filters.end} /></label>
        <Button variant="primary" type="submit" disabled={query.loading}>Filtrar</Button>
        <button className="btn" type="reset" onClick={() => { setParams({}); setError(""); }}>Limpar</button>
      </form>
      <ErrorBox error={error} />
    </Card>
    <ErrorBox error={query.error} />
    {!data && query.loading && <Loading />}
    {data && <Card title={<span className="row gap"><CalendarRange size={17} />{fmtInt(data.total)} eventos</span>}
      extra={<div className="row wrap gap-sm">{Object.entries(data.counts).map(([key, n]) =>
        <Badge key={key}>{EVENT_LABELS[key] ?? key} · {fmtInt(n)}</Badge>)}</div>}>
      {!data.items.length && <Empty>Sem eventos nesta seleção. Ajuste os filtros ou rode um conector no Núcleo.</Empty>}
      {data.items.map((item, i) => {
        const day = item.at.slice(0, 10);
        return <div key={item.id}>
          {day !== data.items[i - 1]?.at.slice(0, 10) && <h3 className="day">{fmtDate(day)}</h3>}
          <article className="timeline-row">
            <time dateTime={item.at}>{item.kind === "holiday" ? "Dia todo" : item.at.slice(11, 16)}</time>
            <div className="stack"><strong>{item.title}</strong>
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
    </Card>}
  </Page>;
}
