import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { RefreshCw, Trash2 } from "lucide-react";
import { Badge, Card, ErrorBox, Loading, Page } from "../components/ui";
import { useIsAdmin } from "../lib/hooks";
import { type Source, errorText, fmtDateTime, sources } from "../lib/platform";

const KIND_LABEL: Record<Source["kind"], string> = {
  sql: "Banco de dados (SELECT)", rest: "API REST", pasta: "Pasta monitorada", envio: "Envio pelo sistema (push)",
};

const HELP: Record<Source["kind"], string> = {
  sql: "Consulta só de leitura num banco Postgres, MySQL, SQL Server ou SQLite cadastrado pelo administrador do servidor (MIRANTE_SOURCE_SECRETS). A senha nunca passa pela tela.",
  rest: "Lê uma API JSON paginada de um sistema interno (ERP, SEI, sistemas próprios). O endereço e o token ficam no servidor; aqui só o caminho relativo.",
  pasta: "Lê CSV, JSON, NDJSON ou Parquet colocados numa subpasta do servidor. Cada arquivo é lido uma vez.",
  envio: "O sistema de origem envia registros por POST com um token próprio. Útil quando o órgão não libera consulta ao banco.",
};

export default function Sources() {
  const isAdmin = useIsAdmin();
  const [data, setData] = useState<Awaited<ReturnType<typeof sources.list>>>();
  const [error, setError] = useState<string>();
  const [info, setInfo] = useState<string>();
  const [busy, setBusy] = useState<string>();
  const [created, setCreated] = useState<Source>();
  const [kind, setKind] = useState<Source["kind"]>("sql");
  const [form, setForm] = useState({
    name: "", dataset: "", description: "", mode: "append", schedule: "", primary_key: "",
    conexao: "", consulta: "", cursor_coluna: "", caminho: "/", registros: "", paginacao: "nenhuma", parametro: "page",
    subpasta: "",
  });
  const load = useCallback(() => sources.list().then(setData).catch((e) => setError(errorText(e))), []);
  useEffect(() => { load(); }, [load]);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });

  const config = (): Record<string, unknown> => {
    if (kind === "sql") return { conexao: form.conexao, consulta: form.consulta, ...(form.cursor_coluna ? { cursor_coluna: form.cursor_coluna } : {}) };
    if (kind === "rest") return {
      conexao: form.conexao, caminho: form.caminho, ...(form.registros ? { registros: form.registros } : {}),
      paginacao: form.paginacao === "pagina" ? { tipo: "pagina", parametro: form.parametro } : { tipo: form.paginacao },
    };
    if (kind === "pasta") return { subpasta: form.subpasta };
    return {};
  };
  const create = async () => {
    setError(undefined); setCreated(undefined);
    try {
      const s = await sources.create({
        name: form.name, kind, dataset: form.dataset || form.name, description: form.description, mode: form.mode,
        schedule_minutes: form.schedule ? Number(form.schedule) : null, primary_key: form.primary_key || null, config: config(),
      });
      setCreated(s); load();
    } catch (e) { setError(errorText(e)); }
  };
  const sync = async (name: string) => {
    setBusy(name); setError(undefined); setInfo(undefined);
    try {
      const r = await sources.sync(name);
      setInfo(`${name}: ${r.transacoes.length} transação(ões), ${r.transacoes.reduce((n, t) => n + t.rows, 0).toLocaleString("pt-BR")} linhas.`);
      load();
    } catch (e) { setError(errorText(e)); load(); } finally { setBusy(undefined); }
  };
  const remove = async (name: string) => {
    if (!confirm(`Remover a fonte ${name}? O dataset e o histórico continuam no lake.`)) return;
    try { await sources.remove(name); load(); } catch (e) { setError(errorText(e)); }
  };

  return (
    <Page title="Fontes conectadas"
      subtitle="Dados do próprio órgão (bancos, APIs internas, pastas e envios) entram no lake com transação, verificação e histórico. Credenciais ficam no servidor, nunca na tela.">
      <ErrorBox error={error} />
      {info && <p className="small">{info}</p>}
      <div className="grid g-main">
        <Card title="Fontes">
          {!data ? <Loading /> : data.fontes.length ? (
            <div className="table-wrap">
              <table>
                <thead><tr><th>Fonte</th><th>Tipo</th><th>Dataset</th><th>Última leitura</th><th /></tr></thead>
                <tbody>
                  {data.fontes.map((s) => (
                    <tr key={s.name}>
                      <td><strong>{s.name}</strong><div className="muted small">{s.description}</div></td>
                      <td>{KIND_LABEL[s.kind]}{s.schedule_minutes ? <div className="muted small">a cada {s.schedule_minutes} min</div> : null}</td>
                      <td><Link to={`/nucleo/lake?aba=datasets`}>{s.dataset}</Link> <span className="muted small">{s.mode}</span></td>
                      <td>
                        {s.last_status ? <Badge color={s.last_status === "sucesso" ? "#239260" : "#aa342b"}>{s.last_status}</Badge> : <span className="muted">nunca</span>}
                        <div className="muted small">{fmtDateTime(s.last_sync_at)}</div>
                        {s.last_message && <div className="muted small" style={{ whiteSpace: "normal" }}>{s.last_message}</div>}
                        {s.files_processed > 0 && <div className="muted small">{s.files_processed} arquivo(s) lido(s)</div>}
                      </td>
                      <td>
                        <div className="row gap-sm">
                          {s.kind !== "envio" && <button className="btn btn-sm" onClick={() => sync(s.name)} disabled={busy === s.name}>
                            <RefreshCw size={14} /> {busy === s.name ? "Lendo…" : "Ler agora"}</button>}
                          {isAdmin && <button className="btn btn-sm" onClick={() => remove(s.name)} title="Remover fonte"><Trash2 size={14} /></button>}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="muted">Nenhuma fonte conectada.</p>}
          {data && (
            <p className="muted small">
              Conexões cadastradas no servidor: {data.conexoes.length ? data.conexoes.map((c) => `${c.name} (${c.driver})`).join(", ") : "nenhuma"}.
            </p>
          )}
        </Card>
        {isAdmin ? (
          <Card title="Nova fonte">
            <div className="grid" style={{ gap: 8 }}>
              <label>Tipo
                <select value={kind} onChange={(e) => setKind(e.target.value as Source["kind"])}>
                  {Object.entries(KIND_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </label>
              <p className="muted small" style={{ margin: 0 }}>{HELP[kind]}</p>
              <label>Nome<input value={form.name} onChange={set("name")} placeholder="sei_processos" /></label>
              <label>Dataset de destino<input value={form.dataset} onChange={set("dataset")} placeholder={form.name || "igual ao nome"} /></label>
              {(kind === "sql" || kind === "rest") && (
                <label>Conexão
                  <select value={form.conexao} onChange={set("conexao")}>
                    <option value="">Escolha</option>
                    {data?.conexoes.filter((c) => c.kind === kind).map((c) => <option key={c.name} value={c.name}>{c.name} ({c.driver})</option>)}
                  </select>
                </label>
              )}
              {kind === "sql" && <>
                <label>Consulta<textarea className="mono" rows={4} value={form.consulta} onChange={set("consulta")}
                  placeholder="SELECT id, numero, assunto, atualizado_em FROM processos WHERE atualizado_em > COALESCE(:cursor, '1900-01-01')" /></label>
                <label>Coluna de cursor (leitura incremental)<input value={form.cursor_coluna} onChange={set("cursor_coluna")} placeholder="atualizado_em" /></label>
              </>}
              {kind === "rest" && <>
                <label>Caminho<input value={form.caminho} onChange={set("caminho")} placeholder="/api/v1/contratos" /></label>
                <label>Onde estão os registros no JSON<input value={form.registros} onChange={set("registros")} placeholder="data.items (vazio se a resposta já é a lista)" /></label>
                <div className="row gap">
                  <label style={{ flex: 1 }}>Paginação
                    <select value={form.paginacao} onChange={set("paginacao")}>
                      <option value="nenhuma">Nenhuma</option><option value="pagina">Número da página</option><option value="proximo">Link "próximo"</option>
                    </select>
                  </label>
                  {form.paginacao === "pagina" && <label style={{ flex: 1 }}>Parâmetro<input value={form.parametro} onChange={set("parametro")} /></label>}
                </div>
              </>}
              {kind === "pasta" && <label>Subpasta<input value={form.subpasta} onChange={set("subpasta")} placeholder="exportacoes_erp" /></label>}
              <div className="row wrap gap">
                <label style={{ flex: "1 1 120px" }}>Modo
                  <select value={form.mode} onChange={set("mode")}><option value="append">Acrescentar</option><option value="snapshot">Substituir</option></select>
                </label>
                <label style={{ flex: "1 1 110px" }}>Chave primária<input value={form.primary_key} onChange={set("primary_key")} placeholder="opcional" /></label>
                {kind !== "envio" && <label style={{ flex: "1 1 90px" }}>Intervalo (min)<input type="number" min={5} value={form.schedule} onChange={set("schedule")} placeholder="manual" /></label>}
              </div>
              <label>Descrição<input value={form.description} onChange={set("description")} /></label>
              <button className="btn btn-primary" onClick={create} disabled={!/^[a-z][a-z0-9_]{1,79}$/.test(form.name)}>Conectar</button>
              {created?.token && (
                <div className="flag small">
                  <strong>Token de envio (aparece só agora):</strong> <code style={{ wordBreak: "break-all" }}>{created.token}</code>
                  <pre style={{ whiteSpace: "pre-wrap", margin: "6px 0 0" }}>{`curl -X POST ${location.origin}${created.push_url} \\
  -H "X-Mirante-Fonte-Token: ${created.token}" \\
  -H "Content-Type: application/json" \\
  -d '[{"id": 1, "valor": 10}]'`}</pre>
                </div>
              )}
            </div>
          </Card>
        ) : <Card title="Nova fonte"><p className="muted">Somente administradores conectam fontes.</p></Card>}
      </div>
    </Page>
  );
}
