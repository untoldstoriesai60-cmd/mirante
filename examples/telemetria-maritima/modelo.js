// Cada passo representa dez minutos. A janela de falha é fechada à esquerda
// e aberta à direita. O instante da reconexão já tem transmissão normal.
const passo = 10;
const inicioFalha = 24; // 10h, quatro horas após o início da sessão
const fimSessao = 72;

function horario(t) {
  const minutos = 360 + passo * t;
  return [Math.floor(minutos / 60), minutos % 60].map(n => String(n).padStart(2, "0")).join(":");
}

// Séries sintéticas determinísticas para repetir uma sessão com outra memória.
function amostra(t) {
  const arredondar = n => Math.round(100 * n) / 100;
  return {
    coleta: t,
    onda: arredondar(1.35 + 0.29 * Math.sin(t / 2.7) + 0.09 * Math.cos(t * 1.3)
      + 0.84 * Math.exp(-(((t - 28) / 6) ** 2))),
    vento: arredondar(5.7 - 1.46 * Math.sin(t / 4) + 0.64 * Math.cos(t * 1.21)),
    agua: arredondar(23.3 + 0.86 * Math.sin((t - 12) / 18) + 0.08 * Math.sin(t / 2.1)),
    chegada: null,
    estado: "Pendente",
  };
}

function simular(agora, duracao, memoria) {
  if (![agora, duracao, memoria].every(n => Number.isInteger(n) && n >= 0)
    || agora > fimSessao || duracao > fimSessao - inicioFalha) {
    throw new RangeError("Parâmetros da sessão inválidos");
  }
  const volta = inicioFalha + duracao;
  const pacotes = [], fila = [];
  let ultima, recuperados = 0, perdidos = 0;

  for (let t = 0; t <= agora; t++) {
    const pacote = amostra(t);
    pacotes.push(pacote);
    if (t >= inicioFalha && t < volta) {
      fila.push(pacote);
      if (fila.length > memoria) {
        fila.shift().estado = "Perdido";
        perdidos++;
      }
      continue;
    }
    // Premissa do ensaio: a fila inteira é transmitida no primeiro passo online.
    for (const guardado of fila) {
      guardado.chegada = t;
      guardado.estado = "Recuperado";
      recuperados++;
    }
    fila.length = 0;
    pacote.chegada = t;
    pacote.estado = "Direto";
    ultima = pacote;
  }
  return {
    agora, volta, pacotes, ultima, recuperados, perdidos, pendentes: fila.length,
    recebidos: pacotes.length - fila.length - perdidos,
    semSinal: agora >= inicioFalha && agora < volta,
  };
}

if (typeof module !== "undefined") module.exports = { simular, horario, inicioFalha, fimSessao };
