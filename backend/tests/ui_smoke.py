"""Teste opcional no Chromium. Use make test-ui. Nunca abre o banco do desenvolvedor."""

import json
import logging
import os
import re
import shutil
import socket
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

import httpx
import respx
import uvicorn
from playwright.sync_api import Page, expect, sync_playwright


def seed_runs():
    from app.db import SessionLocal
    from app.services import ingest

    with SessionLocal() as db, respx.mock:
        pncp = {"numeroControlePNCP": "exemplo", "dataPublicacaoPncp": "2024-08-10T09:00:00",
                "receita": False, "valorGlobal": 1045.75, "unidadeOrgao": {
                    "ufSigla": "PA", "municipioNome": "Altamira", "codigoIbge": "1500602"}}
        respx.get("https://pncp.gov.br/api/consulta/v1/contratos").mock(return_value=httpx.Response(200, json={
            "data": [pncp], "numeroPagina": 1, "totalPaginas": 1, "totalRegistros": 1}))
        contract = ingest.start_run(db, "pncp_contratos", {"data": "2024-08-10"}, "teste")
        assert ingest.execute_run(contract.id)
        route = respx.get(url__regex=r"https://dataserver-coids\.inpe\.br/.*\.csv")
        csv = "id,lat,lon,data_hora_gmt,estado,municipio,frp\n"
        for i in range(28):
            csv += f"teste-{i},-3.20,-51.70,2024-08-10 10:00:00,PARÁ,ALTAMIRA,100\n"
        route.mock(side_effect=[httpx.Response(200, text=csv), httpx.Response(404), httpx.Response(404)])
        params = {"data_fim": "2024-08-10", "dias": 2}
        run = ingest.start_run(db, "inpe_queimadas", params, "teste")
        assert ingest.execute_run(run.id)
        route.mock(return_value=httpx.Response(200, text="arquivo inválido"))
        failed = ingest.start_run(db, "inpe_queimadas", params, "teste")
        # O CSV inválido é intencional. A mensagem persistida será verificada na interface.
        logger = logging.getLogger("app.services.ingest")
        previous = logger.disabled
        try:
            logger.disabled = True
            assert ingest.execute_run(failed.id)
        finally:
            logger.disabled = previous
        return run.id, params


def exercise(page: Page, batch: int, params: dict):
    def button(name):
        page.get_by_role("button", name=name, exact=True).first.click()

    def visible(text):
        expect(page.get_by_text(text, exact=False).first).to_be_visible(timeout=12000)

    def fits():
        main = page.locator("main")
        assert main.evaluate("e => e.scrollWidth <= e.clientWidth"), page.url

    page.goto("/")
    page.get_by_role("link", name="Abrir Atlas").click()
    button("Abrir demonstração")
    page.locator(".case-row").first.click()
    button("Assumir caso")
    visible("Caso assumido")
    page.get_by_text("Resumir no Assistente").click()
    page.get_by_text("Gerar resumo do caso").click()
    visible("Resumo gerado")
    page.get_by_text("Voltar ao caso").click()
    page.get_by_label("Comentário ou justificativa").fill("Análise concluída no teste.")
    button("Encerrar")
    visible("Encerramento")
    with page.expect_download() as export:
        button("Exportar JSON")
    assert json.loads(export.value.path().read_text())["status"] == "closed"

    page.goto("/data")
    page.get_by_text("Consultar falhas").click()
    page.locator("a.list-item").first.click()
    visible("CSV do INPE inválido")
    with page.expect_response(lambda r: r.request.method == "POST" and "/inpe_queimadas/run" in r.url) as retry:
        button("Repetir com os mesmos parâmetros")
    assert retry.value.status == 202 and retry.value.json()["params"] == params
    visible("Na fila")
    page.goto(f"/data?run={batch}")
    visible("Atenção · Arquivos diários do INPE · 1 de 2")
    button("Próxima")
    visible("Página 2")
    page.get_by_label("Tipo de registro").select_option("observation")
    row = page.locator("details").filter(has_text="uf:PA").first
    row.locator("summary").click()
    with page.expect_response(lambda r: "/analytics/series?" in r.url) as series:
        row.get_by_text("Ver série atual").click()
    assert series.value.json()["entity_id"] == "uf:PA"
    page.locator("textarea").fill("SELECT type, count(*) FROM entities GROUP BY 1")
    button("Executar")
    visible("linhas ·")
    expect(page.locator("td").filter(has_text="usina")).to_have_count(1)

    page.goto("/scenarios")
    button("Simular (1.000 Monte Carlo)")
    visible("Valor de exemplo")
    visible("Abrir cenário")
    button("Rede logística")
    button("Simular interrupção")
    visible("UFs afetadas")
    button("Queimadas × infraestrutura")
    button("Simular")
    visible("Sem focos registrados")
    page.locator(".list-item").filter(has_text="Macro ·").get_by_role("button").click()
    visible("Voltar ao simulador")
    visible("Valor de exemplo")

    page.goto("/geo")
    visible("Ruas indisponíveis")
    page.get_by_label("Usinas").uncheck()
    for days in (4, 7):
        page.locator('input[type="range"]').fill(str(days))
        button("Aplicar")
        visible(f"Focos em {days} dia(s)")
    with page.expect_download() as export:
        button("GeoJSON")
    data = json.loads(export.value.path().read_text())
    layers = {f["properties"]["camada"] for f in data["features"]}
    assert data["type"] == "FeatureCollection" and "porto" in layers and "usina" not in layers

    page.set_viewport_size({"width": 390, "height": 844})
    for path, text in [("/search?q=monte", "Casos de triagem"), ("/agents", "Configuração"),
                       ("/governance", "Trilha de auditoria"), ("/scenarios", "Abrir cenário"),
                       (f"/data?run={batch}", "Registros com origem"), ("/ontology", "UHE Belo Monte")]:
        page.goto(path)
        visible(text)
        fits()
    page.get_by_role("link", name="UHE Belo Monte").first.click()
    button("Calcular risco operacional")
    visible("sem dados")
    page.get_by_text("Ver no grafo").click()
    visible("Ficha completa")
    button("Encontrar rota")
    visible("conexões")
    fits()


