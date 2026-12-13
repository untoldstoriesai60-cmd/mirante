const test = require("node:test");
const assert = require("node:assert/strict");
const { simular, horario, inicioFalha, fimSessao } = require("./modelo.js");

test("queda às 10h mantém a última leitura recebida às 09h50", () => {
  const s = simular(29, 6, 4);
  assert.equal(horario(s.ultima.coleta), "09:50");
  assert.deepEqual([s.recebidos, s.perdidos, s.pendentes, s.recuperados], [24, 2, 4, 0]);
  assert.ok(s.pacotes.slice(24).every(p => p.chegada === null));
});

test("reconexão descarrega a fila em ordem e preserva o instante da coleta", () => {
  const s = simular(30, 6, 4);
  assert.equal(s.semSinal, false);
  assert.deepEqual([s.recebidos, s.perdidos, s.pendentes, s.recuperados], [29, 2, 0, 4]);
  const recuperados = s.pacotes.filter(p => p.estado === "Recuperado");
  assert.deepEqual(recuperados.map(p => p.coleta), [26, 27, 28, 29]);
  assert.ok(recuperados.every(p => horario(p.chegada) === "11:00"));
  assert.equal(s.ultima.coleta, 30);
});

test("a memória afeta somente a entrega, inclusive ao retroceder o relógio", () => {
  const sem = simular(fimSessao, 12, 0);
  const com = simular(fimSessao, 12, 12);
  assert.equal(sem.perdidos, 12);
  assert.equal(com.perdidos, 0);
  const medidas = s => s.pacotes.map(p => [p.onda, p.agua, p.vento]);
  assert.deepEqual(medidas(com), medidas(sem));
  assert.deepEqual(medidas(simular(23, 12, 0)), medidas(com).slice(0, 24));
});

test("nenhum pacote desaparece ou chega antes de ser medido", () => {
  for (const d of [0, 2, 6, 12]) for (const m of [0, 2, 4, 6, 12]) {
    for (let t = 0; t <= fimSessao; t++) {
      const s = simular(t, d, m);
      assert.equal(s.recebidos + s.pendentes + s.perdidos, t + 1);
      assert.equal(s.recebidos, s.pacotes.filter(p => p.chegada !== null).length);
      assert.ok(s.pacotes.every(p => p.chegada === null || (p.chegada >= p.coleta && p.chegada <= t)));
      assert.equal(s.perdidos, Math.max(0, Math.min(t + 1 - inicioFalha, d) - m));
    }
  }
});
