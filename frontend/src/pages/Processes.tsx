import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Check, EyeOff, FileUp, Maximize2, Minus, Pickaxe, Plus, RotateCcw, Sparkles, X } from "lucide-react";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Page, Stat } from "../components/ui";
import {
  type AnalysisParams, type CaseSelection, type CaseTimeline, type ProcessAnalysis, type ProcessEdge,
  type ProcessModel, type ProcessNode, explorer, fmtHours, processes,
} from "../lib/analysis";
import { useAsync, useCanAnalyze } from "../lib/hooks";
import { errorText, fmtDateTime } from "../lib/platform";
import "./analysis.css";

type Metric = "historico" | "atual" | "duracao" | "duracao_atual";
type Selected = { kind: "estado"; key: string } | { kind: "transicao"; de: string; para: string } | null;
type SideTab = "caminhos" | "duracoes" | "prazos";

const METRICS: [Metric, string][] = [
  ["historico", "Casos que passaram"], ["atual", "Casos parados agora"],
  ["duracao", "Tempo no estado (mediana)"], ["duracao_atual", "Tempo dos casos atuais"],
];
const STATUS_TEXT = { existente: "na definição e nos dados", minerado: "minerado: aconteceu, mas não está na definição",
  sem_dados: "na definição, sem nenhum caso" };
const COLOR = { existente: "#404040", minerado: "#c2410c", sem_dados: "#a3a3a3" };
const W = 214, H = 68, LANE = 246, LAYER = 100, PAD = 20;

