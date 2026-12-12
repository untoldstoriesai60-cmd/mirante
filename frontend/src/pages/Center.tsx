import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowUpRight, Download, Lock, RefreshCw, ShieldCheck } from "lucide-react";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Page, Stat } from "../components/ui";
import { api } from "../lib/api";
import { AUTH_ENABLED } from "../lib/auth";
import type { Project, Projects } from "../lib/cases";
import {planPath, type Agenda} from "../lib/plans";
import { fmtDate, fmtDateTime } from "../lib/format";
import { useAsync } from "../lib/hooks";
import { download } from "../lib/solutions";
import "./studio.css";

const sources = [
  ["casos_abertos", "Casos em aberto", "Atlas", "/atlas", "#72acff"],
  ["alertas_abertos", "Alertas sem decisão", "Monitores", "/nucleo/monitores", "#e5b26e"],
  ["fluxos_pendentes", "Fluxos para aprovar", "Workflow Studio", "/workflows", "#bd9bff"],
  ["unidades_em_deficit", "Unidades em déficit", "Soluções setoriais", "/solucoes", "#63dac8"],
] as const;
type Metrics = Record<(typeof sources)[number][0], number>;
const statuses = { pending: "Em revisão", rejected: "Recusado", published: "Publicado" };
const actions = { approve: "Aprovou", reject: "Recusou", comment: "Comentou" };
interface Item {
  id: string;
  title: string;
  text: string;
  purpose: string;
  private?: string;
  owner: string;
  access: "restricted" | "team";
  readers?: string[];
  status: keyof typeof statuses;
  ai: boolean;
  review: boolean;
  created: string;
  expires: string;
  version: number;
  metrics: Metrics;
  comments: { author: string; at: string; action: keyof typeof actions; note: string }[];
}
interface Board {
  plans: Agenda;
  items: Item[];
  at: string;
  metrics: Metrics;
  signed: boolean;
  invalid?: number;
  expired?: number;
}
type Run = (fn: () => Promise<void>) => Promise<void>;
interface Controls {
  path: string;
  run: Run;
  busy: boolean;
}

function Composer({ path, run, busy }: Controls) {
  const [ai, setAI] = useState(false);
  const [restricted, setRestricted] = useState(false);
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form);
    const readers = String(data.get("readers") ?? "")
      .split(",")
      .map((v) => v.trim())
      .filter(Boolean);
    void run(async () => {
      await api.post(path, { ...Object.fromEntries(data), days: Number(data.get("days")), readers, ai });
      form.reset();
      setAI(false);
      setRestricted(false);
    });
  }
  return (
    <Card title="Novo informe">
      <form className="studio-form stack" onSubmit={submit} autoComplete="off">
        <label>
          Título
          <input name="title" required minLength={2} maxLength={130} placeholder="Passagem de turno" />
        </label>
        <label>
          Finalidade
          <input
            name="purpose"
            required
            minLength={4}
            maxLength={220}
            placeholder="Coordenar a equipe de plantão"
          />
        </label>
        <label className="inline">
          <input type="checkbox" checked={ai} onChange={(e) => setAI(e.target.checked)} />
          Gerar minuta com IA
        </label>
        {ai ? (
          <div className="delta">
            Só os quatro totais vão para o modelo. Outro analista autorizado precisa aprovar a minuta.
            {!AUTH_ENABLED && " No modo individual, a minuta ficará pendente."}
          </div>
        ) : (
          <label>
            Mensagem
            <textarea name="text" rows={3} maxLength={3000} required placeholder="O que a equipe precisa saber?" />
          </label>
        )}
        <div className="grid g2">
          <label>
            Acesso
            <select
              name="access"
              value={restricted ? "restricted" : "team"}
              onChange={(e) => setRestricted(e.target.value === "restricted")}
            >
              <option value="team">Projeto</option>
              <option value="restricted">Restrito</option>
            </select>
          </label>
          <label>
            Validade em dias
            <input name="days" type="number" min={1} max={365} required defaultValue={7} />
          </label>
        </div>
        {restricted && (
          <label>
            Usuários do projeto, separados por vírgula
            <input name="readers" required={ai} placeholder="ana, rui" />O autor e os administradores sempre têm
            acesso.{ai && " Inclua um analista para a revisão."}
          </label>
        )}
        <label>
          Nota reservada ao autor e à administração
          <textarea name="private" maxLength={1000} rows={2} placeholder="Opcional" />
        </label>
        <span className="small muted">
          Evite dados pessoais ou sigilosos. A nota é armazenada no banco sem criptografia de campo.
        </span>
        <Button variant="primary" type="submit" disabled={busy}>
          {ai ? "Enviar para revisão" : "Publicar informe"}
        </Button>
      </form>
    </Card>
  );
}

