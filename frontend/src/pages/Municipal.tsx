import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowDownUp, ArrowUpRight, Download, MapPin, Plus } from "lucide-react";
import { Page, Card, Button, Empty, Loading, Stat, ErrorBox, Badge } from "../components/ui";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { fmtInt } from "../lib/format";
import { useStates } from "../components/Facilities";
import { type Project, type Projects } from "../lib/cases";
import { download, url } from "../lib/solutions";
import {
  criteria,
  select,
  measures,
  rules,
  asCSV,
  compareValues,
  differencesCSV,
  asGeo,
  readSnapshot,
  snapshot,
  label,
  normalize,
  type City,
  type Snapshot,
  type Metric,
  type Territory,
  type Boundaries,
} from "../lib/municipal";
import MunicipalMap from "../components/MunicipalMap";
import "./municipal.css";

function Profile({
  data,
  city,
  metric,
  project,
  compare,
  chosen,
  disabled,
}: {
  data: Territory;
  city: City;
  metric: Metric;
  project?: Project;
  compare: () => void;
  chosen: boolean;
  disabled: boolean;
}) {
  const references = [
    { place: city.name, value: city[metric] },
    { place: "Região de " + city.regionName, value: data.regions[city.region][metric] },
    { place: data.uf, value: data.total[metric] },
    { place: "Brasil", value: data.country[metric] },
  ];
  const relative = metric === "growth" || metric === "hospitals100k" || metric === "basic10k";
  const max = Math.max(...references.map((x) => Math.abs(x.value)), 0.001);
  return (
    <Card
      title={
        <span className="row gap-sm">
          <MapPin size={15} />
          {city.name} · {city.uf}
        </span>
      }
      extra={<Badge>IBGE {city.id}</Badge>}
    >
      <div className="stack">
        <span className="small muted">
          Região imediata de {city.regionName} · {data.regions[city.region].count} municípios
        </span>
        <div className="municipal-kpi">
          <div>
            <strong>{fmtInt(city.population)}</strong>
            <small>habitantes em 2026</small>
          </div>
          <div>
            <strong>{label("growth", city.growth)}</strong>
            <small>em relação a 2025</small>
          </div>
        </div>
        <div className="row spread">
          <span>Hospitais gerais</span>
          <b>{city.general}</b>
        </div>
        <div className="row spread">
          <span>Hospitais especializados</span>
          <b>{city.specialized}</b>
        </div>
        <div className="row spread">
          <span>Centros de saúde e UBS</span>
          <b>{fmtInt(city.basic)}</b>
        </div>
        <div className="municipal-ref stack">
          <b>{measures[metric]}</b>
          {references.map((r, i) => (
            <div key={i}>
              <div className="row gap spread small">
                <span>{r.place}</span>
                <strong>{label(metric, r.value)}</strong>
              </div>
              {relative && (
                <div className="municipal-bar">
                  <i
                    style={{
                      width: (Math.abs(r.value) * 100) / max + "%",
                      background: r.value < 0 ? "#d08a64" : i === 0 ? "#6fe4ce" : "#558e95",
                    }}
                  />
                </div>
              )}
            </div>
          ))}
        </div>
        <div className="row gap wrap">
          <Button small disabled={disabled && !chosen} onClick={compare}>
            {chosen ? "Retirar da comparação" : "Comparar município"}
          </Button>
          {project?.can_edit && (
            <Link
              className="btn btn-primary btn-sm"
              to={"/nucleo/acoes?project=" + project.id + "&municipio=" + city.id}
            >
              <Plus size={14} />
              Criar ação
            </Link>
          )}
        </div>
      </div>
    </Card>
  );
}

