import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

export interface HospitalInfo {
  code: string;
  name: string;
  municipio: string;
  mode: "integrado" | "manual";
  simulated: boolean;
  params: Record<string, unknown>;
}

export interface Catalogs {
  hospitals: HospitalInfo[];
  key: string;
  unit_kinds: Record<string, string>;
  care_levels: Record<string, { label: string; hours: number; nurse_share: number }>;
  destinations: Record<string, string>;
  task_kinds: Record<string, string>;
  teams: Record<string, string>;
  lounge_tasks: string[];
  targets: Record<string, string>;
}

export interface Task {
  id: number;
  encounter_id: number;
  kind: string;
  kind_label: string;
  team: string;
  team_label: string;
  description: string;
  owner: string;
  due: string | null;
  status: "aberta" | "concluida" | "cancelada";
  overdue: boolean;
  lounge_ok: boolean;
  created_by: string;
  created_at: string;
  done_by: string | null;
  done_at: string | null;
}

export interface Patient {
  id: number;
  visit: string;
  initials: string;
  sex: string;
  age: number | null;
  status: string;
  status_label: string;
  origin: string;
  unit_id: string | null;
  unit: string | null;
  unit_kind: string | null;
  bed_id: string | null;
  bed: string | null;
  needed_kind: string;
  needed_label: string;
  specialty: string;
  care_level: string;
  care_label: string;
  isolation: boolean;
  arrived_at: string;
  requested_at: string | null;
  wait_hours: number | null;
  admitted_at: string | null;
  los_days: number | null;
  expected_discharge: string | null;
  overdue_discharge: boolean;
  ready: boolean;
  ready_hours: number | null;
  destination: string;
  destination_label: string;
  lounge: boolean;
  lounge_ready: boolean;
  reserved_bed_id: string | null;
  reserved_bed: string | null;
  open_tasks: number;
  tasks: Task[];
  source: string;
  simulated: boolean;
  version: number;
}

export interface Action {
  id: number;
  at: string;
  username: string;
  kind: string;
  encounter_id: number | null;
  bed_id: string | null;
  bed: string | null;
  request_id: number | null;
  case_id: number | null;
  shift_id: number | null;
  detail: Record<string, unknown>;
  target: string;
  target_label: string;
  status: "registrado" | "pendente" | "confirmado" | "divergente" | "dispensado";
  confirmed_at: string | null;
  event_id: number | null;
  note: string;
}

export interface PatientDetail extends Patient {
  events: { id: number; at: string; kind: string; status: string; detail: string; bed: string | null; source: string }[];
  actions: Action[];
}

export interface Bed {
  id: string;
  code: string;
  room: string;
  status: "livre" | "ocupado" | "higienizacao" | "bloqueado" | "reservado";
  status_label: string;
  since_hours: number;
  isolation: boolean;
  sus: boolean;
  note: string;
  version: number;
  patient: Patient | null;
  reserved_for: { kind: "atendimento" | "regulacao"; id: number; initials: string; age: number | null; sex: string; protocol?: string } | null;
}

export interface BoardUnit {
  unit_id: string;
  code: string;
  name: string;
  kind: string;
  kind_label: string;
  specialty: string;
  beds: Bed[];
  without_bed: Patient[];
}

export interface Capacity {
  unit_id: string;
  code: string;
  name: string;
  kind: string;
  kind_label: string;
  specialty: string;
  total: number;
  operational: number;
  occupied: number;
  reserved: number;
  cleaning: number;
  blocked: number;
  free: number;
  occupancy: number | null;
  waiting_kind: number;
}

export interface ForecastKind {
  kind: string;
  label: string;
  beds: number;
  occupied: number;
  free: number;
  cleaning: number;
  reserved: number;
  blocked: number;
  discharges_ready: number;
  discharges_expected: number;
  expected_discharges: number;
  waiting: number;
  pre_admissions: number;
  surgeries: number;
  unplanned_rate_day: number;
  unplanned: number;
  supply: number;
  demand: number;
  balance: number;
  status: "deficit" | "justo" | "folga";
}

export interface Forecast {
  hours: number;
  until: string;
  history_days: number;
  kinds: ForecastKind[];
  method: Record<string, string>;
}

export interface Nedocs {
  available: boolean;
  message?: string;
  score: number;
  level: number;
  label: string;
  inputs: Record<string, { value: number | null; source: string }>;
  parts: Record<string, number>;
  bands: { max: number | null; level: number; label: string }[];
}

export interface Alert {
  level: "critico" | "atencao" | "info";
  kind: string;
  text: string;
  link: string;
  count: number;
}

