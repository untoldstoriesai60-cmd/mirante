import { reasons, hour, blank, validate, simulate } from "./motor.js";
import { terrain, drawValley } from "./vale.js";

const paths = {
  home: "M3 10 12 3l9 7v10H3ZM9 20v-7h6v7",
  back: "M6 5v14m13-14L9 12l10 7Z",
  next: "M18 5v14M5 5l10 7-10 7Z",
  play: "M6 4v16l14-8Z",
  pause: "M8 4v16M16 4v16",
  down: "M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4",
  up: "M12 15V3M7 8l5-5 5 5M4 16v4h16v-4",
  layers: "m3 7 9-4 9 4-9 4ZM3 12l9 4 9-4M3 17l9 4 9-4",
  plus: "M5 12h14M12 5v14",
  minus: "M5 12h14",
  reset: "M3 9V4h5M16 4h5v5M21 15v5h-5M8 20H3v-5",
  info: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20M12 11v6m0-10v.5",
  wave: "M2 8q2-3 5 0t5 0 5 0 5 0M2 14q2-3 5 0t5 0 5 0 5 0",
  focus: "M4 4h16v16H4ZM4 15l5-5 4 4 3-3 4 4",
  check: "m4 12 5 5L20 6",
  file: "M5 2h10l4 4v16H5ZM9 11h6M9 16h6",
  note: "M3 5h18v12H9l-5 4v-4H3ZM8 9h8M8 13h5",
  box: "M12 2 3 7v10l9 5 9-5V7ZM3 7l9 5 9-5M12 12v10M8 5l9 4",
};
const icon = (k) =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[k]}"/></svg>`;
const button = (id, label, glyph, extra = "") =>
  `<button data-act="${id}" title="${label}" aria-label="${label}" ${extra}>${icon(glyph)}</button>`;
const tag = (t, enabled) => (enabled ? " " + t : "");
const missing = (r) => r.gap === null;
const state = (r) => (missing(r) ? "partial" : r.gap || r.missing ? "deficit" : "safe");
const statusText = (r) => (missing(r) ? "Sem contagem" : r.gap || r.missing ? "Com falta" : "Atendido");
const meters = (v) => v.toFixed(1).replace(".", ",") + " m";
const stamp = (i) => hour(i).replace(" · ", " ");
function downloadFile(name, text, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}

