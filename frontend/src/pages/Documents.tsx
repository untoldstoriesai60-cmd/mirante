import { useEffect, useMemo, useRef, useState } from "react";
import { FileSearch, Sparkles } from "lucide-react";
import { getDocument, GlobalWorkerOptions } from "pdfjs-dist";
import worker from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { api } from "../lib/api";
import { useCanAnalyze } from "../lib/hooks";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Page } from "../components/ui";
import "./studio.css";

GlobalWorkerOptions.workerSrc = worker;
type Passage = { page: number; text: string };
type Answer = { answer: string; quote: string; page: number; model: string };
const lower = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
const common = new Set([
  "qual",
  "quais",
  "quem",
  "das",
  "dos",
  "que",
  "por",
  "para",
  "uma",
  "uns",
  "essa",
  "esse",
  "com",
  "nas",
  "nos",
  "onde",
  "quando",
  "como",
  "tem",
  "aos",
  "ser",
]);
function search(pages: string[], question: string) {
  const tokens = Array.from(new Set(lower(question).match(/[a-z0-9]{2,}/g) ?? [])).filter((t) => !common.has(t));
  if (!tokens.length) return [];
  const exact = lower(question.trim());
  const matches: (Passage & { score: number })[] = [];
  pages.forEach((text, i) => {
    const normalized = lower(text);
    if (text.length < 10) return;
    let best = 0,
      pos = 0;
    for (let j = 0; j < normalized.length; j += 500) {
      const piece = normalized.slice(j, j + 1000);
      const score =
        tokens.reduce((n, t) => n + Number(piece.includes(t)), 0) + (piece.includes(exact) ? tokens.length : 0);
      if (score > best) {
        best = score;
        pos = j;
      }
    }
    if (best) matches.push({ page: i + 1, text: text.slice(pos, pos + 1000), score: best });
  });
  return matches.sort((a, b) => b.score - a.score || a.page - b.page).slice(0, 6);
}