function Report({ item, editable, path, busy, run }: Controls & { item: Item; editable: boolean }) {
  const [note, setNote] = useState("");
  function act(action: keyof typeof actions) {
    void run(async () => {
      await api.post(path + "/" + item.id + "/actions", { version: item.version, action, note });
      setNote("");
    });
  }
  return (
    <article className="stack watch-item">
      <div className="row wrap gap">
        <Badge color={item.status === "published" ? "#63dac8" : "#e5b26e"}>{statuses[item.status]}</Badge>
        {item.ai && <Badge>Texto de IA</Badge>}
        {item.access === "restricted" ? (
          <span className="row gap-sm small">
            <Lock size={12} />
            Restrito
          </span>
        ) : (
          <span className="small muted">Projeto</span>
        )}
        <span className="muted small">
          {item.owner} · {fmtDateTime(item.created)} · v{item.version}
        </span>
      </div>
      <h3>{item.title}</h3>
      <div className="muted small">
        {item.purpose} · Expira em {fmtDateTime(item.expires)}
      </div>
      <p className="excerpt">{item.text}</p>
      {item.readers?.length ? <div className="small">Leitores adicionais · {item.readers.join(", ")}</div> : null}
      {item.private && (
        <details>
          <summary>Nota reservada</summary>
          <p className="excerpt">{item.private}</p>
        </details>
      )}
      <details open={item.review}>
        <summary className="small">Totais na criação</summary>
        <div className="delta">
          {sources.map(([key, label]) => (
            <span key={key}>
              {label} · {item.metrics[key]}
            </span>
          ))}
        </div>
      </details>
      {item.comments.map((c, i) => (
        <div className="delta" key={i}>
          <small>
            {c.author} · {actions[c.action]} em {fmtDateTime(c.at)}
          </small>
          {c.note}
        </div>
      ))}
      {editable && (item.review || item.status === "published") && (
        <>
          <label>
            {item.review ? "Justificativa da decisão" : "Comentário"}
            <textarea rows={2} value={note} maxLength={600} onChange={(e) => setNote(e.target.value)} />
          </label>
          <div className="row wrap gap">
            {item.review ? (
              <>
                <Button variant="primary" onClick={() => act("approve")} disabled={busy || !note.trim()}>
                  Aprovar e publicar
                </Button>
                <Button variant="danger" onClick={() => act("reject")} disabled={busy || !note.trim()}>
                  Recusar
                </Button>
              </>
            ) : (
              <Button onClick={() => act("comment")} disabled={busy || !note.trim()}>
                Comentar
              </Button>
            )}
          </div>
        </>
      )}
    </article>
  );
}

