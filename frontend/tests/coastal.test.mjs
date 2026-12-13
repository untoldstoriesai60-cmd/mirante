import assert from "node:assert/strict";
import test from "node:test";
import { age, compareLevels, csv, levelUrl, readBuoys, readLevels, readWeather } from "../src/lib/coastal.ts";

const now = Date.parse("2026-08-10T14:00:00Z");
const id = "9755371";
const measured = data => readLevels({ metadata: { id }, data }, id, now);
const prediction = predictions => readLevels({ predictions }, id, now, true);
const sample = (minute, v) => ({ t: "2026-08-10 13:" + minute, v, q: "p", f: "0,0,0,0" });

test("consultas usam a mesma estação, unidade, referência vertical e fuso", () => {
  const keys = ["station", "units", "datum", "time_zone", "range"];
  for (const forecast of [true, false]) {
    const params = new URL(levelUrl(id, forecast)).searchParams;
    assert.deepEqual(keys.map(k => params.get(k)), [id, "metric", "MLLW", "gmt", "24"]);
  }
});

test("ordena medições, conserva zero, descarta ausências, horas inválidas e duplicatas", () => {
  const result = measured([sample("24", "0.1"), sample("12", "0"), sample("06", null), sample("18", ""),
    sample("30", "Infinity"), sample("24", "-0.1"), sample("42", " "), sample("67", "0.2"),
    { t: "2026-02-30 22:00", v: "1" }, { t: "2026-08-10 14:06", v: "1" }]);
  assert.deepEqual(result.map(r => r.value), [0, -0.1]);
  assert.equal(result[0].time, Date.parse("2026-08-10T13:12:00Z"));
  assert.equal(result[1].quality, "Preliminar");
});

test("diferença em cm usa apenas pares no mesmo instante", () => {
  const obs = measured([sample("06", "0.1"), sample("12", "-0.02"), sample("18", "0.3")]);
  const ref = prediction([sample("06", "0.23"), sample("12", "0.00"), sample("24", "0.32")]);
  const rows = compareLevels(obs, ref);
  assert.deepEqual(rows.map(r => r.difference), [-13, -2, undefined]);
  assert.equal(rows[2].expected, undefined);
  assert.ok(compareLevels(obs, []).every(r => r.difference === undefined));
});

test("não associa a uma estação respostas de outra, vazias ou de erro", () => {
  assert.throws(() => readLevels({ metadata: { id: "outra" }, data: [sample("00", "1")] }, id, now));
  assert.throws(() => measured([]));
  assert.throws(() => readLevels({ error: { message: "sem dados" } }, id, now, true));
  assert.throws(() => readBuoys({ message: "sem dados" }, now));
  assert.throws(() => readWeather({ id: "outra", last_ob: {} }, "SBKP", now));
});

test("IEM converte nós e Fahrenheit e usa utc_valid em vez da geração do arquivo", () => {
  const body = { network: "BR__ASOS", id: "SBKP", generated_at: new Date(now).toISOString(),
    last_ob: { utc_valid: "2026-08-10T12:45:00Z", "airtemp[F]": 77, "dewpointtemp[F]": null, "windspeed[kt]": 10 } };
  const wx = readWeather(body, "SBKP", now);
  assert.equal(age(wx.time, now), "1 h 15 min");
  assert.deepEqual([wx.temperature, wx.wind, wx.dew], [25, 18.52, null]);
  body.last_ob.utc_valid = "2026-08-10T14:01:00Z";
  assert.throws(() => readWeather(body, "SBKP", now));
});

test("boias recebem uma entrada por ID, sem confundir horário futuro com dado recente", () => {
  const row = { id: 1, name: "Teste", local: "SP", project: "EX", mode: "FUNDEADA", last_date_time: "2026-08-10T13:51:00Z" };
  const items = readBuoys([row, { ...row, last_date_time: null }, { ...row, id: 2, mode: "INOPERANTE" },
    { ...row, id: 3, last_date_time: "2026-08-10T14:01:00Z" }], now);
  assert.deepEqual(items.map(b => age(b.time, now)), ["9 min", "Sem horário"]);
});

test("CSV preserva números e protege fórmulas e aspas em campos livres", () => {
  assert.equal(csv([["abc", 'a"b', ' =1+1', -1.5, undefined]]), '\uFEFF"abc";"a""b";"\' =1+1";"-1,5";""');
});
