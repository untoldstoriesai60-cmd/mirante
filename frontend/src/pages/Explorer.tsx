import { type ReactNode, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft, ArrowRightLeft, Download, Link2, ListPlus, Plus, Save, Search, Trash2, X } from "lucide-react";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Page } from "../components/ui";
import {
  type ChartResult, type ChartSpec, type ExploreResult, type ExploreType, type Filter, type LinkSummary,
  type PropertyInfo, type SavedItem, explorer,
} from "../lib/analysis";
import { useAsync, useCanAnalyze } from "../lib/hooks";
import { errorText } from "../lib/platform";
import "./analysis.css";

const SET_COLORS = ["#1d4ed8", "#c2410c"];
const PAGE = 50;

interface ViewState { filtros: Filter[]; graficos: ChartSpec[] | null; comparacao: Filter[] | null }

const EMPTY_VIEW: ViewState = { filtros: [], graficos: null, comparacao: null };

function decode(raw: string | null): ViewState {
  if (!raw) return EMPTY_VIEW;
  try {
    const v = JSON.parse(decodeURIComponent(escape(atob(raw))));
    return { filtros: v.filtros ?? [], graficos: v.graficos ?? null, comparacao: v.comparacao ?? null };
  } catch {
    return EMPTY_VIEW;
  }
}

function encode(v: ViewState): string {
  return btoa(unescape(encodeURIComponent(JSON.stringify(v))));
}

const fmtNum = (n: number | null | undefined, digits = 0) =>
  n === null || n === undefined ? "—" : n.toLocaleString("pt-BR", { maximumFractionDigits: digits });

export default function Explorer() {
  const [params, setParams] = useSearchParams();
  const tipo = params.get("tipo");
  const view = useMemo(() => decode(params.get("v")), [params]);
  const go = (t: string | null, v: ViewState = EMPTY_VIEW) => {
    const next = new URLSearchParams();
    if (t) {
      next.set("tipo", t);
      if (v.filtros.length || v.graficos || v.comparacao) next.set("v", encode(v));
    }
    setParams(next);
  };
  if (!tipo) return <Home open={go} />;
  return <Exploration key={tipo} tipo={tipo} view={view} setView={(v) => go(tipo, v)} open={go} />;
}

// --------------------------------------------------------------------------- início
function Home({ open }: { open: (t: string, v?: ViewState) => void }) {
  const types = useAsync(() => explorer.types(), []);
  const saved = useAsync(() => explorer.saved(), []);
  const [q, setQ] = useState("");
  const shown = (types.data ?? []).filter((t) => `${t.label} ${t.key} ${t.description}`.toLowerCase().includes(q.toLowerCase()));
  const openSaved = (s: SavedItem) => {
    if (s.tipo_salvo === "lista") open(s.tipo, { ...EMPTY_VIEW, filtros: [{ op: "lista", id: s.id, rotulo: `Na lista ${s.nome}` }] });
    else open(s.tipo, { filtros: s.spec.filtros ?? [], graficos: s.spec.graficos ?? null, comparacao: s.spec.comparacao ?? null });
  };
  return (
    <Page title="Explorador de objetos"
      subtitle="Escolha um tipo de objeto da ontologia para filtrar, ver a distribuição das propriedades, seguir vínculos para outros tipos e comparar conjuntos. Só aparece o que suas habilitações permitem ver.">
      <div className="g-main grid">
        <Card title="Tipos de objeto" extra={
          <label className="inline explorer-search"><Search size={15} aria-hidden />
            <input aria-label="Buscar tipo" placeholder="Buscar tipo" value={q} onChange={(e) => setQ(e.target.value)} />
          </label>}>
          {types.loading && !types.data ? <Loading /> : types.error ? <ErrorBox error={types.error} /> : (
            <div className="type-grid">
              {shown.map((t) => <TypeCard key={t.key} t={t} onOpen={() => open(t.key)} />)}
              {!shown.length && <Empty>Nenhum tipo com esse nome.</Empty>}
            </div>
          )}
        </Card>
        <Card title="Explorações e listas salvas">
          {saved.loading && !saved.data ? <Loading /> : saved.error ? <ErrorBox error={saved.error} /> : saved.data?.length ? (
            <div className="list">
              {saved.data.map((s) => (
                <div key={s.id} className="list-item wrap">
                  <button className="link-button" onClick={() => openSaved(s)}>
                    <strong>{s.nome}</strong>
                    <span className="muted small"> · {s.tipo_salvo === "lista" ? `lista com ${s.objetos} objetos` : s.tipo_salvo === "comparacao" ? "comparação" : "exploração"} de {s.tipo}</span>
                  </button>
                  <span className="row gap-sm">
                    {s.compartilhado && <Badge>compartilhada</Badge>}
                    <span className="muted small">{s.dono}</span>
                    <button className="icon-button" aria-label={`Apagar ${s.nome}`} onClick={async () => { await explorer.remove(s.id); saved.reload(); }}>
                      <Trash2 size={14} />
                    </button>
                  </span>
                </div>
              ))}
            </div>
          ) : <Empty>Salve uma exploração ou uma lista de objetos para voltar a ela depois.</Empty>}
        </Card>
      </div>
    </Page>
  );
}

