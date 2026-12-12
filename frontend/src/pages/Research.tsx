import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Archive, ArrowUpRight, Database, FileText, Globe, LibraryBig, TestTubes } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import type { Projects } from "../lib/cases";
import { fmtDate, fmtDateTime } from "../lib/format";
import { Button, Page, Empty, Loading, ErrorBox } from "../components/ui";
import {
  base,
  failure,
  path,
  material,
  money,
  type Props,
  type Entry,
  type Saved,
  type Listing,
  type Index,
  type Study,
  type Batch,
} from "../lib/research";
import PriceWorkbench from "./PriceWorkbench";
import PriceLab from "./PriceLab";
import "./research.css";

function Online({ project, catalog }: Props) {
  const redirect = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function fetchData(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    setBusy(true);
    setError("");
    try {
      const { id } = await api.post<Entry>(base(project.id) + "/lots", body);
      redirect(path(project.id) + "&lote=l" + id);
    } catch (err) {
      setError(failure(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="rs-panel rs-pad stack" onSubmit={fetchData}>
      <h2>Consultar materiais no Compras.gov.br</h2>
      <span>
        O servidor consulta a API oficial e salva o lote no projeto. Apenas o código, a UF, o período e os
        parâmetros de paginação são enviados.
      </span>
      <div className="rs-inputs">
        <label>
          Código CATMAT
          <input name="code" defaultValue="461889" pattern="[1-9][0-9]{0,8}" required inputMode="numeric" />
        </label>
        <label>
          UF da unidade
          <select name="uf" defaultValue="SP">
            {Object.keys(catalog.states).map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Compra a partir de
          <input required type="date" name="start" defaultValue="2026-01-01" />
        </label>
        <label>
          Data de corte
          <input required type="date" name="end" defaultValue="2026-09-30" />
        </label>
      </div>
      <ErrorBox error={error} />
      <div className="row gap wrap">
        <Button variant="primary" type="submit" disabled={busy}>
          {busy ? "Consultando…" : "Consultar e guardar lote"}
        </Button>
        <span>Até 366 dias e 1.500 registros. Resultados incompletos são rejeitados.</span>
      </div>
      <a href="https://dadosabertos.compras.gov.br/swagger-ui/index.html" target="_blank" rel="noreferrer">
        Documentação da API
      </a>
    </form>
  );
}

function Library({ project, lab, lots = false }: { project: number; lab: boolean; lots?: boolean }) {
  const [pages, setPages] = useState<number[]>([]);
  const before = pages.at(-1);
  const history = useAsync(
    () => api.get<Listing<Study>>(base(project) + "/history/" + (lots ? "lot" : "study"), { before }),
    [before, project, lots],
  );
  const list = history.data;
  return (
    <section className="rs-panel">
      <div className="rs-head">
        <h2>{lots ? "Lotes coletados" : "Memórias de cálculo"}</h2>
        <span>Projeto #{project}</span>
      </div>
      <ErrorBox error={history.error} />
      {history.loading && <Loading />}
      {list && list.items.length === 0 && (
        <div className="rs-pad stack">
          <p>
            {lots
              ? "O projeto ainda não tem consultas à API."
              : "Salve uma pesquisa no Núcleo para consultar, testar e comparar assistentes com os mesmos dados."}
          </p>
          <Link to={path(project)}>Abrir pesquisa de preços →</Link>
        </div>
      )}
      {list?.items.map((s) => (
        <Link
          className="rs-record"
          key={s.id}
          to={lots ? path(project) + "&lote=l" + s.id : path(project, s.id, lab)}
        >
          <div>
            <strong>
              #{s.id} · {material(s)}
            </strong>
            <small>
              {fmtDate(s.start)} a {fmtDate(s.end)} · {s.author} · {fmtDateTime(s.at)}
            </small>
          </div>
          {!lots && (
            <div>
              <b>{money(s.median)}</b>
              <small>
                {s.count} compras · {s.pack}
              </small>
            </div>
          )}
          <ArrowUpRight size={16} />
        </Link>
      ))}
      {(pages.length > 0 || list?.more) && (
        <div className="rs-pad row gap">
          <Button disabled={!before} onClick={() => setPages(pages.slice(0, -1))}>
            Mais recentes
          </Button>
          <Button
            disabled={!list?.more}
            onClick={() => list && setPages([...pages, list.items[list.items.length - 1].id])}
          >
            Mais antigas
          </Button>
        </div>
      )}
    </section>
  );
}

function Viewer({ project, catalog, study, lot, lab }: Props & { study: number; lot: string; lab: boolean }) {
  const root = base(project.id);
  const result = useAsync(
    () =>
      study
        ? api
            .get<Saved>(root + "/history/study/" + study)
            .then((saved) => ({ batch: saved.payload.batch, saved }))
        : api
            .get<Batch>(root + "/lots/" + encodeURIComponent(lot))
            .then((batch) => ({ batch, saved: undefined as Saved | undefined })),
    [study, lot, root],
  );
  const data = result.data;
  return (
    <>
      <ErrorBox error={result.error} />
      {result.loading && <Loading />}
      {data &&
        (lab && data.saved ? (
          <PriceLab project={project} catalog={catalog} saved={data.saved} />
        ) : (
          <PriceWorkbench
            project={project}
            catalog={catalog}
            batch={data.batch}
            saved={data.saved}
            lot={lot}
          />
        ))}
    </>
  );
}

function Desk({ project, catalog, lab }: Props & { lab: boolean }) {
  const [params] = useSearchParams();
  const study = Number(params.get("estudo") || 0);
  const lot = params.get("lote") || catalog.samples[0].key;
  const mode = lab && !study ? "historico" : params.get("aba") || "";
  const home = path(project.id, undefined, lab);
  const file = useRef<HTMLInputElement>(null);
  const [notice, notify] = useState("");
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  async function openCut(selected?: File) {
    if (!selected) return;
    setBusy(true);
    notify("");
    try {
      if (selected.size > 8192) throw Error();
      const x = JSON.parse(await selected.text());
      const local = catalog.samples.find((s) => s.key === x.source);
      if (
        x.format !== "mirante.precos/v1" ||
        Object.keys(x).length !== 6 ||
        !local ||
        !Number.isInteger(x.quantity) ||
        x.quantity < 1 ||
        x.quantity > 100000000 ||
        typeof x.city !== "string" ||
        typeof x.pack !== "string"
      )
        throw Error();
      if (local.fingerprint !== x.fingerprint) {
        notify("A edição deste recorte difere da referência instalada. A amostra anterior foi preservada.");
        return;
      }
      const data = await api.get<Batch>(base(project.id) + "/lots/" + local.key);
      if (!Object.hasOwn(data.packs, x.pack) || (x.city && !data.rows.some((row) => row.city === x.city)))
        throw Error();
      navigate(
        home +
          "&" +
          new URLSearchParams({
            lote: local.key,
            unidade: x.pack,
            cidade: x.city,
            qtd: String(x.quantity),
            edicao: x.fingerprint,
          }),
      );
      notify("Recorte aberto e recalculado no Núcleo. Confira as condições antes de salvar.");
    } catch {
      notify("Não foi possível abrir o recorte. Use o JSON de até 8 KB da demonstração de preços.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="research">
      <div className="rs-tabs">
        {!lab && (
          <Link aria-current={!mode && !study ? "page" : undefined} to={home}>
            <LibraryBig size={15} />
            Análise
          </Link>
        )}
        <Link
          aria-current={mode === "historico" ? "page" : undefined}
          to={lab ? home : home + "&aba=historico"}
        >
          <FileText size={15} />
          Memórias
        </Link>
        {!lab && (
          <Link aria-current={mode === "lotes" ? "page" : undefined} to={home + "&aba=lotes"}>
            <Archive size={15} />
            Lotes
          </Link>
        )}
        {!lab && project.can_edit && (
          <Link aria-current={mode === "coleta" ? "page" : undefined} to={home + "&aba=coleta"}>
            <Globe size={15} />
            Consulta online
          </Link>
        )}
        {!lab && (
          <>
            <input
              hidden
              type="file"
              ref={file}
              aria-label="Arquivo de recorte de preços"
              accept=".json"
              onChange={(e) => {
                openCut(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
            <Button small disabled={busy} onClick={() => file.current?.click()}>
              Abrir recorte
            </Button>
          </>
        )}
        {lab && <Link to={"/ia/avaliacoes?project=" + project.id}>Testar indicadores</Link>}
        <Link className="rs-accent" to={path(project.id, study, !lab)}>
          {lab ? <Database size={15} /> : <TestTubes size={15} />}
          {lab ? "Ver no Núcleo" : "Laboratório de IA"} <ArrowUpRight size={14} />
        </Link>
      </div>
      {notice && (
        <div className="rs-callout row gap spread" role="status">
          {notice}
          <Button small onClick={() => notify("")}>
            Fechar
          </Button>
        </div>
      )}
      {mode === "coleta" && project.can_edit ? (
        <Online project={project} catalog={catalog} />
      ) : mode === "historico" || mode === "lotes" ? (
        <Library key={mode} lots={mode === "lotes"} project={project.id} lab={lab} />
      ) : (
        <Viewer
          key={params.toString()}
          project={project}
          lab={lab}
          catalog={catalog}
          lot={lot}
          study={study}
        />
      )}
    </div>
  );
}

export default function Research({ lab = false }: { lab?: boolean }) {
  const available = useAsync(() => api.get<Projects>("/projects"));
  const [params, set] = useSearchParams();
  const projects = available.data?.projects || [];
  const selected = params.has("project")
    ? projects.find((p) => p.id === Number(params.get("project")))
    : projects[0];
  const index = useAsync(
    () => (selected ? api.get<Index>(base(selected.id)) : Promise.resolve(undefined)),
    [selected?.id],
  );
  return (
    <Page
      title={lab ? "Laboratório de IA" : "Pesquisa de preços"}
      subtitle={
        lab
          ? "Consulte uma memória de cálculo e teste a interpretação das perguntas em português."
          : "Materiais do Compras.gov.br · compare apresentações equivalentes e documente sua análise."
      }
      actions={
        <select
          aria-label="Projeto da pesquisa"
          value={selected?.id ?? ""}
          onChange={(e) => set({ project: e.target.value })}
        >
          {!selected && <option value="">Selecione o projeto</option>}
          {projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      }
    >
      <ErrorBox error={available.error || index.error} />
      {available.loading || index.loading ? (
        <Loading />
      ) : !selected ? (
        <Empty>Escolha um projeto disponível.</Empty>
      ) : (
        index.data && <Desk key={selected.id} project={selected} catalog={index.data} lab={lab} />
      )}
    </Page>
  );
}
