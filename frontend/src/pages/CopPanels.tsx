import { type ReactNode, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { BarChart3, Bell, ChevronLeft, ChevronRight, Info, Layers, Radio, Route as RouteIcon, Search, X } from "lucide-react";
import { LOCAL_MAPS } from "../lib/auth";
import {
  type Alert, type Area, type CopState, type Draft, type Imagery, type LayerKey, type Pass, type Route, type Satellite,
  type Selection, type Track, ALERT_LABEL, AREA_KIND, EVENT_LABEL, KIND_LABEL, LAYERS, MODE_LABEL, NEXT_STATUS,
  ROUTE_STATUS, cop, fmtAgo, fmtCoord, fmtTime, layerOf, pathKm, trackLabel,
} from "../lib/cop";

export interface CopCtx {
  tracks: Map<string, Track>;
  tracksVer: number;
  sats: Satellite[];
  areas: Area[];
  routes: Route[];
  alerts: Alert[];
  events?: GeoJSON.FeatureCollection;
  state?: CopState;
  imagery: Imagery[];
  layers: Record<LayerKey, boolean>;
  toggleLayer: (k: LayerKey) => void;
  base: string;
  setBase: (b: string) => void;
  eventDays: number;
  setEventDays: (n: number) => void;
  filter: string | null;
  setFilter: (f: string | null) => void;
  selection: Selection;
  select: (s: Selection, fly?: boolean) => void;
  pending: Draft;
  clearPending: () => void;
  t: number;
  live: boolean;
  canAnalyze: boolean;
  follow: boolean;
  setFollow: (b: boolean) => void;
  center: () => [number, number] | undefined;
  flyTo: (lon: number, lat: number, h?: number) => void;
  flyToBox: (b: number[]) => void;
  showHistory: (id: string, points: [number, number][]) => void;
  setNotice: (s: string | undefined) => void;
  plannedAt?: { lat: number; lon: number; fase: string };
  reload: { areas: () => void; routes: () => void; alerts: () => void; state: () => void; events: () => void };
  startRoute: () => void;
  setAlerts: (fn: (prev: Alert[]) => Alert[]) => void;
}

const SEVERITY: Record<Alert["severity"], string> = { alta: "Alta", media: "Média", baixa: "Baixa" };
const ALERT_STATUS: Record<Alert["status"], string> = {
  novo: "Novo", em_analise: "Em análise", resolvido: "Resolvido", descartado: "Descartado",
};
const msg = (e: unknown) => (e instanceof Error ? e.message : String(e));

function Tabs<T extends string>({ tabs, tab, setTab, onClose, closeIcon }: {
  tabs: { key: T; label: string; icon: ReactNode; count?: number }[]; tab: T; setTab: (t: T) => void;
  onClose: () => void; closeIcon: ReactNode;
}) {
  return (
    <div className="cop-tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.key} role="tab" aria-selected={tab === t.key} className={`cop-tab ${tab === t.key ? "on" : ""}`}
          onClick={() => setTab(t.key)} title={t.label}>
          {t.icon} <span className="label">{t.label}</span>
          {!!t.count && <span className="count">{t.count}</span>}
        </button>
      ))}
      <button className="cop-tab" style={{ flex: "none" }} onClick={onClose} title="Recolher painel">{closeIcon}</button>
    </div>
  );
}

function Kv({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="cop-kv">
      {rows.filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => (
        <div key={k} style={{ display: "contents" }}><dt>{k}</dt><dd>{v}</dd></div>
      ))}
    </dl>
  );
}

function Marks({ markings, simulated }: { markings: string[]; simulated?: boolean }) {
  if (!markings.length && !simulated) return null;
  return (
    <div className="cop-row">
      {simulated && <span className="cop-mark sim">EXERCÍCIO</span>}
      {markings.map((m) => <span key={m} className="cop-mark">{m}</span>)}
    </div>
  );
}

function plain(obj: Record<string, unknown>): [string, ReactNode][] {
  return Object.entries(obj ?? {})
    .filter(([k, v]) => v !== null && v !== undefined && v !== "" && typeof v !== "object" && k !== "omm")
    .map(([k, v]) => [k.replace(/_/g, " "), String(v)]);
}

// =========================================================================== painel esquerdo
type LeftTab = "camadas" | "buscar" | "histograma" | "fontes";

export function LeftPanel({ ctx, onClose }: { ctx: CopCtx; onClose: () => void }) {
  const [tab, setTab] = useState<LeftTab>("camadas");
  return (
    <>
      <Tabs<LeftTab> tab={tab} setTab={setTab} onClose={onClose} closeIcon={<ChevronLeft size={14} />} tabs={[
        { key: "camadas", label: "Camadas", icon: <Layers size={14} /> },
        { key: "buscar", label: "Buscar", icon: <Search size={14} /> },
        { key: "histograma", label: "Histograma", icon: <BarChart3 size={14} /> },
        { key: "fontes", label: "Fontes", icon: <Radio size={14} /> },
      ]} />
      <div className="cop-body">
        {tab === "camadas" && <LayersTab ctx={ctx} />}
        {tab === "buscar" && <SearchTab ctx={ctx} />}
        {tab === "histograma" && <HistogramTab ctx={ctx} />}
        {tab === "fontes" && <SourcesTab ctx={ctx} />}
      </div>
    </>
  );
}

