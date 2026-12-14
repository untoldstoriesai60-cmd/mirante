import { useRef, useState } from "react";
import { BookOpen, Check, ChevronRight, CircleHelp, Download, History, Send, SlidersHorizontal, Tornado, X } from "lucide-react";
import { Link } from "react-router-dom";
import { useAsync, useCanAnalyze } from "../lib/hooks";
import { cost, exercise, formatTime, num, type Advice, type Choice, type Decision, type Entry,
  type Inputs, type PlanKey, type Study } from "../lib/distribution";
import { DistributionMap } from "./DistributionMap";
import "./distribution.css";

type Mode = "planos" | "sensibilidade" | "metodo";
const prompts = [
  "E se o apoio de Caxias ficar indisponível?",
  "E se o trânsito atrasar as viagens em 4 horas?",
  "Quanto custa evitar atrasos?",
];
const errorText = (e: unknown) => e instanceof Error ? e.message : String(e);
const pct = (total: number, completed: number) => (100 * completed / total).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + "%";
function changeList(after: Inputs, before: Inputs) {
  const diff: string[] = [];
  if (before.parada_h !== after.parada_h) diff.push("Canoas fechada por " + after.parada_h + " h");
  if (before.atraso_h !== after.atraso_h) diff.push("atraso de " + after.atraso_h + " h");
  if (before.caxias !== after.caxias) diff.push(after.caxias ? "com Caxias" : "sem Caxias");
  if (before.santa_cruz !== after.santa_cruz) diff.push(after.santa_cruz ? "com Santa Cruz" : "sem Santa Cruz");
  return diff.join(" · ");
}

function Safety() {
  return <details className="dc-safety">
    <summary><Tornado /><b>Perigo real?</b> Priorize o abrigo. Não espere a simulação nem retire estoque. <span>Ver orientações</span></summary>
    <div>Acione o plano de emergência. Vá para o abrigo resistente previsto. Evite janelas, docas, pátios e galpões de grande vão.
      Proteja a cabeça e o pescoço. Confira as pessoas a partir do abrigo. Aguarde liberação das autoridades e avaliação da estrutura antes de retornar.
      <b> Bombeiros 193 · Defesa Civil 199.</b> <a href="https://www.defesacivil.rs.gov.br/" target="_blank" rel="noreferrer">Defesa Civil RS</a>
      {" · "}<a href="https://www.weather.gov/safety/tornado-during" target="_blank" rel="noreferrer">Abrigo em tornados</a>
    </div>
  </details>;
}

function Assumptions({ state, disabled, run, reset, onEdit, draft = state }: {
  draft?: Inputs; onEdit: (inputs: Inputs) => void;
  state: Inputs; disabled: boolean; run: (p: Inputs) => void; reset: () => void;
}) {
  const dirty = draft !== state;
  function slider(key: "pedidos" | "parada_h" | "atraso_h" | "estoque_pct", title: string,
                  min: number, max: number, step: number, unit: string) {
    return <label className="dc-slider">
      <span>{title}<b>{num(draft[key])}{unit}</b></span>
      <input aria-label={title} type="range" min={min} max={max} step={step} value={draft[key]}
        onChange={(e) => onEdit({ ...draft, [key]: +e.target.value })} />
    </label>;
  }
  return <aside className="dc-card dc-controls">
    <h2><SlidersHorizontal /> Premissas</h2>
    <fieldset disabled={disabled}>
      <label className="dc-field">Duração da parada em Canoas</label>
      <div className="dc-presets">{[12, 36, 72].map((h) => <button key={h}
        aria-pressed={state.parada_h === h && !dirty} onClick={() => run({ ...draft, parada_h: h })}>{h} h</button>)}</div>
      {slider("parada_h", "Fechamento", 1, 72, 1, " h")}
      {slider("pedidos", "Carteira inicial", 100, 15000, 100, "")}
      <h3>Apoios em área segura</h3>
      <label className="dc-check"><input type="checkbox" checked={draft.caxias}
        onChange={(e) => onEdit({ ...draft, caxias: e.target.checked })} />Caxias do Sul</label>
      <label className="dc-check"><input type="checkbox" checked={draft.santa_cruz}
        onChange={(e) => onEdit({ ...draft, santa_cruz: e.target.checked })} />Santa Cruz do Sul</label>
      {slider("estoque_pct", "Estoque utilizável", 0, 100, 5, "%")}
      {slider("atraso_h", "Atraso nas viagens", 0, 24, 1, " h")}
      <small>Hipótese de trânsito para os dois apoios. Sem dados ao vivo.</small>
      <button className="dc-primary" disabled={!dirty} onClick={() => run(draft)}>Recalcular cenário</button>
      {dirty && <small role="status">O mapa ainda mostra os valores anteriores. Recalcule para atualizar.</small>}
      <button className="dc-plain" onClick={reset}>Restaurar exemplo</button>
    </fieldset>
  </aside>;
}