def exercise_workspace(page: Page):
    page.set_viewport_size({"width": 1440, "height": 960})

    def button(name):
        page.get_by_role("button", name=name, exact=True).first.click()

    def show(text):
        expect(page.get_by_text(text, exact=False).first).to_be_visible(timeout=12000)

    def mobile():
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(250)
        assert page.locator("main").evaluate("e => e.scrollWidth <= e.clientWidth"), page.url
        page.set_viewport_size({"width": 1440, "height": 960})

    page.goto("/governance")
    page.get_by_label("Nome do projeto").fill("Painéis de teste")
    page.get_by_label("Simulação de Belo Monte").check()
    button("Criar projeto")
    project = page.get_by_label("Gerenciar projeto")
    expect(project.locator("option:checked")).to_have_text("Painéis de teste")
    pid = project.input_value()

    page.goto("/data?view=import")
    csv = (Path(__file__).resolve().parents[2] / "docs/exemplo-serie.csv").read_text(encoding="utf-8")
    page.locator('input[type="file"]').set_input_files({
        "name": "revisao.csv", "mimeType": "text/csv", "buffer": csv.encode(),
    })
    button("Gerar prévia")
    show("Mapeie as colunas")
    page.get_by_label("Identificador após").fill("producao_demo")
    page.get_by_label("Nome do indicador").fill("Produção de exemplo")
    page.get_by_label("Unidade").fill("MW")
    mobile()
    button("Publicar série")
    show("Série publicada")
    page.get_by_text("Consultar no Assistente").click()
    button("Resumir série")
    show("Modelo indisponível")
    page.locator("button.cite").first.click()
    show("22,4 MW")
    show("Ver série")
    mobile()

    page.goto(f"/dashboards?project={pid}")
    button("Adicionar bloco")
    page.get_by_role("combobox", name="Indicador", exact=True).select_option("local.producao_demo")
    page.get_by_role("combobox", name="Entidade", exact=True).select_option("uf:PA")
    show("22,4 MW")
    page.get_by_label("Nome do painel").fill("Painel do Pará")
    page.get_by_label("Compartilhar com o projeto").check()
    button("Salvar painel")
    show("Alterações salvas")
    page.reload()
    show("22,4 MW")
    mobile()

    page.goto(f"/workflows?project={pid}")
    page.locator(".palette-item").filter(has_text="Testar indicador").click()
    button_up = page.locator("button[title='Mover para cima']").last
    button_up.click()
    page.get_by_role("combobox", name="Indicador", exact=True).select_option("local.producao_demo")
    page.get_by_role("combobox", name="Entidade", exact=True).select_option("uf:PA")
    page.get_by_label("Limite", exact=True).fill("20")
    mobile()
    button("Salvar pipeline")
    show("Alterações salvas")
    button("Executar pipeline")
    show("Aguardando aprovação")
    mobile()
    page.get_by_label("Justificativa da decisão").first.fill("Registros conferidos")
    button("Aprovar e assumir")
    show("Concluído")
    show("Registros conferidos")
    page.goto(f"/?project={pid}")
    show("Em análise")


