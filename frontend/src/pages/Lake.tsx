import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Play, Upload } from "lucide-react";
import { Badge, Card, DataTable, ErrorBox, Loading, Page } from "../components/ui";
import { useCanAnalyze, useIsAdmin } from "../lib/hooks";
import {
  type Dataset, type LineageGraph, type ObjectBinding, type Table, type Transaction, type Transform, errorText,
  fmtDateTime, investigation, lake, toBase64,
} from "../lib/platform";

type Tab = "datasets" | "consulta" | "transformacoes" | "linhagem" | "objetos";
const TABS: [Tab, string][] = [
  ["datasets", "Datasets"], ["consulta", "Consulta SQL"], ["transformacoes", "Transformações"],
  ["linhagem", "Linhagem"], ["objetos", "Objetos da ontologia"],
];

const rows = (t?: Table) => t?.rows ?? [];

export default function Lake() {
  const [params, setParams] = useSearchParams();
  const tab = (params.get("aba") as Tab) || "datasets";
  const [datasets, setDatasets] = useState<Dataset[]>();
  const [error, setError] = useState<string>();
  const load = useCallback(() => lake.datasets().then(setDatasets).catch((e) => setError(errorText(e))), []);
  useEffect(() => { load(); }, [load]);
  return (
    <Page title="Lake e transformações"
      subtitle="Arquivos Parquet versionados por transação (SNAPSHOT ou APPEND), consultas DuckDB em modo leitura, transformações incrementais com linhagem por coluna e vínculo dos dados com a ontologia.">
      <div className="tabs" role="tablist">
        {TABS.map(([k, v]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={`tab ${tab === k ? "active" : ""}`}
            onClick={() => setParams({ aba: k })}>{v}</button>
        ))}
      </div>
      <ErrorBox error={error} />
      {!datasets ? <Loading /> : (
        <>
          {tab === "datasets" && <Datasets datasets={datasets} reload={load} />}
          {tab === "consulta" && <Query datasets={datasets} />}
          {tab === "transformacoes" && <Transforms datasets={datasets} reload={load} />}
          {tab === "linhagem" && <Lineage datasets={datasets} />}
          {tab === "objetos" && <Bindings datasets={datasets} />}
        </>
      )}
    </Page>
  );
}

