import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Play } from "lucide-react";
import { api } from "../lib/api";
import { useAsync, useCanAnalyze } from "../lib/hooks";
import { fmt, fmtDate, fmtDateTime } from "../lib/format";
import type { EntitySummary } from "../lib/types";
import { Badge, Button, Card, ErrorBox, Loading, Page, Stat } from "../components/ui";
import { EChart, axisStyle } from "../components/EChart";

type Band = { central: number[]; p10: number[]; p50: number[]; p90: number[] };
interface MacroResult {
  base: Record<string, number>;
  referencias?: Record<string, { indicator: string; date: string | null }>;
  meses: number[];
  ipca: Band;
  pib: Band;
  selic_projetada: number;
  dolar_projetado: number;
  aviso: string;
}
interface LogResult {
  removidos: { id: string; nome: string }[];
  ufs_afetadas: { uf: string; nome: string; saltos_antes: number; porto_antes: string; saltos_depois: number | null; porto_depois: string | null; isolada: boolean }[];
  ufs_isoladas: number;
  componentes_antes: number;
  componentes_depois: number;
}
interface FireResult {
  aviso?: string;
  multiplicador: number;
  limiar: number;
  ativos_acima_limiar_base: number | null;
  ativos_acima_limiar_media: number | null;
  distribuicao: number[];
  ativos: { id: string; name: string; type: string; score_base: number; score_estressado: number; prob_acima_limiar: number }[];
}

function bandOption(title: string, meses: number[], b: Band, unit: string, color: string) {
  const lower = b.p10;
  const width = b.p90.map((v, i) => v - lower[i]);
  return {
    title: { text: title, textStyle: { color: "#171717", fontSize: 13 }, left: 0 },
    tooltip: { trigger: "axis" },
    grid: { left: 44, right: 16, top: 40, bottom: 30 },
    xAxis: { type: "category", data: meses.map((m) => `m${m}`), ...axisStyle },
    yAxis: { type: "value", scale: true, axisLabel: { color: "#565656", formatter: `{value}${unit}` }, axisLine: axisStyle.axisLine, splitLine: axisStyle.splitLine },
    series: [
      { type: "line", data: lower, stack: "band", lineStyle: { opacity: 0 }, symbol: "none", name: "p10" },
      { type: "line", data: width, stack: "band", lineStyle: { opacity: 0 }, symbol: "none", areaStyle: { color, opacity: 0.18 }, name: "faixa p10–p90", tooltip: { show: false } },
      { type: "line", data: b.central, symbol: "none", lineStyle: { color, width: 2.5 }, name: "central" },
      { type: "line", data: b.p50, symbol: "none", lineStyle: { color, type: "dashed", opacity: 0.6 }, name: "mediana" },
    ],
  };
}

function Slider({ label, value, set, min, max, step = 1, unit }: { label: string; value: number; set: (v: number) => void; min: number; max: number; step?: number; unit: string }) {
  return (
    <label>
      <span className="row spread"><span>{label}</span><b style={{ color: "var(--text)" }}>{value > 0 ? "+" : ""}{value} {unit}</b></span>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => set(+e.target.value)} />
    </label>
  );
}

type Kind = "macro" | "logistica" | "queimadas";
interface Saved {
  id: number; kind: Kind; name: string; created_at: string; created_by: string;
  params: Record<string, unknown>;
}
interface Panel<T> { saved?: T; onSave: () => void }

