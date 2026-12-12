"""Gera um HTML autônomo da mesma oficina usada pelo Mirante Defesa."""

from base64 import b64encode
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build():
    fonts = ROOT / "frontend/public/fonts"
    font = b64encode((fonts / "plex-sans.woff2").read_bytes()).decode("ascii")
    license_text = (fonts / "OFL-ibm-plex-sans.txt").read_text(encoding="utf-8")
    script = (ROOT / "frontend/src/defesa/oficina.js").read_text(encoding="utf-8")
    if "</script" in script.lower():
        raise ValueError("O componente deve ser seguro para inclusão no HTML.")
    return (
        """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="Oficina de acolhimento civil. Experimente sete dias de distribuição de kits de higiene em um abrigo fictício.">
<meta name="color-scheme" content="light">
<title>Mirante Defesa · Oficina de apoio humanitário</title>
<style>
/* """
        + license_text.strip()
        + """ */
@font-face{font-family:"IBM Plex Sans";font-weight:100 700;src:url(data:font/woff2;base64,"""
        + font
        + """) format("woff2")}
body { background:#f2f5f8; color:#152638; font:15px/1.5 "IBM Plex Sans",sans-serif; margin:0 auto; width:min(1120px,93%); }
header,nav { display:flex;align-items:center;justify-content:space-between;gap:18px;flex-wrap:wrap; }
header { border-bottom:1px solid #d4dde5; padding:21px 0; margin-bottom:28px; }
header a { text-decoration:none; }
.brand { font-weight:600;font-size:21px;letter-spacing:-.04em; }
.brand span { color:#15578e; }
nav { font-size:14px; } a { color:inherit; }
footer {border-top:1px solid #d4dde5; margin-top:20px; padding:20px 0 40px; font-size:14px; color:#526578}
button { cursor:pointer; border:1px solid #acbac7; padding:7px 13px; border-radius: 3px; background:#e7f1fa; color:#15578e; font:inherit;}
@media(max-width:540px){header{gap:9px;margin-bottom:18px;padding:14px 0} nav{font-size:13px;gap:10px}}
</style>
</head>
<body>
<header><a href="https://mirante-gilt.vercel.app/" class="brand">Mirante <span>Defesa</span></a>
<nav><a href="https://mirante-gilt.vercel.app/defesa/sala/">Sala de situação</a><a href="https://mirante-gilt.vercel.app/acolhimento/">Simular vagas</a><button id="offline">Baixar versão offline ↓</button></nav>
</header>
<main><mirante-oficina></mirante-oficina></main>
<noscript>Ative o JavaScript no navegador para usar a oficina.</noscript>
<footer>Abra o HTML baixado mesmo sem internet. Para repetir suas alterações, salve também as premissas em JSON.
Em uma instalação atualizada, abra esse JSON em Defesa → Oficina humanitária e registre a rodada no projeto de treinamento.
<a href="https://github.com/untoldstoriesai60-cmd/mirante/blob/main/docs/defesa.md">Guia do exercício</a></footer>
<script>
"""
        + script
        + """
document.getElementById("offline").onclick = () => {
  download("mirante-defesa.html", "<!doctype html>\\n"+document.documentElement.outerHTML, "text/html;charset=utf-8");
};
</script>
</body>
</html>
"""
    )


if __name__ == "__main__":
    dest = ROOT / "site/defesa/index.html"
    dest.parent.mkdir(exist_ok=True, parents=True)
    dest.write_text(build(), encoding="utf-8")