// --------------------------------------------------------------------------- datasets
function Datasets({ datasets, reload }: { datasets: Dataset[]; reload: () => void }) {
  const canAnalyze = useCanAnalyze();
  const isAdmin = useIsAdmin();
  const [selected, setSelected] = useState<string>(datasets[0]?.name ?? "");
  const [detail, setDetail] = useState<Dataset & { history: Transaction[] }>();
  const [preview, setPreview] = useState<Table>();
  const [at, setAt] = useState<number>();
  const [error, setError] = useState<string>();
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [file, setFile] = useState<File>();
  const [kind, setKind] = useState<"APPEND" | "SNAPSHOT">("APPEND");
  const [delimiter, setDelimiter] = useState("");
  const [encoding, setEncoding] = useState("utf-8");
  const [layout, setLayout] = useState("");
  const [busy, setBusy] = useState(false);
  const [info, setInfo] = useState<string>();

  const open = useCallback(async (n: string, tx?: number) => {
    if (!n) return;
    setError(undefined);
    try {
      const [d, p] = await Promise.all([lake.dataset(n), lake.preview(n, tx)]);
      setDetail(d); setPreview(p);
    } catch (e) { setError(errorText(e)); }
  }, []);
  useEffect(() => { void open(selected, at); }, [selected, at, open]);

  const create = async () => {
    setError(undefined);
    try { await lake.create({ name, description: desc }); setSelected(name); setName(""); setDesc(""); reload(); } catch (e) { setError(errorText(e)); }
  };
  const send = async () => {
    if (!file || !selected) return;
    setBusy(true); setError(undefined); setInfo(undefined);
    try {
      const tx = await lake.upload(selected, {
        filename: file.name, content_base64: await toBase64(file), kind, delimiter: delimiter || undefined, encoding,
        layout: layout || undefined,
      });
      setInfo(`Transação #${tx.id}: ${tx.rows.toLocaleString("pt-BR")} linhas, situação ${tx.status}.`);
      setAt(undefined); reload(); void open(selected);
    } catch (e) { setError(errorText(e)); } finally { setBusy(false); }
  };
  const erase = async () => {
    const where = prompt("Condição SQL das linhas a apagar (ex.: cpf_mascarado = '***.123.456-**'):");
    if (!where) return;
    const reason = prompt("Motivo (mínimo de 20 caracteres, fica registrado):");
    if (!reason) return;
    try { await lake.erase(selected, where, reason); void open(selected); } catch (e) { setError(errorText(e)); }
  };

  return (
    <div className="grid g-main">
      <div className="grid">
        <Card title="Datasets">
          <div className="table-wrap">
            <table>
              <thead><tr><th>Nome</th><th>Transações</th><th>Linhas na última</th><th>Marcações</th></tr></thead>
              <tbody>
                {datasets.map((d) => (
                  <tr key={d.name} onClick={() => { setSelected(d.name); setAt(undefined); }} style={{ cursor: "pointer", fontWeight: d.name === selected ? 600 : 400 }}>
                    <td>{d.name}</td><td>{d.transactions}</td><td>{d.rows_last_tx.toLocaleString("pt-BR")}</td>
                    <td>{d.markings.map((m) => <Badge key={m}>{m}</Badge>)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!datasets.length && <p className="muted">Nenhum dataset. Crie um e envie um arquivo, ou conecte uma fonte.</p>}
        </Card>
        {detail && (
          <Card title={<>{detail.name} <span className="muted small">· chave {detail.primary_key ?? "nenhuma"}</span></>}
            extra={<div className="row gap-sm">
              <select value={at ?? ""} onChange={(e) => setAt(e.target.value ? Number(e.target.value) : undefined)} aria-label="Ver dados na transação">
                <option value="">Versão atual</option>
                {detail.history.filter((t) => t.status === "committed").map((t) => (
                  <option key={t.id} value={t.id}>Como estava na transação #{t.id} ({fmtDateTime(t.created_at)})</option>
                ))}
              </select>
              {isAdmin && <button className="btn btn-sm btn-danger" onClick={erase} title="Apagar linhas por motivo legal (LGPD)">Apagar linhas</button>}
            </div>}>
            {detail.description && <p className="muted">{detail.description}</p>}
            <p className="small muted">Esquema: {detail.schema.map((c) => `${c.name} (${c.type})`).join(", ") || "vazio"}</p>
            {preview && <DataTable columns={preview.columns} rows={rows(preview)} maxHeight={360} />}
          </Card>
        )}
      </div>
      <div className="grid">
        {canAnalyze && (
          <Card title="Novo dataset">
            <div className="grid" style={{ gap: 8 }}>
              <label>Nome (minúsculas e _)<input value={name} onChange={(e) => setName(e.target.value)} placeholder="contratos_municipais" /></label>
              <label>Descrição<input value={desc} onChange={(e) => setDesc(e.target.value)} /></label>
              <button className="btn" onClick={create} disabled={!/^[a-z][a-z0-9_]{1,79}$/.test(name)}>Criar</button>
            </div>
          </Card>
        )}
        {canAnalyze && selected && (
          <Card title={`Enviar arquivo para ${selected}`}>
            <div className="grid" style={{ gap: 8 }}>
              <input type="file" accept=".csv,.txt,.json,.ndjson,.parquet" onChange={(e) => setFile(e.target.files?.[0])} aria-label="Arquivo" />
              <label>Transação
                <select value={kind} onChange={(e) => setKind(e.target.value as "APPEND" | "SNAPSHOT")}>
                  <option value="APPEND">APPEND: acrescenta (ou atualiza pela chave)</option>
                  <option value="SNAPSHOT">SNAPSHOT: substitui tudo</option>
                </select>
              </label>
              <div className="row gap">
                <label style={{ flex: 1 }}>Separador<input value={delimiter} maxLength={1} onChange={(e) => setDelimiter(e.target.value)} placeholder="auto" /></label>
                <label style={{ flex: 1 }}>Codificação
                  <select value={encoding} onChange={(e) => setEncoding(e.target.value)}><option>utf-8</option><option>latin-1</option></select>
                </label>
              </div>
              <label>Leiaute especial
                <select value={layout} onChange={(e) => setLayout(e.target.value)}>
                  <option value="">Nenhum (arquivo com cabeçalho)</option>
                  <option value="receita_empresas">Receita Federal · Empresas</option>
                  <option value="receita_estabelecimentos">Receita Federal · Estabelecimentos (sem contatos)</option>
                  <option value="receita_socios">Receita Federal · Sócios (CPF mascarado)</option>
                </select>
              </label>
              <button className="btn btn-primary" onClick={send} disabled={!file || busy}><Upload size={15} /> {busy ? "Enviando…" : "Enviar"}</button>
              {info && <span className="small">{info}</span>}
            </div>
          </Card>
        )}
        {detail && (
          <Card title="Histórico de transações">
            {detail.history.slice(0, 20).map((t) => (
              <div key={t.id} className="small" style={{ borderBottom: "1px solid var(--border)", padding: "4px 0" }}>
                <strong>#{t.id}</strong> {t.kind} · {t.rows.toLocaleString("pt-BR")} linhas · {t.status}
                <div className="muted">{fmtDateTime(t.created_at)} · {t.created_by} · {Object.values(t.origin ?? {}).map(String).join(" · ")}</div>
                {t.checks?.filter((c) => !c.ok).map((c, i) => <div key={i} style={{ color: "var(--danger)" }}>{c.name}: {c.detail}</div>)}
                {t.message && <div className="muted">{t.message}</div>}
              </div>
            ))}
          </Card>
        )}
        <ErrorBox error={error} />
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------- consulta
function Query({ datasets }: { datasets: Dataset[] }) {
  const [sql, setSql] = useState(datasets[0] ? `SELECT * FROM ${datasets[0].name} LIMIT 100` : "SELECT 1 AS exemplo");
  const [result, setResult] = useState<Table>();
  const [error, setError] = useState<string>();
  const run = async () => {
    setError(undefined);
    try { setResult(await lake.query(sql)); } catch (e) { setError(errorText(e)); }
  };
  return (
    <Card title="Consulta SQL (somente leitura)">
      <p className="muted small">DuckDB em área isolada: sem acesso a arquivos ou rede, só aos datasets que você pode ler. Até 1.000 linhas.</p>
      <textarea className="mono" rows={6} value={sql} onChange={(e) => setSql(e.target.value)} aria-label="Consulta SQL"
        onKeyDown={(e) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") void run(); }} />
      <div className="row gap" style={{ margin: "8px 0" }}>
        <button className="btn btn-primary" onClick={run}><Play size={15} /> Executar (Ctrl+Enter)</button>
        <span className="muted small">Tabelas: {datasets.map((d) => d.name).join(", ")}</span>
      </div>
      <ErrorBox error={error} />
      {result && <DataTable columns={result.columns} rows={result.rows} maxHeight={480} />}
    </Card>
  );
}

// --------------------------------------------------------------------------- transformações
function Transforms({ datasets, reload }: { datasets: Dataset[]; reload: () => void }) {
  const canAnalyze = useCanAnalyze();
  const [items, setItems] = useState<Transform[]>();
  const [error, setError] = useState<string>();
  const [info, setInfo] = useState<string>();
  const [form, setForm] = useState({ name: "", sql: "", inputs: [] as string[], output: "", mode: "snapshot", description: "" });
  const load = useCallback(() => lake.transforms().then(setItems).catch((e) => setError(errorText(e))), []);
  useEffect(() => { load(); }, [load]);
  const save = async () => {
    setError(undefined);
    try { await lake.saveTransform(form); setInfo(`Transformação ${form.name} salva.`); load(); } catch (e) { setError(errorText(e)); }
  };
  const run = async (name: string) => {
    setError(undefined);
    try { const tx = await lake.runTransform(name); setInfo(`${name}: transação #${tx.id}, ${tx.rows} linhas.`); load(); reload(); } catch (e) { setError(errorText(e)); }
  };
  return (
    <div className="grid g-main">
      <Card title="Transformações">
        {!items ? <Loading /> : items.map((t) => (
          <div key={t.name} style={{ borderBottom: "1px solid var(--border)", padding: "8px 0" }}>
            <div className="row gap" style={{ justifyContent: "space-between" }}>
              <strong>{t.name} <span className="muted small">· {t.mode === "incremental" ? "incremental" : "recalcula tudo"}</span></strong>
              {canAnalyze && <button className="btn btn-sm" onClick={() => run(t.name)}><Play size={14} /> Executar</button>}
            </div>
            <div className="small muted">{t.inputs.join(", ")} → {t.output} · {t.description}</div>
            <pre className="small" style={{ whiteSpace: "pre-wrap", margin: "4px 0" }}>{t.sql}</pre>
            {Object.keys(t.last_inputs ?? {}).length > 0 && (
              <div className="small muted">Última execução leu até: {Object.entries(t.last_inputs).map(([k, v]) => `${k} #${v}`).join(", ")}</div>
            )}
          </div>
        ))}
        {items && !items.length && <p className="muted">Nenhuma transformação.</p>}
        {info && <p className="small">{info}</p>}
        <ErrorBox error={error} />
      </Card>
      {canAnalyze && (
        <Card title="Nova transformação">
          <div className="grid" style={{ gap: 8 }}>
            <label>Nome<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
            <label>Entradas
              <select multiple value={form.inputs} size={Math.min(6, Math.max(2, datasets.length))}
                onChange={(e) => setForm({ ...form, inputs: [...e.target.selectedOptions].map((o) => o.value) })}>
                {datasets.map((d) => <option key={d.name}>{d.name}</option>)}
              </select>
            </label>
            <label>Saída (dataset novo ou existente)<input value={form.output} onChange={(e) => setForm({ ...form, output: e.target.value })} /></label>
            <label>Modo
              <select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value })}>
                <option value="snapshot">Recalcula tudo (SNAPSHOT)</option>
                <option value="incremental">Incremental: lê só as transações novas das entradas</option>
              </select>
            </label>
            <label>SQL<textarea className="mono" rows={6} value={form.sql} onChange={(e) => setForm({ ...form, sql: e.target.value })}
              placeholder="SELECT cnpj, SUM(valor) AS total FROM contratos GROUP BY cnpj" /></label>
            <label>Descrição<input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></label>
            <button className="btn btn-primary" onClick={save} disabled={!form.name || !form.sql || !form.inputs.length || !form.output}>Salvar</button>
            <p className="muted small">A linhagem por coluna é extraída do SQL ao salvar.</p>
          </div>
        </Card>
      )}
    </div>
  );
}

// --------------------------------------------------------------------------- linhagem
const NODE_LABEL: Record<string, string> = { dataset: "Dataset", transform: "Transformação", fonte: "Fonte", objeto: "Tipo de objeto" };

function Lineage({ datasets }: { datasets: Dataset[] }) {
  const [graph, setGraph] = useState<LineageGraph>();
  const [ds, setDs] = useState(datasets[0]?.name ?? "");
  const [col, setCol] = useState("");
  const [cols, setCols] = useState<Awaited<ReturnType<typeof lake.column>>>();
  const [error, setError] = useState<string>();
  useEffect(() => { lake.lineage().then(setGraph).catch((e) => setError(errorText(e))); }, []);
  const schema = datasets.find((d) => d.name === ds)?.schema ?? [];
  const inbound = (id: string) => graph?.edges.filter((e) => e.target === id).map((e) => e.source) ?? [];
  const label = (id: string) => graph?.nodes.find((n) => n.id === id)?.label ?? id;
  const trace = async () => {
    setError(undefined);
    try { setCols(await lake.column(ds, col)); } catch (e) { setError(errorText(e)); }
  };
  return (
    <div className="grid g2">
      <Card title="Fluxo dos dados">
        {!graph ? <Loading /> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Nó</th><th>Tipo</th><th>Vem de</th></tr></thead>
              <tbody>
                {graph.nodes.map((n) => (
                  <tr key={n.id}>
                    <td>{n.label}</td><td>{NODE_LABEL[n.kind] ?? n.kind}</td>
                    <td className="small">{inbound(n.id).map(label).join(", ") || <span className="muted">origem</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <Card title="Linhagem de uma coluna">
        <div className="row gap" style={{ alignItems: "flex-end" }}>
          <label style={{ flex: 1 }}>Dataset
            <select value={ds} onChange={(e) => { setDs(e.target.value); setCol(""); setCols(undefined); }}>
              {datasets.map((d) => <option key={d.name}>{d.name}</option>)}
            </select>
          </label>
          <label style={{ flex: 1 }}>Coluna
            <select value={col} onChange={(e) => setCol(e.target.value)}>
              <option value="">Escolha</option>
              {schema.map((c) => <option key={c.name}>{c.name}</option>)}
            </select>
          </label>
          <button className="btn" onClick={trace} disabled={!col}>Rastrear</button>
        </div>
        <ErrorBox error={error} />
        {cols && (
          <div className="grid" style={{ gap: 6, marginTop: 10 }}>
            <strong className="small">Vem de</strong>
            {cols.upstream.map((u, i) => <span key={i} className="small">{u.dataset}.{u.column} <span className="muted">via {u.transform}</span></span>)}
            {!cols.upstream.length && <span className="muted small">Coluna de origem (enviada ou coletada).</span>}
            <strong className="small">Alimenta</strong>
            {cols.downstream.map((u, i) => <span key={i} className="small">{u.dataset}.{u.column} <span className="muted">via {u.transform}</span></span>)}
            {!cols.downstream.length && <span className="muted small">Nenhuma transformação usa esta coluna.</span>}
          </div>
        )}
      </Card>
    </div>
  );
}

// --------------------------------------------------------------------------- vínculos com a ontologia
function Bindings({ datasets }: { datasets: Dataset[] }) {
  const canAnalyze = useCanAnalyze();
  const [data, setData] = useState<{ objetos: ObjectBinding[]; vinculos: Record<string, unknown>[] }>();
  const [types, setTypes] = useState<{ key: string; label: string }[]>([]);
  const [error, setError] = useState<string>();
  const [info, setInfo] = useState<string>();
  const [f, setF] = useState({ type_key: "", dataset: datasets[0]?.name ?? "", id_prefix: "", pk_column: "", title_column: "", props: "", ids: "" });
  const load = useCallback(() => lake.bindings().then(setData).catch((e) => setError(errorText(e))), []);
  useEffect(() => { load(); investigation.types().then(setTypes).catch(() => undefined); }, [load]);
  const schema = datasets.find((d) => d.name === f.dataset)?.schema.map((c) => c.name) ?? [];
  const parseMap = (s: string) => Object.fromEntries(s.split(",").map((p) => p.split("=").map((x) => x.trim())).filter((p) => p.length === 2 && p[0] && p[1]));
  const save = async () => {
    setError(undefined);
    try {
      await lake.saveObjectBinding({
        type_key: f.type_key, dataset: f.dataset, id_prefix: f.id_prefix, pk_column: f.pk_column, title_column: f.title_column,
        property_map: parseMap(f.props), identifier_map: parseMap(f.ids),
      });
      setInfo("Vínculo salvo."); load();
    } catch (e) { setError(errorText(e)); }
  };
  const materialize = async (id: number) => {
    try { const r = await lake.materializeObjects(id); setInfo(`Materializado: ${Object.entries(r).map(([k, v]) => `${k} ${v}`).join(", ")}`); load(); } catch (e) { setError(errorText(e)); }
  };
  return (
    <div className="grid g-main">
      <Card title="Datasets que viram objetos">
        {!data ? <Loading /> : data.objetos.map((b) => (
          <div key={b.id} className="row gap" style={{ justifyContent: "space-between", borderBottom: "1px solid var(--border)", padding: "6px 0" }}>
            <span>{b.dataset} → <strong>{b.type_key}</strong> <span className="muted small">id {b.id_prefix}:{"{"}{b.pk_column}{"}"} · título {b.title_column} · última transação {b.last_tx ?? "—"}</span></span>
            {canAnalyze && <button className="btn btn-sm" onClick={() => materialize(b.id)}>Materializar</button>}
          </div>
        ))}
        {data && !data.objetos.length && <p className="muted">Nenhum vínculo. Os objetos podem vir de um dataset do lake sem código.</p>}
        {data && data.vinculos.length > 0 && <p className="small muted">{data.vinculos.length} vínculo(s) de relação configurado(s).</p>}
        {info && <p className="small">{info}</p>}
        <ErrorBox error={error} />
      </Card>
      {canAnalyze && (
        <Card title="Novo vínculo de objetos">
          <div className="grid" style={{ gap: 8 }}>
            <label>Tipo de objeto<select value={f.type_key} onChange={(e) => setF({ ...f, type_key: e.target.value })}>
              <option value="">Escolha</option>{types.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}</select></label>
            <label>Dataset<select value={f.dataset} onChange={(e) => setF({ ...f, dataset: e.target.value })}>
              {datasets.map((d) => <option key={d.name}>{d.name}</option>)}</select></label>
            <label>Prefixo do id<input value={f.id_prefix} onChange={(e) => setF({ ...f, id_prefix: e.target.value })} placeholder="empresa" /></label>
            <label>Coluna-chave<select value={f.pk_column} onChange={(e) => setF({ ...f, pk_column: e.target.value })}>
              <option value="" />{schema.map((c) => <option key={c}>{c}</option>)}</select></label>
            <label>Coluna do título<select value={f.title_column} onChange={(e) => setF({ ...f, title_column: e.target.value })}>
              <option value="" />{schema.map((c) => <option key={c}>{c}</option>)}</select></label>
            <label>Propriedades (propriedade=coluna, separadas por vírgula)<input value={f.props} onChange={(e) => setF({ ...f, props: e.target.value })} placeholder="uf=uf, capital_social=capital" /></label>
            <label>Identificadores (esquema=coluna)<input value={f.ids} onChange={(e) => setF({ ...f, ids: e.target.value })} placeholder="cnpj=cnpj" /></label>
            <button className="btn btn-primary" onClick={save} disabled={!f.type_key || !f.pk_column || !f.title_column || !f.id_prefix}>Salvar vínculo</button>
          </div>
        </Card>
      )}
    </div>
  );
}
