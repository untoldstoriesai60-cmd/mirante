import { useRef, useState, type PointerEvent } from "react";
import { Columns2, GripVertical, Maximize, Minus, Plus, ScanLine } from "lucide-react";
import { type Area, type Scene, sceneTime } from "../lib/cop";

export const pct = (n?: number | null) => n == null ? "—" : n.toLocaleString("pt-BR", { maximumFractionDigits: 2 }) + "%";
export const day = (s: Scene) => new Date(s.data).toLocaleDateString("pt-BR", { day: "2-digit", month: "short" });
const initial = { zoom: 1, x: 0, y: 0 };

export function SceneComparison({ area, scene, reference }: { area: Area; scene: Scene; reference?: Scene }) {
  const [view, setView] = useState(initial);
  const [split, setSplit] = useState(false);
  const [cut, setCut] = useState(48);
  const [mask, setMask] = useState(false);
  const drag = useRef<{ x: number; y: number } | null>(null);
  const [west, south, east, north] = area.bbox;
  const ratio = (east - west) * Math.cos((north + south) * Math.PI / 360) / (north - south);
  const bothColors = scene.scl?.rgb && reference?.scl?.rgb;
  const showMask = !!reference && (!bothColors || mask);
  const left = reference ?? scene;
  const firstColor = !showMask && !!left.scl?.rgb;
  const secondColor = !!reference && !showMask;
  const pair = !!reference || firstColor;
  const slide = split && pair;
  const zoom = (delta: number) => setView((prev) => {
    const z = Math.min(5, Math.max(1, prev.zoom + delta));
    return z === 1 ? initial : { ...prev, zoom: z };
  });

  function move(e: PointerEvent<HTMLDivElement>) {
    if (!drag.current || !e.currentTarget.hasPointerCapture(e.pointerId)) return;
    const dx = (e.clientX - drag.current.x) / e.currentTarget.clientWidth * (slide || !pair ? 100 : 200);
    const dy = (e.clientY - drag.current.y) / e.currentTarget.clientHeight * 100;
    drag.current = { x: e.clientX, y: e.clientY };
    setView((prev) => ({ ...prev, x: Math.max(-45, Math.min(45, prev.x + dx)), y: Math.max(-45, Math.min(45, prev.y + dy)) }));
  }
  function pane(item: Scene, color: boolean, second = false) {
    const name = color ? "Cor natural" : "Classes SCL";
    const png = color ? item.scl?.rgb?.png : item.scl?.previa_png;
    return <div className="obs-pane" style={slide && second ? { clipPath: "inset(0 0 0 " + cut + "%)" } : {}}>
      <img src={"data:image/png;base64," + png} alt={name + " · " + sceneTime(item.data)} draggable={false}
        style={{ width: "min(100cqw, " + 100 * ratio + "cqh)", height: "min(100cqh, " + 100 / ratio + "cqw)",
          transform: "translate(" + view.x + "%," + view.y + "%) scale(" + view.zoom + ")" }} />
    </div>;
  }
  const label = (s: Scene, color: boolean) => <span>{day(s)} · {color ? "Cor natural" : "Classes SCL"}</span>;

  return <>
    <div className="obs-actions">
      <div className="obs-row">
        <button disabled={!pair} aria-pressed={!slide} onClick={() => setSplit(false)}><Columns2 />Lado a lado</button>
        <button disabled={!pair} aria-pressed={slide} onClick={() => setSplit(true)}><ScanLine />Cortina</button>
        {reference && <button disabled={!bothColors} aria-pressed={showMask} onClick={() => setMask(!mask)}>Classes SCL</button>}
      </div>
      <div className="obs-row">
        <button title="Reduzir" disabled={view.zoom <= 1} onClick={() => zoom(-0.5)}><Minus /></button>
        <span>{view.zoom.toLocaleString("pt-BR")}×</span>
        <button title="Ampliar" disabled={view.zoom >= 5} onClick={() => zoom(0.5)}><Plus /></button>
        <button title="Reenquadrar" onClick={() => setView(initial)}><Maximize /></button>
      </div>
    </div>
    <div className={"obs-frame" + (slide ? " slide" : "")}
      onWheel={(e) => zoom(e.deltaY > 0 ? -0.5 : 0.5)}
      onPointerDown={(e) => {
        if (view.zoom <= 1 || e.button !== 0) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        drag.current = { x: e.clientX, y: e.clientY };
      }} onPointerMove={move} onLostPointerCapture={() => { drag.current = null; }}
      style={{ cursor: view.zoom > 1 ? "grab" : "auto" }}>
      {pane(left, firstColor)}
      {pair && pane(scene, secondColor, true)}
      <div className="obs-tags">{label(left, firstColor)}{pair && label(scene, secondColor)}</div>
      {slide && <div className="obs-cut" style={{ left: cut + "%" }} role="slider" tabIndex={0}
        aria-label="Posição da cortina" aria-valuenow={cut} aria-valuemin={0} aria-valuemax={100}
        onKeyDown={(e) => {
          if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
            e.preventDefault();
            setCut(Math.max(0, Math.min(100, cut + (e.key === "ArrowLeft" ? -2 : 2))));
          }
        }}
        onPointerDown={(e) => { e.stopPropagation(); e.currentTarget.setPointerCapture(e.pointerId); }}
        onPointerMove={(e) => {
          if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
          const box = e.currentTarget.parentElement!.getBoundingClientRect();
          setCut(Math.min(100, Math.max(0, Math.round(100 * (e.clientX - box.left) / box.width))));
        }}>
        <GripVertical />
      </div>}
    </div>
    <div className="obs-under">
      {!secondColor && <div className="obs-classes">
        <span>Água</span><span>Vegetação</span><span>Solo e construções</span><span>Nuvem</span><span>Sombra</span>
      </div>}
      <small>{slide ? "Arraste a divisão" : "Use a roda para ampliar"} · arraste a imagem ampliada para mover · norte acima</small>
      <small>Prévia do recorte · {firstColor && "cor original a 10 m · "}{!secondColor && "SCL a 20 m · "}Contains modified Copernicus Sentinel data {scene.data.slice(0, 4)}</small>
    </div>
  </>;
}