export default function Processes() {
  const canEdit = useCanAnalyze();
  const models = useAsync(() => processes.list(), []);
  const [key, setKey] = useState<string>();
  const [params, setParams] = useState<AnalysisParams>({ modo: "definicao", percentual: 100, incluir_desvios: false });
  const [metric, setMetric] = useState<Metric>("historico");
  const [selected, setSelected] = useState<Selected>(null);
  const [selection, setSelection] = useState<CaseSelection>({});
  const [tab, setTab] = useState<SideTab>("caminhos");
  const [msg, setMsg] = useState<string>();
  const [busy, setBusy] = useState(false);
  const current = models.data?.find((m) => m.key === key) ?? models.data?.[0];
  useEffect(() => { if (!key && models.data?.length) setKey(models.data[0].key); }, [key, models.data]);
  const analysis = useAsync(async () => current ? processes.analyze(current.key, params) : undefined,
    [current?.key, current?.estados.length, current?.transicoes.length, current?.excluidos.join(","), current?.eventos, JSON.stringify(params)]);

  const run = async (fn: () => Promise<unknown>, done?: string) => {
    setBusy(true); setMsg(undefined);
    try { await fn(); if (done) setMsg(done); } catch (e) { setMsg(errorText(e)); } finally { setBusy(false); }
  };
  const loadDemo = () => run(async () => {
    const r = await processes.demo();
    await models.reload();
    setKey(r.processo.key);
  }, "Cenário de contratações carregado. Os dados são simulados.");
  const pick = (s: Selected) => {
    setSelected(s);
    if (!s) return setSelection({});
    setSelection(s.kind === "estado" ? { estado: s.key, modo: metric === "atual" || metric === "duracao_atual" ? "atual" : "historico" }
      : { transicao: [s.de, s.para], modo: "qualquer" });
  };

  const hasDemo = models.data?.some((m) => m.key === "contratacoes_14133");
  return (
    <Page title="Mineração de processos"
      subtitle="Compare o processo como foi desenhado com o que de fato aconteceu: por onde os casos passam, onde param, quanto tempo levam e quem sai do caminho previsto. As mudanças de estado feitas na ontologia entram no registro sozinhas."
      actions={<>
        {canEdit && !hasDemo && <Button small onClick={loadDemo} disabled={busy}><Sparkles size={14} /> Carregar contratações (Lei 14.133)</Button>}
        {canEdit && hasDemo && current?.key === "contratacoes_14133" &&
          <Button small variant="ghost" disabled={busy} onClick={() => run(async () => { await processes.resetDemo(); setKey(undefined); await models.reload(); }, "Cenário removido.")}><RotateCcw size={14} /> Remover cenário</Button>}
        {canEdit && <NewFromCsv onCreated={async (k) => { await models.reload(); setKey(k); setParams({ ...params, modo: "mineracao" }); }} />}
      </>}>
      {msg && <div className="notice" role="status">{msg} <button className="icon-button" aria-label="Fechar aviso" onClick={() => setMsg(undefined)}><X size={13} /></button></div>}
      {models.loading && !models.data ? <Loading /> : models.error ? <ErrorBox error={models.error} /> : !current ? (
        <Empty>Nenhum processo ainda. Carregue o cenário de contratações ou crie um processo a partir de um registro em CSV (colunas processo, estado e data_hora).</Empty>
      ) : (
        <>
          <div className="process-toolbar">
            <label className="field small">Processo
              <select value={current.key} onChange={(e) => { setKey(e.target.value); pick(null); }}>
                {models.data!.map((m) => <option key={m.key} value={m.key}>{m.nome}</option>)}
              </select>
            </label>
            <div className="segmented" role="radiogroup" aria-label="Modo">
              {(["definicao", "mineracao"] as const).map((m) => (
                <button key={m} role="radio" aria-checked={params.modo === m} className={params.modo === m ? "on" : ""}
                  onClick={() => { setParams({ ...params, modo: m }); pick(null); }}>
                  {m === "definicao" ? "Definição" : <><Pickaxe size={13} /> Mineração</>}
                </button>
              ))}
            </div>
            <label className="field small">Mostrar nos estados
              <select value={metric} onChange={(e) => setMetric(e.target.value as Metric)}>
                {METRICS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
            </label>
            {params.modo === "mineracao" ? (
              <label className="field small">Transições mineradas: {params.percentual}% mais frequentes
                <input type="range" min={10} max={100} step={5} value={params.percentual}
                  onChange={(e) => setParams({ ...params, percentual: Number(e.target.value) })} />
              </label>
            ) : (
              <label className="inline check-field"><input type="checkbox" checked={params.incluir_desvios}
                onChange={(e) => setParams({ ...params, incluir_desvios: e.target.checked })} /> Incluir casos fora da definição</label>
            )}
            {canEdit && <ImportCsv model={current} onDone={(t) => { setMsg(t); models.reload(); }} />}
          </div>
          {current.simulado && <p className="muted small">Dados simulados para demonstração. Prazos internos de referência, não prazos legais.</p>}
          {analysis.error ? <ErrorBox error={analysis.error} /> : !analysis.data ? <Loading /> : (
            <>
              <Summary a={analysis.data} />
              <div className="process-layout">
                <div className="stack">
                <Card title={params.modo === "mineracao" ? "Grafo minerado" : "Processo definido"} pad={false}
                  extra={<Legend mining={params.modo === "mineracao"} hidden={analysis.data.resumo.transicoes_mineradas_ocultas} />}>
                  <Graph a={analysis.data} metric={metric} selected={selected} onSelect={pick} />
                  {params.modo === "mineracao" && canEdit && <MiningActions a={analysis.data} model={current} busy={busy}
                    onRun={(fn, done) => run(async () => { await fn(); await models.reload(); }, done)} />}
                </Card>
                <Insights a={analysis.data} setSelection={setSelection} tab={tab} setTab={setTab} />
                </div>
                <Side a={analysis.data} model={current} params={params} selected={selected} selection={selection}
                  setSelection={setSelection} canEdit={canEdit} busy={busy}
                  onRun={(fn, done) => run(async () => { await fn(); await models.reload(); }, done)} onMsg={setMsg} />
              </div>
            </>
          )}
        </>
      )}
    </Page>
  );
}

function Summary({ a }: { a: ProcessAnalysis }) {
  const r = a.resumo;
  return (
    <div className="grid g4 process-stats">
      <Stat label="Casos analisados" value={r.casos.toLocaleString("pt-BR")}
        hint={r.casos !== r.casos_no_registro ? `de ${r.casos_no_registro} no registro` : `${r.eventos.toLocaleString("pt-BR")} mudanças de estado`} />
      <Stat label="Concluídos / em andamento" value={`${r.concluidos} / ${r.abertos}`}
        hint={r.ciclo_mediano_dias !== null ? `ciclo mediano de ${r.ciclo_mediano_dias.toLocaleString("pt-BR")} dias` : "nenhum concluído"} />
      <Stat label="Fora da definição" value={r.desvios} accent={r.desvios ? "#c2410c" : undefined}
        hint={r.desvios_incluidos ? "incluídos na análise" : "fora da análise; use a mineração para vê-los"} />
      <Stat label="Prazo estourado agora" value={r.sla_violados_agora} accent={r.sla_violados_agora ? "#aa342b" : undefined}
        hint={r.protegidos || r.ocultos_por_marcacao ? `${r.ocultos_por_marcacao + r.protegidos} caso(s) fora por marcação` : "casos parados além do prazo do estado"} />
    </div>
  );
}

function Legend({ mining, hidden }: { mining: boolean; hidden: number }) {
  return (
    <span className="row gap wrap small muted">
      <span className="row gap-sm"><span className="legend-box" style={{ borderColor: COLOR.existente }} /> existente</span>
      {mining && <span className="row gap-sm"><span className="legend-box" style={{ borderColor: COLOR.minerado, background: "#fff3e6" }} /> minerado</span>}
      <span className="row gap-sm"><span className="legend-box dashed" /> sem dados</span>
      {mining && hidden > 0 && <span>{hidden} transição(ões) rara(s) oculta(s)</span>}
    </span>
  );
}

// --------------------------------------------------------------------------- grafo
function nodeMetric(n: ProcessNode, metric: Metric): [string, string] {
  switch (metric) {
    case "historico": return [`${n.casos.toLocaleString("pt-BR")} casos`, n.visitas !== n.casos ? `${n.visitas} passagens` : ""];
    case "atual": return [`${n.atuais.toLocaleString("pt-BR")} agora`, n.final ? "estado final" : ""];
    case "duracao": return [n.duracao ? fmtHours(n.duracao.mediana) : "—", n.duracao ? `p90 ${fmtHours(n.duracao.p90)}` : ""];
    case "duracao_atual": return [n.duracao_atual ? fmtHours(n.duracao_atual.mediana) : "—", n.duracao_atual ? `máx. ${fmtHours(n.duracao_atual.max)}` : ""];
  }
}

function Graph({ a, metric, selected, onSelect }: { a: ProcessAnalysis; metric: Metric; selected: Selected; onSelect: (s: Selected) => void }) {
  // De cima para baixo: cada camada é a distância a partir do início; as faixas separam caminhos paralelos.
  // Voltas (transições para uma camada anterior): dentro da primeira faixa, pela margem esquerda; de uma faixa
  // para a anterior, pelo corredor entre elas; nos demais casos, pela margem direita.
  const lane = Object.fromEntries(a.estados.map((n) => [n.key, n.linha]));
  const layer = Object.fromEntries(a.estados.map((n) => [n.key, n.coluna]));
  const backs = a.transicoes.filter((e) => e.de in lane && e.para in lane && layer[e.para] < layer[e.de]);
  const route = (e: ProcessEdge) => lane[e.de] === 0 && lane[e.para] === 0 ? "esquerda"
    : lane[e.de] === lane[e.para] + 1 ? "corredor" : "direita";
  const leftBacks = backs.filter((e) => route(e) === "esquerda");
  const back = backs.filter((e) => route(e) === "direita");
  const LEFT = PAD + (leftBacks.length ? 26 + leftBacks.length * 16 : 0);
  const pos = useMemo(() => Object.fromEntries(a.estados.map((n) => [n.key, { x: LEFT + n.linha * LANE, y: PAD + n.coluna * LAYER }])), [a, LEFT]);
  const maxLayer = Math.max(0, ...a.estados.map((n) => n.coluna));
  const maxLane = Math.max(0, ...a.estados.map((n) => n.linha));
  const maxN = Math.max(1, ...a.transicoes.map((e) => e.n));
  const right = LEFT + maxLane * LANE + W;
  const width = right + 36 + back.length * 18 + 30;
  const height = PAD * 2 + maxLayer * LAYER + H;
  const isSel = (e: ProcessEdge) => selected?.kind === "transicao" && selected.de === e.de && selected.para === e.para;
  const box = useRef<HTMLDivElement>(null);
  const [avail, setAvail] = useState(800);
  const [zoom, setZoom] = useState<number | "fit">("fit");
  useEffect(() => {
    if (!box.current) return;
    const ro = new ResizeObserver(([entry]) => setAvail(entry.contentRect.width));
    ro.observe(box.current);
    return () => ro.disconnect();
  }, []);
  const fit = Math.min(1, Math.max(0.6, (avail - 4) / width));
  const scale = zoom === "fit" ? fit : zoom;
  return (
    <div>
      <div className="zoom-controls" role="group" aria-label="Zoom do grafo">
        <button className="icon-button" aria-label="Diminuir" onClick={() => setZoom(Math.max(0.4, +(scale - 0.1).toFixed(2)))}><Minus size={14} /></button>
        <span className="small muted">{Math.round(scale * 100)}%</span>
        <button className="icon-button" aria-label="Aumentar" onClick={() => setZoom(Math.min(1.6, +(scale + 0.1).toFixed(2)))}><Plus size={14} /></button>
        <button className="icon-button" aria-label="Ajustar à largura" onClick={() => setZoom("fit")}><Maximize2 size={14} /></button>
      </div>
      <div className="graph-scroll" ref={box}>
        <svg width={width * scale} height={height * scale} viewBox={`0 0 ${width} ${height}`} className="process-graph" role="img"
          aria-label={`Grafo do processo com ${a.estados.length} estados e ${a.transicoes.length} transições`}>
          <defs>
            {Object.entries(COLOR).map(([k, c]) => (
              <marker key={k} id={`arrow-${k}`} viewBox="0 0 10 10" refX="9" refY="5" markerUnits="userSpaceOnUse" markerWidth="11" markerHeight="11" orient="auto-start-reverse">
                <path d="M0,0 L10,5 L0,10 z" fill={c} />
              </marker>
            ))}
            <marker id="arrow-sel" viewBox="0 0 10 10" refX="9" refY="5" markerUnits="userSpaceOnUse" markerWidth="11" markerHeight="11" orient="auto-start-reverse">
              <path d="M0,0 L10,5 L0,10 z" fill="#1d4ed8" />
            </marker>
          </defs>
          {a.transicoes.map((e) => {
            const p1 = pos[e.de], p2 = pos[e.para];
            if (!p1 || !p2) return null;
            let d: string, lx: number, ly: number, anchor: "start" | "end" | "middle" = "start";
            if (p2.y === p1.y) {
              const toRight = p2.x > p1.x, y = p1.y + H / 2 + (toRight ? -8 : 8);
              const x1 = toRight ? p1.x + W : p1.x, x2 = toRight ? p2.x - 2 : p2.x + W + 2;
              d = `M${x1},${y} L${x2},${y}`;
              lx = (x1 + x2) / 2; ly = y - 5; anchor = "middle";
            } else if (p2.y > p1.y) {
              const x1 = p1.x + W / 2, y1 = p1.y + H, x2 = p2.x + W / 2, y2 = p2.y - 2;
              const mid = (y1 + y2) / 2;
              d = `M${x1},${y1} C${x1},${mid} ${x2},${mid} ${x2},${y2}`;
              lx = (x1 + x2) / 2 + 7; ly = mid + 4;
            } else if (route(e) === "esquerda") {
              const k = leftBacks.indexOf(e);
              const x1 = p1.x, y1 = p1.y + H / 2 + 6, x2 = p2.x - 2, y2 = p2.y + H / 2 - 6;
              const cx = LEFT - 26 - k * 16;
              d = `M${x1},${y1} C${cx},${y1} ${cx},${y2} ${x2},${y2}`;
              lx = cx + 20; ly = (y1 + y2) / 2 + 4;
            } else if (route(e) === "corredor") {
              const x1 = p1.x, y1 = p1.y + H / 2 + 6, x2 = p2.x + W + 2, y2 = p2.y + H / 2 - 6;
              const gx = (p2.x + W + p1.x) / 2;
              d = `M${x1},${y1} C${gx},${y1} ${gx},${y2} ${x2},${y2}`;
              lx = gx + 3; ly = (y1 + y2) / 2 + 4;
            } else {
              const k = back.indexOf(e);
              const x1 = p1.x + W, y1 = p1.y + H / 2 + 6, x2 = p2.x + W + 2, y2 = p2.y + H / 2 - 6;
              const cx = right + 30 + k * 18;
              d = `M${x1},${y1} C${cx},${y1} ${cx},${y2} ${x2},${y2}`;
              lx = cx - 22; ly = (y1 + y2) / 2 + 4; anchor = "end";
            }
            const sel = isSel(e);
            const width = e.n ? 1.4 + 5 * Math.log1p(e.n) / Math.log1p(maxN) : 1.2;
            const stroke = sel ? "#1d4ed8" : COLOR[e.status];
            const label = metric === "duracao" || metric === "duracao_atual" ? (e.mediana_horas !== null ? fmtHours(e.mediana_horas) : "") : e.n ? String(e.n) : "";
            return (
              <g key={`${e.de}>${e.para}`} className="edge" onClick={() => onSelect(sel ? null : { kind: "transicao", de: e.de, para: e.para })}>
                <path d={d} fill="none" stroke="transparent" strokeWidth={14} />
                <path d={d} fill="none" stroke={stroke} strokeWidth={width} strokeDasharray={e.status === "sem_dados" ? "5 4" : undefined}
                  markerEnd={`url(#${sel ? "arrow-sel" : `arrow-${e.status}`})`} opacity={sel ? 1 : 0.85} />
                {label && <text x={lx} y={ly} className="edge-label" textAnchor={anchor}>{label}</text>}
                <title>{`${e.de} → ${e.para}: ${e.n} vezes${e.mediana_horas !== null ? `, mediana ${fmtHours(e.mediana_horas)}` : ""} (${STATUS_TEXT[e.status]})`}</title>
              </g>
            );
          })}
          {a.estados.map((n) => {
            const p = pos[n.key];
            const sel = selected?.kind === "estado" && selected.key === n.key;
            const [m1, m2] = nodeMetric(n, metric);
            const late = n.sla_violados_agora;
            return (
              <g key={n.key} className="node" transform={`translate(${p.x},${p.y})`} tabIndex={0} role="button"
                aria-label={`${n.label}: ${m1}`} aria-pressed={sel} onClick={() => onSelect(sel ? null : { kind: "estado", key: n.key })}
                onKeyDown={(ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); onSelect(sel ? null : { kind: "estado", key: n.key }); } }}>
                <rect width={W} height={H} rx={4} fill={n.status === "minerado" ? "#fff3e6" : "white"}
                  stroke={sel ? "#1d4ed8" : COLOR[n.status]} strokeWidth={sel ? 2.5 : n.final || n.inicial ? 1.8 : 1.2}
                  strokeDasharray={n.status === "sem_dados" ? "5 4" : undefined} />
                {n.final && <rect x={3} y={3} width={W - 6} height={H - 6} rx={3} fill="none" stroke={COLOR[n.status]} strokeWidth={0.8} />}
                <text x={10} y={19} className="node-title">{n.label.length > 31 ? `${n.label.slice(0, 30)}…` : n.label}</text>
                <text x={10} y={41} className="node-metric">{m1}</text>
                <text x={10} y={59} className="node-sub">{m2}</text>
                {late > 0 && <text x={W - 10} y={59} textAnchor="end" className="node-late">{late} além do prazo</text>}
                <title>{`${n.label} (${STATUS_TEXT[n.status]})`}</title>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

function MiningActions({ a, model, busy, onRun }: {
  a: ProcessAnalysis; model: ProcessModel; busy: boolean; onRun: (fn: () => Promise<unknown>, done?: string) => void;
}) {
  const states = a.estados.filter((n) => n.status === "minerado").map((n) => n.key);
  const trans = a.transicoes.filter((e) => e.status === "minerado").map((e) => [e.de, e.para] as [string, string]);
  const excluded = a.excluidos;
  if (!states.length && !trans.length && !excluded.length) return null;
  return (
    <div className="mining-actions row gap wrap">
      {(states.length > 0 || trans.length > 0) && (
        <Button small disabled={busy} onClick={() => onRun(() => processes.accept(model.key, states, trans),
          `${states.length} estado(s) e ${trans.length} transição(ões) incorporados à definição.`)}>
          <Check size={14} /> Incorporar à definição tudo que está minerado ({states.length + trans.length})
        </Button>
      )}
      {excluded.length > 0 && (
        <Button small variant="ghost" disabled={busy} onClick={() => onRun(() => processes.exclude(model.key, excluded, false), "Elementos excluídos voltaram à análise.")}>
          Voltar {excluded.length} elemento(s) excluído(s)
        </Button>
      )}
    </div>
  );
}

// --------------------------------------------------------------------------- painel lateral
function Side({ a, model, params, selected, selection, setSelection, canEdit, busy, onRun, onMsg }: {
  a: ProcessAnalysis; model: ProcessModel; params: AnalysisParams; selected: Selected; selection: CaseSelection;
  setSelection: (s: CaseSelection) => void; canEdit: boolean; busy: boolean;
  onRun: (fn: () => Promise<unknown>, done?: string) => void; onMsg: (m: string) => void;
}) {
  const node = selected?.kind === "estado" ? a.estados.find((n) => n.key === selected.key) : undefined;
  const edge = selected?.kind === "transicao" ? a.transicoes.find((e) => e.de === selected.de && e.para === selected.para) : undefined;
  const labelOf = (k: string) => a.estados.find((n) => n.key === k)?.label ?? k;
  return (
    <div className="stack process-side">
      {(node || edge) && (
        <Card title={node ? node.label : `${labelOf(edge!.de)} → ${labelOf(edge!.para)}`}
          extra={<Badge color={COLOR[(node ?? edge)!.status]}>{(node ?? edge)!.status.replace("_", " ")}</Badge>}>
          {node && (
            <dl className="kv">
              <dt>Casos que passaram</dt><dd>{node.casos} ({node.visitas} passagens)</dd>
              <dt>Parados agora</dt><dd>{node.atuais}</dd>
              <dt>Tempo no estado</dt><dd>{node.duracao ? `mediana ${fmtHours(node.duracao.mediana)}, p90 ${fmtHours(node.duracao.p90)}` : "—"}</dd>
              <dt>Prazo</dt><dd>{node.sla_horas ? `${fmtHours(node.sla_horas)}: ${node.sla_violados_hist} passagem(ns) além do prazo, ${node.sla_violados_agora} agora` : "sem prazo definido"}</dd>
            </dl>
          )}
          {edge && (
            <dl className="kv">
              <dt>Vezes</dt><dd>{edge.n} em {edge.casos} casos</dd>
              <dt>Última transição</dt><dd>{edge.ultima} casos estão logo depois dela</dd>
              <dt>Tempo até a transição</dt><dd>{edge.mediana_horas !== null ? `mediana ${fmtHours(edge.mediana_horas)}` : "—"}</dd>
            </dl>
          )}
          {canEdit && params.modo === "mineracao" && (
            <div className="row gap wrap" style={{ marginTop: 10 }}>
              {(node ?? edge)!.status === "minerado" && (
                <Button small disabled={busy} onClick={() => onRun(() => node ? processes.accept(model.key, [node.key], [])
                  : processes.accept(model.key, [edge!.de, edge!.para].filter((k) => !model.estados.some((s) => s.key === k)), [[edge!.de, edge!.para]]),
                "Incorporado à definição.")}><Plus size={14} /> Incorporar à definição</Button>
              )}
              <Button small variant="ghost" disabled={busy} onClick={() => onRun(() => processes.exclude(model.key, [node ? `s:${node.key}` : `t:${edge!.de}>${edge!.para}`]),
                "Excluído da análise. Use \"Voltar\" para trazer de volta.")}><EyeOff size={14} /> Excluir da análise</Button>
            </div>
          )}
        </Card>
      )}
      <Cases model={model} params={params} selection={selection} setSelection={setSelection} labelOf={labelOf} canEdit={canEdit} onMsg={onMsg} />
    </div>
  );
}

function Insights({ a, setSelection, tab, setTab }: {
  a: ProcessAnalysis; setSelection: (s: CaseSelection) => void; tab: SideTab; setTab: (t: SideTab) => void;
}) {
  const labelOf = (k: string) => a.estados.find((n) => n.key === k)?.label ?? k;
  return (
    <div className="stack">
      <div className="tabs" role="tablist">
        {([["caminhos", "Caminhos"], ["duracoes", "Durações"], ["prazos", `Prazos (${a.alertas_sla.length})`]] as [SideTab, string][]).map(([k, l]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={`tab ${tab === k ? "active" : ""}`} onClick={() => setTab(k)}>{l}</button>
        ))}
      </div>
      {tab === "caminhos" && (
        <div className="list">
          {a.caminhos.map((c, i) => (
            <button key={i} className="path-row" onClick={() => setSelection({ caminho: c.estados })}>
              <span className="row spread small"><strong>{c.n} casos · {c.pct.toLocaleString("pt-BR")}%</strong>
                <span className="row gap-sm">{!c.conforme && <Badge color="#c2410c">fora da definição</Badge>}<span className="muted">{c.concluido ? `${c.mediana_dias.toLocaleString("pt-BR")} d` : "em andamento"}</span></span></span>
              <span className="bar"><span style={{ width: `${c.pct}%`, background: c.conforme ? "#404040" : "#c2410c" }} /></span>
              <span className="muted small path-steps">{c.estados.map(labelOf).join(" → ")}</span>
            </button>
          ))}
        </div>
      )}
      {tab === "duracoes" && <Durations a={a} onPick={(lo, hi) => setSelection({ duracao: [lo, hi] })} />}
      {tab === "prazos" && (a.alertas_sla.length ? (
        <div className="list">
          {a.alertas_sla.map((al) => (
            <button key={al.caso} className="list-item link-row" onClick={() => setSelection({ estado: al.estado, modo: "atual", sla: true })}>
              <span className="ellipsis">{al.caso}<span className="muted small"> · {labelOf(al.estado)}</span></span>
              <span className="late-text">{fmtHours(al.horas)} de {fmtHours(al.sla_horas)}</span>
            </button>
          ))}
        </div>
      ) : <Empty>Nenhum caso parado além do prazo.</Empty>)}
    </div>
  );
}

function Durations({ a, onPick }: { a: ProcessAnalysis; onPick: (lo: number, hi: number) => void }) {
  const f = a.duracoes.faixas;
  if (!f.length) return <Empty>Sem casos.</Empty>;
  const max = Math.max(1, ...f.map((x) => x.concluidos + x.abertos));
  return (
    <Card title="Duração dos casos (dias)">
      <div className="histogram tall" role="list">
        {f.map((x, i) => (
          <button key={i} role="listitem" className="hist-col stacked" title={`${x.inicio} a ${x.fim} dias: ${x.concluidos} concluídos, ${x.abertos} em andamento`}
            onClick={() => onPick(x.inicio, x.fim)}>
            <span style={{ height: `${(100 * x.abertos) / max}%`, background: "#a3a3a3" }} />
            <span style={{ height: `${(100 * x.concluidos) / max}%`, background: "#404040" }} />
          </button>
        ))}
      </div>
      <div className="row spread muted small"><span>0</span><span>escuro: concluídos · claro: em andamento</span><span>{f[f.length - 1].fim} d</span></div>
    </Card>
  );
}

function describeSelection(s: CaseSelection, labelOf: (k: string) => string): string {
  if (s.sla) return `parados além do prazo${s.estado ? ` em ${labelOf(s.estado)}` : ""}`;
  if (s.estado) return s.modo === "atual" ? `parados agora em ${labelOf(s.estado)}` : `que passaram por ${labelOf(s.estado)}`;
  if (s.transicao) return `${s.modo === "ultima" ? "cuja última transição foi" : "que fizeram"} ${labelOf(s.transicao[0])} → ${labelOf(s.transicao[1])}`;
  if (s.caminho) return "que seguiram este caminho";
  if (s.duracao) return `com duração de ${s.duracao[0]} a ${s.duracao[1]} dias`;
  return "todos";
}

function Cases({ model, params, selection, setSelection, labelOf, canEdit, onMsg }: {
  model: ProcessModel; params: AnalysisParams; selection: CaseSelection; setSelection: (s: CaseSelection) => void;
  labelOf: (k: string) => string; canEdit: boolean; onMsg: (m: string) => void;
}) {
  const navigate = useNavigate();
  const [open, setOpen] = useState<string>();
  const list = useAsync(() => processes.cases(model.key, { ...params, selecao: selection, limite: 200 }),
    [model.key, model.eventos, JSON.stringify(params), JSON.stringify(selection)]);
  const toExplorer = async () => {
    if (!list.data?.tipo || !list.data.ids_objetos.length) return;
    try {
      const nome = `${model.nome}: casos ${describeSelection(selection, labelOf)}`.slice(0, 150);
      const s = await explorer.save({ tipo_salvo: "lista", nome, tipo: list.data.tipo, ids: list.data.ids_objetos });
      const v = btoa(unescape(encodeURIComponent(JSON.stringify({ filtros: [{ op: "lista", id: s.id, rotulo: `Na lista ${nome}` }], graficos: null, comparacao: null }))));
      navigate(`/nucleo/explorador?tipo=${encodeURIComponent(list.data.tipo)}&v=${v}`);
    } catch (e) { onMsg(errorText(e)); }
  };
  return (
    <Card title={<span>Casos <span className="muted small">{describeSelection(selection, labelOf)}</span></span>}
      extra={<span className="row gap-sm">
        {selection.estado && !selection.sla && (
          <select aria-label="Quais casos" value={selection.modo ?? "historico"} onChange={(e) => setSelection({ ...selection, modo: e.target.value as "atual" | "historico" })}>
            <option value="historico">passaram</option><option value="atual">estão agora</option>
          </select>
        )}
        {selection.transicao && (
          <select aria-label="Quais casos" value={selection.modo ?? "qualquer"} onChange={(e) => setSelection({ ...selection, modo: e.target.value as "qualquer" | "ultima" })}>
            <option value="qualquer">em qualquer momento</option><option value="ultima">como última transição</option>
          </select>
        )}
        {Object.keys(selection).length > 0 && <Button small variant="ghost" onClick={() => setSelection({})}>Todos</Button>}
      </span>}>
      {list.loading && !list.data ? <Loading /> : list.error ? <ErrorBox error={list.error} /> : (
        <>
          <div className="row spread small" style={{ marginBottom: 8 }}>
            <span className="muted">{list.data!.total} caso(s){list.data!.total > list.data!.casos.length ? `, mostrando ${list.data!.casos.length}` : ""}</span>
            {canEdit && list.data!.objetos > 0 && <Button small onClick={toExplorer}>Abrir {list.data!.objetos} no Explorador</Button>}
          </div>
          <div className="case-list">
            {list.data!.casos.map((c) => (
              <div key={c.caso}>
                <button className={`case-line ${open === c.caso ? "open" : ""}`} aria-expanded={open === c.caso} onClick={() => setOpen(open === c.caso ? undefined : c.caso)}>
                  <span className="ellipsis"><strong>{c.nome}</strong></span>
                  <span className="row gap-sm wrap small">
                    <span className="muted">{c.concluido ? `${c.estado_rotulo} em ${c.ciclo_dias.toLocaleString("pt-BR")} dias` : c.estado_rotulo}</span>
                    {c.horas_no_estado !== null && <span className={c.sla_violado ? "late-text" : "muted"}>· há {fmtHours(c.horas_no_estado)}{c.sla_violado ? ", além do prazo" : ""}</span>}
                    {!c.conforme && <Badge color="#c2410c">desvio</Badge>}
                  </span>
                </button>
                {open === c.caso && <Timeline model={model} caso={c.caso} objeto={c.objeto} />}
              </div>
            ))}
            {!list.data!.casos.length && <Empty>Nenhum caso nesta seleção.</Empty>}
          </div>
        </>
      )}
    </Card>
  );
}

function Timeline({ model, caso, objeto }: { model: ProcessModel; caso: string; objeto: boolean }) {
  const navigate = useNavigate();
  const t = useAsync<CaseTimeline>(() => processes.timeline(model.key, caso), [model.key, caso, model.eventos]);
  if (t.loading && !t.data) return <Loading />;
  if (t.error) return <ErrorBox error={t.error} />;
  return (
    <div className="timeline">
      {objeto && <Button small variant="ghost" onClick={() => navigate(`/entity/${encodeURIComponent(caso)}`)}>Abrir o objeto</Button>}
      <ol>
        {t.data!.eventos.map((e, i) => (
          <li key={i} className={e.definido ? "" : "off-definition"}>
            <span className="row spread small">
              <strong>{e.rotulo}</strong>
              <span className={e.sla_violado ? "late-text" : "muted"}>{e.em_andamento ? `há ${fmtHours(e.horas)}` : fmtHours(e.horas)}{e.sla_horas ? ` · prazo ${fmtHours(e.sla_horas)}` : ""}</span>
            </span>
            <span className="muted small">{fmtDateTime(e.em)}{e.ator ? ` · ${e.ator}` : ""}{e.acao ? ` · ação ${e.acao}` : ""} · {e.origem}{e.definido ? "" : " · fora da definição"}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

// --------------------------------------------------------------------------- importação
function readFile(file: File): Promise<string> {
  return file.text();
}

function ImportCsv({ model, onDone }: { model: ProcessModel; onDone: (msg: string) => void }) {
  return (
    <label className="btn btn-sm file-button">
      <FileUp size={14} /> Importar registro (CSV)
      <input type="file" accept=".csv,text/csv" hidden onChange={async (e) => {
        const f = e.target.files?.[0];
        e.target.value = "";
        if (!f) return;
        try {
          const r = await processes.importCsv(model.key, await readFile(f));
          onDone(`${r.importados} mudança(s) de estado importada(s) em ${r.casos} caso(s); ${r.ignorados} linha(s) ignorada(s).${r.erros.length ? ` Primeiro erro na linha ${r.erros[0].linha}: ${r.erros[0].erro}` : ""}`);
        } catch (err) { onDone(errorText(err)); }
      }} />
    </label>
  );
}

function NewFromCsv({ onCreated }: { onCreated: (key: string) => void }) {
  const [open, setOpen] = useState(false);
  const [nome, setNome] = useState("");
  const [file, setFile] = useState<File>();
  const [error, setError] = useState<string>();
  if (!open) return <Button small onClick={() => setOpen(true)}><Plus size={14} /> Novo processo a partir de CSV</Button>;
  const key = nome.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").replace(/^(\d)/, "p_$1").slice(0, 60);
  return (
    <form className="save-form row gap-sm wrap" onSubmit={async (e) => {
      e.preventDefault();
      if (!file || key.length < 2) return setError("Dê um nome e escolha o arquivo.");
      try {
        await processes.create({ key, nome });
        await processes.importCsv(key, await readFile(file));
        setOpen(false);
        onCreated(key);
      } catch (err) { setError(errorText(err)); }
    }}>
      <input aria-label="Nome do processo" placeholder="Nome do processo" value={nome} onChange={(e) => setNome(e.target.value)} />
      <input aria-label="Arquivo CSV" type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files?.[0])} />
      <Button small type="submit" variant="primary">Criar e minerar</Button>
      <Button small variant="ghost" onClick={() => setOpen(false)}>Cancelar</Button>
      {error && <span className="late-text small">{error}</span>}
    </form>
  );
}
