// Componente sem dependências, usado na aplicação e no HTML portátil.
const sample = {
  format: "mirante.kits/v1",
  opening: 90,
  demand: [30, 40, 45, 50, 45, 40, 30],
  receipts: [0, 0, 0, 90, 0, 60, 0],
  extra: 40,
  day: 4,
};

function valid(x) {
  const count = (v) => Number.isInteger(v) && v >= 0 && v <= 100000;
  const week = (a) => Array.isArray(a) && a.length === 7 && a.every(count);
  return (
    x?.format === sample.format &&
    Object.keys(x).length === 6 &&
    week(x.demand) &&
    week(x.receipts) &&
    count(x.opening) &&
    count(x.extra) &&
    count(x.day) &&
    x.day >= 1 &&
    x.day <= 7
  );
}

function calculate(x) {
  let baseline = x.opening,
    stock = x.opening;
  return x.demand.map((demand, i) => {
    const day = i + 1,
      receipt = x.receipts[i],
      extra = day === x.day ? x.extra : 0;
    baseline = Math.max(0, baseline) + receipt - demand;
    stock = Math.max(0, stock) + receipt + extra - demand;
    return {
      day,
      demand,
      receipt,
      extra,
      balance: Math.max(0, stock),
      shortage: Math.max(0, -stock),
      baseline: Math.max(0, -baseline),
    };
  });
}

function download(name, text, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}

const css = `
:host { display:block; width:100%; min-width:0; color:#ebf2f3; font:14px/1.5 system-ui,sans-serif; color-scheme:dark; font-variant-numeric:tabular-nums; --gold:#ffbe73; --aqua:#7ce4d0; --edge:#303c42; --soft:#a2b2bb; }
* {box-sizing:border-box}
button,input,select,.file {border:1px solid #38484f; color:inherit; background:#141d22; font:inherit; border-radius:7px; padding:8px 11px; min-width:0; }
button,.file {cursor:pointer; font-size:13px; font-weight:550; white-space:normal; }
button:hover,.file:hover {border-color:var(--aqua)}
:focus-visible,.file:focus-within {outline:2px solid var(--aqua);outline-offset:2px}
button:disabled {opacity:.4;cursor:default}
button.primary {background:var(--aqua); color:#081d1b; border-color:transparent}
.file {position:relative}
.file input {width:1px; height:1px; opacity:0;position:absolute; padding:0;}
[hidden] {display:none!important}
h2,h3,p {margin:0} h2 {font-size:22px;letter-spacing:-.035em;font-weight:600} h3 {font-size:16px;letter-spacing:-.02em}
p,small {color:var(--soft)} small {font-size:12px}
.flex,.bar,.legend {display:flex; align-items:center; gap:8px; flex-wrap:wrap}
.bar {justify-content:space-between; gap:12px}
.box {border:1px solid var(--edge);background:#101619;border-radius:14px; padding:20px;min-width:0}
.stage {display:grid;grid-template-columns:minmax(245px, .85fr) minmax(0,2.2fr); gap:16px; margin:17px 0}
.intro {max-width:620px; margin-top:4px}
.tag {display:inline-block; color:var(--gold); letter-spacing:.08em; font:11px/1.6 monospace;text-transform:uppercase}
.inputs {display:flex; flex-direction:column; gap:15px; background:radial-gradient(100% 70% at 12% 5%,#19393480,transparent),#0f191c}
label.field {display:grid;gap:6px;color:#c1cfd4;font-size:13px}
.field input,.field select {font-size:17px;color:#f3f8fa;width:100%;padding:9px 11px;background:#0e151a}
input:invalid {border-color:#f58b73}
.stats {display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; border-bottom:1px solid var(--edge);padding-bottom:14px;margin-bottom:18px;}
.stats span {display:block;color:#b3c1c8;font-size:13px}
strong {font-size:clamp(23px,2.4vw,33px);font-weight:550;letter-spacing:-.04em; line-height:1.35;overflow-wrap:anywhere}
#peak {color:var(--gold)} #remaining {color:var(--aqua)}
.legend {gap:16px; font-size:12px;color:#c0d0d4;margin:10px 0}
.legend span:before {content:"";display:inline-block;width:9px;height:9px;border-radius:2px;background:var(--aqua);margin-right:5px}
.legend span+span:before {background:var(--gold)}
#chart {display:grid;grid-template-columns:repeat(7, minmax(0,1fr));gap:2%;text-align:center;font:12px ui-monospace,monospace;margin:12px 0;}
.track {height:126px; position:relative;background:repeating-linear-gradient(transparent 0 30px,#29363b 30px 31px);margin-bottom:8px}
.track i {position:absolute; bottom:0; background:#56b7a4; width:58%; left:21%; border-radius:4px 4px 0 0}
.track i.gap {background:repeating-linear-gradient(135deg,#ffbe73 0 4px,#d89149 4px 8px)}
.track span {position:absolute; width:100%; left:0; padding-bottom:4px; color:var(--aqua);font-weight:600}
.track i.gap+span {color:var(--gold)}
#conclusion {margin:14px 0 0; background:#16252a; padding:11px 14px; border-radius:8px; color:#cee1e5;font-size:13px}
#notice {margin:10px 0;color:var(--gold)}
.scroll {overflow:auto}
table {border-collapse:collapse; text-align:right; width:100%; margin:12px 0}
th, td {padding:6px 9px; border-bottom:1px solid #263238; font-size:13px}
th {font-weight:500;color:#b6c7cf}
td input {width:88px;text-align:right; padding:5px;background:#0b1013}
td:first-child,th:first-child {text-align:left}
.gap {color:var(--gold)}
summary {cursor:pointer;color:var(--aqua)}
details p {margin-top:10px; font-size:13px}
#foot {margin:16px 0}
#timeline {margin:0 0 16px; background:#101a20; padding:15px 19px}
#timeline .bar {gap:8px}
#timeline button {padding:5px 9px}
#timeline #dayInfo {font-size:13px; color:#c7d6dc; margin:10px 0 0;}
#timeline input {width:100%;accent-color:#7ce4d0;cursor:ew-resize;margin:13px 0 0;padding:0;display:block}
#timeline strong {font:600 14px system-ui; letter-spacing:0}
#timeline .ticks {display:flex;justify-content:space-between;color:#9bb2ba;font:11px monospace;margin-top:5px}
#chart .active .track {background-color:#21413f;outline:1px solid #56877e;border-radius:4px}
#chart>div {cursor:pointer}
#chart .active {color:var(--aqua)}
tr.current {background:#172f31}
@container box (max-width:720px) {
 .stage {grid-template-columns:minmax(0,1fr)} .box {padding:15px}
 .inputs {display:grid; grid-template-columns:repeat(3,minmax(0,1fr));gap:11px}
 .inputs>div,.inputs>small {grid-column:1/-1}
 .field {align-content:space-between}
}
@container box (max-width:510px) {
 .stats {gap:7px} .stats span {font-size:12px}
 .inputs {grid-template-columns:repeat(2,minmax(0,1fr))}
 .field:last-of-type {grid-column:1/-1}
 #chart {font-size:10px;gap:0}
 th,td {padding:6px 4px}
 td input {width:65px; font-size:16px}
 .box {padding:12px} h2 {font-size:20px}
}
`;

