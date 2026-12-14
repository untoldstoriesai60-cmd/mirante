import { type ReactNode, useEffect, useRef, useState } from "react";
import { BookOpen, Camera, Check, ChevronLeft, ChevronRight, Cloud, Images, Link2, Map, Pin, Satellite, X } from "lucide-react";
import { AUTH_ENABLED } from "../lib/auth";
import { api } from "../lib/api";
import { type Projects } from "../lib/cases";
import { type Area, type ObsQuestion, type Scene, cop, sceneTime } from "../lib/cop";
import { LocalVideo } from "./LocalVideo";
import { SceneComparison, day, pct } from "./SceneComparison";
import "./observation.css";

type Query = {
  area: Area; question: ObsQuestion; mapped?: Scene; coverage: number; cloud: number; scenes: Scene[];
  onMeasure: (scene: Scene) => void; onMap: (scene: Scene) => void;
};
type Summary = {
  id: number; nome: string; projeto: number | null; pergunta: ObsQuestion; autor: string; em: string; versao: number;
};
type Brief = Summary & {
  area: Area; cenas: Scene[]; cobertura_min: number; nuvens_max: number; metodo: string;
  notas: { texto: string; autor: string; em: string }[]; pode_editar: boolean; area_alterada: boolean;
};
const questions: Partial<Record<ObsQuestion, string>> = {
  alagamento: "Áreas alagadas e cheias", fogo: "Focos de calor e queimadas",
  desmatamento: "Desmatamento ou degradação", mudanca: "Mudanças na paisagem",
};
const message = (e: unknown) => e instanceof Error ? e.message : String(e);
const endpoint = "/cop/plantao";