function Options({ study, chosen, onSelect }: { study: Study; chosen: Choice; onSelect: (s: Choice) => void }) {
  const n = study.parametros.pedidos;
  return <div className="dc-table-scroll">
    <table className="dc-plans"><thead><tr>
      <th>Plano</th><th>Entregas em 24 h</th><th>Fila em 24 h</th><th>Fila em 72 h</th><th>Conclusão</th><th>Custo extra em 72 h</th>
    </tr></thead><tbody>
      {study.planos.map((s) => s.viavel ?
        <tr key={s.id} className={s.id === chosen.id ? "selected" : ""} onClick={() => onSelect(s)}>
          <td><button aria-pressed={s.id === chosen.id}>{s.id === chosen.id ? <Check /> : <ChevronRight />}{s.nome}</button>
            {s.id === study.sugerido && <span className="dc-tag">1º por prazo</span>}</td>
          <td><div className="dc-value"><div><i style={{ width: pct(n, n - s.pendentes_24h).replace(",", ".") }} /></div>
            {num(n - s.pendentes_24h)}</div></td>
          <td>{num(s.pendentes_24h)}</td><td>{num(s.pendentes_72h)}</td>
          <td>{s.fim_h ? s.fim_h + " h" : "Após 72 h"}</td><td>{cost(s.custo)}</td>
        </tr> : <tr key={s.id} className="dc-unavailable"><td>{s.nome}</td><td colSpan={5}>Indisponível com os apoios e o estoque atuais</td></tr>)}
    </tbody></table>
  </div>;
}

function Sensitivity({ study, run, disabled }: { study: Study; run: (p: Inputs) => void; disabled: boolean }) {
  const params = study.parametros;
  const hours = [...new Set(study.sensibilidade.map((s) => s.parada_h))];
  const delays = [...new Set(study.sensibilidade.map((s) => s.atraso_h))];
  return <div className="dc-table-scroll">
    <p>Pedidos pendentes no prazo de 24 h. Cada célula mostra a melhor das alternativas viáveis. Selecione para testar o cenário.</p>
    <table className="dc-matrix"><thead><tr><th>Parada de Canoas</th>
      {delays.map((d) => <th key={d}>+{d} h na viagem</th>)}</tr></thead>
      <tbody>{hours.map((h) => <tr key={h}><th>{h} h</th>
        {study.sensibilidade.filter((s) => s.parada_h === h).map((row) => <td key={row.atraso_h}>
          <button aria-pressed={row.atraso_h === params.atraso_h && h === params.parada_h}
            disabled={disabled} onClick={() => run({ ...params, parada_h: h, atraso_h: row.atraso_h })}>
            <b>{num(row.pendentes_24h)}</b> · {study.planos.find((p) => p.id === row.sugerido)?.nome} · {cost(row.custo)}
          </button></td>)}
      </tr>)}</tbody>
    </table>
  </div>;
}

function Method({ study }: { study: Study }) {
  return <div className="dc-method">
    <p><b>Hipóteses do exercício</b> · Os três centros, os volumes e os custos são fictícios. Cada pedido equivale a uma unidade de estoque.
      Os pedidos existem na hora zero, sem demanda nova. O estoque dos apoios é próprio. Ninguém retira carga de Canoas durante a interrupção.</p>
    <p>Carregamentos ocupam uma hora inteira. A primeira entrega ocorre após preparo ou parada, mais uma hora de operação e a viagem.
      O modelo usa primeiro a chegada mais cedo e, em empate, o menor custo unitário. Só programa entregas que chegam até 72 h.</p>
    <div className="dc-table-scroll"><table className="dc-parameters">
      <thead><tr><th>Centro</th><th>Preparo ou parada</th><th>Pedidos/h</th><th>Estoque</th><th>Viagem</th><th>Ativação</th><th>Por pedido</th></tr></thead>
      <tbody>{Object.values(study.centros).map((n) => <tr key={n.nome}><td>{n.nome}</td><td>{n.preparo_h} h</td>
        <td>{n.capacidade}</td><td>{num(n.estoque)}</td><td>{n.transito_h} h</td><td>{cost(n.fixo)}</td><td>{cost(n.unitario)}</td></tr>)}</tbody>
    </table></div>
    <p>Custo adicional = ativação de cada apoio usado + soma dos pedidos entregues por ele × seu preço unitário.
      Sem multas, lucro cessante ou avarias. Cada linha usa os apoios disponíveis para entregar cedo. O modelo não otimiza a compra de capacidade.</p>
    <p>As premissas supõem liberação após a parada e condições seguras nos apoios e acessos. O tempo de liberação é uma hipótese,
      sem valor de autorização. Não há previsão meteorológica, câmeras ou despacho conectados. Base municipal local do Atlas.</p>
    <small>{study.versao} · SHA-256 do estudo {study.revisao}</small>
  </div>;
}

