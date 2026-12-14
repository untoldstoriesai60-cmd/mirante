import { type ReactNode, useEffect, useState } from "react";
import { Crosshair, ExternalLink, RefreshCw, Satellite as SatIcon } from "lucide-react";
import { LOCAL_MAPS } from "../lib/auth";
import {
  type Area, type ObsPlan, type ObsQuestion, type ObsRequest, type Opportunity, type Scene, type SensorKind,
  EVENT_LABEL, OBS_STATUS, SENSOR_LABEL, cop, fmtTime, sceneTime,
} from "../lib/cop";
import { Header, Kv, Marks } from "./CopBits";
import { ObservationStudio } from "./ObservationStudio";
import type { CopCtx } from "./CopPanels";

const QUESTIONS: Record<ObsQuestion, string> = {
  desmatamento: "Desmatamento ou degradação florestal",
  fogo: "Focos de calor e queimadas",
  alagamento: "Áreas alagadas e cheias",
  embarcacoes: "Embarcações, inclusive sem AIS",
  mudanca: "Mudança geral (obras, mineração, estradas)",
};
const HOURS = [24, 48, 72, 120, 240];
const FLOW: Record<ObsRequest["status"], { to: ObsRequest["status"]; label: string }[]> = {
  planejado: [{ to: "atendido", label: "Marcar atendido" }, { to: "cancelado", label: "Cancelar" }],
  atendido: [{ to: "encerrado", label: "Encerrar" }, { to: "planejado", label: "Reabrir" }],
  encerrado: [{ to: "planejado", label: "Reabrir" }],
  cancelado: [{ to: "planejado", label: "Reabrir" }],
};
const msg = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** Leva a linha do tempo ao melhor momento da passagem e enquadra a área, com a camada de satélites ligada. */
function lookAt(ctx: CopCtx, plan: ObsPlan, o: Opportunity) {
  if (!ctx.layers.satelites) ctx.toggleLayer("satelites");
  if (!ctx.layers.coberturas) ctx.toggleLayer("coberturas");
  ctx.seek(Date.parse(o.melhor_momento));
  ctx.flyTo(plan.area.lon, plan.area.lat, 3_500_000);
  ctx.setNotice(`${o.satelite} sobre ${plan.area.name} em ${fmtTime(o.melhor_momento)}. Volte ao vivo com L.`);
}

