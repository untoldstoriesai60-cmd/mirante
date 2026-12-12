import { useState, useRef, useEffect } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  ArrowDownToLine,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  Play,
  Pause,
  ExternalLink,
  Grid2x2,
  RotateCcw,
} from "lucide-react";
import { fmt, fmtInt } from "../lib/format";
import { download } from "../lib/solutions";
import census from "../lib/populacao-uf.json";
import "./population.css";

const { years } = census;
const states: Record<string, { name: string; values: number[] }> = census.states;
const last = years.length - 1;
const sums = years.map((_, i) => Object.values(states).reduce((n, s) => n + s.values[i], 0));
const tones = ["#23506a", "#197e91", "#22ada9", "#94dbb6"];
const labels = ["< 2 mi", "2 a < 5 mi", "5 a < 10 mi", "10 mi ou mais"];
type Controller = { paint: (index: number, state: string, grid: boolean) => void; reset: () => void };

function Earth({
  index,
  uf,
  grid,
  pick,
}: {
  index: number;
  uf: string;
  grid: boolean;
  pick: (code: string) => void;
}) {
  const el = useRef<HTMLDivElement>(null);
  const [draw, setDraw] = useState<Controller>();
  const [failed, setFailed] = useState(false);
  const onPick = useRef(pick);
  onPick.current = pick;
  useEffect(() => {
    let viewer: import("cesium").Viewer | undefined;
    let closed = false;
    (async () => {
      (window as unknown as { CESIUM_BASE_URL: string }).CESIUM_BASE_URL = CESIUM_BASE_URL;
      const C = await import("cesium");
      if (closed || !el.current) return;
      C.Ion.defaultAccessToken = "";
      const sat = await C.TileMapServiceImageryProvider.fromUrl(
        C.buildModuleUrl("Assets/Textures/NaturalEarthII/"),
      );
      if (closed || !el.current) return;
      const v = (viewer = new C.Viewer(el.current, {
        baseLayer: new C.ImageryLayer(sat, { saturation: 0.25, brightness: 0.54, contrast: 1.18 }),
        animation: false,
        baseLayerPicker: false,
        fullscreenButton: false,
        geocoder: false,
        homeButton: false,
        infoBox: false,
        timeline: false,
        selectionIndicator: false,
        sceneModePicker: false,
        navigationHelpButton: false,
        terrainProvider: new C.EllipsoidTerrainProvider(),
        requestRenderMode: true,
        maximumRenderTimeChange: Infinity,
      }));
      v.scene.skyAtmosphere!.show = true;
      v.scene.globe.showGroundAtmosphere = false;
      v.scene.globe.baseColor = C.Color.fromCssColorString("#16232c");
      v.scene.backgroundColor = C.Color.BLACK;
      const lines = v.imageryLayers.addImageryProvider(
        new C.GridImageryProvider({
          cells: 12,
          color: C.Color.WHITE.withAlpha(0.17),
          glowWidth: 0,
          glowColor: C.Color.TRANSPARENT,
          backgroundColor: C.Color.TRANSPARENT,
        }),
      );
      lines.alpha = 0.55;
      const reset = () => v.camera.setView({ destination: C.Cartesian3.fromDegrees(-57, -17, 10700000) });
      reset();
      const layer = await C.GeoJsonDataSource.load("/br-ufs.geojson", {
        stroke: C.Color.fromCssColorString("#abd7d7").withAlpha(0.85),
        strokeWidth: 1,
      });
      if (closed) return;
      await v.dataSources.add(layer);
      if (closed) return;
      v.selectedEntityChanged.addEventListener((item) => {
        const code = item?.properties?.uf?.getValue();
        if (code && Object.hasOwn(states, code)) {
          v.selectedEntity = undefined;
          onPick.current(code);
        }
      });
      // A maioria das UFs fica na mesma faixa entre duas edições da série.
      const painted = new Map<string, string>();
      const paint = (i: number, state: string, displayGrid: boolean) => {
        lines.show = displayGrid;
        for (const e of layer.entities.values) {
          const code = e.properties?.uf?.getValue();
          if (!e.polygon || !Object.hasOwn(states, code)) continue;
          const n = states[code].values[i];
          const band = n < 2e6 ? 0 : n < 5e6 ? 1 : n < 1e7 ? 2 : 3;
          const color = code === state ? "#f7ba5e" : tones[band];
          if (painted.get(e.id) === color) continue;
          painted.set(e.id, color);
          e.polygon.material = new C.ColorMaterialProperty(C.Color.fromCssColorString(color).withAlpha(0.92));
        }
        v.scene.requestRender();
      };
      setDraw({ paint, reset });
    })().catch(() => {
      if (!closed) setFailed(true);
    });
    return () => {
      closed = true;
      if (viewer && !viewer.isDestroyed()) viewer.destroy();
    };
  }, []);
  useEffect(() => draw?.paint(index, uf, grid), [draw, index, uf, grid]);
  return (
    <>
      <div ref={el} className="atlas-sphere" aria-label="Mapa 3D das unidades da Federação" />
      {!draw && (
        <div className="sphere-message">
          {failed
            ? "Globo indisponível. Use a lista de UFs e a série temporal ou abra o mapa 2D."
            : "Carregando globo…"}
        </div>
      )}
      <button
        className="sphere-home"
        title="Voltar ao Brasil"
        aria-label="Voltar ao Brasil"
        onClick={() => draw?.reset()}
        disabled={!draw}
      >
        <RotateCcw size={15} />
      </button>
    </>
  );
}

