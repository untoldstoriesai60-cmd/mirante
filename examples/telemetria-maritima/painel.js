"use strict";

const el = id => document.getElementById(id);
const medidas = {
  onda: { unidade: "m", min: 0.5, max: 2.5 },
  vento: { unidade: "m/s", min: 3, max: 9 },
  agua: { unidade: "°C", min: 22, max: 25 },
};
const decimal = n => n.toFixed(2).replace(".", ",");
const numero = p => "M" + String(p.coleta + 1).padStart(3, "0");
const atraso = p => (p.chegada - p.coleta) * passo;
const leitura = (p, campo) => decimal(p[campo]) + " " + medidas[campo].unidade;
let sessao;
let timer = null;

function grafico() {
  const svg = el("grafico");
  const campo = el("metrica").value;
  const { min, max } = medidas[campo];
  const { agora, volta, pacotes } = sessao;
  const largura = svg.clientWidth;
  const altura = svg.clientHeight;
  const base = altura - 25;
  const x = t => 38 + t * (largura - 50) / fimSessao;
  const y = valor => base - ((valor - min) / (max - min)) * (base - 12);
  const itens = [];
  const linha = (x1, y1, x2, y2, cor, esp = 1) =>
    itens.push(`<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${cor}" stroke-width="${esp}"/>`);

  if (volta > inicioFalha) {
    itens.push(`<rect x="${x(inicioFalha)}" y="12" width="${x(volta) - x(inicioFalha)}"
      height="${base - 12}" fill="#fff3de"><title>Falha de 10:00 até ${horario(volta)}</title></rect>`);
  }
  for (let i = 0; i <= 4; i++) {
    const valor = min + i * (max - min) / 4;
    linha(38, y(valor), x(fimSessao), y(valor), "#dedede");
    itens.push(`<text x="30" y="${y(valor) + 4}" fill="#555" text-anchor="end">${decimal(valor)}</text>`);
  }
  for (let t = 0; t <= fimSessao; t += largura < 480 ? 18 : 6) {
    linha(x(t), base, x(t), base + 5, "#aaa");
    itens.push(`<text x="${x(t)}" y="${altura - 3}" fill="#555" text-anchor="middle">${horario(t).slice(0, 2)}h</text>`);
  }
  linha(x(agora), 5, x(agora), base, "#888");
  for (const [i, p] of pacotes.entries()) {
    const anterior = pacotes[i - 1];
    // Não interpolar através de lacunas na série efetivamente recebida.
    if (anterior && anterior.chegada !== null && p.chegada !== null) {
      const tardio = p.estado === "Recuperado" || anterior.estado === "Recuperado";
      linha(x(i - 1), y(anterior[campo]), x(i), y(p[campo]), tardio ? "#08634a" : "#151515", 1.8);
    }
  }
  const r = largura < 480 ? 2.1 : 3.3;
  for (const p of pacotes) {
    const marca = {
      Direto: `<circle r="${r * 0.68}" fill="#111"/>`,
      Recuperado: `<rect x="-${r}" y="-${r}" width="${2*r}" height="${2*r}" fill="#08634a"/>`,
      Pendente: `<circle r="${r}" fill="white" stroke="#814600" stroke-width="1.6"/>`,
      Perdido: `<path d="M-${r} -${r}L${r} ${r}M-${r} ${r}L${r} -${r}" stroke="#a32921" stroke-width="1.8"/>`,
    };
    itens.push(`<g transform="translate(${x(p.coleta)} ${y(p[campo])})">
      <title>${horario(p.coleta)} · ${leitura(p, campo)} · ${p.estado}</title>${marca[p.estado]}</g>`);
  }
  svg.innerHTML = itens.join("");
  svg.setAttribute("aria-label", `${el("metrica").selectedOptions[0].text} por hora de coleta. Consulte o registro de transmissão para os valores.`);
}

function registro() {
  const linhas = sessao.pacotes.filter(p => !el("filtrar").checked || p.estado !== "Direto");
  el("registro").innerHTML = linhas.reverse().map(p => `
    <tr data-estado="${p.estado}">
      <td>${numero(p)}</td><td>${horario(p.coleta)}</td>
      <td>${p.chegada === null ? "—" : horario(p.chegada)}</td>
      <td>${p.chegada === null ? "—" : atraso(p) + " min"}</td>
      <td>${p.estado}</td><td>${decimal(p.onda)}</td><td>${decimal(p.vento)}</td><td>${decimal(p.agua)}</td>
    </tr>`).join("") || '<tr><td colspan="8">Nenhum pacote afetado até agora.</td></tr>';
}

