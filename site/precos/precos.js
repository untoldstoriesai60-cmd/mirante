const el = (id) => document.getElementById(id);
const put = (id, content) => (el(id).textContent = content);
const material = el("material"),
  pack = el("pack"),
  city = el("city"),
  amount = el("amount");
const url = new URLSearchParams(location.search);
const money = (n) =>
  n == null
    ? "—"
    : "R$ " + Number(n).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 10 });
const counts = (r) =>
  r.points.length +
  (r.points.length === 1 ? " compra · " : " compras · ") +
  r.included +
  (r.included === 1 ? " item" : " itens");
const node = (tag, text = "") => {
  const n = document.createElement(tag);
  n.textContent = text;
  return n;
};
const localDate = (iso) => iso.split("-").reverse().join("/");
function multiply(price, quantity) {
  const [whole, part = ""] = price.split(".");
  const scale = 10n ** BigInt(part.length);
  const cents = (BigInt(whole + part) * BigInt(quantity) * 100n + scale / 2n) / scale;
  return "R$ " + (cents / 100n).toLocaleString("pt-BR") + "," + String(cents % 100n).padStart(2, "0");
}
function show(data) {
  const cities = { 3509502: "CAMPINAS", 3536505: "PAULÍNIA" };
  for (const [key, lot] of Object.entries(data)) {
    material.add(new Option(lot.code + " · " + lot.description.split(",")[0].toLowerCase(), key));
    Object.assign(cities, lot.locations);
  }
  city.add(new Option("Estado inteiro", ""));
  for (const [id, label] of Object.entries(cities).sort((a, b) => a[1].localeCompare(b[1])))
    city.add(new Option(label, id));
  city.value =
    url.has("cidade") && (url.get("cidade") === "" || Object.hasOwn(cities, url.get("cidade")))
      ? url.get("cidade")
      : "3509502";
  if (Object.hasOwn(data, url.get("lote"))) material.value = url.get("lote");
  if (/^(?:[1-9]\d{0,7}|100000000)$/.test(url.get("qtd"))) amount.value = url.get("qtd");
  let selected;
  function update() {
    const q = amount.valueAsNumber;
    const valid = amount.checkValidity();
    put("total", valid && selected.median ? multiply(selected.median, q) : "—");
    put(
      "method",
      !valid
        ? "Digite um inteiro de 1 a 100 milhões"
        : !selected.median
          ? "Sem estimativa"
          : q.toLocaleString("pt-BR") + " un. × mediana",
    );
    el("save").disabled = !valid || !selected.median;
    const params = new URLSearchParams({ lote: material.value, cidade: city.value, unidade: pack.value });
    if (valid) params.set("qtd", q);
    history.replaceState(null, "", "?" + params);
  }
  function render() {
    const d = data[material.value];
    const set = d.lots[pack.value];
    selected = set[city.value] || { median: null, points: [], included: 0, warnings: [] };
    const rows = selected.points;
    put("where", city.value ? cities[city.value] : "Estado inteiro");
    put("price", money(selected.median));
    put("count", counts(selected));
    put("state", money(set[""].median));
    put("stateCount", counts(set[""]));
    put(
      "note",
      !rows.length
        ? "Nenhuma linha elegível nesta seleção. Troque a apresentação ou o município."
        : !selected.median
          ? "Há menos de três compras neste recorte. A referência fica indisponível."
          : "A mediana de cada compra tem o mesmo peso, mesmo que a compra inclua vários itens. Os traços mostram as medianas em ordem de preço.",
    );
    if (selected.sensitivity) {
      const { by_item, without_one } = selected.sensitivity;
      el("note").append(
        node(
          "small",
          without_one
            ? "Ao retirar uma compra por vez, a mediana " +
                (without_one[0] === without_one[1]
                  ? "permanece em " + money(without_one[0])
                  : "fica entre " + money(without_one[0]) + " e " + money(without_one[1])) +
                "."
            : "Retirar qualquer uma das três compras deixa a amostra abaixo do mínimo.",
        ),
      );
      if (selected.included !== rows.length)
        el("note").append(
          node(
            "small",
            "Com peso igual para cada uma das " +
              selected.included +
              " linhas, a mediana seria " +
              money(by_item) +
              ".",
          ),
        );
    }
    const body = el("body"),
      strip = el("strip");
    strip.replaceChildren();
    body.replaceChildren();
    const low = Number(rows[0]?.price),
      high = Number(rows.at(-1)?.price);
    strip.hidden = !selected.median;
    document.querySelector(".scale").hidden = !selected.median;
    function mark(tag, n) {
      const m = node(tag);
      m.style.left = (high === low ? 50 : (100 * (Number(n) - low)) / (high - low)) + "%";
      strip.append(m);
    }
    put("low", money(low));
    put("high", money(high));
    for (const p of rows) {
      const row = d.rows[p.ids[0]],
        line = node("tr"),
        cell = node("td"),
        details = node("details");
      details.append(node("summary", cities[row.city] + " · " + row.office));
      for (const id of p.ids) {
        const r = d.rows[id];
        details.append(
          node(
            "small",
            r.item +
              " · ID " +
              id +
              " · " +
              Number(r.quantity).toLocaleString("pt-BR", { maximumFractionDigits: 8 }) +
              " un. a " +
              money(r.price),
          ),
        );
      }
      cell.append(details);
      line.append(
        cell,
        node("td", localDate(row.date)),
        node("td", p.ids.length),
        node("td", money(p.price)),
      );
      body.append(line);
      if (selected.median) mark("i", p.price);
    }
    if (selected.median) mark("b", selected.median);
    put(
      "description",
      d.description +
        " · Compras de " +
        localDate(d.start) +
        " a " +
        localDate(d.end) +
        " · Consulta feita em " +
        localDate(d.fetched.slice(0, 10)) +
        ".",
    );
    el("links").replaceChildren();
    for (const [i, source] of d.urls.entries()) {
      const a = node("a", "Compras.gov.br · página " + (i + 1));
      a.href = source;
      a.target = "_blank";
      a.rel = "noreferrer";
      el("links").append(a);
    }
    put("hash", "SHA-256 do lote normalizado · " + d.fingerprint);
    update();
  }
  function change(first = false) {
    const groups = Object.keys(data[material.value].lots);
    pack.replaceChildren(...groups.map((name) => new Option(name, name)));
    if (first && groups.includes(url.get("unidade"))) pack.value = url.get("unidade");
    render();
  }
  material.onchange = () => change();
  city.onchange = pack.onchange = render;
  amount.oninput = update;
  el("save").onclick = () => {
    const source = material.value;
    const payload = {
      format: "mirante.precos/v1",
      source,
      fingerprint: data[source].fingerprint,
      pack: pack.value,
      city: city.value,
      quantity: amount.valueAsNumber,
    };
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" }));
    a.download = "mirante-precos-" + data[source].code + ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  change(true);
  el("status").hidden = true;
  el("app").hidden = false;
}
fetch("dados.json")
  .then((r) => r.json())
  .then(show)
  .catch(() => put("status", "Não foi possível carregar os dados. Recarregue a página."));