export default function Distribution() {
  const allowed = useCanAnalyze();
  const { data: sample, error, loading } = useAsync(exercise.example, []);
  const [study, setStudy] = useState<Study>();
  const [selected, setSelected] = useState<PlanKey>();
  const [mode, setMode] = useState<Mode>("planos");
  const [hour, setHour] = useState(24);
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState("");
  const [question, setQuestion] = useState("Tornado vai pegar meu centro de distribuição. O que faço?");
  const [reply, setReply] = useState<Advice>();
  const [edits, edit] = useState<Inputs>();
  const [draft, setDraft] = useState("");
  const [decision, setDecision] = useState<Decision>();
  const [entries, setEntries] = useState<Entry[]>([]);
  const dialog = useRef<HTMLDialogElement>(null);
  const [panel, setPanel] = useState<"registrar" | "historico">("registrar");
  const data = study ?? sample;
  if (!data) return <div className="page dc"><Safety /><p>{loading ? "Preparando simulação…" : String(error)}</p></div>;
  const plan = data.planos.find((s) => s.id === (selected ?? data.sugerido));
  if (!plan?.viavel) return <div role="alert">Plano indisponível.</div>;
  const params = data.parametros;
  const blocked = !!busy || !allowed;
  const pending = blocked || !!edits;
  async function task(key: string, fn: () => Promise<void>) {
    setBusy(key); setProblem("");
    try { await fn(); } catch (e) { setProblem(errorText(e)); } finally { setBusy(""); }
  }
  function show(s: Study, record?: Decision) {
    setSelected(record?.plano); setStudy(s); setHour(24); setReply(undefined);
    setDecision(record); setDraft(""); setProblem(""); edit(undefined);
  }
  const simulate = (p: Inputs) => task("simular", async () => show(await exercise.run(p)));
  const ask = (text: string) => task("ia", async () => {
    setQuestion(text); setReply(undefined);
    setReply(await exercise.ask(params, text));
  });
  const open = (kind: "historico" | "registrar") => {
    setProblem(""); setPanel(kind); dialog.current?.showModal();
    if (kind === "historico") void task("historico", async () => setEntries(await exercise.list()));
  };
  const save = () => task("registrar", async () => {
    const record = await exercise.record(data, plan.id, draft.trim());
    setDecision(record); setDraft(""); dialog.current?.close();
  });
  const download = () => {
    const output = { exercicio: "Simulação de continuidade · RS", plano: plan.id, estudo: data, decisao: decision ?
      { autor: decision.autor, motivo: decision.motivo, id: decision.id, em: decision.em } : null };
    const url = URL.createObjectURL(new Blob([JSON.stringify(output, null, 2)], { type: "application/json" }));
    const anchor = document.createElement("a");
    anchor.href = url; anchor.download = "mirante-rs-" + data.revisao.slice(0, 8) + ".json"; anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  const hint = reply;
  return <div className="page dc">
    <header className="dc-head">
      <div><div className="dc-breadcrumb"><Link to="/scenarios">Cenários</Link> / Continuidade logística <span>Exercício fictício</span></div>
        <h1>Tornado em Canoas · distribuição no RS</h1></div>
      <div className="dc-actions">
        <button onClick={() => open("historico")} disabled={!!busy}><History /> Histórico</button>
        <button title="Baixar premissas e resultados" disabled={!!edits} onClick={download}><Download /> JSON</button>
        <button className="dc-primary" onClick={() => open("registrar")} disabled={pending || !!decision}>Registrar escolha</button>
      </div>
    </header>
    <Safety />
    {problem && <p role="alert">{problem}</p>}
    {decision && <div className="dc-receipt"><b>Registro #{decision.id} · {formatTime(decision.em)} · {decision.autor} · {plan.nome}</b>
      <span>{decision.motivo}</span><button onClick={() => show(data)}>Explorar uma cópia</button></div>}
    {!allowed && <p>Visualização de exemplo. Alterações e perguntas exigem perfil de analista.</p>}
    <div className="dc-grid">
      <Assumptions disabled={blocked} state={params} draft={edits} onEdit={(d) => {
        edit((Object.keys(d) as (keyof Inputs)[]).some((k) => d[k] !== params[k]) ? d : undefined);
      }} run={simulate} reset={() => show(sample!)} />
      <DistributionMap key={data.revisao} study={data} hour={hour} setHour={setHour} plan={plan} />
      <aside className="dc-card dc-assistant">
        <div className="dc-summary">
          <small>{plan.nome} · meta de 24 h</small>
          <div><strong>{pct(params.pedidos, params.pedidos - plan.pendentes_24h)}</strong> no prazo</div>
          <p>{num(plan.pendentes_24h)} pendentes em 24 h · {cost(plan.custo)} extras em 72 h</p>
        </div>
        <h2><CircleHelp /> Consultar o cenário</h2>
        <form onSubmit={(e) => { e.preventDefault(); if (!pending && question.trim().length >= 3) void ask(question); }}>
          <textarea aria-label="Pergunta sobre a operação" value={question} rows={3} maxLength={450} disabled={blocked}
            onChange={(e) => { setQuestion(e.target.value); setReply(undefined); }} />
          <button className="dc-primary" disabled={pending || question.trim().length < 3}>
            <Send /> {busy === "ia" ? "Consultando…" : "Perguntar"}</button>
        </form>
        {hint && <div className="dc-answer" role="status">
          <small>{hint.origem}{hint.modelo ? " · " + hint.modelo : ""}</small>
          <div className="dc-head"><b>{hint.analise}</b>
            <button className="dc-plain" title="Voltar às perguntas" onClick={() => setReply(undefined)}><X /></button>
          </div>
          <p>{hint.resposta}</p>
          {hint.proposta && <button disabled={pending} onClick={() => simulate(hint.proposta!)}>
            Simular {changeList(hint.proposta, params)} <ChevronRight /></button>}
        </div>}
        {!hint && <div className="dc-prompts">{prompts.map((text) =>
          <button key={text} onClick={() => ask(text)} disabled={pending}>{text} <ChevronRight /></button>)}</div>}
        <small>A IA local interpreta a pergunta. O simulador calcula os resultados. Nenhuma ordem é enviada.</small>
      </aside>
    </div>
    <section className="dc-card dc-results">
      <div className="dc-nav">
        <button aria-pressed={mode === "planos"} onClick={() => setMode("planos")}>Comparar planos</button>
        <button aria-pressed={mode === "sensibilidade"} onClick={() => setMode("sensibilidade")}>Testar atrasos</button>
        <button aria-pressed={mode === "metodo"} onClick={() => setMode("metodo")}><BookOpen /> Como calculamos</button>
      </div>
      {mode === "planos" && <><Options study={data} chosen={plan} onSelect={(s) => {
        setSelected(s.id); setDecision(undefined); setDraft("");
      }} /><small>Selecione uma linha para explorar o plano no mapa. A ordem de preferência considera a menor fila em 24 h, depois em 72 h, custo e tempo de conclusão.</small></>}
      {mode === "sensibilidade" && <Sensitivity study={data} run={simulate} disabled={pending} />}
      {mode === "metodo" && <Method study={data} />}
    </section>
    <dialog className="dc-dialog" ref={dialog}>
      <div className="dc-head"><h2>{panel === "registrar" ? "Registrar decisão de exercício" : "Minhas últimas decisões"}</h2>
        <button title="Fechar" onClick={() => dialog.current?.close()}><X /></button></div>
      {problem && <p role="alert">{problem}</p>}
      {panel === "registrar" ? <>
        <p><b>{plan.nome}</b> · {num(params.pedidos)} pedidos · Canoas fechada por {params.parada_h} h · {params.atraso_h} h de atraso</p>
        <p>{num(plan.pendentes_24h)} pendentes em 24 h · {cost(plan.custo)} extras em 72 h</p>
        <label>Motivo da escolha<textarea rows={4} value={draft} onChange={(e) => setDraft(e.target.value)}
          maxLength={700} placeholder="Justificativa, restrições e validações pendentes" /></label>
        <small>Salva uma cópia na conta atual, sem criar entregas, acionar equipes ou liberar o centro. Sem login, a conta local é compartilhada.</small>
        <button className="dc-primary" onClick={save} disabled={blocked || draft.trim().length < 5}>Confirmar registro</button>
      </> : <>
        {!busy && !entries.length && <p>Você ainda não registrou decisões.</p>}
        {busy && <p>Consultando registros…</p>}
        {entries.map((item) => <button key={item.id} disabled={!!busy} onClick={() => task("reabrir", async () => {
          const record = await exercise.detail(item.id);
          show(record.estudo, record); setMode("planos"); dialog.current?.close();
        })}>#{item.id} · {formatTime(item.em)} · {data.planos.find((s) => s.id === item.plano)?.nome}<ChevronRight /></button>)}
      </>}
    </dialog>
  </div>;
}
