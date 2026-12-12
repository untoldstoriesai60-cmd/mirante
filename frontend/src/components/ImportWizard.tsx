import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Database, FileSpreadsheet, Globe, Upload } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { Button, Card, DataTable, ErrorBox } from "./ui";

const modes = [
  ["csv", "CSV", FileSpreadsheet], ["xlsx", "Excel", FileSpreadsheet],
  ["api", "API JSON", Globe], ["database", "Banco de dados", Database],
] as const;
type Mode = typeof modes[number][0];
interface Preview { columns: string[]; sample: string[][]; count: number; digest: string }
interface Published { id: number; indicator: string; entity: string; rows: number }

function encode(file: File) {
  return new Promise<string>((resolve, reject) => {
    if (file.size > 2097152) return reject(new Error("Arquivo acima de 2 MiB."));
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1]);
    reader.onerror = () => reject(new Error("Falha ao ler o arquivo."));
    reader.readAsDataURL(file);
  });
}

export default function ImportWizard() {
  const [kind, setKind] = useState<Mode>("csv");
  const sources = useAsync(() => api.get<{ api: string[]; database: string[] }>("/imports/sources"));
  const [source, setSource] = useState("");
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState<Preview>();
  const [fields, setFields] = useState({ date_column: "", value_column: "", entity_column: "" });
  const [key, setKey] = useState("");
  const [label, setLabel] = useState("");
  const [unit, setUnit] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Published>();
  const local = kind === "csv" || kind === "xlsx";
  const aliases = local ? [] : sources.data?.[kind] ?? [];

  function reset(mode: Mode) {
    setKind(mode);
    setPreview(undefined);
    setFile(undefined);
    setSource("");
    setError(undefined);
    setResult(undefined);
    setKey("");
    setLabel("");
    setUnit("");
  }

  async function send(publish: boolean) {
    setBusy(true);
    setError(undefined);
    try {
      const payload = { kind, source, content: local && file ? await encode(file) : "" };
      if (!publish) {
        const p = await api.post<Preview>("/imports/preview", payload);
        const match = (regex: RegExp) => p.columns.find((c) => regex.test(c.trim())) ?? "";
        setFields({ date_column: match(/^(data|date|dia)$/i), value_column: match(/^(valor|value)$/i),
          entity_column: match(/^(entidade|entity_id|uf)$/i) });
        setPreview(p);
      } else {
        const res = await api.post<Published>("/imports/publish", { ...payload, ...fields, digest: preview?.digest, key, label, unit });
        setResult(res);
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  if (result) {
    const query = new URLSearchParams({ indicator: result.indicator, entity: result.entity });
    return <Card title="Série publicada"><div className="stack">
      <strong>{result.indicator} · {result.rows} observações</strong>
      <div className="row gap wrap">
        <Link to={`/data?run=${result.id}`}>Conferir coleta #{result.id}</Link>
        <Link to={`/analytics?${query}`}>Abrir em Análise de séries</Link>
        <Link to={`/copilot?${query}`}>Consultar no Assistente</Link>
        <Link to={`/nucleo/linhagem?${query}`}>Ver linhagem</Link>
        <Button small onClick={() => reset(kind)}>Nova importação</Button>
      </div>
    </div></Card>;
  }

  return <div className="stack">
    <Card title="1 · Escolha a fonte da série">
      <div className="stack">
        <div className="row gap wrap">
          {modes.map(([mode, name, Icon]) => <Button key={mode} disabled={busy} variant={kind === mode ? "primary" : "default"}
            onClick={() => reset(mode)}><Icon size={15} />{name}</Button>)}
        </div>
        <span className="muted small">Use dados públicos ou agregados, sem informações pessoais. As séries ficam disponíveis para toda a instância.</span>
        {local ? <>
          <label>Arquivo {kind === "csv" ? "CSV em UTF-8, separado por vírgula ou ponto e vírgula" : "XLSX, primeira aba sem fórmulas"}
            <input key={kind} type="file" accept={`.${kind}`} disabled={busy} onChange={(e) => { setFile(e.target.files?.[0]); setPreview(undefined); }} />
          </label>
          <span className="small muted">Até 2 MiB, 5.000 linhas e 40 colunas. Use uma coluna de data, uma de valor e, opcionalmente, uma de UF ou entidade.</span>
        </> : <>
          <label>Fonte cadastrada no servidor
            <select disabled={busy} value={source} onChange={(e) => { setSource(e.target.value); setPreview(undefined); }}>
              <option value="">Selecione uma fonte</option>
              {aliases.map((a) => <option key={a}>{a}</option>)}
            </select>
          </label>
          {!aliases.length && !sources.loading && <span className="muted">Nenhuma conexão cadastrada. Configure {kind === "database" ? "MIRANTE_IMPORT_DATABASES" : "MIRANTE_IMPORT_APIS"} no servidor.</span>}
        </>}
        <div><Button onClick={() => send(false)} disabled={busy || (local ? !file : !source)}><ArrowRight size={14} />Gerar prévia</Button></div>
      </div>
    </Card>
    {preview && <Card title={`2 · Mapeie as colunas · ${preview.count} linhas`}>
      <div className="stack">
        <DataTable columns={preview.columns} rows={preview.sample} />
        <div className="grid g3">
          {(["date_column", "value_column", "entity_column"] as const).map((f, i) => <label key={f}>
            {["Data", "Valor numérico", "Entidade ou UF"][i]}
            <select value={fields[f]} onChange={(e) => setFields({ ...fields, [f]: e.target.value })}>
              <option value="">{f === "entity_column" ? "Brasil inteiro" : "Selecione a coluna"}</option>
              {preview.columns.map((col) => <option key={col}>{col}</option>)}
            </select>
          </label>)}
          <label>Identificador após local.<input placeholder="exemplo_vendas" maxLength={61} value={key} onChange={(e) => setKey(e.target.value)} /></label>
          <label>Nome do indicador<input value={label} maxLength={150} onChange={(e) => setLabel(e.target.value)} /></label>
          <label>Unidade<input placeholder="R$, %, MW…" value={unit} maxLength={40} onChange={(e) => setUnit(e.target.value)} /></label>
        </div>
        <span className="small muted">O identificador deve começar com letra minúscula e aceitar apenas letras sem acentos, números e sublinhado. Ao repetir a série, o valor da mesma data e entidade será atualizado com histórico.</span>
        <div><Button variant="primary" onClick={() => send(true)}
          disabled={busy || !/^[a-z][a-z0-9_]{0,60}$/.test(key) || !label.trim() || !fields.date_column || !fields.value_column}>
          <Upload size={15} /> Publicar série
        </Button></div>
      </div>
    </Card>}
    <ErrorBox error={error ?? sources.error} />
    {busy && <span role="status">Conferindo dados…</span>}
  </div>;
}
