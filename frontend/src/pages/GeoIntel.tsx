import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import * as maplibregl from "maplibre-gl";
import { Download, Globe, RefreshCw } from "lucide-react";
import { LOCAL_MAPS } from "../lib/auth";
import { BRAZIL_BOUNDS, darkOsmStyle } from "../components/mapStyle";
import LayerPanel from "../components/LayerPanel";
import { exportLayers, LAYER_DEFS, loadLayers, setLayerVisible, type LayerKey } from "../components/mapLayers";
import { Badge, Button } from "../components/ui";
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

  const [busy, setBusy] = useState(true);
  const [notice, setNotice] = useState("");
  const [offline, setOffline] = useState(LOCAL_MAPS);
  const [applied, setApplied] = useState<number>();
  const selection = useRef(0);

  const onSelect = (id: string) => {
    const token = ++selection.current;
    setSelected(null);
    if (id.startsWith("corredor:")) return;
    api.get<RiskItem>(`/risk/entity/${encodeURIComponent(id)}`).then((item) => {
      if (token === selection.current) setSelected(item);
    }).catch((e) => setNotice(String(e)));
  };

  const reload = async () => {
    const map = mapRef.current;
    if (!map) return;
    setBusy(true);
    setNotice("");
    try {
      const result = await loadLayers(map, { days, onSelect, disposed: () => mapRef.current !== map });
      if (result) {
        setCounts(result);
        setApplied(days);
      }
    } catch (e) {
      setNotice("Falha ao carregar camadas. " + String(e));
    } finally {
      if (mapRef.current === map) setBusy(false);
    }
  };

  const download = async () => {
    if (!mapRef.current) return;
    try {
      const count = await exportLayers(mapRef.current, visible);
      setNotice(`${count} registros exportados em GeoJSON.`);
    } catch (e) {
      setNotice(String(e));
    }
  };

  useEffect(() => {
    if (!el.current) return;
    const map = new maplibregl.Map({
      container: el.current, style: darkOsmStyle, bounds: BRAZIL_BOUNDS,
      attributionControl: { compact: true },
      fitBoundsOptions: { padding: window.innerWidth > 1150 ? { left: 290, right: 20, top: 30, bottom: 30 } : 18 },
    });
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    map.addControl(new maplibregl.ScaleControl({ unit: "metric" }));
    mapRef.current = map;
    map.on("error", (e) => {
      if ("sourceId" in e && e.sourceId === "osm") setOffline(true);
    });
    map.once("style.load", reload);
    return () => {
      mapRef.current = null;
      map.remove();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const toggle = (k: LayerKey) => {
    const v = !visible[k];
    setVisible({ ...visible, [k]: v });
    if (mapRef.current) setLayerVisible(mapRef.current, k, v);
  };

  return (
    <div className="page full">
      <div className="map-wrap" style={{ borderRadius: 0, height: "calc(100vh - 56px)" }}>
        <div ref={el} className="map" />
        <LayerPanel title="Camadas" actions={<Link to="/geo/3d" title="Globo 3D (CesiumJS)"><Globe size={16} /></Link>}>
          {(Object.keys(LAYER_DEFS) as LayerKey[]).map((k) => (
            <label key={k} className="inline">
              <input type="checkbox" disabled={applied == null} checked={visible[k]} onChange={() => toggle(k)} />
              <span className="legend-dot" style={{ background: LAYER_DEFS[k].color }} /> {LAYER_DEFS[k].label}
            </label>
          ))}
          <label>
            Focos de calor · {days} dia(s)
            <input type="range" min={1} max={10} value={days} onChange={(e) => setDays(+e.target.value)} />
          </label>
          <div className="row wrap gap-sm">
            <Button small disabled={busy} onClick={reload}><RefreshCw size={13} /> {busy ? "Carregando…" : "Aplicar"}</Button>
            <Button small onClick={download} disabled={busy || applied !== days || !Object.values(visible).some(Boolean)}
              title="Exportar todos os dados carregados das camadas selecionadas"><Download size={13} /> GeoJSON</Button>
          </div>
          {applied && <span className="muted small">
            {fmt(counts.fires, 0)} focos · {fmt(counts.quakes, 0)} sismos · {fmt(counts.natural, 0)} eventos · {fmt(counts.entities, 0)} ativos
            <br />Focos em {applied} dia(s) · sismos e eventos em 30 dias
            {["fires", "quakes", "natural"].some((key) => counts[key] >= 20000) && <><br />Limite de 20 mil registros por camada atingido.</>}
          </span>}
          <Link className="small" to="/atlas/linha-do-tempo?kind=fire&map=1">Explorar e salvar recortes no Atlas →</Link>
          {offline && <span className="small">Ruas indisponíveis · limites locais das UFs</span>}
          {notice && <span role="status" className="small">{notice}</span>}
        </LayerPanel>
        {selected && (
          <div className="map-panel map-detail">
            <div className="row spread">
              <strong className="ellipsis">{selected.name}</strong>
              <button className="btn btn-ghost btn-sm" aria-label="Fechar detalhes" onClick={() => { selection.current++; setSelected(null); }}>×</button>
            </div>
            {selected.score == null ? <span className="muted small">Sem dados recentes para estimar o risco.</span> : <>
            <Badge color={RISK_COLORS[selected.nivel]}>Risco {selected.nivel} · {fmt(selected.score, 1)}/100</Badge>
            {Object.entries(selected.componentes).map(([k, v]) => (
              <div key={k}>
                <div className="row spread small"><span className="muted">{k}</span><span>{fmt(v, 1)}</span></div>
                <div className="bar"><span style={{ width: `${(v / 40) * 100}%`, background: "var(--accent-2)" }} /></div>
              </div>
            ))}
            <span className="muted small">{selected.evidencias.focos_proximos} focos em 50 km · FRP total {fmt(selected.evidencias.frp_total, 0)} MW</span>
            </>}
            <Link to={`/entity/${encodeURIComponent(selected.id)}`}>Abrir ficha da entidade →</Link>
          </div>
        )}
      </div>
    </div>
  );
}
