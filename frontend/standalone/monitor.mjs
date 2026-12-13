// Gera o mesmo monitor do Atlas sem exigir um servidor do Mirante.
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { build } from "vite";

const root = resolve(import.meta.dirname, "..");
const read = path => readFileSync(resolve(root, path), "utf8");
const data = (path, type) => "data:" + type + ";base64," + readFileSync(resolve(root, path)).toString("base64");
const output = process.argv[2];
if (!output) throw Error("Informe o caminho de saída do HTML.");
const result = await build({
  root, configFile: false, publicDir: false,
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  build: {
    write: false, target: "es2022",
    lib: { entry: resolve(root, "standalone/monitor.tsx"), formats: ["iife"], name: "Mirante" },
  },
});
const bundle = [result].flat().flatMap(part => part.output);
const js = bundle.find(item => item.type === "chunk").code;
const css = bundle.find(item => item.fileName.endsWith(".css")).source
  .replaceAll("/fonts/plex-sans.woff2", data("public/fonts/plex-sans.woff2", "font/woff2"))
  .replaceAll("/fonts/ibm-plex-mono-latin-400-normal.woff2", data("public/fonts/ibm-plex-mono-latin-400-normal.woff2", "font/woff2"));
const notices = [
  ...["react", "react-dom", "scheduler", "lucide-react"].map(name => read("node_modules/" + name + "/LICENSE")),
  ...["sans", "mono"].map(name => read("public/fonts/OFL-ibm-plex-" + name + ".txt")),
].join("\n");
const logo = data("public/mirante.svg", "image/svg+xml");
writeFileSync(output, `<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="${logo}"><title>Monitor ambiental · Mirante Atlas</title>
<style>/*${notices}*/\n${css}
.co-head{display:flex;align-items:center;gap:10px;background:black;color:white;height:54px;padding-inline:max(16px, (100% - 1542px) / 2)}
.co-head strong{font-size:19px;letter-spacing:-.5px}.co-head span{margin-left:8px;color:#ddd;border-left:1px solid #666;padding-left:16px}
</style></head>
<body><header class="co-head"><img src="${logo}" alt="" width="32" height="32"><strong>Mirante</strong><span>Atlas</span></header>
<main id="monitor"></main><script>${js.replace(/<\/script/gi, "<\\/script")}</script></body></html>`);