function Room({ project, admin }: { project: Project; admin: boolean }) {
  const path = "/projects/" + project.id + "/center";
  const { data, error, reload, loading } = useAsync(() => api.get<Board>(path), [path], 15000);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string>();
  const [onlyReview, setReview] = useState(false);
  const run: Run = async (fn) => {
    setBusy(true);
    setFailure(undefined);
    try {
      await fn();
    } catch (e) {
      setFailure(String(e));
    } finally {
      await reload();
      setBusy(false);
    }
  };
  if (error)
    return (
      <>
        <ErrorBox error={error} />
        <Button onClick={reload}>Tentar novamente</Button>
      </>
    );
  if (!data) return <Loading />;
  const visible = data.items.filter((i) => !onlyReview || i.review);
  const controls = { path, run, busy };
  return (
    <div className="studio stack">
      <div className="grid g4">
        {sources.map(([key, label, target, url, color]) => (
          <Stat
            key={key}
            label={label}
            value={data.metrics[key]}
            accent={color}
            hint={
              <Link className="row gap-sm" to={url + "?project=" + project.id}>
                {target}
                <ArrowUpRight size={13} />
              </Link>
            }
          />
        ))}
      </div>
      <div className="row gap spread wrap">
        <div className="row gap wrap small muted">
          {project.demo && <Badge>Demonstração</Badge>}Atualizado em {fmtDateTime(data.at)} · A cada 15 s
        </div>
        <Button small disabled={loading || busy} onClick={reload}>
          <RefreshCw size={14} />
          Atualizar
        </Button>
      </div>
      {!AUTH_ENABLED && (
        <div className="delta">
          Modo individual. Todos que acessam esta instalação usam a mesma conta de administrador. Só use dados de
          demonstração.
        </div>
      )}
      <ErrorBox error={failure} />
      <ErrorBox
        error={
          data.invalid
            ? data.invalid +
              " informe(s) ocultos por falha de integridade. Confira a chave e os recibos antes de prosseguir."
            : undefined
        }
      />
      <div className={project.can_edit ? "studio-grid" : "stack"}>
        {project.can_edit && <Composer {...controls} />}
        <div className="stack">
          <Card
            title="Informes da equipe"
            extra={
              project.can_edit && (
                <label className="inline">
                  <input type="checkbox" checked={onlyReview} onChange={(e) => setReview(e.target.checked)} />
                  Para minha revisão ({data.items.filter((i) => i.review).length})
                </label>
              )
            }
          >
            {visible.length ? (
              visible.map((item) => <Report key={item.id} item={item} editable={project.can_edit} {...controls} />)
            ) : (
              <Empty>
                {onlyReview
                  ? "Nenhuma minuta aguarda sua decisão."
                  : "Nenhum informe disponível para você neste projeto."}
              </Empty>
            )}
          </Card>
          <Card title="Próximos prazos" extra={<Link to={planPath(project.id)}>Plano de ação · {data.plans.counts.late} em atraso</Link>}>
            <div className="stack">
              {data.plans.upcoming.map(row=><div key={row.id} className="row gap spread wrap">
                <Link to={planPath(project.id,row.id)}>#{row.id} · {row.title}</Link>
                <span className="muted small" style={row.late?{color:"#ffab80"}:{}}>{row.assignee} · {fmtDate(row.due)}</span>
              </div>)}
              {!data.plans.upcoming.length&&<span className="small muted">Nenhuma ação em aberto.</span>}
            </div>
          </Card>
          {admin && (
            <Card
              title={
                <span className="row gap-sm">
                  <ShieldCheck size={16} />
                  Integridade e retenção
                </span>
              }
            >
              <div className="stack">
                <span className="muted small">
                  {data.signed
                    ? "Histórico autenticado com HMAC-SHA256."
                    : "SHA-256 sem chave. Este modo detecta falhas acidentais."}{" "}
                  Guarde os recibos fora desta instalação. Eles incluem usuários e horários.
                </span>
                <div className="row gap wrap">
                  <Button
                    disabled={busy}
                    onClick={() =>
                      run(async () =>
                        download(
                          "recibos-" + project.id + ".json",
                          JSON.stringify(await api.get(path + "/receipts"), null, 2),
                        ),
                      )
                    }
                  >
                    <Download size={15} />
                    Exportar recibos
                  </Button>
                  <Button
                    variant="danger"
                    disabled={busy || !data.expired}
                    onClick={() => {
                      if (
                        confirm(
                          "Eliminar permanentemente o conteúdo de todos os informes vencidos deste projeto? O histórico de ações será mantido.",
                        )
                      )
                        void run(async () => {
                          await api.post(path + "/purge");
                        });
                    }}
                  >
                    Eliminar vencidos ({data.expired})
                  </Button>
                </div>
              </div>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

export default function Center() {
  const [params, setParams] = useSearchParams();
  const { data, error, loading } = useAsync(() => api.get<Projects>("/projects"));
  const list = data?.projects ?? [];
  const project = params.has("project") ? list.find((p) => p.id === Number(params.get("project"))) : list[0];
  return (
    <Page
      title="Centro de operações"
      subtitle="Acompanhe pendências do projeto e compartilhe a passagem de turno."
      actions={
        !!list.length && (
          <select
            aria-label="Projeto"
            value={project?.id ?? ""}
            onChange={(e) => setParams({ project: e.target.value })}
          >
            {!project && <option value="">Escolha um projeto</option>}
            {list.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        )
      }
    >
      {error ? (
        <ErrorBox error={error} />
      ) : loading ? (
        <Loading />
      ) : project && data ? (
        <Room key={project.id} project={project} admin={data.admin} />
      ) : (
        <Empty>Escolha um projeto disponível.</Empty>
      )}
    </Page>
  );
}
