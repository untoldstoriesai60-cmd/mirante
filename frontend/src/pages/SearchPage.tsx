import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Sparkles } from "lucide-react";
import { statuses, type CaseRow } from "../lib/cases";
import { api } from "../lib/api";
import { useAsync, useCanAnalyze } from "../lib/hooks";
import { EVENT_LABELS, fmtDate } from "../lib/format";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Page } from "../components/ui";

interface Result {
  query: string;
  cases: CaseRow[];
  entities: { id: string; name: string; type_label: string; description: string; score: number | null }[];
  semantic: { id: string; name: string; type_label: string; description: string; score: number }[];
  semantic_error: string | null;
  events: { id: string; kind: string; title: string; occurred_at: string; url: string | null; source: string }[];
  indicators: { key: string; label: string; unit: string; source: string }[];
}

export default function SearchPage() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const [semantic, setSemantic] = useState(false);
  const [indexMsg, setIndexMsg] = useState<string>();
  const res = useAsync(() => (q ? api.get<Result>("/search", { q, semantic }) : Promise.resolve(undefined)), [q, semantic]);
  const canAnalyze = useCanAnalyze();
  const [input, setInput] = useState(q);
  useEffect(() => setInput(q), [q]);

  const index = async () => {
    setIndexMsg("Gerando embeddings com o modelo local…");
    try {
      const r = await api.post<{ indexadas: number }>("/search/index");
      setIndexMsg(`${r.indexadas} entidades indexadas.`);
    } catch (e) {
      setIndexMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const d = res.data;
  return (
    <Page
      title="Universal Search"
      subtitle="Busca textual tolerante a acentos e busca semântica por similaridade (embeddings locais + pgvector)."
      actions={canAnalyze && <Button onClick={index}><Sparkles size={15} /> Indexar embeddings</Button>}
    >
      <form className="row wrap gap search-form" onSubmit={(e) => { e.preventDefault(); setParams({ q: input }); }}>
        <input className="grow" value={input} onChange={(e) => setInput(e.target.value)} placeholder="Ex.: hidrelétricas no Pará, porto de Santos, Selic…" />
        <label className="inline"><input type="checkbox" checked={semantic} onChange={(e) => setSemantic(e.target.checked)} /> semântica</label>
        <Button type="submit" variant="primary">Buscar</Button>
      </form>
      {indexMsg && <span className="muted">{indexMsg}</span>}
      <ErrorBox error={res.error} />
      {!q ? <Empty>Digite um termo para pesquisar em toda a base.</Empty> : res.loading ? <Loading /> : d && (
        <div className="grid g2">
          {d.cases.length > 0 && <Card className="span2" title="Casos de triagem">
            <div className="list">
              {d.cases.map((item) => (
                <Link key={item.id} className="list-item" to={`/cases/${item.id}`}>
                  <span>#{item.id} · {item.asset_name}{item.demo && " · simulação"}</span>
                  <Badge>{statuses[item.status]}</Badge>
                </Link>
              ))}
            </div>
          </Card>}
          <Card title={`Entidades (${d.entities.length})`}>
            {d.entities.length === 0 ? <span className="muted">Nada encontrado.</span> : (
              <div className="list">
                {d.entities.map((e) => (
                  <div key={e.id} className="list-item">
                    <div className="stack" style={{ gap: 2, minWidth: 0 }}>
                      <Link to={`/entity/${encodeURIComponent(e.id)}`}>{e.name}</Link>
                      <span className="muted small ellipsis">{e.description}</span>
                    </div>
                    <Badge>{e.type_label}</Badge>
                  </div>
                ))}
              </div>
            )}
          </Card>
          <div className="stack">
            {semantic && (
              <Card title="Resultados semânticos">
                {d.semantic_error ? <ErrorBox error={d.semantic_error} /> : d.semantic.length === 0 ? (
                  <span className="muted">Sem embeddings indexados. Use “Indexar embeddings”.</span>
                ) : (
                  <div className="list">
                    {d.semantic.map((e) => (
                      <div key={e.id} className="list-item">
                        <Link to={`/entity/${encodeURIComponent(e.id)}`}>{e.name}</Link>
                        <Badge>{(e.score * 100).toFixed(0)}%</Badge>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            )}
            <Card title={`Indicadores (${d.indicators.length})`}>
              {d.indicators.map((i) => (
                <div key={i.key} className="list-item">
                  <Link to={`/analytics?indicator=${i.key}`}>{i.label}</Link>
                  <span className="muted small">{i.source}</span>
                </div>
              ))}
              {d.indicators.length === 0 && <span className="muted">Nenhum.</span>}
            </Card>
            <Card title={`Eventos (${d.events.length})`}>
              <div className="list">
                {d.events.map((e) => (
                  <div key={e.id} className="list-item">
                    {e.url ? <a href={e.url} target="_blank" rel="noreferrer" className="ellipsis">{e.title}</a> : <span className="ellipsis">{e.title}</span>}
                    <span className="row gap-sm"><Badge>{EVENT_LABELS[e.kind] ?? e.kind}</Badge><span className="muted small">{fmtDate(e.occurred_at)}</span></span>
                  </div>
                ))}
              </div>
              {d.events.length === 0 && <span className="muted">Nenhum.</span>}
            </Card>
          </div>
        </div>
      )}
    </Page>
  );
}
