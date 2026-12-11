import { useMemo } from "react";
import { Link } from "react-router-dom";
import { ArrowDownRight, ArrowUpRight, Play } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { fmt, fmtCompact, fmtDate, fmtDateTime, RISK_COLORS } from "../lib/format";
import type { RiskItem, Summary } from "../lib/types";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Page, Stat } from "../components/ui";
import { EChart, axisStyle } from "../components/EChart";
import MiniMap from "../components/MiniMap";
import Triage from "../components/Triage";

export default function CommandCenter() {
  const summary = useAsync(() => api.get<Summary>("/analytics/summary"), [], 60_000);
  const risks = useAsync(() => api.get<RiskItem[]>("/risk/ranking", { limit: 8 }), []);
  const news = useAsync(
    () => api.get<{ id: string; title: string; url: string; occurred_at: string }[]>("/events", { kind: "news", limit: 8 }),
    [],
  );

  const firesOption = useMemo(() => {
    const d = summary.data?.focos_por_uf ?? [];
    return {
      xAxis: { type: "category", data: d.map((x) => x.uf), ...axisStyle },
      yAxis: { type: "value", ...axisStyle },
      series: [{ type: "bar", data: d.map((x) => x.focos), itemStyle: { color: "#f97316", borderRadius: [4, 4, 0, 0] } }],
    };
  }, [summary.data]);

  const runPipeline = async () => {
    await api.post("/pipelines/run", {});
    setTimeout(summary.reload, 4000);
  };

  const s = summary.data;
  const empty = s && s.counts.observacoes === 0 && s.counts.eventos === 0;
  return (
    <Page
      title="Command Center"
      subtitle="Panorama estratégico do Brasil a partir de fontes públicas, atualizado no seu computador."
      actions={<Button variant="primary" onClick={runPipeline}><Play size={15} /> Atualizar todas as fontes</Button>}
    >
      <ErrorBox error={summary.error} />
      <Triage />
      {empty && (
        <div className="error-box" style={{ color: "#fde68a", background: "rgba(245,158,11,.08)", borderColor: "rgba(245,158,11,.35)" }}>
          A base pública ainda não tem dados coletados. Clique em <b>Atualizar todas as fontes</b> ou vá ao <Link to="/data">Data Hub</Link>.
        </div>
      )}
      {!s ? (
        <Loading />
      ) : (
        <>
          <div className="grid g4">
            {s.kpis.map((k) => (
              <Stat
                key={k.key}
                label={k.label}
                value={`${k.unit === "R$" ? "R$ " : ""}${k.key === "ibge.populacao" ? fmtCompact(k.value) : fmt(k.value)}${k.unit && k.unit !== "R$" && k.key !== "ibge.populacao" ? ` ${k.unit}` : ""}`}
                hint={
                  <span className="row gap-sm">
                    {k.delta != null && k.delta !== 0 && (k.delta > 0 ? <ArrowUpRight size={13} color="#f59e0b" /> : <ArrowDownRight size={13} color="#2dd4bf" />)}
                    {k.source} · {fmtDate(k.date)}
                  </span>
                }
              />
            ))}
            <Stat label="Focos de calor (7 dias)" value={fmtCompact(s.counts.focos_7d)} hint="INPE" accent="#f97316" />
            <Stat label="Sismos M4.5+ (30 dias)" value={fmtCompact(s.counts.sismos_30d)} hint="USGS · mundo" accent="#a78bfa" />
            <Stat label="Entidades na ontologia" value={fmtCompact(s.counts.entidades)} hint={`${fmtCompact(s.counts.relacoes)} relações`} accent="#e5e5e5" />
            <Stat label="Eventos monitorados" value={fmtCompact(s.counts.eventos)} hint={`${s.counts.eventos_naturais} naturais · ${s.counts.noticias} notícias`} accent="#f472b6" />
          </div>

          <div className="grid g-main">
            <Card title="Situação territorial" extra={<Link to="/geo">abrir Geo Intelligence →</Link>} pad={false}>
              <div style={{ height: 420 }}>
                <MiniMap />
              </div>
            </Card>
            <Card title="Ativos mais expostos" extra={<Link to="/scenarios">Scenario Lab →</Link>}>
              {risks.loading ? <Loading /> : !risks.data?.length ? <Empty>Sem ativos georreferenciados.</Empty> : (
                <div className="list">
                  {risks.data.map((r) => (
                    <div key={r.id} className="list-item">
                      <div className="stack" style={{ gap: 4, minWidth: 0 }}>
                        <Link to={`/entity/${encodeURIComponent(r.id)}`} className="ellipsis">{r.name}</Link>
                        <span className="muted small">{r.type} · {r.evidencias.focos_proximos} focos próximos</span>
                      </div>
                      <Badge color={RISK_COLORS[r.nivel]}>{fmt(r.score, 0)} · {r.nivel}</Badge>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>

          <div className="grid g2">
            <Card title="Focos de calor por UF — últimos 7 dias">
              {s.focos_por_uf.length ? <EChart option={firesOption} height={260} /> : <Empty>Rode o conector INPE no Data Hub.</Empty>}
            </Card>
            <Card title="Últimas coletas" extra={<Link to="/data">Data Hub →</Link>}>
              {s.ultimas_coletas.length === 0 ? <Empty>Nenhuma coleta executada ainda.</Empty> : (
                <div className="list">
                  {s.ultimas_coletas.map((c, i) => (
                    <div key={i} className="list-item">
                      <span>{c.connector}</span>
                      <span className="row gap">
                        <span className="muted small">{fmtDateTime(c.started_at)}</span>
                        <Badge color={c.status === "success" ? "#22c55e" : c.status === "error" ? "#ef4444" : "#eab308"}>{c.status}</Badge>
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>
          <Card title="Notícias recentes (GDELT)">
            {news.data?.length ? (
              <div className="list">
                {news.data.map((e) => (
                  <div key={e.id} className="list-item">
                    <a href={e.url} target="_blank" rel="noreferrer" className="ellipsis">{e.title}</a>
                    <span className="muted small">{fmtDate(e.occurred_at)}</span>
                  </div>
                ))}
              </div>
            ) : <Empty>Rode o conector GDELT para acompanhar notícias.</Empty>}
          </Card>
        </>
      )}
    </Page>
  );
}
