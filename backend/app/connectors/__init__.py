"""Catálogo de conectores do Data Hub."""

from ..config import get_settings
from . import compras, investigacao, pncp, publicos, sectors, tempo_real
from .base import Connector, ConnectorInfo
from .brasil import aneel_usinas, bcb_sgs, ibge_municipios, ibge_populacao, inpe_queimadas
from .globais import gdelt_noticias, nasa_eonet, open_meteo, osm_aeroportos, usgs_terremotos, worldbank

CONNECTORS: dict[str, Connector] = {}


def _reg(info: ConnectorInfo, fn=None) -> None:
    CONNECTORS[info.key] = Connector(info=info, run=fn)


_reg(
    ConnectorInfo(
        "compras_uasg", "Compras.gov.br — Unidades ativas", "MGI",
        "Total diário de UASGs ativas por estado, sem dados cadastrais individuais.",
        "https://dadosabertos.compras.gov.br/swagger-ui/index.html", "Dados abertos (MGI)",
        "governo", params={"uf":"Sigla da UF (obrigatória)"}, schedule_hint="diário",
    ),
    compras.uasg,
)


_reg(ConnectorInfo(
    "pncp_editais", "PNCP — Pregões eletrônicos", "Portal Nacional de Contratações Públicas",
    "Avisos por UF, prazo e situação. Consulte o edital vigente para confirmar as condições.",
    "https://www.gov.br/pncp/pt-br/pncp/manuais", "Dados abertos (PNCP)", "governo",
    params={"uf": "UF da unidade (obrigatória)", "dias": "Horizonte em dias (1–30, padrão 15)"},
    schedule_hint="diário"), pncp.editais)
_reg(ConnectorInfo(
    "pncp_contratos", "PNCP — Contratos e empenhos", "Portal Nacional de Contratações Públicas",
    "Publicações de despesa por UF e município da unidade contratante. O valor global não indica pagamento.",
    "https://www.gov.br/pncp/pt-br/pncp/manuais", "Dados abertos (PNCP)", "governo",
    params={"data": "Publicação (AAAA-MM-DD), padrão ontem em Brasília"}, schedule_hint="diário"), pncp.contratos)
_reg(ConnectorInfo(
    "ibge_municipios", "IBGE — Municípios", "IBGE",
    "Malha de municípios (API de Localidades) com vínculo às UFs no grafo.",
    "https://servicodados.ibge.gov.br/api/docs/localidades", "Dados abertos (IBGE)", "territorio",
    params={"uf": "Sigla da UF (vazio = Brasil inteiro)"}, schedule_hint="mensal"), ibge_municipios)
_reg(ConnectorInfo(
    "ibge_populacao", "IBGE — População estimada", "IBGE",
    "Estimativas anuais de população por UF e Brasil (SIDRA, agregado 6579).",
    "https://servicodados.ibge.gov.br/api/docs/agregados?versao=3", "Dados abertos (IBGE)", "socioeconomico",
    schedule_hint="anual"), ibge_populacao)
_reg(ConnectorInfo(
    "bcb_sgs", "Banco Central — SGS", "Banco Central do Brasil",
    "Selic, IPCA, IPCA 12m, dólar PTAX e IBC-Br do Sistema Gerenciador de Séries Temporais.",
    "https://dadosabertos.bcb.gov.br", "Dados abertos (BCB)", "economia",
    params={"anos": "Janela em anos (máx. 10)", "series": "Códigos SGS separados por vírgula"},
    schedule_hint="diário"), bcb_sgs)
_reg(ConnectorInfo(
    "inpe_queimadas", "INPE — Focos de calor", "INPE / Programa Queimadas",
    "Focos de calor diários detectados por satélite em todo o Brasil.",
    "https://terrabrasilis.dpi.inpe.br/queimadas/portal/", "Dados abertos (INPE)", "ambiente",
    params={"dias": "Número de dias (1–10)", "data_fim": "Data final opcional (AAAA-MM-DD)"}, schedule_hint="a cada 3 horas"), inpe_queimadas)
_reg(ConnectorInfo(
    "aneel_usinas", "ANEEL — Usinas (SIGA)", "ANEEL",
    "Empreendimentos de geração em operação acima de uma potência mínima.",
    "https://dadosabertos.aneel.gov.br/dataset/siga-sistema-de-informacoes-de-geracao-da-aneel",
    "Dados abertos (ANEEL)", "energia",
    params={"tipos": "UHE,UTN,EOL,UFV,UTE", "min_mw": "Potência mínima em MW (padrão 300)"},
    schedule_hint="semanal"), aneel_usinas)