function TypeCard({ t, onOpen }: { t: ExploreType; onOpen: () => void }) {
  const linked = new Set(t.vinculos.map((v) => v.tipo)).size;
  return (
    <button className="type-card" onClick={onOpen}>
      <span className="type-swatch" style={{ background: t.color }} aria-hidden />
      <span className="type-card-body">
        <strong>{t.label}</strong>
        <span className="muted small">{fmtNum(t.objetos)} objetos · {t.propriedades} propriedades{linked ? ` · ligado a ${linked} tipo${linked > 1 ? "s" : ""}` : ""}</span>
        {t.description && <span className="muted small ellipsis">{t.description}</span>}
      </span>
    </button>
  );
}

// --------------------------------------------------------------------------- exploração
function Exploration({ tipo, view, setView, open }: {
  tipo: string; view: ViewState; setView: (v: ViewState) => void; open: (t: string | null, v?: ViewState) => void;
}) {
  const canEdit = useCanAnalyze();
  const navigate = useNavigate();
  const [ordenar, setOrdenar] = useState("name");
  const [pagina, setPagina] = useState(0);
  const [ativo, setAtivo] = useState<0 | 1>(0);
  const [selecionados, setSelecionados] = useState<Set<string>>(new Set());
  const [msg, setMsg] = useState<string>();
  const comparing = view.comparacao !== null;
  const key = JSON.stringify([view.filtros, view.graficos, ordenar, pagina]);
  const a = useAsync(() => explorer.query({ tipo, filtros: view.filtros, graficos: view.graficos, ordenar, limite: PAGE, deslocamento: pagina * PAGE }), [key]);
  const keyB = JSON.stringify([view.comparacao, view.graficos ?? a.data?.graficos.map((g) => ({ campo: g.campo }))]);
  const b = useAsync(async () => view.comparacao === null ? undefined : explorer.query({
    tipo, filtros: view.comparacao, graficos: view.graficos ?? a.data?.graficos.map((g) => ({ campo: g.campo })) ?? null,
    limite: 1, vinculos: false,
  }), [keyB]);
  const props = a.data?.propriedades ?? [];
  const label = (campo: string) => campo === "geo" ? "Localização" : props.find((p) => p.campo === campo)?.rotulo ?? campo.replace("properties.", "");
  const sets: Filter[][] = comparing ? [view.filtros, view.comparacao ?? []] : [view.filtros];

  const setFilters = (i: number, filtros: Filter[]) => {
    setPagina(0);
    setSelecionados(new Set());
    setView(i === 0 ? { ...view, filtros } : { ...view, comparacao: filtros });
  };
  const addFilter = (f: Filter) => {
    const i = comparing ? ativo : 0;
    const current = sets[i];
    // Clique em valor de lista: liga ou desliga o valor no filtro "é" do mesmo campo.
    if (f.op === "em") {
      const idx = current.findIndex((x) => x.op === "em" && x.campo === f.campo);
      if (idx >= 0) {
        const old = current[idx] as Extract<Filter, { valores: string[] }>;
        const v = f.valores[0];
        const valores = old.valores.includes(v) ? old.valores.filter((x) => x !== v) : [...old.valores, v];
        const next = [...current];
        if (valores.length) next[idx] = { ...old, valores }; else next.splice(idx, 1);
        return setFilters(i, next);
      }
    }
    if (f.op === "entre" || f.op === "caixa") {
      return setFilters(i, [...current.filter((x) => !((x.op === f.op) && "campo" in x && x.campo === f.campo)), f]);
    }
    setFilters(i, [...current, f]);
  };
  const chartFields = view.graficos ?? a.data?.graficos.map((g) => ({ campo: g.campo })) ?? [];
  const setCharts = (graficos: ChartSpec[]) => setView({ ...view, graficos });
  const pivot = (l: LinkSummary) => {
    const inverse = l.direcao === "saida" ? "entrada" : "saida";
    open(l.tipo, { ...EMPTY_VIEW, filtros: [{ op: "vinculo", tipo_relacao: l.tipo_relacao, direcao: inverse,
      alvo: { tipo, filtros: view.filtros }, rotulo: `Ligados por "${l.tipo_relacao}" a ${a.data?.total ?? ""} ${a.data?.tipo_rotulo ?? tipo} filtrados` }] });
  };
  const save = async (nome: string, compartilhado: boolean) => {
    try {
      await explorer.save({ tipo_salvo: comparing ? "comparacao" : "exploracao", nome, tipo, compartilhado,
        spec: { filtros: view.filtros, graficos: view.graficos ?? undefined, comparacao: view.comparacao ?? undefined } });
      setMsg(`Exploração "${nome}" salva.`);
    } catch (e) { setMsg(errorText(e)); }
  };
  const saveList = async (nome: string, compartilhado: boolean) => {
    try {
      const s = await explorer.save({ tipo_salvo: "lista", nome, tipo, compartilhado, ids: [...selecionados] });
      setMsg(`Lista "${nome}" salva com ${s.objetos} objetos.`);
      setSelecionados(new Set());
    } catch (e) { setMsg(errorText(e)); }
  };

  if (a.error && !a.data) return <Page title="Explorador de objetos"><ErrorBox error={a.error} /></Page>;
  const data = a.data;
  return (
    <Page title={data ? data.tipo_rotulo : "Explorador de objetos"}
      subtitle={data ? `${fmtNum(data.total)} de ${fmtNum(data.total_do_tipo)} objetos${data.truncado ? " (o tipo passa do limite de análise; filtre para ver tudo)" : ""}` : "Carregando…"}
      actions={<>
        <Button small variant="ghost" onClick={() => open(null)}><ArrowLeft size={14} /> Tipos</Button>
        <Button small onClick={() => { setAtivo(comparing ? 0 : 1); setView({ ...view, comparacao: comparing ? null : [...view.filtros] }); }}>
          <ArrowRightLeft size={14} /> {comparing ? "Encerrar comparação" : "Comparar conjuntos"}
        </Button>
        <Button small onClick={async () => { await navigator.clipboard?.writeText(window.location.href); setMsg("Link copiado."); }}><Link2 size={14} /> Copiar link</Button>
        {canEdit && <Button small onClick={() => explorer.exportCsv({ tipo, filtros: view.filtros }).catch((e) => setMsg(errorText(e)))}><Download size={14} /> CSV</Button>}
        {canEdit && <SaveButton label="Salvar exploração" onSave={save} />}
      </>}>
      {msg && <div className="notice" role="status">{msg} <button className="icon-button" aria-label="Fechar aviso" onClick={() => setMsg(undefined)}><X size={13} /></button></div>}
      {sets.map((filtros, i) => (
        <FilterBar key={i} filtros={filtros} props={props} links={data?.vinculos ?? []} label={label}
          color={comparing ? SET_COLORS[i] : undefined} title={comparing ? `Conjunto ${i ? "B" : "A"}` : undefined}
          active={!comparing || ativo === i} onActivate={() => setAtivo(i as 0 | 1)}
          count={i === 0 ? data?.total : b.data?.total}
          onChange={(f) => setFilters(i, f)} onAdd={(f) => setFilters(i, [...filtros, f])} />
      ))}
      {data && (data.protegidos > 0) && (
        <p className="muted small explorer-note">
          {data.protegidos} objeto{data.protegidos > 1 ? "s têm" : " tem"} dado pessoal e você não registrou finalidade:
          {data.protegidos_fora_do_filtro ? " ficam fora quando há filtro e" : ""} não entram nos gráficos. Registre a finalidade em Privacidade e acesso para incluí-los.
        </p>
      )}
      {!data ? <Loading /> : (
        <div className="explorer-layout">
          <div className="stack">
            <div className="chart-grid">
              {data.graficos.map((g, idx) => (
                <ChartCard key={g.campo + idx} charts={[g, ...(comparing && b.data ? [b.data.graficos.find((x) => x.campo === g.campo)] : [])]}
                  label={label(g.campo)} props={props} spec={chartFields.find((c) => c.campo === g.campo)}
                  onSpec={(s) => setCharts(chartFields.map((c) => c.campo === g.campo ? s : c))}
                  onRemove={() => setCharts(chartFields.filter((c) => c.campo !== g.campo))}
                  onFilter={addFilter} />
              ))}
              <AddChart props={props} used={chartFields.map((c) => c.campo)} onAdd={(campo) => setCharts([...chartFields, { campo }])} />
            </div>
            <Results data={data} props={props} ordenar={ordenar} setOrdenar={(o) => { setOrdenar(o); setPagina(0); }}
              pagina={pagina} setPagina={setPagina} selecionados={selecionados} setSelecionados={setSelecionados}
              onOpen={(id) => navigate(`/entity/${encodeURIComponent(id)}`)} canEdit={canEdit} onSaveList={saveList} />
          </div>
          <Card title="Objetos ligados">
            {data.vinculos.length ? (
              <div className="list">
                {data.vinculos.map((l) => (
                  <div key={`${l.tipo_relacao}-${l.direcao}-${l.tipo}`} className="list-item wrap">
                    <span>
                      <strong>{fmtNum(l.objetos)} {l.tipo_rotulo}</strong>
                      <span className="muted small"> · {l.direcao === "saida" ? "→" : "←"} {l.tipo_relacao}, a partir de {fmtNum(l.de)} objetos</span>
                    </span>
                    <Button small onClick={() => pivot(l)}>Ver esses objetos</Button>
                  </div>
                ))}
              </div>
            ) : <Empty>Os objetos filtrados não têm vínculos visíveis.</Empty>}
          </Card>
        </div>
      )}
    </Page>
  );
}

