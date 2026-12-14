import { useEffect, useMemo, useRef, useState } from "react";
import { Minus, Plus, RotateCcw, Pause, Play } from "lucide-react";
import { num, type NodeId, type Choice, type Study } from "../lib/distribution";

const sites = [
  { key: "canoas", city: "4304606", pos: [-51.18, -29.92], dx: 20, dy: 0 },
  { key: "caxias", city: "4305108", pos: [-51.18, -29.17], dx: 20, dy: -6 },
  { key: "santa_cruz", city: "4316808", pos: [-52.43, -29.72], dx: -59, dy: -62 },
] as const;
const xy = ([lon, lat]: readonly number[]) => [(lon + 52.96) * 238, (-28.84 - lat) * 274];
const clamp = (n: number, min: number, max: number) => Math.max(min, Math.min(n, max));
const start = { x: 0, y: 0, k: 1 };

function Municipalities() {
  const [paths, setPaths] = useState<{ id: string; path: string }[]>();
  useEffect(() => {
    const ctrl = new AbortController();
    fetch("/municipios/RS.geojson", { signal: ctrl.signal })
      .then((r) => r.json())
      .then((fc: GeoJSON.FeatureCollection<GeoJSON.Polygon | GeoJSON.MultiPolygon>) => {
        const items = fc.features.flatMap(({ geometry: g, properties }) => {
          const polys = g.type === "Polygon" ? [g.coordinates] : g.coordinates;
          const rings = polys.flat().map((ring) => ring.map(xy));
          if (!rings.some((ring) => ring.some(([x, y]) => x > -150 && x < 800 && y > -140 && y < 490))) return [];
          return [{ id: String(properties?.id), path: rings.map((r) =>
            "M" + r.map(([x, y]) => x.toFixed(1) + "," + y.toFixed(1)).join("L") + "Z").join("") }];
        });
        setPaths(items);
      }).catch(() => { if (!ctrl.signal.aborted) setPaths([]); });
    return () => ctrl.abort();
  }, []);
  return <>
    {paths?.map(({ id, path }) => <path key={id} d={path} fillRule="evenodd" stroke="#3b515c" strokeWidth=".65"
      fill={id === sites[0].city ? "#834534" : sites.some((s) => s.city === id) ? "#17584f" : "#1b333e"} />)}
    {paths && !paths.length && <text x="34" y="40" fill="white">Limites municipais indisponíveis</text>}
  </>;
}