function LayersTab({ ctx }: { ctx: CopCtx }) {
  const counts = useMemo(() => {
    const out: Partial<Record<LayerKey, number>> = {};
    for (const tr of ctx.tracks.values()) {
      const k = layerOf(tr.kind);
      out[k] = (out[k] ?? 0) + 1;
    }
    out.satelites = ctx.sats.length;
    for (const f of ctx.events?.features ?? []) {
      const k = (f.properties as { kind: LayerKey }).kind;
      out[k] = (out[k] ?? 0) + 1;
    }
    for (const a of ctx.areas) {
      const k: LayerKey = a.kind !== "referencia" ? "areas" : a.rules.camada === "unidades_conservacao" ? "uc" : "ti";
      out[k] = (out[k] ?? 0) + 1;
    }
    out.rotas = ctx.routes.length;
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ctx.tracksVer, ctx.sats, ctx.events, ctx.areas, ctx.routes]);
  const groups = [...new Set(LAYERS.map((l) => l.group))];
  return (
    <>
      <h4>Imagem de fundo</h4>
      <select value={ctx.base} onChange={(e) => ctx.setBase(e.target.value)} aria-label="Imagem de fundo">
        {!LOCAL_MAPS && <option value="mapa">Mapa (OpenStreetMap)</option>}
        <option value="nenhum">Sem fundo</option>
        {!LOCAL_MAPS && ctx.imagery.map((i) => <option key={i.key} value={i.key}>{i.label}</option>)}
      </select>
      {LOCAL_MAPS
        ? <span className="muted small">Modo sem mapas externos: imagens de satélite desativadas.</span>
        : ctx.base !== "mapa" && ctx.base !== "nenhum" &&
          <span className="muted small">Mosaico diário da NASA (GIBS), passagem de ontem. Resolução de 250 m a 1 km.</span>}
      {groups.map((g) => (
        <div key={g} className="cop-list" style={{ gap: 4 }}>
          <h4>{g}</h4>
          {LAYERS.filter((l) => l.group === g).map((l) => (
            <label key={l.key} className="check">
              <input type="checkbox" checked={ctx.layers[l.key]} onChange={() => ctx.toggleLayer(l.key)} />
              <span className="sw" style={{ background: l.color }} />
              <span style={{ flex: 1 }}>{l.label}</span>
              {counts[l.key] != null && <span className="muted small">{counts[l.key]}</span>}
            </label>
          ))}
          {g === "Eventos" && (
            <label className="check">
              <span style={{ flex: 1 }} className="muted">Período dos eventos</span>
              <select value={ctx.eventDays} onChange={(e) => ctx.setEventDays(Number(e.target.value))} style={{ width: "auto" }}>
                {[1, 3, 7, 15, 30].map((d) => <option key={d} value={d}>{d === 1 ? "24 h" : `${d} dias`}</option>)}
              </select>
            </label>
          )}
        </div>
      ))}
      {ctx.filter && (
        <div className="cop-row">
          <span className="muted">Filtro de fonte: <strong>{ctx.filter}</strong></span>
          <button className="btn btn-sm" onClick={() => ctx.setFilter(null)}><X size={12} /> Limpar</button>
        </div>
      )}
    </>
  );
}

function SearchTab({ ctx }: { ctx: CopCtx }) {
  const [q, setQ] = useState("");
  const [result, setResult] = useState<{ trilhas: Track[]; areas: { id: number; name: string; kind: string; bbox: number[] }[] }>();
  const [error, setError] = useState<string>();
  const local = useMemo(() => {
    const s = q.trim().toLowerCase();
    if (s.length < 2) return [];
    return [...ctx.tracks.values()].filter((t) => t.label.toLowerCase().includes(s) || t.id.toLowerCase().includes(s)).slice(0, 30);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, ctx.tracksVer]);
  useEffect(() => {
    const s = q.trim();
    if (s.length < 2) { setResult(undefined); return; }
    const id = setTimeout(() => cop.search(s).then(setResult).catch((e) => setError(msg(e))), 300);
    return () => clearTimeout(id);
  }, [q]);
  const seen = new Set(local.map((t) => t.id));
  const remote = (result?.trilhas ?? []).filter((t) => !seen.has(t.id));
  return (
    <>
      <input autoFocus placeholder="Indicativo, nome, MMSI, ICAO24, área…" value={q} onChange={(e) => setQ(e.target.value)}
        aria-label="Buscar no mapa" />
      {error && <div className="error-box">{error}</div>}
      <div className="cop-list">
        {[...local, ...remote].map((t) => (
          <button key={t.id} className="cop-item" onClick={() => {
            if (!ctx.tracks.has(t.id)) { ctx.flyTo(t.lon, t.lat, 250_000); ctx.select({ kind: "track", id: t.id }); }
            else ctx.select({ kind: "track", id: t.id }, true);
          }}>
            <strong>{trackLabel(t)}</strong>
            <span className="meta"><span>{KIND_LABEL[t.kind] ?? t.kind}</span><span>{t.source}</span><span>{fmtAgo(t.t)}</span></span>
          </button>
        ))}
        {(result?.areas ?? []).map((a) => (
          <button key={`a${a.id}`} className="cop-item" onClick={() => { ctx.flyToBox(a.bbox); ctx.select({ kind: "area", id: String(a.id) }); }}>
            <strong>{a.name}</strong>
            <span className="meta"><span>{AREA_KIND[a.kind as Area["kind"]] ?? a.kind}</span></span>
          </button>
        ))}
        {q.trim().length >= 2 && !local.length && !remote.length && !result?.areas.length &&
          <span className="muted">Nada encontrado nas trilhas dos últimos 7 dias nem nas áreas.</span>}
      </div>
    </>
  );
}

function Bars({ title, rows, onPick, active }: {
  title: string; rows: [string, number, string?][]; onPick?: (k: string) => void; active?: string | null;
}) {
  const max = Math.max(1, ...rows.map((r) => r[1]));
  if (!rows.length) return null;
  return (
    <>
      <h4>{title}</h4>
      <div className="cop-hist">
        {rows.map(([k, n, color]) => (
          <div key={k} style={{ display: "contents", cursor: onPick ? "pointer" : undefined }} onClick={() => onPick?.(k)}
            title={onPick ? "Clique para filtrar o mapa por esta fonte" : undefined}>
            <span className="small" style={{ fontWeight: active === k ? 700 : 400, overflow: "hidden", textOverflow: "ellipsis" }}>{k}</span>
            <span className="bar"><span style={{ width: `${(100 * n) / max}%`, background: color ?? "#e2e8f0" }} /></span>
            <span className="small muted" style={{ textAlign: "right" }}>{n}</span>
          </div>
        ))}
      </div>
    </>
  );
}