// --------------------------------------------------------------------------- filtros
function describe(f: Filter, label: (c: string) => string): string {
  switch (f.op) {
    case "em": return `${label(f.campo)}: ${f.valores.join(" ou ")}`;
    case "nao_em": return `${label(f.campo)} não é ${f.valores.join(" nem ")}`;
    case "entre": {
      const lo = f.min !== undefined && f.min !== null && f.min !== "" ? f.min : null;
      const hi = f.max !== undefined && f.max !== null && f.max !== "" ? f.max : null;
      const show = (v: number | string) => typeof v === "number" ? fmtNum(v, 2) : String(v).slice(0, 10);
      if (lo !== null && hi !== null) return `${label(f.campo)} de ${show(lo)} até ${f.max_inclusivo === false ? "antes de " : ""}${show(hi)}`;
      if (lo !== null) return `${label(f.campo)} a partir de ${show(lo)}`;
      return `${label(f.campo)} até ${hi !== null ? show(hi) : "—"}`;
    }
    case "contem": return `${label(f.campo)} contém "${f.valor}"`;
    case "vazio": return `${label(f.campo)} sem valor`;
    case "nao_vazio": return `${label(f.campo)} com valor`;
    case "texto": return f.negar ? `Sem o texto "${f.valor}"` : `Texto "${f.valor}"`;
    case "caixa": return "Na área escolhida no mapa";
    case "vinculo": return f.rotulo ?? `${f.negar ? "Sem" : "Com"} vínculo${f.tipo_relacao ? ` "${f.tipo_relacao}"` : ""}`;
    case "lista": return f.rotulo ?? `Na lista ${f.id}`;
    case "ou": return f.filtros.map((x) => describe(x, label)).join(" ou ");
  }
}