def exercise_products(page: Page):
    def link(label):
        return page.get_by_role("link", name=label, exact=True)

    def button(label):
        return page.get_by_role("button", name=label, exact=True)

    def title(label):
        expect(page.locator("main h1")).to_have_text(label)

    page.goto("/")
    title("Áreas de trabalho")
    search = page.get_by_label("Pesquisar no Mirante")
    page.keyboard.press("Control+k")
    expect(search).to_be_focused()
    search.fill("teste")
    page.keyboard.press("Meta+k")
    expect(search).to_be_focused()
    assert search.evaluate("el => el.selectionEnd - el.selectionStart") == 5
    search.fill("")
    expect(page.get_by_role("navigation", name="Produtos").get_by_role("link")).to_have_count(6)
    link("Abrir Defesa").click()
    expect(page).to_have_url(re.compile(r"/defesa/cop$"))
    link("Prontidão institucional").click()
    title("Prontidão institucional")
    page.locator(".cr-modes button").filter(has_text="Saúde militar").click()
    button("Iniciar exercício").click()
    expect(page.locator(".cr-inform")).to_contain_text("Três hospitais")
    peer = page.context.browser.new_page(locale="pt-BR")
    try:
        peer.goto(page.url)
        expect(peer.locator(".cr-inform")).to_contain_text("Três hospitais")
        page.get_by_label("Comentário sobre C1.1").fill("Conferir carga do arquivo.")
        button("Comentar na medição").click()
        expect(peer.locator(".cr-journal")).to_contain_text("Conferir carga", timeout=10000)
        link("Rastrear medição no Núcleo →").click()
        title("Ontologia de continuidade")
        expect(page.locator(".cr-edges")).to_contain_text("provém de")
        link("IA · Relatórios").click()
        title("Avaliar relatórios")
        button("Usar dados do corte").click()
        page.get_by_label("Falta · C1.1").fill("0")
        button("Avaliar agora").click()
        expect(page.locator(".cr-score")).to_contain_text("75%")
        button("Usar dados do corte").click()
        button("Avaliar agora").click()
        expect(page.locator(".cr-score")).to_contain_text("100%")
        button("Registrar relatório").click()
        page.get_by_label("Parecer sobre o relatório").fill("Contagem ausente registrada.")
        button("Aceitar relatório").click()
        expect(page.locator(".cr-note")).to_contain_text("Aceito")
        with page.expect_download() as report_file:
            button("Baixar TXT").click()
        assert "4 de 4 serviços consistentes" in report_file.value.path().read_text()
        link("Defesa · Quadro").click()
        button("Liberar informe").click()
        expect(peer.locator(".cr-inform")).to_contain_text("A coordenação", timeout=10000)
        link("06h").click()
        expect(page.locator(".cr-alert")).to_contain_text("Histórico")
    finally:
        peer.close()
    link("Sala de situação").click()
    title("Sala de situação")
    desk = page.locator("mirante-sala")
    button("Por turnos").click()
    expect(desk.locator(".stats strong").first).to_have_text("D1 · 06h")
    page.get_by_label("Módulos × 10 vagas").select_option("1")
    button("Incluir no plano").click()
    expect(button("Retirar decisão de Ginásio Central")).to_be_visible()
    button("Fechar turno").click()
    button("Continuar editando").click()
    for step in range(9):
        expect(desk.locator(".identity")).to_contain_text(f"Turno {step + 1} / 9")
        expect(desk.locator(".tracks, .mini, .delay, [data-act=tab-plan]")).to_have_count(0)
        if step:
            expect(button("Retirar decisão de Ginásio Central")).to_have_count(0)
        button("Fechar turno").click()
        button("Confirmar e avançar" if step < 8 else "Concluir exercício").click()
    expect(desk.locator(".delay")).to_be_visible()
    button("Limpar plano").click()
    button("Situação").click()
    button("Ir para D1 · 18h").click()
    expect(desk.locator(".stats strong")).to_have_text(["D1 · 18h", "3,8 m", "4 / 5", "27*", "18"])
    page.get_by_label("Módulos × 10 vagas").select_option("2")
    page.get_by_label("Lotes × 10 kits").select_option("2")
    button("Incluir no plano").click()
    expect(desk.locator(".stats strong")).to_have_text(["D1 · 18h", "3,8 m", "4 / 5", "7*", "3"])
    button("Referência").click()
    expect(desk.locator(".stats strong").last).to_have_text("18")
    button("Meu plano").click()
    button("Horário anterior").click()
    button("Boletim").click()
    with page.expect_download() as bulletin:
        button("Baixar boletim").click()
    earlier = bulletin.value.path().read_text()
    assert "Sem reforços até este horário" in earlier
    button("Próximo horário").click()
    verify = page.get_by_label("Selecionar boletim TXT")
    verify.set_input_files(bulletin.value.path())
    expect(desk.locator(".success")).to_contain_text("Boletim compatível com o plano aberto até D1 12h")
    expect(desk.locator(".stats strong").first).to_have_text("D1 · 12h")
    altered = earlier.replace("Sem reforços até este horário.", "Reforços adicionais.")
    verify.set_input_files({"name": "alterado.txt", "mimeType": "text/plain", "buffer": altered.encode()})
    expect(desk.locator(".error")).to_contain_text("Primeira divergência na linha")
    verify.set_input_files(bulletin.value.path())
    expect(desk.locator(".success")).to_contain_text("Boletim compatível")
    expect(desk.locator(".error")).to_have_count(0)
    button("Plano · 1").click()
    with page.expect_download() as plan:
        button("Baixar plano").click()
    button("Limpar plano").click()
    page.get_by_label("Abrir plano JSON").set_input_files(plan.value.path())
    expect(desk.locator(".compare")).to_contain_text("74 → 54")
    expect(desk.locator(".delay")).to_contain_text("aumenta em 8")
    with page.expect_download() as review:
        button("Baixar revisão das 48 h").click()
    assert "Kits em falta | 74 | 54 | 62" in review.value.path().read_text()
    with page.expect_response(lambda r: r.url.endswith("/shelter-plans") and r.request.method == "POST") as result:
        button("Registrar no projeto").click()
    expect(page.locator("main")).to_contain_text("registrado para revisão")
    server = page.request.get(result.value.url + "/" + str(result.value.json()["id"])).json()
    assert desk.evaluate("e=>e.result") == server["result"]
    page.get_by_role("link", name="Conferir plano #").click()
    page.get_by_label("Conclusão sobre o plano").select_option("accepted")
    expect(button("Registrar revisão")).to_be_disabled()
    page.get_by_label("Conferi os períodos").check()
    button("Registrar revisão").click()
    expect(button("Confirmar recebimento")).to_be_disabled()
    page.get_by_label("Conferi os períodos").check()
    button("Confirmar recebimento").click()
    expect(page.locator("main")).to_contain_text("Recebimento confirmado")
    page.reload()
    expect(page.locator("main")).to_contain_text("Recebimento confirmado")
    link("Reabrir como cópia").click()
    expect(button("Plano · 1")).to_be_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    button("Avançar seis horas").click()
    expect(desk.locator(".stats strong").first).to_have_text("D2 · 00h")
    assert page.locator("main").evaluate("e => e.scrollWidth <= e.clientWidth")
    page.set_viewport_size({"width": 1440, "height": 960})
    link("Oficina humanitária").click()
    title("Oficina humanitária")
    workshop = page.locator("mirante-oficina")
    expect(workshop.locator("#peak")).to_have_text("25")
    page.get_by_label("Dia da entrega extra").select_option("3")
    expect(workshop.locator("#peak")).to_have_text("0")
    button("Dia anterior").click()
    expect(workshop.locator("#focusDay")).to_have_text("Dia 2 de 7")
    with page.expect_download() as premises:
        button("Salvar premissas").click()
    button("Restaurar exemplo").click()
    expect(workshop.locator("#peak")).to_have_text("25")
    page.get_by_label("Abrir JSON de exercício").set_input_files(premises.value.path())
    expect(workshop.locator("#peak")).to_have_text("0")
    button("Registrar rodada no projeto").click()
    expect(page.locator(".defense-room .notes")).to_contain_text("registrada.")
    page.locator("main").get_by_role("link", name="Rodadas e revisões", exact=True).click()
    page.locator('select[aria-label^="Resultado da revisão"]').select_option("reproduced")
    button("Confirmar revisão").click()
    expect(page.locator("main")).to_contain_text("Conferência individual")
    page.reload()
    expect(page.locator("main")).to_contain_text("Resultado reproduzido")
    page.goto("/")
    link("Abrir Atlas").click()
    title("Visão nacional")
    expect(link("Catálogo de dados")).to_have_count(0)
    link("Globo 3D").click()
    expect(page.get_by_test_id("population-uf")).to_have_text("46.179.008")
    button("Selecionar 2006").click()
    button("Próximo ano disponível").click()
    expect(button("Selecionar 2008")).to_have_attribute("aria-pressed", "true")
    with page.expect_download() as series:
        button("Baixar série CSV").click()
    rows = series.value.path().read_text(encoding="utf-8-sig").splitlines()
    assert len(rows) == 23 and rows[-1] == "2026;SP;46179008;214211951"
    link("Linha do tempo").click()
    page.get_by_label("UF associada").select_option("PA")
    page.get_by_label("Tipo de evento").select_option("fire")
    button("Filtrar").click()
    expect(page.locator(".timeline-row")).to_have_count(28)
    expect(page.locator(".territory-map circle")).to_have_count(28)
    with page.expect_download() as download:
        button("Baixar GeoJSON").click()
    features = json.loads(download.value.path().read_text())["features"]
    assert len(features) == 28 and all(f["properties"]["entity"] == "uf:PA" for f in features)
    button("Salvar recorte").click()
    page.get_by_label("Nome do recorte").fill("Focos no Pará")
    button("Salvar filtros aplicados").click()
    saved = page.get_by_label("Recorte salvo")
    expect(saved.locator("option:checked")).to_contain_text("Focos no Pará")
    saved_id = saved.input_value()
    button("Limpar").click()
    expect(page.get_by_label("UF associada")).to_have_value("")
    saved.select_option(saved_id)
    expect(page.get_by_label("UF associada")).to_have_value("PA")
    expect(page.locator(".timeline-row")).to_have_count(28)
    page.locator(".timeline-row").first.get_by_role("link", name="Coleta #").click()
    title("Catálogo de dados")
    expect(link("Linha do tempo")).to_have_count(0)
    button("Trocar produto").click()
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)
    link("Contratações públicas").click()
    title("Contratações públicas")
    button("PA · Pará").click()
    expect(page.get_by_text("Municípios · PA")).to_be_visible()
    page.get_by_label("Buscar local").fill("1500602")
    expect(page.locator(".contract-table tbody")).to_contain_text("Altamira")
    link("Abrir no Atlas").click()
    expect(page.locator(".timeline-row")).to_have_count(1)
    page.get_by_role("link", name="Ver municípios no Núcleo").click()
    expect(page.get_by_text("Municípios · PA")).to_be_visible()
    link("Linhagem do dia").click()
    expect(page.get_by_text("Revisões de 10/08/2024")).to_be_visible()
    link("Linhagem de dados").click()
    title("Linhagem de dados")
    page.get_by_role("combobox", name="Indicador", exact=True).select_option("local.producao_demo")
    page.get_by_role("combobox", name="Entidade", exact=True).select_option("uf:PA")
    expect(link("Triagem assistida")).to_be_visible()
    link("Painel do Pará").click()
    title("Painéis")
    expect(page.get_by_label("Painel salvo").locator("option:checked")).to_contain_text("Painel do Pará")
    link("Linhagem").click()
    link("Testar busca").click()
    title("Avaliações")
    page.get_by_label("Pergunta").fill("Qual a produção de exemplo no Pará?")
    button("Executar testes").click()
    expect(page.get_by_text("Encontrou a evidência", exact=True)).to_be_visible()
    button("Executar e salvar no projeto").click()
    expect(button("Exportar busca")).to_be_visible()
    button("Executar e salvar no projeto").click()
    expect(page.locator("main")).to_contain_text("Referência sem alteração.")
    page.reload()
    page.get_by_label("Execução salva").select_option(index=1)
    expect(page.get_by_label("Pergunta", exact=True)).to_have_value("Qual a produção de exemplo no Pará?")
    button("Trocar produto").click()
    page.get_by_role("dialog").get_by_role("link", name="Infra Infraestrutura").click()
    title("Monitoramento")
    expect(page.get_by_text("Desativado", exact=True)).to_be_visible()
    link("Ver fila").click()
    expect(page.get_by_label("Filtrar execução")).to_have_value("queued")
    page.set_viewport_size({"width": 390, "height": 844})
    button("Abrir navegação").click()
    page.get_by_role("dialog").get_by_role("link", name="IA Inteligência artificial").click()
    title("Assistente de pesquisa")
    for path in ["/", "/atlas/linha-do-tempo", "/nucleo/contratos", "/nucleo/linhagem", "/ia/avaliacoes", "/infra"]:
        page.goto(path)
        expect(page.locator("main h1")).to_be_visible()
        page.wait_for_timeout(250)
        assert page.locator("main").evaluate("e => e.scrollWidth <= e.clientWidth"), path


