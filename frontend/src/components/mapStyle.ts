import { setWorkerUrl, type StyleSpecification } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";

// Aponta explicitamente o worker do MapLibre (necessário com o pré-empacotamento do Vite)
setWorkerUrl(workerUrl);

/** Mapa base OpenStreetMap (raster) escurecido para o tema da plataforma. Sem chaves, sem custo. */
export const OSM_TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";

export const darkOsmStyle: StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: "raster",
      tiles: [OSM_TILES],
      tileSize: 256,
      maxzoom: 19,
      attribution: '© <a href="https://www.openstreetmap.org/copyright">colaboradores do OpenStreetMap</a>',
    },
  },
  layers: [
    { id: "bg", type: "background", paint: { "background-color": "#0b1220" } },
    {
      id: "osm",
      type: "raster",
      source: "osm",
      paint: { "raster-saturation": -0.75, "raster-brightness-max": 0.5, "raster-contrast": 0.15, "raster-hue-rotate": 180 },
    },
  ],
};

export const BRAZIL_BOUNDS: [[number, number], [number, number]] = [[-74.5, -34.5], [-28.5, 6.0]];