function atualizar() {
  const agora = Number(el("tempo").value);
  const duracao = Number(el("duracao").value);
  const memoria = Number(el("memoria").value);
  sessao = simular(agora, duracao, memoria);
  const { semSinal, volta, ultima, recuperados, perdidos, pendentes } = sessao;
  document.body.classList.toggle("falha", semSinal);
  el("sinal").textContent = semSinal ? "Sem conexão" : "Conectada";
  el("idade").textContent = semSinal ? `Defasagem de ${(agora - ultima.coleta) * passo} min` : "Dados em dia";
  el("relogio").textContent = horario(agora);
  el("tempo").setAttribute("aria-valuetext", horario(agora));
  el("volta").textContent = duracao ? `Ver retorno às ${horario(volta)}` : "Ver fim do dia";
  el("volta").disabled = agora === (duracao ? volta : fimSessao);
  el("step").disabled = agora === fimSessao;
  el("play").textContent = timer !== null ? "Pausar" : agora === fimSessao ? "Reiniciar" : "Reproduzir";
  el("valor").textContent = leitura(ultima, el("metrica").value);
  el("ultima").textContent = "às " + horario(ultima.coleta);
  el("total").textContent = sessao.pacotes.length;
  for (const campo of ["recebidos", "pendentes", "perdidos"]) el(campo).textContent = sessao[campo];
  let resumo;
  if (!duracao) resumo = "Conexão estável. Todas as leituras chegaram na hora da coleta.";
  else if (agora < inicioFalha) resumo = `A transmissão será interrompida às 10:00 e voltará às ${horario(volta)}.`;
  else if (semSinal) {
    resumo = `A transmissão volta às ${horario(volta)}. `;
    resumo += memoria ? `A boia guarda ${pendentes} de até ${memoria} pacotes.` : "A boia mede sem guardar as leituras.";
  } else {
    resumo = `Conexão restabelecida às ${horario(volta)}. O receptor recuperou ${recuperados} dos ${duracao} pacotes afetados. O total recebido inclui essas leituras.`;
  }
  if (perdidos) resumo += ` Para evitar perdas, selecione memória para pelo menos ${duracao} pacotes.`;
  el("resumo").textContent = resumo;
  grafico();
  registro();
}

function pausar() {
  clearInterval(timer);
  timer = null;
}
function ir(t) {
  el("tempo").value = t;
  if (t >= fimSessao) pausar();
  atualizar();
}
el("play").onclick = () => {
  if (timer !== null) pausar();
  else {
    if (sessao.agora === fimSessao) ir(0);
    timer = setInterval(() => ir(sessao.agora + 1), 900);
  }
  atualizar();
};
el("step").onclick = () => { pausar(); ir(sessao.agora + 1); };
el("volta").onclick = () => { pausar(); ir(Number(el("duracao").value) ? sessao.volta : fimSessao); };
el("tempo").oninput = () => { pausar(); atualizar(); };
for (const id of ["duracao", "memoria"]) el(id).onchange = () => { pausar(); atualizar(); };
el("metrica").onchange = atualizar;
el("filtrar").onchange = registro;
el("reset").onclick = () => {
  pausar();
  el("duracao").value = 6;
  el("memoria").value = 4;
  el("metrica").value = "onda";
  el("filtrar").checked = false;
  ir(29);
};

el("csv").onclick = () => {
  pausar();
  atualizar();
  const linhas = ["cenario;hora_simulada;falha_min;memoria_pacotes;pacote;coleta;recepcao;atraso_min;estado;onda_m;vento_m_s;agua_c"];
  for (const p of sessao.pacotes) {
    linhas.push(["sintetico", horario(sessao.agora), el("duracao").value * passo, el("memoria").value,
      numero(p), horario(p.coleta), p.chegada === null ? "" : horario(p.chegada),
      p.chegada === null ? "" : atraso(p), p.estado, decimal(p.onda), decimal(p.vento), decimal(p.agua)].join(";"));
  }
  const arquivo = new Blob(["\uFEFF", linhas.join("\r\n")], { type: "text/csv;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(arquivo);
  link.download = "mirante-telemetria-sintetica.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};

atualizar();
new ResizeObserver(grafico).observe(el("grafico"));
