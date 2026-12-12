import { LOCAL_MAPS } from "../lib/auth";
import { setWorkerUrl, type StyleSpecification } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";

// Aponta explicitamente o worker do MapLibre (necessário com o pré-empacotamento do Vite)
setWorkerUrl(workerUrl);

export const STATES_URL = "/br-ufs.geojson";

/** Mapa base OpenStreetMap (raster) escurecido para o tema da plataforma. Sem chaves, sem custo. */
export const OSM_TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";

export const darkOsmStyle: StyleSpecification = {
  version: 8,
  sources: {
    estados: {
      type: "geojson", data: STATES_URL,
      attribution: '<a href="https://www.naturalearthdata.com/">Natural Earth</a>',
    },
    osm: {
      type: "raster",
      tiles: [OSM_TILES],
      tileSize: 256,
      maxzoom: 19,
      attribution: '© <a href="https://www.openstreetmap.org/copyright">colaboradores do OpenStreetMap</a>',
    },
  },
  layers: [
    { id: "bg", type: "background", paint: { "background-color": "#070b10" } },
    { id: "brasil", type: "fill", source: "estados", paint: { "fill-color": "#1d2b35" } },
    { id: "divisas", type: "line", source: "estados", paint: { "line-color": "#506576", "line-width": 1.1 } },
    {
      id: "osm",
      type: "raster",
      source: "osm",
      paint: { "raster-saturation": -1, "raster-brightness-max": 0.42, "raster-contrast": 0.2 },
    },
  ],
};

if (LOCAL_MAPS) {
  delete darkOsmStyle.sources.osm;
  darkOsmStyle.layers = darkOsmStyle.layers.filter((layer) => layer.id !== "osm");
}

export const BRAZIL_BOUNDS: [[number, number], [number, number]] = [[-74.5, -34.5], [-28.5, 6.0]];