export default function Documents() {
  const analyst = useCanAnalyze();
  const [name, setName] = useState("");
  const [pages, setPages] = useState<string[]>([]);
  const [question, setQuestion] = useState("");
  const [query, setQuery] = useState("");
  const [answer, setAnswer] = useState<Answer>();
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState(0);
  const [enabled, setEnabled] = useState<number[]>([]);
  const task = useRef<ReturnType<typeof getDocument> | null>(null);
  const hits = useMemo(() => search(pages, query), [pages, query]);
  useEffect(
    () => () => {
      void task.current?.destroy();
    },
    [],
  );

  async function read(file: File) {
    setPages([]);
    setName("");
    setError("");
    setAnswer(undefined);
    setQuery("");
    setQuestion("");
    setPage(0);
    if (file.size > 12 * 1024 * 1024) return setError("Escolha um PDF de até 12 MB.");
    setProgress("Lendo arquivo no navegador…");
    try {
      const content = new Uint8Array(await file.arrayBuffer());
      const loading = getDocument({ data: content, useWorkerFetch: false, useSystemFonts: true, useWasm: false });
      task.current = loading;
      const pdf = await loading.promise;
      if (pdf.numPages > 300) throw new Error("Divida o PDF em arquivos de até 300 páginas.");
      const result: string[] = [];
      let chars = 0;
      for (let n = 1; n <= pdf.numPages; n++) {
        setProgress("Extraindo página " + n + " de " + pdf.numPages + "…");
        const p = await pdf.getPage(n);
        const text = (await p.getTextContent()).items
          .map((t) => ("str" in t ? t.str : ""))
          .join(" ")
          .replace(/\s+/g, " ")
          .trim();
        chars += text.length;
        if (chars > 3000000) throw new Error("Texto muito extenso. Divida o arquivo.");
        result.push(text);
        p.cleanup();
      }
      if (!result.some((t) => t.length >= 10))
        throw new Error("PDF sem texto pesquisável. Faça OCR antes de importar.");
      setPages(result);
      setName(file.name);
    } catch (e) {
      setError(
        e instanceof Error && /^(Divida|Texto muito|PDF sem)/.test(e.message)
          ? e.message
          : "Não foi possível abrir o PDF. Confira o formato e se há senha.",
      );
    } finally {
      setProgress("");
      void task.current?.destroy();
      task.current = null;
    }
  }

  async function ask() {
    setBusy(true);
    setError("");
    setAnswer(undefined);
    try {
      const passages = hits.filter((h) => enabled.includes(h.page)).map(({ page, text }) => ({ page, text }));
      setAnswer(await api.post<Answer>("/ai/document", { question: query, passages }));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Page title="Leitor de PDF" subtitle="Localize evidências no documento e confira a página de cada citação.">
      <Card
        title={
          <span className="row gap">
            <FileSearch size={17} />
            Documento local
          </span>
        }
        extra={pages.length > 0 && <Badge>{pages.length} páginas</Badge>}
      >
        <div className="stack">
          <label>
            Escolha um PDF com texto
            <input
              disabled={!!progress || busy}
              type="file"
              accept=".pdf,application/pdf"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) void read(file);
                e.target.value = "";
              }}
            />
          </label>
          <span className="small muted">
            Até 12 MB e 300 páginas. O PDF fica na memória deste navegador. Imagens digitalizadas precisam de OCR
            prévio.
          </span>
          {progress && <Loading label={progress} />}
          {pages.length > 0 && (
            <>
              <strong>
                {name} · {pages.filter((t) => t.length >= 10).length} páginas com texto
              </strong>
              <form
                className="row gap wrap studio-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  setQuery(question.trim());
                  setAnswer(undefined);
                  setError("");
                  setPage(0);
                  setEnabled(search(pages, question.trim()).map((h) => h.page));
                }}
              >
                <input
                  className="grow"
                  aria-label="Pergunta ao PDF"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ex. Qual o prazo para atender chamados?"
                  maxLength={500}
                  disabled={busy}
                />
                <Button type="submit" disabled={busy || question.trim().length < 3} variant="primary">
                  Buscar trechos
                </Button>
              </form>
            </>
          )}
        </div>
      </Card>
      <ErrorBox error={error} />
      {query && !hits.length && <Empty>Nenhum trecho encontrado. Tente termos do documento.</Empty>}
      {query && !!hits.length && (
        <div className="grid g2">
          <div className="stack">
            <Card title="Trechos encontrados" extra={<Badge>Até 6 páginas</Badge>}>
              <div className="stack">
                {hits.map((h) => (
                  <div className="delta" key={h.page}>
                    <div className="row spread wrap gap">
                      {analyst && (
                        <label className="inline">
                          <input
                            type="checkbox"
                            checked={enabled.includes(h.page)}
                            disabled={busy}
                            onChange={(e) => {
                              setAnswer(undefined);
                              setEnabled(
                                e.target.checked ? [...enabled, h.page] : enabled.filter((p) => p !== h.page),
                              );
                            }}
                          />
                          Incluir na IA
                        </label>
                      )}
                      <Button small onClick={() => setPage(h.page)}>
                        Página {h.page}
                      </Button>
                    </div>
                    <p className="excerpt">{h.text}</p>
                  </div>
                ))}
              </div>
            </Card>
          </div>
          <div className="stack">
            {analyst && (
              <Card title="Análise opcional">
                <div className="stack">
                  <span>“{query}”</span>
                  <span className="small muted">
                    Só a pergunta e os trechos marcados seguem ao servidor do Mirante e ao Ollama configurado, que
                    pode ser remoto. Desmarque os trechos com dados sensíveis antes de enviar.
                  </span>
                  <Button
                    variant="primary"
                    disabled={busy || !enabled.length || question.trim() !== query}
                    onClick={ask}
                  >
                    <Sparkles size={15} />
                    {busy
                      ? "Analisando…"
                      : "Consultar IA com " + enabled.length + (enabled.length === 1 ? " trecho" : " trechos")}
                  </Button>
                  {answer && (
                    <>
                      <strong>{answer.answer}</strong>
                      <blockquote>{answer.quote}</blockquote>
                      <Button onClick={() => setPage(answer.page)}>Conferir página {answer.page}</Button>
                      <span className="small muted">
                        {answer.model} · Verificamos a correspondência textual. Revise a interpretação.
                      </span>
                    </>
                  )}
                </div>
              </Card>
            )}
            <Card title={page ? "Página " + page : "Conferência"}>
              {page ? (
                <div className="stack">
                  <div className="row gap">
                    <Button small disabled={page <= 1} onClick={() => setPage(page - 1)}>
                      Anterior
                    </Button>
                    <Button small disabled={page >= pages.length} onClick={() => setPage(page + 1)}>
                      Próxima
                    </Button>
                  </div>
                  <div className="excerpt">{pages[page - 1] || "Sem texto."}</div>
                </div>
              ) : (
                <span className="muted">Escolha uma página à esquerda para consultar o texto completo.</span>
              )}
            </Card>
          </div>
        </div>
      )}
    </Page>
  );
}
