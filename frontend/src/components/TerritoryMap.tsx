import { useState } from "react";
import { useAsync } from "../lib/hooks";
import { ErrorBox, Loading } from "./ui";

// Mesmo sistema de coordenadas da malha local. Os pontos ficam em ordem longitude, latitude.
const frame = [-75, -7, 45, 42];
const centers: Record<string, [number, number]> = {
  AC: [-70, 9], AL: [-36.8, 9.6], AP: [-52, -1.4], AM: [-64, 4.4], BA: [-41.6, 12.2],
  CE: [-39.5, 5.2], DF: [-47.8, 15.8], ES: [-40.6, 19.5], GO: [-50, 16], MA: [-45.2, 5.1],
  MT: [-56, 13], MS: [-55, 20.5], MG: [-44.6, 18.6], PA: [-52.8, 4.2], PB: [-36.3, 7.1],
  PR: [-51.7, 24.6], PE: [-38.8, 8.5], PI: [-42.9, 7.2], RJ: [-42.6, 22.3], RN: [-36.5, 5.8],
  RS: [-53.4, 29.7], RO: [-62.8, 11], RR: [-61, -2], SC: [-50.5, 27.2], SP: [-48.5, 22.3],
  SE: [-37.5, 10.8], TO: [-48.5, 10.3],
};

async function borders() {
  const res = await fetch("/br-ufs.geojson");
  if (!res.ok) throw new Error("Malha das UFs indisponível.");
  const geo: GeoJSON.FeatureCollection<GeoJSON.Polygon | GeoJSON.MultiPolygon, { uf: string; name: string }> = await res.json();
  return geo.features.map(({ properties, geometry }) => {
    const rings = geometry.type === "Polygon" ? geometry.coordinates : geometry.coordinates.flat();
    const d = rings.map((ring) => "M" + ring.map(([x, y]) => `${x},${-y}`).join("L") + "Z").join("");
    const points = rings.flat();
    const xs = points.map(([x]) => x), ys = points.map(([, y]) => -y);
    const left = Math.min(...xs), top = Math.min(...ys);
    const width = Math.max(...xs) - left, height = Math.max(...ys) - top;
    const size = Math.max(width, height, 1) * 1.1;
    const box = [left + (width - size) / 2, top + (height - size) / 2, size, size];
    return { ...properties, d, box };
  });
}

export default function TerritoryMap({ uf, select, values, format, legend, points = [], zoom = false, missingLabel }: {
  uf: string; select: (uf: string) => void; values: Record<string, number>; format: (n: number) => string;
  legend: string; missingLabel?: string; points?: number[][]; zoom?: boolean;
}) {
  const states = useAsync(borders);
  const [hover, setHover] = useState("");
  const selected = states.data?.find((s) => s.uf === uf);
  const box = zoom && selected ? selected.box : frame;
  const max = Math.max(0, ...Object.values(values));
  const visible = points.filter(([x, y]) => x >= box[0] && x <= box[0] + box[2] && -y >= box[1] && -y <= box[1] + box[3]);
  if (states.error) return <ErrorBox error={states.error} />;
  if (!states.data) return <Loading />;
  return <div className="territory-map">
    <div className="map-caption small">{hover || "Selecione uma UF no mapa"}</div>
    <svg viewBox={box.join(" ")} role="group" aria-label="Unidades da Federação">
      {states.data.map(({ uf: code, name, d }) => {
        const value = values[code] ?? 0;
        const label = `${name} · ${missingLabel && values[code] == null ? missingLabel : format(value)}`;
        const pick = () => select(uf === code ? "" : code);
        return <path key={code} d={d} role="button" tabIndex={zoom && uf && uf !== code ? -1 : 0}
          aria-label={label} aria-pressed={uf === code} fillRule="evenodd" vectorEffect="non-scaling-stroke"
          fillOpacity={missingLabel && values[code] == null ? 0.015 : value > 0 ? .18 + .67 * Math.sqrt(value / max) : .075}
          onClick={pick} onMouseEnter={() => setHover(label)} onMouseLeave={() => setHover("")}
          onFocus={() => setHover(label)} onBlur={() => setHover("")}
          onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } }} />;
      })}
      {visible.map(([x, y], i) => <circle key={i} cx={x} cy={-y} r={box[2] / 265} />)}
      {(!zoom || !uf) && Object.entries(centers).map(([code, [x, y]]) =>
        <text key={code} x={x} y={y} textAnchor="middle" dominantBaseline="central">{code}</text>)}
    </svg>
    <div className="map-legend small"><span>{legend}</span><i />{missingLabel && !Object.keys(values).length ? missingLabel : format(max)}</div>
    {points.length > 0 && <div className="small muted">{visible.length.toLocaleString("pt-BR")} de {points.length.toLocaleString("pt-BR")} pontos no enquadramento</div>}
  </div>;
}
