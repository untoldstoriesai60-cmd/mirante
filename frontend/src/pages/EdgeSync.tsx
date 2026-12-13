import { useState } from "react";
import { Download, KeyRound, RefreshCw, Upload, Wifi, WifiOff } from "lucide-react";
import { Badge, Card, Empty, ErrorBox, Loading, Page, Stat } from "../components/ui";
import { type Conflict, type EdgeState, edge, fmtBytes, fmtValue } from "../lib/edge";
import { useAsync, useCanAnalyze, useIsAdmin } from "../lib/hooks";
import { errorText, fmtDateTime } from "../lib/platform";

export default function EdgeSync() {
  const st = useAsync(() => edge.state(), [], 10000);
  const isAdmin = useIsAdmin();
  const s = st.data;
  return (
    <Page title="Borda e sincronização"
      subtitle="Instalações que operam sem internet e sincronizam com a central quando o enlace volta. Cada nó recebe só o que sua habilitação e seu escopo permitem; conflitos ficam registrados para decisão humana; pacotes assinados levam dados e atualizações por mídia física.">
      <ErrorBox error={st.error} />
      {!s ? <Loading /> : (
        <div className="grid">
          <Status s={s} reload={st.reload} />
          {isAdmin && <Configure s={s} reload={st.reload} />}
          {s.papel === "central" && s.ativo && <Nodes s={s} reload={st.reload} />}
          <Conflicts reload={st.reload} />
          <div className="grid g2">
            <Packages s={s} />
            <Keys />
          </div>
          <Changes />
        </div>
      )}
    </Page>
  );
}

function Status({ s, reload }: { s: EdgeState; reload: () => void }) {
  const canAnalyze = useCanAnalyze();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true); setError(undefined);
    try { await fn(); } catch (e) { setError(errorText(e)); } finally { setBusy(false); reload(); }
  };
  const r = s.ultimo_resultado;
  return (
    <>
      <div className="grid g4">
        <Stat label="Papel desta instalação" value={!s.ativo ? "isolada" : s.papel === "central" ? "central" : "borda"}
          hint={s.ativo ? `${s.no_nome || s.no_id} (${s.no_id})` : "sincronização desligada"} />
        <Stat label="Enlace" value={s.conexao ? "conectado" : "sem conexão"} accent={s.conexao ? undefined : "#bd6800"}
          hint={s.banda_baixa ? "banda baixa: só metadados primeiro" : "banda normal"} />
        <Stat label="Mudanças na fila" value={s.pendentes} hint={s.papel === "borda" ? "esperando para subir" : `${s.mudancas} no registro`} />
        <Stat label="Conflitos abertos" value={s.conflitos_abertos} accent={s.conflitos_abertos ? "#aa342b" : undefined} />
      </div>
      {s.ativo && s.papel === "borda" && (
        <Card title="Sincronização">
          <div className="row gap wrap">
            <button className="btn btn-primary" disabled={busy || !canAnalyze || !s.conexao} onClick={() => run(() => edge.sync())}>
              <RefreshCw size={15} /> Sincronizar agora
            </button>
            <button className="btn" disabled={busy || !canAnalyze} onClick={() => run(() => edge.link(!s.conexao))}>
              {s.conexao ? <><WifiOff size={15} /> Marcar sem conexão</> : <><Wifi size={15} /> Marcar conectado</>}
            </button>
            <label className="row gap-sm" style={{ flexDirection: "row", alignItems: "center" }}>
              <input type="checkbox" checked={s.banda_baixa} disabled={busy || !canAnalyze}
                onChange={(e) => run(() => edge.link(s.conexao, e.target.checked))} /> Banda baixa
            </label>
          </div>
          <p className="small muted">
            Central: {s.central_url || "não configurada"} · última sincronização {fmtDateTime(s.ultima_sincronizacao)}
            {r ? ` · ${r.modo}: ${r.enviados} enviadas, ${r.recebidos} recebidas, ${r.aplicados} aplicadas, ${r.conflitos} conflito(s)` +
              (r.retidos_pela_central ? `, ${r.retidos_pela_central} retidas pela central` : "") +
              (r.recusados_pela_central ? `, ${r.recusados_pela_central} recusadas pela central (fora do escopo desta borda)` : "") +
              (r.bytes_recebidos ? ` · ${fmtBytes(r.bytes_recebidos)} (${fmtBytes(r.bytes_recebidos_comprimidos)} comprimidos)` : "") : ""}
          </p>
          <ErrorBox error={error} />
        </Card>
      )}
    </>
  );
}