export interface Central {
  hospital: HospitalInfo;
  updated_at: string;
  kpis: {
    occupancy: number | null;
    inpatients: number;
    free_beds: number;
    cleaning: number;
    blocked: number;
    waiting: number;
    longest_wait_hours: number;
    ps_patients: number;
    ready_for_discharge: number;
    discharged_today: number;
    expected_discharges: number;
    open_tasks: number;
    regulation_pending: number;
  };
  capacity: Capacity[];
  forecast: Forecast;
  nedocs: Nedocs;
  alerts: Alert[];
}

export interface BedRequest {
  id: number;
  origin: string;
  protocol: string;
  initials: string;
  age: number | null;
  sex: string;
  needed_kind: string;
  needed_label: string;
  isolation: boolean;
  priority: number;
  summary: string;
  requested_at: string;
  wait_hours: number;
  status: "pendente" | "aceito" | "recusado" | "cancelado" | "internado";
  bed_id: string | null;
  bed: string | null;
  decided_by: string | null;
  decided_at: string | null;
  reason: string;
  simulated: boolean;
  version: number;
}

export interface Suggestion {
  bed_id: string;
  bed: string;
  room: string;
  unit: string;
  unit_code: string;
  status: string;
  isolation: boolean;
  score: number;
  reasons: string[];
  warnings: string[];
}

export interface SurgeryCase {
  id: number;
  initials: string;
  age: number | null;
  sex: string;
  specialty: string;
  procedure: string;
  code: string;
  priority: number;
  listed_at: string;
  waited_days: number;
  target_days: number;
  breach_ratio: number;
  minutes: number;
  preop: "pendente" | "apto" | "inapto";
  last_contact: string | null;
  needs_icu: boolean;
  destination_kind: string;
  status: string;
  session_id: number | null;
  position: number | null;
  flags: string[];
  version: number;
  reasons?: string[];
  reason?: string;
}

export interface SurgerySession {
  id: number;
  room: string;
  day: string;
  start: string;
  minutes: number;
  specialty: string;
  surgeon: string;
  used_minutes: number;
  free_minutes: number;
  utilization: number;
  days_ahead: number;
  flag: string;
  icu_cases: number;
  cases: { id: number; initials: string; procedure: string; minutes: number; priority: number; needs_icu: boolean; status: string; position: number | null }[];
}

export interface StaffNeed {
  method: string;
  nurses: number | null;
  techs: number | null;
  total: number | null;
  patients: number | null;
  hours: number | null;
  headcount: number | null;
  by_level: Record<string, number>;
  dominant?: string | null;
  nurse_share?: number | null;
  km?: number;
}

export interface Roster {
  start: string;
  days: number;
  current: { day: string; shift: "D" | "N" };
  units: {
    unit_id: string;
    code: string;
    name: string;
    kind: string;
    need: StaffNeed;
    cells: { day: string; shift: "D" | "N"; nurses: number; techs: number; current: boolean; nurse_gap?: number; total_gap?: number }[];
  }[];
  note: string;
}

export interface ShiftStaff {
  staff: { id: number; unit_id: string; home_unit_id: string; role: string; name: string; status: string; version: number }[];
  moves: { shift_id: number; name: string; role: string; from_unit: string; to_unit_id: string; to_unit: string; reason: string }[];
  unmet: { unit_id: string; unit: string; role: string }[];
  rule: string;
}

export interface NetworkRow {
  hospital: string;
  name: string;
  municipio: string;
  at: string;
  age_hours: number;
  kinds: Record<string, { total?: number; operational?: number; occupied?: number; reserved?: number; free?: number; cleaning?: number; blocked?: number }>;
  waiting: Record<string, number | string>;
  nedocs: number | null;
  simulated: boolean;
}

export interface HospitalEvent {
  id: number;
  at: string;
  received_at: string;
  kind: string;
  source: string;
  message_id: string;
  status: "aplicado" | "ignorado" | "erro";
  detail: string;
  unit: string | null;
  bed: string | null;
  encounter_id: number | null;
  simulated: boolean;
}

const KEY = "mirante.hospital";

