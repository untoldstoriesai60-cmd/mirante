// Carta ilustrativa desenhada localmente. As posições são frações do quadro, sem georreferência.
const W = 1000,
  H = 730;
const river =
  "M 327 -45 C 295 49 484 97 461 161 S 260 233 320 311 S 474 398 535 415 S 678 449 630 543 S 556 647 720 780";
const branch = "M 1050 238 C 891 201 895 319 820 315 S 669 293 598 375 Q 577 396 529 414";
const roads = [
  "M -35 438 Q 94 375 130 372 T 368 320 S 550 263 647 260 S 866 197 1044 94",
  "M 65 -45 Q 170 100 181 146 T 250 251 T 353 453 T 427 600 T 609 768",
  "M 605 -30 Q 590 130 574 175 T 549 259 Q 559 332 472 373 T 329 502 T 176 665 L 98 765",
  "M -50 507 C 209 570 240 594 365 565 S 592 492 708 526 S 842 642 874 754",
  "M 955 -45 C 814 88 788 167 786 217 S 821 380 720 487 Q 654 562 621 615 T 312 780",
  "M -35 154 Q 138 161 234 111 T 433 35 T 632 68 T 779 144",
  "M 727 461 Q 813 466 899 531 T 1030 572",
  "M 140 383 L 209 305 Q 246 247 344 191 T 513 187 T 794 201",
  "M 40 750 Q 153 599 165 535 T 104 387 T 82 165",
  "M 385 332 Q 419 262 471 310 T 685 409 T 866 407 L 1030 441",
];
function seeded() {
  let seed = 8035;
  return () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
}

function relief(ctx, random) {
  const grid = Float32Array.from({ length: 65536 }, () => random() * 2 - 1);
  function noise(x, y) {
    const i = x | 0,
      j = y | 0;
    let u = x - i,
      v = y - j;
    u = u * u * (3 - 2 * u);
    v = v * v * (3 - 2 * v);
    const a = i + j * 256;
    return (
      (grid[a] * (1 - u) + grid[a + 1] * u) * (1 - v) + (grid[a + 256] * (1 - u) + grid[a + 257] * u) * v
    );
  }
  const img = ctx.createImageData(W, H),
    z = new Float32Array(W * H);
  for (let y = 0; y < H; y++)
    for (let x = 0; x < W; x++) {
      z[y * W + x] =
        noise(x / 195, y / 195) * 57 +
        noise(x / 86, y / 86) * 19 +
        noise(x / 31, y / 31) * 5 +
        noise(x / 13, y / 13) * 1.8 +
        noise(x / 5, y / 5) * 0.8;
    }
  for (let i = 0; i < z.length; i++) {
    const h = z[i],
      a = z[i - 1] ?? h,
      b = z[i - W] ?? h;
    const line = Math.floor(h / 5) !== Math.floor(a / 5) || Math.floor(h / 5) !== Math.floor(b / 5);
    const light = (h - a + h - b) * 7 + random() * 5 + (line ? 8 : 0) + h * 0.1;
    img.data.set([22 + light, 37 + light, 44 + light, 255], i * 4);
  }
  ctx.putImageData(img, 0, 0);
}

function paint(ctx, d, color, width) {
  ctx.lineWidth = width;
  ctx.strokeStyle = color;
  ctx.stroke(new Path2D(d));
}

export function terrain(sites) {
  const base = document.createElement("canvas");
  base.width = W;
  base.height = H;
  const g = base.getContext("2d"),
    random = seeded();
  relief(g, random);
  // Bairros com quadras, pequenas ruas e vazios de tamanhos diferentes.
  for (const s of [
    ...sites,
    { x: 0.53, y: 0.3 },
    { x: 0.69, y: 0.54 },
    { x: 0.39, y: 0.72 },
    { x: 0.17, y: 0.45 },
    { x: 0.58, y: 0.87 },
  ]) {
    g.save();
    g.translate(s.x * W, s.y * H);
    g.rotate(random() * 1.6 - 0.8);
    const l = 12 + random() * 9,
      h = 10 + random() * 6;
    for (let i = -9; i <= 9; i++)
      for (let j = -8; j <= 8; j++) {
        if (i * i + j * j * 1.24 + random() * 29 > 64) continue;
        const x = i * l,
          y = j * h;
        g.fillStyle = "rgba(148,148,148,.14)";
        g.fillRect(x, y, l - 0.9, h - 0.9);
        g.fillStyle = "#1f1f1f";
        g.fillRect(x + 1, y + 1, l - 3, h - 3);
        for (let k = 0; k < 5; k++) {
          g.fillStyle = "rgba(143,143,143," + (0.12 + random() * 0.3) + ")";
          g.fillRect(
            x + 1.5 + random() * (l - 7),
            y + 1 + random() * (h - 5),
            random() * 4 + 2,
            random() * 2 + 1.3,
          );
        }
      }
    g.restore();
  }
  for (let i = 0; i < 26; i++) {
    const x = random() * W,
      y = random() * H;
    paint(g, "M" + x + " " + y + "q -30 20 -60 5 t -112 78 t -87 70 t -143 40", "#9494944a", 0.8);
  }
  for (const [i, d] of roads.entries()) {
    paint(g, d, "#161616", i < 5 ? 5 : 3);
    paint(g, d, i < 5 ? "#8b8b8b" : "#666666", i < 5 ? 2.5 : 1.4);
  }
  for (let i = 0; i <= 10; i++) {
    paint(g, "M" + i * 100 + " 0v730 M0 " + i * 100 + "h1000", "#ffffff0c", 1);
  }
  for (const [path, size] of [
    [river, 18],
    [branch, 7],
  ]) {
    paint(g, path, "#0b242e", size + 7);
    paint(g, path, "#5295ac", size + 2);
    paint(g, path, "#16455c", size);
  }
  return base;
}

export function drawValley(canvas, base, level, flood) {
  canvas.width = W;
  canvas.height = H;
  const g = canvas.getContext("2d");
  g.drawImage(base, 0, 0);
  if (!flood) return;
  for (const [path, r] of [
    [river, 1],
    [branch, 0.46],
  ]) {
    const w = r * (level * 22 - 7);
    paint(g, path, "#73dcff70", w + 1);
    paint(g, path, "#1a6489bf", w - 1);
    paint(g, path, "#277dada6", w * 0.75);
    paint(g, path, "#268cbd9c", w * 0.52);
    paint(g, path, "#2b97caae", w * 0.29);
    paint(g, path, "#278ec3", r * 14);
    paint(g, path, "#69d5ff", r * 2.5);
  }
}