def exercise_studio(page):
    page.set_viewport_size({"width": 1440, "height": 960})

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    page.goto("/atlas/cadastros")
    button("Novo cadastro").click()
    page.get_by_label("Nome do cadastro").fill("Base de teste")
    page.get_by_label("UF do cadastro").select_option("PA")
    page.get_by_label("Latitude").fill("-1.45")
    page.get_by_label("Longitude").fill("-48.5")
    button("Salvar cadastro").click()
    page.get_by_role("link", name="Monitorar área").first.click()
    expect(page.get_by_label("Raio de um cadastro").locator("option:checked")).to_contain_text("Base de teste")
    page.get_by_label("Nome do monitor").fill("Área de Belém")
    button("Iniciar monitor").click()
    expect(page.get_by_text("Referência inicial", exact=True)).to_be_visible()
    button("Pausar").click()
    button("Retomar").click()
    button("Verificar").click()
    button("Ver referência").click()
    expect(page.locator("main")).to_contain_text("Base de teste · Raio")
    page.goto("/nucleo/aplicativos")
    page.get_by_label("Nome do aplicativo").fill("Operação Belém")
    button("Analisar documento").click()
    button("Pré-visualizar").click()
    expect(page.locator(".app-blocks")).to_have_attribute("inert", "")
    button("Voltar à edição").click()
    button("Salvar aplicativo").click()
    expect(page.get_by_label("Aplicativo salvo").locator("option:checked")).to_contain_text("Operação Belém")
    page.reload()
    page.get_by_role("link", name="Ler PDF e conferir trechos").click()
    sample = page.context.browser.new_page()
    sample.set_content("<p>O prazo para envio vence em dez dias.</p>")
    pdf = sample.pdf()
    sample.close()
    page.locator("input[type=file]").set_input_files({"name": "teste.pdf", "mimeType": "application/pdf", "buffer": pdf})
    page.get_by_label("Pergunta ao PDF").fill("prazo para envio")
    button("Buscar trechos").click()
    button("Página 1").click()
    expect(page.locator(".excerpt").last).to_contain_text("dez dias")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.locator("main").evaluate("e => e.scrollWidth <= e.clientWidth"), page.url
    for path in ["/atlas/cadastros", "/nucleo/monitores", "/nucleo/aplicativos"]:
        page.goto(path)
        expect(page.locator("main h1")).to_be_visible()
        page.wait_for_timeout(250)
        assert page.locator("main").evaluate("e => e.scrollWidth <= e.clientWidth"), path