export function DistributionMap({ study, plan, hour, setHour }: {
  study: Study; plan: Choice; hour: number; setHour: (t: number) => void;
}) {
  const [chosen, choose] = useState<NodeId>("canoas");
  const [playing, play] = useState(false);
  const [view, setView] = useState(start);
  const pointer = useRef<{ x: number; y: number } | null>(null);
  const layer = useMemo(() => <Municipalities />, []);
  const { parametros: p, centros, horizonte_h: end } = study;
  const point = plan.serie[hour];
  const running = hour >= p.parada_h && p.parada_h < end;
  const hub = centros[chosen];
  useEffect(() => {
    if (!playing) return;
    if (hour >= end) { play(false); return; }
    const timer = setTimeout(() => setHour(hour + 1), 290);
    return () => clearTimeout(timer);
  }, [playing, hour, end, setHour]);

  function scale(step: number) {
    setView((v) => ({ ...v, k: clamp(v.k + step, 1, 3) }));
  }
  const cx = 320 - view.x;
  const cy = 183 - view.y;
  const active = (key: NodeId) => key === "canoas" || plan.id === "rede" ||
    (key === "caxias" ? plan.id === "serra" : plan.id === "vale");
  const background = plan.serie.map((s) => s.hora * 10 + "," + (52 - s.entregues / p.pedidos * 48)).join(" ");
  return <div className="dc-map">
    <div className="dc-map-header"><span>RS · {plan.nome}</span><b>+{hour} h</b></div>
    <div className="dc-map-canvas">
      <svg className="dc-drawing" viewBox={[cx - 320 / view.k, cy - 183 / view.k, 640 / view.k, 366 / view.k].join(" ")}
        aria-label="Centros fictícios no Rio Grande do Sul" onPointerDown={(e) => {
          if (e.button || (e.target as Element).closest("[role='button']")) return;
          e.currentTarget.setPointerCapture(e.pointerId);
          pointer.current = { x: e.clientX, y: e.clientY };
        }}
        onLostPointerCapture={() => { pointer.current = null; }}
        onPointerMove={(e) => {
          if (!pointer.current || !e.currentTarget.hasPointerCapture(e.pointerId)) return;
          const factor = 640 / (e.currentTarget.clientWidth * view.k);
          const x = (e.clientX - pointer.current.x) * factor, y = (e.clientY - pointer.current.y) * factor;
          pointer.current = { x: e.clientX, y: e.clientY };
          setView((v) => ({ ...v, x: clamp(v.x + x, -260, 260), y: clamp(v.y + y, -147, 147) }));
        }}>
        {layer}
        <text x="43" y="63" className="dc-place">RIO GRANDE DO SUL</text>
        {sites.slice(1).map((s) => {
          const [x, y] = xy(s.pos);
          const [tx, ty] = xy(sites[0].pos);
          return <path key={s.key} d={`M${x} ${y}Q${(x + tx) / 2 - 74} ${(y + ty) / 2 - 50} ${tx} ${ty}`}
            stroke={active(s.key) ? "#5bd7bd" : "#6a7c86"} strokeWidth={active(s.key) ? 2 : 1} strokeDasharray="6 6" fill="none" />;
        })}
        {sites.map((s) => {
          const [x, y] = xy(s.pos);
          const node = centros[s.key];
          const closed = s.key === "canoas" && !running;
          const color = closed ? "#ff975e" : active(s.key) ? "#59dfc0" : "#9eaeb7";
          const desc = closed ? "Parada simulada" : !node.disponivel || !node.estoque ? "Indisponível"
            : active(s.key) ? num(point.por_cd[s.key]) + " entregues" : "Fora do plano";
          return <g key={s.key} transform={`translate(${x},${y}) scale(${1 / Math.sqrt(view.k)})`} className="dc-site"
            role="button" aria-label={node.nome + " · " + desc} aria-pressed={chosen === s.key} tabIndex={0}
            onClick={() => choose(s.key)} onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(s.key); }
            }}>
            <circle r="15" fill={color} fillOpacity=".18" stroke={chosen === s.key ? color : "none"} />
            <circle r="7" fill={color} stroke="#0e1b26" strokeWidth="2" />
            <g transform={`translate(${s.dx},${s.dy - 12})`}>
              <rect width="158" height="48" rx="5" fill="#0b1821" opacity=".96" stroke={chosen === s.key ? color : "#415763"} />
              <text x="10" y="19" fontSize="15" fontWeight="600" fill="#fff">{node.nome}</text>
              <text x="10" y="37" fontSize="13" fill={color}>{desc}</text>
            </g>
          </g>;
        })}
      </svg>
      <div className="dc-map-tools">
        <button title="Ampliar mapa" onClick={() => scale(.5)}><Plus /></button>
        <button title="Reduzir mapa" onClick={() => scale(-.5)}><Minus /></button>
        <button title="Restaurar mapa" onClick={() => setView(start)}><RotateCcw /></button>
      </div>
      <small>Vínculos entre centros · sem indicação de rotas</small>
    </div>
    <div className="dc-node">
      <b>{hub.nome}</b>
      <span>{!hub.disponivel || !hub.estoque ? "Apoio indisponível" : `${hub.capacidade} pedidos/h · ${hub.transito_h} h de viagem · ${num(hub.estoque)} em estoque inicial`}</span>
    </div>
    <div className="dc-clock">
      <div className="dc-map-counts">
        <div><strong>{num(point.entregues)}</strong> entregues</div>
        <div><strong>{num(point.em_transito)}</strong> em trânsito</div>
        <div><strong>{num(point.sem_expedir)}</strong> a expedir</div>
      </div>
      <div className="dc-scrub">
        <button title={playing ? "Pausar exercício" : "Reproduzir exercício"} onClick={() => {
          if (!playing && hour === end) setHour(0);
          play(!playing);
        }}>{playing ? <Pause /> : <Play />}</button>
        <div>
          <svg viewBox="0 0 720 56" preserveAspectRatio="none" aria-label="Entregas acumuladas">
            <polygon fill="#185344" points={`0,56 ${background} 720,56`} />
            <polyline fill="none" stroke="#70d9c1" strokeWidth="2" points={background} />
            <path d="M240 0V56" stroke="#ffd18d" strokeDasharray="4 3" strokeWidth="2" />
            <path d={`M${hour * 10} 0V56`} stroke="white" strokeWidth="3" />
          </svg>
          <input type="range" aria-label="Hora da simulação" min={0} max={end} value={hour}
            onChange={(e) => { play(false); setHour(+e.target.value); }} />
          <div className="dc-ticks">{[0, 24, 48, 72].map((h) =>
            <button key={h} onClick={() => { play(false); setHour(h); }}>{h === 24 ? "Prazo · 24 h" : "+" + h + " h"}</button>)}</div>
        </div>
      </div>
    </div>
  </div>;
}
