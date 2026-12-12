import { useState } from "react";
import { Link } from "react-router-dom";
import { Download, ArrowUpRight } from "lucide-react";
import { useAsync, useCanAnalyze } from "../lib/hooks";
import { fmt, fmtInt, fmtDateTime } from "../lib/format";
import { api } from "../lib/api";
import { root } from "../lib/studio";
import { url, download, type Solution } from "../lib/solutions";
import type { Project } from "../lib/cases";
import { Card, Button, ErrorBox, Loading, Empty, Stat } from "./ui";
import TerritoryMap from "./TerritoryMap";

type Row = {
  name: string;
  id: string;
  uf: string;
  entity?: string;
  source?: string;
  region?: string;
  hospitals?: number[][];
  values: Record<string, number>;
};
type Data = {
  title: string;
  columns: Record<string, string>;
  rows: Row[];
  url?: string;
  snapshot?: string;
  connector?: string;
  indicator?: string;
  kind?: string;
  periods?: string[];
};
interface Batch {
  id: number;
  source: string;
  period: string;
  at: string;
  owner: string;
}
const example =
  "municipio;unidades;leitos;leitos_sus;profissionais;equipamentos;internacoes;gastos;casos;populacao\n150140;24;520;380;1600;35;260;450000,50;82;1270000\n150060;5;45;25;80;6;52;22000;14;120000\n";
const norm = (t: string) =>
  t
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
const views: Record<string, string> = {
  saude: "",
  ambiental: "/atlas/linha-do-tempo?kind=fire&days=30",
  governo: "/nucleo/contratos",
  logistica: "/scenarios",
  energia: "/geo",
  industria: "/analytics",
  agro: "/analytics",
};

