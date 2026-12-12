const nf = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });
const compact = new Intl.NumberFormat("pt-BR", { notation: "compact", maximumFractionDigits: 1 });

export const fmt = (v: number | null | undefined, digits = 2) =>
  v === null || v === undefined || Number.isNaN(v)
    ? "—"
    : new Intl.NumberFormat("pt-BR", { maximumFractionDigits: digits }).format(v);
export const fmtCompact = (v: number | null | undefined) => (v == null ? "—" : compact.format(v));
export const fmtBRL = (v: number) => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
export const fmtInt = (v: number | null | undefined) => (v == null ? "—" : nf.format(Math.round(v)));
export const fmtDate = (iso?: string | null) => (iso ? new Date(/^\d{4}-\d\d-\d\d$/.test(iso) ? iso + "T00:00:00" : iso).toLocaleDateString("pt-BR") : "—");
export const fmtDateTime = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : "—";

export const RISK_COLORS: Record<string, string> = {
  baixo: "#22c55e",
  moderado: "#eab308",
  alto: "#f97316",
  "crítico": "#ef4444",
};

export const EVENT_LABELS: Record<string, string> = {
  bid: "Pregões eletrônicos",
  procurement: "Boletim do PNCP",
  holiday: "Feriado nacional",
  fire: "Focos de calor",
  earthquake: "Terremotos",
  natural_event: "Eventos naturais",
  news: "Notícias",
};