// --------------------------------------------------------------------------- planejar a partir de uma área
export function ObservationPlanner({ ctx, area }: { ctx: CopCtx; area: Area }) {
  const [question, setQuestion] = useState<ObsQuestion>("desmatamento");
  const [hours, setHours] = useState(72);
  const [plan, setPlan] = useState<ObsPlan>();
  const [scenes, setScenes] = useState<Awaited<ReturnType<typeof cop.scenes>>>();
  const [busy, setBusy] = useState<string>();
  const [error, setError] = useState<string>();
  const [compare, setCompare] = useState(false);
  const [mappedKey, setMappedKey] = useState("");
  const [priority, setPriority] = useState("rotina");
  const [cloud, setCloud] = useState(60);
  const [coverage, setCoverage] = useState(90);
  const [until, setUntil] = useState("");
  const [note, setNote] = useState("");

  const run = async (what: string, fn: () => Promise<void>) => {
    setBusy(what); setError(undefined);
    try { await fn(); } catch (e) { setError(msg(e)); } finally { setBusy(undefined); }
  };

  return (
    <>
      <h4><SatIcon size={13} /> Planejar observação</h4>
      <span className="muted small">
        Planeje passagens estimadas ou consulte imagens já publicadas. A consulta ao catálogo envia o polígono da área ao serviço STAC configurado.
      </span>
      <label className="small">Pergunta
        <select aria-label="Pergunta" disabled={!!busy} value={question} onChange={(e) => { setQuestion(e.target.value as ObsQuestion); setPlan(undefined); setScenes(undefined); }}>
          {Object.entries(QUESTIONS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </label>
      <div className="cop-limits">
        <label>Cobertura mínima <b>{coverage}%</b>
          <input type="range" min={0} max={100} disabled={!!busy} value={coverage}
            onChange={(e) => { setCoverage(Number(e.target.value)); setScenes(undefined); }} />
        </label>
        <label>Nuvens até <b>{cloud}%</b>
          <input type="range" min={0} max={100} disabled={!!busy} value={cloud}
            onChange={(e) => { setCloud(Number(e.target.value)); setScenes(undefined); }} />
        </label>
      </div>
      <div className="cop-row">
        <select value={hours} disabled={!!busy} onChange={(e) => { setHours(Number(e.target.value)); setPlan(undefined); }}
          aria-label="Janela do plano" style={{ flex: 1 }}>
          {HOURS.map((h) => <option key={h} value={h}>próximas {h < 48 ? `${h} h` : `${h / 24} dias`}</option>)}
        </select>
        <button className="btn btn-sm btn-primary" disabled={!!busy}
          onClick={() => run("plano", async () => setPlan(await cop.plan({ area_id: area.id, pergunta: question, horas: hours })))}>
          {busy === "plano" ? "Calculando…" : "Planejar"}
        </button>
      </div>
      <div className="small muted">Acervo de 15 dias até (UTC, opcional)
        <div className="cop-row">
          <input type="date" aria-label="Fim do acervo em UTC" value={until} disabled={!!busy} style={{ flex: 1, minWidth: 0 }}
            max={new Date().toISOString().slice(0, 10)} onChange={(e) => { setUntil(e.target.value); setScenes(undefined); }} />
          <button className="btn btn-sm" disabled={!!busy} onClick={() => run("acervo", async () => {
            setMappedKey("");
            setScenes(undefined);
            setScenes(await cop.scenes(area.id, question, 15, cloud, coverage, until || undefined));
          })}>{busy === "acervo" ? "Buscando…" : "Buscar cenas"}</button>
        </div>
      </div>
      {error && <div className="error-box" role="alert">{error}</div>}
      {scenes && <>
        <h4>Acervo · {scenes.encontradas} cena(s)</h4>
        {scenes.parcial && <span className="small">Resultado parcial. Refine o período ou a área.</span>}
        {ctx.canAnalyze && question !== "embarcacoes" && scenes.cenas.some(available) && <>
          <button className="btn btn-primary" disabled={!!busy} onClick={() => setCompare(true)}>Comparar imagens</button>
          <ObservationStudio open={compare} setStudioOpen={ctx.setStudioOpen} close={() => setCompare(false)}
            query={{ area, question, coverage, cloud, mapped: scenes.cenas.find((s) => sceneKey(s) === mappedKey),
              scenes: scenes.cenas.filter(available),
              onMeasure: (scene) => setScenes((prev) => prev && ({ ...prev,
                cenas: prev.cenas.map((s) => sceneKey(s) === sceneKey(scene) ? scene : s) })),
              onMap: (scene) => {
                setMappedKey(sceneKey(scene));
                ctx.seek(Date.parse(scene.data));
                ctx.flyToBox(area.bbox);
                setCompare(false);
              } }} />
        </>}
        <SceneList scenes={scenes.cenas} ctx={ctx} area={area} busy={!!busy} projection={{ key: mappedKey, set: setMappedKey }} measure={(scene) => run("medir", async () => {
          const result = await cop.measureScene(area.id, scene.id, coverage, cloud, false, area.revision);
          setScenes({ ...scenes, cenas: scenes.cenas.map((s) => s === scene ? result : s) });
        })} />
      </>}
      {plan && <PlanView ctx={ctx} plan={plan} />}
      {plan && ctx.canAnalyze && (
        <div className="cop-form">
          <h4>Registrar pedido</h4>
          <span className="muted small">
            O pedido fica na aba Coleta. A conferência periódica reúne imagens para sua revisão. Registre uma conclusão para marcar o pedido como atendido.
          </span>
          <div className="cop-row" style={{ flexWrap: "nowrap" }}>
            <label className="small" style={{ flex: 1 }}>Prioridade
              <select value={priority} onChange={(e) => setPriority(e.target.value)}>
                <option value="rotina">Rotina</option><option value="urgente">Urgente</option>
              </select>
            </label>
          </div>
          <label className="small">Contexto
            <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000}
              placeholder="Ex.: confirmar alerta DETER de 10/12 na gleba norte" />
          </label>
          <button className="btn btn-sm btn-primary" disabled={!!busy} onClick={() => run("pedido", async () => {
            const r = await cop.createRequest({ area_id: area.id, pergunta: question, horas: hours, prioridade: priority,
              nuvens_max: cloud, cobertura_min: coverage, nota: note });
            setNote("");
            ctx.select({ kind: "pedido", id: String(r.id) });
          })}>Registrar pedido</button>
        </div>
      )}
    </>
  );
}

// --------------------------------------------------------------------------- plano
function PlanView({ ctx, plan }: { ctx: CopCtx; plan: ObsPlan }) {
  const [all, setAll] = useState(false);
  const shown = (all ? plan.oportunidades : plan.oportunidades.filter((o) => o.util)).slice(0, 40);
  const first = Object.entries(plan.primeira_util) as [SensorKind, Opportunity | null][];
  const ev = plan.evidencias;
  return (
    <>
      <h4>{plan.rotulo}</h4>
      <span className="muted small">{plan.dica}</span>
      {plan.aviso && <div className="error-box">{plan.aviso}</div>}
      <Kv rows={[
        ["Janela", `${fmtTime(plan.janela.inicio)} a ${fmtTime(plan.janela.fim)}`],
        ["Satélites", plan.satelites_considerados],
        ["Passagens estimadas", `${plan.uteis} de ${plan.oportunidades.length}`],
        ["Revisita média", plan.revisita_media_h != null ? `${plan.revisita_media_h.toLocaleString("pt-BR")} h` : undefined],
        ...first.map(([k, o]) => [`Primeiro ${SENSOR_LABEL[k].toLowerCase()}`, o ? (
          <button className="linkish" onClick={() => lookAt(ctx, plan, o)} title="Ver a passagem no globo">
            {fmtTime(o.melhor_momento)} · {o.satelite}
          </button>
        ) : "nenhum na janela"] as [string, ReactNode]),
      ]} />
      <h4>Evidências já no Mirante ({ev.periodo_dias} dias)</h4>
      <Kv rows={[
        ...Object.entries(ev.eventos).map(([k, n]) => [EVENT_LABEL[k] ?? k, n] as [string, ReactNode]),
        ["Último registro", ev.ultimo_evento ? `${fmtTime(ev.ultimo_evento.at)} · ${ev.ultimo_evento.title}` : undefined],
        ["Embarcações com AIS", ev.trilhas ? `${ev.trilhas.total}${ev.trilhas.simuladas ? ` (${ev.trilhas.simuladas} de exercício)` : ""}` : undefined],
      ]} />
      {!Object.keys(ev.eventos).length && !ev.trilhas && <span className="muted small">Esta pergunta não tem camada de eventos própria.</span>}
      <div className="cop-row" style={{ justifyContent: "space-between" }}>
        <h4 style={{ margin: 0 }}>Passagens</h4>
        <label className="check small"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> mostrar as inúteis</label>
      </div>
      {shown.length ? (
        <div style={{ overflowX: "auto" }}>
          <table className="cop-table">
            <thead><tr><th>Momento</th><th>Satélite</th><th>Sol</th><th></th></tr></thead>
            <tbody>
              {shown.map((o) => (
                <tr key={`${o.norad}${o.inicio}`} title={o.motivo} className={o.util ? "" : "muted"}>
                  <td>{fmtTime(o.melhor_momento)}</td>
                  <td>{o.satelite}<div className="muted small">{o.sensor}{o.resolucao_m ? ` · ${o.resolucao_m} m` : ""} · {o.capacidades.map((c) => SENSOR_LABEL[c]).join(", ")}</div></td>
                  <td>{o.elevacao_sol.toFixed(0)}°</td>
                  <td><button className="btn btn-sm" onClick={() => lookAt(ctx, plan, o)} title="Ver no globo"><Crosshair size={12} /></button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <span className="muted small">Nenhuma passagem útil na janela.</span>}
      <h4>Onde buscar as imagens</h4>
      <div className="cop-list" style={{ gap: 2 }}>
        {plan.catalogos.map((c) => (
          <a key={c.url} href={c.url} target="_blank" rel="noreferrer" className="small">{c.nome} <ExternalLink size={11} /></a>
        ))}
      </div>
      <span className="muted small">{plan.limite}</span>
    </>
  );
}

// --------------------------------------------------------------------------- cenas
const pct = (n?: number | null) => n == null ? "—" : n.toLocaleString("pt-BR", { maximumFractionDigits: 2 }) + "%";
const sceneKey = (s: Scene) => JSON.stringify([s.colecao, s.id]);

const available = (scene: Scene) => scene.tem_scl && (scene.cobertura ?? 0) > 0 && !!scene.data;

function SceneList({ scenes, area, ctx, busy, measure, projection }: {
  projection?: { key: string; set: (key: string) => void };
  scenes: Scene[]; area?: Area; ctx: CopCtx; busy: boolean; measure: (scene: Scene) => Promise<void>;
}) {
  const [limit, setLimit] = useState(8);
  const [filter, setFilter] = useState("todas");
  const [measuring, setMeasuring] = useState("");
  const [localKey, setLocalKey] = useState("");
  const selected = projection?.key ?? localKey;
  const setSelected = projection?.set ?? setLocalKey;
  const { showCoverage } = ctx;

  const candidates = scenes.filter((s) => s.triagem === "revisar");
  const classified = scenes.filter((s) => s.tem_scl);
  const list = filter === "revisar" ? candidates : filter === "scl" ? classified : scenes;
  const mapped = scenes.find((s) => sceneKey(s) === selected);
  const bbox = area?.bbox;
  const footprint = mapped?.recorte ?? (mapped?.cobertura === 100 ? area?.geometry : undefined);
  useEffect(() => {
    if (mapped && bbox && footprint) showCoverage({ bbox, geometry: footprint, scene: mapped, dismiss: () => setSelected("") });
    return () => showCoverage();
  }, [mapped, bbox, footprint, showCoverage, setSelected]);

  if (!scenes.length) return <span className="muted small">Nenhuma cena.</span>;
  return (
    <div className="cop-scenes">
      <select aria-label="Filtrar cenas" value={filter} onChange={(e) => {
        setFilter(e.target.value); setLimit(8); setSelected("");
      }}>
        <option value="todas">Todas as cenas ({scenes.length})</option>
        <option value="revisar">Para revisão ({candidates.length})</option>
        <option value="scl">Sentinel-2 com máscara SCL ({classified.length})</option>
      </select>
      {!list.length && <span className="muted small">Nenhuma cena neste filtro.</span>}
      {list.slice(0, limit).map((s) => {
        const key = sceneKey(s);
        const geometry = s.recorte ?? (s.cobertura === 100 ? area?.geometry : undefined);
        const tile = s.id.match(/_T([0-9]{2}[A-Z]{3})_/i)?.[1];
        return (
          <div key={key} className={`cop-scene ${selected === key ? "mapped" : ""}`}>
            <div className="cop-scene-head">
              {s.miniatura && !LOCAL_MAPS && <img src={s.miniatura} alt="" loading="lazy" referrerPolicy="no-referrer" />}
              <div>
                <strong>{s.satelite}</strong> {tile && <span className="cop-mark">{tile}</span>}
                <div className="small muted">{sceneTime(s.data)} {s.sensor && `· ${s.sensor}`}{s.resolucao_m ? ` · ${s.resolucao_m} m` : ""}</div>
                <div className={`small cop-verdict ${s.triagem ?? ""}`}>{s.motivo ?? s.fonte}</div>
              </div>
            </div>
            {s.triagem && <div className="cop-quality">
              <span>Cobertura<b>{pct(s.cobertura)}</b></span>
              {s.tipo !== "radar" && <>
                <span>Nuvem no bloco<b>{pct(s.nuvens)}</b></span>
                <span>Nuvem na área<b>{pct(s.scl?.nuvens)}</b></span>
              </>}
            </div>}
            {s.scl && <div className="small muted" title={`SHA-256 · ${s.scl.sha256}`}>
              SCL 20 m · {s.scl.pixels.toLocaleString("pt-BR")} pixels · {pct(s.scl.dados_pct)} com dados na área · {pct(s.scl.sombra)} de sombra
            </div>}
            {s.nota && <div className="small">{s.nota}</div>}
            <div className="cop-row">
              {s.tem_scl && !s.scl && ctx.canAnalyze && <button className="btn btn-sm" disabled={busy || !!measuring}
                title="Baixar a máscara SCL do Sentinel-2 e medir nuvens na área"
                onClick={async () => {
                  setMeasuring(key);
                  try { await measure(s); } finally { setMeasuring(""); }
                }}>{measuring === key ? "Medindo…" : "Medir nuvens"}</button>}
              {area && geometry && <button className="btn btn-sm" aria-pressed={selected === key} onClick={() => {
                if (selected === key) { setSelected(""); return; }
                setSelected(key); ctx.flyToBox(area.bbox);
              }}>{selected === key ? "Ocultar cobertura" : "Ver no globo"}</button>}
              {s.link && <a className="small" href={s.link} target="_blank" rel="noreferrer">Fonte <ExternalLink size={10} /></a>}
            </div>
          </div>
        );
      })}
      {limit < list.length && <button className="btn btn-sm" onClick={() => setLimit(limit + 8)}>Mostrar mais cenas</button>}
    </div>
  );
}

// --------------------------------------------------------------------------- pedido selecionado
export function RequestView({ ctx, id, close }: { ctx: CopCtx; id: number; close: ReactNode }) {
  const [r, setR] = useState<ObsRequest>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [manual, setManual] = useState({ satelite: "", sensor: "", tipo: "aereo", data: "", link: "", nota: "" });

  useEffect(() => {
    cop.request(id).then(setR).catch((e) => setError(msg(e)));
  }, [id]);

  const act = async (fn: () => Promise<ObsRequest>, done?: (x: ObsRequest) => string) => {
    setBusy(true); setError(undefined);
    try { const x = await fn(); setR(x); if (done) ctx.setNotice(done(x)); } catch (e) { setError(msg(e)); } finally { setBusy(false); }
  };

  if (!r) return <><Header title={`Pedido ${id}`} close={close} />{error ? <div className="error-box">{error}</div> : <span className="muted">Carregando…</span>}</>;
  const area = ctx.areas.find((a) => a.id === r.area_id);
  return (
    <>
      <Header title={r.rotulo} sub={`${r.area ?? `Área ${r.area_id}`} · ${OBS_STATUS[r.status]}${r.prioridade === "urgente" ? " · urgente" : ""}`} close={close} />
      <Marks markings={r.markings} />
      <Kv rows={[
        ["Janela", `${r.horas} h a partir de ${fmtTime(r.plano?.janela?.inicio ?? r.created_at)}`],
        ["Cobertura mínima", pct(r.cobertura_min)],
        ["Nuvens até", `${r.nuvens_max}%`],
        ["Pedido por", r.created_by],
        ["Última conferência", r.checked_at ? fmtTime(r.checked_at) : "ainda não"],
        ["Contexto", r.nota],
      ]} />
      <div className="cop-row">
        {area && <button className="btn btn-sm" onClick={() => ctx.flyToBox(area.bbox)}>Enquadrar área</button>}
        {ctx.canAnalyze && <>
          <button className="btn btn-sm btn-primary" disabled={busy} onClick={() => act(async () => {
            const out = await cop.checkRequest(r.id);
            ctx.setNotice(out.parcial ? `Catálogo parcial · ${out.novas} cena(s) nova(s).` : out.novas ? `${out.novas} cena(s) nova(s) no catálogo do INPE.` : "Nenhuma cena nova no catálogo do INPE.");
            return out.pedido;
          })}><RefreshCw size={12} /> Conferir catálogo</button>
          <button className="btn btn-sm" disabled={busy} onClick={() => act(() => cop.replan(r.id), () => "Plano recalculado com as órbitas atuais.")}>Replanejar</button>
        </>}
      </div>
      {error && <div className="error-box">{error}</div>}

      <h4>Entregas ({r.entregas.length})</h4>
      <SceneList scenes={[...r.entregas].reverse()} ctx={ctx} area={area} busy={busy}
        measure={(s) => act(() => cop.measureDelivery(r.id, s.id), () => "Medição registrada no pedido.")} />

      {ctx.canAnalyze && <>
        <h4>Situação</h4>
        {r.status === "planejado" && <span className="small muted">Para atender ou cancelar, registre pelo menos 5 caracteres.</span>}
        <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Conclusão ou motivo da mudança" aria-label="Conclusão ou motivo da mudança" maxLength={1000} />
        <div className="cop-row">
          {FLOW[r.status].map((f) => (
            <button key={f.to} className="btn btn-sm" disabled={busy || (r.status === "planejado" && note.trim().length < 5)}
              onClick={() => act(() => cop.requestTransition(r.id, { status: f.to, version: r.version, note }), () => { setNote(""); return `Pedido ${OBS_STATUS[f.to].toLowerCase()}.`; })}>
              {f.label}
            </button>
          ))}
        </div>
        <details>
          <summary className="small">Registrar entrega de outra fonte (imagem comercial, drone, sobrevoo, campo)</summary>
          <div className="cop-form">
            <input value={manual.satelite} onChange={(e) => setManual({ ...manual, satelite: e.target.value })} placeholder="Fonte (ex.: Sobrevoo IBAMA, PlanetScope)" />
            <div className="cop-row" style={{ flexWrap: "nowrap" }}>
              <select value={manual.tipo} onChange={(e) => setManual({ ...manual, tipo: e.target.value })} aria-label="Tipo de entrega">
                <option value="optico">Óptico</option><option value="radar">Radar</option><option value="aereo">Aéreo ou drone</option>
                <option value="campo">Campo</option><option value="outro">Outro</option>
              </select>
              <input type="datetime-local" value={manual.data} onChange={(e) => setManual({ ...manual, data: e.target.value })} aria-label="Data da aquisição" />
            </div>
            <input value={manual.link} onChange={(e) => setManual({ ...manual, link: e.target.value })} placeholder="Link https (opcional)" />
            <input value={manual.nota} onChange={(e) => setManual({ ...manual, nota: e.target.value })} placeholder="O que mostra" />
            <button className="btn btn-sm" disabled={busy || manual.satelite.trim().length < 2 || !manual.data}
              onClick={() => act(() => cop.deliver(r.id, { ...manual, data: new Date(manual.data).toISOString() }), () => {
                setManual({ satelite: "", sensor: "", tipo: "aereo", data: "", link: "", nota: "" });
                return "Entrega registrada.";
              })}>Registrar entrega</button>
          </div>
        </details>
      </>}

      {r.plano?.oportunidades && <PlanView ctx={ctx} plan={r.plano} />}
      <h4>Histórico</h4>
      {r.history.slice().reverse().map((h, i) => (
        <span key={i} className="small">{fmtTime(h.em)} · {h.por} · {h.acao}{h.nota ? ` · ${h.nota}` : ""}</span>
      ))}
    </>
  );
}

// --------------------------------------------------------------------------- aba Coleta
export function CollectionTab({ ctx }: { ctx: CopCtx }) {
  const [status, setStatus] = useState("planejado,atendido");
  const [items, setItems] = useState<ObsRequest[]>();
  const [error, setError] = useState<string>();
  const load = () => cop.requests(status || undefined).then(setItems).catch((e) => setError(msg(e)));
  useEffect(() => { setItems(undefined); void load(); }, [status]);
  return (
    <div className="cop-list">
      <span className="muted small">
        Pedidos de observação por satélite. Para abrir um, selecione uma área no mapa e use Planejar observação.
      </span>
      <div className="cop-row" style={{ flexWrap: "nowrap" }}>
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Situação dos pedidos">
          <option value="planejado,atendido">Abertos</option>
          <option value="planejado">Planejados</option>
          <option value="atendido">Atendidos</option>
          <option value="encerrado,cancelado">Encerrados e cancelados</option>
          <option value="">Todos</option>
        </select>
        <button className="btn btn-sm" onClick={() => void load()} title="Atualizar"><RefreshCw size={12} /></button>
      </div>
      {error && <div className="error-box">{error}</div>}
      {items && !items.length && <span className="muted">Nenhum pedido.</span>}
      {items?.map((r) => (
        <button key={r.id} className={`cop-item ${r.prioridade === "urgente" ? "alta" : "baixa"} ${ctx.selection?.kind === "pedido" && ctx.selection.id === String(r.id) ? "sel" : ""}`}
          onClick={() => ctx.select({ kind: "pedido", id: String(r.id) })}>
          <strong>{r.rotulo}</strong>
          <span className="meta">{r.area ?? `Área ${r.area_id}`} · {OBS_STATUS[r.status]} · {r.entregas.length} entrega(s) · {r.entregas.filter((e) => e.triagem === "revisar").length} para revisão</span>
          <span className="meta">{fmtTime(r.updated_at)} · {r.created_by}</span>
        </button>
      ))}
    </div>
  );
}