function HealthUpload({ path, done }: { path: string; done: (id: number) => void }) {
  const [csv, setCsv] = useState("");
  const [preview, setPreview] = useState<{ sample: Row[]; count: number; id: number }>();
  const [source, setSource] = useState("");
  const [period, setPeriod] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit() {
    setBusy(true);
    setError("");
    try {
      const info = await api.post<NonNullable<typeof preview>>(path + "?commit=" + !!preview, {
        csv,
        period,
        source,
      });
      if (preview) {
        done(info.id);
        setCsv("");
        setPreview(undefined);
      } else setPreview(info);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <details className="twin-note">
      <summary>Importar indicadores municipais</summary>
      <div className="stack studio-form">
        <p className="small muted">
          CSV em UTF-8 com ponto e vírgula, até 1 MB. Uma linha por município com código IBGE e ao menos uma
          medida. Campos vazios indicam ausência de dados. Use apenas agregados sem identificação individual. Cada
          envio cria um lote separado neste projeto.
        </p>
        <div className="row gap wrap">
          <Button small onClick={() => download("exemplo-ficticio-saude.csv", "\ufeff" + example, "text/csv")}>
            <Download size={14} />
            Baixar exemplo fictício
          </Button>
        </div>
        <fieldset disabled={busy} className="grid g2 twins-fields" onChange={() => setPreview(undefined)}>
          <label>
            Fonte do lote
            <input value={source} onChange={(e) => setSource(e.target.value)} maxLength={150} />
          </label>
          <label>
            Competência
            <input type="month" value={period} onChange={(e) => setPeriod(e.target.value)} />
          </label>
          <label>
            CSV de totais municipais
            <input
              type="file"
              accept=".csv"
              onChange={async (e) => {
                const f = e.target.files?.[0];
                setCsv("");
                setError("");
                if (!f) return;
                if (f.size > 1000000) return setError("O arquivo excede 1 MB.");
                try {
                  setCsv(await f.text());
                } catch {
                  setError("Não foi possível ler o arquivo.");
                }
              }}
            />
          </label>
        </fieldset>
        <ErrorBox error={error} />
        {preview && (
          <div className="stack small">
            <b>{preview.count} municípios · amostra</b>
            {preview.sample.map((r) => (
              <span key={r.id}>
                {r.name} ·{" "}
                {Object.entries(r.values)
                  .map(([k, v]) => k + " " + fmt(v))
                  .join(" · ")}
              </span>
            ))}
          </div>
        )}
        <div>
          <Button
            variant="primary"
            onClick={submit}
            disabled={busy || !csv || source.trim().length < 3 || !period}
          >
            {preview ? "Gravar lote no projeto" : "Conferir arquivo"}
          </Button>
        </div>
      </div>
    </details>
  );
}

function Explore({ data, project, m }: { data: Data; project: Project; m: Solution }) {
  const [metric, setMetric] = useState(Object.keys(data.columns)[0]);
  const [uf, setUf] = useState("");
  const [q, setQ] = useState("");
  const [asc, setAsc] = useState(false);
  const [page, setPage] = useState(0);
  const [city, setCity] = useState(false);
  const [comparison, setComparison] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [run, setRun] = useState(0);
  const analyst = useCanAnalyze();
  const ams = data.indicator === "ams";
  const rows = data.rows.filter((r) => !ams || (city ? r.id.length > 2 : r.id.length === 2));
  const total: Record<string, number> = {},
    pop: Record<string, number> = {};
  for (const r of rows) {
    const v = r.values[metric];
    if (v == null) continue;
    if (metric === "cobertura") {
      total[r.uf] = (total[r.uf] || 0) + 1000 * r.values.leitos;
      pop[r.uf] = (pop[r.uf] || 0) + r.values.populacao;
    } else total[r.uf] = (total[r.uf] || 0) + v;
  }
  if (metric === "cobertura") for (const k of Object.keys(total)) total[k] /= pop[k];
  const shown = rows
    .filter((r) => (!uf || r.uf === uf) && norm(r.name + " " + r.id + " " + r.uf).includes(norm(q.trim())))
    .sort((a, b) => {
      const av = a.values[metric],
        bv = b.values[metric];
      return av == null ? (bv == null ? 0 : 1) : bv == null ? -1 : asc ? av - bv : bv - av;
    });
  const modern = data.snapshot === "202604";
  const points =
    modern && uf && ["hospitais", "gerais", "especializados"].includes(metric)
      ? shown
          .flatMap((r) => r.hospitals || [])
          .filter((p) => metric === "hospitais" || p[2] === (metric === "gerais" ? 5 : 7))
      : [];
  const selected = rows.filter((r) => comparison.includes(r.id));
  const choose = (s: string) => {
    setUf(s);
    setQ("");
    setPage(0);
  };
  const isIndex = m.source === "industria";
  const values = shown.map((r) => r.values[metric]).filter((v) => v != null);
  const sum =
    metric === "cobertura"
      ? (1000 * shown.reduce((n, r) => n + (r.values.cobertura == null ? 0 : r.values.leitos), 0)) /
        shown.reduce((n, r) => n + (r.values.cobertura == null ? 0 : r.values.populacao), 0)
      : values.reduce((a, b) => a + b, 0);
  const columns = Object.keys(data.columns);
  async function collect(municipio?: string) {
    setError("");
    setBusy(true);
    setRun(0);
    try {
      const result = await api.post<{ id: number }>(
        "/connectors/" + (municipio ? "ibge_ams" : data.connector) + "/run",
        { params: municipio ? { municipio } : m.source === "governo" ? { uf } : {} },
      );
      setRun(result.id);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="stack">
      <div className="row wrap gap spread">
        <div className="row wrap gap">
          <strong>{data.title}</strong>
          {data.url && (
            <a href={data.url} rel="noreferrer" target="_blank">
              Fonte
            </a>
          )}
        </div>
        <div className="row wrap gap">
          {modern && <Link className="btn btn-sm" to={"/atlas/municipios?project="+project.id+"&uf="+(uf||project.uf||"PA")}>Atlas municipal <ArrowUpRight size={13}/></Link>}
          {data.connector && analyst && (
            <Button small disabled={busy || (m.source === "governo" && !uf)} onClick={() => collect()}>
              {m.source === "governo" ? "Coletar pregões da UF" : "Coletar no Catálogo de dados"}
            </Button>
          )}
          {views[m.source] && (
            <Link className="btn btn-sm" to={views[m.source]}>
              Explorar no Mirante <ArrowUpRight size={13} />
            </Link>
          )}
        </div>
      </div>
      {run > 0 && (
        <div className="twin-note">
          Coleta enviada à fila. <Link to={"/data?run=" + run}>Acompanhar lote #{run}</Link>. Atualize o recorte
          após a conclusão.
        </div>
      )}
      <ErrorBox error={error} />
      <div className="row wrap gap">
        <select
          aria-label="Medida territorial"
          value={metric}
          onChange={(e) => {
            setMetric(e.target.value);
            setPage(0);
          }}
        >
          {columns.map((k) => (
            <option key={k} value={k}>
              {data.columns[k]}
            </option>
          ))}
        </select>
        {ams && (
          <select
            aria-label="Nível territorial"
            value={city ? "city" : "uf"}
            onChange={(e) => {
              setCity(e.target.value === "city");
              setComparison([]);
              choose("");
            }}
          >
            <option value="uf">UF</option>
            <option value="city">Municípios coletados</option>
          </select>
        )}
        {uf && (
          <Button small onClick={() => choose("")}>
            Ver Brasil · {uf} ×
          </Button>
        )}
      </div>
      <div className="territory-grid">
        <Card title={modern && uf ? "Distribuição · " + uf : "Distribuição por UF"}>
          <TerritoryMap
            points={points}
            zoom={modern}
            uf={uf}
            select={choose}
            values={total}
            format={(n) => fmt(n)}
            legend={data.columns[metric]}
            missingLabel="Sem dados"
          />
          {modern && (
            <p className="small muted">
              Registros sem motivo de desativação no CNES. Hospitais gerais e especializados correspondem aos tipos
              05 e 07. Selecione uma UF e uma medida de hospitais para ver pontos aproximados. A busca filtra os
              pontos e a tabela.
            </p>
          )}
          <p className="small muted">
            Tons mais fortes indicam valores maiores. Uma UF sem cobertura fica sem valor.{" "}
            {m.source === "saude"
              ? "A capacidade cadastrada não indica vagas disponíveis."
              : "O catálogo e as coletas locais podem ter cobertura parcial."}
          </p>
        </Card>
        <div className="stack">
          <div className="grid g2">
            <Stat
              label={isIndex ? "Maior índice" : data.columns[metric]}
              value={values.length ? fmt(isIndex ? Math.max(...values) : sum) : "—"}
              hint={uf || "Recorte visível"}
            />
            <Stat
              label="Registros com valor"
              value={fmtInt(values.length)}
              hint={"de " + fmtInt(shown.length) + " registros"}
            />
          </div>
          <div className="row wrap gap">
            <input
              aria-label="Pesquisar no recorte"
              className="grow"
              placeholder="Buscar por nome, código ou UF"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(0);
              }}
            />
            <Button
              small
              onClick={() => {
                setAsc(!asc);
                setPage(0);
              }}
            >
              {asc ? "Menores primeiro" : "Maiores primeiro"}
            </Button>
          </div>
          {shown.length === 0 ? (
            <Empty>
              {ams && city
                ? "Escolha um município na base CNES e colete a série AMS."
                : "Nenhum resultado. Confira o filtro ou faça uma coleta."}
            </Empty>
          ) : (
            <>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Comparar</th>
                      <th>Local</th>
                      <th>{data.columns[metric]}</th>
                      <th>Detalhes</th>
                    </tr>
                  </thead>
                  <tbody>
                    {shown.slice(page * 10, page * 10 + 10).map((r) => (
                      <tr key={r.id}>
                        <td>
                          <input
                            type="checkbox"
                            aria-label={"Comparar " + r.name}
                            checked={comparison.includes(r.id)}
                            disabled={comparison.length >= 4 && !comparison.includes(r.id)}
                            onChange={(e) =>
                              setComparison(
                                e.target.checked ? [...comparison, r.id] : comparison.filter((k) => k !== r.id),
                              )
                            }
                          />
                        </td>
                        <td title={r.name} style={{ maxWidth: 210 }}>
                          {r.entity ? (
                            <Link to={"/entity/" + encodeURIComponent(r.entity)}>{r.name}</Link>
                          ) : (
                            r.name
                          )}{" "}
                          · {r.uf}
                        </td>
                        <td>{fmt(r.values[metric])}</td>
                        <td>
                          {data.kind && (
                            <Link
                              to={
                                "/atlas/linha-do-tempo?days=30&kind=" +
                                data.kind +
                                "&uf=" +
                                r.uf +
                                "&project=" +
                                project.id
                              }
                            >
                              Eventos
                            </Link>
                          )}
                          {data.indicator && (
                            <Link
                              to={
                                "/nucleo/linhagem?indicator=" +
                                (ams ? "ams." + metric : data.indicator) +
                                "&entity=" +
                                encodeURIComponent(r.region || r.id)
                              }
                            >
                              Linhagem
                            </Link>
                          )}
                          {m.source === "saude" && !ams && (
                            <>
                              {r.id}{" "}
                              {analyst && (
                                <Button small disabled={busy} onClick={() => collect(r.id)}>
                                  Coletar AMS
                                </Button>
                              )}
                            </>
                          )}
                          {r.source && <span className="muted small">{r.source}</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="row wrap spread gap">
                <Button small disabled={!page} onClick={() => setPage(page - 1)}>
                  Anterior
                </Button>
                <span className="muted small">
                  Página {page + 1} de {Math.ceil(shown.length / 10)}
                </span>
                <Button small disabled={(page + 1) * 10 >= shown.length} onClick={() => setPage(page + 1)}>
                  Próxima
                </Button>
              </div>
            </>
          )}
        </div>
      </div>
      {selected.length > 0 && (
        <Card
          title="Comparação do recorte"
          extra={
            <Button small onClick={() => setComparison([])}>
              Limpar
            </Button>
          }
        >
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Indicador</th>
                  {selected.map((r) => (
                    <th key={r.id}>
                      {r.name} · {r.uf}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {columns.map((k) => (
                  <tr key={k}>
                    <td>{data.columns[k]}</td>
                    {selected.map((r) => (
                      <td key={r.id}>{fmt(r.values[k])}</td>
                    ))}
                  </tr>
                ))}
                {project.can_edit && (
                  <tr>
                    <td>Planejamento</td>
                    {selected.map((r) => (
                      <td key={r.id}>
                        <Link
                          to={
                            url(project.id, m.key) +
                            "&aba=unidades&novo=1&" +
                            new URLSearchParams({
                              uf: r.uf,
                              name: r.name,
                              ...(r.entity ? { entity: r.entity } : {}),
                            })
                          }
                        >
                          Criar gêmeo
                        </Link>
                      </td>
                    ))}
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}

export default function SectorData({ project, m }: { project: Project; m: Solution }) {
  const base = root(project.id);
  const health = m.source === "saude";
  const [dataset, setDataset] = useState("");
  const [period, setPeriod] = useState("");
  const batches = useAsync(
    () => (health ? api.get<Batch[]>(base + "/health-batches") : Promise.resolve([])),
    [health, base],
  );
  const selected = batches.data?.find((b) => "b" + b.id === dataset);
  const data = useAsync(
    () =>
      api.get<Data>(base + "/sector-data/" + m.key, {
        batch: dataset.startsWith("b") ? dataset.slice(1) : "",
        year: dataset.startsWith("b") ? "" : dataset,
        period,
      }),
    [base, m.key, dataset, period],
  );
  return (
    <div className="stack">
      {health && (
        <>
          {project.can_edit && (
            <HealthUpload
              key={dataset}
              path={base + "/health-batches"}
              done={(id) => {
                setDataset("b" + id);
                batches.reload();
              }}
            />
          )}
          <div className="row gap wrap">
            <label>
              Base de saúde
              <select value={dataset} onChange={(e) => setDataset(e.target.value)}>
                <option value="">CNES · abril de 2026</option>
                <option value="2015">CNES 2015 · referência histórica</option>
                <option value="2009">IBGE · AMS 2009</option>
                <option value="2005">IBGE · AMS 2005</option>
                {batches.data?.map((b) => (
                  <option key={b.id} value={"b" + b.id}>
                    {b.period} · {b.source} · #{b.id}
                  </option>
                ))}
              </select>
            </label>
            {selected && (
              <span className="small muted">
                Importado por {selected.owner} em {fmtDateTime(selected.at)}
              </span>
            )}
          </div>
          <span className="small muted">
            Cada base tem uma metodologia e um período próprios. A série AMS é pública na instância. Os lotes
            importados ficam no projeto. Selecione até quatro locais para comparar.
          </span>
        </>
      )}
      <div className="row wrap gap">
        {data.data?.periods?.length ? (
          <select aria-label="Período" value={period} onChange={(e) => setPeriod(e.target.value)}>
            <option value="">Mais recente</option>
            {data.data.periods.map((d) => (
              <option key={d} value={d}>
                {d.slice(0, m.source === "agro" ? 4 : 7)}
              </option>
            ))}
          </select>
        ) : null}
        <Button
          small
          disabled={data.loading}
          onClick={() => {
            data.reload();
            batches.reload();
          }}
        >
          Atualizar recorte
        </Button>
        {data.data?.connector && (
          <Link className="small" to="/data">
            Parâmetros de coleta
          </Link>
        )}
      </div>
      <ErrorBox error={data.error || batches.error} />
      {data.loading && <Loading />}
      {data.data && (
        <Explore
          key={dataset + period + data.data.title + data.data.rows.length}
          data={data.data}
          project={project}
          m={m}
        />
      )}
    </div>
  );
}
