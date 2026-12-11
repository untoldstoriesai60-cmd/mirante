import { useEffect, useRef } from "react";
import * as maplibregl from "maplibre-gl";
import { BRAZIL_BOUNDS, darkOsmStyle } from "./mapStyle";
import { loadLayers } from "./mapLayers";

export default function MiniMap() {
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!el.current) return;
    const map = new maplibregl.Map({ container: el.current, style: darkOsmStyle, bounds: BRAZIL_BOUNDS, attributionControl: { compact: true } });
    map.on("load", () => loadLayers(map, { days: 7 }).catch(console.error));
    return () => map.remove();
  }, []);
  return (
    <div className="map-wrap" style={{ borderRadius: 0 }}>
      <div ref={el} className="map" />
    </div>
  );
}