function FilterBar({ filtros, props, links, label, color, title, active, onActivate, count, onChange, onAdd }: {
  filtros: Filter[]; props: PropertyInfo[]; links: LinkSummary[]; label: (c: string) => string; color?: string; title?: string;
  active: boolean; onActivate: () => void; count?: number; onChange: (f: Filter[]) => void; onAdd: (f: Filter) => void;
}) {
  const [texto, setTexto] = useState("");
  const [negar, setNegar] = useState(false);
  const [adding, setAdding] = useState(false);
  return (
    <div className={`filter-bar ${active ? "active" : ""}`} style={color ? { borderLeftColor: color } : undefined}
      onClick={title ? onActivate : undefined}>
      {title && <span className="set-label" style={{ color }}>{title}{count !== undefined ? ` · ${fmtNum(count)}` : ""}{active ? " (gráficos filtram este)" : ""}</span>}
      <form className="row gap-sm" onSubmit={(e) => { e.preventDefault(); if (texto.trim()) { onAdd({ op: "texto", valor: texto.trim(), negar }); setTexto(""); } }}>
        <input aria-label="Buscar texto nos objetos" placeholder="Buscar texto" value={texto} onChange={(e) => setTexto(e.target.value)} />
        <label className="inline small"><input type="checkbox" checked={negar} onChange={(e) => setNegar(e.target.checked)} /> excluir</label>
      </form>
      {filtros.map((f, i) => (
        <span key={i} className="pill">
          {describe(f, label)}
          <button aria-label="Remover filtro" onClick={(e) => { e.stopPropagation(); onChange(filtros.filter((_, j) => j !== i)); }}><X size={12} /></button>
        </span>
      ))}
      {adding ? <AddFilter props={props} links={links} onAdd={(f) => { onAdd(f); setAdding(false); }} onCancel={() => setAdding(false)} />
        : <Button small variant="ghost" onClick={() => setAdding(true)}><Plus size={13} /> Filtro</Button>}
      {filtros.length > 0 && <Button small variant="ghost" onClick={() => onChange([])}>Limpar</Button>}
    </div>
  );
}

