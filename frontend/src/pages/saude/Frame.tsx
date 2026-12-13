import { createContext, useContext, useState, type ReactNode } from "react";
import { FlaskConical, Hospital, RefreshCw } from "lucide-react";
import { Badge, Button, Empty, ErrorBox, Loading, Page } from "../../components/ui";
import { useCanAnalyze } from "../../lib/hooks";
import { type Catalogs, type HospitalInfo, errorMessage, hospitalApi, useHospital } from "../../lib/hospital";
import "./saude.css";

interface Ctx {
  code: string;
  hospital: HospitalInfo;
  catalogs: Catalogs;
  canAct: boolean;
  /** Muda a cada simulação, para as telas recarregarem. */
  tick: number;
}

const HospitalContext = createContext<Ctx | undefined>(undefined);

export function useHosp(): Ctx {
  const ctx = useContext(HospitalContext);
  if (!ctx) throw new Error("useHosp fora do HospitalFrame");
  return ctx;
}

/** Cabeçalho comum: escolha do hospital, modo de integração e simulação da demonstração. */
export default function HospitalFrame({ title, subtitle, actions, children }: {
  title: string; subtitle: string; actions?: ReactNode; children: ReactNode;
}) {
  const { catalogs, hospital, code, choose, reload, error } = useHospital();
  const canAct = useCanAnalyze();
  const [busy, setBusy] = useState(false);
  const [tick, setTick] = useState(0);
  const [note, setNote] = useState<string>();
  const [fail, setFail] = useState<string>();

  const createDemo = async () => {
    setBusy(true);
    setFail(undefined);
    try {
      const r = await hospitalApi.demo();
      choose(r.hospital);
      await reload();
      setNote(`Hospital de demonstração criado com ${r.messages} mensagens HL7 sintéticas.`);
      setTick((t) => t + 1);
    } catch (e) {
      setFail(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const advance = async () => {
    setBusy(true);
    setFail(undefined);
    try {
      const r = await hospitalApi.advance(60);
      const counts = r.messages.reduce<Record<string, number>>((acc, m) => ({ ...acc, [m.event]: (acc[m.event] ?? 0) + 1 }), {});
      setNote(`Simulação: ${r.messages.length} mensagens do prontuário (${Object.entries(counts).map(([k, v]) => `${v} ${k}`).join(", ")}).`);
      setTick((t) => t + 1);
    } catch (e) {
      setFail(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  if (error) return <Page title={title} subtitle={subtitle}><ErrorBox error={error} /></Page>;
  if (!catalogs) return <Page title={title} subtitle={subtitle}><Loading /></Page>;
  if (!hospital) {
    return (
      <Page title={title} subtitle={subtitle}>
        <ErrorBox error={fail} />
        <Empty>
          <Hospital size={22} />
          <p>Nenhum hospital cadastrado. Cadastre a estrutura (unidades e leitos) pela API ou veja o produto com um hospital
            de demonstração, com pacientes e profissionais inventados.</p>
          {canAct && <Button variant="primary" onClick={createDemo} disabled={busy}><FlaskConical size={14} /> Criar hospital de demonstração</Button>}
        </Empty>
      </Page>
    );
  }
  return (
    <HospitalContext.Provider value={{ code, hospital, catalogs, canAct, tick }}>
      <Page title={title} subtitle={subtitle} actions={
        <>
          {actions}
          {catalogs.hospitals.length > 1 ? (
            <select value={code} onChange={(e) => { choose(e.target.value); setTick((t) => t + 1); }} aria-label="Hospital" className="hosp-select">
              {catalogs.hospitals.map((h) => <option key={h.code} value={h.code}>{h.name}</option>)}
            </select>
          ) : <strong className="hosp-name">{hospital.name}</strong>}
          <Badge color={hospital.mode === "integrado" ? "#146448" : "#88510e"}>
            {hospital.mode === "integrado" ? "Censo do prontuário (HL7/FHIR)" : "Registro manual"}
          </Badge>
          {hospital.simulated && canAct && (
            <Button small onClick={advance} disabled={busy} title="Gera as mensagens que o prontuário enviaria na próxima hora">
              <RefreshCw size={13} className={busy ? "spin" : ""} /> Simular 1 hora
            </Button>
          )}
        </>
      }>
        {hospital.simulated && (
          <div className="hosp-demo small">
            Demonstração com dados sintéticos: pacientes, profissionais e hospitais da rede são inventados.
            {canAct && <button className="linklike" onClick={createDemo} disabled={busy}>Recriar</button>}
          </div>
        )}
        {note && <div className="hosp-note small" role="status">{note}</div>}
        <ErrorBox error={fail} />
        {children}
      </Page>
    </HospitalContext.Provider>
  );
}