def exercise_solutions(page):
    page.set_viewport_size({"width": 1440, "height": 960})

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    page.goto("/ontology")
    button("Criar tipo").click()
    page.get_by_label("Nome do tipo").fill("Equipe local")
    page.get_by_label("Chave do tipo").fill("equipe_local")
    button("Adicionar campo").click()
    page.get_by_label("Chave do campo").fill("quantidade")
    page.get_by_label("Formato").select_option("integer")
    page.get_by_label("Obrigatório").check()
    button("Salvar tipo").click()
    page.get_by_text("Nova entidade", exact=True).click()
    page.get_by_label("Nome *", exact=True).fill("Equipe A")
    page.get_by_label("quantidade").fill("8")
    button("Criar Equipe local").click()
    expect(page.get_by_role("link", name="Equipe A", exact=True)).to_be_visible()
    button("Relações").click()
    page.get_by_text("Definir relação entre tipos").click()
    page.get_by_label("Chave da relação").fill("equipe_atende")
    page.get_by_label("Nome da relação").fill("Atende")
    button("Salvar relação").click()
    page.get_by_label("Entidade de origem").select_option(index=1)
    page.get_by_label("Entidade de destino").select_option("uf:PA")
    button("Vincular entidades").click()
    expect(page.get_by_text("Ver vínculo na entidade")).to_be_visible()

    page.goto("/solucoes")
    with page.expect_download() as dl:
        page.get_by_title("Exportar Saúde", exact=True).click()
    manifest = json.loads(dl.value.path().read_text(encoding="utf-8"))
    assert "owner" not in manifest and "project_id" not in manifest
    page.get_by_text("Importar extensão do projeto").click()
    page.get_by_label("Manifesto JSON").fill(json.dumps(dict(manifest, key="teste", name="Saúde local")))
    button("Validar extensão").click()
    button("Instalar no projeto").click()
    page.get_by_role("heading", name="Saúde local", exact=True).click()
    expect(page.locator("main")).to_contain_text("Ipea/geobr · abril de 2026")
    page.locator(".territory-map path[aria-label^='Pará ·']").click()
    expect(page.locator(".territory-map circle").first).to_be_visible()
    page.get_by_label("Pesquisar no recorte").fill("150140")
    page.get_by_label("Comparar Belém", exact=True).check()
    page.get_by_role("link", name="Criar gêmeo").click()
    expect(page.get_by_label("Nome do gêmeo")).to_have_value("Belém")
    page.locator('input[name="capacity"]').fill("100")
    page.locator('input[name="demand"]').fill("112")
    page.get_by_label("Fonte e data da medição").fill("Teste fictício")
    button("Salvar gêmeo").click()
    page.get_by_label("Justificativa").fill("Revisão da demanda")
    page.locator('input[name="demand"]').fill("109")
    button("Pré-visualizar ação").click()
    button("Confirmar ação").click()
    expect(page.locator("main")).to_contain_text("Ação registrada no histórico.")
    page.get_by_label("Capacidade extra").fill("20")
    button("Simular").click()
    page.get_by_label("Nome da simulação").fill("Expansão de teste")
    button("Guardar cenário").click()
    expect(button("Cenário salvo")).to_be_visible()
    page.reload()
    expect(page.locator("main")).to_contain_text("Expansão de teste")
    button("Criar aplicativo pessoal").click()
    expect(page.get_by_role("link", name="Abrir gêmeos digitais")).to_be_visible()
    page.get_by_text("Modelos da biblioteca", exact=True).click()
    with page.expect_download() as download:
        button("Exportar modelo salvo").click()
    template = json.loads(download.value.path().read_text(encoding="utf-8"))
    assert set(template) == {"kind", "name", "items"}
    assert template["kind"] == "application" and "Belém" not in str(template)
    page.get_by_label("Importar modelo salvo").set_input_files(download.value.path())
    page.get_by_label("Nome da cópia").fill("Aplicativo do ambulatório")
    button("Validar e criar cópia").click()
    expect(page.get_by_label("Aplicativo salvo").locator("option:checked")).to_contain_text("Aplicativo do ambulatório")
    page.set_viewport_size({"width": 390, "height": 844})
    for path in ["/solucoes", "/solucoes?setor=saude", "/solucoes?setor=teste&aba=unidades", "/ontology"]:
        page.goto(path)
        expect(page.locator("main h1")).to_be_visible()
        page.wait_for_timeout(300)
        assert page.locator("main").evaluate("e => e.scrollWidth <= e.clientWidth"), path


def exercise_center(page):
    page.set_viewport_size({"width": 1440, "height": 960})
    page.goto("/nucleo/operacoes")
    expect(page.get_by_role("heading", name="Centro de operações")).to_be_visible()
    page.get_by_label("Título", exact=True).fill("Turno da tarde")
    page.get_by_label("Finalidade", exact=True).fill("Planejar a passagem de turno")
    page.get_by_label("Mensagem", exact=True).fill("Validar dados do Pará")
    page.get_by_role("combobox", name="Acesso").select_option("restricted")
    page.get_by_label("Nota reservada ao autor").fill("Conteúdo reservado de teste")
    page.get_by_role("button", name="Publicar informe").click()
    expect(page.get_by_text("Turno da tarde", exact=True)).to_be_visible()
    expect(page.get_by_text("Conteúdo reservado de teste")).to_be_hidden()
    page.get_by_label("Comentário", exact=True).fill("Recebido no plantão seguinte")
    page.get_by_role("button", name="Comentar", exact=True).click()
    expect(page.locator("article .delta").filter(has_text="Recebido no plantão seguinte")).to_be_visible()
    with page.expect_download() as download:
        page.get_by_role("button", name="Exportar recibos").click()
    receipt = json.loads(download.value.path().read_text(encoding="utf-8"))
    assert receipt["documents"][0]["version"] == 2 and receipt["documents"][0]["valid"]
    assert "reservado" not in str(receipt)
    page.set_viewport_size({"width": 390, "height": 844})
    page.get_by_label("Gerar minuta com IA").check()
    expect(page.get_by_text("Só os quatro totais", exact=False)).to_be_visible()
    assert page.locator("main").evaluate("e => e.scrollWidth <= e.clientWidth")


