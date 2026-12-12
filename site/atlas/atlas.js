// As referências aqui são públicas e locais. O site não acessa a API da instalação.
(() => {
  const el = (id) => document.getElementById(id);
  const set = (id, text) => {
    el(id).textContent = text;
  };
  const svg = "http://www.w3.org/2000/svg";
  const select = el("cidade"),
    uf = el("uf"),
    metric = el("medida"),
    rule = el("regra");
  const params = new URLSearchParams(location.search);
  const tones = ["#bdd5e8", "#82afcf", "#548ebd", "#23618f", "#173e61"];
  const area = el("malha");
  let data, states, paths, rows;
  const integer = (n) => n.toLocaleString("pt-BR");
  function number(n) {
    return n.toLocaleString("pt-BR", { maximumFractionDigits: 3 }) + (metric.value === "growth" ? "%" : "");
  }
  function element(tag, txt) {
    const x = document.createElement(tag);
    if (txt != null) x.textContent = txt;
    return x;
  }
  async function read(path) {
    const res = await fetch("dados/" + path);
    if (!res.ok) throw Error("Falha na leitura");
    return res.json();
  }
  function show() {
    set("feedback", "");
    area.querySelector(".chosen")?.remove();
    const city = rows.find((r) => r.id === select.value);
    const k = metric.value;
    const deepLink = new URLSearchParams({ uf: uf.value, medida: k, regra: rule.value });
    if (city) deepLink.set("cidade", city.id);
    history.replaceState(null, "", "?" + deepLink + (location.hash || ""));
    el("vazio").hidden = !!city;
    el("perfil").hidden = !city;
    if (!city) return;
    const focus = paths.get(city.id).path.cloneNode();
    focus.removeAttribute("data-code");
    focus.setAttribute("class", "chosen");
    area.append(focus);
    set("ibge", "IBGE " + city.id + " · " + city.uf);
    set("nome", city.name);
    set("regional", "Região imediata de " + city.regionName);
    set("metric", metric.selectedOptions[0].textContent);
    el("figures").replaceChildren();
    for (const [n, txt] of [
      [city.population, "Habitantes"],
      [city.hospitals, "Hospitais"],
      [city.basic, "Centros e UBS"],
    ]) {
      const x = element("div");
      x.append(element("b", integer(n)), txt);
      el("figures").append(x);
    }
    const references = [
      [city.name, city[k]],
      ["Região de " + city.regionName, data.regions[city.region][k]],
      [states[city.uf], data.total[k]],
      ["Brasil", data.country[k]],
    ];
    const max = Math.max(0.001, ...references.map(([, v]) => Math.abs(v)));
    el("referencias").replaceChildren();
    for (const [name, value] of references) {
      const row = element("div"),
        text = element("span", name);
      text.append(element("strong", number(value)));
      row.append(text);
      if (["growth", "basic10k", "hospitals100k"].includes(k)) {
        const bar = element("i"),
          fill = element("b");
        fill.style.width = (Math.abs(value) * 100) / max + "%";
        if (value < 0) fill.style.background = "#bc734b";
        bar.append(fill);
        row.append(bar);
      }
      el("referencias").append(row);
    }
    set("dica", city.name + " · " + number(city[k]));
  }
  function filter(prefer) {
    const k = metric.value;
    const matches = {
      all: () => true,
      none: (r) => r.hospitals === 0,
      below: (r) => r.basic * data.total.population < data.total.basic * r.population,
      growing: (r) => r.population > r.previous,
    };
    rows = data.rows.filter(matches[rule.value]).sort((a, b) => a.name.localeCompare(b.name, "pt-BR"));
    const ids = new Set(rows.map((r) => r.id));
    select.replaceChildren(...rows.map((row) => new Option(row.name, row.id)));
    if (ids.has(prefer)) select.value = prefer;
    select.disabled = !rows.length;
    set("quantidade", rows.length + " de " + data.rows.length + " municípios");
    set("area", states[uf.value]);
    const positive = rows
      .map((row) => row[k])
      .filter((v) => v > 0)
      .sort((a, b) => a - b);
    const cuts = [0.2, 0.4, 0.6, 0.8].map((p) => positive[Math.floor((positive.length - 1) * p)]);
    const color = (n) => (n === 0 ? "#a29d91" : n < 0 ? "#be775b" : tones[cuts.filter((x) => n > x).length]);
    for (const r of data.rows) {
      const path = paths.get(r.id).path;
      path.classList.toggle("out", !ids.has(r.id));
      path.setAttribute("fill", color(r[k]));
    }
    const legend = el("legenda");
    legend.replaceChildren();
    function tile(background, text) {
      const square = element("i"),
        block = element("span");
      square.style.background = background;
      block.append(square, text);
      legend.append(block);
    }
    if (rows.some((r) => r[k] < 0)) tile(color(-1), "Queda");
    if (rows.some((r) => r[k] === 0)) tile(color(0), "Zero");
    if (positive.length) {
      legend.append(number(positive[0]));
      tones.forEach((c) => tile(c, ""));
      legend.append(number(positive.at(-1)));
    }
    if (ids.size !== data.rows.length) tile("#d2d9d0", "Fora do recorte");
    set("dica", "Nenhum município na seleção");
    show();
  }
  async function load(prefer) {
    el("filtros").disabled = true;
    el("explorar").hidden = true;
    set("aviso", "Carregando " + states[uf.value] + "…");
    try {
      const [state, boundaries] = await Promise.all([read(uf.value + ".json"), read(uf.value + ".geojson")]);
      data = state;
      paths = new Map();
      area.replaceChildren();
      let xmin = Infinity,
        ymin = Infinity,
        xmax = -Infinity,
        ymax = -Infinity;
      const lookup = new Map(data.rows.map((r) => [r.id, r]));
      for (const f of boundaries.features) {
        const r = lookup.get(f.properties.id);
        const rings = f.geometry.type === "Polygon" ? f.geometry.coordinates : f.geometry.coordinates.flat();
        const path = document.createElementNS(svg, "path");
        path.setAttribute(
          "d",
          rings
            .map(
              (ring) =>
                "M" +
                ring
                  .map(([x, y]) => {
                    xmin = Math.min(xmin, x);
                    xmax = Math.max(xmax, x);
                    ymin = Math.min(ymin, -y);
                    ymax = Math.max(ymax, -y);
                    return x + "," + -y;
                  })
                  .join("L") +
                "Z",
            )
            .join(""),
        );
        path.setAttribute("fill-rule", "evenodd");
        path.dataset.code = r.id;
        path.addEventListener("mouseenter", () =>
          set(
            "dica",
            r.name +
              " · " +
              number(r[metric.value]) +
              (path.classList.contains("out") ? " · fora do recorte" : ""),
          ),
        );
        path.addEventListener("click", () => {
          if (path.classList.contains("out")) return;
          select.value = r.id;
          show();
        });
        area.append(path);
        paths.set(r.id, { path });
      }
      const pad = 0.04 * Math.max(xmax - xmin, ymax - ymin);
      area.setAttribute(
        "viewBox",
        [xmin - pad, ymin - pad, xmax - xmin + 2 * pad, ymax - ymin + 2 * pad].join(" "),
      );
      filter(prefer);
      set("aviso", "");
      el("explorar").hidden = false;
    } catch {
      set("aviso", "Dados indisponíveis para esta UF. Escolha outra ou recarregue a página.");
      data = null;
    } finally {
      el("filtros").disabled = false;
    }
  }
  el("baixar").onclick = () => {
    const c = { uf: uf.value, regiao: "", medida: metric.value, regra: rule.value, min: 0 };
    const snapshot = {
      format: "mirante.municipios/v2",
      edition: data.edition,
      criteria: c,
      ids: rows.map((r) => r.id).sort(),
      values: Object.fromEntries(
        rows.map(({ id, population, previous, units, general, specialized, basic }) => [
          id,
          { population, previous, units, general, specialized, basic },
        ]),
      ),
    };
    const link = element("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify(snapshot, null, 2)], { type: "application/json" }));
    link.download = "mirante-" + uf.value.toLowerCase() + "-recorte.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1500);
    set("feedback", "Abra o JSON em Atlas → Atlas municipal → Abrir recorte na instalação local.");
  };
  el("copiar").onclick = async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      set("feedback", "Link copiado.");
    } catch {
      set("feedback", "Link para compartilhar · " + location.href);
    }
  };
  select.onchange = show;
  uf.onchange = () => load();
  metric.onchange = rule.onchange = () => data && filter(select.value);
  area.onmouseleave = () => {
    const r = rows.find((row) => row.id === select.value);
    if (r) set("dica", r.name + " · " + number(r[metric.value]));
  };
  read("estados.json")
    .then((list) => {
      states = list;
      for (const [code, name] of Object.entries(list)) uf.add(new Option(code + " · " + name, code));
      uf.value = "PA";
      for (const sel of [uf, metric, rule]) {
        const value = params.get(sel.id);
        if (Array.from(sel.options).some((o) => o.value === value)) sel.value = value;
      }
      return load(params.get("cidade") || "1501402");
    })
    .catch(() => set("aviso", "Não foi possível carregar a lista de estados. Recarregue a página."));
})();