_reg(ConnectorInfo(
    "usgs_terremotos", "USGS — Terremotos", "U.S. Geological Survey",
    "Sismos recentes no mundo (feeds GeoJSON).",
    "https://earthquake.usgs.gov/earthquakes/feed/", "Domínio público (USGS)", "ambiente",
    params={"feed": "4.5_month | 4.5_week | 2.5_week | significant_month | all_day"},
    schedule_hint="horário"), usgs_terremotos)
_reg(ConnectorInfo(
    "nasa_eonet", "NASA — EONET", "NASA Earth Observatory",
    "Eventos naturais em curso: incêndios, tempestades, vulcões, enchentes.",
    "https://eonet.gsfc.nasa.gov/docs/v3", "Domínio público (NASA)", "ambiente",
    params={"dias": "Janela em dias"}, schedule_hint="a cada 6 horas"), nasa_eonet)
_reg(ConnectorInfo(
    "gdelt_noticias", "GDELT — Notícias", "The GDELT Project",
    "Monitoramento de notícias em tempo quase real (DOC API 2.0).",
    "https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/", "Uso livre com atribuição", "eventos",
    params={"query": "Consulta GDELT", "periodo": "ex.: 1d, 3d, 1w", "max": "máx. 250"},
    schedule_hint="a cada 30 min"), gdelt_noticias)
_reg(ConnectorInfo(
    "worldbank", "Banco Mundial — WDI", "World Bank",
    "Indicadores de desenvolvimento: PIB, crescimento, inflação, desemprego, exportações, renováveis.",
    "https://datahelpdesk.worldbank.org/knowledgebase/articles/889392", "CC BY 4.0", "economia",
    schedule_hint="mensal"), worldbank)
_reg(ConnectorInfo(
    "open_meteo", "Open-Meteo — Clima nas capitais", "Open-Meteo",
    "Condições atuais e previsão de 7 dias para as 27 capitais.",
    "https://open-meteo.com/en/docs", "CC BY 4.0 (uso não comercial gratuito)", "clima",
    schedule_hint="horário"), open_meteo)
_reg(ConnectorInfo(
    "osm_aeroportos", "OpenStreetMap — Aeroportos", "OpenStreetMap (Overpass API)",
    "Aeródromos com código IATA no território brasileiro.",
    "https://wiki.openstreetmap.org/wiki/Overpass_API", "ODbL", "infraestrutura",
    params={"endpoint": "URL do servidor Overpass"}, schedule_hint="mensal"), osm_aeroportos)

_reg(ConnectorInfo(
    "ibge_ipca", "IBGE — IPCA mensal", "IBGE / SIDRA",
    "Variação mensal nacional do IPCA nos 12 últimos períodos disponíveis, tabela 1737.",
    "https://sidra.ibge.gov.br/tabela/1737", "Dados abertos (IBGE)", "economia",
    schedule_hint="mensal"), publicos.ipca)
_reg(ConnectorInfo(
    "tesouro_entes", "Tesouro — Municípios por UF", "Tesouro Nacional / Siconfi",
    "Quantidade de municípios no cadastro de entes públicos, por UF e Brasil, na data de coleta.",
    "https://apidatalake.tesouro.gov.br/docs/siconfi/", "Dados abertos (Tesouro Nacional)", "territorio",
    schedule_hint="mensal"), publicos.siconfi)
_reg(ConnectorInfo(
    "brasilapi_feriados", "BrasilAPI — Feriados", "BrasilAPI",
    "Calendário nacional por ano, disponível nos eventos e na ficha do Brasil.",
    "https://brasilapi.com.br/docs#tag/Feriados-Nacionais", "Termos da BrasilAPI", "calendario",
    params={"ano": "Ano com quatro dígitos (padrão atual)"}, schedule_hint="anual"), publicos.feriados)