/** Hospital escolhido nesta estação de trabalho. */
export function useHospital() {
  const [catalogs, setCatalogs] = useState<Catalogs>();
  const [error, setError] = useState<string>();
  const [code, setCode] = useState<string>(() => localStorage.getItem(KEY) ?? "");
  const load = useCallback(async () => {
    try {
      const data = await api.get<Catalogs>("/hospital/hospitais");
      setCatalogs(data);
      setError(undefined);
      setCode((current) => {
        if (current && data.hospitals.some((h) => h.code === current)) return current;
        return data.hospitals[0]?.code ?? "";
      });
    } catch (e) {
      setError(errorMessage(e));
    }
  }, []);
  useEffect(() => { load(); }, [load]);
  const choose = (next: string) => {
    localStorage.setItem(KEY, next);
    setCode(next);
  };
  const hospital = catalogs?.hospitals.find((h) => h.code === code);
  return { catalogs, hospital, code, choose, reload: load, error };
}

/** Mensagem legível de um erro da API (o detalhe pode vir como objeto com `message`). */
export function errorMessage(e: unknown): string {
  const text = e instanceof Error ? e.message : String(e);
  try {
    const parsed = JSON.parse(text);
    if (parsed && typeof parsed === "object" && "message" in parsed) return String(parsed.message);
  } catch {
    /* texto simples */
  }
  return text;
}

export const hospitalApi = {
  central: (h: string) => api.get<Central>("/hospital/central", { hospital: h }),
  board: (h: string) => api.get<{ hospital: HospitalInfo; units: BoardUnit[] }>("/hospital/leitos", { hospital: h }),
  waiting: (h: string) => api.get<{ patients: Patient[]; requests: BedRequest[] }>("/hospital/aguardando", { hospital: h }),
  suggestions: (h: string, ref: { internacao?: number; pedido?: number }) =>
    api.get<{ suggestions: Suggestion[]; rules: string[] }>("/hospital/sugestoes", { hospital: h, ...ref }),
  reserve: (h: string, body: { internacao: number; leito: string; forcar?: boolean; justificativa?: string }) =>
    api.post<Action>(`/hospital/reservar?hospital=${h}`, body),
  cancelReservation: (h: string, internacao: number) => api.post(`/hospital/cancelar-reserva?hospital=${h}`, { internacao }),
  decide: (h: string, id: number, body: { aceitar: boolean; leito?: string; motivo?: string; forcar?: boolean; version?: number }) =>
    api.post(`/hospital/solicitacoes/${id}/decidir?hospital=${h}`, body),
  detail: (h: string, id: number) => api.get<PatientDetail>(`/hospital/internacoes/${id}`, { hospital: h }),
  identify: (h: string, id: number, motivo: string) =>
    api.post<{ name: string | null; visit: string }>(`/hospital/internacoes/${id}/identificacao?hospital=${h}`, { motivo }),
  plan: (h: string, id: number, body: Record<string, unknown>) => api.patch(`/hospital/internacoes/${id}?hospital=${h}`, body),
  addTask: (h: string, id: number, body: { tipo: string; equipe: string; descricao: string; responsavel?: string; prazo?: string }) =>
    api.post<Task>(`/hospital/internacoes/${id}/pendencias?hospital=${h}`, body),
  taskStatus: (h: string, id: number, situacao: Task["status"]) => api.patch<Task>(`/hospital/pendencias/${id}?hospital=${h}`, { situacao }),
  bedOp: (h: string, bed: string, body: { operacao: string; motivo?: string; version?: number }) =>
    api.post(`/hospital/leitos/${encodeURIComponent(bed)}/operacao?hospital=${h}`, body),
  discharges: (h: string) => api.get<{
    patients: Patient[];
    teams: { team: string; label: string; open: number; overdue: number }[];
    summary: Record<string, number>;
    discharges_by_hour: Record<string, number>;
  }>("/hospital/altas", { hospital: h }),
  queue: (h: string) => api.get<{
    cases: SurgeryCase[]; targets: Record<string, number>; total: number; breached: number; to_validate: number;
    by_specialty: { specialty: string; total: number; vencidos: number; validar: number }[];
  }>("/hospital/cirurgias/fila", { hospital: h }),
  sessions: (h: string, dias = 42) => api.get<{ sessions: SurgerySession[]; goals: Record<string, number>; turnover_minutes: number; icu_risks: { day: string; icu_cases: number; icu_free_now: number }[] }>(
    "/hospital/cirurgias/salas", { hospital: h, dias }),
  sessionSuggestions: (h: string, id: number) => api.get<{ suggested: SurgeryCase[]; skipped: SurgeryCase[]; free_minutes_before: number; free_minutes_after: number; rule: string }>(
    `/hospital/cirurgias/salas/${id}/sugestoes`, { hospital: h }),
  schedule: (h: string, id: number, casos: number[]) => api.post(`/hospital/cirurgias/salas/${id}/agendar?hospital=${h}`, { casos }),
  validate: (h: string, id: number, body: Record<string, unknown>) => api.post<SurgeryCase>(`/hospital/cirurgias/casos/${id}/validar?hospital=${h}`, body),
  unschedule: (h: string, id: number, motivo: string) => api.post(`/hospital/cirurgias/casos/${id}/desmarcar?hospital=${h}`, { motivo }),
  roster: (h: string) => api.get<Roster>("/hospital/escala", { hospital: h }),
  shift: (h: string, dia: string, turno: string) => api.get<ShiftStaff>("/hospital/escala/plantao", { hospital: h, dia, turno }),
  moveShift: (h: string, id: number, unidade: string) => api.post(`/hospital/escala/${id}/remanejar?hospital=${h}`, { unidade }),
  absence: (h: string, id: number, falta: boolean) => api.post(`/hospital/escala/${id}/falta?hospital=${h}`, { falta }),
  events: (h: string, situacao?: string) => api.get<{ events: HospitalEvent[]; last_24h: { total: number; errors: number; ignored: number; last_received: string | null; minutes_since_last: number | null } }>(
    "/hospital/eventos", { hospital: h, situacao }),
  actions: (h: string, situacao?: string) => api.get<{ actions: Action[]; counts: Record<string, number> }>("/hospital/acoes", { hospital: h, situacao }),
  checkAction: (h: string, id: number, situacao: "confirmado" | "dispensado", nota = "") =>
    api.post<Action>(`/hospital/acoes/${id}/conferir?hospital=${h}`, { situacao, nota }),
  demo: () => api.post<{ hospital: string; messages: number; errors: unknown[] }>("/hospital/demo"),
  advance: (minutos = 60) => api.post<{ messages: { event: string; status: string; detail: string; control: string }[] }>("/hospital/demo/avancar", { minutos }),
  network: () => api.get<{ hospitals: NetworkRow[]; totals: Record<string, Record<string, number>>; rule: string }>("/saude-rede"),
  publish: (h: string) => api.post(`/saude-rede/publicar?hospital=${h}`),
};

