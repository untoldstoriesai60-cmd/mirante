import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowUpRight, Download, MapPinned, Split } from "lucide-react";
import { api } from "../lib/api";
import { useAsync, useCanAnalyze } from "../lib/hooks";
import { fmtBRL, fmtDate, fmtInt, fmtCompact } from "../lib/format";
import type { Origin } from "../lib/cases";
import type { IngestRun } from "../lib/types";
import { RunStatus } from "../components/RunHistory";
import TerritoryMap from "../components/TerritoryMap";
import { Button, Card, Empty, ErrorBox, Loading, Page, Stat } from "../components/ui";

interface Totals { registros: number; valor_global: number }
interface City extends Totals { ibge: string; nome: string }
interface State extends Totals { uf: string; nome: string; municipios: City[] }
interface Report extends Totals {
  dates: string[]; day: string | null; latest_allowed: string; states: State[]; origin?: Origin;
}

function Collect({ latest, done }: { latest: string; done: (day: string) => void }) {
  const [run, setRun] = useState<IngestRun>();
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const active = run && !run.finished_at;
  useEffect(() => {
    if (!active) return;
    let disposed = false;
    const timer = setTimeout(async () => {
      try {
        const next = await api.get<IngestRun>(`/ingest/runs/${run.id}`);
        if (disposed) return;
        setRun(next);
        if (next.status === "success") done(String(next.stats.data));
      } catch (e) {
        if (!disposed) { setRun(undefined); setError(String(e)); }
      }
    }, 2500);
    return () => { disposed = true; clearTimeout(timer); };
  }, [run]);

  async function collect(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSending(true);
    setError("");
    const data = new FormData(e.currentTarget).get("data");
    try {
      setRun(await api.post<IngestRun>("/connectors/pncp_contratos/run", { params: { data } }));
    } catch (e) { setError(String(e)); } finally { setSending(false); }
  }

  return <div className="stack">
    <form className="row wrap controls gap" onSubmit={collect}>
      <label>Coletar dia encerrado em Brasília<input type="date" name="data" required max={latest} defaultValue={latest} /></label>
      <Button type="submit" disabled={sending || active} variant="primary"><Download size={15} />Coletar do PNCP</Button>
    </form>
    {run && <div className="row gap small" role="status"><Link to={`/data?run=${run.id}`}>Coleta #{run.id}</Link>
      <RunStatus status={run.status} /></div>}
    <ErrorBox error={error || (run?.status === "error" ? run.message : "")} />
  </div>;
}