function AddFilter({ props, links, onAdd, onCancel }: {
  props: PropertyInfo[]; links: LinkSummary[]; onAdd: (f: Filter) => void; onCancel: () => void;
}) {
  const usable = props.filter((p) => p.acesso === "livre" && p.campo !== "description");
  const [campo, setCampo] = useState(usable[0]?.campo ?? "name");
  const [op, setOp] = useState("auto");
  const [v1, setV1] = useState("");
  const [v2, setV2] = useState("");
  const isLink = campo.startsWith("vinculo:");
  const prop = usable.find((p) => p.campo === campo);
  const numeric = prop && ["number", "integer", "float", "decimal"].includes(prop.tipo);
  const date = prop && ["date", "datetime"].includes(prop.tipo);
  const kind = isLink ? "link" : numeric || date ? "range" : "text";
  const submit = () => {
    if (isLink) {
      const [, rel, dir] = campo.split(":");
      return onAdd({ op: "vinculo", tipo_relacao: rel, direcao: dir as "saida" | "entrada", negar: op === "sem" });
    }
    if (op === "vazio" || op === "nao_vazio") return onAdd({ op, campo });
    if (kind === "range") {
      const conv = (v: string) => v === "" ? null : numeric ? Number(v.replace(",", ".")) : v;
      return onAdd({ op: "entre", campo, min: conv(v1), max: conv(v2) });
    }
    if (op === "contem") return onAdd({ op: "contem", campo, valor: v1 });
    const valores = v1.split(";").map((x) => x.trim()).filter(Boolean);
    if (valores.length) onAdd({ op: op === "nao_em" ? "nao_em" : "em", campo, valores });
  };
  return (
    <form className="add-filter row gap-sm wrap" onSubmit={(e) => { e.preventDefault(); submit(); }} onClick={(e) => e.stopPropagation()}>
      <select aria-label="Propriedade" value={campo} onChange={(e) => { setCampo(e.target.value); setOp("auto"); }}>
        {usable.map((p) => <option key={p.campo} value={p.campo}>{p.rotulo}</option>)}
        {links.map((l) => <option key={`${l.tipo_relacao}-${l.direcao}`} value={`vinculo:${l.tipo_relacao}:${l.direcao}`}>Vínculo: {l.tipo_relacao} ({l.tipo_rotulo})</option>)}
      </select>
      {kind === "link" ? (
        <select aria-label="Condição" value={op} onChange={(e) => setOp(e.target.value)}>
          <option value="auto">tem o vínculo</option><option value="sem">não tem o vínculo</option>
        </select>
      ) : (
        <select aria-label="Condição" value={op} onChange={(e) => setOp(e.target.value)}>
          {kind === "range" ? <option value="auto">entre</option> : <>
            <option value="auto">é</option><option value="nao_em">não é</option><option value="contem">contém</option></>}
          <option value="nao_vazio">tem valor</option><option value="vazio">sem valor</option>
        </select>
      )}
      {kind === "range" && op === "auto" && <>
        <input aria-label="Mínimo" type={date ? "date" : "text"} inputMode={numeric ? "decimal" : undefined} placeholder="de" value={v1} onChange={(e) => setV1(e.target.value)} />
        <input aria-label="Máximo" type={date ? "date" : "text"} inputMode={numeric ? "decimal" : undefined} placeholder="até" value={v2} onChange={(e) => setV2(e.target.value)} />
      </>}
      {kind === "text" && ["auto", "nao_em", "contem"].includes(op) &&
        <input aria-label="Valor" placeholder={op === "contem" ? "trecho" : "valor; outro valor"} value={v1} onChange={(e) => setV1(e.target.value)} />}
      <Button small type="submit" variant="primary">Aplicar</Button>
      <Button small variant="ghost" onClick={onCancel}>Cancelar</Button>
    </form>
  );
}