function ValueChanges({
  rows,
  source,
  focus,
}: {
  rows: City[];
  source: Snapshot;
  focus: (id: string) => void;
}) {
  const [limit, setLimit] = useState(10);
  if (!source.values) return <span>Arquivo v1 · Apenas os códigos podem ser comparados.</span>;
  const changes = compareValues(rows, source.values);
  const count = new Set(changes.map((i) => i.id)).size;
  if (!changes.length) {
    return (
      <span>
        {rows.some((r) => source.values[r.id])
          ? "Valores iguais nos municípios em comum."
          : "Não há municípios em comum para comparar valores."}
      </span>
    );
  }
  return (
    <>
      <div className="row gap wrap spread">
        <b>
          {count === 1 ? "1 município com valores diferentes" : count + " municípios com valores diferentes"}
        </b>
        <Button
          small
          onClick={() =>
            download(
              "mirante-" + source.criteria.uf.toLowerCase() + "-diferencas.csv",
              differencesCSV(changes),
              "text/csv;charset=utf-8",
            )
          }
        >
          <Download size={14} /> Baixar diferenças
        </Button>
      </div>
      <div className="table-wrap">
        <table aria-label="Diferenças nos indicadores municipais">
          <thead>
            <tr>
              <th>Município</th>
              <th>Indicador</th>
              <th>Arquivo</th>
              <th>Local</th>
              <th>Local − arquivo</th>
            </tr>
          </thead>
          <tbody>
            {changes.slice(0, limit).map((d) => (
              <tr key={d.id + d.field}>
                <td>
                  <Button small onClick={() => focus(d.id)}>
                    {d.name}
                  </Button>
                </td>
                <td>{d.field}</td>
                <td>{fmtInt(d.saved)}</td>
                <td>{fmtInt(d.current)}</td>
                <td>
                  {d.delta > 0 && "+"}
                  {fmtInt(d.delta)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {limit < changes.length && (
        <div>
          <Button small onClick={() => setLimit(limit + 20)}>
            Mostrar mais · {limit} de {changes.length} diferenças
          </Button>
        </div>
      )}
    </>
  );
}

function Results({
  data,
  geo,
  project,
  baseline,
  clear,
}: {
  data: Territory;
  geo?: Boundaries;
  project?: Project;
  baseline?: Snapshot;
  clear: () => void;
}) {
  const [params, setParams] = useSearchParams();
  const c = criteria(params);
  const metric = c.medida;
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const [asc, setAsc] = useState(false);
  const rows = select(data, c).sort(
    (a, b) => (asc ? 1 : -1) * (a[metric] - b[metric]) || a.name.localeCompare(b.name, "pt-BR"),
  );
  const focus = rows.find((row) => row.id === params.get("cidade")) ?? rows[0];
  const matches = query
    ? rows.filter((r) => normalize(r.name + " " + r.id).includes(normalize(query)))
    : rows;
  const size = 10;
  const current = Math.min(page, Math.max(0, Math.ceil(matches.length / size) - 1));
  const regions = Array.from(new Map(data.rows.map((r) => [r.region, r.regionName]))).sort((a, b) =>
    a[1].localeCompare(b[1], "pt-BR"),
  );
  const selected = new Set(
    (params.get("comparar") || "")
      .split(",")
      .filter((code) => data.rows.some((r) => r.id === code))
      .slice(0, 5),
  );
  const compared = data.rows.filter((row) => selected.has(row.id));
  function update(k: string, v: string, filter = false) {
    const copy = new URLSearchParams(params);
    if (v) copy.set(k, v);
    else copy.delete(k);
    if (filter) {
      copy.delete("cidade");
      setPage(0);
      setQuery("");
      clear();
    }
    setParams(copy, { replace: true });
  }
  function toggle(id: string) {
    if (selected.has(id)) selected.delete(id);
    else selected.add(id);
    update("comparar", Array.from(selected).join(","));
  }
  const previous = new Set(baseline?.ids),
    ids = new Set(rows.map((r) => r.id));
  const plus = rows.filter((r) => !previous.has(r.id)).map((r) => r.name);
  const minus =
    baseline?.ids
      .filter((i) => !ids.has(i))
      .map((code) => data.rows.find((r) => r.id === code)?.name ?? code) ?? [];
  const filename = "mirante-" + c.uf.toLowerCase();
  const total = (field: "population" | "hospitals" | "basic") => rows.reduce((x, r) => x + r[field], 0);
  const hasRegion = !c.regiao || regions.some(([id]) => c.regiao === id);
  return (
    <>
      <div className="municipal-filters">
        <label>
          Região imediata
          <select value={c.regiao} onChange={(e) => update("regiao", e.target.value, true)}>
            <option value="">Todas as regiões</option>
            {regions.map(([key, name]) => (
              <option value={key} key={key}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Indicador do mapa
          <select value={metric} onChange={(e) => update("medida", e.target.value, true)}>
            {Object.entries(measures).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          Critério de seleção
          <select value={c.regra} onChange={(e) => update("regra", e.target.value, true)}>
            {Object.entries(rules).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          População mínima
          <input
            type="number"
            min="0"
            max="250000000"
            placeholder="0"
            value={c.min || ""}
            onChange={(e) =>
              update(
                "min",
                e.target.value &&
                  String(Math.max(0, Math.min(250000000, Math.floor(Number(e.target.value))))),
                true,
              )
            }
          />
        </label>
      </div>
      {!hasRegion && <ErrorBox error="Região ausente nesta UF. Escolha outra região." />}
      {baseline && (
        <div className="municipal-compare stack">
          <div className="row spread gap wrap">
            <b>
              Comparação com o arquivo · {plus.length === 1 ? "1 entrada" : plus.length + " entradas"} ·{" "}
              {minus.length === 1 ? "1 saída" : minus.length + " saídas"}
            </b>
            <Button small onClick={clear}>
              Encerrar comparação
            </Button>
          </div>
          <span className="small muted">
            Arquivo · {baseline.edition}
            <br />
            Referência local · {data.edition}
            <br />
            Confira a origem e as datas antes de interpretar diferenças. O arquivo não é autenticado.
          </span>
          <ValueChanges
            rows={rows}
            source={baseline}
            focus={(id) => {
              update("cidade", id);
              document.getElementById("municipal-detail")?.scrollIntoView({ block: "start" });
            }}
          />
          {!!plus.length && (
            <details>
              <summary>Entraram</summary>
              {plus.join(", ")}
            </details>
          )}
          {!!minus.length && (
            <details>
              <summary>Saíram</summary>
              {minus.join(", ")}
            </details>
          )}
        </div>
      )}
      <div className="grid g4">
        <Stat
          label="Municípios no recorte"
          value={fmtInt(rows.length)}
          hint={"de " + data.rows.length + " em " + c.uf}
          accent="#79ded0"
        />
        <Stat
          label="População estimada"
          value={fmtInt(total("population"))}
          hint="IBGE · 2026"
          accent="#719dd7"
        />
        <Stat
          label="Hospitais"
          value={fmtInt(total("hospitals"))}
          hint={rows.filter((r) => r.hospitals === 0).length + " municípios sem hospital no recorte"}
          accent="#dab071"
        />
        <Stat
          label="Centros de saúde e UBS"
          value={fmtInt(total("basic"))}
          hint="CNES · abril de 2026"
          accent="#b49dda"
        />
      </div>
      {!focus ? (
        <Empty>Nenhum município corresponde aos critérios. Ajuste o recorte.</Empty>
      ) : (
        <>
          <div id="municipal-detail" className="municipal-duo">
            <Card title={measures[metric] + " · " + c.uf} extra={<Badge>IBGE + CNES</Badge>}>
              {geo ? (
                <MunicipalMap
                  geo={geo}
                  rows={rows}
                  all={data.rows}
                  focus={focus}
                  metric={metric}
                  pick={(id) => update("cidade", id)}
                />
              ) : (
                <Loading label="Carregando limites municipais…" />
              )}
            </Card>
            <Profile
              data={data}
              city={focus}
              project={project}
              metric={metric}
              compare={() => toggle(focus.id)}
              chosen={selected.has(focus.id)}
              disabled={selected.size >= 5}
            />
          </div>
        </>
      )}
      {compared.length > 0 && (
        <Card
          title={"Comparar municípios da UF · " + compared.length + "/5"}
          extra={
            <Button small onClick={() => update("comparar", "")}>
              Limpar comparação
            </Button>
          }
        >
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Indicador</th>
                  {compared.map((r) => (
                    <th key={r.id}>
                      {r.name}
                      {!ids.has(r.id) && " (fora do recorte)"}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(Object.keys(measures) as Metric[]).map((k) => (
                  <tr key={k}>
                    <td>{measures[k]}</td>
                    {compared.map((r) => (
                      <td key={r.id}>{label(k, r[k])}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
      <Card
        title="Municípios do recorte"
        extra={
          <div className="row wrap gap">
            <Button
              small
              disabled={!rows.length}
              onClick={() => download(filename + ".csv", asCSV(rows), "text/csv;charset=utf-8")}
            >
              <Download size={14} />
              CSV
            </Button>
            <Button
              small
              disabled={!rows.length || !geo}
              onClick={() =>
                geo && download(filename + ".geojson", asGeo(geo, rows, data.edition), "application/geo+json")
              }
            >
              GeoJSON
            </Button>
            <Button
              small
              disabled={!hasRegion}
              onClick={() =>
                download(filename + "-recorte.json", JSON.stringify(snapshot(data, c, rows), null, 2))
              }
            >
              Salvar recorte
            </Button>
          </div>
        }
      >
        <div className="stack">
          <div className="row gap wrap">
            <input
              type="search"
              aria-label="Buscar na lista"
              placeholder="Buscar nome ou código IBGE"
              className="grow"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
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
              <ArrowDownUp size={14} />
              {asc ? "Menores primeiro" : "Maiores primeiro"}
            </Button>
          </div>
          <span className="small muted">
            A busca filtra a lista. O mapa e os arquivos usam os {rows.length} municípios do recorte. O JSON
            guarda os critérios, códigos e contagens para repetir a consulta e comparar valores.
          </span>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Município</th>
                  <th>{measures[metric]}</th>
                  <th>Região imediata</th>
                  <th>IBGE</th>
                  <th>Comparar</th>
                </tr>
              </thead>
              <tbody>
                {matches.slice(size * current, size * (current + 1)).map((r) => (
                  <tr key={r.id} className={r.id === focus?.id ? "municipal-current" : ""}>
                    <td>
                      <button className="municipal-select" onClick={() => update("cidade", r.id)}>
                        {r.name}
                      </button>
                    </td>
                    <td>{label(metric, r[metric])}</td>
                    <td>{r.regionName}</td>
                    <td>{r.id}</td>
                    <td>
                      <input
                        type="checkbox"
                        aria-label={"Comparar " + r.name}
                        checked={selected.has(r.id)}
                        disabled={!selected.has(r.id) && selected.size >= 5}
                        onChange={() => toggle(r.id)}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!matches.length ? (
            <Empty>Nenhum nome ou código encontrado.</Empty>
          ) : (
            <div className="row spread gap wrap">
              <span className="small muted">
                {current * size + 1}–{Math.min((current + 1) * size, matches.length)} de {matches.length}
              </span>
              <div className="row gap">
                <Button small disabled={!current} onClick={() => setPage(current - 1)}>
                  Anterior
                </Button>
                <Button
                  small
                  disabled={(current + 1) * size >= matches.length}
                  onClick={() => setPage(current + 1)}
                >
                  Próxima
                </Button>
              </div>
            </div>
          )}
        </div>
      </Card>
    </>
  );
}

async function boundaries(uf: string) {
  if (!/^[A-Z]{2}$/.test(uf)) throw Error("Selecione uma UF.");
  const res = await fetch("/municipios/" + uf + ".geojson");
  if (!res.ok) throw Error("Malha local indisponível.");
  return res.json() as Promise<Boundaries>;
}

function View({
  uf,
  project,
  baseline,
  clear,
}: {
  uf: string;
  project?: Project;
  baseline?: Snapshot;
  clear: () => void;
}) {
  const data = useAsync(() => api.get<Territory>("/atlas/municipalities", { uf }), [uf]);
  const map = useAsync(() => boundaries(uf), [uf]);
  if (data.error) return <ErrorBox error={data.error} />;
  return (
    <>
      <ErrorBox error={map.error} />
      {data.data ? (
        <Results data={data.data} geo={map.data} project={project} baseline={baseline} clear={clear} />
      ) : (
        <Loading />
      )}
    </>
  );
}

export default function Municipal() {
  const [params, setParams] = useSearchParams();
  const states = useStates();
  const projects = useAsync(() => api.get<Projects>("/projects"));
  const [baseline, setBaseline] = useState<Snapshot>();
  const [failure, setFailure] = useState("");
  const { uf } = criteria(params);
  const list = projects.data?.projects || [];
  const project = params.has("project") ? list.find((p) => p.id === Number(params.get("project"))) : list[0];
  function reset(next: string) {
    setParams({ uf: next, ...(project ? { project: String(project.id) } : {}) });
    setBaseline(undefined);
    setFailure("");
  }
  async function open(file: File) {
    try {
      const input = await readSnapshot(file, states.data?.states || {});
      const next = new URLSearchParams();
      for (const [k, v] of Object.entries(input.criteria)) next.set(k, String(v));
      if (project) next.set("project", String(project.id));
      setParams(next);
      setBaseline(input);
      setFailure("");
    } catch {
      setBaseline(undefined);
      setFailure("Não foi possível abrir o recorte. Confira o formato, os valores e o limite de 512 KB.");
    }
  }
  return (
    <Page
      title="Atlas municipal"
      subtitle="Compare população e rede de saúde por município e região imediata."
      actions={
        <>
          <select
            aria-label="Projeto"
            value={project?.id || ""}
            onChange={(e) => {
              const p = new URLSearchParams(params);
              p.set("project", e.target.value);
              setParams(p);
            }}
          >
            {!project && <option value="">Selecione o projeto</option>}
            {list.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          <select aria-label="Unidade da Federação" value={uf} onChange={(e) => reset(e.target.value)}>
            {Object.entries(states.data?.states || {})
              .sort()
              .map(([code, name]) => (
                <option key={code} value={code}>
                  {code} · {name}
                </option>
              ))}
          </select>
        </>
      }
    >
      <div className="municipal stack">
        <div className="row wrap gap spread">
          <div className="row gap wrap">
            <Badge>5.571 municípios</Badge>
            <span className="small muted">IBGE 2025 e 2026 · CNES abril de 2026</span>
            {project && (
              <Link className="small row gap-sm" to={url(project.id, "saude")}>
                Mirante Saúde
                <ArrowUpRight size={13} />
              </Link>
            )}
          </div>
          <div className="row gap wrap">
            <Button small onClick={() => reset(uf)}>
              Limpar filtros
            </Button>
            <label className="btn btn-sm municipal-file">
              Abrir recorte
              <input
                aria-label="Abrir recorte municipal"
                type="file"
                accept=".json"
                disabled={!states.data}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) void open(f);
                  e.target.value = "";
                }}
              />
            </label>
          </div>
        </div>
        <ErrorBox error={failure || states.error || projects.error} />
        <View
          key={uf + (baseline ? JSON.stringify(baseline.criteria) : "")}
          uf={uf}
          project={project}
          baseline={baseline?.criteria.uf === uf ? baseline : undefined}
          clear={() => setBaseline(undefined)}
        />
        <div className="municipal-note small">
          Os hospitais incluem os gerais e especializados cadastrados. A ausência no recorte não exclui outras
          formas de atendimento. Os dados não indicam leitos livres, acesso ao SUS ou tempo de viagem.
          <details>
            <summary>Fontes e método</summary>
            <p>
              Estimativas de 2025 e 2026 da{" "}
              <a href="https://sidra.ibge.gov.br/tabela/6579" target="_blank" rel="noreferrer">
                tabela 6579 do IBGE
              </a>
              . As taxas usam a população estimada de 2026 e os cadastros ativos em abril. As taxas regionais
              são calculadas pelos totais. Variação é a diferença percentual entre as duas estimativas.
            </p>
            <p>
              Hospitais dos tipos 05 e 07 e centros de saúde e UBS do tipo 02. CNES e malha simplificada de
              2025 via{" "}
              <a
                href="https://github.com/ipea/geobr_prep_data/releases/tag/v2.0.0"
                target="_blank"
                rel="noreferrer"
              >
                Ipea/geobr
              </a>
              . As regiões imediatas são divisões do IBGE. Os limites aproximados servem à visualização.
            </p>
          </details>
        </div>
      </div>
    </Page>
  );
}