function Configure({ s, reload }: { s: EdgeState; reload: () => void }) {
  const [open, setOpen] = useState(!s.ativo);
  const [form, setForm] = useState({ papel: s.papel || "central", no_id: s.no_id, no_nome: s.no_nome, central_url: s.central_url, token: "", chave_central: "", ativo: true });
  const [error, setError] = useState<string>();
  const set = (k: keyof typeof form, v: string | boolean) => setForm((f) => ({ ...f, [k]: v }));
  const save = async () => {
    setError(undefined);
    try { await edge.configure(form); setOpen(false); reload(); } catch (e) { setError(errorText(e)); }
  };
  if (!open) return <div><button className="btn btn-sm" onClick={() => setOpen(true)}>Alterar configuração do nó</button></div>;
  return (
    <Card title="Configuração do nó">
      <div className="grid g2">
        <label>Papel
          <select value={form.papel} onChange={(e) => set("papel", e.target.value)}>
            <option value="central">Central: recebe bordas</option><option value="borda">Borda: opera desconectada</option>
          </select>
        </label>
        <label>Identificador do nó<input value={form.no_id} onChange={(e) => set("no_id", e.target.value)} placeholder="ex.: posto-canoas" /></label>
        <label>Nome<input value={form.no_nome} onChange={(e) => set("no_nome", e.target.value)} /></label>
        {form.papel === "borda" && <label>Endereço da central<input value={form.central_url} onChange={(e) => set("central_url", e.target.value)} placeholder="https://central.exemplo.gov.br" /></label>}
        {form.papel === "borda" && <label>Token da borda<input type="password" value={form.token} onChange={(e) => set("token", e.target.value)} placeholder={s.tem_token ? "mantém o atual se vazio" : ""} /></label>}
      </div>
      {form.papel === "borda" && (
        <label style={{ marginTop: 10 }}>Chave pública da central (para aceitar pacotes dela)
          <textarea className="mono" rows={4} value={form.chave_central} onChange={(e) => set("chave_central", e.target.value)} />
        </label>
      )}
      <ErrorBox error={error} />
      <div className="row gap" style={{ marginTop: 10 }}>
        <button className="btn btn-primary" onClick={save}>Salvar</button>
        {s.ativo && <button className="btn" onClick={() => setOpen(false)}>Cancelar</button>}
        {s.ativo && <button className="btn btn-ghost" onClick={async () => { await edge.configure({ ...form, ativo: false }); reload(); }}>Desligar sincronização</button>}
      </div>
    </Card>
  );
}