// --------------------------------------------------------------------------- gráficos
function ChartCard({ charts, label, props, spec, onSpec, onRemove, onFilter }: {
  charts: (ChartResult | undefined)[]; label: string; props: PropertyInfo[]; spec?: ChartSpec;
  onSpec: (s: ChartSpec) => void; onRemove: () => void; onFilter: (f: Filter) => void;
}) {
  const first = charts[0];
  const numeric = props.filter((p) => p.acesso === "livre" && ["number", "integer", "float", "decimal"].includes(p.tipo));
  const agg = spec?.agregacao;
  return (
    <div className="chart-card">
      <div className="chart-head">
        <strong>{label}</strong>
        <span className="row gap-sm">
          {first?.tipo === "lista" && numeric.length > 0 && (
            <select aria-label={`Medida de ${label}`} value={agg ? `${agg.op}:${agg.campo}` : ""}
              onChange={(e) => {
                const [op, campo] = e.target.value.split(":");
                onSpec(e.target.value ? { campo: first.campo, agregacao: { op: op as "soma" | "media", campo } } : { campo: first.campo });
              }}>
              <option value="">Contagem</option>
              {numeric.map((p) => <option key={`s${p.campo}`} value={`soma:${p.campo}`}>Soma de {p.rotulo}</option>)}
              {numeric.map((p) => <option key={`m${p.campo}`} value={`media:${p.campo}`}>Média de {p.rotulo}</option>)}
            </select>
          )}
          <button className="icon-button" aria-label={`Remover gráfico ${label}`} onClick={onRemove}><X size={13} /></button>
        </span>
      </div>
      {charts.map((c, i) => c && (
        <div key={i}>
          {charts.length > 1 && <span className="set-tag" style={{ color: SET_COLORS[i] }}>Conjunto {i ? "B" : "A"}</span>}
          <ChartBody c={c} color={charts.length > 1 ? SET_COLORS[i] : undefined} onFilter={onFilter} />
        </div>
      ))}
    </div>
  );
}