function HistogramTab({ ctx }: { ctx: CopCtx }) {
  const data = useMemo(() => {
    const kind: Record<string, number> = {}, source: Record<string, number> = {}, speed: Record<string, number> = {};
    const bands: [number, string][] = [[0, "parado (< 2 km/h)"], [2, "2–30 km/h"], [30, "30–200 km/h"], [200, "200–600 km/h"], [600, "> 600 km/h"]];
    for (const t of ctx.tracks.values()) {
      kind[KIND_LABEL[t.kind] ?? t.kind] = (kind[KIND_LABEL[t.kind] ?? t.kind] ?? 0) + 1;
      source[t.source] = (source[t.source] ?? 0) + 1;
      if (t.speed != null) {
        const band = [...bands].reverse().find(([min]) => (t.speed ?? 0) >= min)?.[1] ?? bands[0][1];
        speed[band] = (speed[band] ?? 0) + 1;
      }
    }
    const alertKind: Record<string, number> = {};
    for (const a of ctx.alerts) alertKind[ALERT_LABEL[a.kind] ?? a.kind] = (alertKind[ALERT_LABEL[a.kind] ?? a.kind] ?? 0) + 1;
    const hours = new Array(24).fill(0) as number[];
    const ref = ctx.t;
    for (const a of ctx.alerts) {
      const h = Math.floor((ref - Date.parse(a.at)) / 3_600_000);
      if (h >= 0 && h < 24) hours[23 - h] += 1;
    }
    const sort = (o: Record<string, number>) => Object.entries(o).sort((a, b) => b[1] - a[1]) as [string, number][];
    return { kind: sort(kind), source: sort(source), speed: bands.map(([, l]) => [l, speed[l] ?? 0] as [string, number]).filter((r) => r[1]),
      alertKind: sort(alertKind), hours };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ctx.tracksVer, ctx.alerts, ctx.t]);
  const maxH = Math.max(1, ...data.hours);
  return (
    <>
      <span className="muted small">Distribuição do que está em tela no instante exibido.</span>
      <Bars title="Por tipo" rows={data.kind} />
      <Bars title="Por fonte" rows={data.source} active={ctx.filter}
        onPick={(k) => ctx.setFilter(ctx.filter === k ? null : k)} />
      <Bars title="Por velocidade" rows={data.speed} />
      <Bars title="Alertas abertos por tipo" rows={data.alertKind} />
      <h4>Alertas nas últimas 24 h</h4>
      <div style={{ display: "flex", alignItems: "flex-end", gap: 2, height: 48 }} aria-label="Alertas por hora">
        {data.hours.map((n, i) => (
          <span key={i} title={`${n} alerta(s) há ${23 - i} h`}
            style={{ flex: 1, height: `${Math.max(2, (100 * n) / maxH)}%`, background: n ? "#f59e0b" : "#2a2f38", borderRadius: 1 }} />
        ))}
      </div>
      {!ctx.tracks.size && <span className="muted">Nenhuma trilha no instante exibido.</span>}
    </>
  );
}

const COLLECT: { key: string; label: string; params?: Record<string, string>; help: string }[] = [
  { key: "opensky_estados", label: "Aeronaves (OpenSky)", help: "Posições ADS-B sobre o Brasil. Sem credencial, há limite de consultas por dia." },
  { key: "aisstream", label: "Embarcações (AIS)", params: { segundos: "20" }, help: "Escuta o AISStream por 20 s. Requer chave em MIRANTE_AISSTREAM_KEY." },
  { key: "celestrak_satelites", label: "Satélites (CelesTrak)", help: "Elementos orbitais de satélites de observação e comunicação." },
  { key: "deter", label: "DETER Amazônia (INPE)", params: { bioma: "amazonia", dias: "7" }, help: "Alertas de desmatamento com polígono, cruzados com TIs e UCs." },
  { key: "inpe_queimadas", label: "Focos de calor (INPE)", params: { dias: "1" }, help: "Focos das últimas 24 h." },
  { key: "camadas_referencia", label: "Terras indígenas (TerraBrasilis)", params: { camada: "terras_indigenas", regiao: "amazonia_legal" }, help: "Polígonos oficiais na Amazônia Legal." },
  { key: "camadas_referencia", label: "Unidades de conservação", params: { camada: "unidades_conservacao", regiao: "amazonia_legal" }, help: "Polígonos oficiais na Amazônia Legal." },
];