def exercise_municipal(page):
    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    page.set_viewport_size({"width": 1440, "height": 1024})
    page.goto("/solucoes")
    page.get_by_text("Importar extensão do projeto").click()
    page.get_by_label("Arquivo da extensão").set_input_files(
        Path(__file__).resolve().parents[2] / "biblioteca/abrigos.json"
    )
    button("Validar extensão").click()
    button("Instalar no projeto").click()
    page.get_by_role("heading", name="Abrigos temporários", exact=True).click()
    button("Novo gêmeo").click()
    expect(page.locator('input[name="capacity"]')).to_have_value("80")
    button("Salvar gêmeo").click()
    expect(page.get_by_label("Horizonte em dias")).to_have_value("7")
    expect(page.get_by_label("Capacidade extra")).to_have_value("20")
    expect(page.get_by_role("link", name="Criar ação", exact=True)).to_have_count(0)
    button("Simular").click()
    expect(page.get_by_label("Nome da simulação")).to_be_visible()
    page.goto("/atlas/municipios?uf=PA&cidade=1501402")
    expect(page.locator(".municipal-map .in-scope")).to_have_count(144)
    expect(page.get_by_text("IBGE 1501402")).to_be_visible()
    button("Comparar município").click()
    page.get_by_label("Buscar na lista").fill("santarem")
    button("Santarém").click()
    button("Comparar município").click()
    expect(page.get_by_text("Comparar municípios da UF · 2/5")).to_be_visible()
    page.get_by_role("combobox", name="Critério de seleção").select_option("none")
    expect(page.locator(".municipal-map .in-scope")).to_have_count(26)
    with page.expect_download() as geo:
        button("GeoJSON").click()
    assert len(json.loads(geo.value.path().read_bytes())["features"]) == 26
    with page.expect_download() as saved:
        button("Salvar recorte").click()
    button("Limpar filtros").click()
    page.get_by_label("Abrir recorte municipal").set_input_files(saved.value.path())
    expect(page.get_by_text("0 entradas · 0 saídas", exact=False)).to_be_visible()
    expect(page.get_by_text("Valores iguais nos municípios em comum.")).to_be_visible()
    sample = json.loads(saved.value.path().read_bytes())
    assert sample["format"] == "mirante.municipios/v2" and len(sample["values"]) == 26

    def reopen():
        page.get_by_label("Abrir recorte municipal").set_input_files(
            {"name": "exemplo.json", "mimeType": "application/json", "buffer": json.dumps(sample).encode()}
        )

    code = sample["ids"][0]
    sample["values"][code]["population"] += 10
    sample["values"][code]["units"] += 1
    reopen()
    expect(page.get_by_text("1 município com valores diferentes")).to_be_visible()
    table = page.get_by_role("table", name="Diferenças nos indicadores municipais")
    expect(table.locator("tbody tr")).to_have_count(2)
    with page.expect_download() as differences:
        button("Baixar diferenças").click()
    csv = differences.value.path().read_text(encoding="utf-8-sig").splitlines()
    assert len(csv) == 3 and csv[1].startswith(code + ";") and csv[1].endswith(";-10")
    assert csv[2].endswith(";-1")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.locator("main").evaluate("e => e.scrollWidth <= e.clientWidth")
    table.get_by_role("button").first.click()
    expect(page.get_by_text("IBGE " + code)).to_be_visible()
    page.set_viewport_size({"width": 1440, "height": 1000})
    sample["values"][code]["basic"] = -1
    reopen()
    expect(page.get_by_text("Não foi possível abrir o recorte.", exact=False)).to_be_visible()
    expect(table).to_have_count(0)
    del sample["values"][code]
    reopen()
    expect(page.get_by_text("Não foi possível abrir o recorte.", exact=False)).to_be_visible()
    del sample["values"]
    sample["format"] = "mirante.municipios/v1"
    sample["ids"][0] = "1501402"
    reopen()
    expect(page.get_by_text("Arquivo v1", exact=False)).to_be_visible()
    expect(page.get_by_text("1 entrada · 1 saída", exact=False)).to_be_visible()
    page.goto("/atlas/municipios?uf=PA&cidade=1501402")
    page.get_by_role("link", name="Criar ação", exact=True).click()
    page.get_by_label("Resultado esperado").fill("Verificar os cadastros da capital")
    button("Registrar ação").click()
    expect(page.get_by_text("Histórico · v1", exact=True)).to_be_visible()
    for index, name in enumerate(["Iniciar", "Enviar à revisão", "Concluir"], start=2):
        page.locator(".plan-detail textarea").fill("Conferência da equipe")
        button(name).click()
        expect(page.get_by_text(f"Histórico · v{index}")).to_be_visible()
    with page.expect_download() as history:
        button("Exportar histórico").click()
    action = json.loads(history.value.path().read_bytes())["item"]
    assert action["source"]["city"]["id"] == "1501402" and action["state"] == "done"
    page.get_by_text("Resultados do projeto", exact=False).click()
    with page.expect_download() as report:
        button("Baixar indicadores").click()
    results = json.loads(report.value.path().read_bytes())
    assert results["periods"][0]["linked"] >= 1 and "assignee" not in str(results)
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.locator("main").evaluate("e => e.scrollWidth <= e.clientWidth")
    page.goto("/atlas/municipios?uf=MT&cidade=5101837")
    expect(page.get_by_text("IBGE 5101837")).to_be_visible()
    assert page.locator("main").evaluate("e => e.scrollWidth <= e.clientWidth")


def exercise_health(page: Page):
    """Saúde: hospital sintético, central de capacidade e rede. Telas com paciente pedem checkpoint (428)."""
    page.set_viewport_size({"width": 1440, "height": 960})
    page.goto("/saude")
    page.get_by_role("button", name="Criar hospital de demonstração").click()
    expect(page.locator("main h1")).to_have_text("Central de capacidade")
    expect(page.locator(".hosp-demo")).to_contain_text("dados sintéticos")
    expect(page.locator(".hosp-alerts li").first).to_be_visible()
    expect(page.locator(".nedocs-head strong")).to_have_text(re.compile(r"^\d+$"))
    page.get_by_role("link", name="Rede de saúde", exact=True).click()
    expect(page.locator("main h1")).to_have_text("Rede de saúde")
    expect(page.locator("table.hosp-net tbody tr")).to_have_count(4)
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/saude")
    expect(page.locator("main h1")).to_have_text("Central de capacidade")
    assert page.locator("main").evaluate("e => e.scrollWidth <= e.clientWidth")
    page.set_viewport_size({"width": 1440, "height": 960})


