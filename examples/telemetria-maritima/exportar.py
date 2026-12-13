"""Empacota o laboratório com fontes e scripts para uso offline."""

import sys
from base64 import b64encode
from pathlib import Path

BASE = Path(__file__).resolve().parent
PUBLIC = BASE.parents[1] / "frontend/public"


def dados(caminho, tipo):
    conteudo = b64encode((PUBLIC / caminho).read_bytes()).decode("ascii")
    return f"data:{tipo};base64,{conteudo}"


def gerar():
    html = (BASE / "index.html").read_text(encoding="utf-8")
    css = (BASE / "painel.css").read_text(encoding="utf-8")
    licenca = (PUBLIC / "fonts/OFL-ibm-plex-sans.txt").read_text(encoding="utf-8")
    css = css.replace("../../frontend/public/fonts/plex-sans.woff2", dados("fonts/plex-sans.woff2", "font/woff2"))
    html = html.replace("../../frontend/public/mirante.svg", dados("mirante.svg", "image/svg+xml"))
    html = html.replace('<link rel="stylesheet" href="painel.css">', f"<style>/*{licenca}*/\n{css}</style>")
    for arquivo in ("modelo.js", "painel.js"):
        js = (BASE / arquivo).read_text(encoding="utf-8")
        if "</script" in js.lower():
            raise ValueError(f"{arquivo} não pode ser incorporado ao HTML.")
        html = html.replace(f'<script src="{arquivo}"></script>', f"<script>\n{js}\n</script>")
    return html


if __name__ == "__main__":
    sys.stdout.buffer.write(gerar().encode("utf-8"))