_reg(
    ConnectorInfo(
        "ibge_soja",
        "IBGE — Produção de soja",
        "IBGE / PAM",
        "Toneladas de soja em grão produzidas por UF e ano.",
        "https://sidra.ibge.gov.br/tabela/1612",
        "Dados abertos (IBGE)",
        "agro",
        params={"periodo": "Ano AAAA, padrão 2024"},
    ),
    sectors.soy,
)
_reg(
    ConnectorInfo(
        "ibge_pim",
        "IBGE — Indústria geral",
        "IBGE / PIM-PF",
        "Índice de produção industrial nas UFs pesquisadas.",
        "https://sidra.ibge.gov.br/tabela/8888",
        "Dados abertos (IBGE)",
        "industria",
        params={"periodo": "Mês AAAAMM, padrão 202601"},
    ),
    sectors.industry,
)
_reg(
    ConnectorInfo(
        "ibge_ams",
        "IBGE — Assistência Médico-Sanitária",
        "IBGE / AMS",
        "Séries históricas de estabelecimentos, leitos e tomógrafos de 2005 e 2009.",
        "https://cidades.ibge.gov.br/brasil/pesquisa/32/28163",
        "Dados abertos (IBGE)",
        "saude",
        params={"municipio": "Código IBGE municipal, vazio para UFs"},
    ),
    sectors.ams,
)

_reg(ConnectorInfo(
    "pncp_objetos", "PNCP — Contratos como objetos", "Portal Nacional de Contratações Públicas",
    "Cada contrato do dia vira objeto ligado ao órgão, à unidade compradora, ao município e ao fornecedor "
    "(CNPJ; pessoa física só com CPF mascarado e marcação de dados pessoais).",
    "https://www.gov.br/pncp/pt-br/pncp/manuais", "Dados abertos (PNCP)", "compras",
    params={"data": "Publicação (AAAA-MM-DD), padrão ontem", "uf": "UF da unidade (opcional)"},
    schedule_hint="diário"), investigacao.pncp_objetos)
_reg(ConnectorInfo(
    "cnpj_cadastro", "Receita Federal — Cadastro CNPJ e sócios", "Receita Federal (via BrasilAPI)",
    "Situação, atividade, abertura, capital social e quadro de sócios dos fornecedores do grafo.",
    "https://brasilapi.com.br/docs#tag/CNPJ", "Dados abertos (Receita Federal)", "compras",
    params={"cnpjs": "CNPJs separados por vírgula (opcional)",
            "pendentes": "Quantos fornecedores sem cadastro consultar (1–60, padrão 20)"},
    schedule_hint="diário"), investigacao.cnpj_cadastro)
_reg(ConnectorInfo(
    "receita_arquivos", "Receita Federal — Arquivos abertos do CNPJ", "Receita Federal",
    "Estabelecimentos e sócios dos arquivos mensais (carregados no lake), só para empresas já no grafo.",
    "https://dados.gov.br/dados/conjuntos-dados/cadastro-nacional-da-pessoa-juridica---cnpj",
    "Dados abertos (Receita Federal)", "compras",
    params={"dataset_estabelecimentos": "Dataset do lake (leiaute receita_estabelecimentos)",
            "dataset_socios": "Dataset do lake (leiaute receita_socios)"}, schedule_hint="mensal"),
    investigacao.receita_arquivos)
_reg(ConnectorInfo(
    "sancoes", "CGU — CEIS e CNEP", "Controladoria-Geral da União",
    "Empresas e pessoas impedidas de contratar (CEIS) e punidas pela Lei Anticorrupção (CNEP), com vigência.",
    "https://portaldatransparencia.gov.br/sancoes", "Dados abertos (CGU)", "compras",
    status="ready" if get_settings().transparencia_api_key.get_secret_value() else "requires_key",
    params={"cadastro": "ceis ou cnep", "cnpj": "CNPJ do sancionado (opcional)", "paginas": "1–50",
            "dataset": "Ou: dataset do lake com o CSV de download"}, schedule_hint="semanal"), investigacao.sancoes)
_reg(ConnectorInfo(
    "tse", "TSE — Candidaturas e receitas de campanha", "Tribunal Superior Eleitoral",
    "Candidaturas e doações declaradas, a partir dos arquivos do Portal de Dados Abertos carregados no lake.",
    "https://dadosabertos.tse.jus.br", "Dados abertos (TSE)", "compras",
    params={"tipo": "candidatos ou receitas", "dataset": "Dataset do lake", "uf": "UF (opcional)"},
    schedule_hint="por eleição"), investigacao.tse)

_reg(ConnectorInfo(
    "opensky_estados", "OpenSky — Tráfego aéreo ao vivo", "OpenSky Network",
    "Posições ADS-B e Mode S de aeronaves sobre o Brasil (ou bbox), com código transponder.",
    "https://openskynetwork.github.io/opensky-api/rest.html", "Uso não comercial e pesquisa (OpenSky)", "tempo_real",
    params={"bbox": "oeste,sul,leste,norte (padrão: Brasil)"}, schedule_hint="a cada 1 minuto"),
    tempo_real.opensky_estados)