function SourcesTab({ ctx }: { ctx: CopCtx }) {
  const [busy, setBusy] = useState<string>();
  const [error, setError] = useState<string>();
  const [info, setInfo] = useState<string>();
  const run = async (label: string, fn: () => Promise<unknown>, done: string) => {
    setBusy(label); setError(undefined); setInfo(undefined);
    try { await fn(); setInfo(done); ctx.reload.state(); } catch (e) { setError(msg(e)); } finally { setBusy(undefined); }
  };
  const fontes = ctx.state?.fontes ?? {};
  const ex = ctx.state?.exercicio;
  return (
    <>
      {error && <div className="error-box">{error}</div>}
      {info && <span className="small" style={{ color: "#86efac" }}>{info}</span>}
      <h4>Situação das fontes</h4>
      <table className="cop-table">
        <thead><tr><th>Fonte</th><th>Última coleta</th></tr></thead>
        <tbody>
          {Object.entries(fontes).map(([k, f]) => (
            <tr key={k} title={f.ultima?.mensagem}>
              <td>{f.name}</td>
              <td>{f.ultima ? <>{f.ultima.status === "success" ? "ok" : f.ultima.status} · {fmtAgo(f.ultima.em)}</> : <span className="muted">nunca</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {ctx.canAnalyze ? (
        <>
          <h4>Coletar agora</h4>
          <div className="cop-list">
            {COLLECT.map((c) => (
              <div key={c.label} className="cop-row" style={{ justifyContent: "space-between" }} title={c.help}>
                <span className="small">{c.label}</span>
                <button className="btn btn-sm" disabled={!!busy}
                  onClick={() => run(c.label, () => cop.collect(c.key, c.params), `${c.label}: coleta enfileirada. Os dados aparecem em alguns segundos.`)}>
                  {busy === c.label ? "…" : "Coletar"}
                </button>
              </div>
            ))}
          </div>
          <h4>Exercício</h4>
          <span className="muted small">
            Gera aeronaves e embarcações fictícias, sempre marcadas como [EXERCÍCIO], para treinar a equipe nos alertas de
            geocerca, transponder de emergência, lacuna de AIS e encontro no mar.
          </span>
          <div className="cop-row">
            {ex?.ativo ? (
              <button className="btn btn-sm btn-danger" disabled={!!busy}
                onClick={() => run("ex", cop.stopExercise, "Exercício encerrado e dados simulados apagados.")}>Encerrar exercício</button>
            ) : (
              <button className="btn btn-sm btn-primary" disabled={!!busy}
                onClick={() => run("ex", cop.startExercise, "Exercício iniciado com 30 min de histórico.")}>Iniciar exercício</button>
            )}
            <button className="btn btn-sm" disabled={!!busy}
              onClick={() => run("an", async () => { await cop.analyze(); ctx.reload.alerts(); }, "Análises de janela executadas.")}>
              Rodar análises agora
            </button>
          </div>
          {ex?.ativo && ex.inicio && <span className="muted small">Em curso desde {fmtTime(ex.inicio)}.</span>}
        </>
      ) : <span className="muted small">Coletas e exercícios exigem o papel de analista.</span>}
    </>
  );
}

// =========================================================================== painel direito
type RightTab = "selecao" | "alertas" | "rotas";

export function RightPanel({ ctx, tab, setTab, onClose }: {
  ctx: CopCtx; tab: RightTab; setTab: (t: RightTab) => void; onClose: () => void;
}) {
  const fresh = ctx.alerts.filter((a) => a.status === "novo").length;
  return (
    <>
      <Tabs<RightTab> tab={tab} setTab={setTab} onClose={onClose} closeIcon={<ChevronRight size={14} />} tabs={[
        { key: "selecao", label: "Seleção", icon: <Info size={14} /> },
        { key: "alertas", label: "Alertas", icon: <Bell size={14} />, count: fresh },
        { key: "rotas", label: "Rotas", icon: <RouteIcon size={14} /> },
      ]} />
      <div className="cop-body">
        {tab === "selecao" && (ctx.pending?.tool === "area" ? <NewArea ctx={ctx} points={ctx.pending.points} />
          : ctx.pending?.tool === "route" ? <NewRoute ctx={ctx} points={ctx.pending.points} />
            : <SelectionView ctx={ctx} />)}
        {tab === "alertas" && <AlertsTab ctx={ctx} />}
        {tab === "rotas" && <RoutesTab ctx={ctx} />}
      </div>
    </>
  );
}

function SelectionView({ ctx }: { ctx: CopCtx }) {
  const s = ctx.selection;
  if (!s) {
    return (
      <div className="cop-list">
        <span className="muted">Clique num objeto do mapa para ver os detalhes.</span>
        <span className="muted small">
          Atalhos: S seleciona, D desenha área, R traça rota, M mede, F segue o objeto, L volta ao vivo, espaço reproduz o
          histórico e Esc cancela.
        </span>
      </div>
    );
  }
  const close = <button className="btn btn-sm" onClick={() => ctx.select(null)} title="Limpar seleção"><X size={12} /></button>;
  if (s.kind === "track") return <TrackView ctx={ctx} id={s.id} close={close} />;
  if (s.kind === "sat") return <SatView ctx={ctx} id={s.id} close={close} />;
  if (s.kind === "area") return <AreaView ctx={ctx} id={Number(s.id)} close={close} />;
  if (s.kind === "route") return <RouteView ctx={ctx} id={Number(s.id)} close={close} />;
  if (s.kind === "alert") return <AlertView ctx={ctx} id={Number(s.id)} close={close} />;
  return <EventView ctx={ctx} id={s.id} close={close} />;
}

function Header({ title, sub, close }: { title: ReactNode; sub?: ReactNode; close: ReactNode }) {
  return (
    <div className="cop-row" style={{ justifyContent: "space-between", alignItems: "flex-start", flexWrap: "nowrap" }}>
      <div><div className="cop-title">{title}</div>{sub && <div className="muted small">{sub}</div>}</div>
      {close}
    </div>
  );
}

function TrackView({ ctx, id, close }: { ctx: CopCtx; id: string; close: ReactNode }) {
  const tr = ctx.tracks.get(id);
  const [hist, setHist] = useState<{ n: number; km: number; from?: string }>();
  const [error, setError] = useState<string>();
  useEffect(() => { setHist(undefined); setError(undefined); }, [id]);
  if (!tr) return <><Header title={id} close={close} /><span className="muted">Objeto fora da janela exibida.</span></>;
  const related = ctx.alerts.filter((a) => a.track_ids.includes(tr.id));
  const loadHistory = async (hours: number) => {
    try {
      const end = new Date(ctx.t);
      const r = await cop.history(tr.id, new Date(end.getTime() - hours * 3_600_000).toISOString(), end.toISOString());
      const pts = r.points.map((p) => [p.lon, p.lat] as [number, number]);
      ctx.showHistory(tr.id, pts);
      setHist({ n: pts.length, km: pathKm(pts), from: r.points[0]?.t });
    } catch (e) { setError(msg(e)); }
  };
  return (
    <>
      <Header title={trackLabel(tr)} sub={`${KIND_LABEL[tr.kind] ?? tr.kind} · ${tr.source}`} close={close} />
      <Marks markings={tr.markings} simulated={tr.simulated} />
      <Kv rows={[
        ["Posição", fmtCoord(tr.lat, tr.lon)],
        ["Horário", <>{fmtTime(tr.t)} <span className="muted">{fmtAgo(tr.t, ctx.t)}</span></>],
        ["Altitude", tr.alt != null ? `${Math.round(tr.alt).toLocaleString("pt-BR")} m` : undefined],
        ["Velocidade", tr.speed != null ? `${tr.speed.toFixed(0)} km/h · ${(tr.speed / 1.852).toFixed(0)} nós` : undefined],
        ["Rumo", tr.heading != null ? `${tr.heading.toFixed(0)}°` : undefined],
        ["Sem posição há", tr.age_s ? `${Math.round(tr.age_s / 60)} min (interpolado)` : undefined],
        ...plain(tr.static),
        ...plain(tr.live),
      ]} />
      <div className="cop-row">
        <button className={`btn btn-sm ${ctx.follow ? "btn-primary" : ""}`} onClick={() => ctx.setFollow(!ctx.follow)}>Seguir</button>
        <button className="btn btn-sm" onClick={() => loadHistory(24)}>Trajeto 24 h</button>
        <button className="btn btn-sm" onClick={() => loadHistory(168)}>7 dias</button>
        {tr.entity_id && <Link className="btn btn-sm" to={`/entity/${encodeURIComponent(tr.entity_id)}`}>Abrir ficha</Link>}
      </div>
      {error && <div className="error-box">{error}</div>}
      {hist && <span className="muted small">{hist.n} posições · {hist.km.toFixed(0)} km percorridos{hist.from ? ` desde ${fmtTime(hist.from)}` : ""}. Trajeto tracejado no mapa.</span>}
      {related.length > 0 && <>
        <h4>Alertas deste objeto</h4>
        <AlertList ctx={ctx} items={related} />
      </>}
    </>
  );
}

function PassesTable({ passes }: { passes: Pass[] }) {
  if (!passes.length) return <span className="muted">Nenhuma passagem no período.</span>;
  return (
    <div style={{ overflowX: "auto" }}>
      <table className="cop-table">
        <thead><tr><th>Melhor momento</th><th>Nadir</th><th>Sol</th><th></th></tr></thead>
        <tbody>
          {passes.map((p) => (
            <tr key={p.inicio} title={p.observacao}>
              <td>{fmtTime(p.melhor_momento)}</td>
              <td>{p.distancia_nadir_km.toFixed(0)} km</td>
              <td>{p.elevacao_sol.toFixed(0)}°</td>
              <td>{p.imagem_util ? "imagem útil" : <span className="muted">{p.observacao || "—"}</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SatView({ ctx, id, close }: { ctx: CopCtx; id: string; close: ReactNode }) {
  const s = ctx.sats.find((x) => x.id === id);
  const [target, setTarget] = useState("centro");
  const [passes, setPasses] = useState<Pass[]>();
  const [error, setError] = useState<string>();
  useEffect(() => { setPasses(undefined); setError(undefined); }, [id]);
  if (!s) return <><Header title={id} close={close} /><span className="muted">Satélite sem posição calculada.</span></>;
  const myAreas = ctx.areas.filter((a) => a.kind !== "referencia");
  const compute = async () => {
    setError(undefined);
    try {
      let params: { lat?: number; lon?: number; area?: number; horas: number } = { horas: 48 };
      if (target === "centro") {
        const c = ctx.center();
        if (!c) throw new Error("Aponte o centro da tela para a Terra.");
        params = { ...params, lon: c[0], lat: c[1] };
      } else params = { ...params, area: Number(target) };
      setPasses((await cop.passes(s.norad, params)).passagens);
    } catch (e) { setError(msg(e)); }
  };
  return (
    <>
      <Header title={s.label} sub={[s.operador, s.tipo].filter(Boolean).join(" · ")} close={close} />
      {s.aviso && <div className="error-box">{s.aviso}</div>}
      <Kv rows={[
        ["NORAD", s.norad], ["Sensor", s.sensor], ["Faixa imageada", s.faixa_km ? `${s.faixa_km} km` : undefined],
        ["Posição", fmtCoord(s.lat, s.lon)], ["Altitude", `${s.alt_km.toLocaleString("pt-BR")} km`],
        ["Velocidade", `${s.vel_kms} km/s`], ["Elementos", `${s.idade_elementos_dias} dia(s)`],
      ]} />
      <span className="muted small">Posição propagada com SGP4 a partir dos elementos públicos do CelesTrak (erro típico de alguns km).</span>
      <h4>Próximas passagens (48 h)</h4>
      <div className="cop-row" style={{ flexWrap: "nowrap" }}>
        <select value={target} onChange={(e) => setTarget(e.target.value)} aria-label="Alvo das passagens">
          <option value="centro">Centro da tela</option>
          {myAreas.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
        <button className="btn btn-sm btn-primary" onClick={compute}>Calcular</button>
      </div>
      {error && <div className="error-box">{error}</div>}
      {passes && <PassesTable passes={passes} />}
    </>
  );
}

function AreaView({ ctx, id, close }: { ctx: CopCtx; id: number; close: ReactNode }) {
  const a = ctx.areas.find((x) => x.id === id);
  const [content, setContent] = useState<Awaited<ReturnType<typeof cop.areaContent>>>();
  const [error, setError] = useState<string>();
  const [sat, setSat] = useState<number>();
  const [passes, setPasses] = useState<Pass[]>();
  useEffect(() => {
    setContent(undefined); setPasses(undefined); setError(undefined);
    cop.areaContent(id).then(setContent).catch((e) => setError(msg(e)));
  }, [id]);
  if (!a) return <><Header title={`Área ${id}`} close={close} /><span className="muted">Área não carregada.</span></>;
  const rules = Object.entries(a.rules).filter(([k]) => !["entity_id", "fonte"].includes(k));
  return (
    <>
      <Header title={a.name} sub={`${AREA_KIND[a.kind]} · ${a.area_km2.toLocaleString("pt-BR")} km²`} close={close} />
      <Marks markings={a.markings} />
      <Kv rows={[
        ...rules.map(([k, v]) => [k.replace(/_/g, " "), Array.isArray(v) ? v.join(", ") : String(v)] as [string, ReactNode]),
        ["Criada por", a.created_by],
        ["Fonte", a.rules.fonte ? String(a.rules.fonte) : undefined],
      ]} />
      <div className="cop-row">
        <button className="btn btn-sm" onClick={() => ctx.flyToBox(a.bbox)}>Enquadrar</button>
        {typeof a.rules.entity_id === "string" &&
          <Link className="btn btn-sm" to={`/entity/${encodeURIComponent(a.rules.entity_id)}`}>Abrir ficha</Link>}
        {ctx.canAnalyze && a.kind !== "referencia" && (
          <button className="btn btn-sm btn-danger" onClick={async () => {
            if (!confirm(`Apagar a área "${a.name}"? Os alertas já gerados continuam no histórico.`)) return;
            await cop.deleteArea(a.id); ctx.select(null); ctx.reload.areas();
          }}>Apagar</button>
        )}
      </div>
      {error && <div className="error-box">{error}</div>}
      {content && (
        <>
          <h4>O que há dentro</h4>
          <Kv rows={[
            ...Object.entries(content.eventos_por_tipo).map(([k, n]) => [EVENT_LABEL[k] ?? k, n] as [string, ReactNode]),
            ["Trilhas agora", content.trilhas.length],
            ["Cadastros", content.entidades.length],
          ]} />
          {content.trilhas.length > 0 && (
            <div className="cop-list">
              {content.trilhas.slice(0, 20).map((t) => (
                <button key={t.id} className="cop-item" onClick={() => ctx.select({ kind: "track", id: t.id }, true)}>
                  <strong>{trackLabel(t)}</strong><span className="meta">{KIND_LABEL[t.kind]} · {fmtAgo(t.t, ctx.t)}</span>
                </button>
              ))}
            </div>
          )}
          {content.entidades.length > 0 && (
            <div className="cop-list" style={{ gap: 2 }}>
              {content.entidades.slice(0, 25).map((e) => (
                <Link key={e.id} to={`/entity/${encodeURIComponent(e.id)}`} className="small">{e.name} <span className="muted">· {e.type}</span></Link>
              ))}
            </div>
          )}
        </>
      )}
      <h4>Quando um satélite passa aqui</h4>
      <div className="cop-row" style={{ flexWrap: "nowrap" }}>
        <select value={sat ?? ""} onChange={(e) => setSat(Number(e.target.value) || undefined)} aria-label="Satélite">
          <option value="">Escolha um satélite</option>
          {ctx.sats.map((s) => <option key={s.norad} value={s.norad}>{s.label}</option>)}
        </select>
        <button className="btn btn-sm btn-primary" disabled={!sat} onClick={async () => {
          try { setPasses((await cop.passes(sat!, { area: a.id, horas: 72 })).passagens); } catch (e) { setError(msg(e)); }
        }}>Calcular</button>
      </div>
      {passes && <PassesTable passes={passes} />}
    </>
  );
}

function EventView({ ctx, id, close }: { ctx: CopCtx; id: string; close: ReactNode }) {
  const f = ctx.events?.features.find((x) => String(x.id) === id);
  if (!f) return <><Header title={id} close={close} /><span className="muted">Evento fora do período exibido.</span></>;
  const p = f.properties as Record<string, unknown>;
  const areas = Array.isArray(p.areas) ? (p.areas as { name?: string; camada?: string }[]) : [];
  return (
    <>
      <Header title={String(p.title ?? id)} sub={`${EVENT_LABEL[String(p.kind)] ?? p.kind} · ${fmtTime(String(p.at))}`} close={close} />
      <Kv rows={plain(Object.fromEntries(Object.entries(p).filter(([k]) => !["title", "kind", "at", "url", "areas"].includes(k))))} />
      {areas.length > 0 && <>
        <h4>Sobreposição com áreas</h4>
        {areas.map((a, i) => <span key={i} className="small">{a.name} <span className="muted">{a.camada?.replace(/_/g, " ")}</span></span>)}
      </>}
      {typeof p.url === "string" && p.url && <a href={p.url} target="_blank" rel="noreferrer">Ver na fonte</a>}
    </>
  );
}

// --------------------------------------------------------------------------- alertas
function AlertList({ ctx, items }: { ctx: CopCtx; items: Alert[] }) {
  return (
    <div className="cop-list">
      {items.map((a) => (
        <button key={a.id} className={`cop-item ${a.severity} ${ctx.selection?.kind === "alert" && ctx.selection.id === String(a.id) ? "sel" : ""}`}
          onClick={() => ctx.select({ kind: "alert", id: String(a.id) }, true)}>
          <strong>{a.title}</strong>
          <span className="meta">
            <span>{ALERT_LABEL[a.kind] ?? a.kind}</span><span>{SEVERITY[a.severity]}</span>
            <span>{ALERT_STATUS[a.status]}</span><span>{fmtAgo(a.at)}</span>
            {a.simulated && <span className="cop-mark sim">EXERCÍCIO</span>}
          </span>
        </button>
      ))}
    </div>
  );
}

function AlertsTab({ ctx }: { ctx: CopCtx }) {
  const [sev, setSev] = useState("");
  const [kind, setKind] = useState("");
  const kinds = [...new Set(ctx.alerts.map((a) => a.kind))];
  const items = ctx.alerts.filter((a) => (!sev || a.severity === sev) && (!kind || a.kind === kind));
  return (
    <>
      <div className="cop-row" style={{ flexWrap: "nowrap" }}>
        <select value={sev} onChange={(e) => setSev(e.target.value)} aria-label="Severidade">
          <option value="">Todas as severidades</option>
          {Object.entries(SEVERITY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Tipo">
          <option value="">Todos os tipos</option>
          {kinds.map((k) => <option key={k} value={k}>{ALERT_LABEL[k] ?? k}</option>)}
        </select>
      </div>
      <span className="muted small">{items.length} alerta(s) novos ou em análise. Alertas fechados ficam no histórico.</span>
      <AlertList ctx={ctx} items={items} />
    </>
  );
}

function AlertView({ ctx, id, close }: { ctx: CopCtx; id: number; close: ReactNode }) {
  const a = ctx.alerts.find((x) => x.id === id);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string>();
  if (!a) return <><Header title={`Alerta ${id}`} close={close} /><span className="muted">Alerta já fechado ou fora da lista.</span></>;
  const act = async (status: Alert["status"]) => {
    setError(undefined);
    try {
      const upd = await cop.updateAlert(a.id, { status, version: a.version, note });
      setNote("");
      ctx.setAlerts((prev) => prev.map((x) => (x.id === upd.id ? upd : x)).filter((x) => x.status === "novo" || x.status === "em_analise"));
      if (status === "resolvido" || status === "descartado") ctx.select(null);
    } catch (e) {
      setError(msg(e));
      ctx.reload.alerts();
    }
  };
  return (
    <>
      <Header title={a.title} sub={`${ALERT_LABEL[a.kind] ?? a.kind} · severidade ${SEVERITY[a.severity].toLowerCase()}`} close={close} />
      <Marks markings={a.markings} simulated={a.simulated} />
      <p style={{ margin: 0 }}>{a.body}</p>
      <Kv rows={[
        ["Quando", fmtTime(a.at)], ["Situação", ALERT_STATUS[a.status]], ["Responsável", a.assignee ?? undefined],
        ["Local", a.lat != null && a.lon != null ? fmtCoord(a.lat, a.lon) : undefined],
      ]} />
      {a.track_ids.length > 0 && (
        <div className="cop-row">
          {a.track_ids.map((tid) => (
            <button key={tid} className="btn btn-sm" onClick={() => ctx.select({ kind: "track", id: tid }, true)}>
              {ctx.tracks.get(tid) ? trackLabel(ctx.tracks.get(tid)!) : tid}
            </button>
          ))}
          {a.aoi_id != null && <button className="btn btn-sm" onClick={() => ctx.select({ kind: "area", id: String(a.aoi_id) }, true)}>Área</button>}
        </div>
      )}
      {ctx.canAnalyze && (
        <>
          <textarea rows={2} placeholder="Nota (obrigatória para resolver ou descartar)" value={note} onChange={(e) => setNote(e.target.value)} />
          <div className="cop-row">
            {a.status === "novo" && <button className="btn btn-sm btn-primary" onClick={() => act("em_analise")}>Assumir análise</button>}
            <button className="btn btn-sm" disabled={!note.trim()} onClick={() => act("resolvido")}>Resolver</button>
            <button className="btn btn-sm" disabled={!note.trim()} onClick={() => act("descartado")}>Descartar</button>
          </div>
        </>
      )}
      {error && <div className="error-box">{error}</div>}
      {a.history.length > 0 && <>
        <h4>Histórico</h4>
        {a.history.map((h, i) => (
          <span key={i} className="small"><span className="muted">{fmtTime(h.em)} · {h.por}</span> {h.acao}{h.nota ? `: ${h.nota}` : ""}</span>
        ))}
      </>}
    </>
  );
}

// --------------------------------------------------------------------------- rotas
function RoutesTab({ ctx }: { ctx: CopCtx }) {
  return (
    <>
      {ctx.canAnalyze && (
        <button className="btn btn-sm btn-primary" onClick={ctx.startRoute}>Traçar nova rota (R)</button>
      )}
      <span className="muted small">
        Uma rota passa por rascunho, revisão por outra pessoa, aprovação e execução. A análise cruza o corredor com áreas,
        focos de calor, alertas DETER, sismos e tráfego.
      </span>
      <div className="cop-list">
        {ctx.routes.map((r) => (
          <button key={r.id} className={`cop-item ${ctx.selection?.kind === "route" && ctx.selection.id === String(r.id) ? "sel" : ""}`}
            onClick={() => ctx.select({ kind: "route", id: String(r.id) }, true)}>
            <strong>{r.name}</strong>
            <span className="meta">
              <span>{MODE_LABEL[r.mode]}</span><span>{ROUTE_STATUS[r.status]}</span>
              {r.analysis && <span>{r.analysis.distancia_km.toFixed(0)} km · {r.analysis.duracao_h.toFixed(1)} h</span>}
              {r.analysis?.areas.some((x) => x.kind === "exclusao") && <span style={{ color: "#fca5a5" }}>cruza exclusão</span>}
            </span>
          </button>
        ))}
        {!ctx.routes.length && <span className="muted">Nenhuma rota ainda.</span>}
      </div>
    </>
  );
}

function RouteView({ ctx, id, close }: { ctx: CopCtx; id: number; close: ReactNode }) {
  const r = ctx.routes.find((x) => x.id === id);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string>();
  if (!r) return <><Header title={`Rota ${id}`} close={close} /><span className="muted">Rota não carregada.</span></>;
  const an = r.analysis;
  const move = async (status: Route["status"]) => {
    setError(undefined);
    try { await cop.transition(r.id, { status, version: r.version, note }); setNote(""); ctx.reload.routes(); } catch (e) { setError(msg(e)); }
  };
  return (
    <>
      <Header title={r.name} sub={`${MODE_LABEL[r.mode]} · ${ROUTE_STATUS[r.status]} · versão ${r.version}`} close={close} />
      <Marks markings={r.markings} />
      {an && (
        <Kv rows={[
          ["Distância", `${an.distancia_km.toFixed(1)} km`], ["Duração", `${an.duracao_h.toFixed(1)} h a ${r.speed_kmh} km/h`],
          ["Partida", fmtTime(an.partida)], ["Chegada", fmtTime(an.chegada)], ["Corredor", `${r.buffer_km} km de cada lado`],
          ["Planejado agora", ctx.plannedAt ? `${fmtCoord(ctx.plannedAt.lat, ctx.plannedAt.lon)} · ${ctx.plannedAt.fase}` : undefined],
          ["Criada por", r.created_by], ["Revisada por", r.reviewed_by ?? undefined],
        ]} />
      )}
      {an && an.areas.length > 0 && <>
        <h4>Áreas cruzadas</h4>
        {an.areas.map((x) => (
          <button key={x.id} className={`cop-item ${x.severidade}`} onClick={() => ctx.select({ kind: "area", id: String(x.id) }, true)}>
            <strong>{x.name}</strong><span className="meta">{AREA_KIND[x.kind as Area["kind"]] ?? x.kind}</span>
          </button>
        ))}
      </>}
      {an && an.ameacas.length > 0 && <>
        <h4>Perigos no corredor</h4>
        <Kv rows={Object.entries(an.ameacas_por_tipo).map(([k, n]) => [EVENT_LABEL[k] ?? k, n] as [string, ReactNode])} />
        <div className="cop-list">
          {an.ameacas.slice(0, 8).map((h) => (
            <button key={h.id} className="cop-item" onClick={() => ctx.flyTo(h.lon, h.lat, 150_000)}>
              <strong>{h.title}</strong><span className="meta">{h.distancia_km.toFixed(1)} km da rota · {fmtTime(h.at)}</span>
            </button>
          ))}
        </div>
      </>}
      {an && an.trafego.length > 0 && <span className="small">{an.trafego.length} objeto(s) em tráfego no corredor agora.</span>}
      {an && an.alertas_abertos.length > 0 && <span className="small" style={{ color: "#fcd34d" }}>{an.alertas_abertos.length} alerta(s) aberto(s) no corredor.</span>}
      {an?.observacao && <span className="muted small">{an.observacao}</span>}
      {an && (
        <>
          <h4>Pernas</h4>
          <table className="cop-table">
            <thead><tr><th>Trecho</th><th>km</th><th>Rumo</th><th>Chegada</th></tr></thead>
            <tbody>{an.pernas.map((p, i) => (
              <tr key={i}><td>{p.de} → {p.para}</td><td>{p.distancia_km.toFixed(0)}</td><td>{p.rumo.toFixed(0)}°</td><td>{fmtTime(p.chegada)}</td></tr>
            ))}</tbody>
          </table>
        </>
      )}
      {ctx.canAnalyze && NEXT_STATUS[r.status].length > 0 && (
        <>
          <h4>Mudar situação</h4>
          <textarea rows={2} placeholder="Justificativa (registrada no histórico)" value={note} onChange={(e) => setNote(e.target.value)} />
          <div className="cop-row">
            {NEXT_STATUS[r.status].map((s) => (
              <button key={s} className={`btn btn-sm ${s === "aprovada" || s === "executando" ? "btn-primary" : ""}`} onClick={() => move(s)}>
                {ROUTE_STATUS[s]}
              </button>
            ))}
          </div>
          <span className="muted small">A aprovação precisa ser feita por pessoa diferente de quem criou a rota.</span>
        </>
      )}
      {error && <div className="error-box">{error}</div>}
      {r.history.length > 0 && <>
        <h4>Histórico</h4>
        {r.history.map((h, i) => (
          <span key={i} className="small"><span className="muted">{fmtTime(h.em)} · {h.por}</span> {h.acao}{h.nota ? `: ${h.nota}` : ""}</span>
        ))}
      </>}
    </>
  );
}

// --------------------------------------------------------------------------- formulários de criação
function NewArea({ ctx, points }: { ctx: CopCtx; points: [number, number][] }) {
  const [name, setName] = useState("");
  const [kind, setKind] = useState<Area["kind"]>("geocerca");
  const [types, setTypes] = useState<string[]>(["aeronave", "embarcacao"]);
  const [entry, setEntry] = useState(true);
  const [exit, setExit] = useState(false);
  const [dwell, setDwell] = useState("");
  const [env, setEnv] = useState(false);
  const [marks, setMarks] = useState("");
  const [error, setError] = useState<string>();
  const save = async () => {
    setError(undefined);
    const rules: Record<string, unknown> = {};
    if (kind !== "aoi") Object.assign(rules, { tipos: types, alertar_entrada: entry, alertar_saida: exit });
    if (kind !== "aoi" && Number(dwell) > 0) rules.permanencia_min = Number(dwell);
    if (kind !== "exclusao" && env) rules.ambiental = true;
    try {
      const area = await cop.saveArea({
        name, kind, rules, markings: marks.split(",").map((m) => m.trim().toUpperCase()).filter(Boolean),
        geometry: { type: "Polygon", coordinates: [[...points, points[0]]] },
      });
      ctx.clearPending();
      ctx.reload.areas();
      ctx.select({ kind: "area", id: String(area.id) });
    } catch (e) { setError(msg(e)); }
  };
  return (
    <>
      <div className="cop-title">Nova área ({points.length} vértices)</div>
      <label>Nome<input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="Ex.: Foz do Amazonas, setor norte" /></label>
      <label>Tipo
        <select value={kind} onChange={(e) => setKind(e.target.value as Area["kind"])}>
          <option value="geocerca">Geocerca: avisa entrada, saída e permanência</option>
          <option value="exclusao">Área de exclusão: entrada é alerta alto</option>
          <option value="aoi">Área de interesse: só acompanha</option>
        </select>
      </label>
      {kind !== "aoi" && (
        <>
          <span className="muted small">Vigiar</span>
          <div className="cop-row">
            {["aeronave", "embarcacao", "unidade", "veiculo"].map((k) => (
              <label key={k} className="check">
                <input type="checkbox" checked={types.includes(k)}
                  onChange={() => setTypes((x) => (x.includes(k) ? x.filter((y) => y !== k) : [...x, k]))} />
                {KIND_LABEL[k]}
              </label>
            ))}
          </div>
          <label className="check"><input type="checkbox" checked={entry} onChange={() => setEntry(!entry)} /> Alertar na entrada</label>
          <label className="check"><input type="checkbox" checked={exit} onChange={() => setExit(!exit)} /> Alertar na saída</label>
          <label>Alertar permanência acima de (min)<input type="number" min={0} value={dwell} onChange={(e) => setDwell(e.target.value)} placeholder="sem regra" /></label>
        </>
      )}
      {kind !== "exclusao" && (
        <label className="check"><input type="checkbox" checked={env} onChange={() => setEnv(!env)} /> Cruzar com focos de calor e DETER</label>
      )}
      <label>Marcações de acesso (opcional)<input value={marks} onChange={(e) => setMarks(e.target.value)} placeholder="Ex.: RESERVADO, DEFESA" /></label>
      {error && <div className="error-box">{error}</div>}
      <div className="cop-row">
        <button className="btn btn-primary btn-sm" disabled={name.trim().length < 2} onClick={save}>Salvar área</button>
        <button className="btn btn-sm" onClick={ctx.clearPending}>Cancelar</button>
      </div>
    </>
  );
}

const DEFAULT_SPEED: Record<Route["mode"], number> = { aereo: 750, maritimo: 22, fluvial: 15, terrestre: 60 };

function NewRoute({ ctx, points }: { ctx: CopCtx; points: [number, number][] }) {
  const [name, setName] = useState("");
  const [mode, setMode] = useState<Route["mode"]>("aereo");
  const [speed, setSpeed] = useState("");
  const [departure, setDeparture] = useState(() => {
    const d = new Date(Date.now() + 3_600_000);
    d.setMinutes(0, 0, 0);
    return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  });
  const [buffer, setBuffer] = useState("10");
  const [wps, setWps] = useState(() => points.map((p, i) => ({ lon: p[0], lat: p[1], nome: i === 0 ? "Partida" : i === points.length - 1 ? "Destino" : `P${i + 1}`, permanencia_min: 0 })));
  const [error, setError] = useState<string>();
  const save = async () => {
    setError(undefined);
    try {
      const r = await cop.saveRoute({
        name, mode, waypoints: wps, speed_kmh: Number(speed) || undefined, buffer_km: Number(buffer) || 10,
        departure: departure ? new Date(departure).toISOString() : undefined,
      });
      ctx.clearPending();
      ctx.reload.routes();
      ctx.select({ kind: "route", id: String(r.id) });
    } catch (e) { setError(msg(e)); }
  };
  return (
    <>
      <div className="cop-title">Nova rota · {pathKm(points).toFixed(0)} km</div>
      <label>Nome<input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="Ex.: Ressuprimento Tefé" /></label>
      <div className="cop-row" style={{ flexWrap: "nowrap" }}>
        <label style={{ flex: 1 }}>Modal
          <select value={mode} onChange={(e) => setMode(e.target.value as Route["mode"])}>
            {Object.entries(MODE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <label style={{ flex: 1 }}>Velocidade (km/h)
          <input type="number" min={1} value={speed} onChange={(e) => setSpeed(e.target.value)} placeholder={String(DEFAULT_SPEED[mode])} />
        </label>
      </div>
      <div className="cop-row" style={{ flexWrap: "nowrap" }}>
        <label style={{ flex: 2 }}>Partida<input type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} /></label>
        <label style={{ flex: 1 }}>Corredor (km)<input type="number" min={1} max={500} value={buffer} onChange={(e) => setBuffer(e.target.value)} /></label>
      </div>
      <h4>Pontos</h4>
      {wps.map((w, i) => (
        <div key={i} className="cop-row" style={{ flexWrap: "nowrap" }}>
          <input value={w.nome} aria-label={`Nome do ponto ${i + 1}`}
            onChange={(e) => setWps((x) => x.map((y, j) => (j === i ? { ...y, nome: e.target.value } : y)))} />
          <input type="number" min={0} style={{ width: 90 }} value={w.permanencia_min || ""} placeholder="parada min"
            aria-label={`Parada no ponto ${i + 1} em minutos`}
            onChange={(e) => setWps((x) => x.map((y, j) => (j === i ? { ...y, permanencia_min: Number(e.target.value) || 0 } : y)))} />
        </div>
      ))}
      {error && <div className="error-box">{error}</div>}
      <div className="cop-row">
        <button className="btn btn-primary btn-sm" disabled={name.trim().length < 2} onClick={save}>Salvar e analisar</button>
        <button className="btn btn-sm" onClick={ctx.clearPending}>Cancelar</button>
      </div>
    </>
  );
}