class Workshop extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
  }
  connectedCallback() {
    if (this.shadowRoot.childElementCount) return;
    this.shadowRoot.innerHTML = `<style>${css}</style><div style="container:box / inline-size">
    <div class="bar">
      <div>
        <span class="tag">Treinamento · Dados fictícios</span>
        <h2>Kits de higiene no abrigo</h2>
        <p class="intro">Compare a falta de kits antes e depois de uma entrega extra ao longo de sete dias.</p>
      </div>
      <div class="flex">
       <label class="file">Abrir JSON<input id="file" aria-label="Abrir JSON de exercício" type="file" accept=".json"></label>
       <button id="reset">Restaurar exemplo</button>
      </div>
    </div>
    <div id="notice" role="alert" hidden></div>
    <div class="stage">
      <section class="box inputs">
        <div><h3>Premissas</h3><p>Ajuste as quantidades da oficina.</p></div>
        <label class="field">Estoque inicial<input type="number" id="opening" required min="0" max="100000" step="1"></label>
        <label class="field">Kits extras<input type="number" id="extra" required min="0" max="100000" step="1"></label>
        <label class="field">Dia da entrega extra<select id="day">${sample.demand.map((_, i) => '<option value="' + (i + 1) + '">Dia ' + (i + 1) + "</option>").join("")}</select></label>
        <small>Na tabela abaixo, edite a demanda e as demais entregas de cada dia. Use números inteiros de 0 a 100.000.</small>
      </section>
      <section class="box" aria-label="Resultados">
        <div class="stats">
          <div><span>Falta sem extra</span><strong id="base"></strong></div>
          <div><span>Falta com extra</span><strong id="peak"></strong></div>
          <div><span>Saldo final</span><strong id="remaining"></strong></div>
        </div>
        <h3>Fechamento diário com a entrega extra</h3>
        <div class="legend"><span>Saldo em kits</span><span>Kits em falta</span></div>
        <div id="chart" aria-hidden="true"></div>
        <p id="conclusion" role="status"></p>
      </section>
    </div>
    <section class="box" id="timeline">
      <div class="bar">
        <div class="flex"><span class="tag">Linha do tempo</span><strong id="focusDay"></strong></div>
        <div class="flex">
          <button id="prev" aria-label="Dia anterior">←</button>
          <button id="play">Reproduzir</button>
          <button id="next" aria-label="Próximo dia">→</button>
        </div>
      </div>
      <input type="range" min="1" max="7" id="cursor" aria-label="Dia em análise" value="3">
      <div class="ticks" aria-hidden="true"><span>01</span><span>02</span><span>03</span><span>04</span><span>05</span><span>06</span><span>07</span></div>
      <p id="dayInfo"></p>
    </section>
    <section class="box">
      <div class="bar"><h3>Distribuição diária</h3>
        <div class="flex"><button id="csv">Baixar CSV</button><button id="export">Salvar premissas</button></div>
      </div>
      <div class="scroll">
        <table><thead><tr><th>Dia</th><th>Demanda</th><th>Entregas</th><th>Extra</th><th>Saldo</th><th>Falta</th><th>Falta sem extra</th></tr></thead>
        <tbody>${sample.demand
          .map(
            (_, i) => `<tr><td>${i + 1}</td>
        <td><input aria-label="Demanda dia ${i + 1}" class="demand" type="number" min="0" max="100000" required></td>
        <td><input aria-label="Entregas dia ${i + 1}" class="receipts" type="number" min="0" max="100000" required></td>
        <td></td><td></td><td></td><td></td></tr>`,
          )
          .join("")}</tbody></table>
      </div>
      <details><summary>Como interpretar o resultado</summary>
      <p>O estoque de abertura recebe as entregas antes da distribuição. As sobras passam ao dia seguinte. A demanda não atendida é contabilizada no dia e não é transferida. A falta semanal soma kits em falta, sem contar pessoas. O cálculo sem extra mantém todas as entregas regulares.</p>
      <p>O JSON contém somente quantidades e o dia escolhido. O arquivo não comprova autoria ou procedência. Não use estes números para orientar atendimento real.</p></details>
    </section>
    <div id="foot" class="bar"><small>Simulação local · Nenhum dado pessoal é necessário.</small>
    <button class="primary" id="record" hidden>Registrar rodada no projeto</button></div>
    </div>`;
    this.get("record").hidden = !this.hasAttribute("can-record");
    this.get("record").onclick = () => this.dispatchEvent(new CustomEvent("record", { detail: this.read() }));
    this.get("prev").onclick = () => this.jump(this.cursor - 1);
    this.get("next").onclick = () => this.jump(this.cursor + 1);
    this.get("play").onclick = () => {
      if (this.timer) return this.stop();
      if (this.cursor === 7) this.focusDay(1);
      this.get("play").textContent = "Pausar";
      this.timer = setInterval(() => {
        this.focusDay(this.cursor + 1);
        if (this.cursor >= 7) this.stop();
      }, 1450);
    };
    this.get("reset").onclick = () => this.load(sample);
    this.shadowRoot.addEventListener("input", (e) => {
      if (e.target.id === "cursor") this.jump(e.target.valueAsNumber);
      else if (e.target.id !== "file") this.render();
    });
    this.get("file").onchange = async (e) => {
      const file = e.target.files?.[0];
      e.target.value = "";
      if (!file) return;
      try {
        if (file.size > 8192) throw Error();
        const data = JSON.parse(await file.text());
        if (!valid(data)) throw Error();
        this.load(data);
        this.notice("Premissas importadas. Confira as quantidades antes de registrar.");
      } catch {
        this.notice(
          "Arquivo inválido. Use um JSON mirante.kits/v1 de até 8 KB. As premissas anteriores foram mantidas.",
        );
      }
    };
    this.get("export").onclick = () =>
      download("mirante-kits.json", JSON.stringify(this.read(), null, 2), "application/json");
    this.get("csv").onclick = () => {
      const rows = calculate(this.read()).map((d) =>
        [d.day, d.demand, d.receipt, d.extra, d.balance, d.shortage, d.baseline].join(";"),
      );
      download(
        "mirante-kits-treino.csv",
        "\uFEFFdia;demanda;entregas;extra;saldo;falta;falta_sem_extra\r\n" + rows.join("\r\n"),
        "text/csv;charset=utf-8",
      );
    };
    this.load(sample);
  }
  get(id) {
    return this.shadowRoot.getElementById(id);
  }
  group(name) {
    return Array.from(this.shadowRoot.querySelectorAll("." + name));
  }
  disconnectedCallback() {
    this.stop();
  }
  stop() {
    clearInterval(this.timer);
    this.timer = null;
    this.get("play").textContent = "Reproduzir";
  }
  jump(day) {
    this.stop();
    this.focusDay(day);
  }
  focusDay(day) {
    if (!this.days?.length) return;
    this.cursor = Math.min(7, Math.max(1, day));
    this.get("cursor").value = this.cursor;
    const d = this.days[this.cursor - 1];
    const previous =
      this.cursor === 1 ? this.get("opening").valueAsNumber : this.days[this.cursor - 2].balance;
    this.get("focusDay").textContent = "Dia " + d.day + " de 7";
    this.get("prev").disabled = this.cursor === 1;
    this.get("next").disabled = this.cursor === 7;
    this.get("dayInfo").textContent =
      `Abertura ${previous}  ·  Entregas ${d.receipt}  ·  Extra ${d.extra}  ·  Demanda ${d.demand}  ·  Saldo ${d.balance}  ·  Falta ${d.shortage}`;
    Array.from(this.get("chart").children).forEach((col, i) =>
      col.classList.toggle("active", i + 1 === this.cursor),
    );
    this.shadowRoot
      .querySelectorAll("tbody tr")
      .forEach((row, i) => row.classList.toggle("current", i + 1 === this.cursor));
  }
  load(x) {
    this.cursor = undefined;
    for (const k of ["opening", "extra", "day"]) this.get(k).value = x[k];
    for (const k of ["demand", "receipts"]) this.group(k).forEach((el, i) => (el.value = x[k][i]));
    this.render();
  }
  read() {
    return {
      format: sample.format,
      opening: this.get("opening").valueAsNumber,
      extra: this.get("extra").valueAsNumber,
      day: Number(this.get("day").value),
      demand: this.group("demand").map((e) => e.valueAsNumber),
      receipts: this.group("receipts").map((e) => e.valueAsNumber),
    };
  }
  notice(msg) {
    this.get("notice").textContent = msg;
    this.get("notice").hidden = !msg;
  }
  render() {
    const x = this.read(),
      ok = valid(x);
    this.dispatchEvent(new Event("adjust"));
    this.notice(ok ? "" : "Preencha todas as quantidades com inteiros de 0 a 100.000.");
    for (const k of ["export", "record", "csv"]) this.get(k).disabled = !ok;
    const chart = this.get("chart");
    chart.replaceChildren();
    const trs = this.shadowRoot.querySelectorAll("tbody tr");
    const days = ok ? calculate(x) : [];
    this.stop();
    this.days = days;
    this.get("timeline").hidden = !ok;
    trs.forEach((row, i) =>
      ["extra", "balance", "shortage", "baseline"].forEach((k, j) => {
        const cell = row.cells[j + 3];
        cell.textContent = ok ? days[i][k] : "–";
        cell.className = ok && k === "shortage" && days[i][k] ? "gap" : "";
      }),
    );
    const total = (k) => days.reduce((a, d) => a + d[k], 0);
    this.get("peak").textContent = ok ? total("shortage") : "–";
    this.get("base").textContent = ok ? total("baseline") : "–";
    this.get("remaining").textContent = ok ? days[6].balance : "–";
    const note = this.get("conclusion");
    if (!ok) {
      note.textContent = "Resultados pausados até a correção dos dados.";
      return;
    }
    const first = days.find((d) => d.shortage > 0);
    note.textContent = first
      ? `Primeira falta no dia ${first.day}. Faltam ${total("shortage")} kits na semana e sobram ${days[6].balance} no fim do dia 7.`
      : "A simulação cobre a demanda dos sete dias.";
    const max = Math.max(...days.map((d) => d.balance + d.shortage), 1);
    for (const d of days) {
      const height = (100 * (d.balance + d.shortage)) / max;
      const col = document.createElement("div");
      col.innerHTML = '<div class="track"><i></i><span></span></div>';
      const [fill, label] = col.firstElementChild.children;
      if (d.shortage) fill.className = "gap";
      fill.style.height = label.style.bottom = height + "px";
      label.textContent = d.balance - d.shortage;
      col.append("Dia " + d.day);
      col.onclick = () => this.jump(d.day);
      chart.append(col);
    }
    this.focusDay(this.cursor ?? first?.day ?? x.day);
  }
}
customElements.define("mirante-oficina", Workshop);
