import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import cytoscape, { type Core } from "cytoscape";
import { Download, Printer, Route as RouteIcon, Search } from "lucide-react";
import EntityPicker from "../components/EntityPicker";
import { Badge, Card, ErrorBox, Loading, Page } from "../components/ui";
import {
  type AroundResult, type Dossier, type EntitySummary, errorText, fmtDateTime, fmtMoney, governance, investigation,
} from "../lib/platform";

const TYPE_COLOR: Record<string, string> = {
  empresa: "#60a5fa", orgao: "#f59e0b", pessoa: "#f472b6", contrato: "#a3e635", sancao: "#ef4444",
  municipio: "#94a3b8", uf: "#94a3b8", candidatura: "#c084fc", unidade_compradora: "#fbbf24",
};

const STYLE: cytoscape.StylesheetJson = [
  {
    selector: "node",
    style: {
      "background-color": "data(color)", label: "data(label)", color: "#f0f0f0", "font-size": 10, "text-valign": "bottom",
      "text-margin-y": 4, width: 18, height: 18, "border-width": 1.5, "border-color": "#171717",
      "text-outline-color": "#171717", "text-outline-width": 2, "text-max-width": "140px", "text-wrap": "ellipsis",
    },
  },
  { selector: "node.focus", style: { width: 28, height: 28, "border-color": "#fafafa", "border-width": 3 } },
  { selector: "node.path", style: { "border-color": "#f59e0b", "border-width": 4 } },
  { selector: "node:selected", style: { "border-color": "#fafafa", "border-width": 3 } },
  {
    selector: "edge",
    style: {
      width: 1, "line-color": "#6b6b6b", "curve-style": "bezier", "target-arrow-shape": "triangle", "target-arrow-color": "#6b6b6b",
      "arrow-scale": 0.6, label: "data(kind)", "font-size": 7, color: "#bdbdbd", "text-rotation": "autorotate",
      "min-zoomed-font-size": 8,
    },
  },
  { selector: "edge.path", style: { "line-color": "#f59e0b", "target-arrow-color": "#f59e0b", width: 3 } },
];

const FLAG_LABEL: Record<string, string> = {
  contrato_durante_sancao: "Contrato durante sanção", empresa_recente: "Empresa recém-aberta",
  capital_baixo: "Capital baixo para o contrato", situacao_cadastral: "Situação cadastral irregular",
  socios_em_comum: "Sócios em comum",
};