function ChartBody({ c, color, onFilter }: { c: ChartResult; color?: string; onFilter: (f: Filter) => void }) {
  if (c.erro) return <p className="muted small">{c.erro}</p>;
  if (c.tipo === "lista") {
    const useAgg = c.agregacao !== undefined;
    const max = Math.max(1, ...(c.valores ?? []).map((v) => useAgg ? Math.abs(v.agregado ?? 0) : v.n));
    return (
      <div className="bars">
        {(c.valores ?? []).map((v) => {
          const val = useAgg ? v.agregado ?? 0 : v.n;
          return (
            <button key={v.valor} className="bar-row" title="Filtrar por este valor" onClick={() => onFilter({ op: "em", campo: c.campo, valores: [v.valor] })}>
              <span className="bar-label ellipsis">{v.valor}</span>
              <span className="bar-track"><span style={{ width: `${(100 * Math.abs(val)) / max}%`, background: color }} /></span>
              <span className="bar-value">{fmtNum(val, useAgg ? 2 : 0)}</span>
            </button>
          );
        })}
        {!c.valores?.length && <p className="muted small">Sem valores.</p>}
        {(c.outros ?? 0) > 0 && <p className="muted small">mais {fmtNum(c.outros)} em {fmtNum((c.distintos ?? 0) - (c.valores?.length ?? 0))} outros valores</p>}
        {(c.protegidos ?? 0) > 0 && <p className="muted small">{c.protegidos} objeto(s) com dado pessoal fora da contagem</p>}
      </div>
    );
  }
  if (c.tipo === "histograma" || c.tipo === "datas") {
    const faixas = c.faixas ?? [];
    const max = Math.max(1, ...faixas.map((f) => f.n));
    return (
      <div>
        <div className="histogram" role="list">
          {faixas.map((f, i) => (
            <button key={i} role="listitem" className="hist-col" title={`${f.rotulo ?? (f.aberta ? `${fmtNum(Number(f.inicio), 2)} ou mais (até ${fmtNum(Number(f.fim), 2)})` : `${fmtNum(Number(f.inicio), 2)} a ${fmtNum(Number(f.fim), 2)}`)}: ${f.n}`}
              onClick={() => onFilter(c.tipo === "datas"
                ? { op: "entre", campo: c.campo, min: f.inicio, max: f.fim, max_inclusivo: c.unidade !== "mês" }
                : { op: "entre", campo: c.campo, min: Number(f.inicio), max: Number(f.fim), max_inclusivo: !!f.ultima })}>
              <span style={{ height: `${(100 * f.n) / max}%`, background: color, opacity: f.aberta ? 0.6 : undefined }} />
            </button>
          ))}
        </div>
        <div className="row spread muted small">
          <span>{faixas.length ? (c.tipo === "datas" ? String(faixas[0].rotulo) : fmtNum(Number(faixas[0].inicio), 2)) : ""}</span>
          {c.estatisticas && <span>média {fmtNum(c.estatisticas.media, 2)} · soma {fmtNum(c.estatisticas.soma, 2)}</span>}
          <span>{faixas.length ? (c.tipo === "datas" ? String(faixas[faixas.length - 1].rotulo) : fmtNum(Number(faixas[faixas.length - 1].fim), 2)) : ""}</span>
        </div>
        {(c.sem_valor ?? 0) > 0 && <p className="muted small">{fmtNum(c.sem_valor)} sem valor</p>}
      </div>
    );
  }
  if (c.tipo === "mapa") {
    const lim = c.limites;
    if (!lim || !c.grupos?.length) return <p className="muted small">Nenhum objeto com localização.</p>;
    const W = 300, H = 170, pad = 12;
    const spanLon = Math.max(lim.max_lon - lim.min_lon, 0.01), spanLat = Math.max(lim.max_lat - lim.min_lat, 0.01);
    const max = Math.max(...c.grupos.map((g) => g.n));
    return (
      <svg viewBox={`0 0 ${W} ${H}`} className="cluster-map" role="img" aria-label={`${c.total} objetos com localização`}>
        <rect x="0" y="0" width={W} height={H} fill="var(--panel-2)" />
        {c.grupos.map((g, i) => (
          <circle key={i} cx={pad + ((g.lon - lim.min_lon) / spanLon) * (W - 2 * pad)} cy={H - pad - ((g.lat - lim.min_lat) / spanLat) * (H - 2 * pad)}
            r={3 + 9 * Math.sqrt(g.n / max)} fill={color ?? "#0e7490"} fillOpacity={0.55} stroke="white"
            onClick={() => onFilter({ op: "caixa", campo: "geo", min_lat: g.min_lat, max_lat: g.max_lat, min_lon: g.min_lon, max_lon: g.max_lon })}>
            <title>{g.n} objeto(s). Clique para filtrar esta área.</title>
          </circle>
        ))}
      </svg>
    );
  }
  return null;
}

function AddChart({ props, used, onAdd }: { props: PropertyInfo[]; used: string[]; onAdd: (campo: string) => void }) {
  const options = [...props.filter((p) => p.acesso === "livre" && !used.includes(p.campo) && p.campo !== "description"),
    ...(used.includes("geo") ? [] : [{ campo: "geo", rotulo: "Localização (mapa)", tipo: "geo", acesso: "livre" as const }])];
  if (!options.length) return null;
  return (
    <div className="chart-card chart-add">
      <label className="field small">Adicionar gráfico
        <select aria-label="Adicionar gráfico" value="" onChange={(e) => e.target.value && onAdd(e.target.value)}>
          <option value="">Escolha a propriedade</option>
          {options.map((p) => <option key={p.campo} value={p.campo}>{p.rotulo}</option>)}
        </select>
      </label>
    </div>
  );
}

