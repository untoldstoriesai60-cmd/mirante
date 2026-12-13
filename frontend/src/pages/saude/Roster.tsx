import { useEffect, useState } from "react";
import { ArrowRightLeft, UserX } from "lucide-react";
import { Badge, Button, Card, ErrorBox, Loading } from "../../components/ui";
import { useAsync } from "../../lib/hooks";
import { type ShiftStaff, errorMessage, hospitalApi } from "../../lib/hospital";
import HospitalFrame, { useHosp } from "./Frame";

export default function RosterPage() {
  return (
    <HospitalFrame title="Escala de enfermagem"
      subtitle="Profissionais escalados por unidade e turno, comparados com o dimensionamento do Parecer Normativo Cofen nº 1/2024 calculado pelo censo atual.">
      <RosterBody />
    </HospitalFrame>
  );
}

const LEVEL_LABEL: Record<string, string> = { minimo: "mínimo", intermediario: "intermediário", alta_dependencia: "alta dependência", semi_intensivo: "semi-intensivo", intensivo: "intensivo" };

function RosterBody() {
  const { code, tick } = useHosp();
  const { data, error, reload } = useAsync(() => hospitalApi.roster(code), [code, tick]);
  const [cell, setCell] = useState<{ day: string; shift: string }>();
  useEffect(() => { if (data && !cell) setCell(data.current); }, [data, cell]);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const days = [...new Set(data.units[0]?.cells.map((c) => c.day) ?? [])];
  return (
    <div className="stack">
      <Card title="Semana" extra={<span className="muted small">{data.note}</span>}>
        <div className="table-wrap">
          <table className="roster">
            <thead>
              <tr><th rowSpan={2}>Unidade</th><th rowSpan={2}>Necessário por turno</th>
                {days.map((d) => <th key={d} colSpan={2}>{new Date(d + "T12:00:00").toLocaleDateString("pt-BR", { weekday: "short", day: "2-digit" })}</th>)}</tr>
              <tr>{days.flatMap((d) => ["D", "N"].map((s) => <th key={d + s} className="small">{s === "D" ? "dia" : "noite"}</th>))}</tr>
            </thead>
            <tbody>
              {data.units.map((u) => (
                <tr key={u.unit_id}>
                  <td><strong>{u.name}</strong></td>
                  <td className="small" title={u.need.method}>
                    {u.need.total == null ? <span className="muted">fora do método</span> : (
                      <>{u.need.nurses} enf. + {u.need.techs} téc.
                        {u.need.hours != null && u.need.hours > 0 && <div className="muted">{u.need.patients} pac. · {u.need.hours} h/24 h{u.need.dominant ? ` · ${LEVEL_LABEL[u.need.dominant]}` : ""}</div>}
                      </>)}
                  </td>
                  {u.cells.map((c) => {
                    const gap = c.total_gap;
                    const cls = gap == null ? "" : gap < 0 || (c.nurse_gap ?? 0) < 0 ? "short" : gap > 1 ? "over" : "ok";
                    const on = cell?.day === c.day && cell?.shift === c.shift;
                    return (
                      <td key={c.day + c.shift} className={`rcell ${cls} ${c.current ? "now" : ""} ${on ? "on" : ""}`}>
                        <button onClick={() => setCell({ day: c.day, shift: c.shift })} title={gap == null ? "" : `diferença: ${gap > 0 ? "+" : ""}${gap}`}>
                          {c.nurses}/{c.techs}
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted small">Células: enfermeiros/técnicos escalados. Vermelho: abaixo do necessário; azul: sobra de 2 ou mais. PS e recuperação pós-anestésica são unidades
          especiais (fora do sistema de classificação de pacientes) e usam a equipe mínima definida pelo hospital.</p>
      </Card>
      {cell && <ShiftPanel key={cell.day + cell.shift} day={cell.day} shift={cell.shift} units={data.units} onChange={reload} />}
    </div>
  );
}

function ShiftPanel({ day, shift, units, onChange }: { day: string; shift: string; units: { unit_id: string; name: string }[]; onChange: () => void }) {
  const { code, canAct } = useHosp();
  const [data, setData] = useState<ShiftStaff>();
  const [error, setError] = useState<string>();
  const load = () => hospitalApi.shift(code, day, shift).then(setData).catch((e) => setError(errorMessage(e)));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [code, day, shift]);
  const run = async (fn: () => Promise<unknown>) => {
    setError(undefined);
    try {
      await fn();
      await load();
      onChange();
    } catch (e) {
      setError(errorMessage(e));
    }
  };
  const name = (id: string) => units.find((u) => u.unit_id === id)?.name ?? id;
  return (
    <div className="grid g2">
      <Card title={`Remanejamentos sugeridos · ${new Date(day + "T12:00:00").toLocaleDateString("pt-BR")} ${shift === "D" ? "dia" : "noite"}`}>
        <ErrorBox error={error} />
        {!data ? <Loading /> : (
          <>
            {data.moves.length === 0 && <p className="muted">Nenhum remanejamento necessário.</p>}
            <ul className="list">
              {data.moves.map((m) => (
                <li key={m.shift_id} className="list-item">
                  <span className="grow"><strong>{m.name}</strong> ({m.role}) · {m.from_unit} → {m.to_unit}<div className="muted small">{m.reason}</div></span>
                  {canAct && <Button small onClick={() => run(() => hospitalApi.moveShift(code, m.shift_id, m.to_unit_id))}><ArrowRightLeft size={13} /> Remanejar</Button>}
                </li>
              ))}
            </ul>
            {data.unmet.length > 0 && (
              <p className="small warn">Sem cobertura interna: {data.unmet.map((u) => `${u.unit} (${u.role})`).join(", ")}. Acione banco de horas ou plantão extra.</p>
            )}
            <p className="muted small">{data.rule}</p>
          </>
        )}
      </Card>
      <Card title="Equipe do turno">
        {!data ? <Loading /> : (
          <div className="table-wrap" style={{ maxHeight: 420 }}>
            <table>
              <thead><tr><th>Profissional</th><th>Função</th><th>Unidade</th><th /></tr></thead>
              <tbody>
                {data.staff.map((s) => (
                  <tr key={s.id} className={s.status === "falta" ? "muted" : ""}>
                    <td>{s.name}</td>
                    <td>{s.role}</td>
                    <td>{name(s.unit_id)}{s.home_unit_id !== s.unit_id && <Badge color="#2563eb">de {name(s.home_unit_id)}</Badge>}</td>
                    <td>{canAct && (s.status === "falta"
                      ? <Button small variant="ghost" onClick={() => run(() => hospitalApi.absence(code, s.id, false))}>Presente</Button>
                      : <Button small variant="ghost" onClick={() => run(() => hospitalApi.absence(code, s.id, true))}><UserX size={12} /> Falta</Button>)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
