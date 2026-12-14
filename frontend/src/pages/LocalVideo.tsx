import { useEffect, useRef, useState } from "react";
import { Camera, FileVideo, Square, Undo2 } from "lucide-react";

function clock(t: number) {
  return [Math.floor(t / 3600), Math.floor(t / 60) % 60, Math.floor(t) % 60].map((n) => String(n).padStart(2, "0")).join(":");
}

/** Sessão efêmera. A câmera não é gravada. A contagem só existe para arquivos locais. */
export function LocalVideo() {
  const player = useRef<HTMLVideoElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const source = useRef<{ stream?: MediaStream; url?: string }>({});
  const request = useRef(0);
  const [mode, setMode] = useState<"idle" | "asking" | "live" | "file">("idle");
  const [name, setName] = useState("");
  const [events, setEvents] = useState<number[]>([]);
  const [error, setError] = useState("");
  const [ready, setReady] = useState(false);

  function release() {
    request.current++;
    source.current.stream?.getTracks().forEach((track) => track.stop());
    if (source.current.url) URL.revokeObjectURL(source.current.url);
    source.current = {};
    if (player.current) {
      player.current.pause();
      player.current.srcObject = null;
      player.current.removeAttribute("src");
      player.current.load();
    }
  }
  useEffect(() => release, []);
  function stop() {
    release();
    setReady(false); setName(""); setEvents([]); setError(""); setMode("idle");
  }
  async function start() {
    stop();
    const mine = request.current;
    setMode("asking");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      if (request.current !== mine || !player.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      source.current = { stream };
      setName(stream.getVideoTracks()[0].label);
      player.current.srcObject = stream;
      stream.getVideoTracks()[0].onended = () => {
        if (request.current === mine) { stop(); setError("A câmera foi desconectada."); }
      };
      await player.current.play();
      if (request.current === mine) setMode("live");
    } catch {
      if (request.current === mine) { stop(); setError("Sem acesso à câmera. Confira a permissão e a conexão segura."); }
    }
  }
  return <div className="obs-media">
    <section className="obs-stage">
      <div className="obs-actions">
        <b className={mode === "live" ? "obs-on" : ""}>{mode === "file" ? "Arquivo local" : mode === "live" ? "Ao vivo · câmera local"
          : mode === "asking" ? "Conectando câmera…" : "Vídeo local"}</b>
        <span>{name}</span>
        {mode !== "idle" && <button onClick={stop}><Square />Encerrar</button>}
      </div>
      <div className="obs-frame">
        <video ref={player} controls={mode === "file"} muted playsInline onLoadedData={() => setReady(true)}
          onError={() => { if (source.current.url) { stop(); setError("O navegador não conseguiu reproduzir este arquivo."); } }} />
        {mode === "idle" && <div className="obs-welcome"><FileVideo />
          <h2>Escolha uma fonte local</h2><p>Abra uma gravação ou permita que o navegador use a câmera deste dispositivo.</p></div>}
      </div>
      <div className="obs-under"><small>Sem envio de vídeo ao servidor. A sessão e as marcações terminam ao sair desta aba ou trocar de fonte.</small></div>
    </section>
    <aside className="obs-side">
      <h3>Fonte de vídeo</h3>
      <input ref={picker} type="file" accept="video/*" hidden onChange={(e) => {
        const file = e.target.files?.[0];
        if (!file || !player.current) return;
        stop();
        const url = URL.createObjectURL(file);
        source.current = { url };
        player.current.src = url;
        setName(file.name);
        setMode("file");
        e.target.value = "";
      }} />
      <button className="obs-primary" onClick={() => picker.current?.click()}><FileVideo />Abrir arquivo</button>
      <button onClick={start} disabled={mode === "asking" || mode === "live"}><Camera />Usar câmera local</button>
      {error && <p role="alert">{error}</p>}
      <p>A câmera usa só vídeo, com sua autorização. O Mirante não grava a transmissão.</p>
      <h3>Trânsito · revisão de arquivo</h3>
      <p>Contagem manual de passagens. Ao ver um veículo passar, marque o instante. Clique numa marcação para rever o trecho.</p>
      <strong className="obs-count">{events.length} <small>{events.length === 1 ? "marcação" : "marcações"}</small></strong>
      <div className="obs-row">
        <button className="obs-primary" disabled={mode !== "file" || !ready} onClick={() => {
          const t = player.current!.currentTime;
          setEvents((prev) => [t, ...prev]);
        }}>+ Marcar veículo</button>
        <button title="Desfazer última marcação" disabled={!events.length} onClick={() => setEvents(events.slice(1))}><Undo2 /></button>
      </div>
      {events.map((time, i) => <button key={events.length - i} onClick={() => {
        player.current!.pause();
        player.current!.currentTime = time;
      }}>#{events.length - i} · {clock(time)}</button>)}
    </aside>
  </div>;
}