export default function Contracts() {
  const analyst = useCanAnalyze();
  const [params, setParams] = useSearchParams();
  const day = params.get("day") ?? "";
  const [metric, setMetric] = useState<keyof Totals>("valor_global");
  const money = metric === "valor_global";
  const [search, setSearch] = useState("");
  const query = useAsync(() => api.get<Report>("/analytics/contracts", { day }), [day]);
  const data = query.data;
  const state = data?.states.find((s) => s.uf === params.get("uf"));
  const uf = state?.uf ?? "";
  const select = (uf: string, selectedDay = data?.day ?? "") => {
    setSearch("");
    setParams(uf ? { day: selectedDay, uf } : { day: selectedDay });
  };
  const totals = state ?? data;
  const rows = (state?.municipios ?? data?.states ?? []).filter((r) =>
    `${r.nome} ${"uf" in r ? r.uf : r.ibge}`.toLocaleLowerCase("pt-BR").includes(search.toLocaleLowerCase("pt-BR").trim())
  ).sort((a, b) => b[metric] - a[metric]);
  const timeline = new URLSearchParams({ kind: "procurement", start: data?.day ?? "", end: data?.day ?? "", uf, map: "1" });
  const lineage = new URLSearchParams({ indicator: money ? "pncp.valor_global" : "pncp.contratos",
    entity: uf ? `uf:${uf}` : "pais:BR", day: data?.day ?? "" });
  const location = state?.nome ?? "Brasil";
  return <Page title="Contratações públicas"
    subtitle="Contratos e empenhos de despesa por local da unidade contratante. O valor global publicado não indica quanto foi pago."
    actions={<><Link className="btn" to="/nucleo/precos">Preços por item</Link><a className="btn" href="https://www.gov.br/pncp/pt-br/pncp/manuais" rel="noreferrer" target="_blank">Manual do PNCP <ArrowUpRight size={14} /></a></>}>
    <ErrorBox error={query.error} />
    <Card><div className="contract-filters">
      <div className="row wrap gap controls">
        <label>Publicação disponível<select value={data?.day ?? ""} disabled={!data?.dates.length} onChange={(e) => select(uf, e.target.value)}>
          {!data?.states.length && <option value={data?.day ?? ""}>Sem coleta {fmtDate(data?.day)}</option>}
          {data?.dates.map((date) => <option key={date} value={date}>{fmtDate(date)}</option>)}
        </select></label>
        <label>Unidade contratante<select value={uf} onChange={(e) => select(e.target.value)} disabled={!data?.states.length}>
          <option value="">Brasil</option>
          {data?.states.map((s) => <option key={s.uf} value={s.uf}>{s.uf} · {s.nome}</option>)}
        </select></label>
      </div>
      {analyst && data && <Collect latest={data.latest_allowed} done={(value) => { select(uf, value); if (value === day) query.reload(); }} />}
    </div></Card>
    {query.loading && <Loading />}
    {data && data.states.length === 0 && <Card><Empty>Sem publicações carregadas para este dia.
      {analyst ? " Escolha uma data e clique em Coletar do PNCP. A consulta nacional pode levar alguns minutos." : " Peça a um analista para iniciar a coleta."}
    </Empty></Card>}
    {data && data.states.length > 0 && totals && <>
      <div className="grid g3 pncp-stats">
        <Stat label={`Valor global · ${location}`} value={fmtBRL(totals.valor_global)} accent="var(--brand)" hint="Soma das publicações de despesa" />
        <Stat label="Publicações" value={fmtInt(totals.registros)} hint={`${fmtDate(data.day)} · receitas excluídas`} />
        <Stat label={state ? "Municípios identificados" : "UFs com publicações"}
          value={state ? state.municipios.filter((c) => c.ibge).length : data.states.filter((s) => s.registros).length}
          hint={data.origin && <Link to={`/data?run=${data.origin.run_id}`}>Verificação e origem · coleta #{data.origin.run_id}</Link>} />
      </div>
      <div className="territory-grid">
        <Card title="Brasil · por UF" extra={<select aria-label="Ordenar e colorir por" value={metric}
          onChange={(e) => setMetric(e.target.value as keyof Totals)}>
          <option value="valor_global">Valor global</option><option value="registros">Publicações</option>
        </select>}>
          <TerritoryMap uf={uf} select={select} values={Object.fromEntries(data.states.map((s) => [s.uf, s[metric]]))}
            format={money ? (n) => "R$ " + fmtCompact(n) : fmtInt} legend={money ? "Valor global" : "Publicações"} />
          <div className="row gap wrap small service-links">
            <Link className="btn" to={`/atlas/linha-do-tempo?${timeline}`}><MapPinned size={15} />Abrir no Atlas</Link>
            <Link className="btn" to={`/nucleo/linhagem?${lineage}`}><Split size={15} />Linhagem do dia</Link>
          </div>
        </Card>
        <Card title={state ? `Municípios · ${uf}` : "Unidades da Federação"} extra={state &&
          <Button small onClick={() => select("")}>Ver Brasil</Button>}>
          <div className="stack">
            <input type="search" aria-label="Buscar local" placeholder={state ? "Município ou código IBGE" : "Nome ou sigla da UF"} value={search} onChange={(e) => setSearch(e.target.value)} />
            <div className="table-wrap contract-table">
              <table><thead><tr><th>{state ? "Município · IBGE" : "UF"}</th><th>Publicações</th><th>Valor global</th></tr></thead>
                <tbody>{rows.map((r) => <tr key={"uf" in r ? r.uf : r.ibge}>
                  <td>{"uf" in r ? <button className="region-link" onClick={() => select(r.uf)}>{r.uf} · {r.nome}</button> :
                    <>{r.nome} <small className="muted">{r.ibge}</small></>}
                    <div className="region-bar" style={{ width: `${rows[0][metric] ? r[metric] / rows[0][metric] * 100 : 0}%` }} />
                  </td><td>{fmtInt(r.registros)}</td><td>{fmtBRL(r.valor_global)}</td>
                </tr>)}</tbody>
              </table>
              {!rows.length && <Empty>Nenhum local nesta seleção.</Empty>}
            </div>
          </div>
        </Card>
      </div>
    </>}
  </Page>;
}
