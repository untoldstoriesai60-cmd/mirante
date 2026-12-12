"use strict";
(() => {
  const byId = (id) => document.getElementById(id);
  const inputs = byId("inputs");
  const model = {
    format: "mirante.solution/v1",
    key: "abrigos_exercicio",
    name: "Abrigos temporários",
    unit: "vagas",
    object: "Abrigo temporário",
    capacity: "Vagas disponíveis",
    demand: "Vagas necessárias",
    description:
      "Compare a necessidade projetada de acolhimento com as vagas em um abrigo fictício durante uma enchente.",
    guide:
      "Use apenas totais fictícios. Clique em Novo gêmeo, confira os valores e salve. Em Simular capacidade, compare o resultado com e sem vagas extras. Não use para encaminhar pessoas ou afirmar disponibilidade real.",
    source: "none",
    actions: ["measure"],
    exercise: {
      capacity: 80,
      demand: 70,
      days: 7,
      growth: 5,
      addition: 20,
      start: 4,
    },
    items: [
      {
        type: "intro",
        text: "Exercício de mesa sobre acolhimento civil. Documente premissas, resultados e pontos a rever. Use um projeto de treinamento sem dados pessoais ou endereços.",
      },
    ],
  };
  const params = model.exercise;
  const slots = (n) => n + (n === 1 ? " vaga" : " vagas");
  let days = [];

  function render() {
    for (const field of inputs.querySelectorAll("input")) {
      params[field.name] = field.valueAsNumber;
      field.parentElement.querySelector("output").value = field.value + (field.name === "growth" ? "%" : "");
    }
    days = [];
    // Aplicar a taxa sem arredondar os dias intermediários.
    let numerator = BigInt(params.demand);
    let denominator = 1n;
    for (let day = 1; day <= params.days; day++) {
      numerator *= BigInt(100 + params.growth);
      denominator *= 100n;
      const demand = Number((numerator + denominator - 1n) / denominator);
      const supply = params.capacity + (day >= params.start ? params.addition : 0);
      days.push({
        day,
        demand,
        supply,
        gap: Math.max(0, demand - supply),
        baseline: Math.max(0, demand - params.capacity),
      });
    }
    const peak = Math.max(...days.map((d) => d.gap));
    byId("base").textContent = slots(Math.max(...days.map((d) => d.baseline)));
    byId("peak").textContent = slots(peak);
    const missing = days.filter((d) => d.gap > 0);
    byId("critical").textContent = missing.length + " de " + params.days;
    byId("explain").textContent = !missing.length
      ? "A capacidade cobre a demanda simulada em todos os dias."
      : missing.length === 1
      ? "Faltam " + slots(peak) + " apenas no dia " + missing[0].day + "."
      : "A primeira falta ocorre no dia " +
        missing[0].day +
        ". O maior déficit é de " +
        slots(peak) +
        " no dia " +
        days.find((d) => d.gap === peak).day +
        ".";
    const max = Math.max(1, ...days.flatMap((d) => [d.demand, d.supply]));
    const pct = (n) => (n * 92) / max + "%";
    byId("chart").replaceChildren();
    byId("values").replaceChildren();
    for (const d of days) {
      const col = document.createElement("div");
      col.innerHTML = '<div class="track"><i></i><i class="over"></i><b></b><span></span></div>';
      col.append("Dia " + d.day);
      const [used, gap, line, number] = col.firstElementChild.children;
      used.style.height = pct(Math.min(d.demand, d.supply));
      gap.style.bottom = pct(d.supply);
      line.style.bottom = "max(0px, calc(" + pct(d.supply) + " - 3px))";
      if (d.gap) col.classList.add("shortage");
      gap.style.height = pct(d.gap);
      number.style.bottom = pct(Math.max(d.demand, d.supply));
      number.textContent = d.demand;
      byId("chart").append(col);
      const row = byId("values").insertRow();
      for (const n of [d.day, d.demand, d.supply, d.gap]) row.insertCell().textContent = String(n);
    }
  }
  function download(name, text, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type }));
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
  }
  byId("json").onclick = () => download("abrigos.json", JSON.stringify(model, null, 2), "application/json");
  byId("csv").onclick = () =>
    download(
      "abrigos-exercicio-ficticio.csv",
      "\uFEFF" +
        [
          "dia;demanda_ficticia;vagas;deficit;deficit_sem_reforco",
          ...days.map((d) => [d.day, d.demand, d.supply, d.gap, d.baseline].join(";")),
        ].join("\r\n"),
      "text/csv;charset=utf-8",
    );
  inputs.addEventListener("input", render);
  inputs.addEventListener("reset", () => setTimeout(render, 0));
  render();
})();
