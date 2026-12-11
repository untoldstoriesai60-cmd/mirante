import { useEffect, useRef, useState } from "react";
import * as maplibre from "maplibre-gl";
import { darkOsmStyle } from "./mapStyle";
import type { Evidence } from "../lib/cases";
import { fmt } from "../lib/format";

export default function CaseMap({ evidence }: { evidence: Evidence }) {
  const el = useRef<HTMLDivElement>(null);
  const [offline, setOffline] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!el.current) return;
    const { lat, lon, evidencias } = evidence;
    const points = evidencias.focos.map((fire): GeoJSON.Feature<GeoJSON.Point> => ({
      type: "Feature", properties: { label: fire.title + " · " + fmt(fire.dist_km) + " km" },
      geometry: { type: "Point", coordinates: [fire.lon, fire.lat] },
    }));
    const bounds = new maplibre.LngLatBounds([lon, lat], [lon, lat]);
    for (const fire of evidencias.focos) bounds.extend([fire.lon, fire.lat]);
    let map: maplibre.Map;
    try {
      map = new maplibre.Map({ container: el.current, style: darkOsmStyle, bounds,
        fitBoundsOptions: { padding: 55, maxZoom: 11 }, attributionControl: { compact: true } });
    } catch {
      setFailed(true);
      return;
    }
    map.addControl(new maplibre.NavigationControl(), "top-right");
    map.addControl(new maplibre.ScaleControl({ unit: "metric" }));
    map.on("error", () => setOffline(true));
    map.on("style.load", () => {
      // Anéis de distância em coordenadas geográficas para uso sem o mapa base.
      const rings = [5, 10, 25, 50].map((km): GeoJSON.Feature<GeoJSON.LineString> => ({
        type: "Feature", properties: { km },
        geometry: { type: "LineString", coordinates: Array.from({ length: 121 }, (_, i) => {
          const angle = 2 * Math.PI * i / 120;
          const latitude = lat + km * Math.sin(angle) / 111.195;
          const longitude = lon + km * Math.cos(angle) / (111.195 * Math.cos(lat * Math.PI / 180));
          return [longitude, latitude];
        }) },
      }));
      map.addSource("raios", { type: "geojson", data: { type: "FeatureCollection", features: rings } });
      map.addLayer({ id: "raios", source: "raios", type: "line", paint: {
        "line-color": "#d1d5db", "line-dasharray": [3, 3], "line-opacity": 0.38,
      } });
      const nearest = evidencias.focos[0];
      map.addSource("distancia", { type: "geojson", data: { type: "LineString",
        coordinates: [[lon, lat], [nearest.lon, nearest.lat]] } });
      map.addLayer({ id: "distancia", source: "distancia", type: "line", paint: {
        "line-color": "#f5a524", "line-width": 2,
      } });
      map.addSource("focos", { type: "geojson", data: { type: "FeatureCollection", features: points } });
      map.addLayer({ id: "focos", source: "focos", type: "circle", paint: {
        "circle-color": "#fb7527", "circle-radius": 6, "circle-stroke-width": 1.5, "circle-stroke-color": "#ffdfaf",
      } });
      map.on("click", "focos", (event) => {
        const label = event.features?.[0]?.properties.label;
        if (label) new maplibre.Popup().setLngLat(event.lngLat).setText(label).addTo(map);
      });
      new maplibre.Marker({ color: "#facc15" }).setLngLat([lon, lat])
        .setPopup(new maplibre.Popup().setText(evidence.name)).addTo(map);
    });
    return () => map.remove();
  }, [evidence]);
  return (
    <div className="stack">
      {failed ? <span>WebGL indisponível. Consulte as coordenadas abaixo.</span> :
        <div ref={el} className="case-map" aria-label="Mapa da usina e dos focos de calor" />}
      <div className="row wrap gap small">
        <span className="legend-dot" style={{ background: "#facc15" }} />Usina ({fmt(evidence.lat, 4)}, {fmt(evidence.lon, 4)})
        <span className="legend-dot" style={{ background: "#fb7527" }} />Focos
        <span className="muted">Anéis de 5, 10, 25 e 50 km</span>
        {offline && <span className="muted">Ruas indisponíveis · limites locais das UFs</span>}
      </div>
    </div>
  );
}
