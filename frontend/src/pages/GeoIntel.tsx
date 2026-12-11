import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import * as maplibregl from "maplibre-gl";
import { Globe, RefreshCw } from "lucide-react";
import { BRAZIL_BOUNDS, darkOsmStyle } from "../components/mapStyle";
import { LAYER_DEFS, loadLayers, setLayerVisible, type LayerKey } from "../components/mapLayers";
import { Button } from "../components/ui";
import { api } from "../lib/api";
import { fmt, RISK_COLORS } from "../lib/format";
import type { RiskItem } from "../lib/types";

export default function GeoIntel() {
  const el = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [days, setDays] = useState(2);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [visible, setVisible] = useState<Record<LayerKey, boolean>>(
    Object.fromEntries(Object.keys(LAYER_DEFS).map((k) => [k, true])) as Record<LayerKey, boolean>,
  );
  const [selected, setSelected] = useState<RiskItem | null>(null);

  const onSelect = (id: string) => {
    if (id.startsWith("corredor:")) return setSelected(null);
    api.get<RiskItem>(`/risk/entity/${encodeURIComponent(id)}`).then(setSelected).catch(() => setSelected(null));
  };

  useEffect(() => {
    if (!el.current) return;
    const map = new maplibregl.Map({ container: el.current, style: darkOsmStyle, bounds: BRAZIL_BOUNDS });
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    map.addControl(new maplibregl.ScaleControl({ unit: "metric" }));
    mapRef.current = map;
    map.on("load", () => loadLayers(map, { days, onSelect }).then(setCounts).catch(console.error));
    return () => map.remove();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const reload = () => {
    const map = mapRef.current;
    if (map) loadLayers(map, { days }).then(setCounts).catch(console.error);
  };

  const toggle = (k: LayerKey) => {
    const v = !visible[k];
    setVisible({ ...visible, [k]: v });
    if (mapRef.current) setLayerVisible(mapRef.current, k, v);
  };

  return (
    <div className="page full">
      <div className="map-wrap" style={{ borderRadius: 0, height: "calc(100vh - 56px)" }}>
        <div ref={el} className="map" />
        <div className="map-panel">
          <div className="row spread">
            <strong>Geo Intelligence</strong>
            <Link to="/geo/3d" title="Globo 3D (CesiumJS)"><Globe size={16} /></Link>
          </div>
          {(Object.keys(LAYER_DEFS) as LayerKey[]).map((k) => (
            <label key={k} className="inline">
              <input type="checkbox" checked={visible[k]} onChange={() => toggle(k)} />
              <span className="legend-dot" style={{ background: LAYER_DEFS[k].color }} /> {LAYER_DEFS[k].label}
            </label>
          ))}
          <label>
            Janela de focos/eventos: {days} dia(s)
            <input type="range" min={1} max={10} value={days} onChange={(e) => setDays(+e.target.value)} />
          </label>
          <Button small onClick={reload}><RefreshCw size={13} /> Aplicar</Button>
          <span className="muted small">
            {fmt(counts.fires, 0)} focos · {fmt(counts.quakes, 0)} sismos · {fmt(counts.natural, 0)} eventos · {fmt(counts.entities, 0)} ativos
          </span>
        </div>
        {selected && selected.score != null && (
          <div className="map-panel" style={{ left: "auto", right: 60, top: 14, width: 290 }}>
            <div className="row spread">
              <strong className="ellipsis">{selected.name}</strong>
              <button className="btn btn-ghost btn-sm" onClick={() => setSelected(null)}>×</button>
            </div>
            <span style={{ color: RISK_COLORS[selected.nivel] }}>Risco {selected.nivel} · {fmt(selected.score, 1)}/100</span>
            {Object.entries(selected.componentes).map(([k, v]) => (
              <div key={k}>
                <div className="row spread small"><span className="muted">{k}</span><span>{fmt(v, 1)}</span></div>
                <div className="bar"><span style={{ width: `${(v / 40) * 100}%`, background: "#f59e0b" }} /></div>
              </div>
            ))}
            <span className="muted small">{selected.evidencias.focos_proximos} focos em 50 km · FRP total {fmt(selected.evidencias.frp_total, 0)} MW</span>
            <Link to={`/entity/${encodeURIComponent(selected.id)}`}>abrir ficha da entidade →</Link>
          </div>
        )}
      </div>
    </div>
  );
}