function useSimulation<T>(kind: Kind, { saved, onSave }: Panel<T>) {
  const canAnalyze = useCanAnalyze();
  const [res, setRes] = useState(saved);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const simulate = async (name: string, params: Record<string, unknown>) => {
    if (!canAnalyze || busy) return;
    setBusy(true);
    setRes(undefined);
    setError(undefined);
    try {
      const r = await api.post<{ result: T }>(`/scenarios/${kind}/run`, { name, params });
      setRes(r.result);
      onSave();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };
  return { res, simulate, error, disabled: busy || !canAnalyze };
}

function Macro(props: Panel<MacroResult>) {
  const [selic, setSelic] = useState(1);
  const [cambio, setCambio] = useState(10);
  const [comm, setComm] = useState(0);
  const [fiscal, setFiscal] = useState(0);
  const [meses, setMeses] = useState(24);
  const { res, simulate, error, disabled } = useSimulation("macro", props);
  const run = () => simulate(
    `Macro · Selic ${selic}pp, câmbio ${cambio}%, commodities ${comm}%, fiscal ${fiscal}pp`,
    { selic_delta_pp: selic, cambio_pct: cambio, commodities_pct: comm, fiscal_pp: fiscal, horizonte_meses: meses, simulacoes: 1000 },
  );
  return (
    <div className={props.saved ? "stack" : "grid scenario-grid"}>
      {!props.saved && <Card title="Choques">
        <div className="stack">
          <Slider label="Selic" value={selic} set={setSelic} min={-5} max={5} step={0.25} unit="p.p." />
          <Slider label="Câmbio (R$/US$)" value={cambio} set={setCambio} min={-30} max={40} unit="%" />
          <Slider label="Commodities" value={comm} set={setComm} min={-40} max={40} unit="%" />
          <Slider label="Impulso fiscal" value={fiscal} set={setFiscal} min={-3} max={3} step={0.25} unit="p.p. PIB" />
          <label>Horizonte: {meses} meses<input type="range" min={6} max={48} value={meses} onChange={(e) => setMeses(+e.target.value)} /></label>
          <Button variant="primary" onClick={run} disabled={disabled}><Play size={14} /> Simular (1.000 Monte Carlo)</Button>
        </div>
      </Card>}
      <div className="stack">
        <ErrorBox error={error} />
        {!res ? <Card><span className="muted">Ajuste os choques e rode a simulação. Indicadores ainda sem coleta usam valores de exemplo.</span></Card> : (
          <>
            <Card title="Origem das premissas">
              {res.referencias ? Object.entries(res.referencias).map(([key, ref]) => (
                <div className="list-item small wrap" key={key}>
                  <span>{ref.indicator} · {fmt(res.base[key])}</span>
                  {ref.date ? <span>{fmtDate(ref.date)}</span> : <Badge color="#8d5015">Valor de exemplo</Badge>}
                </div>
              )) : <span className="muted">Simulação antiga sem registro das fontes.</span>}
            </Card>
            <div className="grid g4">
              <Stat label="IPCA 12m base" value={`${fmt(res.base.ipca_12m)}%`} />
              <Stat label={`IPCA ao fim (central)`} value={`${fmt(res.ipca.central.at(-1))}%`} hint={`p10 ${fmt(res.ipca.p10.at(-1))} · p90 ${fmt(res.ipca.p90.at(-1))}`} />
              <Stat label="PIB ao fim (central)" value={`${fmt(res.pib.central.at(-1))}%`} hint={`base ${fmt(res.base.pib_crescimento)}%`} />
              <Stat label="Selic / Dólar projetados" value={`${fmt(res.selic_projetada)}% · R$ ${fmt(res.dolar_projetado)}`} />
            </div>
            <div className="grid g2">
              <Card><EChart option={bandOption("Inflação (IPCA 12m, %)", res.meses, res.ipca, "%", "#f59e0b")} /></Card>
              <Card><EChart option={bandOption("Crescimento do PIB (%)", res.meses, res.pib, "%", "#e5e5e5")} /></Card>
            </div>
            <span className="muted small">{res.aviso} Elasticidades e premissas estão documentadas em docs/cenarios.md.</span>
          </>
        )}
      </div>
    </div>
  );
}

function Logistics(props: Panel<LogResult>) {
  const nodes = useAsync(async () => {
    const [p, c] = await Promise.all([
      api.get<{ items: EntitySummary[] }>("/entities", { type: "porto", limit: 100 }),
      api.get<{ items: EntitySummary[] }>("/entities", { type: "corredor", limit: 100 }),
    ]);
    return [...p.items, ...c.items];
  }, []);
  const [sel, setSel] = useState<string[]>(["porto:santos"]);
  const { res, simulate, error, disabled } = useSimulation("logistica", props);
  const run = () => simulate(`Interrupção · ${sel.join(", ")}`, { remover: sel });
  return (
    <div className={props.saved ? "stack" : "grid scenario-grid"}>
      {!props.saved && <Card title="Interromper nós da rede">
        {nodes.loading ? <Loading /> : (
          <div className="stack" style={{ gap: 4, maxHeight: 460, overflowY: "auto" }}>
            {nodes.data?.map((n) => (
              <label key={n.id} className="inline small">
                <input type="checkbox" checked={sel.includes(n.id)} onChange={() => setSel(sel.includes(n.id) ? sel.filter((x) => x !== n.id) : [...sel, n.id])} />
                {n.name}
              </label>
            ))}
          </div>
        )}
        <div style={{ marginTop: 10 }}><Button variant="primary" onClick={run} disabled={disabled || !sel.length}><Play size={14} /> Simular interrupção</Button></div>
      </Card>}
      <div className="stack">
        <ErrorBox error={error} />
        {!res ? <Card><span className="muted">Selecione portos ou corredores e veja quais UFs perdem a rota mais curta até um porto.</span></Card> : (
          <>
            <div className="grid g3">
              <Stat label="UFs afetadas" value={res.ufs_afetadas.length} />
              <Stat label="UFs sem acesso a porto" value={res.ufs_isoladas} />
              <Stat label="Componentes da rede" value={`${res.componentes_antes} → ${res.componentes_depois}`} />
            </div>
            <Card title="Impacto por UF">
              <div className="table-wrap">
                <table>
                  <thead><tr><th>UF</th><th>Porto antes</th><th>Saltos</th><th>Porto depois</th><th>Saltos</th><th></th></tr></thead>
                  <tbody>
                    {res.ufs_afetadas.map((u) => (
                      <tr key={u.uf}>
                        <td><Link to={`/entity/${u.uf}`}>{u.nome}</Link></td>
                        <td>{u.porto_antes}</td><td>{u.saltos_antes}</td>
                        <td>{u.porto_depois ?? "—"}</td><td>{u.saltos_depois ?? "—"}</td>
                        <td>{u.isolada ? <Badge color="#ef4444">isolada</Badge> : <Badge color="#eab308">rota mais longa</Badge>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </>
        )}
      </div>
    </div>
  );
}

function Fires(props: Panel<FireResult>) {
  const [mult, setMult] = useState(2);
  const [limiar, setLimiar] = useState(30);
  const { res, simulate, error, disabled } = useSimulation("queimadas", props);
  const run = () => simulate(`Queimadas x${mult}`, { multiplicador: mult, limiar, simulacoes: 500 });
  const hist = useMemo(() => {
    if (!res) return null;
    const counts: Record<number, number> = {};
    res.distribuicao.forEach((v) => (counts[v] = (counts[v] ?? 0) + 1));
    const keys = Object.keys(counts).map(Number).sort((a, b) => a - b);
    return {
      xAxis: { type: "category", name: "ativos acima do limiar", data: keys, ...axisStyle },
      yAxis: { type: "value", name: "simulações", ...axisStyle },
      series: [{ type: "bar", data: keys.map((k) => counts[k]), itemStyle: { color: "#b15b20" } }],
    };
  }, [res]);
  return (
    <div className={props.saved ? "stack" : "grid scenario-grid"}>
      {!props.saved && <Card title="Estresse de queimadas">
        <div className="stack">
          <label>Multiplicador de intensidade: ×{mult}<input type="range" min={0.5} max={5} step={0.5} value={mult} onChange={(e) => setMult(+e.target.value)} /></label>
          <label>Limiar de alerta (score): {limiar}<input type="range" min={10} max={70} step={5} value={limiar} onChange={(e) => setLimiar(+e.target.value)} /></label>
          <Button variant="primary" onClick={run} disabled={disabled}><Play size={14} /> Simular</Button>
          <span className="muted small">Usa os focos do INPE próximos de cada ativo e aplica incerteza log-normal sobre o multiplicador.</span>
        </div>
      </Card>}
      <div className="stack">
        <ErrorBox error={error} />
        {!res ? <Card><span className="muted">Rode o conector INPE no Catálogo de dados e depois simule cenários de agravamento.</span></Card> : res.aviso ? (
          <Card><p>{res.aviso}</p><Link to="/data">Verificar coletas</Link></Card>
        ) : (
          <>
            <div className="grid g3">
              <Stat label="Ativos acima do limiar hoje" value={res.ativos_acima_limiar_base} />
              <Stat label="Média no cenário" value={fmt(res.ativos_acima_limiar_media)} />
              <Stat label="Simulações" value={res.distribuicao.length} />
            </div>
            <div className="grid g2">
              <Card title="Distribuição">{hist && <EChart option={hist} height={260} />}</Card>
              <Card title="Ativos com maior probabilidade de alerta">
                <div className="list">
                  {res.ativos.slice(0, 10).map((a) => (
                    <div key={a.id} className="list-item small">
                      <Link to={`/entity/${encodeURIComponent(a.id)}`} className="ellipsis">{a.name}</Link>
                      <span className="row gap-sm"><span className="muted">{fmt(a.score_base, 0)} → {fmt(a.score_estressado, 0)}</span><Badge color="#b15b20">{(a.prob_acima_limiar * 100).toFixed(0)}%</Badge></span>
                    </div>
                  ))}
                </div>
              </Card>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

export default function ScenarioLab() {
  const [tab, setTab] = useState<Kind>("macro");
  const [selected, setSelected] = useState<Saved>();
  const canAnalyze = useCanAnalyze();
  const saved = useAsync(() => api.get<Saved[]>("/scenarios"), []);
  const previous = useAsync(() => selected
    ? api.get<{ result: MacroResult | LogResult | FireResult }>(`/scenarios/${selected.id}`)
    : Promise.resolve(undefined), [selected?.id]);
  const labels = { macro: "Macroeconomia", logistica: "Rede logística", queimadas: "Queimadas × infraestrutura" };
  const result = selected ? previous.data?.result : undefined;
  const show = (kind: Kind, item?: Saved) => {
    setTab(kind);
    setSelected(item);
    previous.setData(undefined);
    document.querySelector("main")?.scrollTo(0, 0);
  };

  return (
    <Page title="Cenários" subtitle="Simulação de cenários macroeconômicos, logísticos e ambientais com premissas explícitas e reprodutíveis.">
      <Link to="/atlas/distribuicao">Simular a interrupção de um centro de distribuição no RS →</Link>
      <ErrorBox error={saved.error ?? previous.error} />
      <div className="tabs">
        {(Object.keys(labels) as Kind[]).map((key) => (
          <button key={key} className={tab === key ? "tab active" : "tab"} onClick={() => show(key)}>{labels[key]}</button>
        ))}
      </div>
      {!canAnalyze && <span className="muted">Consulte os cenários salvos. Novas simulações requerem acesso de analista.</span>}
      {selected && <Card title={`Cenário #${selected.id} · ${selected.name}`} extra={<Button small onClick={() => show(tab)}>Voltar ao simulador</Button>}>
        <span className="muted small">Resultado salvo em {fmtDateTime(selected.created_at)} por {selected.created_by}</span>
        <details><summary>Parâmetros da simulação</summary><pre className="code">{JSON.stringify(selected.params, null, 2)}</pre></details>
      </Card>}
      {selected && !result ? previous.loading && <Loading /> : (
        <div key={selected?.id ?? "novo"}>
          {tab === "macro" && <Macro saved={result as MacroResult | undefined} onSave={saved.reload} />}
          {tab === "logistica" && <Logistics saved={result as LogResult | undefined} onSave={saved.reload} />}
          {tab === "queimadas" && <Fires saved={result as FireResult | undefined} onSave={saved.reload} />}
        </div>
      )}
      <Card title="Cenários salvos">
        <div className="list">
          {saved.data?.map((s) => (
            <div key={s.id} className="list-item small wrap">
              <span>#{s.id} {s.name}</span>
              <span className="row gap-sm wrap"><Badge>{s.kind}</Badge><span className="muted">{s.created_by} · {fmtDateTime(s.created_at)}</span>
                <Button small disabled={s.id === selected?.id} onClick={() => show(s.kind, s)}>Abrir cenário</Button>
              </span>
            </div>
          ))}
          {saved.data?.length === 0 && <span className="muted">Nenhum cenário salvo ainda.</span>}
        </div>
      </Card>
    </Page>
  );
}
