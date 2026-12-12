import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import PopulationGlobe from "./PopulationGlobe";
import "cesium/Build/Cesium/Widgets/widgets.css";
import { api } from "../lib/api";
import { ErrorBox, Loading } from "../components/ui";

import { LOCAL_MAPS } from "../lib/auth";

type FC = GeoJSON.FeatureCollection<GeoJSON.Point>;

export default function Globe3D() {
  const [params] = useSearchParams();
  return params.get("modo") === "atual" ? <CurrentGlobe /> : <PopulationGlobe />;
}

function CurrentGlobe() {
  const [params] = useSearchParams();
  const population = new URLSearchParams(params);
  population.delete("modo");
  const el = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string>();
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let viewer: import("cesium").Viewer | undefined;
    let cancelled = false;
    (async () => {
      // O Cesium lê CESIUM_BASE_URL ao ser importado: defina antes do import dinâmico
      (window as unknown as { CESIUM_BASE_URL: string }).CESIUM_BASE_URL = CESIUM_BASE_URL;
      const Cesium = await import("cesium");
      if (cancelled || !el.current) return;
      Cesium.Ion.defaultAccessToken = "";
      viewer = new Cesium.Viewer(el.current, {
        baseLayer: LOCAL_MAPS ? false : new Cesium.ImageryLayer(new Cesium.OpenStreetMapImageryProvider({ url: "https://tile.openstreetmap.org/" }),
          { saturation: 0, brightness: 0.55, contrast: 1.25 }),
        baseLayerPicker: false, geocoder: false, timeline: false, animation: false, sceneModePicker: true,
        navigationHelpButton: false, homeButton: true, fullscreenButton: false, infoBox: true, selectionIndicator: true,
        terrainProvider: new Cesium.EllipsoidTerrainProvider(),
      });
      viewer.scene.globe.enableLighting = false;
      viewer.scene.skyAtmosphere!.show = false;
      viewer.scene.globe.showGroundAtmosphere = false;
      viewer.scene.globe.baseColor = Cesium.Color.fromCssColorString("#070b10");
      viewer.scene.backgroundColor = Cesium.Color.BLACK;
      viewer.camera.flyTo({ destination: Cesium.Cartesian3.fromDegrees(-52, -15, 9_000_000), duration: 0 });

      const [ents, quakes, fires, states] = await Promise.all([
        api.get<FC>("/geo/entities", { types: "usina,porto,aeroporto" }),
        api.get<FC>("/geo/events", { kind: "earthquake", days: 30 }),
        api.get<FC>("/geo/events", { kind: "fire", days: 2, limit: 4000 }),
        Cesium.GeoJsonDataSource.load("/br-ufs.geojson", {
          stroke: Cesium.Color.fromCssColorString("#66849b"), strokeWidth: 1,
          fill: Cesium.Color.fromCssColorString("#334d62").withAlpha(0.48),
        }),
      ]);
      if (cancelled || viewer.isDestroyed()) return;
      viewer.dataSources.add(states);
      const colors: Record<string, import("cesium").Color> = {
        usina: Cesium.Color.fromCssColorString("#facc15"),
        porto: Cesium.Color.fromCssColorString("#f97316"),
        aeroporto: Cesium.Color.fromCssColorString("#e879f9"),
      };
      for (const f of ents.features) {
        const [lon, lat] = f.geometry.coordinates;
        const p = f.properties as Record<string, string | number>;
        const mw = Number(p.potencia_mw ?? 0);
        viewer.entities.add({
          name: String(p.name),
          position: Cesium.Cartesian3.fromDegrees(lon, lat, p.type === "usina" ? Math.min(mw, 14000) * 30 : 1000),
          cylinder: p.type === "usina" && mw ? {
            length: Math.min(mw, 14000) * 60, topRadius: 18000, bottomRadius: 18000,
            material: colors.usina.withAlpha(0.8),
          } : undefined,
          point: p.type !== "usina" || !mw ? { pixelSize: 8, color: colors[String(p.type)] ?? Cesium.Color.WHITE } : undefined,
          description: `<p>${p.type}${mw ? ` · ${mw} MW` : ""}</p><p><a href="/entity/${encodeURIComponent(String(p.id))}" target="_top">Abrir ficha</a></p>`,
        });
      }
      for (const f of quakes.features) {
        const [lon, lat] = f.geometry.coordinates;
        const p = f.properties as Record<string, string | number>;
        viewer.entities.add({
          name: String(p.title),
          position: Cesium.Cartesian3.fromDegrees(lon, lat),
          ellipse: {
            semiMajorAxis: Number(p.magnitude) * 30000, semiMinorAxis: Number(p.magnitude) * 30000,
            material: Cesium.Color.fromCssColorString("#a78bfa").withAlpha(0.35),
            outline: true, outlineColor: Cesium.Color.fromCssColorString("#c4b5fd"),
          },
        });
      }
      const pts = viewer.scene.primitives.add(new Cesium.PointPrimitiveCollection());
      for (const f of fires.features) {
        const [lon, lat] = f.geometry.coordinates;
        pts.add({ position: Cesium.Cartesian3.fromDegrees(lon, lat), pixelSize: 3, color: Cesium.Color.ORANGERED });
      }
      setReady(true);
    })().catch((e) => { if (!cancelled) setError(String(e)); });
    return () => {
      cancelled = true;
      if (viewer && !viewer.isDestroyed()) viewer.destroy();
    };
  }, []);

  return (
    <div className="page full">
      <div style={{ position: "relative", height: "calc(100vh - 56px)" }}>
        <div ref={el} style={{ position: "absolute", inset: 0 }} />
        <div className="map-panel">
          <strong>Globo 3D · Cadastros e eventos</strong>
          <Link to={{ pathname: "/geo/3d", search: population.toString() }}>Abrir histórico da população</Link>
          <span className="muted small">Usinas em amarelo, sismos de 30 dias em roxo e focos de calor de 48 horas em laranja.</span>
          <span className="muted small">Divisas aproximadas · Natural Earth</span>
          <ErrorBox error={error} />
          {!ready && !error && <Loading label="Carregando globo…" />}
          <Link to="/geo">← voltar ao mapa 2D</Link>
        </div>
      </div>
    </div>
  );
}
