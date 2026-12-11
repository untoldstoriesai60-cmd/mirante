import * as maplibregl from "maplibre-gl";
type MLMap = maplibregl.Map;
import { api } from "../lib/api";

type FC = GeoJSON.FeatureCollection;

export const LAYER_DEFS = {
  fires: { label: "Focos de calor (INPE)", color: "#f97316" },
  quakes: { label: "Terremotos (USGS)", color: "#a78bfa" },
  natural: { label: "Eventos naturais (NASA)", color: "#f472b6" },
  corridors: { label: "Corredores logísticos", color: "#fb7185" },
  usina: { label: "Usinas", color: "#facc15" },
  porto: { label: "Portos", color: "#f97316" },
  aeroporto: { label: "Aeroportos", color: "#e879f9" },
  uf: { label: "Capitais / UFs", color: "#38bdf8" },
} as const;
export type LayerKey = keyof typeof LAYER_DEFS;

const esc = (s: unknown) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);

function setData(map: MLMap, id: string, data: FC) {
  const src = map.getSource(id) as maplibregl.GeoJSONSource | undefined;
  if (src) src.setData(data);
  else map.addSource(id, { type: "geojson", data });
}

/** Adiciona todas as camadas da plataforma ao mapa (dados vindos da API local). */
export async function loadLayers(map: MLMap, opts: { days: number; onSelect?: (id: string) => void; disposed: () => boolean }) {
  const [fires, quakes, natural, ents, corridors] = await Promise.all([
    api.get<FC>("/geo/events", { kind: "fire", days: opts.days }),
    api.get<FC>("/geo/events", { kind: "earthquake", days: Math.max(opts.days, 30) }),
    api.get<FC>("/geo/events", { kind: "natural_event", days: Math.max(opts.days, 30) }),
    api.get<FC>("/geo/entities", { types: "uf,usina,porto,aeroporto" }),
    api.get<FC>("/geo/logistics"),
  ]);
  if (opts.disposed()) return;
  const refreshing = Boolean(map.getLayer("fires"));
  setData(map, "fires", fires);
  setData(map, "quakes", quakes);
  setData(map, "natural", natural);
  setData(map, "entities", ents);
  setData(map, "corridors", corridors);

  const counts = { fires: fires.features.length, quakes: quakes.features.length, natural: natural.features.length, entities: ents.features.length };
  if (refreshing) return counts;

  const add = (layer: maplibregl.LayerSpecification) => {
    if (!map.getLayer(layer.id)) map.addLayer(layer);
  };
  add({
    id: "corridors", type: "line", source: "corridors",
    paint: {
      "line-color": ["match", ["get", "modal"], "ferroviário", "#a78bfa", "hidroviário", "#38bdf8", "#fb7185"],
      "line-width": 2.5, "line-opacity": 0.8, "line-dasharray": [2, 1.5],
    },
  });
  add({
    id: "fires-heat", type: "heatmap", source: "fires", maxzoom: 9,
    paint: {
      "heatmap-weight": ["interpolate", ["linear"], ["coalesce", ["get", "magnitude"], 10], 0, 0.2, 200, 1],
      "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 3, 0.6, 9, 2],
      "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 3, 6, 9, 18],
      "heatmap-color": ["interpolate", ["linear"], ["heatmap-density"], 0, "rgba(0,0,0,0)", 0.2, "#7c2d12", 0.5, "#ea580c", 0.8, "#f59e0b", 1, "#fde68a"],
      "heatmap-opacity": 0.85,
    },
  });
  add({
    id: "fires", type: "circle", source: "fires", minzoom: 6,
    paint: { "circle-radius": 3.5, "circle-color": "#f97316", "circle-stroke-color": "#fde68a", "circle-stroke-width": 0.5 },
  });
  add({
    id: "quakes", type: "circle", source: "quakes",
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["coalesce", ["get", "magnitude"], 4], 4, 4, 8, 16],
      "circle-color": "#a78bfa", "circle-opacity": 0.45, "circle-stroke-color": "#c4b5fd", "circle-stroke-width": 1,
    },
  });
  add({
    id: "natural", type: "circle", source: "natural",
    paint: { "circle-radius": 7, "circle-color": "#f472b6", "circle-opacity": 0.6, "circle-stroke-color": "#fff", "circle-stroke-width": 1 },
  });
  for (const t of ["uf", "aeroporto", "porto", "usina"] as const) {
    add({
      id: t, type: "circle", source: "entities", filter: ["==", ["get", "type"], t],
      paint: {
        "circle-radius":
          t === "usina"
            ? ["interpolate", ["linear"], ["coalesce", ["get", "potencia_mw"], 300], 300, 5, 14000, 14]
            : t === "uf" ? 5 : 6,
        "circle-color": LAYER_DEFS[t].color,
        "circle-stroke-color": "#000000",
        "circle-stroke-width": 1.5,
      },
    });
  }

  const popup = new maplibregl.Popup({ closeButton: true, maxWidth: "300px" });
  for (const id of ["fires", "quakes", "natural", "uf", "usina", "porto", "aeroporto", "corridors"]) {
    map.on("click", id, (e) => {
      const f = e.features?.[0];
      if (!f) return;
      const p = f.properties as Record<string, unknown>;
      const isEntity = ["uf", "usina", "porto", "aeroporto", "corridors"].includes(id);
      const html = isEntity
        ? `<b>${esc(p.name)}</b><br/><span style="color:#8f8f8f">${esc(p.type ?? p.modal ?? "")}</span>` +
          (p.potencia_mw ? `<br/>${esc(p.potencia_mw)} MW` : "") +
          `<br/><a href="/entity/${encodeURIComponent(String(p.id))}">abrir ficha →</a>`
        : `<b>${esc(p.title)}</b><br/><span style="color:#8f8f8f">${esc(p.source)} · ${new Date(String(p.time)).toLocaleString("pt-BR")}</span>` +
          (p.magnitude ? `<br/>Magnitude/FRP: ${esc(p.magnitude)}` : "") +
          (p.bioma ? `<br/>Bioma: ${esc(p.bioma)}` : "") +
          (/^https?:\/\//i.test(String(p.url)) ? `<br/><a href="${esc(p.url)}" target="_blank" rel="noreferrer">fonte ↗</a>` : "");
      popup.setLngLat(e.lngLat).setHTML(html).addTo(map);
      if (isEntity && opts.onSelect) opts.onSelect(String(p.id));
    });
    map.on("mouseenter", id, () => (map.getCanvas().style.cursor = "pointer"));
    map.on("mouseleave", id, () => (map.getCanvas().style.cursor = ""));
  }
  return counts;
}

export function setLayerVisible(map: MLMap, key: LayerKey, visible: boolean) {
  const ids = key === "fires" ? ["fires", "fires-heat"] : [key];
  for (const id of ids) if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");
}

/** Exporta as camadas inteiras carregadas pela API, inclusive feições fora da tela. */
export async function exportLayers(map: MLMap, visible: Record<LayerKey, boolean>) {
  const features: GeoJSON.Feature[] = [];
  for (const source of ["entities", "corridors", "fires", "quakes", "natural"]) {
    const data = await (map.getSource(source) as maplibregl.GeoJSONSource).getData();
    if (data.type !== "FeatureCollection") continue;
    for (const feature of data.features) {
      const key: LayerKey = source === "entities" ? feature.properties?.type : source;
      if (visible[key]) features.push({ ...feature, properties: { ...feature.properties, camada: key } });
    }
  }
  const blob = new Blob([JSON.stringify({ type: "FeatureCollection", features })], { type: "application/geo+json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "mirante-camadas.geojson";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  return features.length;
}