def exercise_command_post(page: Page):
    """Posto de comando sem internet: IA local propõe, coordenação aprova, conflito somado, pendrive."""
    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def shelter(side, name):
        return page.locator(".posto-side" if side == "Posto de comando" else ".central-side").get_by_role(
            "img", name=re.compile(name))

    page.set_viewport_size({"width": 1440, "height": 960})
    page.goto("/defesa/posto")
    expect(page.locator("main h1")).to_have_text("Posto de comando na borda")
    button("Criar cenário").click()
    expect(shelter("Posto de comando", "Ulbra")).to_have_attribute("aria-label", re.compile("98%"))
    expect(page.locator("main")).to_contain_text("não foi replicado para o posto")
    button("1. Cortar a conexão").click()
    expect(page.locator("main")).to_contain_text("sem conexão")
    button("2. IA local propõe").click()
    expect(page.locator("main")).to_contain_text("familias: 72")
    button("Aprovar e executar").click()
    expect(page.locator("main")).to_contain_text("ação executada no posto")
    expect(shelter("Posto de comando", "Sesi")).to_have_attribute("aria-label", re.compile("67%"))
    button("4. Enquanto isso, na central").click()
    expect(shelter("Central", "Sesi")).to_have_attribute("aria-label", re.compile("50%"))
    button("5. Reconectar").click()
    button("6. Sincronizar").click()
    expect(page.locator("main")).to_contain_text("1 conflito(s)")
    page.get_by_role("button", name=re.compile("^Somar as duas chegadas")).click()
    expect(page.locator("main")).to_contain_text("decisão sincronizada")
    expect(shelter("Central", "Sesi")).to_have_attribute("aria-label", re.compile("79%"))
    expect(shelter("Posto de comando", "Sesi")).to_have_attribute("aria-label", re.compile("79%"))
    button("8. Levar por pendrive").click()
    expect(page.locator("main")).to_contain_text("importado na central: aplicado")
    page.goto("/ia/governanca")
    expect(page.locator("main h1")).to_have_text("IA governada")
    page.get_by_role("tab", name="Registro de execuções").click()
    page.locator("table tbody tr").first.click()
    expect(page.locator("main")).to_contain_text("Pedido:")
    page.get_by_role("tab", name="Avaliações de agentes").click()
    expect(page.locator("main")).to_contain_text("Planejador não lê dados pessoais")
    page.goto("/infra/borda")
    expect(page.locator("main")).to_contain_text("posto-canoas")
    page.set_viewport_size({"width": 390, "height": 844})
    for path in ["/defesa/posto", "/ia/governanca", "/infra/borda"]:
        page.goto(path)
        expect(page.locator("main h1")).to_be_visible()
        page.wait_for_timeout(300)
        assert page.locator("main").evaluate("e => e.scrollWidth <= e.clientWidth"), path
    page.set_viewport_size({"width": 1440, "height": 960})
    page.goto("/defesa/posto")
    button("Recomeçar").click()
    expect(button("Criar cenário")).to_be_visible()


def exercise_processes_and_explorer(page: Page):
    """Mineração de processos com o cenário da Lei 14.133 e o Explorador de objetos a partir dos casos."""
    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def node(label):
        return page.locator("svg.process-graph g.node", has=page.locator("title", has_text=label)).first

    page.set_viewport_size({"width": 1440, "height": 960})
    page.goto("/nucleo/processos")
    expect(page.locator("main h1")).to_have_text("Mineração de processos")
    button("Carregar contratações (Lei 14.133)").click()
    expect(page.locator("main")).to_contain_text("Os dados são simulados")
    expect(node("Parecer jurídico")).to_be_visible()
    expect(page.locator("svg.process-graph g.node", has=page.locator("title", has_text="impugnado"))).to_have_count(0)
    page.get_by_label("Mostrar nos estados").select_option("duracao")
    expect(node("Parecer jurídico")).to_contain_text("d")
    page.get_by_role("radio", name="Mineração").click()
    expect(node("impugnado (minerado")).to_be_visible()
    node("redistribuido").click()
    button("Excluir da análise").click()
    expect(page.locator("main")).to_contain_text("Excluído da análise")
    expect(page.locator("svg.process-graph g.node", has=page.locator("title", has_text="redistribuido"))).to_have_count(0)
    node("impugnado").click()
    button("Incorporar à definição").click()
    expect(page.locator("main")).to_contain_text("Incorporado à definição")
    expect(node("impugnado (na definição")).to_be_visible()
    page.get_by_role("radio", name="Definição").click()
    page.get_by_label("Mostrar nos estados").select_option("historico")
    node("Parecer jurídico").click()
    expect(page.locator("main")).to_contain_text("que passaram por Parecer jurídico")
    page.get_by_label("Quais casos").select_option("atual")
    expect(page.locator("main")).to_contain_text("parados agora em Parecer jurídico")
    page.locator(".case-line").first.click()
    expect(page.locator(".timeline")).to_contain_text("Parecer jurídico")
    page.get_by_role("tab", name="Durações").click()
    page.locator(".hist-col.stacked").first.click()
    expect(page.locator("main")).to_contain_text("com duração de 0")
    page.get_by_role("tab", name=re.compile("^Prazos")).click()
    page.get_by_role("tab", name="Caminhos").click()
    page.locator(".path-row").first.click()
    expect(page.locator("main")).to_contain_text("que seguiram este caminho")
    page.get_by_role("button", name=re.compile("^Abrir \\d+ no Explorador$")).click()
    expect(page.locator("main h1")).to_have_text("Processo de contratação")
    expect(page.locator(".pill").first).to_contain_text("Na lista")
    page.locator(".chart-card", has_text="Unidade demandante").locator(".bar-row").first.click()
    expect(page.locator(".pill").nth(1)).to_contain_text("Unidade demandante:")
    button("Comparar conjuntos").click()
    expect(page.locator(".set-label").nth(1)).to_contain_text("Conjunto B")
    page.locator(".filter-bar").nth(1).locator(".pill button").last.click()
    expect(page.locator(".set-tag").first).to_be_visible()
    button("Encerrar comparação").click()
    page.get_by_role("button", name="Salvar exploração").click()
    page.get_by_label("Nome", exact=True).fill("Parecer por secretaria")
    button("Salvar").click()
    expect(page.locator("main")).to_contain_text('Exploração "Parecer por secretaria" salva')
    button("Ver esses objetos").click()
    expect(page.locator("main h1")).to_have_text("Unidade demandante")
    button("Tipos").click()
    expect(page.locator("main")).to_contain_text("Parecer por secretaria")
    page.set_viewport_size({"width": 390, "height": 844})
    for path in ["/nucleo/processos", "/nucleo/explorador"]:
        page.goto(path)
        expect(page.locator("main h1")).to_be_visible()
        page.wait_for_timeout(300)
        assert page.locator("main").evaluate("e => e.scrollWidth <= e.clientWidth"), path
    page.set_viewport_size({"width": 1440, "height": 960})
    page.goto("/nucleo/processos")
    button("Remover cenário").click()
    expect(button("Carregar contratações (Lei 14.133)")).to_be_visible()