export function ObservationStudio({ query, briefKey, open, setStudioOpen, close }: {
  query?: Query; briefKey?: number; open: boolean; setStudioOpen: (isOpen: boolean) => void; close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [tab, setTab] = useState<"compare" | "brief" | "local">(query ? "compare" : "brief");
  const [current, setCurrent] = useState(briefKey ?? 0);
  const [projects, setProjects] = useState<Projects["projects"]>([]);
  const [projectError, setProjectError] = useState("");
  useEffect(() => {
    if (!open) return;
    const el = ref.current!;
    el.showModal();
    setStudioOpen(true);
    api.get<Projects>("/projects").then((res) => { setProjects(res.projects); setProjectError(""); })
      .catch(() => setProjectError("Projetos indisponíveis."));
    return () => { el.close(); setStudioOpen(false); };
  }, [open, setStudioOpen]);

  const leave = () => {
    if (query) setTab("compare");
    close();
  };
  return <dialog ref={ref} className="obs-studio" aria-label="Observação do Mirante"
    onCancel={(e) => { e.preventDefault(); leave(); }}>
    <header className="obs-top">
      <div className="obs-brand"><img src="/mirante.svg" alt="" />Mirante <span>Observação</span></div>
      <nav>
        {query && <button aria-pressed={tab === "compare"} onClick={() => setTab("compare")}><Images />Comparar</button>}
        <button aria-pressed={tab === "brief"} onClick={() => { setCurrent(0); setTab("brief"); }}><BookOpen />Plantão</button>
        <button aria-pressed={tab === "local"} onClick={() => setTab("local")}><Camera />Vídeo local</button>
      </nav>
      <button title="Voltar ao mapa" onClick={leave}><X />Voltar ao mapa</button>
    </header>
    {query && <Archive query={query} visible={open && tab === "compare"} projects={projects} projectError={projectError}
      saved={(id) => { setCurrent(id); setTab("brief"); }} />}
    {open && tab === "brief" && <Briefs projects={projects} current={current} select={setCurrent} />}
    {open && tab === "local" && <LocalVideo />}
  </dialog>;
}

function Metrics({ scene, question }: { scene: Scene; question: ObsQuestion }) {
  const scl = scene.scl!;
  return <>
    <h3><Cloud /> Nuvens na captura</h3>
    <div className="obs-metrics">
      <div><small>Bloco inteiro</small><strong>{pct(scene.nuvens)}</strong></div>
      <div><small>Nesta área</small><strong>{pct(scl.nuvens)}</strong></div>
    </div>
    <p>{scl.pixels_nuvens.toLocaleString("pt-BR")} de {scl.pixels.toLocaleString("pt-BR")} pixels válidos com nuvens. {pct(scl.dados_pct)} da área com dados.</p>
    {scene.triagem !== "revisar" && <p className="obs-warning">{scene.motivo}</p>}
    {question === "alagamento" && <p>Azul inclui rios e lagos permanentes. Compare com um período seco antes de atribuir a água à cheia.</p>}
    <details><summary>Fonte e integridade</summary>
      <small>{scene.fonte} · {scene.colecao} · {scene.id}</small>
      <small>Captura em {sceneTime(scene.data)}</small>
      {scene.consultada_em && <small>Consulta em {sceneTime(scene.consultada_em)}</small>}
      <small>SHA-256 · SCL original</small><code>{scl.sha256}</code>
      {scl.rgb && <><small>SHA-256 · prévia em cor natural</small><code>{scl.rgb.sha256}</code></>}
    </details>
  </>;
}

function Archive({ query, visible, projects, projectError, saved }: {
  query: Query; visible: boolean; projects: Projects["projects"]; projectError: string; saved: (key: number) => void;
}) {
  const { scenes, area, question, coverage, cloud, onMeasure, onMap } = query;
  const complete = scenes.filter((s) => (s.cobertura ?? 0) >= coverage);
  const [partial, setPartial] = useState(!complete.length);
  const list = partial ? scenes : complete;
  const [id, setId] = useState("");
  const [pin, setPin] = useState("");
  const scene = list.find((s) => s.id === id) ?? list[0];
  const refScene = list.find((s) => s.id === pin);
  const reference = refScene?.id !== scene.id ? refScene : undefined;
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [project, setProject] = useState(area.project_id ?? 0);
  const [note, setNote] = useState("");
  const started = useRef(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);
  const index = list.indexOf(scene);

  async function choose(item: Scene, retry = false) {
    setId(item.id);
    setError("");
    if (!retry && (item.scl?.rgb || item.scl?.rgb_error)) return;
    setBusy("Medindo nuvens e lendo cor natural…");
    try {
      const result = await cop.measureScene(area.id, item.id, coverage, cloud, true, area.revision);
      if (mounted.current) onMeasure(result);
    } catch (e) { setError(message(e)); } finally { setBusy(""); }
  }
  useEffect(() => {
    if (!visible) return;
    const initial = !started.current;
    started.current = true;
    const mapped = scenes.find((s) => s.id === query.mapped?.id);
    if (!initial && (!mapped || mapped.id === id)) return;
    if (mapped && !list.includes(mapped)) setPartial(true);
    // Há cenas que cobrem a área, mas só mostram nuvens. Priorize a escolha no mapa,
    // medições locais e, por último, a captura com menor nebulosidade no bloco.
    const first = mapped ?? list.find((s) => s.scl) ?? list.reduce((best, s) =>
      (s.nuvens ?? 101) < (best.nuvens ?? 101) ? s : best);
    void choose(first);
  }, [visible]);

  async function save() {
    setBusy("Conferindo as fontes no INPE…"); setError("");
    try {
      const result = await api.post<Brief>(endpoint, {
        area_id: area.id, revisao: area.revision, projeto: project || null,
        pergunta: question, cobertura_min: coverage, nuvens_max: cloud,
        cenas: (reference ? [reference, scene] : [scene]).map((s) => ({
          item_id: s.id, sha256: s.scl!.sha256, cor_sha256: s.scl!.rgb?.sha256,
        })), nota: note.trim(),
      });
      setNote("");
      saved(result.id);
    } catch (e) { setError(message(e)); } finally { setBusy(""); }
  }
  return <div className="obs-grid" hidden={!visible}>
    <aside className="obs-side">
      <AreaHeader area={area} question={question} />
      <h3><Satellite /> Acervo Sentinel-2</h3>
      {complete.length > 0 && complete.length < scenes.length && <label className="obs-row obs-toggle">
        <input type="checkbox" checked={partial} disabled={!!busy} onChange={(e) => {
          setPartial(e.target.checked);
          if (!e.target.checked) {
            if (!complete.includes(scene)) void choose(complete[0]);
            if (!complete.some((s) => s.id === pin)) setPin("");
          }
        }} />Incluir cobertura abaixo de {coverage}%
      </label>}
      {list.map((s) => <button key={s.id} className="obs-choice" disabled={!!busy} aria-pressed={scene === s}
        onClick={() => choose(s)} title={s.id}>
        {s.scl ? <img src={"data:image/png;base64," + (s.scl.rgb?.png ?? s.scl.previa_png)} alt="" /> : <Images />}
        <span><b>{sceneTime(s.data)} {s.id === pin && <Pin />}</b>
          <small>{s.satelite} · {pct(s.cobertura)} coberto</small>
          <small>{s.scl ? pct(s.scl.nuvens) + " de nuvens na área" : pct(s.nuvens) + " de nuvens no bloco"}</small>
        </span>
      </button>)}
      <p>Fixe uma captura e escolha outra para comparar datas. O recorte segue os limites da área selecionada no mapa.</p>
      <p>Imagens de arquivo. A resolução de 10 m por pixel não permite distinguir carros individuais.</p>
    </aside>
    <section className="obs-stage">
      <div className="obs-actions">
        <div><span className="obs-flag">Arquivo</span> {reference && sceneTime(reference.data) + "  /  "}{sceneTime(scene.data)}</div>
        <div className="obs-row">
          <button disabled={!scene.scl || !!busy} aria-pressed={!!pin}
            onClick={() => setPin(pin ? "" : scene.id)}><Pin />{pin ? "Soltar referência" : "Fixar referência"}</button>
          <button disabled={!scene.scl || !!busy} onClick={() => onMap(scene)}><Map />Ver no mapa</button>
        </div>
      </div>
      {busy && <div role="status">{busy}</div>}
      {error && <div role="alert">{error}</div>}
      {scene.scl?.rgb_error && <div className="obs-warning">{scene.scl.rgb_error}
        <button disabled={!!busy} onClick={() => choose(scene, true)}>Tentar de novo</button></div>}
      {scene.scl ? <SceneComparison scene={scene} reference={reference} area={area} />
        : <div className="obs-frame"><div className="obs-welcome"><Satellite /><h2>{busy ? "Consultando o INPE" : "Prévia indisponível"}</h2>
          <p>{scene.satelite} · {sceneTime(scene.data)}</p>
          {!busy && <button onClick={() => choose(scene, true)}>Tentar de novo</button>}</div></div>}
      <div className="obs-dates" aria-label="Linha do tempo do acervo">
        <button title="Captura anterior" disabled={!!busy || index >= list.length - 1} onClick={() => choose(list[index + 1])}><ChevronLeft /></button>
        {[...list].reverse().map((s) => <button key={s.id} title={s.id} aria-pressed={s === scene} disabled={!!busy} onClick={() => choose(s)}>
          {s.scl && <Check />}{day(s)}{s.id === pin && <Pin />}</button>)}
        <button title="Próxima captura" disabled={!!busy || index <= 0} onClick={() => choose(list[index - 1])}><ChevronRight /></button>
      </div>
    </section>
    <aside className="obs-side">
      {scene.scl && <Metrics scene={scene} question={question} />}
      <h3><BookOpen /> Passagem de plantão</h3>
      <p>{reference ? "Duas capturas" : "Uma captura"} · {reference && day(reference) + " e "}{day(scene)}</p>
      <label>Destino
        <select value={project} aria-label="Destino" disabled={!!area.project_id || !!busy} onChange={(e) => setProject(Number(e.target.value))}>
          {!area.project_id && <option value={0}>{AUTH_ENABLED ? "Só para mim" : "Conta local"}</option>}
          {projects.filter((p) => p.can_edit || p.id === area.project_id).map((p) => <option value={p.id} key={p.id}>{p.name}</option>)}
          {area.project_id && !projects.some((p) => p.id === area.project_id) && <option value={area.project_id}>Projeto da área</option>}
        </select>
      </label>
      {projectError && <p>{projectError}</p>}
      <Note text={note} setText={setNote} busy={!!busy} />
      <button className="obs-primary" disabled={!scene.scl || !!busy || note.trim().length < 5} onClick={save}>Guardar ficha</button>
      <small>{!AUTH_ENABLED ? "Sem login, todos usam a conta local." : project ? "Visível aos membros autorizados do projeto." : "Vinculada à sua conta."} As prévias e medições ficam disponíveis na ficha.</small>
    </aside>
  </div>;
}

function Note({ text, setText, busy }: { text: string; setText: (v: string) => void; busy: boolean }) {
  return <label>Nota de plantão
    <textarea aria-label="Nota de plantão" value={text} onChange={(e) => setText(e.target.value)} disabled={busy}
      maxLength={1500} rows={3} placeholder="O que foi visto e o que falta conferir?" />
  </label>;
}

function AreaHeader({ area, question }: { area: Area; question: ObsQuestion }) {
  return <div className="obs-area"><h2>{area.name}</h2><span>{questions[question]}</span>
    <small>{area.area_km2.toLocaleString("pt-BR")} km² · horários locais</small></div>;
}

function Briefs({ current, select, projects }: {
  current: number; select: (id: number) => void; projects: Projects["projects"];
}) {
  const [items, setItems] = useState<Summary[]>();
  const [brief, setBrief] = useState<Brief>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [link, setLink] = useState("");
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let active = true;
    setError(""); setLink(""); setBrief(undefined);
    api.get<Summary[]>(endpoint).then((results) => {
      if (!active) return;
      setItems(results);
      if (!current && results.length) select(results[0].id);
    }).catch((e) => { if (active) setError(message(e)); });
    if (current) api.get<Brief>(endpoint + "/" + current).then((result) => {
      if (active) setBrief(result);
    }).catch((e) => { if (active) setError(message(e)); });
    return () => { active = false; };
  }, [current, select, reload]);
  const destination = (p: number | null) => p ? projects.find((x) => x.id === p)?.name ?? "Projeto #" + p : AUTH_ENABLED ? "Só para mim" : "Conta local";
  const scene = brief?.cenas.at(-1);
  const reference = brief && brief.cenas.length === 2 ? brief.cenas[0] : undefined;
  async function append() {
    if (!brief) return;
    setBusy(true); setError("");
    try {
      const result = await api.post<Brief>(endpoint + "/" + brief.id + "/notas", { nota: note, versao: brief.versao });
      setBrief(result); setNote("");
    } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }
  async function copyLink() {
    const url = new URL(location.href);
    url.searchParams.set("ficha", String(current));
    try { await navigator.clipboard.writeText(url.href); setLink("Link copiado. O acesso continua restrito."); }
    catch { setLink(url.href); }
  }
  let content: ReactNode = <section className="obs-stage obs-empty">
    <div className="obs-welcome"><BookOpen /><h2>{error || (!current && items ? "Sem fichas de plantão" : "Abrindo plantão…")}</h2>
      <p>Para registrar uma análise, selecione uma área no mapa, busque cenas e abra “Comparar imagens”.</p></div>
  </section>;
  if (brief && scene) content = <>
    <section className="obs-stage">
      <div className="obs-actions"><div><span className="obs-flag">Ficha #{brief.id}</span>
        {reference && sceneTime(reference.data) + "  /  "}{sceneTime(scene.data)}</div>
        <button onClick={copyLink}><Link2 />Copiar link</button>
      </div>
      {link && <div role="status">{link}</div>}
      {brief.area_alterada && <div className="obs-warning">A área mudou. Esta ficha conserva o recorte original.</div>}
      <SceneComparison key={brief.id} scene={scene} reference={reference} area={brief.area} />
    </section>
    <aside className="obs-side">
      <AreaHeader area={brief.area} question={brief.pergunta} />
      <h3>Histórico · {destination(brief.projeto)}</h3>
      {brief.notas.map((n, i) => <div className="obs-note" key={i}><small>{n.autor} · {sceneTime(n.em)}</small>{n.texto}</div>)}
      {brief.pode_editar && <>
        <Note text={note} setText={setNote} busy={busy} />
        <button className="obs-primary" disabled={busy || note.trim().length < 5} onClick={append}>Acrescentar nota</button>
      </>}
      {error && <p role="alert">{error}</p>}
      <h3>Critérios de revisão</h3>
      <small>Cobertura ≥ {pct(brief.cobertura_min)} · nuvens ≤ {pct(brief.nuvens_max)} · {brief.metodo}</small>
      {brief.cenas.map((s) => <details key={s.id}><summary>{sceneTime(s.data)} · {pct(s.scl?.nuvens)} de nuvens</summary>
        <Metrics scene={s} question={brief.pergunta} /></details>)}
    </aside>
  </>;
  return <div className="obs-grid">
    <aside className="obs-side">
      <h2>Plantão</h2>
      <small>Últimas 50 fichas acessíveis</small>
      <button disabled={busy} onClick={() => setReload(reload + 1)}>Atualizar fichas</button>
      {items?.map((b) => <button className="obs-choice" key={b.id} disabled={busy}
        aria-pressed={current === b.id} onClick={() => { if (current !== b.id) setNote(""); select(b.id); }}>
        <span><b>#{b.id} · {b.nome}</b><small>{destination(b.projeto)}</small><small>{b.autor} · {sceneTime(b.em)}</small></span>
      </button>)}
    </aside>
    {content}
  </div>;
}
