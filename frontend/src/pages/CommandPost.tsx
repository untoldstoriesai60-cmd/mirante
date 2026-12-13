import { useState } from "react";
import { Bot, Check, HardDriveDownload, RefreshCw, RotateCcw, Truck, Wifi, WifiOff } from "lucide-react";
import { Badge, Card, Empty, ErrorBox, Loading, Page } from "../components/ui";
import { type Conflict, type DemoObject, type DemoState, type SyncResult, fmtValue, posto } from "../lib/edge";
import { useAsync, useCanAnalyze, useIsAdmin } from "../lib/hooks";
import { errorText, fmtDateTime } from "../lib/platform";
import { ProposalCard } from "./AIGovernance";

type Side = NonNullable<DemoState["posto"]>;

/** Passo sugerido, lido do estado dos dois lados. */
function nextStep(st: DemoState): string {
  const p = st.posto;
  if (!p) return "criar";
  const props = p.propostas;
  if (p.conflitos.some((c) => c.status === "aberto")) return "resolver";
  if (!props.length) return p.no.conexao ? "cortar" : "planejar";
  if (props.some((x) => x.status === "pendente")) return "aprovar";
  const sesi = st.central.objetos.find((o) => o.id === "abrigo:canoas-sesi");
  if (p.no.pendentes > 0 && Number(sesi?.propriedades.ocupacao) === 96) return "central";
  if (p.no.pendentes > 0) return p.no.conexao ? "sincronizar" : "reconectar";
  return "pendrive";
}

