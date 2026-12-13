import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import cytoscape, { type Core } from "cytoscape";
import { Maximize2, Route as RouteIcon, Search } from "lucide-react";
import LayerPanel from "../components/LayerPanel";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { fmt } from "../lib/format";
import type { CyElements, EntityDetail, EntityType, Status } from "../lib/types";
import { Badge, Button, Card, ErrorBox } from "../components/ui";

const STYLE: cytoscape.StylesheetJson = [
  {
    selector: "node",
    style: {
      "background-color": "data(color)", label: "data(label)", color: "#f0f0f0", "font-family": "IBM Plex Sans", "font-size": 11,
      "text-valign": "bottom", "text-margin-y": 4, width: 16, height: 16, "border-width": 1.5, "border-color": "#171717",
      "text-outline-color": "#171717", "text-outline-width": 2, "min-zoomed-font-size": 9,
    },
  },
  { selector: "node[type = 'pais'], node[type = 'regiao']", style: { width: 26, height: 26, "font-size": 11 } },
  { selector: "node[type = 'corredor']", style: { shape: "round-rectangle", width: 22, height: 12 } },
  { selector: "node:selected", style: { "border-color": "#fafafa", "border-width": 3 } },
  { selector: "node.path", style: { "border-color": "#f59e0b", "border-width": 4 } },
  {
    selector: "edge",
    style: {
      width: 1, "line-color": "#747474", "curve-style": "bezier", "target-arrow-shape": "triangle",
      "target-arrow-color": "#747474", "arrow-scale": 0.6, label: "", "font-size": 7, color: "#e2e2e2",
    },
  },
  { selector: "edge.path", style: { "line-color": "#f59e0b", "target-arrow-color": "#f59e0b", width: 3 } },
  { selector: "edge:selected", style: { label: "data(kind)", "line-color": "#fafafa" } },
];

