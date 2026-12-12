import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Play } from "lucide-react";
import { api } from "../lib/api";
import { useAsync, useCanAnalyze } from "../lib/hooks";
import { Button, Card, DataTable, ErrorBox, Loading, Page } from "../components/ui";
import SeriesEntity from "../components/SeriesEntity";
import { EChart, axisStyle } from "../components/EChart";

interface Indicator { key: string; label: string; unit: string; source: string; frequency: string }
interface Series { label: string; unit: string; source: string; points: [string, number][] }
interface SqlResult { columns: string[]; rows: unknown[][]; elapsed_ms: number }

export default function Analytics() {
  const [params, setParams] = useSearchParams();
  const canAnalyze = useCanAnalyze();
  const entity = params.get("entity") ?? "pais:BR";
  const indicators = useAsync(() => api.get<Indicator[]>("/analytics/indicators"), []);
  const schema = useAsync(() => api.get<{ tables: Record<string, string>; examples: { title: string; sql: string }[] }>("/analytics/schema"), []);
  const [picked, setPicked] = useState<string[]>(params.get("indicator") ? [params.get("indicator")!] : ["bcb.selic", "bcb.ipca_12m"]);
  const series = useAsync(() => Promise.all(picked.map((k) => api.get<Series>("/analytics/series", { indicator: k, entity_id: entity }))), [picked.join(), entity]);
  const [sql, setSql] = useState("SELECT bioma, count(*) AS focos, round(avg(magnitude), 1) AS frp_medio\nFROM events WHERE kind = 'fire'\nGROUP BY 1 ORDER BY 2 DESC");
  const [result, setResult] = useState<SqlResult | null>(null);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  const option = useMemo(() => ({
    legend: { textStyle: { color: "#4a6073" }, top: 0 },
    tooltip: { trigger: "axis" },
    xAxis: { type: "time", ...axisStyle },
    yAxis: series.data?.map((s, i) => ({ type: "value", name: s.unit, scale: true, position: i === 0 ? "left" : "right", offset: i === 2 ? 52 : 0, ...axisStyle, splitLine: { show: i === 0, lineStyle: { color: "#e2e9f0" } } })) ?? [{}],
    dataZoom: [{ type: "inside" }, { type: "slider", height: 18, bottom: 4, textStyle: { color: "#526578" } }],
    grid: { left: 56, right: picked.length > 2 ? 104 : 56, top: 40, bottom: 56 },
    series: series.data?.map((s, i) => ({ name: `${s.label} (${s.unit})`, type: "line", showSymbol: s.points.length === 1, yAxisIndex: i, data: s.points })) ?? [],
  }), [series.data]);

  const chartFromSql = useMemo(() => {
    if (!result || result.columns.length < 2 || result.rows.length === 0 || typeof result.rows[0][1] !== "number") return null;
    return {
      xAxis: { type: "category", data: result.rows.map((r) => String(r[0])), ...axisStyle },
      yAxis: { type: "value", ...axisStyle },
      series: [{ type: "bar", data: result.rows.map((r) => r[1]), itemStyle: { borderRadius: [4, 4, 0, 0] } }],
    };
  }, [result]);

  const run = async () => {
    if (!canAnalyze || busy) return;
    setBusy(true);
    setResult(null);
    setError(undefined);
    try {
      setResult(await api.post<SqlResult>("/analytics/sql", { sql }));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Page title="Análise de séries" subtitle="Séries temporais de indicadores e SQL analítico com DuckDB sobre toda a base local.">
      <Card title="Indicadores" extra={
        <select aria-label="Adicionar indicador à análise" value="" onChange={(e) => e.target.value && setPicked([...picked.filter((p) => p !== e.target.value), e.target.value].slice(-3))}>
          <option value="">+ adicionar indicador (máx. 3)</option>
          {indicators.data?.map((i) => <option key={i.key} value={i.key}>{i.label} — {i.source}</option>)}
        </select>
      }>
        <div className="row wrap gap-sm" style={{ marginBottom: 8 }}>
          {picked.map((p) => (
            <button key={p} className="badge" onClick={() => setPicked(picked.filter((x) => x !== p))} title="remover">{indicators.data?.find((i) => i.key === p)?.label ?? p} ×</button>
          ))}
        </div>
        <div className="row gap wrap small muted">
          <SeriesEntity indicators={picked} entity={entity} change={(value) => setParams({ ...Object.fromEntries(params), entity: value })} />
          <Link to={`/entity/${encodeURIComponent(entity)}`}>{entity}</Link>
          {picked.map((p) => <div key={p} className="row gap wrap">
            <Link to={`/copilot?${new URLSearchParams({ indicator: p, entity })}`}>Consultar {p} no Assistente</Link>
            <Link to={`/nucleo/linhagem?${new URLSearchParams({ indicator: p, entity })}`}>Linhagem de {p}</Link>
          </div>)}
        </div>
        <ErrorBox error={series.error ?? indicators.error} />
        {series.loading && !series.data ? <Loading /> : series.data?.every((s) => s.points.length === 0) ? (
          <span className="muted">Sem valores para esta seleção. Confira a entidade ou importe dados no Catálogo de dados.</span>
        ) : <EChart option={option} height={340} />}
      </Card>
      <div className="grid sql-grid">
        <Card title="Console SQL (DuckDB)" extra={<Button variant="primary" small onClick={run} disabled={busy || !canAnalyze}><Play size={13} /> Executar</Button>}>
          <div className="stack">
            <textarea aria-label="Consulta SQL" className="mono" rows={6} value={sql} onChange={(e) => setSql(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) run(); }} />
            {!canAnalyze && <span className="muted">Execução disponível para analistas e administradores.</span>}
            <ErrorBox error={error ?? schema.error} />
            {result && (
              <>
                <span className="muted small">{result.rows.length} linhas · {result.elapsed_ms} ms</span>
                {chartFromSql && <EChart option={chartFromSql} height={240} />}
                <DataTable columns={result.columns} rows={result.rows} maxHeight={360} />
              </>
            )}
          </div>
        </Card>
        <div className="stack">
          <Card title="Tabelas">
            {schema.data && Object.entries(schema.data.tables).map(([t, cols]) => (
              <div key={t} className="small" style={{ marginBottom: 6 }}><code>{t}</code><div className="muted">{cols}</div></div>
            ))}
          </Card>
          <Card title="Exemplos">
            <div className="list">
              {schema.data?.examples.map((ex) => (
                <a key={ex.title} className="list-item small" style={{ cursor: "pointer" }} onClick={() => setSql(ex.sql)}>{ex.title}</a>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </Page>
  );
}