class ShelterDesk extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.step = 2;
    this.site = 1;
    this.guided = false;
    this.closing = false;
    this.tab = "map";
    this.mode = "plan";
    this.zoom = 1;
    this.offset = [0, 0];
    this.layers = { flood: true, labels: true };
    this.history = [];
    this.timer = null;
    this.note = "";
    this.problem = "";
  }
  disconnectedCallback() {
    this.pause();
  }
  start(scenario, css, canRecord = false, loaded) {
    this.c = scenario;
    this.canRecord = canRecord;
    if (!loaded && new URLSearchParams(location.search).get("turnos") === "1") {
      this.guided = true;
      this.step = 0;
    }
    this.base = terrain(scenario.sites);
    this.plan = loaded ? validate(scenario, loaded) : blank(scenario);
    this.reference = simulate(scenario, blank(scenario));
    this.shadowRoot.innerHTML = `<style>${css}</style><div class="shell"></div><input hidden type="file" accept=".json,application/json" aria-label="Abrir plano JSON"><input hidden type="file" accept=".txt,text/plain" aria-label="Selecionar boletim TXT"><div class="reader" aria-live="polite"></div>`;
    this.root = this.shadowRoot.querySelector(".shell");
    this.onfullscreenchange = () => {
      this.pause();
      this.presenting = document.fullscreenElement === this;
      this.render();
    };
    this.root.onclick = (e) => {
      const b = e.target.closest("[data-act]");
      if (b) this.action(b.dataset.act);
    };
    this.root.onfocusin = (e) => {
      if (this.timer && e.target.closest("form")) {
        this.pause();
        const pb = this.root.querySelector('[data-act="play"]');
        pb.outerHTML = button("play", "Reproduzir", "play", "class='primary'");
      }
    };
    this.root.onchange = (e) => {
      if (e.target.matches("[name=cursor]")) this.action("at-" + e.target.value);
      if (e.target.matches("form select")) this.preview();
    };
    this.root.oninput = (e) => {
      if (e.target.matches("[name=cursor]")) {
        this.pause();
        this.step = Number(e.target.value);
        this.render(true);
      }
    };
    this.root.onsubmit = (e) => {
      e.preventDefault();
      this.edit();
    };
    this.root.onkeydown = (e) => {
      const box = e.target.closest(".scene");
      if (!box || !e.key.startsWith("Arrow")) return;
      e.preventDefault();
      const d = { ArrowLeft: [40, 0], ArrowRight: [-40, 0], ArrowDown: [0, -40], ArrowUp: [0, 40] }[e.key];
      if (d) this.move(d[0], d[1]);
    };
    this.bulletin = this.shadowRoot.querySelector("input[accept^='.txt']");
    this.bulletin.onchange = () => {
      const file = this.bulletin.files[0];
      this.bulletin.value = "";
      if (file) this.verifyBulletin(file);
    };
    this.picker = this.shadowRoot.querySelector("input[type=file]");
    this.picker.onchange = () => {
      const file = this.picker.files[0];
      this.picker.value = "";
      if (file) this.open(file);
    };
    this.render();
  }
  async open(file) {
    try {
      if (file.size > 16384) throw Error("O limite do plano é 16 KB.");
      const p = validate(this.c, JSON.parse(await file.text()));
      if (!this.isConnected || this.guided) return;
      this.pause();
      this.setPlan(p, "Plano aberto e recalculado. Desfazer restaura o plano anterior.");
      this.tab = "plan";
    } catch (e) {
      this.problem =
        (e instanceof SyntaxError ? "JSON inválido." : e.message) + " Plano anterior preservado.";
    }
    this.render();
  }
  setPlan(p, message) {
    validate(this.c, p);
    this.closing = false;
    if (!this.guided) this.history.push(this.plan);
    if (this.history.length > 50) this.history.shift();
    this.plan = p;
    this.mode = "plan";
    this.note = message;
    this.problem = "";
    this.dispatchEvent(new CustomEvent("adjust"));
  }
  pause() {
    clearInterval(this.timer);
    this.timer = null;
  }
  action(command) {
    const [act, arg] = command.split("-");
    const running = !!this.timer;
    this.pause();
    this.note = "";
    this.problem = "";
    if (this.guided) {
      const permitted = [
        "select",
        "report",
        "brief",
        "layer",
        "plus",
        "minus",
        "reset",
        "remove",
        "json",
        "seal",
        "confirm",
        "cancel",
        "leave",
      ];
      if (!permitted.includes(act) && !["tab-map", "tab-report"].includes(command)) return;
      if (act === "remove" && this.plan.entries[Number(arg)]?.step !== this.step) return;
      if (act === "leave") {
        this.guided = false;
        this.note = "Modo livre. O plano foi mantido e pode ser alterado.";
      }
      if (act === "confirm" && this.closing) {
        this.zoom = 1;
        if (this.step < 8) {
          this.step++;
          this.tab = "map";
          this.note = "Novo informe disponível. As decisões anteriores estão fechadas.";
        } else {
          this.guided = false;
          this.tab = "plan";
          this.note =
            "Exercício concluído. Compare as 48 horas e baixe o plano antes de fazer novas alterações.";
        }
      }
      this.closing = act === "seal";
    }
    if (act === "guided" && !this.plan.entries.length) {
      this.guided = true;
      this.history = [];
      this.step = 0;
      this.site = 1;
      this.tab = "map";
      this.mode = "plan";
      this.zoom = 1;
    }
    if (act === "screen") {
      if (this.presenting) document.exitFullscreen();
      else
        this.requestFullscreen().catch(() => {
          this.problem = "O navegador não permitiu a tela cheia.";
          this.render();
        });
    }
    if (act === "tab") this.tab = arg;
    if (act === "show" || act === "report" || act === "example") {
      if (act === "example") {
        this.step = 2;
        this.site = 1;
        this.mode = "plan";
      }
      if (act === "show") this.step = Number(arg);
      if (act === "report") this.site = Number(arg);
      this.tab = "map";
      this.center();
    }
    if (act === "mode") this.mode = arg;
    if (act === "select") {
      this.site = Number(arg);
      if (this.zoom > 1) this.center();
    }
    if (act === "jump") {
      const entry = this.plan.entries[Number(arg)];
      this.step = entry.step;
      this.site = this.c.sites.findIndex((s) => s.id === entry.site);
      this.tab = "map";
      this.mode = "plan";
      this.center();
    }
    if (act === "at") this.step = Number(arg);
    if (act === "back") this.step = Math.max(this.step - 1, 0);
    if (act === "next") this.step = Math.min(this.step + 1, 8);
    if (act === "play" && !running) {
      if (this.step === 8) this.step = 0;
      this.timer = setInterval(() => {
        this.step++;
        if (this.step >= 8) this.pause();
        this.render();
      }, 2400);
    }
    if (act === "layer") this.layers[arg] = !this.layers[arg];
    if (act === "reset" || act === "plus" || act === "minus") {
      this.zoom = act === "reset" ? 1 : Math.min(3, Math.max(1, this.zoom + (act === "plus" ? 0.5 : -0.5)));
      this.center();
    }
    if (act === "remove") {
      this.setPlan(
        { ...this.plan, entries: this.plan.entries.filter((_, i) => i !== Number(arg)) },
        "Decisão retirada. Recursos liberados.",
      );
    }
    if (act === "undo" && this.history.length) {
      this.plan = this.history.pop();
      this.mode = "plan";
      this.note = "Última alteração desfeita.";
      this.dispatchEvent(new CustomEvent("adjust"));
    }
    if (act === "clear") this.setPlan(blank(this.c), "Reserva restaurada. Use Desfazer para voltar.");
    if (act === "json")
      downloadFile("mirante-cedro.json", JSON.stringify(this.plan, null, 2), "application/json");
    if (act === "load") this.picker.click();
    if (act === "csv") this.csv();
    if (act === "debrief") this.debrief(true);
    if (act === "brief")
      downloadFile(
        "boletim-cedro-" + this.step + ".txt",
        this.bulletinLines(this.step, this.mode).join("\n"),
        "text/plain;charset=utf-8",
      );
    if (act === "verify") this.bulletin.click();
    if (act === "save")
      this.dispatchEvent(new CustomEvent("saveplan", { detail: structuredClone(this.plan) }));
    this.render();
    if (!this.presenting && (act === "select" || act === "jump") && this.root.clientWidth < 960)
      this.root.querySelector(".inspect")?.scrollIntoView({ block: "nearest" });
  }
  center() {
    const s = this.c.sites[this.site];
    this.offset = [s.x, s.y].map((n) => 0.5 - n * this.zoom);
  }
  move(x, y) {
    const scene = this.root.querySelector(".scene"),
      plane = scene.querySelector(".plane");
    this.offset = this.offset.map((v, i) =>
      Math.max(1 - this.zoom, Math.min(0, v + (i ? y / scene.clientHeight : x / scene.clientWidth))),
    );
    plane.style.left = this.offset[0] * 100 + "%";
    plane.style.top = this.offset[1] * 100 + "%";
  }
  paint() {
    const scene = this.root.querySelector(".scene");
    if (!scene) return;
    drawValley(scene.querySelector("canvas"), this.base, this.c.levels[this.step], this.layers.flood);
    this.move(0, 0);
    let pt;
    scene.onpointerdown = (e) => {
      if (this.zoom <= 1 || e.target.closest("button")) return;
      pt = [e.clientX, e.clientY];
      scene.setPointerCapture(e.pointerId);
    };
    scene.onpointermove = (e) => {
      if (!pt || !scene.hasPointerCapture(e.pointerId)) return;
      this.move(e.clientX - pt[0], e.clientY - pt[1]);
      pt = [e.clientX, e.clientY];
    };
    scene.onlostpointercapture = () => {
      pt = null;
    };
  }
  draft() {
    const fields = new FormData(this.root.querySelector("form"));
    const site = this.c.sites[this.site].id;
    const entry = {
      site,
      step: this.step,
      modules: Number(fields.get("modules")),
      packs: Number(fields.get("packs")),
      reason: fields.get("reason"),
    };
    const entries = this.plan.entries.filter((e) => e.site !== site || e.step !== this.step);
    return validate(this.c, { ...this.plan, entries: [...entries, entry] });
  }
  preview() {
    const hint = this.root.querySelector(".preview"),
      apply = this.root.querySelector("form button[type=submit]");
    try {
      const next = this.draft(),
        snap = simulate(this.c, next).frames[this.step].rows[this.site];
      hint.textContent =
        "Falta após aplicar · " + (snap.gap ?? "—") + " vaga(s) e " + snap.missing + " kit(s)";
      apply.disabled = false;
    } catch (e) {
      hint.textContent = e.message;
      apply.disabled = true;
    }
  }
  edit() {
    this.pause();
    try {
      this.setPlan(this.draft(), "Decisão incluída no plano de exercício.");
    } catch (e) {
      this.problem = e.message;
    }
    this.render();
  }
  csv() {
    const header =
      "dia_hora;abrigo;procura;capacidade;falta_vagas;pedidos_kits;disponivel;distribuido;saldo;falta_kits;modulos;lotes;motivo;falta_vagas_base;falta_kits_base";
    const rows = this.result.frames.flatMap((f, i) =>
      f.rows.map((r, j) => {
        const s = this.c.sites[j],
          b = this.reference.frames[i].rows[j],
          e = this.plan.entries.find((e) => e.site === s.id && e.step === i);
        return [
          stamp(i),
          s.name,
          r.people ?? "ND",
          r.capacity,
          r.gap ?? "ND",
          s.requests[i],
          r.available,
          r.given,
          r.stock,
          r.missing,
          e?.modules ?? 0,
          e?.packs ?? 0,
          e ? reasons[e.reason] : "",
          b.gap ?? "ND",
          b.missing,
        ].join(";");
      }),
    );
    downloadFile("mirante-cedro.csv", "\uFEFF" + [header, ...rows].join("\r\n"), "text/csv;charset=utf-8");
  }
  bulletinLines(step, mode) {
    const t = this.handover(step, mode);
    return [
      "MIRANTE DEFESA · EXERCÍCIO FICTÍCIO · VALE DO CEDRO",
      stamp(step) + " · " + t.label,
      this.c.events[step],
      "Nível ilustrativo do rio · " + meters(this.c.levels[step]),
      t.coverage,
      ...t.reports.map((r) => r.name + " — " + r.text),
      "",
      t.summary,
      "",
      "Decisões simuladas até este horário",
      ...t.decisions,
      "",
      "Sem validade operacional. ND indica dado não informado.",
      "Edição · " + this.c.fingerprint,
    ];
  }
  async verifyBulletin(file) {
    this.pause();
    this.problem = "";
    this.note = "";
    const plan = this.plan;
    try {
      if (file.size > 16384) throw Error("O limite do boletim é 16 KB.");
      const lines = (await file.text()).replace(/\r\n?/g, "\n").replace(/\n$/, "").split("\n");
      if (!this.isConnected || this.guided || this.tab !== "report" || this.plan !== plan) return;
      if (lines.at(-1) !== "Edição · " + this.c.fingerprint)
        throw Error("A edição do boletim está ausente ou difere desta sala. Confira o arquivo TXT.");
      const step = this.c.events.findIndex((_, i) => lines[1]?.startsWith(stamp(i) + " · "));
      const mode = lines[1]?.endsWith(" · Meu plano") ? "plan" : "base";
      if (step < 0) throw Error("Horário inválido. Selecione o boletim TXT emitido nesta sala.");
      const expected = this.bulletinLines(step, mode);
      if (expected[1] !== lines[1]) throw Error("Não foi possível reconhecer o tipo de boletim.");
      this.step = step;
      this.mode = mode;
      const place = expected.findIndex((s, i) => lines[i] !== s);
      if (place !== -1 || lines.length !== expected.length) {
        const i = place < 0 ? expected.length : place;
        throw Error(
          "Primeira divergência na linha " +
            (i + 1) +
            ". A sala esperava " +
            (i >= expected.length
              ? "o fim do arquivo."
              : expected[i]
                ? "“" + expected[i] + "”"
                : "uma linha em branco.") +
            " Confira se abriu o plano correto.",
        );
      }
      this.note =
        mode === "base"
          ? "Boletim compatível com a referência sem reforços em " +
            stamp(step) +
            ". O plano não foi avaliado."
          : "Boletim compatível com o plano aberto até " +
            stamp(step) +
            ". Decisões posteriores não foram verificadas.";
    } catch (e) {
      this.problem = e.message;
    }
    this.render();
  }

  header() {
    const count = this.plan.entries.length;
    const labels = { map: "Situação", plan: "Plano · " + count, report: "Boletim", guide: "Como usar" };
    if (this.presenting)
      return `<div class="mast"><div class="identity"><span class="badge">Exercício</span><b>Vale do Cedro</b><span>48 h · Dados fictícios</span></div>
    <div class="actions"><div class="toggle">${["base", "plan"].map((m) => `<button data-act="mode-${m}" aria-pressed="${m === this.mode}">${m === "base" ? "Referência" : "Meu plano"}</button>`).join("")}</div>
    <button data-act="screen">${icon("reset")} Sair do telão</button></div></div>`;
    if (this.guided)
      return `<div class="mast"><div class="identity"><span class="badge">Exercício</span><b>Vale do Cedro</b><span>Turno ${this.step + 1} / 9</span></div>
    <div class="actions">
      <button data-act="json">${icon("down")} Baixar plano</button>
      <button data-act="leave">Sair dos turnos</button>
    </div></div>
    <div class="tabs"><nav aria-label="Exercício por turnos">
      <button data-act="tab-map" aria-pressed="${this.tab === "map"}">Situação</button>
      <button data-act="tab-report" aria-pressed="${this.tab === "report"}">Boletim</button>
    </nav><small>Somente o turno atual pode ser editado.</small></div>
    ${this.problem ? '<div class="error" role="alert"></div>' : this.note ? '<div class="success" role="status"></div>' : ""}`;
    return `<div class="mast"><div class="identity"><span class="badge">Exercício</span><b>Vale do Cedro</b><span>Cheia de verão</span></div>
      <div class="actions">
        ${!count ? '<button data-act="guided">Por turnos</button>' : ""}
        ${this.tab === "map" && document.fullscreenEnabled ? `<button data-act="screen">${icon("reset")} Telão</button>` : ""}
        <button data-act="load">${icon("up")} Abrir plano</button><button data-act="json">${icon("down")} Baixar plano</button>
        ${this.canRecord ? `<button data-act="save" class="primary" ${tag("disabled", !count)}>Registrar no projeto</button>` : ""}
      </div></div>
      <div class="tabs"><nav aria-label="Sala de situação">${Object.keys(labels)
        .map((k) => `<button data-act="tab-${k}" aria-pressed="${k === this.tab}">${labels[k]}</button>`)
        .join("")}</nav>
      ${["map", "report"].includes(this.tab) ? `<div class="toggle">${["base", "plan"].map((m) => `<button data-act="mode-${m}" aria-pressed="${m === this.mode}">${m === "base" ? "Referência" : "Meu plano"}</button>`).join("")}</div>` : ""}</div>
      ${this.problem ? '<div class="error" role="alert"></div>' : this.note ? '<div class="success" role="status"></div>' : ""}`;
  }
  stats() {
    const f = this.frame;
    return `<div class="stats">
    ${[
      ["Horário simulado", hour(this.step), "tint"],
      ["Nível do rio", meters(this.c.levels[this.step]), "blue"],
      ["Contagens de vagas", f.reported + " / 5", f.reported < 5 ? "partial" : ""],
      ["Vagas em falta", f.gap + (f.reported < 5 ? "*" : ""), f.gap ? "deficit" : ""],
      ["Kits em falta", f.missing, f.missing ? "deficit" : ""],
    ]
      .map(
        ([label, n, cl]) =>
          `<div><small>${label}</small><strong class="${cl}">${n}</strong>${cl === "tint" && !this.guided ? `<span class="mini">${button("back", "Voltar seis horas", "back", tag("disabled", !this.step))}${button("next", "Avançar seis horas", "next", tag("disabled", this.step === 8))}</span>` : ""}</div>`,
      )
      .join("")}
    </div>`;
  }
  roster() {
    return `<aside class="roster"><div class="row spread"><h3>Abrigos</h3><span class="mono">05</span></div>
    <div class="locations">${this.frame.rows
      .map((r, j) => {
        const s = this.c.sites[j],
          issue = missing(r)
            ? "Sem contagem"
            : r.gap
              ? "Faltam " + r.gap + " vagas"
              : r.missing
                ? "Faltam " + r.missing + " kits"
                : "Atendido";
        return `<button class="shelter ${state(r)}" data-act="select-${j}" aria-pressed="${this.site === j}">
      <span class="row"><span class="code">${s.id}</span><b>${s.name}</b></span>
      <span class="meter"><i style="width:${missing(r) ? 0 : Math.min(100, (100 * r.people) / r.capacity)}%"></i></span>
      <span class="row spread"><span>${r.people ?? "—"} / ${r.capacity}</span><em>${issue}</em></span></button>`;
      })
      .join("")}</div>
    <div class="caption">Procura / vagas disponíveis</div></aside>`;
  }
  chart() {
    const labels = this.layers.labels;
    return `<section class="chart" aria-label="Mapa fictício de abrigos"><div class="scene ${this.zoom > 1 ? "zoomed" : ""}" tabindex="0" aria-label="Vale do Cedro. Com zoom, arraste ou use as setas para mover.">
      <div class="plane" style="width:${this.zoom * 100}%;height:${this.zoom * 100}%">
        <canvas aria-hidden="true"></canvas>
        ${labels ? '<div class="lettering river">Rio Cedro</div><div class="lettering hill">Serra Azul</div><div class="lettering plain">Vila Nova</div>' : ""}
        ${this.frame.rows
          .map((r, j) => {
            const s = this.c.sites[j],
              sel = j === this.site;
            return `<button class="marker ${state(r)}" data-act="select-${j}" aria-label="Mapa · ${s.name} · ${statusText(r)}" aria-pressed="${sel}" style="left:${100 * s.x}%;top:${100 * s.y}%"><span>${icon("home")}</span>
             <b>${s.id}${labels ? " · " + s.name : ""}</b></button>`;
          })
          .join("")}
      </div></div>
      <div class="row layerbar"><button data-act="layer-flood" aria-pressed="${this.layers.flood}">${icon("wave")} Cheia</button><button data-act="layer-labels" aria-pressed="${labels}">${icon("layers")} Nomes</button></div>
      <div class="zoombar">${button("plus", "Ampliar", "plus", tag("disabled", this.zoom === 3))}${button("minus", "Reduzir", "minus", tag("disabled", this.zoom === 1))}${button("reset", "Enquadrar mapa", "reset")}</div>
      <div class="north" aria-hidden="true">N<svg viewBox="0 0 16 23"><path d="M8 0 15 22 8 17 1 22Z" fill="#f7fcff"/></svg></div>
      <span class="fiction">Carta fictícia · sem escala</span>
      <div class="key">${[
        ["safe", "Atendido"],
        ["deficit", "Com falta"],
        ["partial", "Sem contagem"],
      ]
        .map(([k, v]) => `<span class="${k}"><i></i>${v}</span>`)
        .join("")}</div>
      </section>`;
  }
  inspector() {
    const j = this.site,
      s = this.c.sites[j],
      i = this.step,
      r = this.frame.rows[j];
    const e = this.plan.entries.find((e) => e.step === i && e.site === s.id);
    const others = this.plan.entries.filter((x) => x !== e && x.site === s.id);
    const max = Math.min(
      this.result.modules + (e?.modules || 0),
      s.limit - others.reduce((n, x) => n + x.modules, 0),
    );
    const count = (name, top, v) =>
      `<select name="${name}">${Array.from({ length: top + 1 }, (_, i) => `<option ${tag("selected", v === i)}>${i}</option>`).join("")}</select>`;
    const previous = s.people.slice(0, i).findLastIndex((n) => n !== null);
    return `<aside class="inspect"><div class="row spread"><small class="mono">ABRIGO ${s.id}</small><em class="${state(r)}">${statusText(r)}</em></div>
      <h2>${s.name}</h2>
      <dl>${[
        ["Procura por vagas", r.people ?? "Sem contagem"],
        ["Capacidade", r.capacity],
        ["Vagas em falta", r.gap ?? "—"],
        ["Pedidos de kits", s.requests[i]],
        ["Kits entregues", r.given],
        ["Falta / saldo de kits", r.missing + " / " + r.stock],
      ]
        .map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`)
        .join("")}</dl>
      ${missing(r) ? `<p class="partial">Última contagem · ${s.people[previous]} em ${hour(previous)}. Excluída do total atual.</p>` : ""}
      ${
        this.mode === "plan"
          ? `<form>
        <h3>${e ? "Editar decisão" : "Simular reforço"} · ${stamp(i)}</h3>
        <small>Reserva livre · ${this.result.modules} módulos e ${this.result.packs} lotes</small>
        <div class="pair"><label>Módulos × 10 vagas${count("modules", max, e?.modules || 0)}</label>
        <label>Lotes × 10 kits${count("packs", this.result.packs + (e?.packs || 0), e?.packs || 0)}</label></div>
        <label>Justificativa<select name="reason">${Object.entries(reasons)
          .map(([k, v]) => `<option value="${k}" ${tag("selected", k === e?.reason)}>${v}</option>`)
          .join("")}</select></label>
        <small class="preview" aria-live="polite">Limite local de ${s.limit} módulo(s) nas 48 h.</small>
        <button type="submit" class="primary" ${tag("disabled", !e)}>${icon(e ? "check" : "plus")}${e ? "Atualizar decisão" : "Incluir no plano"}</button>
      </form>`
          : `<p>Referência sem uso da reserva. Alterne para Meu plano para testar decisões.</p><button data-act="mode-plan">Voltar ao plano</button>`
      }
      <details><summary>Origem e cálculo · ${s.id}0${i + 1}</summary>
      <p>Ficha de acolhimento · ${stamp(i)}. Capacidade de ${s.beds} + ${r.capacity - s.beds} vagas de reforço.</p>
      <p>Registro do almoxarifado · ${i ? this.active.frames[i - 1].rows[j].stock : s.opening} kits iniciais + ${s.receipts[i]} previstos + ${this.mode === "plan" && e ? e.packs * 10 : 0} do plano = ${r.available} disponíveis. Saíram ${r.given}.</p></details>
    </aside>`;
  }

  guidedTurn() {
    const decisions = this.plan.entries
      .map((entry, i) => {
        if (entry.step !== this.step) return "";
        const site = this.c.sites.find((s) => s.id === entry.site);
        return `<div class="row spread"><span>${site.name} · +${entry.modules * 10} vagas · +${entry.packs * 10} kits · ${reasons[entry.reason]}</span>
      <button data-act="remove-${i}" aria-label="Retirar decisão de ${site.name}">Retirar</button></div>`;
      })
      .join("");
    return `<section class="sheet">
      <div class="row spread"><h2>Turno ${this.step + 1} / 9 · ${hour(this.step)}</h2>
      <div class="actions">${this.closing ? `<button data-act="cancel">Continuar editando</button><button class="primary" data-act="confirm">${this.step === 8 ? "Concluir exercício" : "Confirmar e avançar"}</button>` : '<button class="primary" data-act="seal">Fechar turno</button>'}</div></div>
      <p>${this.closing ? "Ao confirmar, você encerra as decisões deste horário." : "Confira o boletim antes de avançar. O próximo informe só aparece ao fechar este turno."} Reserva livre de ${this.result.modules} módulos e ${this.result.packs} lotes.</p>
      ${decisions || "<small>Nenhum reforço neste turno.</small>"}
    </section>`;
  }
  timeline() {
    if (this.guided) return this.guidedTurn();
    const i = this.step,
      frames = this.active.frames;
    const track = (name, values, max, skin, fmt = (x) => x) =>
      `<div class="track ${skin}"><span>${name}</span>${values.map((n, j) => `<button data-act="at-${j}" aria-label="${name} · ${stamp(j)} · ${fmt(n)}" aria-pressed="${i === j}"><i style="width:${(100 * n) / max}%"></i><span>${fmt(n)}</span></button>`).join("")}</div>`;
    return `<div class="clock"><div class="controls">
      <div class="row">${button("back", "Horário anterior", "back", tag("disabled", !i))}${button("play", this.timer ? "Pausar" : "Reproduzir", this.timer ? "pause" : "play", "class='primary'")}${button("next", "Próximo horário", "next", tag("disabled", i === 8))}</div>
      <b>${hour(i)}</b><input name="cursor" type="range" min="0" max="8" value="${i}" aria-label="Horário do exercício" aria-valuetext="${hour(i)}">
      <span class="mono">48 H · 6 H/PASSO</span>
    </div><div class="tracks">
      <div class="track times"><span>Linha do tempo</span>${frames.map((f, j) => `<button data-act="at-${j}" aria-label="Ir para ${hour(j)}" aria-pressed="${i === j}">${stamp(j)}${f.reported < 5 ? "*" : ""}</button>`).join("")}</div>
      ${track("Rio (m)", this.c.levels, 5, "blue", (x) => meters(x).slice(0, -2))}
      ${track(
        "Falta de vagas",
        frames.map((f) => f.gap),
        this.reference.peak,
        "deficit",
      )}
      ${track(
        "Falta de kits",
        frames.map((f) => f.missing),
        Math.max(...this.reference.frames.map((f) => f.missing)),
        "partial",
      )}
    </div><div class="foot">* Contagem parcial de vagas. As barras usam a escala da referência. Todos os dados são simulados.</div></div>`;
  }
  debrief(save = false) {
    const plan = this.plan;
    const shifts = plan.entries.filter((e) => e.step < 8).map((e) => ({ ...e, step: e.step + 1 }));
    const later = simulate(this.c, { ...plan, entries: shifts });
    const scenario = [this.reference, this.result, later];
    const columns = ["Sem reforço", "Plano", "Atraso de 6 h"];
    const metrics = [
      ["Pico de vagas em falta", ...scenario.map((s) => s.peak)],
      ["Kits em falta", ...scenario.map((s) => s.shortage)],
      ["Kits restantes no fim", ...scenario.map((s) => s.frames[8].rows.reduce((n, r) => n + r.stock, 0))],
      ["Horários com falta de kits", ...scenario.map((s) => s.frames.filter((f) => f.missing).length)],
    ];
    const rows = this.c.sites.map((s, j) => [
      s.name,
      ...scenario.map((x) => x.frames.reduce((n, f) => n + f.rows[j].missing, 0)),
    ]);
    const delta = later.shortage - this.result.shortage;
    const effect =
      delta === 0
        ? "A falta total de kits permanece igual."
        : "A falta acumulada de kits " + (delta > 0 ? "aumenta" : "diminui") + " em " + Math.abs(delta) + ".";
    const scope =
      "Todos os reforços passam para o horário seguinte. Decisões fora das 48 h ficam sem efeito (" +
      (plan.entries.length - shifts.length) +
      "). As entregas previstas permanecem nas datas originais.";
    const questions =
      "Em que horários ainda faltaram kits? Como as contagens ausentes afetam a conclusão sobre vagas?";
    if (save) {
      const lines = [
        "MIRANTE DEFESA · EXERCÍCIO FICTÍCIO · VALE DO CEDRO",
        "Revisão das 48 horas",
        scope,
        effect,
        "",
        ["Indicador", ...columns].join(" | "),
        ...metrics.map((r) => r.join(" | ")),
        "",
        ["Kits em falta por abrigo", ...columns].join(" | "),
        ...rows.map((r) => r.join(" | ")),
        "",
        "Decisões simuladas",
        ...plan.entries.map(
          (e) =>
            stamp(e.step) +
            " · " +
            e.site +
            " · " +
            e.modules * 10 +
            " vagas e " +
            e.packs * 10 +
            " kits · " +
            reasons[e.reason],
        ),
        "",
        "Lacunas na contagem de pessoas",
        ...this.result.frames.flatMap((f) =>
          f.rows.filter((r) => r.people === null).map((r) => stamp(f.step) + " · " + r.site),
        ),
        "O pico considera somente os informes recebidos.",
        questions,
        "Sem validade operacional. Edição · " + this.c.fingerprint,
      ];
      downloadFile("revisao-cedro.txt", lines.join("\n"), "text/plain;charset=utf-8");
      return;
    }
    const renderRows = (items) =>
      items.map((r) => `<tr>${r.map((v) => "<td>" + v + "</td>").join("")}</tr>`).join("");
    return `<section class="delay"><div class="row spread"><h3>Se os reforços atrasarem 6 horas</h3><button data-act="debrief">${icon("file")} Baixar revisão das 48 h</button></div>
      <p>${scope} <b class="tint">${effect}</b></p>
      <div class="scroll"><table><thead><tr><th>Indicador</th>${columns.map((s) => "<th>" + s + "</th>").join("")}</tr></thead>
      <tbody>${renderRows(metrics)}<tr><th colspan="4">Kits em falta por abrigo</th></tr>${renderRows(rows)}</tbody></table></div>
      <p>${questions}</p></section>`;
  }
  planTab() {
    const a = this.reference,
      b = this.result;
    return `<section class="sheet"><div class="row spread"><h2>Comparação · 48 horas</h2>
    <div class="actions"><button data-act="undo" ${tag("disabled", !this.history.length)}>Desfazer</button><button data-act="clear" ${tag("disabled", !this.plan.entries.length)}>Limpar plano</button>
      <button data-act="csv">${icon("down")} Baixar CSV</button></div></div>
    <p>Pico entre as contagens recebidas. Os dois horários com cobertura parcial podem ocultar uma falta maior. Cada falta de kit é contada no turno do pedido.</p>
    <div class="compare">${[
      ["Pico de vagas em falta", a.peak, b.peak],
      ["Kits em falta no período", a.shortage, b.shortage],
      ["Módulos livres", a.modules, b.modules],
      ["Lotes livres", a.packs, b.packs],
    ]
      .map(([t, x, y]) => `<div><small>${t}</small><strong>${x} → <em class="tint">${y}</em></strong></div>`)
      .join("")}</div>
    <h3>Decisões do plano</h3>
    ${
      this.plan.entries.length
        ? this.plan.entries
            .map(
              (
                e,
                i,
              ) => `<div class="entry"><b>${stamp(e.step)} · ${this.c.sites.find((s) => s.id === e.site).name}</b><span>+${e.modules * 10} vagas · +${e.packs * 10} kits</span><small>${reasons[e.reason]}</small>
      <div class="actions"><button data-act="jump-${i}" aria-label="Reabrir decisão ${i + 1}">Reabrir</button><button data-act="remove-${i}" aria-label="Retirar decisão ${i + 1}">Retirar</button></div></div>`,
            )
            .join("")
        : '<p>A reserva ainda está intacta. Na aba Situação, escolha um abrigo e inclua um reforço.</p><button data-act="tab-map">Voltar ao mapa</button>'
    }
    ${this.plan.entries.length ? this.debrief() : ""}
    <h3>Impacto por horário · referência → plano</h3>
    <div class="scroll"><table><thead><tr><th>Horário</th><th>Contagens</th><th>Vagas em falta</th><th>Kits em falta</th></tr></thead>
    <tbody>${b.frames.map((f, i) => `<tr><td><button data-act="show-${i}">${hour(i)}</button></td><td>${f.reported}/5</td><td>${a.frames[i].gap} → ${f.gap}</td><td>${a.frames[i].missing} → ${f.missing}</td></tr>`).join("")}</tbody></table></div></section>`;
  }
  handover(i = this.step, mode = this.mode) {
    const active = mode === "base" ? this.reference : this.result;
    const f = active.frames[i];
    const reports = f.rows.map((r, j) => {
      const s = this.c.sites[j];
      const text =
        (missing(r)
          ? "Contagem pendente. Capacidade de " + r.capacity + " vagas."
          : r.people + " pedidos para " + r.capacity + " vagas. Faltam " + r.gap + ".") +
        " Kits · " +
        r.given +
        " de " +
        s.requests[i] +
        " entregues, " +
        r.missing +
        " em falta, saldo " +
        r.stock +
        ".";
      return { name: s.id + "0" + (i + 1) + " · " + s.name, text };
    });
    const entries = mode === "base" ? [] : this.plan.entries.filter((e) => e.step <= i);
    return {
      reports,
      label: mode === "base" ? "Referência sem reforços" : "Meu plano",
      coverage:
        f.reported +
        " de 5 contagens recebidas. Faltam " +
        f.gap +
        " vagas nos locais com contagem e " +
        f.missing +
        " kits no conjunto.",
      summary:
        "No período até este horário, ficaram sem atendimento " +
        active.frames.slice(0, i + 1).reduce((v, t) => v + t.missing, 0) +
        " pedidos de kit. Vagas são avaliadas por horário.",
      decisions: entries.length
        ? entries.map(
            (e) =>
              stamp(e.step) +
              " · " +
              this.c.sites.find((s) => s.id === e.site).name +
              " · +" +
              e.modules * 10 +
              " vagas, +" +
              e.packs * 10 +
              " kits · " +
              reasons[e.reason],
          )
        : ["Sem reforços até este horário."],
    };
  }
  report() {
    const t = this.handover();
    return `<section class="sheet"><div class="row spread"><h2>Passagem de turno · ${hour(this.step)}</h2><div class="actions">
    ${this.guided ? "" : '<button data-act="verify">Conferir boletim TXT</button>'}
    <button data-act="brief" class="primary">${icon("file")} Baixar boletim</button></div></div>
    ${this.guided ? "" : "<small>Para conferir um boletim recebido, abra o plano correspondente e selecione o TXT. A sala compara o conteúdo até o horário do arquivo. A conferência é local e não comprova autoria.</small>"}
    <p>${t.label} · ${t.coverage} ${t.summary}</p><h3>Informes dos abrigos</h3>
    ${t.reports.map((r, i) => `<div class="report"><button data-act="report-${i}">${r.name}</button><span>${r.text}</span></div>`).join("")}
    <h3>Decisões até este horário</h3>${t.decisions.map((d) => "<p>" + d + "</p>").join("")}
    </section>`;
  }
  guide() {
    return `<section class="sheet guide"><h2>Exercício de mesa · cheia no Vale do Cedro</h2>
    <p>Use esta sala para treinar uma passagem de turno. Os lugares, as contagens e os níveis do rio são fictícios. A faixa de cheia é uma ilustração. A sala não faz previsões, não envia alertas e não tem validade em emergências reais.</p>
    <p>Para começar sem ver o futuro, use <b>Por turnos</b> com o plano vazio. A cada seis horas, confira o boletim e feche suas decisões. Só o último turno abre a comparação. Sair dos turnos preserva o plano e volta ao modo livre.</p>
    <h3>01 · Reconstituir</h3><p>Volte ao dia 1 às 18h. O Ginásio Central tem 142 pedidos para 120 vagas. A Escola Lagoa está sem contagem. A contagem anterior não entra no total. O almoxarifado tem uma série independente de kits. Use os botões, o cursor ou a reprodução para percorrer as 48 horas.</p>
    <h3>02 · Decidir</h3><p>Em Meu plano, selecione o ginásio e experimente dois módulos e dois lotes. Cada módulo oferece 10 vagas permanentes a partir do horário escolhido. Cada lote adiciona 10 kits antes da distribuição. O estoque passa ao horário seguinte e os pedidos não atendidos expiram. Não há transferências entre abrigos.</p>
    <h3>03 · Conferir o efeito</h3><p>Há cinco módulos e oito lotes para toda a rede. A reserva livre desconta inclusive decisões futuras. Cada abrigo tem um limite de módulos. É possível editar uma decisão por abrigo e horário, retirá-la na aba Plano e desfazer até 50 alterações. Compare o resultado com a Referência, que não usa a reserva.</p>
    <h3>04 · Passar o turno</h3><p>Baixe o boletim referente ao horário simulado. O plano JSON registra todas as decisões dos nove horários. Reabra esse arquivo em outra cópia desta edição para refazer os cálculos. O CSV usa ND para lacunas. Salve o plano antes de sair ou mudar de projeto.</p>
    <small>Edição ${this.c.edition} · SHA-256 do cenário · ${this.c.fingerprint}</small><p><button class="primary" data-act="example">Abrir o ginásio no dia 1 às 18h</button></p></section>`;
  }
  render(sliding = false) {
    const last = this.shadowRoot.activeElement?.dataset.act;
    const slider = this.root.querySelector("input[name=cursor]");
    const scroll = this.root.querySelector(".tracks")?.scrollLeft || 0;
    this.result = simulate(this.c, this.plan);
    this.active = this.mode === "base" ? this.reference : this.result;
    this.frame = this.active.frames[this.step];
    const timed = this.tab === "map" || this.tab === "report";
    const incident = `<div class="incident">${icon("note")}<b>Informe ${String(this.step + 1).padStart(2, "0")}</b><span>${this.c.events[this.step]}</span></div>`;
    const content =
      this.tab === "map"
        ? `<div class="desk">${this.roster()}${this.chart()}${this.inspector()}</div>`
        : this.tab === "report"
          ? this.report()
          : this.tab === "plan"
            ? this.planTab()
            : this.guide();
    const html =
      this.header() + (timed ? this.stats() : "") + content + (timed ? incident + this.timeline() : "");
    if (sliding) {
      // Mantém o mesmo nó de range durante o arraste.
      const tmp = document.createElement("div");
      tmp.innerHTML = html;
      for (const key of [".stats", ".desk", ".sheet", ".incident", ".tracks"]) {
        const src = tmp.querySelector(key);
        if (src) this.root.querySelector(key).replaceWith(src);
      }
      slider.setAttribute("aria-valuetext", hour(this.step));
      const pb = this.root.querySelector('[data-act="play"]');
      pb.replaceWith(tmp.querySelector('[data-act="play"]'));
    } else this.root.innerHTML = html;
    const msg = this.root.querySelector(".success,.error");
    if (msg) msg.textContent = this.problem || this.note;
    this.paint();
    const tracks = this.root.querySelector(".tracks");
    if (tracks) {
      tracks.scrollLeft = scroll;
      const a = tracks.querySelector('.times [aria-pressed="true"]');
      if (
        a.offsetLeft - tracks.scrollLeft < 106 ||
        a.offsetLeft + a.offsetWidth > tracks.scrollLeft + tracks.clientWidth
      )
        tracks.scrollLeft = a.offsetLeft - tracks.clientWidth / 2;
    }
    if (last && !sliding)
      Array.from(this.root.querySelectorAll('[data-act="' + last + '"]'))
        .find((b) => b.offsetWidth)
        ?.focus({ preventScroll: true });
    this.shadowRoot.querySelector(".reader").textContent = timed
      ? hour(this.step) +
        " · " +
        this.frame.gap +
        " vagas em falta em " +
        this.frame.reported +
        " abrigos com contagem"
      : "";
  }
}
customElements.define("mirante-sala", ShelterDesk);
