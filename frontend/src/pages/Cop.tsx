import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type * as CesiumNS from "cesium";
import "cesium/Build/Cesium/Widgets/widgets.css";
import {
  Bell, Camera, ChevronLeft, ChevronRight, Crosshair, Globe, Layers, Map as MapIcon, MousePointer2, Pause, Pentagon,
  Play, RefreshCw, Route as RouteIcon, Ruler, PanelsTopLeft,
} from "lucide-react";
import { LOCAL_MAPS } from "../lib/auth";
import { useCanAnalyze } from "../lib/hooks";
import {
  type Alert, type Area, type CopState, type Draft, type Imagery, type LayerKey, type Route, type Satellite,
  type SceneOverlay, type Selection, type Track, DEFAULT_LAYERS, LAYER_COLOR, areaLayer, bearing, cop, fmtCoord, fmtTime,
  layerOf, liveStream, pathKm, sceneTime, trackLabel,
} from "../lib/cop";
import { type CopCtx, LeftPanel, RightPanel } from "./CopPanels";
import { ObservationStudio } from "./ObservationStudio";
import "./cop.css";

type Cesium = typeof CesiumNS;
type Tool = "select" | "area" | "measure" | "route";
type LonLat = [number, number];

const SPEEDS = [
  { v: 1, label: "1×" }, { v: 10, label: "10×" }, { v: 60, label: "1 min/s" }, { v: 600, label: "10 min/s" },
  { v: 3600, label: "1 h/s" },
];
const WINDOWS = [6, 24, 72, 168];
const ROUTE_COLOR: Record<Route["status"], string> = {
  rascunho: "#94a3b8", em_revisao: "#f59e0b", aprovada: "#22c55e", executando: "#38bdf8", suspensa: "#ef4444",
  concluida: "#64748b",
};
const AREA_COLOR: Record<Area["kind"], string> = {
  aoi: "#60a5fa", geocerca: "#f59e0b", exclusao: "#ef4444", referencia: "#fb923c",
};

// --------------------------------------------------------------------------- ícones das trilhas
const iconCache = new Map<string, HTMLCanvasElement>();

function trackIcon(kind: string, simulated: boolean, selected: boolean): HTMLCanvasElement {
  const key = `${kind}|${simulated}|${selected}`;
  const hit = iconCache.get(key);
  if (hit) return hit;
  const size = 32;
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const g = c.getContext("2d")!;
  g.translate(size / 2, size / 2);
  g.fillStyle = LAYER_COLOR[layerOf(kind)];
  g.strokeStyle = selected ? "#ffffff" : "#0b0d10";
  g.lineWidth = selected ? 2.5 : 1.5;
  g.beginPath();
  if (kind === "aeronave") {
    // Seta com asas: aponta para o norte e gira com o rumo.
    g.moveTo(0, -13); g.lineTo(3, -4); g.lineTo(12, 2); g.lineTo(12, 5); g.lineTo(3, 2); g.lineTo(2, 9);
    g.lineTo(5, 12); g.lineTo(-5, 12); g.lineTo(-2, 9); g.lineTo(-3, 2); g.lineTo(-12, 5); g.lineTo(-12, 2);
    g.lineTo(-3, -4); g.closePath();
  } else if (kind === "embarcacao") {
    g.moveTo(0, -13); g.lineTo(6, -3); g.lineTo(6, 11); g.lineTo(-6, 11); g.lineTo(-6, -3); g.closePath();
  } else if (kind === "unidade") {
    g.rect(-8, -8, 16, 16);
  } else if (kind === "sensor") {
    g.moveTo(0, -10); g.lineTo(10, 0); g.lineTo(0, 10); g.lineTo(-10, 0); g.closePath();
  } else {
    g.arc(0, 0, 8, 0, Math.PI * 2);
  }
  g.fill();
  g.stroke();
  if (simulated) {
    // Contorno tracejado roxo: dado de exercício, nunca confundir com o real.
    g.setLineDash([3, 2]);
    g.strokeStyle = "#d946ef";
    g.lineWidth = 2;
    g.beginPath();
    g.arc(0, 0, 15, 0, Math.PI * 2);
    g.stroke();
  }
  iconCache.set(key, c);
  return c;
}

function ringPositions(Cs: Cesium, ring: number[][]) {
  return ring.map(([lon, lat]) => Cs.Cartesian3.fromDegrees(lon, lat));
}

function polygons(geometry: GeoJSON.Geometry | null | undefined): number[][][][] {
  if (!geometry) return [];
  if (geometry.type === "Polygon") return [geometry.coordinates];
  if (geometry.type === "MultiPolygon") return geometry.coordinates;
  return [];
}

function addPolygon(Cs: Cesium, ds: CesiumNS.CustomDataSource, id: string, geometry: GeoJSON.Geometry,
  color: string, alpha: number, name?: string) {
  polygons(geometry).forEach((poly, i) => {
    const [outer, ...holes] = poly;
    const c = Cs.Color.fromCssColorString(color);
    ds.entities.add({
      id: i ? `${id}#${i}` : id,
      name,
      polygon: {
        hierarchy: new Cs.PolygonHierarchy(ringPositions(Cs, outer), holes.map((h) => new Cs.PolygonHierarchy(ringPositions(Cs, h)))),
        material: c.withAlpha(alpha), height: 0, outline: true, outlineColor: c.withAlpha(0.9),
      },
    });
  });
}

