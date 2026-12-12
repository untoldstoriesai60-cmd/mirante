import { useMemo, useState } from "react";
import { ZoomIn, ZoomOut } from "lucide-react";
import { type Boundaries, type City, type Metric, label } from "../lib/municipal";
import { Button } from "./ui";

type Box = [number, number, number, number];
function shapes(data: Boundaries) {
  return data.features.map((f) => {
    const { geometry } = f;
    const rings = geometry.type === "Polygon" ? geometry.coordinates : geometry.coordinates.flat();
    const coords = rings.flat();
    const xs = coords.map(([x]) => x),
      ys = coords.map(([, y]) => -y);
    const box: Box = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
    const d = rings.map((r) => "M" + r.map(([x, y]) => x + "," + -y).join("L") + "Z").join("");
    return { id: f.properties.id, d, box };
  });
}
function bounds(boxes: Box[]) {
  const [w, n, e, s] = [0, 1, 2, 3].map((i) => (i < 2 ? Math.min : Math.max)(...boxes.map((box) => box[i])));
  const pad = Math.max(e - w, s - n) * 0.045;
  return [w - pad, n - pad, e - w + 2 * pad, s - n + 2 * pad].join(" ");
}
const scale = ["#143f4b", "#186475", "#238e94", "#43bca8", "#9aedd0"];
export default function MunicipalMap({
  geo,
  rows,
  focus,
  metric,
  pick,
  all,
}: {
  geo: Boundaries;
  rows: City[];
  all: City[];
  metric: Metric;
  focus: City | undefined;
  pick: (id: string) => void;
}) {
  const [hover, setHover] = useState("");
  const [zoom, setZoom] = useState(false);
  const areas = useMemo(() => shapes(geo), [geo]);
  const ids = new Map(rows.map((r) => [r.id, r]));
  const subject = all.find((r) => r.id === hover) ?? focus;
  const positive = rows
    .map((r) => r[metric])
    .filter((v) => v > 0)
    .sort((a, b) => a - b);
  const cuts = [0.2, 0.4, 0.6, 0.8].map((p) => positive[Math.floor((positive.length - 1) * p)]);
  function color(v: number) {
    if (v < 0) return "#bd7653";
    if (v === 0) return "#54515b";
    return scale[cuts.filter((x) => v > x).length];
  }
  const zoomed = zoom && focus;
  const visible = areas.filter((s) => (zoomed ? s.id === focus.id : ids.has(s.id)));
  const box = bounds((visible.length ? visible : areas).map((s) => s.box));
  return (
    <div className="municipal-map">
      <div className="row spread gap wrap">
        <span className="small" aria-live="polite">
          {subject ? (
            <>
              <b>{subject.name}</b> · {label(metric, subject[metric])}
              {!ids.has(subject.id) && " · fora do recorte"}
            </>
          ) : (
            "Selecione um município no mapa ou na lista"
          )}
        </span>
        <Button small disabled={!focus} onClick={() => setZoom(!zoomed)}>
          {zoomed ? (
            <>
              <ZoomOut size={14} />
              Ver recorte
            </>
          ) : (
            <>
              <ZoomIn size={14} />
              Ampliar município
            </>
          )}
        </Button>
      </div>
      <svg
        viewBox={box}
        role="img"
        aria-label="Mapa municipal. Use a tabela para selecionar pelo teclado."
        onMouseLeave={() => setHover("")}
      >
        {areas.map((a) => {
          const city = ids.get(a.id);
          return (
            <path
              key={a.id}
              d={a.d}
              fillRule="evenodd"
              fill={city ? color(city[metric]) : "#1b2025"}
              vectorEffect="non-scaling-stroke"
              className={city ? "in-scope" : ""}
              onMouseEnter={() => setHover(a.id)}
              onClick={() => city && pick(city.id)}
            />
          );
        })}
        {areas
          .filter((a) => a.id === focus?.id)
          .map((a) => (
            <path key={a.id} d={a.d} className="focus-city" vectorEffect="non-scaling-stroke" />
          ))}
      </svg>
      <div className="row gap wrap small muted municipal-legend">
        {rows.some((r) => r[metric] < 0) && (
          <span>
            <i style={{ background: color(-1) }} />
            Queda
          </span>
        )}
        {rows.some((r) => r[metric] === 0) && (
          <span>
            <i style={{ background: color(0) }} />
            Zero
          </span>
        )}
        {positive.length > 0 && (
          <>
            <span>{label(metric, positive[0])}</span>
            <div className="scale" title="Quintis dos valores positivos">
              {scale.map((c) => (
                <i key={c} style={{ background: c }} />
              ))}
            </div>
            <span>{label(metric, positive[positive.length - 1])}</span>
            <span>Quintis positivos</span>
          </>
        )}
        {rows.length < all.length && (
          <span>
            <i style={{ background: "#1b2025" }} />
            Fora do recorte
          </span>
        )}
      </div>
    </div>
  );
}