export default function PopulationGlobe() {
  const [params, setParams] = useSearchParams();
  const initial = params.get("uf") ?? "SP";
  const uf = Object.hasOwn(states, initial) ? initial : "SP";
  const start = years.indexOf(Number(params.get("ano")));
  const index = start < 0 ? last : start;
  const [playing, setPlaying] = useState(false);
  const [grid, setGrid] = useState(true);
  const [expanded, setExpanded] = useState(() => window.innerWidth > 760);
  const state = states[uf],
    values = state.values;
  const top = Math.max(...values);
  const select = (code: string, i: number) =>
    setParams({ uf: code, ano: String(years[i]) }, { replace: true });
  const go = (i: number) => {
    setPlaying(false);
    select(uf, i);
  };
  useEffect(() => {
    if (!playing) return;
    if (index === last) {
      setPlaying(false);
      return;
    }
    const id = window.setTimeout(
      () => setParams({ uf, ano: String(years[index + 1]) }, { replace: true }),
      1150,
    );
    return () => clearTimeout(id);
  }, [playing, index, uf, setParams]);
  const change = (values[index] / values[0] - 1) * 100;
  const delta = index > 0 ? values[index] - values[index - 1] : 0;
  function save() {
    download(
      "mirante-populacao-" + uf + ".csv",
      "\uFEFF" +
        [
          "ano;uf;populacao_estimada;total_ufs",
          ...years.map((y, i) => [y, uf, values[i], sums[i]].join(";")),
        ].join("\r\n"),
      "text/csv;charset=utf-8",
    );
  }
  return (
    <div className="page full">
      <div className="population-globe">
        <Earth index={index} uf={uf} grid={grid} pick={(code) => select(code, index)} />
        <div className="globe-tools globe-surface">
          <Link aria-current="page" to={"/geo/3d?uf=" + uf + "&ano=" + years[index]}>
            População
          </Link>
          <Link to={"/geo/3d?modo=atual&uf=" + uf + "&ano=" + years[index]}>Cadastros e eventos</Link>
          <button
            onClick={() => setGrid(!grid)}
            aria-pressed={grid}
            title="Grade geográfica"
            aria-label="Grade geográfica"
          >
            <Grid2x2 size={15} />
          </button>
        </div>
        <div className="globe-detail globe-surface">
          <button className="globe-toggle" onClick={() => setExpanded(!expanded)} aria-expanded={expanded}>
            <span>Atlas · {years[index]}</span>
            <ChevronDown size={16} />
          </button>
          <h2>{state.name}</h2>
          <strong data-testid="population-uf">{fmtInt(values[index])}</strong>
          <span>habitantes estimados</span>
          {expanded && (
            <>
              <select
                aria-label="Estado ou Distrito Federal"
                value={uf}
                onChange={(e) => select(e.target.value, index)}
              >
                {Object.entries(states).map(([code, v]) => (
                  <option key={code} value={code}>
                    {code} · {v.name}
                  </option>
                ))}
              </select>
              <dl>
                <div>
                  <dt>Brasil</dt>
                  <dd>{fmtInt(sums[index])}</dd>
                </div>
                <div>
                  <dt>Parcela do país</dt>
                  <dd>{fmt((values[index] * 100) / sums[index])}%</dd>
                </div>
                {index > 0 && (
                  <div title="Diferença de habitantes em relação à edição anterior">
                    <dt>Variação vs. {years[index - 1]}</dt>
                    <dd>
                      {delta > 0 ? "+" : ""}
                      {fmtInt(delta)}
                    </dd>
                  </div>
                )}
                <div>
                  <dt>Desde {years[0]}</dt>
                  <dd>
                    {change > 0 ? "+" : ""}
                    {fmt(change)}%
                  </dd>
                </div>
              </dl>
              <div className="globe-key">
                {tones.map((color, i) => (
                  <span key={color}>
                    <i style={{ background: color }} />
                    {labels[i]}
                  </span>
                ))}
                <span>
                  <i style={{ background: "#f7ba5e" }} />
                  UF em foco
                </span>
              </div>
              <Link to={"/atlas/municipios?uf=" + uf + "&medida=population"}>Municípios · edição 2026</Link>
              <button className="globe-csv" onClick={save}>
                <ArrowDownToLine size={14} /> Baixar série CSV
              </button>
              <span className="globe-credit">Limites aproximados · Natural Earth</span>
            </>
          )}
        </div>
        <section className="globe-surface globe-time" aria-label="Linha do tempo da população">
          <div className="globe-timebar">
            <div>
              <b>
                {uf} · {years[index]}
              </b>
              <span>Estimativa de população</span>
            </div>
            <div>
              <button
                title="Ano anterior disponível"
                aria-label="Ano anterior disponível"
                disabled={index === 0}
                onClick={() => go(index - 1)}
              >
                <ChevronLeft size={15} />
              </button>
              <button
                className="globe-play"
                aria-label={playing ? "Pausar série" : "Reproduzir série"}
                onClick={() => {
                  if (!playing && index === last) select(uf, 0);
                  setPlaying(!playing);
                }}
              >
                {playing ? <Pause size={16} /> : <Play size={16} />}
              </button>
              <button
                title="Próximo ano disponível"
                aria-label="Próximo ano disponível"
                disabled={index === last}
                onClick={() => go(index + 1)}
              >
                <ChevronRight size={15} />
              </button>
            </div>
            <a href="https://sidra.ibge.gov.br/tabela/6579" target="_blank" rel="noreferrer">
              IBGE · 6579 <ExternalLink size={11} aria-hidden />
            </a>
          </div>
          <div
            className="globe-years"
            style={{ gridTemplateColumns: "repeat(" + years.length + ",minmax(0,1fr))" }}
          >
            {years.map((y, i) => (
              <button
                key={y}
                title={y + " · " + fmtInt(values[i])}
                aria-label={"Selecionar " + y}
                aria-description={fmtInt(values[i]) + " habitantes estimados"}
                aria-pressed={index === i}
                onClick={() => go(i)}
              >
                <i style={{ height: Math.round((values[i] * 100) / top) + "%" }} />
                <span>{y}</span>
              </button>
            ))}
          </div>
          <small>
            {years.length} edições · Sem estimativas em 2007, 2010, 2022 e 2023 nesta tabela. Revisões podem
            afetar comparações.
          </small>
        </section>
      </div>
    </div>
  );
}