function show(v: unknown): string {
  if (v == null || v === "") return "—";
  if (typeof v === "number") return v.toLocaleString("pt-BR");
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

export default function Investigation() {
  const [params, setParams] = useSearchParams();
  const focus = params.get("id") ?? "";
  const [dossier, setDossier] = useState<Dossier>();
  const [error, setError] = useState<string>();
  const [loading, setLoading] = useState(false);
  const [around, setAround] = useState<AroundResult>();
  const [scheme, setScheme] = useState("cnpj");
  const [schemes, setSchemes] = useState<Record<string, string>>({});
  const [value, setValue] = useState("");
  const [pathInfo, setPathInfo] = useState<string>();
  const box = useRef<HTMLDivElement>(null);
  const cy = useRef<Core>(undefined);

  const open = useCallback((id: string) => setParams(id ? { id } : {}), [setParams]);

  useEffect(() => { investigation.schemes().then(setSchemes).catch(() => undefined); }, []);

  useEffect(() => {
    cy.current = cytoscape({ container: box.current, style: STYLE, wheelSensitivity: 0.3, minZoom: 0.1, maxZoom: 4 });
    return () => cy.current?.destroy();
  }, []);

  useEffect(() => {
    const c = cy.current;
    if (!c) return;
    const handler = (e: cytoscape.EventObject) => open(e.target.id());
    c.on("dbltap", "node", handler);
    return () => { c.off("dbltap", "node", handler); };
  }, [open]);

  const addToGraph = useCallback((nodes: EntitySummary[], edges: AroundResult["edges"], layout = true) => {
    const c = cy.current;
    if (!c) return;
    c.batch(() => {
      for (const n of nodes) {
        const data = { id: n.id, label: n.redacted ? "[protegido]" : n.name, type: n.type, color: TYPE_COLOR[n.type] ?? "#d4d4d4" };
        if (c.getElementById(n.id).empty()) c.add({ group: "nodes", data });
        else c.getElementById(n.id).data(data);
      }
      for (const e of edges) {
        const id = `e${e.id}`;
        if (c.getElementById(id).empty() && !c.getElementById(e.source).empty() && !c.getElementById(e.target).empty()) {
          c.add({ group: "edges", data: { id, source: e.source, target: e.target, kind: e.kind } });
        }
      }
    });
    if (layout) c.layout({ name: "cose", animate: false, nodeRepulsion: () => 9000, idealEdgeLength: () => 90, padding: 30 } as cytoscape.LayoutOptions).run();
  }, []);

  useEffect(() => {
    if (!focus) { setDossier(undefined); setAround(undefined); return; }
    setLoading(true);
    setError(undefined);
    setPathInfo(undefined);
    Promise.all([investigation.dossier(focus), investigation.around([focus])])
      .then(([d, a]) => {
        setDossier(d);
        setAround(a);
        cy.current?.elements().removeClass("focus path");
        addToGraph(a.nodes, a.edges);
        cy.current?.getElementById(focus).addClass("focus");
      })
      .catch((e) => setError(errorText(e)))
      .finally(() => setLoading(false));
  }, [focus, addToGraph]);

  const expand = async (kind: string, type: string) => {
    try {
      const r = await investigation.around([focus], { kinds: [kind], types: [type] });
      addToGraph(r.nodes, r.edges);
    } catch (e) { setError(errorText(e)); }
  };

  const expandAll = async () => {
    const c = cy.current;
    if (!c) return;
    const ids = c.nodes().map((n) => n.id()).slice(0, 200);
    try {
      const r = await investigation.around(ids, { expand: true });
      addToGraph(r.nodes, r.edges);
    } catch (e) { setError(errorText(e)); }
  };

  const findPath = async (target: string) => {
    if (!focus) return;
    try {
      const { path } = await investigation.path(focus, target);
      const c = cy.current;
      if (!path.length) { setPathInfo("Não há caminho visível em até 6 saltos."); return; }
      setPathInfo(path.map((p, i) => (i ? `—${p.via}→ ${p.name}` : p.name)).join(" "));
      const r = await investigation.around(path.map((p) => p.id), { expand: true });
      const ids = new Set(path.map((p) => p.id));
      addToGraph(r.nodes.filter((n) => ids.has(n.id)), r.edges.filter((e) => ids.has(e.source) && ids.has(e.target)));
      c?.elements().removeClass("path");
      path.forEach((p, i) => {
        c?.getElementById(p.id).addClass("path");
        if (i) c?.edges().filter((e) => (e.source().id() === path[i - 1].id && e.target().id() === p.id) ||
          (e.target().id() === path[i - 1].id && e.source().id() === p.id)).addClass("path");
      });
    } catch (e) { setError(errorText(e)); }
  };

  const lookup = async () => {
    try {
      const r = await investigation.lookup(scheme, value);
      open(r.canonical ?? r.entity_id);
    } catch (e) { setError(errorText(e)); }
  };

  const subjectReport = async () => {
    try {
      const rep = await governance.subject(focus);
      const blob = new Blob([JSON.stringify(rep, null, 2)], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `relatorio-titular-${focus.replace(/[^a-z0-9]+/gi, "-")}.json`;
      a.click();
      URL.revokeObjectURL(a.href);
    } catch (e) { setError(errorText(e)); }
  };

  const d = dossier;
  return (
    <Page title="Investigação" subtitle="Dossiê de um objeto, expansão de vínculos (Search Around) e caminho entre dois objetos. Dados pessoais só aparecem com finalidade registrada."
      actions={d ? (
        <>
          <Link className="btn" to={`/entity/${encodeURIComponent(d.entity.id)}`}>Ficha completa</Link>
          {d.entity.type === "pessoa" && <button className="btn" onClick={subjectReport}><Download size={15} /> Relatório do titular</button>}
          <button className="btn no-print" onClick={() => window.print()}><Printer size={15} /> Imprimir</button>
        </>
      ) : undefined}>
      <div className="grid g2 no-print">
        <EntityPicker label="Objeto" onPick={(id) => open(id)} placeholder="Empresa, órgão, contrato, pessoa pública…" />
        <div className="row wrap gap" style={{ alignItems: "flex-end" }}>
          <label style={{ flex: "1 1 200px" }}>Identificador
            <select value={scheme} onChange={(e) => setScheme(e.target.value)}>
              {Object.entries(schemes).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label style={{ flex: "1 1 160px" }}>Valor
            <input value={value} onChange={(e) => setValue(e.target.value)} onKeyDown={(e) => e.key === "Enter" && lookup()} />
          </label>
          <button className="btn" onClick={lookup} disabled={!value.trim()}><Search size={15} /> Localizar</button>
        </div>
      </div>
      <ErrorBox error={error} />
      {loading && <Loading />}
      {!focus && !loading && <p className="muted">Escolha um objeto para montar o dossiê.</p>}

      <div className="grid g-main" style={{ display: focus ? undefined : "none" }}>
        <Card title="Grafo de vínculos" extra={
          <div className="row gap-sm no-print">
            <button className="btn btn-sm" onClick={expandAll}>Expandir tudo em tela</button>
            <button className="btn btn-sm" onClick={() => { cy.current?.elements().remove(); if (around) addToGraph(around.nodes, around.edges); }}>Recomeçar</button>
          </div>
        }>
          <div ref={box} className="graph-box" aria-label="Grafo de vínculos" />
          <p className="muted small">Duplo clique num nó abre o dossiê dele. Laranja indica o caminho encontrado.</p>
          <div className="row gap no-print" style={{ alignItems: "flex-end" }}>
            <div style={{ flex: 1 }}><EntityPicker label="Caminho até" onPick={(id) => findPath(id)} /></div>
            <RouteIcon size={18} className="muted" />
          </div>
          {pathInfo && <p className="small">{pathInfo}</p>}
        </Card>
        <Card title="Vínculos por tipo">
          <div className="around-groups">
            {around?.groups.map((g) => (
              <button key={`${g.kind}|${g.direction}|${g.type}`} onClick={() => expand(g.kind, g.type)}
                title="Adicionar estes objetos ao grafo">
                <span>{g.direction === "saida" ? "→" : "←"} {g.kind.replace(/_/g, " ")} · {g.type_label}</span>
                <strong>{g.count}</strong>
              </button>
            ))}
            {around && !around.groups.length && <span className="muted">Sem vínculos visíveis.</span>}
          </div>
        </Card>
      </div>

      {d && (
        <div className="grid g-main">
          <div className="grid">
            <Card title={<>{d.entity.name} <span className="muted small">· {d.entity.type_label}</span></>}
              extra={<div className="row gap-sm">{d.entity.markings.map((m) => <Badge key={m}>{m}</Badge>)}</div>}>
              {d.entity.redacted && <ErrorBox error="Conteúdo protegido. Registre a finalidade para ver os dados pessoais." />}
              {d.entity.description && <p>{d.entity.description}</p>}
              {d.flags.length > 0 && (
                <div className="grid" style={{ gap: 6, marginBottom: 12 }}>
                  {d.flags.map((f, i) => (
                    <div key={i} className={`flag ${f.gravidade}`}>
                      <strong>{FLAG_LABEL[f.tipo] ?? f.tipo}</strong> <span className="muted small">· gravidade {f.gravidade}</span>
                      <div className="small">{f.texto}</div>
                      {f.contrato && <a className="small" href={`?id=${encodeURIComponent(f.contrato)}`} onClick={(e) => { e.preventDefault(); open(f.contrato!); }}>Ver contrato</a>}
                    </div>
                  ))}
                  <span className="muted small">Indícios para apuração, não conclusões. Confirme nas fontes antes de agir.</span>
                </div>
              )}
              <dl className="kv">
                {Object.entries(d.resolved.properties).map(([k, v]) => (
                  <div key={k} style={{ display: "contents" }}>
                    <dt className="muted">{k.replace(/_/g, " ")}</dt>
                    <dd style={{ margin: 0 }}>{show(v.value)}{v.from !== d.entity.id && <span className="muted small"> · de {v.from}</span>}</dd>
                  </div>
                ))}
              </dl>
              {d.resolved.members.length > 1 && (
                <p className="small muted">Resolvido com {d.resolved.members.length - 1} outro(s) registro(s): {d.resolved.members.filter((m) => m !== d.entity.id).join(", ")}.</p>
              )}
            </Card>
            {Object.entries(d.relations).map(([kind, items]) => (
              <Card key={kind} title={`${kind.replace(/_/g, " ")} (${items.length})`}>
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>Objeto</th><th>Tipo</th><th>Desde</th><th>Até</th><th>Fonte</th></tr></thead>
                    <tbody>
                      {items.slice(0, 50).map((r) => (
                        <tr key={r.relation_id}>
                          <td><a href={`?id=${encodeURIComponent(r.other.id)}`} onClick={(e) => { e.preventDefault(); open(r.other.id); }}>{r.other.name}</a></td>
                          <td>{r.other.type}</td><td>{r.valid_from ?? "—"}</td><td>{r.valid_to ?? "—"}</td><td className="muted">{r.source ?? "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            ))}
          </div>
          <div className="grid">
            <Card title="Contratos">
              <dl className="kv">
                <dt className="muted">Quantidade</dt><dd style={{ margin: 0 }}>{d.contracts.count}</dd>
                <dt className="muted">Valor total</dt><dd style={{ margin: 0 }}>{fmtMoney(d.contracts.total)}</dd>
              </dl>
              {d.contracts.by_counterpart.length > 0 && <>
                <h4>Principais contrapartes</h4>
                {d.contracts.by_counterpart.map((c) => (
                  <div key={c.id} className="row gap small" style={{ justifyContent: "space-between" }}>
                    <a href={`?id=${encodeURIComponent(c.id)}`} onClick={(e) => { e.preventDefault(); open(c.id); }}>{c.name}</a>
                    <span>{fmtMoney(c.total)}</span>
                  </div>
                ))}
              </>}
            </Card>
            {d.sanctions.length > 0 && (
              <Card title={`Sanções (${d.sanctions.length})`}>
                {d.sanctions.map((s, i) => (
                  <div key={i} className="flag alta small">
                    <strong>{String(s.name)}</strong>
                    <div>{show(s.categoria)} · {show(s.orgao_sancionador ?? s.orgao)} · {show(s.valid_from)} a {show(s.valid_to)}</div>
                  </div>
                ))}
              </Card>
            )}
            <Card title="Identificadores">
              {d.identifiers.map((i) => (
                <div key={`${i.scheme}${i.value}`} className="small"><span className="muted">{i.label}:</span> <code>{i.value}</code></div>
              ))}
              {!d.identifiers.length && <span className="muted">Nenhum.</span>}
            </Card>
            {d.timeline.length > 0 && (
              <Card title="Linha do tempo">
                {d.timeline.slice(-30).map((t, i) => (
                  <div key={i} className="small"><span className="muted">{t.date}</span> · {t.kind.replace(/_/g, " ")} · {t.label}</div>
                ))}
              </Card>
            )}
            {(d.events.length > 0 || d.tracks.length > 0) && (
              <Card title="Eventos e trilhas">
                {d.events.slice(0, 15).map((e) => <div key={e.id} className="small">{fmtDateTime(e.at)} · {e.title}</div>)}
                {d.tracks.map((t) => <div key={t.id} className="small"><Link to="/defesa/cop">{t.label}</Link> · visto {fmtDateTime(t.last_t)}</div>)}
              </Card>
            )}
            <Card title="Proveniência">
              {d.provenance.slice(0, 15).map((p, i) => (
                <div key={i} className="small">
                  {p.url ? <a href={p.url} target="_blank" rel="noreferrer">{p.source}</a> : p.source}
                  <span className="muted"> · coletado {fmtDateTime(p.collected_at)}{p.run_id ? ` · coleta #${p.run_id}` : ""}</span>
                </div>
              ))}
              {!d.provenance.length && <span className="muted">Sem registro de origem.</span>}
              <p className="muted small">Gerado em {fmtDateTime(d.generated_at)}.</p>
            </Card>
          </div>
        </div>
      )}
    </Page>
  );
}
