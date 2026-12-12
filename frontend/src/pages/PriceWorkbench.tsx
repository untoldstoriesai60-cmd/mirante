import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowUpRight, Check, Download, Filter, Info, MapPin, Save, Search } from "lucide-react";
import { Button, ErrorBox, Loading } from "../components/ui";
import { api } from "../lib/api";
import { fmtDate, fmtDateTime, fmtInt } from "../lib/format";
import { useAsync } from "../lib/hooks";
import {
  base,
  exportLedger,
  failure,
  material,
  money,
  path,
  saveFile,
  type Batch,
  type Entry,
  type Filters,
  type Item,
  type Props,
  type Result,
  type Saved,
} from "../lib/research";

type Board = Props & { batch: Batch; lot: string; saved?: Saved };
type Review = Board & { result: Result; filters: Filters; apply: (next: Filters) => void; dirty: boolean };

function Stats({ data, quantity }: { data: Result; quantity: number }) {
  const s = data.summary;
  const points = data.points;
  const low = Number(s?.low),
    high = Number(s?.high);
  const scale = (price: string) => (high === low ? 50 : ((Number(price) - low) / (high - low)) * 100);
  return (
    <section className="rs-stats rs-panel" aria-label="Resultado da comparação">
      <div>
        <span>Compras distintas</span>
        <strong>{data.count}</strong>
        <small>{data.included} itens incluídos</small>
      </div>
      <div>
        <span>Mediana por compra</span>
        <strong data-testid="rs-median">{s ? money(s.median) : "—"}</strong>
        <small>{s ? "Média ≈ " + money(s.mean) : "Mínimo de 3 compras"}</small>
      </div>
      <div className="rs-spread">
        <span>Distribuição por preço unitário</span>
        {s ? (
          <>
            <div className="rs-strip">
              {points.map((p) => (
                <i
                  key={p.purchase}
                  style={{ left: scale(p.price) + "%" }}
                  title={money(p.price) + " · " + p.purchase}
                />
              ))}
              <b style={{ left: scale(s.median) + "%" }} />
            </div>
            <small className="row spread">
              <span>{money(s.low)}</span>
              <span>{money(s.high)}</span>
            </small>
          </>
        ) : (
          <small>Amplie a amostra para calcular.</small>
        )}
      </div>
      <div>
        <span>Simulação · {fmtInt(quantity)} un.</span>
        <strong>{s ? money(s.total) : "—"}</strong>
        <small>Quantidade × mediana</small>
      </div>
    </section>
  );
}
function Sensitivity({ data }: { data: Result }) {
  const comparison = data.summary?.sensitivity;
  if (!comparison) return null;
  const bounds = comparison.without_one;
  return (
    <aside className="rs-callout" aria-label="Sensibilidade da mediana">
      <b>Se uma compra sair da amostra</b>{" "}
      {bounds
        ? bounds[0] === bounds[1]
          ? "A mediana permanece em " + money(bounds[0]) + "."
          : "A mediana fica entre " + money(bounds[0]) + " e " + money(bounds[1]) + "."
        : "Restam apenas duas compras. A referência fica indisponível."}
      {data.count !== data.included && (
        <span>
          Se cada uma das {data.included} linhas tivesse o mesmo peso, a mediana seria{" "}
          {money(comparison.by_item)}. A simulação usa as {data.count} compras distintas.
        </span>
      )}
    </aside>
  );
}
function Inspect({
  entry,
  change,
  batch,
  project,
  result,
  filters,
  catalog,
  saved,
  dirty,
}: Review & { entry: Item; change: (reason: string) => void }) {
  const r = entry;
  const cause = result.reasons[r.id];
  const review = result.warnings.includes(r.id);
  const grouped = result.points.find((x) => x.purchase === r.purchase);
  return (
    <section className="rs-inspect">
      <div className="row gap wrap spread">
        <span className="rs-kicker">Item {r.id}</span>
        <span className={"rs-tag " + (cause ? "out" : review ? "warn" : "")}>
          {cause ? "Fora" : review ? "Conferir" : "Incluído"}
        </span>
      </div>
      <h3>{r.office}</h3>
      <Link to={`/atlas/municipios?project=${project.id}&uf=${batch.uf}&cidade=${r.city}`}>
        <MapPin size={13} /> {r.location} · {r.city}
      </Link>
      <dl>
        {[
          ["Preço unitário", money(r.price)],
          ["Quantidade", Number(r.quantity).toLocaleString("pt-BR", { maximumFractionDigits: 8 })],
          ["Apresentação", r.pack || "Incompleta"],
          ["Compra", fmtDate(r.date)],
          ["Resultado", r.result ? fmtDate(r.result) : "Sem data"],
          ["UASG", r.uasg],
        ].map(([key, value]) => (
          <div key={key}>
            <dt>{key}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <small>ID da compra e item</small>
      <code>{r.item}</code>
      <div className="rs-callout">
        {cause
          ? catalog.reasons[cause]
          : review
            ? "Fora das cercas estatísticas. O valor segue incluído até revisão."
            : "Atende aos filtros selecionados."}
        {!cause && grouped && (
          <span>
            Mediana desta compra · {money(grouped.price)} em {grouped.ids.length}{" "}
            {grouped.ids.length === 1 ? "item" : "itens"}.
          </span>
        )}
        {cause === "manual" && <span>{filters.excluded[r.id]}</span>}
      </div>
      {!saved && (!cause || cause === "manual") && (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            change(String(new FormData(e.currentTarget).get("reason") || "").trim());
          }}
        >
          {!cause && (
            <label>
              Justificativa da exclusão
              <textarea
                onInput={(e) =>
                  e.currentTarget.setCustomValidity(
                    e.currentTarget.value.trim().length < 5 ? "Informe pelo menos cinco caracteres." : "",
                  )
                }
                name="reason"
                required
                minLength={5}
                maxLength={240}
                placeholder="Ex. Condição de entrega distinta"
                rows={2}
              />
            </label>
          )}
          <Button type="submit" disabled={dirty}>
            {cause ? "Reincluir item" : "Excluir com justificativa"}
          </Button>
        </form>
      )}
    </section>
  );
}

function Ledger(props: Review) {
  const { batch, catalog, result, filters, apply } = props;
  const [params] = useSearchParams();
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState("all");
  const [choice, choose] = useState(params.get("linha") || "");
  const [limit, more] = useState(30);
  const [order, sort] = useState("date");
  const { warnings, reasons } = result;
  const matches = (r: Item) =>
    group === "all" ||
    (group === "in" && !reasons[r.id]) ||
    (group === "out" && reasons[r.id]) ||
    (group === "warn" && warnings.includes(r.id)) ||
    reasons[r.id] === group;
  const visible = batch.rows.filter(
    (r) =>
      matches(r) &&
      [r.office, r.city, r.location, r.item, r.uasg, r.id]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  if (order !== "date")
    visible.sort((a, b) => (Number(a.price) - Number(b.price)) * (order === "asc" ? 1 : -1));
  const selected = visible.find((r) => r.id === choice) ?? visible[0];
  const present = visible.slice(0, limit);
  if (selected && !present.includes(selected)) present.unshift(selected);
  function exclude(reason: string) {
    if (!selected) return;
    const temp = { ...filters.excluded };
    if (reason.length >= 5) temp[selected.id] = reason;
    else if (reasons[selected.id] === "manual") delete temp[selected.id];
    else return;
    apply({ ...filters, excluded: temp });
  }
  const counts = [
    ["all", "Todas", batch.rows.length],
    ["in", "Incluídas", result.included],
    ["warn", "Conferir", warnings.length],
    ["out", "Excluídas", Object.keys(reasons).length],
  ] as const;
  return (
    <section className="rs-ledger rs-panel">
      <aside className="rs-facets">
        <h3>
          <Filter size={14} /> Exibir linhas
        </h3>
        {counts.map(([key, title, n]) => (
          <button
            key={key}
            aria-pressed={group === key}
            onClick={() => {
              setGroup(key);
              more(30);
            }}
          >
            {title}
            <b>{n}</b>
          </button>
        ))}
        <div className="rs-kicker">Motivos</div>
        {Object.entries(result.counts).map(([k, n]) => (
          <button
            aria-pressed={group === k}
            key={k}
            onClick={() => {
              setGroup(k);
              more(30);
            }}
          >
            {catalog.reasons[k]}
            <b>{n}</b>
          </button>
        ))}
        <small>Exibir ou buscar linhas mantém o cálculo da amostra.</small>
      </aside>
      <div className="rs-table">
        <div className="rs-head">
          <div className="rs-find">
            <Search size={14} />
            <input
              aria-label="Buscar nas linhas"
              placeholder="Município, UASG, ID…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          <select aria-label="Ordenar itens" value={order} onChange={(e) => sort(e.target.value)}>
            <option value="date">Mais recentes</option>
            <option value="asc">Menor preço</option>
            <option value="desc">Maior preço</option>
          </select>
        </div>
        <div className="rs-scroll">
          <table aria-label="Resultados por item">
            <thead>
              <tr>
                <th>Unidade compradora</th>
                <th>Compra</th>
                <th>Qtd.</th>
                <th>Unitário</th>
              </tr>
            </thead>
            <tbody>
              {present.map((r) => (
                <tr key={r.id} className={selected?.id === r.id ? "chosen" : ""} onClick={() => choose(r.id)}>
                  <td>
                    <button aria-label={"Abrir item " + r.id} onClick={() => choose(r.id)}>
                      <i className={reasons[r.id] ? "out" : warnings.includes(r.id) ? "warn" : ""} />
                      {r.location}
                    </button>
                    <small title={r.office}>{r.office}</small>
                  </td>
                  <td>
                    {fmtDate(r.date)}
                    <small>
                      {reasons[r.id] ? "Excluído" : warnings.includes(r.id) ? "Conferir" : "Incluído"}
                    </small>
                  </td>
                  <td>{Number(r.quantity).toLocaleString("pt-BR", { maximumFractionDigits: 8 })}</td>
                  <td>{money(r.price)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {limit < visible.length && (
            <Button small onClick={() => more(limit + 50)}>
              Ver mais linhas ({visible.length})
            </Button>
          )}
          {!selected && <p className="rs-pad">Nenhuma linha corresponde à busca.</p>}
        </div>
      </div>
      {selected ? (
        <Inspect {...props} entry={selected} key={selected.id} change={exclude} />
      ) : (
        <span className="rs-pad">Ajuste os filtros de exibição.</span>
      )}
    </section>
  );
}

function Freeze({ filters, project }: Review) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const note = String(new FormData(e.currentTarget).get("note"));
    setBusy(true);
    setError("");
    try {
      const entry = await api.post<Entry>(base(project.id) + "/studies", { filters, note });
      navigate(path(project.id, entry.id));
    } catch (e) {
      setError(failure(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="rs-pad rs-panel stack" onSubmit={submit}>
      <div className="row spread wrap gap">
        <h2>Guardar memória de cálculo</h2>
        <span>Visível aos membros do projeto</span>
      </div>
      <label>
        Justificativa da amostra
        <textarea
          name="note"
          placeholder="Descreva a finalidade, a escolha da apresentação e as condições que precisam de revisão."
          rows={2}
          required
          minLength={10}
          maxLength={800}
        />
      </label>
      <ErrorBox error={error} />
      <div className="row gap wrap">
        <Button type="submit" variant="primary" disabled={busy}>
          <Save size={14} />
          {busy ? "Salvando…" : "Salvar memória"}
        </Button>
        <span>
          Preserva as linhas originais, critérios e cálculo. Depois, teste o assistente ou crie uma ação.
        </span>
      </div>
    </form>
  );
}

function Findings({ filters, dirty, apply, ...props }: Omit<Review, "result">) {
  const { batch, project, saved, catalog } = props;
  const state = useAsync(
    () =>
      saved
        ? Promise.resolve(saved.payload.analysis)
        : api.post<Result>(base(project.id) + "/preview", filters),
    [filters, saved],
  );
  const result = state.data;
  if (state.error) return <ErrorBox error={failure(state.error)} />;
  if (!result || state.loading) return <Loading />;
  const args = { filters, dirty, apply, ...props, result };
  return (
    <>
      <Stats quantity={filters.quantity} data={result} />
      <Sensitivity data={result} />
      {!result.summary && (
        <div className="rs-callout" role="status">
          Amostra insuficiente. São necessárias três compras distintas para simular ou salvar uma referência.
        </div>
      )}
      <div className="rs-subhead">
        <h2>Tratamento dos itens</h2>
        <div className="row gap wrap">
          <Button small onClick={() => exportLedger(batch, result, filters, catalog.reasons)}>
            <Download size={14} />
            Baixar CSV
          </Button>
          {saved && (
            <Button small onClick={() => saveFile("memoria-" + saved.id, saved)}>
              Exportar JSON
            </Button>
          )}
        </div>
      </div>
      <Ledger {...args} />
      <details className="rs-panel rs-pad rs-method">
        <summary>
          <Info size={15} /> Como o preço foi calculado · fonte e integridade
        </summary>
        <p>
          Dentro de cada compra, calculamos a mediana dos preços unitários dos itens elegíveis. Em seguida
          calculamos a mediana dessas compras, sem ponderar pelo volume. Cada compra pesa uma vez. Os valores
          são nominais. Revise frete, escala, local, prazo e especificação antes de usar a estimativa.
        </p>
        <p>
          Exigimos a mesma apresentação, resultado até o corte, valor e quantidade positivos e chave de item
          sem ambiguidade. Cada exclusão recebe o primeiro motivo aplicável. Com quatro compras ou mais, os
          alertas usam os quartis inclusivos e cercas de 1,5 intervalo interquartil. Os alertas não removem
          valores. Esta pesquisa exploratória exige validação humana.
        </p>
        <p>{batch.description}</p>
        <p>
          Consulta por data da compra · {fmtDate(batch.start)} a {fmtDate(batch.end)} · captura em{" "}
          {fmtDateTime(batch.fetched)}. O órgão está associado ao município da unidade compradora.
        </p>
        <small>SHA-256 do lote normalizado · {batch.fingerprint}</small>
        {batch.urls.map((url, i) => (
          <p key={url}>
            <a href={url} rel="noreferrer" target="_blank">
              Compras.gov.br · página {i + 1} <ArrowUpRight size={13} />
            </a>
            <small>SHA-256 da resposta original · {batch.hashes[i]}</small>
          </p>
        ))}
        <small>Método · {result.method}</small>
      </details>
      {!saved && result.summary && project.can_edit && !dirty && <Freeze {...args} />}
    </>
  );
}

export default function PriceWorkbench(props: Board) {
  const { batch, catalog, project, lot, saved } = props;
  const redirect = useNavigate();
  const [params] = useSearchParams();
  const unit = params.get("unidade") || "";
  const cityCode = params.get("cidade") || "";
  const amount = Number(params.get("qtd"));
  const imported = params.has("edicao");
  const wrongEdition =
    imported &&
    (params.get("edicao") !== batch.fingerprint ||
      !Object.hasOwn(batch.packs, unit) ||
      !Number.isInteger(amount) ||
      amount < 1 ||
      amount > 100000000 ||
      (cityCode && !batch.rows.some((r) => r.city === cityCode)));
  const [dirty, setDirty] = useState(false);
  const [filters, apply] = useState<Filters>(() =>
    saved
      ? saved.payload.filters
      : {
          source: lot,
          fingerprint: batch.fingerprint,
          pack: imported ? unit : Object.keys(batch.packs)[0],
          city: imported ? cityCode : "",
          minimum: 0,
          maximum: null,
          quantity: imported ? amount : 100,
          excluded: {},
        },
  );
  if (wrongEdition)
    return <ErrorBox error="Recorte incompatível. Abra a aba Análise para escolher outra amostra." />;
  const cities = Array.from(new Map(batch.rows.map((r) => [r.city, r.location]))).sort((a, b) =>
    a[1].localeCompare(b[1]),
  );
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fields = new FormData(e.currentTarget);
    const pack = String(fields.get("pack")),
      city = String(fields.get("city")),
      minimum = Number(fields.get("minimum")),
      maximum = Number(fields.get("maximum")) || null;
    const changed =
      pack !== filters.pack ||
      city !== filters.city ||
      minimum !== filters.minimum ||
      maximum !== filters.maximum;
    apply({
      ...filters,
      pack,
      city,
      minimum,
      maximum,
      quantity: Number(fields.get("quantity")),
      excluded: changed ? {} : filters.excluded,
    });
    setDirty(false);
  }
  return (
    <>
      {saved ? (
        <section className="rs-panel rs-pad stack">
          <div className="row gap wrap spread">
            <h2>
              Memória #{saved.id} · {material(batch)}
            </h2>
            <Link className="btn btn-sm" to={path(project.id) + "&lote=" + filters.source}>
              Nova análise do lote
            </Link>
          </div>
          <span>{saved.payload.note}</span>
          <small>
            {saved.author} · {fmtDateTime(saved.at)} · {filters.pack} ·{" "}
            {filters.city ? cities.find((x) => x[0] === filters.city)?.[1] : "Todos os municípios"} ·
            Quantidade por item de {filters.minimum} a {filters.maximum ?? "sem limite"}
          </small>
          <small>SHA-256 da memória · {saved.digest}</small>
          <div className="row gap wrap">
            <Link className="btn btn-primary" to={path(project.id, saved.id, true)}>
              Consultar assistente <ArrowUpRight size={14} />
            </Link>
            {project.can_edit && (
              <Link className="btn" to={`/nucleo/acoes?project=${project.id}&estudo=${saved.id}`}>
                Criar ação de revisão
              </Link>
            )}
          </div>
        </section>
      ) : (
        <section className="rs-panel">
          <div className="rs-head">
            <label className="rs-source">
              Material e lote
              <select value={lot} onChange={(e) => redirect(path(project.id) + "&lote=" + e.target.value)}>
                {lot.startsWith("l") && (
                  <option value={lot}>
                    Lote #{lot.slice(1)} · {material(batch)}
                  </option>
                )}
                {catalog.samples.map((s) => (
                  <option key={s.key} value={s.key}>
                    {material(s)}
                  </option>
                ))}
              </select>
            </label>
            <div className="rs-period">
              <span className="rs-tag">{lot.startsWith("l") ? "Coleta do projeto" : "Referência local"}</span>
              <small>
                {fmtDate(batch.start)} a {fmtDate(batch.end)} · {batch.rows.length} itens
              </small>
            </div>
          </div>
          <form onSubmit={submit} onChange={() => setDirty(true)} className="rs-pad">
            <div className="rs-inputs rs-filters">
              <label>
                Apresentação
                <select name="pack" defaultValue={filters.pack}>
                  {Object.keys(batch.packs).map((pack) => (
                    <option key={pack}>{pack}</option>
                  ))}
                </select>
              </label>
              <label>
                Município comprador
                <select name="city" defaultValue={filters.city}>
                  <option value="">Todos os municípios</option>
                  {cities.map(([key, name]) => (
                    <option key={key} value={key}>
                      {name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Qtd. mín.
                <input type="number" name="minimum" min="0" max="1000000000" defaultValue={filters.minimum} />
              </label>
              <label>
                Qtd. máx.
                <input
                  type="number"
                  name="maximum"
                  min="1"
                  max="1000000000"
                  defaultValue={filters.maximum ?? ""}
                  placeholder="Livre"
                />
              </label>
              <label>
                Qtd. planejada
                <input
                  type="number"
                  name="quantity"
                  min="1"
                  max="100000000"
                  required
                  defaultValue={filters.quantity}
                />
              </label>
              <Button type="submit" variant="primary">
                <Check size={15} />
                Aplicar
              </Button>
            </div>
            {dirty && (
              <small role="status" className="rs-pending">
                Os resultados abaixo ainda usam a seleção anterior. Alterar a amostra limpa exclusões manuais.
              </small>
            )}
          </form>
        </section>
      )}
      <Findings {...props} filters={filters} dirty={dirty} apply={apply} />
    </>
  );
}