_reg(ConnectorInfo(
    "aisstream", "AISStream — Navios ao vivo", "AISStream.io",
    "Posições e dados estáticos AIS na costa brasileira por alguns segundos de escuta.",
    "https://aisstream.io/documentation", "Chave gratuita (AISStream)", "tempo_real",
    status="ready" if get_settings().aisstream_key.get_secret_value() else "requires_key",
    params={"segundos": "Tempo de escuta (5–120)", "bbox": "oeste,sul,leste,norte"}, schedule_hint="a cada 5 minutos"),
    tempo_real.aisstream)
_reg(ConnectorInfo(
    "celestrak_satelites", "CelesTrak — Órbitas de satélites", "CelesTrak",
    "Elementos orbitais (GP/OMM) de Amazonia-1, CBERS, SGDC, Landsat, Sentinel, Terra, Aqua, VIIRS e ISS.",
    "https://celestrak.org/NORAD/documentation/gp-data-formats.php", "Dados públicos (CelesTrak)", "tempo_real",
    params={"catnr": "Números NORAD separados por vírgula (opcional)",
            "nomes": "Famílias pelo nome, ex.: SENTINEL-1, SENTINEL-2 (opcional)"}, schedule_hint="a cada 6 horas"),
    tempo_real.celestrak_satelites)
_reg(ConnectorInfo(
    "deter", "INPE — Alertas DETER", "INPE / TerraBrasilis",
    "Alertas de desmatamento e degradação com polígono, cruzados com terras indígenas, UCs e áreas monitoradas.",
    "https://terrabrasilis.dpi.inpe.br", "Dados abertos (INPE)", "ambiente",
    params={"bioma": "amazonia ou cerrado", "dias": "1–60 (padrão 7)", "uf": "UF (opcional)"},
    schedule_hint="diário"), tempo_real.deter)
_reg(ConnectorInfo(
    "camadas_referencia", "Terras indígenas e unidades de conservação", "FUNAI e CNUC via TerraBrasilis",
    "Polígonos oficiais para cruzamento com alertas, focos, trilhas e rotas.",
    "https://terrabrasilis.dpi.inpe.br", "Dados abertos", "ambiente",
    params={"camada": "terras_indigenas ou unidades_conservacao",
            "regiao": "amazonia_legal, cerrado, mata_atlantica, caatinga, pantanal ou pampa"},
    schedule_hint="mensal"), tempo_real.camadas_referencia)

# Fontes catalogadas para próximas versões (contribuições são bem-vindas — veja docs/conectores.md)
for key, name, provider, desc, url, lic, cat, status in [
    ("transparencia", "Portal da Transparência", "CGU", "Despesas, contratos e convênios federais.",
     "https://api.portaldatransparencia.gov.br/swagger-ui/index.html", "Dados abertos (CGU)", "governo",
     "requires_key"),
    ("dados_gov_br", "Dados.gov.br", "Governo Federal", "Catálogo CKAN de bases públicas brasileiras.",
     "https://dados.gov.br/swagger-ui/index.html", "Dados abertos", "catalogo", "requires_key"),
    ("datasus", "DataSUS", "Ministério da Saúde", "Indicadores públicos de saúde (TabNet / OpenDataSUS).",
     "https://opendatasus.saude.gov.br", "Dados abertos", "saude", "planned"),
    ("anp_precos", "ANP — Preços de combustíveis", "ANP", "Levantamento semanal de preços de combustíveis.",
     "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos", "Dados abertos", "energia", "planned"),
    ("copernicus", "Copernicus", "União Europeia / ESA",
     "Imagens Sentinel e produtos de observação da Terra (requer conta gratuita).",
     "https://dataspace.copernicus.eu", "Licença Copernicus (livre)", "observacao_terra", "requires_key"),
]:
    _reg(ConnectorInfo(key, name, provider, desc, url, lic, cat, status=status))

# Pipeline padrão usado na primeira carga e pelos fluxos do Node-RED
DEFAULT_PIPELINE = ["ibge_populacao", "bcb_sgs", "worldbank", "usgs_terremotos", "nasa_eonet",
                    "inpe_queimadas", "aneel_usinas", "open_meteo", "gdelt_noticias"]