export default function CommandPost() {
  const isAdmin = useIsAdmin();
  const canAnalyze = useCanAnalyze();
  const st = useAsync(() => posto.state(), []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [log, setLog] = useState<string[]>([]);

  const step = async (label: string, fn: () => Promise<string | void>) => {
    setBusy(true); setError(undefined);
    try {
      const msg = await fn();
      setLog((l) => [`${new Date().toLocaleTimeString("pt-BR")} · ${label}${msg ? `: ${msg}` : ""}`, ...l].slice(0, 12));
    } catch (e) { setError(errorText(e)); } finally { setBusy(false); st.reload(); }
  };
  const syncMsg = (r: SyncResult) =>
    `${r.enviados} mudança(s) enviada(s), ${r.recebidos} recebida(s), ${r.conflitos} conflito(s)` +
    (r.retidos_pela_central ? `, ${r.retidos_pela_central} retida(s) pela central` : "") +
    (r.recusados_pela_central ? `, ${r.recusados_pela_central} recusada(s) pela central` : "");

  const s = st.data;
  const next = s ? nextStep(s) : "";
  const btn = (key: string) => `btn ${next === key ? "btn-primary" : ""}`;

  return (
    <Page title="Posto de comando na borda"
      subtitle="Cenário simulado de uma enchente em Canoas (RS): um posto de comando opera sem internet com a parte dos dados que lhe cabe, a IA local propõe, a coordenação aprova, e tudo se reconcilia com a central quando o enlace volta ou por pendrive."
      actions={s?.existe && isAdmin ? <button className="btn btn-sm" disabled={busy} onClick={() => step("Cenário recomeçado", async () => { await posto.reset(); setLog([]); })}><RotateCcw size={14} /> Recomeçar</button> : undefined}>
      <div className="flag" style={{ marginBottom: 12 }}>
        <strong>Dados simulados.</strong> Abrigos, ocupação, trechos e o cadastro de famílias são fictícios. O posto roda como uma
        segunda instalação (outro banco) dentro deste servidor; numa operação real ele seria outro computador.
      </div>
      <ErrorBox error={error ?? st.error} />
      {!s ? <Loading /> : !s.existe ? (
        <Card title="Montar o cenário">
          <ol className="small" style={{ paddingLeft: 18, lineHeight: 1.6 }}>
            <li>Esta instalação vira a <strong>central</strong>, com 4 abrigos, 3 trechos viários e um cadastro de famílias marcado como dado pessoal.</li>
            <li>É registrada a borda <strong>posto-canoas</strong>, com habilitação DEFESA e escopo restrito a abrigos, trechos e postos dentro da área de Canoas.</li>
            <li>O posto recebe a carga inicial: os abrigos e trechos, mas <strong>não</strong> o cadastro de famílias.</li>
          </ol>
          {isAdmin ? <button className="btn btn-primary" disabled={busy} onClick={() => step("Cenário criado", async () => { await posto.create(); })}>Criar cenário</button>
            : <p className="muted">Só administradores criam o cenário.</p>}
        </Card>
      ) : (
        <>
          <Card title="Roteiro">
            <div className="row gap wrap">
              <button className={btn("cortar")} disabled={busy || !canAnalyze || !s.posto!.no.conexao}
                onClick={() => step("Enlace do posto cortado", async () => { await posto.link(false); })}><WifiOff size={15} /> 1. Cortar a conexão</button>
              <button className={btn("planejar")} disabled={busy || !canAnalyze}
                onClick={() => step("IA do posto", async () => { const r = await posto.plan(); return `${r.answer} (${r.motor})`; })}><Bot size={15} /> 2. IA local propõe</button>
              <span className={`small ${next === "aprovar" ? "" : "muted"}`} style={{ alignSelf: "center" }}>3. Aprovar abaixo</span>
              <button className={btn("central")} disabled={busy || !canAnalyze}
                onClick={() => step("Central", async () => { await posto.centralUpdate(); return "chegaram 30 famílias ao Sesi e a Av. Guilherme Schell alagou"; })}><Truck size={15} /> 4. Enquanto isso, na central</button>
              <button className={btn("reconectar")} disabled={busy || !canAnalyze || s.posto!.no.conexao}
                onClick={() => step("Enlace restabelecido", async () => { await posto.link(true); })}><Wifi size={15} /> 5. Reconectar</button>
              <button className={btn("sincronizar")} disabled={busy || !canAnalyze || !s.posto!.no.conexao}
                onClick={() => step("Sincronização", async () => syncMsg(await posto.sync()))}><RefreshCw size={15} /> 6. Sincronizar</button>
              <span className={`small ${next === "resolver" ? "" : "muted"}`} style={{ alignSelf: "center" }}>7. Resolver o conflito abaixo</span>
              <button className={btn("pendrive")} disabled={busy || !canAnalyze}
                onClick={() => step("Pendrive", async () => {
                  const r = await posto.media();
                  return `pacote assinado com ${r.registros} mudança(s) (${(r.bytes / 1024).toFixed(1)} kB) importado na central: ${fmtValue(r.importacao.status)}`;
                })}><HardDriveDownload size={15} /> 8. Levar por pendrive</button>
            </div>
            {log.length > 0 && (
              <ul className="small" style={{ margin: "10px 0 0", paddingLeft: 18 }}>
                {log.map((l, i) => <li key={i} style={i ? { color: "var(--muted)" } : undefined}>{l}</li>)}
              </ul>
            )}
          </Card>
          <div className="grid g2" style={{ marginTop: 16 }}>
            <PostSide side={s.posto!} busy={busy} step={step} syncMsg={syncMsg} />
            <CentralSide st={s} />
          </div>
        </>
      )}
    </Page>
  );
}

// --------------------------------------------------------------------------- os dois lados
function Occupancy({ o }: { o: DemoObject }) {
  const cap = Number(o.propriedades.capacidade ?? 0);
  const occ = Number(o.propriedades.ocupacao ?? 0);
  const ratio = cap ? occ / cap : 0;
  const color = ratio > 0.9 ? "var(--danger)" : ratio > 0.75 ? "var(--status-warn)" : "var(--status-ok)";
  return (
    <div style={{ marginBottom: 8 }}>
      <div className="row gap small" style={{ justifyContent: "space-between" }}>
        <span>{o.nome}</span><strong>{occ}/{cap} · {Math.round(ratio * 100)}%</strong>
      </div>
      <div style={{ height: 6, background: "var(--panel-2)", borderRadius: 3 }} role="img" aria-label={`${o.nome}: ${Math.round(ratio * 100)}% ocupado`}>
        <div style={{ width: `${Math.min(100, ratio * 100)}%`, height: "100%", background: color, borderRadius: 3 }} />
      </div>
    </div>
  );
}

function Objects({ objects }: { objects: DemoObject[] }) {
  const shelters = objects.filter((o) => o.tipo === "abrigo");
  const roads = objects.filter((o) => o.tipo === "trecho_viario");
  const registry = objects.filter((o) => o.tipo === "cadastro_familias");
  return (
    <>
      {shelters.map((o) => <Occupancy key={o.id} o={o} />)}
      <div className="small" style={{ marginTop: 8 }}>
        {roads.map((o) => (
          <div key={o.id} className="row gap" style={{ justifyContent: "space-between" }}>
            <span>{o.nome}</span>
            <Badge color={["alagado", "bloqueado"].includes(String(o.propriedades.situacao)) ? "#aa342b" : o.propriedades.situacao === "parcial" ? "#bd6800" : "#239260"}>{fmtValue(o.propriedades.situacao)}</Badge>
          </div>
        ))}
      </div>
      {registry.map((o) => (
        <div key={o.id} className="small" style={{ marginTop: 8 }}>
          {o.nome} {o.marcacoes.map((m) => <Badge key={m} color="#6d28d9">{m}</Badge>)}
        </div>
      ))}
    </>
  );
}

function ConflictRow({ c, onResolve }: { c: Conflict; onResolve?: (d: "manter" | "trocar" | "somar") => void }) {
  const numeric = c.tem_anterior && [c.valor_local, c.valor_remoto, c.valor_anterior].every((v) => typeof v === "number");
  return (
    <div className={`flag ${c.status === "aberto" ? "alta" : "baixa"} small`} style={{ marginBottom: 6 }}>
      <div className="row gap" style={{ justifyContent: "space-between" }}><strong>{c.objeto} · {c.campo.replace("properties.", "")}</strong><Badge>{c.status}</Badge></div>
      <div>
        Aqui {fmtValue(c.valor_local)} · {c.origem_remota} {fmtValue(c.valor_remoto)}
        {c.tem_anterior && <> · antes {fmtValue(c.valor_anterior)}</>} · ficou {c.vencedor === "local" ? "o daqui" : `o de ${c.origem_remota}`}
      </div>
      {c.status === "aberto" && onResolve && (
        <div className="row gap wrap" style={{ marginTop: 6 }}>
          {numeric && <button className="btn btn-sm btn-primary" onClick={() => onResolve("somar")}>
            Somar as duas chegadas ({Number(c.valor_local) + Number(c.valor_remoto) - Number(c.valor_anterior)})
          </button>}
          <button className="btn btn-sm" onClick={() => onResolve("manter")}>Manter</button>
          <button className="btn btn-sm" onClick={() => onResolve("trocar")}>Trocar</button>
        </div>
      )}
    </div>
  );
}

function PostSide({ side, busy, step, syncMsg }: {
  side: Side; busy: boolean; step: (label: string, fn: () => Promise<string | void>) => Promise<void>; syncMsg: (r: SyncResult) => string;
}) {
  const canAnalyze = useCanAnalyze();
  const n = side.no;
  return (
    <Card className="posto-side" title={<>Posto de comando · {n.no_id}</>} extra={n.conexao ? <Badge color="#239260">conectado</Badge> : <Badge color="#aa342b">sem conexão</Badge>}>
      <p className="small muted">
        {n.pendentes} mudança(s) na fila · última sincronização {fmtDateTime(n.ultima_sincronizacao)}
      </p>
      <Objects objects={side.objetos} />
      {side.objetos.every((o) => o.tipo !== "cadastro_familias") && (
        <p className="small muted" style={{ marginTop: 6 }}>O cadastro de famílias (dado pessoal) não foi replicado para o posto.</p>
      )}
      <h4 style={{ margin: "16px 0 6px" }}>Propostas da IA local</h4>
      {side.propostas.length === 0 ? <Empty>Nenhuma proposta ainda.</Empty> : side.propostas.map((p) => (
        <ProposalCard key={p.id} p={p}
          onApprove={canAnalyze && !busy ? (nota) => step(`Proposta #${p.id} aprovada`, async () => { await posto.approve(p.id, nota); return "ação executada no posto e posta na fila"; }) : undefined}
          onReject={canAnalyze && !busy ? (nota) => step(`Proposta #${p.id} rejeitada`, async () => { await posto.reject(p.id, nota); }) : undefined} />
      ))}
      {side.conflitos.length > 0 && <>
        <h4 style={{ margin: "16px 0 6px" }}>Conflitos</h4>
        {side.conflitos.map((c) => (
          <ConflictRow key={c.id} c={c} onResolve={canAnalyze && !busy ? (d) => step(`Conflito #${c.id}: ${d}`, async () => {
            await posto.resolve(c.id, d);
            return n.conexao ? `decisão sincronizada (${syncMsg(await posto.sync())})` : "sincronize para levar a decisão à central";
          }) : undefined} />
        ))}
      </>}
      <h4 style={{ margin: "16px 0 6px" }}>Fila para a central</h4>
      {side.fila.length === 0 ? <p className="small muted">Vazia.</p> : (
        <ul className="small" style={{ margin: 0, paddingLeft: 18 }}>
          {side.fila.map((r) => <li key={r.uid}>{r.kind} · {r.object_id} · {r.op}{r.kind === "entity" ? ` (${Object.keys(r.fields).filter((k) => k.startsWith("properties.")).map((k) => k.slice(11)).join(", ")})` : ""}</li>)}
        </ul>
      )}
      <h4 style={{ margin: "16px 0 6px" }}>Execuções da IA no posto</h4>
      {side.execucoes.length === 0 ? <p className="small muted">Nenhuma.</p> : side.execucoes.map((r) => (
        <div key={r.id} className="small" style={{ borderBottom: "1px solid var(--border)", padding: "4px 0" }}>
          #{r.id} · {r.agent} · {r.model || "sem modelo"} · {r.username} · leu {r.read} marcado(s){r.redacted ? `, ${r.redacted} ocultado(s)` : ""}
          <div className="muted">{r.answer}</div>
        </div>
      ))}
    </Card>
  );
}

function CentralSide({ st }: { st: DemoState }) {
  const c = st.central;
  return (
    <Card className="central-side" title={<>Central · {c.no.no_id}</>} extra={<Badge>{c.no.conflitos_abertos} conflito(s) aberto(s)</Badge>}>
      <p className="small muted">
        Borda {c.borda?.id}: habilitações {c.borda?.habilitacoes.join(", ")} · vista por último {fmtDateTime(c.borda?.visto_em)}
      </p>
      <Objects objects={c.objetos} />
      <h4 style={{ margin: "16px 0 6px" }}>Ações que vieram do posto</h4>
      {c.acoes_do_posto.length === 0 ? <p className="small muted">Nenhuma ainda: o posto está sem conexão ou não sincronizou.</p> : c.acoes_do_posto.map((a) => (
        <div key={a.id} className="small" style={{ marginBottom: 4 }}>
          <Check size={12} /> {a.acao} · {a.usuario} · {fmtDateTime(a.em)}<div className="muted">{a.justificativa}</div>
        </div>
      ))}
      <h4 style={{ margin: "16px 0 6px" }}>Propostas e execuções da IA do posto</h4>
      {c.propostas_do_posto.length === 0 && c.ia_do_posto.length === 0 ? <p className="small muted">Ainda não chegaram.</p> : (
        <>
          {c.propostas_do_posto.map((p) => <ProposalCard key={p.id} p={p} />)}
          {c.ia_do_posto.map((r) => (
            <div key={r.id} className="small muted">Execução {r.kind} de {r.username} em {fmtDateTime(r.at)}: {r.answer}</div>
          ))}
        </>
      )}
      {c.conflitos.length > 0 && <>
        <h4 style={{ margin: "16px 0 6px" }}>Conflitos na central</h4>
        {c.conflitos.map((x) => <ConflictRow key={x.id} c={x} />)}
      </>}
    </Card>
  );
}