export const STATUS_COLORS: Record<Bed["status"], string> = {
  livre: "#239260",
  ocupado: "#3f3f46",
  higienizacao: "#bd6800",
  bloqueado: "#8a8a8a",
  reservado: "#2563eb",
};

export const ALERT_COLORS: Record<Alert["level"], string> = { critico: "#aa342b", atencao: "#bd6800", info: "#565656" };

export const ACTION_COLORS: Record<Action["status"], string> = {
  registrado: "#565656", pendente: "#bd6800", confirmado: "#239260", divergente: "#aa342b", dispensado: "#8a8a8a",
};

export const ACTION_LABELS: Record<string, string> = {
  reservar_leito: "Reserva de leito",
  cancelar_reserva: "Reserva cancelada",
  internar: "Internação registrada",
  transferir: "Transferência registrada",
  plano_alta: "Plano de alta",
  pendencia_criada: "Pendência criada",
  pendencia_concluida: "Pendência concluída",
  pendencia_cancelada: "Pendência cancelada",
  pendencia_aberta: "Pendência reaberta",
  regulacao_recebida: "Pedido da regulação recebido",
  regulacao_aceita: "Pedido da regulação aceito",
  regulacao_recusada: "Pedido da regulação recusado",
  regulacao_chegada: "Chegada do paciente regulado",
  cirurgia_agendada: "Cirurgia agendada",
  cirurgia_desmarcada: "Cirurgia desmarcada",
  fila_validada: "Validação da fila",
  escala_remanejada: "Remanejamento de escala",
  escala_falta: "Falta registrada",
  escala_presenca: "Presença registrada",
  leito_liberar: "Leito liberado",
  leito_higienizar: "Leito enviado para higienização",
  leito_bloquear: "Leito bloqueado",
  leito_desbloquear: "Leito desbloqueado",
  estrutura_salva: "Estrutura atualizada",
  retencao_aplicada: "Retenção aplicada",
  demonstracao_criada: "Demonstração criada",
};

export const pct = (v: number | null | undefined) => (v == null ? "—" : `${Math.round(v * 100)}%`);
export const hours = (v: number | null | undefined) => {
  if (v == null) return "—";
  if (v < 1) return `${Math.round(v * 60)} min`;
  if (v < 48) return `${v.toFixed(1).replace(".", ",")} h`;
  return `${Math.round(v / 24)} d`;
};
export const sexAge = (p: { sex: string; age: number | null }) =>
  [p.sex !== "U" ? p.sex : "", p.age != null ? `${p.age} a` : ""].filter(Boolean).join(" · ");