def exercise_research(page):
    def button(label):
        return page.get_by_role("button", name=label, exact=True)

    page.set_viewport_size({"width": 1440, "height": 960})
    page.goto("/nucleo/precos")
    median = page.get_by_test_id("rs-median")
    expect(median).to_have_text("R$ 19,96")
    page.get_by_label("Município comprador").select_option("3509502")
    button("Aplicar").click()
    expect(median).to_have_text("R$ 19,85")
    expect(page.get_by_label("Sensibilidade da mediana")).to_contain_text("18,725")
    page.get_by_role("button", name="Incluídas").click()
    button("Abrir item 11472521").click()
    page.get_by_label("Justificativa da exclusão").fill("Condição de entrega distinta")
    button("Excluir com justificativa").click()
    expect(median).to_have_text("—")
    page.get_by_label("Buscar nas linhas").fill("11472521")
    button("Reincluir item").click()
    expect(median).to_have_text("R$ 19,85")
    page.get_by_label("Justificativa da amostra").fill("Preços por compra e apresentação em Campinas")
    button("Salvar memória").click()
    with page.expect_download() as saved:
        button("Exportar JSON").click()
    assert json.loads(saved.value.path().read_bytes())["payload"]["analysis"]["count"] == 3
    page.get_by_role("link", name="Consultar assistente").click()
    button("Perguntar").click()
    expect(page.locator(".rs-answer")).to_contain_text("19,85")
    page.locator(".rs-ref").first.click()
    expect(page.locator(".rs-inspect")).to_contain_text("11472521")
    page.get_by_role("link", name="Consultar assistente").click()
    button("Testes e versões").click()
    with page.expect_download() as questions:
        button("Baixar perguntas").click()
    pack = json.loads(questions.value.path().read_bytes())
    assert set(pack) == {"format", "cases"} and len(pack["cases"]) == 5
    picker = page.get_by_label("Arquivo de perguntas")
    picker.set_input_files(str(Path(__file__).resolve().parents[2] / "docs/exemplos/perguntas-precos.json"))
    expect(page.get_by_label("Pergunta 8", exact=True)).to_have_value("O que levou ao descarte desses registros?")
    picker.set_input_files({"name": "errado.json", "mimeType": "application/json", "buffer": b"{}"})
    expect(page.locator("main")).to_contain_text("Arquivo inválido")
    expect(page.get_by_label("Pergunta 8", exact=True)).to_be_visible()
    picker.set_input_files(str(questions.value.path()))
    expect(page.get_by_label("Pergunta 8", exact=True)).to_have_count(0)
    button("Executar e guardar").click()
    expect(page.locator("main")).to_contain_text("5/5 acertos")
    button("Executar e guardar").click()
    expect(page.locator("main")).to_contain_text("Comparação com #")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.locator("main").evaluate("e => e.scrollWidth <= e.clientWidth")
    page.get_by_role("link", name="Ver os itens no Núcleo").click()
    page.get_by_role("link", name="Criar ação de revisão").click()
    expect(page.get_by_label("Título da ação")).to_have_value("Revisar pesquisa de preços · CATMAT 461889")


def main():
    with TemporaryDirectory() as tmp, socket.socket() as sock:
        os.environ.update(
            MIRANTE_DATABASE_URL=f"sqlite:///{tmp}/smoke.db", MIRANTE_AUTH_ENABLED="false",
            MIRANTE_INGEST_WORKER="false", MIRANTE_SEED_ON_STARTUP="true", MIRANTE_LOCAL_MAPS="true",
            MIRANTE_OLLAMA_URL="http://127.0.0.1:1", MIRANTE_NODERED_URL="http://127.0.0.1:1",
            MIRANTE_STATIC_DIR=str(Path(__file__).resolve().parents[2] / "frontend/dist"),
            MIRANTE_CHAVES_DIR=f"{tmp}/chaves", MIRANTE_ATUALIZACOES_DIR=f"{tmp}/atualizacoes",
        )
        sock.bind(("127.0.0.1", 0))
        base = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config("app.main:app", log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 30
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("O servidor de teste não iniciou")
                time.sleep(0.1)
            batch, params = seed_runs()
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=shutil.which("chromium"),
                                             args=["--enable-unsafe-swiftshader"])
                page = browser.new_page(base_url=base, viewport={"width": 1440, "height": 960},
                                        timezone_id="America/Sao_Paulo")
                errors = []

                def unexpected_tile(route):
                    errors.append(route.request.url)
                    route.abort()

                page.route("https://tile.openstreetmap.org/**", unexpected_tile)
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("response", lambda r: errors.append(r.url) if r.status >= 400 and r.url.startswith(base) else None)
                exercise(page, batch, params)
                exercise_workspace(page)
                exercise_products(page)
                exercise_studio(page)
                exercise_solutions(page)
                exercise_center(page)
                exercise_municipal(page)
                exercise_research(page)
                exercise_health(page)
                exercise_command_post(page)
                exercise_processes_and_explorer(page)
                assert not errors, errors
                browser.close()
            print("Fluxos do Mirante validados no Chromium.")
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
