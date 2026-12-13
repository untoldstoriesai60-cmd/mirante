"""Gera a sala portátil diretamente dos componentes da aplicação."""

import hashlib
import json
from base64 import b64encode
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend/src/defesa"


def build():
    fonts = ROOT / "frontend/public/fonts"
    font = b64encode((fonts / "plex-sans.woff2").read_bytes()).decode("ascii")
    license_text = (fonts / "OFL-ibm-plex-sans.txt").read_text(encoding="utf-8")
    case = json.loads((ROOT / "backend/app/seed/cedro.json").read_bytes())
    data = json.dumps(case, sort_keys=True, separators=(",", ":"))
    case["fingerprint"] = hashlib.sha256(data.encode()).hexdigest()
    parts = []
    for name in ["motor.js", "vale.js", "sala.js"]:
        lines = (SRC / name).read_text(encoding="utf-8").splitlines()
        parts.append(
            "\n".join(
                s.removeprefix("export ") for s in lines if not s.startswith("import ")
            )
        )
    js = "\n".join(parts)
    style = json.dumps((SRC / "sala.css").read_text(encoding="utf-8"))
    if "</script" in (js + style + data).lower():
        raise ValueError("O conteúdo não pode ser inserido em script.")
    return (
        """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="data:,">
<title>Sala de situação · Mirante Defesa</title>
<meta name="description" content="Simule as 48 horas de uma cheia fictícia. Compare o atendimento em cinco abrigos e prepare a passagem de turno.">
<meta name="theme-color" content="#f6f6f6">
<style>
/* """
        + license_text.strip()
        + """ */
@font-face{font-family:"IBM Plex Sans";font-weight:100 700;src:url(data:font/woff2;base64,"""
        + font
        + """) format("woff2")}
body{color:#171717;background:#f6f6f6;font:14px/1.5 "IBM Plex Sans",sans-serif;margin:auto;width:min(96%,1620px)}
header,nav,footer{display:flex;align-items:center;gap:16px;flex-wrap:wrap}
header,footer{justify-content:space-between;padding:16px 0}
a{color:inherit;text-decoration:none}a:hover{text-decoration:underline}
strong{font-size:19px;letter-spacing:-.04em}strong span,button{color:#000000}
h1{font-size:16px;font-weight:500;color:#565656;border-left:1px solid #d6d6d6;padding-left:16px;margin:0}
button{cursor:pointer;font:inherit;background:#eaeaea;border:1px solid #a3a3a3;padding:6px 13px;border-radius: 3px}
footer,nav{color:#565656;font-size:13px}footer a{text-decoration:underline}
@media(max-width:690px){header{gap:8px}nav,footer{font-size:12px;gap:8px}h1{font-size:14px;padding-left:9px}header div{gap:8px}}
</style>
</head>
<body>
<header>
<nav><a href="https://mirante-gilt.vercel.app/"><strong>Mirante <span>Defesa</span></strong></a><h1>Sala de situação</h1></nav>
<nav><a href="https://mirante-gilt.vercel.app/defesa/">Oficina de kits</a><button id="portable">Baixar sala offline ↓</button></nav>
</header>
<main><mirante-sala></mirante-sala></main>
<noscript>Ative o JavaScript no navegador para usar a sala.</noscript>
<footer><span>Treinamento de defesa civil · Cenário fictício, sem validade operacional. Para retomar suas alterações, baixe também o plano.</span>
<a href="https://github.com/untoldstoriesai60-cmd/mirante/blob/main/docs/sala.md">Método e fontes</a></footer>
<script type="module">
"""
        + js
        + "\nconst scenario="
        + json.dumps(case)
        + ";\nconst css="
        + style
        + """;
document.querySelector("mirante-sala").start(scenario,css);
document.getElementById("portable").onclick=()=>{
  downloadFile("mirante-sala.html","<!doctype html>\\n"+document.documentElement.outerHTML,"text/html;charset=utf-8")
};
</script>
</body>
</html>
"""
    )


if __name__ == "__main__":
    destination = ROOT / "site/defesa/sala/index.html"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(build(), encoding="utf-8")