export default function KnowledgeGraph() {
  const [params] = useSearchParams();
  const box = useRef<HTMLDivElement>(null);
  const cy = useRef<Core | null>(null);
  const types = useAsync(() => api.get<EntityType[]>("/ontology/types"), []);
  const metrics = useAsync(() => api.get<{ betweenness: { id: string; name: string; value: number }[]; nodes: number; edges: number }>("/graph/metrics"), []);
  const status = useAsync(() => api.get<Status>("/status"), []);
  const [active, setActive] = useState<string[]>(["pais", "regiao", "uf", "porto", "corredor", "bioma", "orgao"]);
  const [detail, setDetail] = useState<EntityDetail | null>(null);
  const [query, setQuery] = useState("");
  const [route, setRoute] = useState<{ id: string; name: string }[]>([]);
  const [pathA, setPathA] = useState("uf:MT");
  const [pathB, setPathB] = useState("porto:santos");
  const [cypher, setCypher] = useState("MATCH (u:Usina)-[:LOCALIZADO_EM]->(e:Uf) RETURN {usina: u.name, uf: e.name}");
  const [cypherOut, setCypherOut] = useState<unknown[] | null>(null);
  const [error, setError] = useState<string>();

  const merge = (els: CyElements, layout = true) => {
    if (!cy.current) return;
    const c = cy.current;
    c.add([...els.nodes.filter((n) => c.getElementById(n.data.id).empty()), ...els.edges.filter((e) => c.getElementById(e.data.id).empty())]);
    if (layout) c.layout({ name: "cose", animate: false, nodeRepulsion: () => 9000, idealEdgeLength: () => 70, padding: 30 } as cytoscape.LayoutOptions).run();
  };

  const loadOverview = async (t = active) => {
    setError(undefined);
    setRoute([]);
    cy.current?.elements().remove();
    try {
      merge(await api.get<CyElements>("/graph/overview", { types: t.join(",") }));
    } catch (e) {
      setError(String(e));
    }
  };

  const select = async (id: string) => {
    try {
      setDetail(await api.get<EntityDetail>(`/entities/${encodeURIComponent(id)}`));
    } catch {
      setDetail(null);
    }
  };

  const expand = async (id: string) => {
    try {
      merge(await api.get<CyElements>(`/graph/neighborhood/${encodeURIComponent(id)}`));
      cy.current?.getElementById(id).select();
    } catch (e) {
      setError(String(e));
    }
  };

  useEffect(() => {
    if (!box.current) return;
    cy.current = cytoscape({ container: box.current, style: STYLE, wheelSensitivity: 0.3, minZoom: 0.1, maxZoom: 4 });
    cy.current.on("tap", "node", (e) => select(e.target.id()));
    cy.current.on("dbltap", "node", (e) => expand(e.target.id()));
    const resize = new ResizeObserver(() => cy.current?.resize());
    resize.observe(box.current);
    const focus = params.get("focus");
    if (focus) {
      expand(focus).then(() => select(focus));
    } else loadOverview();
    return () => {
      resize.disconnect();
      cy.current?.destroy();
      cy.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const withFeedback = (fn: () => Promise<void>) => async () => {
    setError(undefined);
    try { await fn(); } catch (e) { setError(String(e)); }
  };

  const search = withFeedback(async () => {
    if (!query.trim()) return setError("Digite o nome de uma entidade.");
    const r = await api.get<{ entities: { id: string }[] }>("/search", { q: query });
    const first = r.entities[0];
    if (!first) return setError(`Nada encontrado para "${query}"`);
    await expand(first.id);
    select(first.id);
    cy.current?.animate({ center: { eles: cy.current.getElementById(first.id) }, zoom: 1.4 });
  });

  const findPath = withFeedback(async () => {
    setRoute([]);
    cy.current?.elements().removeClass("path");
    const r = await api.get<{ path: { id: string; name: string }[]; error?: string }>("/graph/path", { a: pathA, b: pathB });
    if (!r.path.length) return setError("Nenhuma rota encontrada. Confira os identificadores de origem e destino.");
    if (!cy.current) return;
    const c = cy.current;
    setRoute(r.path);
    for (const p of r.path) if (c.getElementById(p.id).empty()) await expand(p.id);
    r.path.forEach((p, i) => {
      c.getElementById(p.id).addClass("path");
      if (i > 0) c.edges().filter((e) => (e.source().id() === r.path[i - 1].id && e.target().id() === p.id) || (e.target().id() === r.path[i - 1].id && e.source().id() === p.id)).addClass("path");
    });
    c.fit(c.elements(".path"), 80);
    if (c.zoom() > 1.3) c.zoom(1.3);
    c.center(c.elements(".path"));
  });

  const runCypher = async () => {
    setError(undefined);
    try {
      setCypherOut((await api.post<{ rows: unknown[] }>("/graph/cypher", { query: cypher })).rows);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <div className="graph-layout">
      <div className="graph-canvas">
        <div ref={box} style={{ position: "absolute", inset: 0 }} />
        <LayerPanel title="Grafo de relações">
          <div className="row gap-sm">
            <input className="grow" value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === "Enter" && search()} placeholder="Focar em entidade…" />
            <Button small title="Focar em entidade" onClick={search}><Search size={13} /></Button>
          </div>
          <div className="row wrap gap-sm">
            {types.data?.map((t) => (
              <label key={t.key} className="inline small">
                <input
                  type="checkbox"
                  checked={active.includes(t.key)}
                  onChange={() => setActive(active.includes(t.key) ? active.filter((x) => x !== t.key) : [...active, t.key])}
                />
                <span className="legend-dot" style={{ background: t.color }} /> {t.label}
              </label>
            ))}
          </div>
          <Button small onClick={() => loadOverview()}><Maximize2 size={13} /> Recarregar visão</Button>
          <span className="muted small">Clique para detalhes · duplo clique para expandir vizinhança</span>
        </LayerPanel>
      </div>
      <aside className="side">
        <ErrorBox error={error} />
        {detail ? (
          <Card title={detail.name} extra={<Badge>{detail.type_label}</Badge>}>
            <p className="muted small" style={{ marginTop: 0 }}>{detail.description}</p>
            <div className="row gap-sm wrap">
              <Button small onClick={() => expand(detail.id)}>Expandir</Button>
              <Link to={`/entity/${encodeURIComponent(detail.id)}`} className="btn btn-sm">Ficha completa</Link>
            </div>
            <div className="list" style={{ marginTop: 8 }}>
              {detail.relations.slice(0, 14).map((r) => (
                <div key={r.id} className="list-item small">
                  <span className="muted">{r.direction === "out" ? "→" : "←"} {r.kind}</span>
                  <a onClick={() => { expand(r.other_id); select(r.other_id); }} style={{ cursor: "pointer" }} className="ellipsis">{r.other_name ?? r.other_id}</a>
                </div>
              ))}
            </div>
          </Card>
        ) : (
          <Card title="Entidade"><span className="muted">Selecione um nó no grafo.</span></Card>
        )}
        <Card title={<span className="row gap-sm"><RouteIcon size={14} /> Caminho mais curto</span>}>
          <div className="stack">
            <input value={pathA} onChange={(e) => setPathA(e.target.value)} placeholder="origem (ex.: uf:MT)" />
            <input value={pathB} onChange={(e) => setPathB(e.target.value)} placeholder="destino (ex.: porto:santos)" />
            <Button small onClick={findPath}>Encontrar rota</Button>
            {route.length > 0 && <div aria-live="polite" className="small">
              <strong>{route.length - 1} conexões</strong>
              <ol>{route.map((node) => <li key={node.id}>
                <Link to={`/entity/${encodeURIComponent(node.id)}`}>{node.name || node.id}</Link>
              </li>)}</ol>
            </div>}
          </div>
        </Card>
        <Card title="Centralidade (intermediação)">
          <div className="list">
            {metrics.data?.betweenness.slice(0, 8).map((m) => (
              <div key={m.id} className="list-item small">
                <a style={{ cursor: "pointer" }} onClick={() => { expand(m.id); select(m.id); }}>{m.name}</a>
                <span className="muted">{fmt(m.value, 3)}</span>
              </div>
            ))}
          </div>
          {metrics.data && <span className="muted small">{metrics.data.nodes} nós · {metrics.data.edges} arestas na rede logística</span>}
        </Card>
        <Card title="Cypher (Apache AGE)" extra={<Badge color={status.data?.database.age ? "#22c55e" : "#737373"}>{status.data?.database.age ? "ativo" : "indisponível"}</Badge>}>
          <div className="stack">
            <textarea aria-label="Consulta Cypher" className="mono" rows={4} value={cypher} onChange={(e) => setCypher(e.target.value)} />
            <span className="muted small">Somente leitura. Retorne uma única expressão (use um mapa). Sincronize o grafo em Governança.</span>
            <Button small onClick={runCypher} disabled={!status.data?.database.age}>Executar</Button>
            {cypherOut && <pre className="code">{JSON.stringify(cypherOut.slice(0, 50), null, 2)}</pre>}
          </div>
        </Card>
      </aside>
    </div>
  );
}