// --------------------------------------------------------------------------- tela
export default function Cop() {
  const canAnalyze = useCanAnalyze();
  const el = useRef<HTMLDivElement>(null);
  const C = useRef<Cesium>(undefined);
  const V = useRef<CesiumNS.Viewer>(undefined);
  const ds = useRef<Record<string, CesiumNS.CustomDataSource>>({});
  const ufs = useRef<CesiumNS.GeoJsonDataSource>(undefined);
  const baseLayer = useRef<CesiumNS.ImageryLayer>(undefined);
  const [ready, setReady] = useState(false);
  const [studioOpen, setStudioOpen] = useState(false);
  const [briefKey, setBriefKey] = useState(() => Number(new URLSearchParams(location.search).get("ficha")) || 0);
  const [handover, setHandover] = useState(briefKey > 0);
  useEffect(() => {
    if (ready && V.current) V.current.useDefaultRenderLoop = !studioOpen;
  }, [ready, studioOpen]);
  const [error, setError] = useState<string>();
  const [notice, setNotice] = useState<string>();

  // dados
  const tracksRef = useRef(new Map<string, Track>());
  const trailsRef = useRef(new Map<string, LonLat[]>());
  const [tracksVer, setTracksVer] = useState(0);
  const [sats, setSats] = useState<Satellite[]>([]);
  const [events, setEvents] = useState<GeoJSON.FeatureCollection>();
  const [areas, setAreas] = useState<Area[]>([]);
  const [routes, setRoutes] = useState<Route[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [state, setState] = useState<CopState>();
  const [imagery, setImagery] = useState<Imagery[]>([]);
  const [history, setHistory] = useState<{ id: string; points: LonLat[] }>();
  const [plannedAt, setPlannedAt] = useState<{ lat: number; lon: number; fase: string }>();

  // vista
  const [layers, setLayers] = useState(DEFAULT_LAYERS);
  const [base, setBase] = useState(LOCAL_MAPS ? "nenhum" : "mapa");
  const [eventDays, setEventDays] = useState(3);
  const [tool, setToolState] = useState<Tool>("select");
  const [draft, setDraft] = useState<LonLat[]>([]);
  const [pending, setPending] = useState<Draft>(null);
  const [coverage, showCoverage] = useState<SceneOverlay>();
  const [photo, setPhoto] = useState(true);
  const natural = photo && !!coverage?.scene.scl?.rgb;
  const [selection, setSelection] = useState<Selection>(null);
  const [follow, setFollow] = useState(false);
  const [is2D, setIs2D] = useState(false);
  const [leftOpen, setLeftOpen] = useState(() => window.innerWidth > 760);
  useEffect(() => {
    const mobile = window.matchMedia("(max-width: 760px)");
    const collapse = () => { if (mobile.matches) setLeftOpen(false); };
    mobile.addEventListener("change", collapse);
    return () => mobile.removeEventListener("change", collapse);
  }, []);
  const [rightOpen, setRightOpen] = useState(true);
  const [rightTab, setRightTab] = useState<"selecao" | "alertas" | "rotas" | "coleta">("alertas");
  const [cursor, setCursor] = useState<LonLat>();
  const [filter, setFilter] = useState<string | null>(null);

  // tempo
  const [live, setLive] = useState(true);
  const [t, setT] = useState(() => Date.now());
  const [anchor, setAnchor] = useState(() => Date.now());
  const [windowH, setWindowH] = useState(24);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(60);

  const toolRef = useRef<Tool>("select");
  const draftRef = useRef<LonLat[]>([]);
  const cursorRef = useRef<LonLat | undefined>(undefined);
  const selectRef = useRef<(s: Selection) => void>(() => undefined);
  const finishRef = useRef<() => void>(() => undefined);

  const bump = useCallback(() => setTracksVer((v) => v + 1), []);
  const setTool = useCallback((next: Tool) => {
    toolRef.current = next;
    draftRef.current = [];
    setDraft([]);
    setToolState(next);
    if (next !== "select") setFollow(false);
  }, []);

  // ------------------------------------------------------------------- globo
  useEffect(() => {
    let viewer: CesiumNS.Viewer | undefined;
    let handler: CesiumNS.ScreenSpaceEventHandler | undefined;
    let cancelled = false;
    (async () => {
      (window as unknown as { CESIUM_BASE_URL: string }).CESIUM_BASE_URL = CESIUM_BASE_URL;
      const Cs = await import("cesium");
      if (cancelled || !el.current) return;
      Cs.Ion.defaultAccessToken = "";
      viewer = new Cs.Viewer(el.current, {
        baseLayer: false, baseLayerPicker: false, geocoder: false, timeline: false, animation: false,
        sceneModePicker: false, navigationHelpButton: false, homeButton: false, fullscreenButton: false,
        infoBox: false, selectionIndicator: true, terrainProvider: new Cs.EllipsoidTerrainProvider(),
        contextOptions: { webgl: { preserveDrawingBuffer: true } },
      });
      viewer.scene.globe.baseColor = Cs.Color.fromCssColorString("#0d1117");
      viewer.scene.backgroundColor = Cs.Color.fromCssColorString("#05070a");
      viewer.scene.globe.showGroundAtmosphere = false;
      if (viewer.scene.skyAtmosphere) viewer.scene.skyAtmosphere.show = false;
      viewer.scene.globe.depthTestAgainstTerrain = false;
      viewer.cesiumWidget.screenSpaceEventHandler.removeInputAction(Cs.ScreenSpaceEventType.LEFT_DOUBLE_CLICK);
      viewer.camera.flyTo({ destination: Cs.Cartesian3.fromDegrees(-52, -14, 9_500_000), duration: 0 });

      for (const name of ["areas", "rotas", "eventos", "satelites", "trilhas", "rascunho"]) {
        const source = new Cs.CustomDataSource(name);
        ds.current[name] = source;
        await viewer.dataSources.add(source);
      }
      const v = viewer;

      // Rascunho: linha e polígono seguem o cursor enquanto se desenha.
      const draftPts = () => {
        const pts = [...draftRef.current];
        if (cursorRef.current && pts.length && toolRef.current !== "select") pts.push(cursorRef.current);
        return pts;
      };
      ds.current.rascunho.entities.add({
        id: "draft-line",
        polyline: {
          positions: new Cs.CallbackProperty(() => {
            const pts = draftPts();
            if (toolRef.current === "area" && pts.length > 2) pts.push(pts[0]);
            return pts.map(([lo, la]) => Cs.Cartesian3.fromDegrees(lo, la, toolRef.current === "measure" ? 15 : 0));
          }, false),
          width: 2, material: Cs.Color.WHITE, arcType: Cs.ArcType.GEODESIC,
        },
      });
      ds.current.rascunho.entities.add({
        id: "draft-poly",
        polygon: {
          show: new Cs.CallbackProperty(() => toolRef.current === "area" && draftRef.current.length > 1, false),
          hierarchy: new Cs.CallbackProperty(() => new Cs.PolygonHierarchy(
            draftPts().map(([lo, la]) => Cs.Cartesian3.fromDegrees(lo, la))), false),
          material: Cs.Color.WHITE.withAlpha(0.12), height: 0,
        },
      });

      const toLonLat = (pos: CesiumNS.Cartesian2): LonLat | undefined => {
        const cart = v.camera.pickEllipsoid(pos, v.scene.globe.ellipsoid);
        if (!cart) return undefined;
        const c = Cs.Cartographic.fromCartesian(cart);
        return [Cs.Math.toDegrees(c.longitude), Cs.Math.toDegrees(c.latitude)];
      };
      handler = new Cs.ScreenSpaceEventHandler(v.scene.canvas);
      handler.setInputAction((e: { position: CesiumNS.Cartesian2 }) => {
        if (toolRef.current === "select") {
          const picked = v.scene.pick(e.position) as { id?: CesiumNS.Entity } | undefined;
          const raw = picked?.id instanceof Cs.Entity ? picked.id.id : "";
          const [kind, rest] = raw.split("|");
          if (kind === "cobertura") return;
          const id = (rest ?? "").split("#")[0];
          const map: Record<string, NonNullable<Selection>["kind"]> = {
            trk: "track", trl: "track", sat: "sat", area: "area", evt: "event", rota: "route",
          };
          selectRef.current(map[kind] && id ? { kind: map[kind], id } : null);
          return;
        }
        const p = toLonLat(e.position);
        if (!p) return;
        const last = draftRef.current[draftRef.current.length - 1];
        if (last && Math.abs(last[0] - p[0]) < 1e-7 && Math.abs(last[1] - p[1]) < 1e-7) return;
        draftRef.current = [...draftRef.current, p];
        setDraft(draftRef.current);
      }, Cs.ScreenSpaceEventType.LEFT_CLICK);
      handler.setInputAction(() => finishRef.current(), Cs.ScreenSpaceEventType.LEFT_DOUBLE_CLICK);
      handler.setInputAction(() => {
        if (toolRef.current === "select" || !draftRef.current.length) return;
        draftRef.current = draftRef.current.slice(0, -1);
        setDraft(draftRef.current);
      }, Cs.ScreenSpaceEventType.RIGHT_CLICK);
      let frame = 0;
      handler.setInputAction((e: { endPosition: CesiumNS.Cartesian2 }) => {
        cursorRef.current = toLonLat(e.endPosition);
        if (!frame) frame = requestAnimationFrame(() => { frame = 0; setCursor(cursorRef.current); });
      }, Cs.ScreenSpaceEventType.MOUSE_MOVE);

      const states = await Cs.GeoJsonDataSource.load("/br-ufs.geojson", {
        stroke: Cs.Color.fromCssColorString("#64748b"), strokeWidth: 1, fill: Cs.Color.TRANSPARENT,
      }).catch(() => undefined);
      if (cancelled || v.isDestroyed()) return;
      if (states) {
        ufs.current = states;
        await v.dataSources.add(states);
        v.dataSources.lowerToBottom(states);
      }
      C.current = Cs;
      V.current = v;
      setReady(true);
    })().catch((e) => setError(`Não foi possível iniciar o globo: ${e instanceof Error ? e.message : e}`));
    return () => {
      cancelled = true;
      handler?.destroy();
      if (viewer && !viewer.isDestroyed()) viewer.destroy();
      ds.current = {};
      C.current = undefined;
      V.current = undefined;
    };
  }, []);

  // ------------------------------------------------------------------- dados de apoio
  const loadAreas = useCallback(() => cop.areas().then(setAreas).catch((e) => setNotice(String(e.message ?? e))), []);
  const loadRoutes = useCallback(() => cop.routes().then(setRoutes).catch(() => undefined), []);
  const loadAlerts = useCallback(() => cop.alerts().then(setAlerts).catch(() => undefined), []);
  const loadState = useCallback(() => cop.state().then(setState).catch(() => undefined), []);
  const eventKinds = (["fire", "deter", "earthquake", "natural"] as const).filter((k) => layers[k]).join(",");
  const loadEvents = useCallback(() => {
    if (!eventKinds) { setEvents(undefined); return; }
    cop.events(eventKinds, eventDays).then(setEvents).catch(() => undefined);
  }, [eventKinds, eventDays]);
  const loadSats = useCallback((at?: number) => {
    cop.satellites(at ? new Date(at).toISOString() : undefined).then((r) => setSats(r.satelites)).catch(() => undefined);
  }, []);

  useEffect(() => {
    loadAreas(); loadRoutes(); loadAlerts(); loadState();
    cop.layers().then((r) => setImagery(r.imagens)).catch(() => undefined);
    const a = setInterval(loadAlerts, 30_000);
    const s = setInterval(loadState, 15_000);
    return () => { clearInterval(a); clearInterval(s); };
  }, [loadAreas, loadRoutes, loadAlerts, loadState]);

  useEffect(() => {
    loadEvents();
    const id = setInterval(loadEvents, 300_000);
    return () => clearInterval(id);
  }, [loadEvents]);

  // Satélites: a cada 10 s ao vivo; no histórico, a cada 30 s do tempo simulado.
  const satBucket = Math.floor(t / 30_000);
  useEffect(() => {
    if (!layers.satelites) return;
    if (live) {
      loadSats();
      const id = setInterval(() => loadSats(), 10_000);
      return () => clearInterval(id);
    }
    loadSats(satBucket * 30_000);
  }, [live, layers.satelites, satBucket, loadSats]);

  // ------------------------------------------------------------------- trilhas: ao vivo
  useEffect(() => {
    if (!live) return;
    const ctrl = new AbortController();
    let stop = false;
    (async () => {
      try {
        const list = await cop.tracks({ idade_min: 60 });
        if (stop) return;
        tracksRef.current = new Map(list.map((x) => [x.id, x]));
        trailsRef.current = new Map(list.map((x) => [x.id, [[x.lon, x.lat]]]));
        bump();
      } catch (e) {
        setNotice(`Falha ao carregar trilhas: ${e instanceof Error ? e.message : e}`);
      }
      while (!stop) {
        try {
          await liveStream((data) => {
            const now = Date.parse(data.t);
            for (const tr of data.tracks) {
              tracksRef.current.set(tr.id, tr);
              const trail = trailsRef.current.get(tr.id) ?? [];
              const last = trail[trail.length - 1];
              if (!last || last[0] !== tr.lon || last[1] !== tr.lat) trail.push([tr.lon, tr.lat]);
              trailsRef.current.set(tr.id, trail.slice(-60));
            }
            for (const [id, tr] of tracksRef.current) {
              if (tr.t && now - Date.parse(tr.t) > 3_600_000) { tracksRef.current.delete(id); trailsRef.current.delete(id); }
            }
            if (data.alerts.length) {
              setAlerts((prev) => {
                const ids = new Set(data.alerts.map((a) => a.id));
                return [...data.alerts.slice().reverse(), ...prev.filter((a) => !ids.has(a.id))];
              });
            }
            setT(now);
            setNotice(undefined);
            bump();
          }, ctrl.signal);
        } catch (e) {
          if (stop) return;
          setNotice(`Fluxo ao vivo interrompido (${e instanceof Error ? e.message : e}). Tentando de novo…`);
        }
        await new Promise((r) => setTimeout(r, 3000));
      }
    })();
    return () => { stop = true; ctrl.abort(); };
  }, [live, bump]);

  // ------------------------------------------------------------------- trilhas: histórico
  const seq = useRef(0);
  useEffect(() => {
    if (live) return;
    const mine = ++seq.current;
    const id = setTimeout(() => {
      cop.instant(new Date(t).toISOString(), 30).then((list) => {
        if (mine !== seq.current) return;
        tracksRef.current = new Map(list.map((x) => [x.id, x]));
        bump();
      }).catch((e) => setNotice(String(e.message ?? e)));
    }, playing ? 0 : 200);
    return () => clearTimeout(id);
  }, [t, live, playing, bump]);

  useEffect(() => {
    if (live || !playing) return;
    const id = setInterval(() => {
      setT((prev) => {
        const next = prev + 500 * speed;
        if (next >= Date.now()) { setPlaying(false); return Date.now(); }
        return next;
      });
    }, 500);
    return () => clearInterval(id);
  }, [live, playing, speed]);

  const goLive = useCallback(() => { setAnchor(Date.now()); setPlaying(false); setLive(true); setT(Date.now()); }, []);
  // Leva a linha do tempo a um instante, inclusive futuro (posição prevista dos satélites numa passagem).
  const seek = useCallback((ms: number) => {
    setPlaying(false);
    setLive(false);
    setAnchor(ms + 1_800_000);
    setT(ms);
  }, []);
  const goHistory = useCallback(() => {
    const now = Date.now();
    setAnchor(now);
    setLive(false);
    setT((prev) => Math.min(prev, now));
  }, []);

  // ------------------------------------------------------------------- desenho das camadas
  useEffect(() => {
    const Cs = C.current, src = ds.current.trilhas;
    if (!ready || !Cs || !src) return;
    const seen = new Set<string>();
    src.entities.suspendEvents();
    for (const tr of tracksRef.current.values()) {
      if (!layers[layerOf(tr.kind)] || (filter && tr.source !== filter)) continue;
      const id = `trk|${tr.id}`;
      seen.add(id);
      const selected = selection?.kind === "track" && selection.id === tr.id;
      const pos = Cs.Cartesian3.fromDegrees(tr.lon, tr.lat, tr.kind === "aeronave" ? Math.max(0, tr.alt ?? 0) : 0);
      let e = src.entities.getById(id);
      if (!e) {
        e = src.entities.add({
          id, name: trackLabel(tr),
          billboard: { alignedAxis: Cs.Cartesian3.UNIT_Z, scale: 0.8 },
          label: {
            font: "11px 'IBM Plex Mono', monospace", fillColor: Cs.Color.WHITE, outlineColor: Cs.Color.BLACK,
            outlineWidth: 3, style: Cs.LabelStyle.FILL_AND_OUTLINE, pixelOffset: new Cs.Cartesian2(0, -20),
            distanceDisplayCondition: new Cs.DistanceDisplayCondition(0, 2_500_000),
          },
        });
      }
      e.position = new Cs.ConstantPositionProperty(pos);
      e.billboard!.image = new Cs.ConstantProperty(trackIcon(tr.kind, tr.simulated, selected));
      e.billboard!.rotation = new Cs.ConstantProperty(-Cs.Math.toRadians(tr.heading ?? 0));
      e.label!.text = new Cs.ConstantProperty(trackLabel(tr));
      e.label!.fillColor = new Cs.ConstantProperty(tr.simulated ? Cs.Color.fromCssColorString("#f0abfc") : Cs.Color.WHITE);
      const trail: LonLat[] = live ? trailsRef.current.get(tr.id) ?? [] : (tr.trail ?? []);
      const tid = `trl|${tr.id}`;
      if (layers.rastros && trail.length > 1) {
        seen.add(tid);
        const flat = trail.flatMap(([lo, la]) => [lo, la]);
        const t2 = src.entities.getById(tid);
        const positions = Cs.Cartesian3.fromDegreesArray(flat);
        if (t2) t2.polyline!.positions = new Cs.ConstantProperty(positions);
        else src.entities.add({
          id: tid, polyline: { positions, width: 1.5, material: Cs.Color.fromCssColorString(LAYER_COLOR[layerOf(tr.kind)]).withAlpha(0.55) },
        });
      }
    }
    if (history && layers[layerOf(tracksRef.current.get(history.id)?.kind ?? "unidade")]) {
      seen.add("hist|line");
      const positions = Cs.Cartesian3.fromDegreesArray(history.points.flat());
      const h = src.entities.getById("hist|line");
      if (h) h.polyline!.positions = new Cs.ConstantProperty(positions);
      else src.entities.add({
        id: "hist|line", polyline: {
          positions, width: 2,
          material: new Cs.PolylineDashMaterialProperty({ color: Cs.Color.WHITE.withAlpha(0.85), dashLength: 12 }),
        },
      });
    }
    for (const e of [...src.entities.values]) if (!seen.has(e.id)) src.entities.remove(e);
    src.entities.resumeEvents();
  }, [ready, tracksVer, layers, filter, selection, live, history]);

  useEffect(() => {
    const Cs = C.current, src = ds.current.satelites;
    if (!ready || !Cs || !src) return;
    src.entities.removeAll();
    if (!layers.satelites) return;
    const yellow = Cs.Color.fromCssColorString(LAYER_COLOR.satelites);
    for (const s of sats) {
      const selected = selection?.kind === "sat" && selection.id === s.id;
      src.entities.add({
        id: `sat|${s.id}`, name: s.label,
        position: Cs.Cartesian3.fromDegrees(s.lon, s.lat, s.alt_km * 1000),
        point: { pixelSize: selected ? 11 : 7, color: yellow, outlineColor: Cs.Color.BLACK, outlineWidth: 1 },
        label: {
          text: s.label, font: "11px 'IBM Plex Mono', monospace", fillColor: yellow, outlineColor: Cs.Color.BLACK,
          outlineWidth: 3, style: Cs.LabelStyle.FILL_AND_OUTLINE, pixelOffset: new Cs.Cartesian2(0, -14),
          distanceDisplayCondition: new Cs.DistanceDisplayCondition(0, 30_000_000),
        },
      });
      if (layers.orbitas && s.orbita.length > 1) {
        src.entities.add({
          id: `sat|${s.id}#orbita`,
          polyline: {
            positions: Cs.Cartesian3.fromDegreesArrayHeights(s.orbita.flat()), width: selected ? 2 : 1,
            arcType: Cs.ArcType.NONE, material: yellow.withAlpha(selected ? 0.9 : 0.35),
          },
        });
      }
      if ((layers.coberturas || selected) && s.cobertura) {
        addPolygon(Cs, src, `sat|${s.id}#cobertura`, s.cobertura, LAYER_COLOR.coberturas, selected ? 0.18 : 0.08);
      }
    }
  }, [ready, sats, layers.satelites, layers.orbitas, layers.coberturas, selection]);

  useEffect(() => {
    const Cs = C.current, src = ds.current.eventos;
    if (!ready || !Cs || !src) return;
    src.entities.removeAll();
    src.entities.suspendEvents();
    for (const f of events?.features ?? []) {
      const p = f.properties as { kind: LayerKey; title: string; lat: number; lon: number; magnitude?: number };
      if (!layers[p.kind]) continue;
      const id = `evt|${f.id}`;
      const color = LAYER_COLOR[p.kind] ?? "#ffffff";
      if (f.geometry.type === "Polygon" || f.geometry.type === "MultiPolygon") {
        addPolygon(Cs, src, id, f.geometry, color, 0.45, p.title);
      } else {
        src.entities.add({
          id, name: p.title, position: Cs.Cartesian3.fromDegrees(p.lon, p.lat),
          point: {
            pixelSize: p.kind === "earthquake" ? 5 + 2 * Number(p.magnitude ?? 3) : p.kind === "fire" ? 4 : 7,
            color: Cs.Color.fromCssColorString(color).withAlpha(0.85),
          },
        });
      }
    }
    src.entities.resumeEvents();
  }, [ready, events, layers]);

  useEffect(() => {
    const Cs = C.current, src = ds.current.areas;
    if (!ready || !Cs || !src) return;
    src.entities.removeAll();
    src.entities.suspendEvents();
    for (const a of areas) {
      const key = areaLayer(a);
      if (!layers[key]) continue;
      const selected = selection?.kind === "area" && selection.id === String(a.id);
      const color = a.kind === "referencia" ? LAYER_COLOR[key] : AREA_COLOR[a.kind];
      addPolygon(Cs, src, `area|${a.id}`, a.geometry, color, selected ? 0.3 : a.kind === "referencia" ? 0.08 : 0.15, a.name);
    }
    if (coverage) {
      const preview = natural ? coverage.scene.scl?.rgb?.png : coverage.scene.scl?.previa_png;
      addPolygon(Cs, src, "cobertura|cena", coverage.geometry, "#2dd4bf", preview ? 0.04 : 0.64, "Cobertura da cena");
      if (preview) {
        src.entities.add({
          id: "cobertura|scl",
          rectangle: {
            coordinates: Cs.Rectangle.fromDegrees(...coverage.bbox), height: 1,
            material: new Cs.ImageMaterialProperty({ image: `data:image/png;base64,${preview}`, transparent: true }),
          },
        });
      }
    }
    src.entities.resumeEvents();
  }, [ready, areas, layers, selection, coverage, natural]);

  useEffect(() => {
    const Cs = C.current, src = ds.current.rotas;
    if (!ready || !Cs || !src) return;
    src.entities.removeAll();
    if (!layers.rotas) return;
    for (const r of routes) {
      const selected = selection?.kind === "route" && selection.id === String(r.id);
      const color = Cs.Color.fromCssColorString(ROUTE_COLOR[r.status]);
      src.entities.add({
        id: `rota|${r.id}`, name: r.name,
        polyline: {
          positions: Cs.Cartesian3.fromDegreesArray(r.waypoints.flatMap((w) => [w.lon, w.lat])),
          width: selected ? 4 : 2.5, arcType: Cs.ArcType.GEODESIC,
          material: r.status === "rascunho" ? new Cs.PolylineDashMaterialProperty({ color }) : color,
        },
      });
      r.waypoints.forEach((w, i) => src.entities.add({
        id: `rota|${r.id}#p${i}`, position: Cs.Cartesian3.fromDegrees(w.lon, w.lat),
        point: { pixelSize: 6, color, outlineColor: Cs.Color.BLACK, outlineWidth: 1 },
        label: selected ? {
          text: w.nome || `P${i + 1}`, font: "11px 'IBM Plex Mono', monospace", fillColor: Cs.Color.WHITE,
          outlineColor: Cs.Color.BLACK, outlineWidth: 3, style: Cs.LabelStyle.FILL_AND_OUTLINE,
          pixelOffset: new Cs.Cartesian2(0, -14),
        } : undefined,
      }));
      if (selected && r.analysis?.corredor) addPolygon(Cs, src, `rota|${r.id}#corredor`, r.analysis.corredor, ROUTE_COLOR[r.status], 0.1);
    }
    if (plannedAt && selection?.kind === "route") {
      src.entities.add({
        id: `rota|${selection.id}#posicao`, position: Cs.Cartesian3.fromDegrees(plannedAt.lon, plannedAt.lat),
        point: { pixelSize: 12, color: Cs.Color.WHITE, outlineColor: Cs.Color.BLACK, outlineWidth: 2 },
        label: {
          text: `planejado · ${plannedAt.fase}`, font: "11px 'IBM Plex Mono', monospace", fillColor: Cs.Color.WHITE,
          outlineColor: Cs.Color.BLACK, outlineWidth: 3, style: Cs.LabelStyle.FILL_AND_OUTLINE,
          pixelOffset: new Cs.Cartesian2(0, -16),
        },
      });
    }
  }, [ready, routes, layers.rotas, selection, plannedAt]);

  // Posição planejada da rota selecionada no instante da linha do tempo.
  const routeBucket = Math.floor(t / 15_000);
  useEffect(() => {
    if (selection?.kind !== "route") { setPlannedAt(undefined); return; }
    cop.routePosition(Number(selection.id), new Date(routeBucket * 15_000).toISOString())
      .then((p) => setPlannedAt(p.lat != null && p.lon != null ? { lat: p.lat, lon: p.lon, fase: p.fase ?? "" } : undefined))
      .catch(() => setPlannedAt(undefined));
  }, [selection, routeBucket]);

  useEffect(() => {
    if (!ready || !ufs.current) return;
    ufs.current.show = layers.ufs;
  }, [ready, layers.ufs]);

  useEffect(() => {
    const Cs = C.current, v = V.current;
    if (!ready || !Cs || !v) return;
    if (baseLayer.current) { v.imageryLayers.remove(baseLayer.current, true); baseLayer.current = undefined; }
    if (base === "mapa" && !LOCAL_MAPS) {
      baseLayer.current = v.imageryLayers.addImageryProvider(
        new Cs.OpenStreetMapImageryProvider({ url: "https://tile.openstreetmap.org/" }), 0);
      baseLayer.current.brightness = 0.45;
      baseLayer.current.saturation = 0;
      baseLayer.current.contrast = 1.2;
    } else {
      const img = imagery.find((i) => i.key === base);
      if (img && !LOCAL_MAPS) {
        baseLayer.current = v.imageryLayers.addImageryProvider(new Cs.UrlTemplateImageryProvider({
          url: img.url, maximumLevel: img.max_zoom, credit: img.atribuicao,
        }), 0);
      }
    }
  }, [ready, base, imagery]);

  // Seleção: indicador do Cesium e acompanhamento de câmera.
  useEffect(() => {
    const v = V.current;
    if (!ready || !v) return;
    const prefix: Record<string, string> = { track: "trk", sat: "sat", area: "area", event: "evt", route: "rota" };
    let entity: CesiumNS.Entity | undefined;
    if (!coverage && selection && prefix[selection.kind]) {
      const id = `${prefix[selection.kind]}|${selection.id}`;
      for (const src of Object.values(ds.current)) entity = entity ?? src.entities.getById(id);
    }
    v.selectedEntity = entity;
    v.trackedEntity = follow && selection?.kind !== "area" && selection?.kind !== "route" ? entity : undefined;
  }, [ready, selection, follow, tracksVer, sats, coverage]);

  // ------------------------------------------------------------------- ações da tela
  const flyTo = useCallback((lon: number, lat: number, height = 600_000) => {
    const Cs = C.current, v = V.current;
    if (Cs && v) v.camera.flyTo({ destination: Cs.Cartesian3.fromDegrees(lon, lat, height), duration: 1.2 });
  }, []);
  const flyToBox = useCallback((b: number[]) => {
    const Cs = C.current, v = V.current;
    if (!Cs || !v || b.length < 4) return;
    const pad = Math.max(0.2, (b[2] - b[0]) * 0.15, (b[3] - b[1]) * 0.15);
    v.camera.flyTo({ destination: Cs.Rectangle.fromDegrees(b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad), duration: 1.2 });
  }, []);
  const center = useCallback((): LonLat | undefined => {
    const Cs = C.current, v = V.current;
    if (!Cs || !v) return undefined;
    const c = v.camera.pickEllipsoid(new Cs.Cartesian2(v.canvas.clientWidth / 2, v.canvas.clientHeight / 2));
    if (!c) return undefined;
    const g = Cs.Cartographic.fromCartesian(c);
    return [Cs.Math.toDegrees(g.longitude), Cs.Math.toDegrees(g.latitude)];
  }, []);

  const select = useCallback((s: Selection, fly = false) => {
    setSelection(s);
    setHistory(undefined);
    if (s) {
      setRightTab("selecao"); setRightOpen(true);
      if (window.innerWidth <= 760) setLeftOpen(false);
    } else setFollow(false);
    if (!s || !fly) return;
    if (s.kind === "track") {
      const tr = tracksRef.current.get(s.id);
      if (tr) flyTo(tr.lon, tr.lat, 250_000);
    } else if (s.kind === "sat") {
      const sat = sats.find((x) => x.id === s.id);
      if (sat) flyTo(sat.lon, sat.lat, 6_000_000);
    } else if (s.kind === "area") {
      const a = areas.find((x) => String(x.id) === s.id);
      if (a) flyToBox(a.bbox);
    } else if (s.kind === "route") {
      const r = routes.find((x) => String(x.id) === s.id);
      if (r) {
        const lons = r.waypoints.map((w) => w.lon), lats = r.waypoints.map((w) => w.lat);
        flyToBox([Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)]);
      }
    } else if (s.kind === "alert") {
      const a = alerts.find((x) => String(x.id) === s.id);
      if (a?.lat != null && a.lon != null) flyTo(a.lon, a.lat, 300_000);
    } else if (s.kind === "event") {
      const f = events?.features.find((x) => String(x.id) === s.id);
      const p = f?.properties as { lat?: number; lon?: number } | undefined;
      if (p?.lat != null && p.lon != null) flyTo(p.lon, p.lat, 200_000);
    }
  }, [flyTo, flyToBox, sats, areas, routes, alerts, events]);
  selectRef.current = (s) => select(s);

  const finish = useCallback(() => {
    const pts = draftRef.current;
    const current = toolRef.current;
    if (current === "area" && pts.length >= 3) {
      setPending({ tool: "area", points: pts });
    } else if (current === "route" && pts.length >= 2) {
      setPending({ tool: "route", points: pts });
    } else {
      if (current === "area" || current === "route") {
        setNotice(current === "area" ? "Marque ao menos três vértices para fechar a área." : "Marque ao menos dois pontos na rota.");
      }
      return;
    }
    setSelection(null);
    setRightTab("selecao");
    setRightOpen(true);
    setTool("select");
  }, [setTool]);
  finishRef.current = finish;

  const capture = useCallback(() => {
    const v = V.current;
    if (!v) return;
    v.render();
    const a = document.createElement("a");
    a.href = v.canvas.toDataURL("image/png");
    a.download = `mirante-quadro-${new Date(t).toISOString().replace(/[:.]/g, "-")}.png`;
    a.click();
  }, [t]);

  const toggle2D = useCallback(() => {
    const v = V.current;
    if (!v) return;
    if (is2D) v.scene.morphTo3D(0.8); else v.scene.morphTo2D(0.8);
    setIs2D(!is2D);
  }, [is2D]);

  const refresh = useCallback(() => {
    loadAreas(); loadRoutes(); loadAlerts(); loadState(); loadEvents();
    if (layers.satelites) loadSats(live ? undefined : t);
    if (!live) setT((x) => x + 1);
  }, [loadAreas, loadRoutes, loadAlerts, loadState, loadEvents, loadSats, layers.satelites, live, t]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (document.querySelector(".obs-studio[open]")) return;
      const target = e.target as HTMLElement;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName) || target.isContentEditable || e.metaKey || e.ctrlKey) return;
      const k = e.key.toLowerCase();
      if (k === "escape") { setTool("select"); setPending(null); setFollow(false); }
      else if (k === "enter") finishRef.current();
      else if (k === "backspace" && draftRef.current.length) {
        draftRef.current = draftRef.current.slice(0, -1);
        setDraft(draftRef.current);
      } else if (k === "s") setTool("select");
      else if (k === "d") setTool("area");
      else if (k === "m") setTool("measure");
      else if (k === "r") setTool("route");
      else if (k === "f" && selection) setFollow((x) => !x);
      else if (k === "l") goLive();
      else if (k === " " && !live) { e.preventDefault(); setPlaying((x) => !x); }
      else return;
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setTool, selection, goLive, live]);

  // ------------------------------------------------------------------- derivados
  const tracks = tracksRef.current;
  const simulatedOnScreen = useMemo(() => [...tracks.values()].some((x) => x.simulated),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [tracksVer]);
  const exercise = !!state?.exercicio.ativo || simulatedOnScreen;
  const markings = useMemo(() => {
    const all = new Set<string>();
    for (const tr of tracks.values()) tr.markings.forEach((m) => all.add(m));
    alerts.forEach((a) => a.markings.forEach((m) => all.add(m)));
    areas.forEach((a) => a.markings.forEach((m) => all.add(m)));
    return [...all].sort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tracksVer, alerts, areas]);
  const openAlerts = alerts.filter((a) => a.status === "novo").length;
  const measure = tool === "measure" && draft.length > 0 ? {
    total: pathKm(cursor ? [...draft, cursor] : draft),
    leg: cursor ? bearing(draft[draft.length - 1], cursor) : undefined,
  } : undefined;
  const hint: Record<Tool, string> = {
    select: "",
    area: "Clique para marcar vértices. Duplo clique ou Enter fecha a área; botão direito desfaz; Esc cancela.",
    route: "Clique para marcar os pontos da rota. Duplo clique ou Enter conclui; botão direito desfaz; Esc cancela.",
    measure: "A linha branca mede a distância entre os pontos clicados. Esc limpa a medição.",
  };
  const start = anchor - windowH * 3_600_000;

  const ctx: CopCtx = {
    tracks, tracksVer, sats, areas, routes, alerts, events, state, imagery, layers,
    toggleLayer: (k) => setLayers((x) => ({ ...x, [k]: !x[k] })),
    base, setBase, eventDays, setEventDays, filter, setFilter, selection, select, pending,
    clearPending: () => setPending(null), t, live, canAnalyze, follow, setFollow, center, flyTo, flyToBox,
    showCoverage,
    showHistory: (id, points) => setHistory(points.length > 1 ? { id, points } : undefined),
    setNotice, plannedAt,
    reload: { areas: loadAreas, routes: loadRoutes, alerts: loadAlerts, state: loadState, events: loadEvents },
    startRoute: () => setTool("route"),
    setAlerts, seek, setStudioOpen,
  };

  return (
    <div className="cop">
      <div className="cop-globe" ref={el} />
      {handover && <ObservationStudio open setStudioOpen={setStudioOpen} briefKey={briefKey} close={() => {
        setHandover(false);
        if (briefKey) {
          setBriefKey(0);
          const url = new URL(location.href);
          url.searchParams.delete("ficha");
          window.history.replaceState(window.history.state, "", url);
        }
      }} />}
      <div className={`cop-banner ${exercise ? "exercise" : ""}`} role="status">
        <span>{markings.length ? markings.join(" · ") : "Ostensivo"}</span>
        {exercise && <span>· Exercício em curso: há dados simulados em tela ·</span>}
      </div>

      <div className="cop-toolbar" role="toolbar" aria-label="Ferramentas do mapa">
        <ToolButton icon={<MousePointer2 size={15} />} label="Selecionar" k="S" on={tool === "select"} onClick={() => setTool("select")} />
        <ToolButton icon={<Pentagon size={15} />} label="Área" k="D" on={tool === "area"} onClick={() => setTool("area")} disabled={!canAnalyze} />
        <ToolButton icon={<RouteIcon size={15} />} label="Rota" k="R" on={tool === "route"} onClick={() => setTool("route")} disabled={!canAnalyze} />
        <ToolButton icon={<Ruler size={15} />} label="Medir" k="M" on={tool === "measure"} onClick={() => setTool("measure")} />
        <span className="cop-sep" />
        <ToolButton icon={<Crosshair size={15} />} label="Seguir" k="F" on={follow} onClick={() => setFollow((x) => !x)} disabled={!selection} />
        <ToolButton icon={is2D ? <Globe size={15} /> : <MapIcon size={15} />} label={is2D ? "3D" : "2D"} onClick={toggle2D} />
        <ToolButton icon={<PanelsTopLeft size={15} />} label="Plantão" onClick={() => setHandover(true)} />
        <ToolButton icon={<Camera size={15} />} label="Capturar" onClick={capture} />
        <ToolButton icon={<RefreshCw size={15} />} label="Atualizar" onClick={refresh} />
      </div>

      {tool !== "select" && <div className="cop-hint">{hint[tool]}</div>}
      {error && <div className="cop-hint" style={{ background: "#7f1d1d" }}>{error}</div>}
      {coverage && !error && tool === "select" && (
        <div className="cop-hint cop-scene-legend">
          <strong>Arquivo · {coverage.scene.satelite} · {sceneTime(coverage.scene.data)}</strong>
          <small>{coverage.scene.fonte}{coverage.scene.consultada_em && " · consulta em " + sceneTime(coverage.scene.consultada_em)}</small>
          {coverage.scene.data && <button className="linkish" onClick={() => seek(Date.parse(coverage.scene.data))}>
            Sincronizar mapa com a captura
          </button>}
          {coverage.scene.scl ? <>
            {coverage.scene.scl.rgb && <div className="cop-row">
              <button className="btn btn-sm" aria-pressed={natural} onClick={() => setPhoto(true)}>Cor natural</button>
              <button className="btn btn-sm" aria-pressed={!natural} onClick={() => setPhoto(false)}>Classes SCL</button>
              <button className="btn btn-sm" onClick={coverage.dismiss}>Ocultar recorte</button>
            </div>}
            {natural ? <small>Foto limitada à área selecionada · Sentinel-2 · cor original a 10 m</small> : <>
            <div><span>Água</span><span>Vegetação</span><span>Sem vegetação</span><span>Nuvem</span><span>Sombra</span></div>
            <small>Classificação da área · Água inclui rios e lagos permanentes</small></>}
            <small>Contains modified Copernicus Sentinel data {coverage.scene.data.slice(0, 4)}</small>
          </> : <span>Em verde, a cobertura geométrica na área</span>}
        </div>
      )}
      {notice && !coverage && !error && tool === "select" && <div className="cop-hint">{notice}</div>}

      <aside className={`cop-left ${leftOpen ? "" : "closed"}`} aria-label="Camadas e busca">
        {leftOpen ? <LeftPanel ctx={ctx} onClose={() => setLeftOpen(false)} /> : (
          <button className="cop-tool" onClick={() => setLeftOpen(true)} title="Abrir painel de camadas">
            <Layers size={15} /> <ChevronRight size={14} />
          </button>
        )}
      </aside>

      {coverage && rightTab === "selecao" && !leftOpen && (
        <button className="cop-tool cop-scenes-return" onClick={coverage.dismiss}>
          <ChevronLeft size={15} /> Voltar às cenas
        </button>
      )}
      <aside className={`cop-right ${rightOpen ? "" : "closed"}${coverage && rightTab === "selecao" && rightOpen ? " preview" : ""}`} aria-label="Seleção, alertas e rotas">
        <RightPanel ctx={ctx} tab={rightTab} setTab={setRightTab} onClose={() => setRightOpen(false)} />
        {!rightOpen && (
          <button className="cop-tool" onClick={() => setRightOpen(true)} title="Abrir painel de alertas">
            <ChevronLeft size={14} /> <Bell size={15} /> {openAlerts > 0 && <span className="cop-mark">{openAlerts}</span>}
          </button>
        )}
      </aside>

      {measure && (
        <div className="cop-measure">
          Régua · {measure.total.toFixed(1)} km · {(measure.total / 1.852).toFixed(1)} NM
          {measure.leg != null && <> · rumo {measure.leg.toFixed(0)}°</>}
        </div>
      )}

      {base === "mapa" && !LOCAL_MAPS && <a className="cop-osm-credit" href="https://www.openstreetmap.org/copyright"
        target="_blank" rel="noreferrer">© OpenStreetMap contributors</a>}
      <div className="cop-timeline">
        <div className="cop-clock">
          {fmtTime(t, false)}
          <small>{new Date(t).toLocaleDateString("pt-BR")} · {live ? "mapa ao vivo" : t > Date.now() + 60_000 ? "previsão de órbitas" : "histórico"}</small>
        </div>
        <div className="cop-row">
          <button className={`cop-live btn btn-sm ${live ? "" : "off"}`} onClick={goLive} title="Ver o mais recente (L)">
            <span className="dot" /> Ao vivo
          </button>
          <button className="btn btn-sm" onClick={() => { if (live) goHistory(); setPlaying((x) => !x); }}
            title="Reproduzir histórico (espaço)">
            {playing ? <Pause size={14} /> : <Play size={14} />}
          </button>
        </div>
        <div className="cop-scrub">
          <input type="range" min={start} max={anchor} step={1000} value={Math.min(Math.max(t, start), anchor)}
            aria-label="Instante exibido"
            onChange={(e) => { if (live) goHistory(); setT(Number(e.target.value)); }} />
          <div className="ticks">
            {[0, 1, 2, 3, 4].map((i) => <span key={i}>{fmtTime(start + (i * (anchor - start)) / 4)}</span>)}
          </div>
        </div>
        <div className="cop-row">
          <div className="cop-speeds" role="group" aria-label="Velocidade">
            {SPEEDS.map((s) => (
              <button key={s.v} className={`btn btn-sm ${speed === s.v ? "btn-primary" : ""}`} onClick={() => setSpeed(s.v)}>{s.label}</button>
            ))}
          </div>
          <select value={windowH} onChange={(e) => { setWindowH(Number(e.target.value)); setAnchor(live ? Date.now() : t + 1_800_000); }}
            aria-label="Janela da linha do tempo" style={{ width: "auto" }}>
            {WINDOWS.map((w) => <option key={w} value={w}>{w < 48 ? `${w} h` : `${w / 24} dias`}</option>)}
          </select>
          <span className="muted small cop-coords" style={{ fontFamily: "var(--mono)", minWidth: 190 }}>
            {cursor ? fmtCoord(cursor[1], cursor[0]) : ""}
          </span>
        </div>
      </div>
    </div>
  );
}

function ToolButton({ icon, label, k, on, onClick, disabled }: {
  icon: React.ReactNode; label: string; k?: string; on?: boolean; onClick: () => void; disabled?: boolean;
}) {
  return (
    <button className={`cop-tool ${on ? "on" : ""}`} onClick={onClick} disabled={disabled} aria-pressed={on}
      title={k ? `${label} (${k})` : label}>
      {icon} <span className="label">{label}</span> {k && <kbd>{k}</kbd>}
    </button>
  );
}