// --------------------------------------------------------------------------- resultados
function Results({ data, props, ordenar, setOrdenar, pagina, setPagina, selecionados, setSelecionados, onOpen, canEdit, onSaveList }: {
  data: ExploreResult; props: PropertyInfo[]; ordenar: string; setOrdenar: (o: string) => void; pagina: number;
  setPagina: (p: number) => void; selecionados: Set<string>; setSelecionados: (s: Set<string>) => void;
  onOpen: (id: string) => void; canEdit: boolean; onSaveList: (nome: string, compartilhado: boolean) => Promise<void>;
}) {
  const cols = props.filter((p) => p.campo.startsWith("properties.")).slice(0, 5);
  const toggle = (id: string) => {
    const next = new Set(selecionados);
    if (next.has(id)) next.delete(id); else next.add(id);
    setSelecionados(next);
  };
  const sortBy = (campo: string) => setOrdenar(ordenar === campo ? `-${campo}` : campo);
  const arrow = (campo: string) => ordenar === campo ? " ↑" : ordenar === `-${campo}` ? " ↓" : "";
  const pages = Math.max(1, Math.ceil(data.total / PAGE));
  return (
    <Card title={<span>Objetos <span className="muted small">página {pagina + 1} de {pages}</span></span>} pad={false}
      extra={<span className="row gap-sm">
        {canEdit && selecionados.size > 0 && <SaveButton label={`Salvar ${selecionados.size} como lista`} icon={<ListPlus size={14} />} onSave={onSaveList} />}
        <Button small disabled={pagina === 0} onClick={() => setPagina(pagina - 1)}>Anterior</Button>
        <Button small disabled={pagina + 1 >= pages} onClick={() => setPagina(pagina + 1)}>Próxima</Button>
      </span>}>
      <div className="table-wrap explorer-table">
        <table>
          <thead>
            <tr>
              {canEdit && <th aria-label="Selecionar" />}
              <th><button className="th-sort" onClick={() => sortBy("name")}>Nome{arrow("name")}</button></th>
              {cols.map((c) => <th key={c.campo}>{c.acesso === "livre" ? <button className="th-sort" onClick={() => sortBy(c.campo)}>{c.rotulo}{arrow(c.campo)}</button> : c.rotulo}</th>)}
            </tr>
          </thead>
          <tbody>
            {data.itens.map((it) => (
              <tr key={it.id}>
                {canEdit && <td><input type="checkbox" aria-label={`Selecionar ${it.name}`} checked={selecionados.has(it.id)} onChange={() => toggle(it.id)} /></td>}
                <td><button className="link-button" onClick={() => onOpen(it.id)}>{it.name}</button>{it.redacted && <Badge color="#6d28d9">protegido</Badge>}</td>
                {cols.map((c) => {
                  const v = it.properties?.[c.campo.slice(11)];
                  return <td key={c.campo}>{v === undefined || v === null ? "" : typeof v === "number" ? fmtNum(v, 2) : String(v)}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
        {!data.itens.length && <Empty>Nenhum objeto com esses filtros.</Empty>}
      </div>
    </Card>
  );
}

function SaveButton({ label, onSave, icon }: { label: string; onSave: (nome: string, compartilhado: boolean) => Promise<void>; icon?: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [nome, setNome] = useState("");
  const [shared, setShared] = useState(false);
  if (!open) return <Button small onClick={() => setOpen(true)}>{icon ?? <Save size={14} />} {label}</Button>;
  return (
    <form className="save-form row gap-sm wrap" onSubmit={async (e) => { e.preventDefault(); if (nome.trim().length >= 2) { await onSave(nome.trim(), shared); setOpen(false); setNome(""); } }}>
      <input aria-label="Nome" placeholder="Nome" value={nome} onChange={(e) => setNome(e.target.value)} autoFocus />
      <label className="inline small"><input type="checkbox" checked={shared} onChange={(e) => setShared(e.target.checked)} /> compartilhar</label>
      <Button small type="submit" variant="primary">Salvar</Button>
      <Button small variant="ghost" onClick={() => setOpen(false)}>Cancelar</Button>
    </form>
  );
}

export function ExplorerLink({ tipo, filtros, children }: { tipo: string; filtros: Filter[]; children: ReactNode }) {
  return <Link to={`/nucleo/explorador?tipo=${encodeURIComponent(tipo)}&v=${encode({ ...EMPTY_VIEW, filtros })}`}>{children}</Link>;
}

