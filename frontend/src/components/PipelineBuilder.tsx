import { useState } from "react";
import { ArrowDown, CheckCheck, Database, Gauge, Hand, UserCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import type { Connector } from "../lib/types";
import { move, stepNames, type Editor, type SeriesInfo, type Step } from "../lib/operations";
import SeriesEntity from "./SeriesEntity";
import { ItemButtons } from "./ViewEditor";
import { Badge, Button, Empty, ErrorBox } from "./ui";

const icons = { collect: Database, quality: CheckCheck, threshold: Gauge, approval: Hand, claim: UserCheck };
const help = {
  collect: "Executa um conector público.",
  quality: "Exige um mínimo de registros.",
  threshold: "Compara a última observação.",
  approval: "Pausa para revisão humana.",
  claim: "Sugere um caso ao revisor.",
};

export function describeStep(step: Step) {
  switch (step.type) {
    case "collect": return [step.connector, ...Object.entries(step.params).map(([k, v]) => `${k} = ${v}`)].join(" · ");
    case "quality": return `Pelo menos ${step.minimum} registros com origem na coleta anterior`;
    case "threshold": return `${step.indicator} · ${step.entity} · valor ${step.op === ">=" ? "≥" : "≤"} ${String(step.value).replace(".", ",")}`;
    case "approval": return step.note;
    case "claim": return `A partir de ${step.minimum} pontos, propor o caso de maior exposição ao revisor`;
  }
}

export function SeriesPicker({ indicator, entity, set }: {
  indicator: string; entity: string; set: (key: string, entity: string) => void;
}) {
  const options = useAsync(() => api.get<SeriesInfo[]>("/analytics/indicators"));
  return <>
    <label className="grow">Indicador
      <select value={indicator} onChange={(e) => set(e.target.value, entity)}>
        <option value="">Escolha uma série</option>
        {options.data?.map((s) => <option key={s.key} value={s.key}>{s.label} · {s.key}</option>)}
      </select>
    </label>
    <SeriesEntity indicators={[indicator]} entity={entity} change={(value) => set(indicator, value)} />
    {options.data?.length === 0 && <Link className="small" to="/data?view=import">Importar uma série</Link>}
    <ErrorBox error={options.error} />
  </>;
}

function Fields({ step, change, connectors }: { step: Step; change: (s: Step) => void; connectors: Connector[] }) {
  switch (step.type) {
    case "collect": {
      const selected = connectors.find((c) => c.key === step.connector);
      return <>
        <label>Conector
          <select value={step.connector} onChange={(e) => change({ ...step, connector: e.target.value, params: {} })}>
            {connectors.map((c) => <option key={c.key} value={c.key}>{c.name}</option>)}
          </select>
        </label>
        {selected && Object.keys(selected.params).some((k) => k !== "endpoint") && <details><summary className="small muted">Parâmetros opcionais</summary>
          <div className="row gap wrap">
            {Object.entries(selected.params).filter(([k]) => k !== "endpoint").map(([k, hint]) => (
              <label key={k} className="grow">{k}<input value={step.params[k] ?? ""} placeholder={hint} maxLength={250}
                onChange={(e) => {
                  const params = { ...step.params };
                  if (e.target.value) params[k] = e.target.value;
                  else delete params[k];
                  change({ ...step, params });
                }} /></label>
            ))}
          </div>
        </details>}
      </>;
    }
    case "quality":
    case "claim": return <label>{step.type === "claim" ? "Pontuação mínima de exposição (0 a 100)" : "Mínimo de registros da coleta anterior"}
      <input type="number" min={step.type === "claim" ? 0 : 1} max={step.type === "claim" ? 100 : 10000000} value={step.minimum}
        onChange={(e) => change({ ...step, minimum: +e.target.value })} /></label>;
    case "threshold": return <div className="row wrap gap">
      <SeriesPicker indicator={step.indicator} entity={step.entity} set={(indicator, entity) => change({ ...step, indicator, entity })} />
      <label>Operador<select value={step.op} onChange={(e) => change({ ...step, op: e.target.value as ">=" | "<=" })}>
        <option value=">=">≥</option><option value="<=">≤</option>
      </select></label>
      <label>Limite<input type="number" value={step.value} onChange={(e) => change({ ...step, value: +e.target.value })} /></label>
    </div>;
    case "approval": return <label>Solicitação ao revisor<input value={step.note} maxLength={500} onChange={(e) => change({ ...step, note: e.target.value })} /></label>;
  }
}

const palette: Step[] = [
  { type: "collect", connector: "ibge_ipca", params: {} }, { type: "quality", minimum: 1 },
  { type: "threshold", indicator: "", entity: "pais:BR", op: ">=", value: 0 },
  { type: "approval", note: "Autorizar a continuidade deste pipeline?" }, { type: "claim", minimum: 0 },
];

export default function PipelineBuilder({ editor }: { editor: Editor<Step> }) {
  const { items, change, editing } = editor;
  const connectors = useAsync(() => api.get<Connector[]>("/connectors"));
  const [dragging, setDragging] = useState<number>();
  return <div className="flow-grid">
    <div className="stack">
      <h3>{editing ? "Adicionar bloco" : "Plano de execução"}</h3>
      <span className="small muted">As etapas seguem a ordem das setas. Uma condição não atendida interrompe o fluxo.</span>
      {editing && palette.map((step) => {
        const Icon = icons[step.type];
        return <button key={step.type} className="palette-item" disabled={items.length >= 12} onClick={() => change([...items, step])}>
          <Icon size={17} /><span><strong>{stepNames[step.type]}</strong><small>{help[step.type]}</small></span>
        </button>;
      })}
      {editing && <Button small onClick={() => change([palette[0], palette[1], palette[3]])}>Modelo · IPCA e revisão</Button>}
      <span className="small muted">As coletas alimentam a base global. As decisões ficam no projeto. A atribuição só ocorre após aprovação.</span>
      <ErrorBox error={connectors.error} />
    </div>
    <div className="flow-canvas">
      <Badge>INÍCIO · {items.length} de 12 etapas</Badge>
      {!items.length && <Empty>Adicione um bloco para iniciar o pipeline.</Empty>}
      {items.map((step, i) => {
        const Icon = icons[step.type];
        return <div key={i} className="flow-slot" onDragOver={(e) => e.preventDefault()}
          onDrop={() => { if (dragging != null) change(move(items, dragging, i)); setDragging(undefined); }}>
          <ArrowDown className="flow-arrow" size={21} />
          <section className={`flow-block ${step.type}`}>
            <div className="row gap spread wrap" draggable={editing} onDragStart={() => setDragging(i)} onDragEnd={() => setDragging(undefined)}>
              <strong className="row gap"><Icon size={16} /> {i + 1} · {stepNames[step.type]}</strong>
              {editing && <ItemButtons editor={editor} index={i} />}
            </div>
            {editing ? <Fields step={step} connectors={connectors.data?.filter((c) => c.status === "ready") ?? []}
              change={(s) => change(items.map((v, j) => j === i ? s : v))} /> : <span className="muted">{describeStep(step)}</span>}
            {step.type === "claim" && <span className="small muted">Última etapa. Seleciona o caso aberto sem responsável de maior pontuação.</span>}
          </section>
        </div>;
      })}
      <ArrowDown className="flow-arrow" size={21} />
      <Badge>FIM</Badge>
    </div>
  </div>;
}
