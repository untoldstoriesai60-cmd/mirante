import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Download, ExternalLink, Pause, Play, RefreshCw } from "lucide-react";
import {
  age, ageMinutes, buoyUrl, cities, compareLevels, csv, levelUrl, minute, ports, readBuoys, readLevels, readWeather, weatherUrl,
  type Buoy,
} from "../lib/coastal";
import "./coastal.css";

const format = (opts: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat("pt-BR", { timeZone: "America/Sao_Paulo", ...opts }).format;
const hour = format({ hour: "2-digit", minute: "2-digit" });
const clock = format({ hour: "2-digit", minute: "2-digit", second: "2-digit" });
const stamp = format({ day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const number = (value: number | null | undefined, unit: string, digits = 1) => value == null
  ? "—" : value.toFixed(digits).replace(".", ",") + " " + unit;
const iso = (t: number) => new Date(t).toISOString();
const signed = (value?: number) => (value && value > 0 ? "+" : "") + number(value, "cm");

interface Feed<T> {
  url: string;
  data?: T;
  received?: number;
  error?: string;
  pending?: boolean;
}

// Uma indisponibilidade de um provedor não interrompe os demais.
// A resposta anterior só pode permanecer visível se for da mesma estação e produto.
function useFeed<T>(url: string, round: number, parse: (body: unknown, now: number) => T) {
  const [state, set] = useState<Feed<T>>({ url });
  useEffect(() => {
    if (!round) return;
    const controller = new AbortController();
    let active = true;
    const timeout = window.setTimeout(() => controller.abort(), 15_000);
    set(old => ({ ...(old.url === url ? old : { url }), pending: true }));
    async function load() {
      try {
        const response = await fetch(url, {
          credentials: "omit", referrerPolicy: "no-referrer", cache: "no-store", signal: controller.signal,
        });
        if (!response.ok) throw Error("HTTP " + response.status);
        const body: unknown = await response.json();
        const received = Date.now();
        const data = parse(body, received);
        if (active) set({ url, received, data });
      } catch (e) {
        const error = controller.signal.aborted ? "Tempo de espera esgotado."
          : e instanceof TypeError ? "Fonte inacessível." : e instanceof Error ? e.message : "Falha na consulta.";
        if (active) set(old => ({ ...old, pending: false, error }));
      } finally {
        window.clearTimeout(timeout);
      }
    }
    void load();
    return () => { active = false; window.clearTimeout(timeout); controller.abort(); };
  }, [url, round]);
  return state.url === url ? state : { url } as Feed<T>;
}

function Source({ feed, name }: { feed: Feed<unknown>; name: string }) {
  return <div className="co-source">
    <a href={feed.url} target="_blank" rel="noreferrer">{name} <ExternalLink size={12}/></a>
    <span>{feed.pending ? "Consultando…" : feed.received ? "Consulta às " + clock(feed.received) : "Sem consulta"}</span>
    {feed.error && <strong role="status">{feed.error} {feed.data ? "Exibindo a última resposta válida." : "Sem dados."}</strong>}
  </div>;
}

function Freshness({ time, now, limit }: { time: number | null; now: number; limit: number }) {
  const late = !time || ageMinutes(time, now) >= limit;
  return <span className={late ? "co-late" : "co-ok"}>{late && time ? "Atraso · " : ""}{age(time, now)}</span>;
}

function save(name: string, rows: Parameters<typeof csv>[0]) {
  const link = document.createElement("a");
  link.download = "mirante-" + name + ".csv";
  link.href = URL.createObjectURL(new Blob([csv(rows)], { type: "text/csv;charset=utf-8" }));
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

type Pairs = ReturnType<typeof compareLevels>;

const TidePlot = memo(function TidePlot({ points, station, received }: { points: Pairs; station: string; received: number }) {
  const [hours, setHours] = useState(24);
  const [cursor, setCursor] = useState<number>();
  const [width, setWidth] = useState(650);
  const ref = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const observer = new ResizeObserver(entries => setWidth(Math.max(200, entries[0].contentRect.width)));
    observer.observe(ref.current!);
    return () => observer.disconnect();
  }, []);
  const latest = points[points.length - 1];
  const start = latest.time - hours * 60 * minute;
  const rows = points.filter(p => p.time >= start);
  const selected = rows.find(p => p.time === cursor) ?? latest;
  const values = rows.flatMap(r => r.expected === undefined ? [r.value] : [r.value, r.expected]);
  const low = Math.floor(Math.min(...values) * 10) / 10;
  const step = Math.max(0.05, Math.ceil((Math.max(...values) - low) * 5) / 20);
  const high = low + 4 * step;
  const left = 45, right = width - 18, base = 172;
  const x = (t: number) => left + (t - start) / (latest.time - start) * (right - left);
  const y = (v: number) => base - (v - low) / (high - low) * (base - 12);
  function series(key: "value" | "expected") {
    return rows.map((r, i) => {
      const v = r[key];
      if (v === undefined) return "";
      const linked = i && rows[i - 1][key] !== undefined && r.time - rows[i - 1].time <= 6 * minute;
      return (linked ? "L" : "M") + x(r.time) + " " + y(v);
    }).join(" ");
  }
  const divisions = width > 520 ? 6 : 3;
  const download = () => save("mare-" + station, [
    ["estacao_noaa", "coleta_utc", "consulta_medida_utc", "medida_m_mllw", "previsao_m_mllw", "diferenca_cm", "qualidade", "flags"],
    ...rows.map(p => [station, iso(p.time), iso(received), p.value, p.expected,
      p.difference === undefined ? undefined : Number(p.difference.toFixed(2)), p.quality, p.flags]),
  ]);
  return <>
    <div className="co-row co-range">
      <span>{stamp(selected.time)} · {selected.quality}</span>
      <div className="co-switch">
        {[6, 12, 24].map(n => <button key={n} aria-pressed={hours === n} onClick={() => { setHours(n); setCursor(undefined); }}>{n} h</button>)}
      </div>
    </div>
    <dl className="co-values">
      <div><dt><i/>Medido</dt><dd>{number(selected.value, "m", 3)}</dd></div>
      <div><dt><i/>Previsto</dt><dd>{number(selected.expected, "m", 3)}</dd></div>
      <div><dt>Diferença</dt><dd>{signed(selected.difference)}</dd></div>
    </dl>
    <svg ref={ref} className="co-plot" width="100%" height="202" role="img"
      aria-label="Nível medido e previsto em metros. Use o controle abaixo para consultar cada horário."
      onPointerMove={e => {
        const t = start + (e.clientX - e.currentTarget.getBoundingClientRect().left - left) / (right - left) * (latest.time - start);
        setCursor(rows.reduce((a, b) => Math.abs(t - a.time) < Math.abs(t - b.time) ? a : b).time);
      }} onPointerLeave={() => setCursor(undefined)}>
      {Array.from({ length: 5 }, (_, i) => {
        const v = low + (high - low) * i / 4;
        return <g key={i}><path d={`M${left} ${y(v)}H${right}`} stroke="#dedede"/>
          <text x={left - 7} y={y(v) + 4} textAnchor="end">{number(v, "", 2)}</text></g>;
      })}
      {Array.from({ length: divisions + 1 }, (_, i) => {
        const t = start + i * (latest.time - start) / divisions;
        return <text key={i} x={x(t)} y={194} textAnchor="middle">{hour(t)}</text>;
      })}
      <path d={series("expected")} fill="none" stroke="#98632b" strokeDasharray="5 4" strokeWidth="1.9"/>
      <path d={series("value")} fill="none" stroke="#111" strokeWidth="2" strokeLinejoin="round"/>
      <path d={`M${x(selected.time)} 7V${base}`} stroke="#777"/>
      {selected.expected !== undefined && <circle cx={x(selected.time)} cy={y(selected.expected)} r="4" fill="#98632b"/>}
      <circle cx={x(selected.time)} cy={y(selected.value)} r="4" fill="black" stroke="white"/>
    </svg>
    <input type="range" className="co-seek" aria-label="Horário da medição" aria-valuetext={stamp(selected.time) + ", " + number(selected.value, "m", 3)}
      min={0} max={rows.length - 1} value={rows.indexOf(selected)}
      onChange={e => setCursor(rows[Number(e.target.value)] === latest ? undefined : rows[Number(e.target.value)].time)}/>
    <div className="co-row co-caption">
      <span>{rows.length} {rows.length === 1 ? "leitura" : "leituras"} · referência MLLW</span>
      {selected !== latest && <button className="co-text" onClick={() => setCursor(undefined)}>Voltar à última</button>}
      <button className="co-text" onClick={download}><Download size={14}/> Baixar série</button>
    </div>
  </>;
});

type Review = { at: number; note: string };
const reviewKey = (b: Buoy) => b.id + "/" + b.time;
type Entry = { at: number; station: string; time: number | null; message: string };

function Network({ feed, now, record }: { feed: Feed<Buoy[]>; now: number; record: (e: Entry) => void }) {
  const [limit, setLimit] = useState(90);
  const [onlyLate, setOnlyLate] = useState(false);
  const [reviews, setReviews] = useState<Record<string, Review>>({});
  const [editing, setEditing] = useState("");
  const [note, setNote] = useState("");
  const rows = feed.data ?? [];
  const isLate = (b: Buoy) => !b.time || ageMinutes(b.time, now) >= limit;
  const late = rows.filter(isLate);
  const visible = onlyLate ? late : rows;
  const pending = late.filter(b => !reviews[reviewKey(b)]).length;
  function exportNetwork() {
    save("boias", [
      ["id", "estacao", "local", "projeto", "ultimo_dado_utc", "consulta_utc", "exportacao_utc", "limite_min",
        "fora_do_limite", "conferido_utc", "nota", "fonte"],
      ...rows.map(b => {
        const review = reviews[reviewKey(b)];
        return [b.id, b.name, b.place, b.project, b.time ? iso(b.time) : "", iso(feed.received!), iso(Date.now()),
          limit, isLate(b) ? "Sim" : "Não", review ? iso(review.at) : "", review?.note, feed.url];
      }),
    ]);
  }
  return <section className="co-panel co-network">
    <div className="co-row">
      <div><h2>Boias fundeadas</h2>
        <p>PNBOIA e REMObs · Horário do último dado publicado por estação</p>
      </div>
      <div className="co-controls">
        <label className="inline">Atraso a partir de
          <select value={limit} onChange={e => setLimit(Number(e.target.value))}>
            {[15, 30, 60, 90, 120].map(n => <option key={n} value={n}>{n} min</option>)}
          </select>
        </label>
        <button className="btn btn-sm" disabled={!rows.length} onClick={exportNetwork}><Download size={15}/> CSV da rede</button>
      </div>
    </div>
    {rows.length > 0 && <>
      <div className="co-row co-network-status">
        <div>{rows.length} {rows.length === 1 ? "estação" : "estações"} &nbsp; / &nbsp; {late.length} em atraso ou sem horário &nbsp; / &nbsp; <strong>{pending} para conferir</strong></div>
        <label className="inline"><input type="checkbox" checked={onlyLate} onChange={e => setOnlyLate(e.target.checked)}/> Somente atrasos e lacunas</label>
      </div>
      <div className="co-list">
        <div className="co-grid co-grid-header" aria-hidden="true"><span>Estação</span><span>Local</span><span>Último dado</span><span>Idade</span><span>Conferência</span></div>
        {visible.map(b => {
          const key = reviewKey(b);
          const review = reviews[key];
          return <div className="co-entry" key={key}>
            <div className="co-grid">
              <strong>{b.name}</strong><span>{b.place}</span>
              <span>{b.time ? stamp(b.time) : "Sem horário"}</span>
              <Freshness time={b.time} now={now} limit={limit}/>
              <div>{review ? <span>Conferida às {clock(review.at)}</span> : isLate(b)
                ? <button className="co-text" aria-label={"Conferir " + b.name} onClick={() => { setEditing(key); setNote(""); }}>Conferir</button> : "—"}</div>
            </div>
            {review && <p className="co-note">{review.note}</p>}
            {editing === key && isLate(b) && <form className="co-form" onSubmit={event => {
              event.preventDefault();
              if (!note.trim()) return;
              const review = { at: Date.now(), note: note.trim() };
              setReviews(old => ({ ...old, [key]: review }));
              record({ at: review.at, station: b.name, time: b.time, message: "Conferência · " + review.note });
              setEditing("");
            }}>
              <label>Nota de conferência · {b.name}
                <input autoFocus maxLength={240} required value={note} onChange={event => setNote(event.target.value)}/>
              </label>
              <button className="btn btn-primary" disabled={!note.trim()}>Registrar</button>
              <button className="btn" type="button" onClick={() => setEditing("")}>Cancelar</button>
            </form>}
          </div>;
        })}
        {!visible.length && <p>Nenhuma estação fora do limite.</p>}
      </div>
      <p>Uma nova leitura reabre a conferência. As notas anteriores ficam no histórico desta sessão.</p>
    </>}
    <Source feed={feed} name="Catálogo público REMObs"/>
  </section>;
}

function History({ entries }: { entries: Entry[] }) {
  return <details className="co-help">
    <summary>Histórico desta sessão · {entries.length} {entries.length === 1 ? "registro" : "registros"}</summary>
    <div className="co-row">
      <p>Últimos 300 registros. Exporte antes de sair da tela.</p>
      <button className="btn btn-sm" disabled={!entries.length} onClick={() => save("historico", [
        ["registro_utc", "estacao", "ultimo_dado_utc", "evento"],
        ...entries.map(e => [iso(e.at), e.station, e.time ? iso(e.time) : "", e.message]),
      ])}><Download size={14}/> Exportar histórico</button>
    </div>
    <ol className="co-events">{entries.map((e, i) => <li key={i}>
      <time dateTime={iso(e.at)}>{clock(e.at)}</time><strong>{e.station}</strong>
      <span>{e.message}{e.time ? " · dado de " + stamp(e.time) : ""}</span>
    </li>)}</ol>
  </details>;
}

export default function Coastal({ start = true }: { start?: boolean }) {
  const [port, setPort] = useState("9755371");
  const [city, setCity] = useState("SBKP");
  const [now, setNow] = useState(Date.now);
  const [auto, setAuto] = useState(start);
  const [round, setRound] = useState(start ? 1 : 0);
  const [next, setNext] = useState(() => Date.now() + minute);

  function refresh() {
    setNext(Date.now() + minute);
    setRound(value => value + 1);
  }
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  useEffect(() => {
    if (auto && now >= next && !document.hidden) refresh();
  }, [auto, next, now]);

  const buoys = useFeed(buoyUrl, round, readBuoys);
  const weather = useFeed(weatherUrl(city), round, (body, t) => readWeather(body, city, t));
  const levels = useFeed(levelUrl(port), round, (body, t) => readLevels(body, port, t));
  const forecasts = useFeed(levelUrl(port, true), round, (body, t) => readLevels(body, port, t, true));
  const points = useMemo(() => compareLevels(levels.data ?? [], forecasts.data ?? []), [levels.data, forecasts.data]);
  const latest = points.at(-1);
  const feeds = [levels, forecasts, buoys, weather];
  const loading = feeds.some(s => s.pending);
  const errors = feeds.filter(s => s.error).length;
  const update = loading ? "Consultando…" : auto ? "Nova consulta em " + Math.max(0, Math.ceil((next - now) / 1000)) + " s" : "Automático pausado";
  const wx = weather.data;
  const [entries, setEntries] = useState<Entry[]>([]);
  const record = useCallback((entry: Entry) => setEntries(old => [entry, ...old].slice(0, 300)), []);
  const previous = useRef(new Map<string, string>());
  useEffect(() => {
    // A hora da consulta muda em toda requisição. Só registrar mudanças no conteúdo.
    function change(key: string, station: string, time: number | null, message: string) {
      const fingerprint = JSON.stringify([time, message]);
      if (previous.current.get(key) === fingerprint) return;
      previous.current.set(key, fingerprint);
      record({ at: Date.now(), station, time, message });
    }
    if (wx) change(city, cities[city as keyof typeof cities], wx.time,
      "Ar " + number(wx.temperature, "°C") + " · vento " + number(wx.wind, "km/h") + " · orvalho " + number(wx.dew, "°C"));
    if (latest) change(port, ports[port as keyof typeof ports], latest.time,
      "Nível observado " + number(latest.value, "m", 3) + " · " + latest.quality);
    for (const b of buoys.data ?? []) change("boia-" + b.id, b.name, b.time, b.time ? "Horário publicado" : "Sem horário");
    for (const source of [buoys, levels, forecasts, weather]) {
      if (source.pending) continue;
      if (source.error || previous.current.has(source.url)) {
        change(source.url, new URL(source.url).hostname, null, source.error || "Consulta restabelecida");
      }
    }
  }, [city, port, wx, latest, buoys, levels, forecasts, weather, record]);
  return <div className="co-page">
    <div className="co-row co-title">
      <div><h1>Monitor ambiental</h1><p>Horário de Brasília · {stamp(now)} · Cada fonte tem seu ritmo de atualização.</p></div>
      <div className="co-controls">
        <span className="co-update">{update}</span>
        <button className="btn" onClick={() => { if (!auto) refresh(); setAuto(!auto); }}>
          {auto ? <Pause size={14}/> : <Play size={14}/>}{auto ? "Pausar" : round ? "Retomar" : "Conectar"}
        </button>
        <button className="btn btn-primary" disabled={loading} onClick={refresh}><RefreshCw size={14}/> Atualizar</button>
      </div>
    </div>
    {!round && <p className="co-warning">As consultas externas estão pausadas. Conecte para consultar REMObs, NOAA e Iowa State a cada minuto, ou atualize uma única vez.</p>}
    {errors > 0 && <div className="co-warning" role="status">{errors === 1 ? "Uma das quatro consultas falhou." : errors + " das quatro consultas falharam."} Confira o horário da última resposta em cada seção.</div>}
    <div className="co-main">
      <section className="co-panel co-sea">
        <div className="co-row">
          <h2>Nível do mar</h2>
          <select aria-label="Estação maregráfica" value={port} onChange={e => setPort(e.target.value)}>
            {Object.entries(ports).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </select>
        </div>
        {latest && <p>Última medição às {hour(latest.time)} · <Freshness time={latest.time} now={now} limit={18}/></p>}
        {latest ? <TidePlot key={port} points={points} station={port} received={levels.received!}/> :
          <p className="co-empty">{levels.pending ? "Consultando marégrafo…" : "Sem observações disponíveis."}</p>}
        <Source feed={levels} name={"NOAA · observações " + port}/>
        <Source feed={forecasts} name="NOAA · previsão de maré"/>
      </section>
      <section className="co-panel co-weather">
        <h2>Tempo no Brasil</h2>
        <select aria-label="Estação meteorológica" value={city} onChange={e => setCity(e.target.value)}>
          {Object.entries(cities).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
        {wx ? <>
          <div className="co-weather-reading">
            <span>Temperatura do ar</span>
            <strong>{number(wx.temperature, "°C")}</strong>
            <div>{stamp(wx.time)} · <Freshness time={wx.time} now={now} limit={90}/></div>
          </div>
          <dl className="co-details">
            <div><dt>Vento</dt><dd>{number(wx.wind, "km/h")}</dd></div>
            <div><dt>Ponto de orvalho</dt><dd>{number(wx.dew, "°C")}</dd></div>
            <div><dt>Estação</dt><dd>{city}</dd></div>
          </dl>
        </> : <p className="co-empty">{weather.pending ? "Consultando estação…" : "Sem observações disponíveis."}</p>}
        <p>Observação da estação meteorológica. A publicação pode levar uma hora ou mais.</p>
        <Source feed={weather} name="Iowa State · IEM"/>
      </section>
    </div>
    <Network feed={buoys} now={now} record={record}/>
    <History entries={entries}/>
    <details className="co-help">
      <summary>Como interpretar as leituras e os atrasos</summary>
      <p>A aba visível consulta as fontes a cada 60 segundos. O horário da consulta indica quando o navegador recebeu uma resposta. A idade é calculada a partir do horário da medição e do relógio deste dispositivo.</p>
      <p>A NOAA publica o nível do mar em intervalos de seis minutos. A altura usa o nível médio das baixamares inferiores (MLLW) da estação. A diferença é o valor medido menos a previsão astronômica para o mesmo instante. Lacunas ficam em branco. Dados preliminares podem mudar.</p>
      <p>Os limites de 18 minutos para maré, 90 minutos para tempo e o limite ajustável das boias são critérios locais de revisão. Um atraso não comprova falha do equipamento. O catálogo de boias informa horários, sem altura de onda ou vento.</p>
      <p>Uso informativo. Consulte os boletins oficiais para decisões de segurança. <a href="https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html" target="_blank" rel="noreferrer">Qualidade NOAA</a> · <a href="https://www.marinha.mil.br/chm/dados-do-goos-brasil/pnboia" target="_blank" rel="noreferrer">PNBOIA</a></p>
    </details>
  </div>;
}
