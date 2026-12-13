import { type ReactNode, useEffect, useState } from "react";
import { Crosshair, ExternalLink, RefreshCw, Satellite as SatIcon } from "lucide-react";
import { LOCAL_MAPS } from "../lib/auth";
import {
  type Area, type ObsPlan, type ObsQuestion, type ObsRequest, type Opportunity, type Scene, type SensorKind,
  EVENT_LABEL, OBS_STATUS, SENSOR_LABEL, cop, fmtTime,
} from "../lib/cop";
import { Header, Kv, Marks } from "./CopBits";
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
  const [scenes, setScenes] = useState<{ cenas: Scene[]; encontradas: number }>();
  const [busy, setBusy] = useState<string>();
  const [error, setError] = useState<string>();
  const [priority, setPriority] = useState("rotina");
  const [cloud, setCloud] = useState(60);
  const [note, setNote] = useState("");

  useEffect(() => { setPlan(undefined); setScenes(undefined); setError(undefined); }, [area.id]);

  const run = async (what: string, fn: () => Promise<void>) => {
    setBusy(what); setError(undefined);
    try { await fn(); } catch (e) { setError(msg(e)); } finally { setBusy(undefined); }
  };

  return (
    <>
      <h4><SatIcon size={13} /> Planejar observação</h4>
      <span className="muted small">
        Escolha o que precisa saber. O Mirante cruza as órbitas dos satélites públicos (INPE, ESA, NASA, USGS) com a área e
        indica quais passagens respondem à pergunta.
      </span>
      <label className="small">Pergunta
        <select value={question} onChange={(e) => { setQuestion(e.target.value as ObsQuestion); setPlan(undefined); setScenes(undefined); }}>
          {Object.entries(QUESTIONS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </label>
      <div className="cop-row" style={{ flexWrap: "nowrap" }}>
        <select value={hours} onChange={(e) => setHours(Number(e.target.value))} aria-label="Janela do plano" style={{ width: "auto" }}>
          {HOURS.map((h) => <option key={h} value={h}>próximas {h < 48 ? `${h} h` : `${h / 24} dias`}</option>)}
        </select>
        <button className="btn btn-sm btn-primary" disabled={!!busy}
          onClick={() => run("plano", async () => setPlan(await cop.plan({ area_id: area.id, pergunta: question, horas: hours })))}>
          {busy === "plano" ? "Calculando…" : "Planejar"}
        </button>
        <button className="btn btn-sm" disabled={!!busy} title="Cenas já publicadas no catálogo do INPE nos últimos 15 dias"
          onClick={() => run("acervo", async () => setScenes(await cop.scenes(area.id, question, 15)))}>
          {busy === "acervo" ? "Buscando…" : "Acervo recente"}
        </button>
      </div>
      {error && <div className="error-box">{error}</div>}
      {scenes && <>
        <h4>Cenas publicadas nos últimos 15 dias ({scenes.encontradas})</h4>
        <SceneList scenes={scenes.cenas} />
      </>}
      {plan && <PlanView ctx={ctx} plan={plan} />}
      {plan && ctx.canAnalyze && (
        <div className="cop-form">
          <h4>Registrar pedido</h4>
          <span className="muted small">
            O pedido fica na aba Coleta. O Mirante confere o catálogo do INPE de tempos em tempos e marca o pedido como
            atendido quando sai uma cena útil.
          </span>
          <div className="cop-row" style={{ flexWrap: "nowrap" }}>
            <label className="small" style={{ flex: 1 }}>Prioridade
              <select value={priority} onChange={(e) => setPriority(e.target.value)}>
                <option value="rotina">Rotina</option><option value="urgente">Urgente</option>
              </select>
            </label>
            <label className="small" style={{ flex: 1 }}>Nuvens até (%)
              <input type="number" min={0} max={100} value={cloud} onChange={(e) => setCloud(Number(e.target.value))} />
            </label>
          </div>
          <label className="small">Contexto
            <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000}
              placeholder="Ex.: confirmar alerta DETER de 10/12 na gleba norte" />
          </label>
          <button className="btn btn-sm btn-primary" disabled={!!busy} onClick={() => run("pedido", async () => {
            const r = await cop.createRequest({ area_id: area.id, pergunta: question, horas: hours, prioridade: priority,
              nuvens_max: cloud, nota: note });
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
        ["Passagens úteis", `${plan.uteis} de ${plan.oportunidades.length}`],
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
function SceneList({ scenes }: { scenes: Scene[] }) {
  if (!scenes.length) return <span className="muted small">Nenhuma cena.</span>;
  return (
    <div className="cop-scenes">
      {scenes.slice(0, 30).map((s) => (
        <div key={s.id} className={`cop-scene ${s.util ? "" : "dim"}`}>
          {s.miniatura && !LOCAL_MAPS ? <img src={s.miniatura} alt="" loading="lazy" referrerPolicy="no-referrer" /> : <div className="noimg">{s.tipo === "radar" ? "radar" : "sem miniatura"}</div>}
          <div>
            <strong>{s.satelite}</strong> <span className="muted small">{s.sensor}{s.resolucao_m ? ` · ${s.resolucao_m} m` : ""}</span>
            <div className="small">{fmtTime(s.data)}{s.nuvens != null ? ` · nuvens ${s.nuvens}%` : ""}</div>
            <div className="small muted">{s.util ? s.fonte : "acima do limite de nuvens"}{s.nota ? ` · ${s.nota}` : ""}</div>
            {s.link && <a className="small" href={s.link} target="_blank" rel="noreferrer">metadados <ExternalLink size={10} /></a>}
          </div>
        </div>
      ))}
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
    setR(undefined); setError(undefined);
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
        ["Janela", `${r.horas} h a partir de ${fmtTime(r.created_at)}`],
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
            ctx.setNotice(out.novas ? `${out.novas} cena(s) nova(s) no catálogo do INPE.` : "Nenhuma cena nova no catálogo do INPE.");
            return out.pedido;
          })}><RefreshCw size={12} /> Conferir catálogo</button>
          <button className="btn btn-sm" disabled={busy} onClick={() => act(() => cop.replan(r.id), () => "Plano recalculado com as órbitas atuais.")}>Replanejar</button>
        </>}
      </div>
      {error && <div className="error-box">{error}</div>}

      <h4>Entregas ({r.entregas.length})</h4>
      <SceneList scenes={[...r.entregas].reverse()} />

      {ctx.canAnalyze && <>
        <h4>Situação</h4>
        <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Nota da mudança (obrigatória para cancelar)" maxLength={1000} />
        <div className="cop-row">
          {FLOW[r.status].map((f) => (
            <button key={f.to} className="btn btn-sm" disabled={busy}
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
          <span className="meta">{r.area ?? `Área ${r.area_id}`} · {OBS_STATUS[r.status]} · {r.entregas.filter((e) => e.util).length} cena(s) útil(eis)</span>
          <span className="meta">{fmtTime(r.updated_at)} · {r.created_by}</span>
        </button>
      ))}
    </div>
  );
}