function Nodes({ s, reload }: { s: EdgeState; reload: () => void }) {
  const isAdmin = useIsAdmin();
  const [form, setForm] = useState({ id: "", nome: "", habilitacoes: "", tipos: "", caixa: "", chave_publica: "" });
  const [issued, setIssued] = useState<{ id: string; token: string; chave_central: string }>();
  const [error, setError] = useState<string>();
  const set = (k: keyof typeof form, v: string) => setForm((f) => ({ ...f, [k]: v }));
  const register = async () => {
    setError(undefined);
    try {
      const escopo: Record<string, unknown> = {};
      const tipos = form.tipos.split(",").map((t) => t.trim()).filter(Boolean);
      if (tipos.length) escopo.tipos = tipos;
      if (form.caixa.trim()) {
        const box = form.caixa.split(",").map((n) => Number(n.trim()));
        if (box.length !== 4 || box.some((n) => Number.isNaN(n))) throw new Error("A caixa precisa de 4 números: oeste, sul, leste, norte.");
        escopo.caixa = box;
      }
      const r = await edge.register({ id: form.id, nome: form.nome, habilitacoes: form.habilitacoes.split(",").map((h) => h.trim()).filter(Boolean), escopo, chave_publica: form.chave_publica });
      setIssued({ id: r.id, token: r.token, chave_central: r.chave_central });
      setForm({ id: "", nome: "", habilitacoes: "", tipos: "", caixa: "", chave_publica: "" });
      reload();
    } catch (e) { setError(errorText(e)); }
  };
  return (
    <Card title="Bordas registradas">
      {!s.bordas?.length ? <Empty>Nenhuma borda registrada.</Empty> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Nó</th><th>Habilitações</th><th>Escopo</th><th>Visto por último</th><th>Recebido até</th><th></th></tr></thead>
            <tbody>
              {s.bordas.map((n) => (
                <tr key={n.id}>
                  <td><strong>{n.nome || n.id}</strong> <span className="muted small">{n.id}</span>{n.revogado && <> <Badge color="#aa342b">revogada</Badge></>}</td>
                  <td>{n.habilitacoes.join(", ") || "—"}</td>
                  <td className="small mono">{fmtValue(n.escopo)}</td>
                  <td>{fmtDateTime(n.visto_em)}</td>
                  <td>{n.recebido_ate}</td>
                  <td>{isAdmin && !n.revogado && <button className="btn btn-sm" onClick={async () => { if (confirm(`Revogar a borda ${n.id}? Ela não poderá mais sincronizar.`)) { await edge.revokeNode(n.id); reload(); } }}>Revogar</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {isAdmin && (
        <details style={{ marginTop: 12 }}>
          <summary>Registrar nova borda</summary>
          <div className="grid g3" style={{ marginTop: 10 }}>
            <label>Identificador<input value={form.id} onChange={(e) => set("id", e.target.value)} placeholder="posto-canoas" /></label>
            <label>Nome<input value={form.nome} onChange={(e) => set("nome", e.target.value)} /></label>
            <label>Habilitações (separadas por vírgula)<input value={form.habilitacoes} onChange={(e) => set("habilitacoes", e.target.value)} placeholder="RESERVADO, DEFESA" /></label>
            <label>Tipos de objeto (vazio = todos)<input value={form.tipos} onChange={(e) => set("tipos", e.target.value)} placeholder="abrigo, trecho_viario" /></label>
            <label>Área: oeste, sul, leste, norte<input value={form.caixa} onChange={(e) => set("caixa", e.target.value)} placeholder="-51.30, -30.02, -51.05, -29.82" /></label>
          </div>
          <label style={{ marginTop: 10 }}>Chave pública da borda (opcional; permite aceitar pacotes dela)
            <textarea className="mono" rows={3} value={form.chave_publica} onChange={(e) => set("chave_publica", e.target.value)} />
          </label>
          <ErrorBox error={error} />
          <button className="btn btn-primary" style={{ marginTop: 10 }} onClick={register}>Registrar</button>
        </details>
      )}
      {issued && (
        <div className="flag" style={{ marginTop: 12 }}>
          <strong>Token da borda {issued.id}: guarde agora, ele não é mostrado de novo.</strong>
          <div className="mono small" style={{ overflowWrap: "anywhere" }}>{issued.token}</div>
          <div className="small muted" style={{ marginTop: 6 }}>Na borda, informe também a chave pública desta central:</div>
          <pre className="mono small" style={{ whiteSpace: "pre-wrap" }}>{issued.chave_central}</pre>
        </div>
      )}
    </Card>
  );
}

function Conflicts({ reload }: { reload: () => void }) {
  const canAnalyze = useCanAnalyze();
  const [status, setStatus] = useState("aberto");
  const list = useAsync(() => edge.conflicts(status), [status], 15000);
  const [error, setError] = useState<string>();
  const decide = async (c: Conflict, d: "manter" | "trocar" | "somar") => {
    setError(undefined);
    try { await edge.resolve(c.id, d); list.reload(); reload(); } catch (e) { setError(errorText(e)); }
  };
  return (
    <Card title="Conflitos de sincronização" extra={
      <select value={status} onChange={(e) => setStatus(e.target.value)} style={{ width: "auto" }} aria-label="Filtrar conflitos">
        <option value="aberto">Abertos</option><option value="">Todos</option>
      </select>
    }>
      <p className="muted small">
        Quando o mesmo campo muda nos dois lados enquanto estavam separados, vale a mudança mais recente, e o conflito fica aqui.
        Manter confirma o vencedor; trocar grava o outro valor; somar aplica as duas mudanças a um número (por exemplo, duas
        chegadas de famílias ao mesmo abrigo).
      </p>
      <ErrorBox error={error ?? list.error} />
      {!list.data ? <Loading /> : list.data.length === 0 ? <Empty>Nenhum conflito {status ? "aberto" : ""}.</Empty> : list.data.map((c) => {
        const numeric = c.tem_anterior && [c.valor_local, c.valor_remoto, c.valor_anterior].every((v) => typeof v === "number");
        return (
          <div key={c.id} className={`flag ${c.status === "aberto" ? "alta" : "baixa"}`} style={{ marginBottom: 8 }}>
            <div className="row gap wrap" style={{ justifyContent: "space-between" }}>
              <strong>{c.objeto} · {c.campo}</strong><Badge>{c.status}</Badge>
            </div>
            <div className="small">
              Aqui: <strong>{fmtValue(c.valor_local)}</strong> · vindo de {c.origem_remota}: <strong>{fmtValue(c.valor_remoto)}</strong>
              {c.tem_anterior && <> · antes da separação: {fmtValue(c.valor_anterior)}</>}
              {" · "}ficou o valor {c.vencedor === "local" ? "daqui" : `de ${c.origem_remota}`}
            </div>
            <div className="small muted">{fmtDateTime(c.em)}{c.resolvido_por ? ` · decidido por ${c.resolvido_por} em ${fmtDateTime(c.resolvido_em)}` : ""}</div>
            {c.status === "aberto" && canAnalyze && (
              <div className="row gap wrap" style={{ marginTop: 6 }}>
                <button className="btn btn-sm" onClick={() => decide(c, "manter")}>Manter</button>
                <button className="btn btn-sm" onClick={() => decide(c, "trocar")}>Trocar pelo outro valor</button>
                {numeric && <button className="btn btn-sm btn-primary" onClick={() => decide(c, "somar")}>
                  Somar as duas mudanças ({Number(c.valor_local) + Number(c.valor_remoto) - Number(c.valor_anterior)})
                </button>}
              </div>
            )}
          </div>
        );
      })}
    </Card>
  );
}

function Packages({ s }: { s: EdgeState }) {
  const isAdmin = useIsAdmin();
  const canAnalyze = useCanAnalyze();
  const list = useAsync(() => edge.packages(), []);
  const [node, setNode] = useState("");
  const [version, setVersion] = useState("");
  const [notes, setNotes] = useState("");
  const [msg, setMsg] = useState<string>();
  const [error, setError] = useState<string>();
  const run = async (fn: () => Promise<unknown>, ok: (r: unknown) => string) => {
    setError(undefined); setMsg(undefined);
    try { setMsg(ok(await fn())); } catch (e) { setError(errorText(e)); } finally { list.reload(); }
  };
  const pick = (accept: string, fn: (f: File) => void) => {
    const input = document.createElement("input");
    input.type = "file"; input.accept = accept;
    input.onchange = () => input.files?.[0] && fn(input.files[0]);
    input.click();
  };
  return (
    <Card title="Pacotes assinados">
      <p className="muted small">
        Para levar dados ou atualizações sem rede. Cada pacote é assinado com a chave Ed25519 desta instalação; quem importa
        confere a assinatura, a origem, o destino e se o pacote já foi aplicado.
      </p>
      {canAnalyze && (
        <div className="row gap wrap">
          {s.papel === "central" && !!s.bordas?.length && (
            <select value={node} onChange={(e) => setNode(e.target.value)} style={{ width: "auto" }} aria-label="Borda de destino">
              <option value="">Destino…</option>
              {s.bordas.filter((b) => !b.revogado).map((b) => <option key={b.id} value={b.id}>{b.nome || b.id}</option>)}
            </select>
          )}
          <button className="btn" disabled={s.papel === "central" && !node} onClick={() => run(() => edge.exportData(node || undefined), (n) => `Pacote salvo: ${n}`)}>
            <Download size={15} /> Gerar pacote de dados
          </button>
          {isAdmin && <button className="btn" onClick={() => pick(".mirpkg,application/zip", (f) => run(() => edge.importPackage(f), (r) => `Importado: ${fmtValue((r as Record<string, unknown>).status)}`))}>
            <Upload size={15} /> Importar pacote
          </button>}
        </div>
      )}
      {isAdmin && (
        <details style={{ marginTop: 10 }}>
          <summary>Gerar pacote de atualização</summary>
          <div className="grid g2" style={{ marginTop: 8 }}>
            <label>Versão<input value={version} onChange={(e) => setVersion(e.target.value)} placeholder="0.2.0" /></label>
            <label>Notas<input value={notes} onChange={(e) => setNotes(e.target.value)} /></label>
          </div>
          <button className="btn" style={{ marginTop: 8 }} disabled={!version.trim()}
            onClick={() => pick("*", (f) => run(() => edge.buildUpdate(f, version.trim(), notes), (n) => `Pacote salvo: ${n}`))}>
            Escolher artefato e assinar
          </button>
        </details>
      )}
      {msg && <p className="small" style={{ color: "var(--ok)" }}>{msg}</p>}
      <ErrorBox error={error ?? list.error} />
      {list.data && list.data.length > 0 && (
        <div className="table-wrap" style={{ marginTop: 10, maxHeight: 320 }}>
          <table>
            <thead><tr><th>Quando</th><th>Tipo</th><th>Origem → destino</th><th>Tamanho</th><th>Status</th><th></th></tr></thead>
            <tbody>
              {list.data.map((p) => (
                <tr key={`${p.id}-${p.direcao}`} title={p.detalhe ? JSON.stringify(p.detalhe) : undefined}>
                  <td>{fmtDateTime(p.em)}</td>
                  <td>{p.tipo === "atualizacao" ? `atualização ${p.versao}` : "dados"} <span className="muted small">{p.direcao}</span></td>
                  <td>{p.origem} → {p.destino || "qualquer"}</td>
                  <td>{fmtBytes(p.bytes)}</td>
                  <td>{p.status}</td>
                  <td>{isAdmin && p.tipo === "atualizacao" && p.direcao === "importado" && ["preparado", "revertido"].includes(p.status) &&
                    <button className="btn btn-sm" onClick={() => run(() => edge.install(p.id), (r) => `Atualização: ${fmtValue((r as Record<string, unknown>).status)}`)}>Instalar</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function Keys() {
  const isAdmin = useIsAdmin();
  const keys = useAsync(() => edge.keys(), []);
  const [name, setName] = useState("");
  const [pem, setPem] = useState("");
  const [error, setError] = useState<string>();
  const add = async () => {
    setError(undefined);
    try { await edge.trust(name, pem); setName(""); setPem(""); keys.reload(); } catch (e) { setError(errorText(e)); }
  };
  return (
    <Card title={<><KeyRound size={15} /> Chaves</>}>
      <ErrorBox error={error ?? keys.error} />
      {!keys.data ? <Loading /> : (
        <>
          <div className="small">Esta instalação: <span className="mono">{keys.data.esta_instalacao.impressao}</span></div>
          <details><summary className="small">Chave pública</summary>
            <pre className="mono small" style={{ whiteSpace: "pre-wrap" }}>{keys.data.esta_instalacao.chave_publica}</pre>
          </details>
          <strong className="small" style={{ display: "block", marginTop: 10 }}>Chaves confiáveis</strong>
          {keys.data.confiaveis.length === 0 ? <p className="muted small">Nenhuma. Pacotes de outra instalação serão recusados.</p> : keys.data.confiaveis.map((k) => (
            <div key={k.impressao} className="row gap wrap small" style={{ justifyContent: "space-between", borderBottom: "1px solid var(--border)", padding: "4px 0" }}>
              <span><strong>{k.nome}</strong> <span className="mono muted">{k.impressao}</span>{k.revogada && <> <Badge color="#aa342b">revogada</Badge></>}</span>
              {isAdmin && !k.revogada && <button className="btn btn-sm" onClick={async () => { await edge.revokeKey(k.impressao); keys.reload(); }}>Revogar</button>}
            </div>
          ))}
          {isAdmin && (
            <details style={{ marginTop: 10 }}>
              <summary className="small">Confiar em outra chave</summary>
              <label style={{ marginTop: 6 }}>Nome<input value={name} onChange={(e) => setName(e.target.value)} /></label>
              <label style={{ marginTop: 6 }}>Chave pública (PEM)<textarea className="mono" rows={4} value={pem} onChange={(e) => setPem(e.target.value)} /></label>
              <button className="btn btn-sm" style={{ marginTop: 6 }} onClick={add}>Adicionar</button>
            </details>
          )}
        </>
      )}
    </Card>
  );
}

function Changes() {
  const list = useAsync(() => edge.changes(40), [], 15000);
  return (
    <Card title="Registro de mudanças replicáveis" pad={false}>
      {!list.data ? <div className="card-body"><Loading /></div> : list.data.length === 0 ? <div className="card-body"><Empty>Nenhuma mudança registrada desde que a sincronização foi ligada.</Empty></div> : (
        <div className="table-wrap" style={{ maxHeight: 360 }}>
          <table>
            <thead><tr><th>#</th><th>Origem</th><th>Relógio</th><th>Tipo</th><th>Objeto</th><th>Operação</th><th>Campos</th></tr></thead>
            <tbody>
              {list.data.map((r) => (
                <tr key={r.uid}>
                  <td>{r.seq}</td><td>{r.origin}</td><td className="mono small">{r.hlc}</td><td>{r.kind}</td>
                  <td className="small">{r.object_id}</td><td>{r.op}</td>
                  <td className="small">{Object.keys(r.fields).filter((k) => k !== "id").slice(0, 6).join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
