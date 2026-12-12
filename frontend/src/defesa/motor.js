// O arquivo intercambiável guarda somente alocações sobre a edição local.
export const reasons = {
  demand: "Procura por vagas",
  stock: "Falta de kits",
  anticipate: "Preparação para o próximo turno",
  revision: "Revisão do plano",
};
export const hour = (i) =>
  "D" + (1 + Math.floor((i + 1) / 4)) + " · " + String(((i + 1) * 6) % 24).padStart(2, "0") + "h";
export const blank = (c) => ({ format: "mirante.abrigo/v1", fingerprint: c.fingerprint, entries: [] });

function exact(obj, keys) {
  return obj && typeof obj === "object" && !Array.isArray(obj) && Object.keys(obj).sort().join(",") === keys;
}

export function validate(c, p) {
  if (
    !exact(p, "entries,fingerprint,format") ||
    p.format !== "mirante.abrigo/v1" ||
    !Array.isArray(p.entries) ||
    p.entries.length > 45
  )
    throw Error("Use o arquivo JSON de plano da Sala de situação.");
  if (p.fingerprint !== c.fingerprint) throw Error("A edição difere do exercício atual.");
  let modules = 0,
    packs = 0;
  const used = new Set();
  const reserved = {};
  for (const e of p.entries) {
    if (!exact(e, "modules,packs,reason,site,step")) throw Error("Decisão inválida.");
    const s = c.sites.find((site) => site.id === e.site);
    if (
      !s ||
      ![e.step, e.modules, e.packs].every((n) => Number.isSafeInteger(n) && n >= 0) ||
      e.step >= c.levels.length ||
      typeof e.reason !== "string" ||
      !Object.hasOwn(reasons, e.reason)
    )
      throw Error("Confira os campos da decisão.");
    const key = e.site + e.step;
    if (used.has(key)) throw Error("Um abrigo só pode receber uma alocação por horário.");
    used.add(key);
    if (!e.modules && !e.packs) throw Error("Escolha ao menos um módulo ou lote.");
    modules += e.modules;
    packs += e.packs;
    reserved[s.id] = (reserved[s.id] || 0) + e.modules;
    if (reserved[s.id] > s.limit)
      throw Error(s.name + " admite no máximo " + s.limit + " módulo(s) no exercício.");
    if (modules > c.modules || packs > c.packs)
      throw Error("A reserva comum é insuficiente. Verifique as decisões de todos os turnos.");
  }
  return { ...p, entries: [...p.entries].sort((a, b) => a.step - b.step || a.site.localeCompare(b.site)) };
}

export function simulate(c, plan) {
  const { entries } = validate(c, plan);
  const capacity = c.sites.map((s) => s.beds),
    stocks = c.sites.map((s) => s.opening);
  const frames = c.levels.map((_, step) => {
    const rows = c.sites.map((s, i) => {
      const e = entries.find((e) => e.step === step && e.site === s.id);
      capacity[i] += (e?.modules || 0) * c.unit;
      const available = stocks[i] + s.receipts[step] + (e?.packs || 0) * c.unit;
      const people = s.people[step],
        given = Math.min(available, s.requests[step]);
      stocks[i] = available - given;
      return {
        site: s.id,
        capacity: capacity[i],
        people,
        gap: people === null ? null : Math.max(0, people - capacity[i]),
        available,
        given,
        stock: stocks[i],
        missing: s.requests[step] - given,
      };
    });
    return {
      rows,
      step,
      reported: rows.filter((r) => r.people !== null).length,
      gap: rows.reduce((n, r) => n + (r.gap ?? 0), 0),
      missing: rows.reduce((n, r) => n + r.missing, 0),
    };
  });
  return {
    frames,
    peak: Math.max(...frames.map((f) => f.gap)),
    shortage: frames.reduce((n, f) => n + f.missing, 0),
    absent: frames.reduce((n, f) => n + c.sites.length - f.reported, 0),
    modules: c.modules - entries.reduce((n, e) => n + e.modules, 0),
    packs: c.packs - entries.reduce((n, e) => n + e.packs, 0),
  };
}
