"""Dados de base embarcados para a plataforma funcionar offline desde o primeiro minuto.

Coordenadas são aproximações públicas (centro urbano / localização do empreendimento) para fins
de visualização. Os conectores (IBGE, ANEEL, OSM...) enriquecem e substituem estes dados.
"""

REGIOES = [
    ("N", "Norte"),
    ("NE", "Nordeste"),
    ("CO", "Centro-Oeste"),
    ("SE", "Sudeste"),
    ("S", "Sul"),
]

# sigla, código IBGE, nome, região, capital, lat, lon
UFS = [
    ("AC", 12, "Acre", "N", "Rio Branco", -9.975, -67.810),
    ("AL", 27, "Alagoas", "NE", "Maceió", -9.665, -35.735),
    ("AP", 16, "Amapá", "N", "Macapá", 0.034, -51.069),
    ("AM", 13, "Amazonas", "N", "Manaus", -3.119, -60.022),
    ("BA", 29, "Bahia", "NE", "Salvador", -12.971, -38.501),
    ("CE", 23, "Ceará", "NE", "Fortaleza", -3.732, -38.527),
    ("DF", 53, "Distrito Federal", "CO", "Brasília", -15.794, -47.882),
    ("ES", 32, "Espírito Santo", "SE", "Vitória", -20.315, -40.312),
    ("GO", 52, "Goiás", "CO", "Goiânia", -16.686, -49.265),
    ("MA", 21, "Maranhão", "NE", "São Luís", -2.530, -44.303),
    ("MT", 51, "Mato Grosso", "CO", "Cuiabá", -15.601, -56.097),
    ("MS", 50, "Mato Grosso do Sul", "CO", "Campo Grande", -20.469, -54.620),
    ("MG", 31, "Minas Gerais", "SE", "Belo Horizonte", -19.917, -43.935),
    ("PA", 15, "Pará", "N", "Belém", -1.456, -48.490),
    ("PB", 25, "Paraíba", "NE", "João Pessoa", -7.120, -34.845),
    ("PR", 41, "Paraná", "S", "Curitiba", -25.429, -49.271),
    ("PE", 26, "Pernambuco", "NE", "Recife", -8.048, -34.877),
    ("PI", 22, "Piauí", "NE", "Teresina", -5.092, -42.804),
    ("RJ", 33, "Rio de Janeiro", "SE", "Rio de Janeiro", -22.907, -43.173),
    ("RN", 24, "Rio Grande do Norte", "NE", "Natal", -5.795, -35.209),
    ("RS", 43, "Rio Grande do Sul", "S", "Porto Alegre", -30.035, -51.218),
    ("RO", 11, "Rondônia", "N", "Porto Velho", -8.761, -63.900),
    ("RR", 14, "Roraima", "N", "Boa Vista", 2.820, -60.672),
    ("SC", 42, "Santa Catarina", "S", "Florianópolis", -27.595, -48.548),
    ("SP", 35, "São Paulo", "SE", "São Paulo", -23.551, -46.633),
    ("SE", 28, "Sergipe", "NE", "Aracaju", -10.947, -37.073),
    ("TO", 17, "Tocantins", "N", "Palmas", -10.184, -48.334),
]

FRONTEIRAS = {
    "AC": ["AM", "RO"],
    "AM": ["AC", "RO", "MT", "PA", "RR"],
    "RR": ["AM", "PA"],
    "PA": ["AP", "RR", "AM", "MT", "TO", "MA"],
    "AP": ["PA"],
    "RO": ["AC", "AM", "MT"],
    "MT": ["RO", "AM", "PA", "TO", "GO", "MS"],
    "TO": ["PA", "MA", "PI", "BA", "GO", "MT"],
    "MA": ["PA", "TO", "PI"],
    "PI": ["MA", "TO", "BA", "PE", "CE"],
    "CE": ["PI", "PE", "PB", "RN"],
    "RN": ["CE", "PB"],
    "PB": ["RN", "CE", "PE"],
    "PE": ["PB", "CE", "PI", "BA", "AL"],
    "AL": ["PE", "BA", "SE"],
    "SE": ["AL", "BA"],
    "BA": ["SE", "AL", "PE", "PI", "TO", "GO", "MG", "ES"],
    "GO": ["TO", "BA", "MG", "MS", "MT", "DF"],
    "DF": ["GO", "MG"],
    "MG": ["BA", "GO", "DF", "MS", "SP", "RJ", "ES"],
    "ES": ["BA", "MG", "RJ"],
    "RJ": ["ES", "MG", "SP"],
    "SP": ["MG", "RJ", "PR", "MS"],
    "MS": ["MT", "GO", "MG", "SP", "PR"],
    "PR": ["SP", "MS", "SC"],
    "SC": ["PR", "RS"],
    "RS": ["SC"],
}

# chave, nome, área km² aproximada, UFs abrangidas
BIOMAS = [
    ("amazonia", "Amazônia", 4_200_000, ["AC", "AM", "RR", "AP", "PA", "RO", "MT", "MA", "TO"]),
    ("cerrado", "Cerrado", 2_040_000, ["MT", "MS", "GO", "DF", "TO", "MA", "PI", "BA", "MG", "SP", "PR"]),
    ("mata_atlantica", "Mata Atlântica", 1_110_000,
     ["RN", "PB", "PE", "AL", "SE", "BA", "MG", "ES", "RJ", "SP", "PR", "SC", "RS", "MS", "GO"]),
    ("caatinga", "Caatinga", 860_000, ["PI", "CE", "RN", "PB", "PE", "AL", "SE", "BA", "MG"]),
    ("pampa", "Pampa", 190_000, ["RS"]),
    ("pantanal", "Pantanal", 150_000, ["MT", "MS"]),
]

# id, nome, UF, lat, lon, perfil
PORTOS = [
    ("santos", "Porto de Santos", "SP", -23.96, -46.30, "Contêineres, granéis sólidos e líquidos"),
    ("paranagua", "Porto de Paranaguá", "PR", -25.50, -48.52, "Granéis agrícolas, fertilizantes"),
    ("rio_grande", "Porto do Rio Grande", "RS", -32.06, -52.08, "Grãos, contêineres"),
    ("itaguai", "Porto de Itaguaí", "RJ", -22.93, -43.84, "Minério de ferro, carvão"),
    ("suape", "Porto de Suape", "PE", -8.39, -34.96, "Combustíveis, contêineres"),
    ("itaqui", "Porto do Itaqui", "MA", -2.57, -44.37, "Grãos, combustíveis, minério"),
    ("vila_do_conde", "Porto de Vila do Conde", "PA", -1.55, -48.75, "Bauxita, alumina, grãos"),
    ("pecem", "Porto do Pecém", "CE", -3.54, -38.81, "Siderurgia, contêineres"),
    ("vitoria", "Complexo Portuário de Vitória/Tubarão", "ES", -20.29, -40.24, "Minério de ferro"),
    ("santarem", "Porto de Santarém", "PA", -2.42, -54.72, "Grãos (Arco Norte)"),
    ("itacoatiara", "Porto de Itacoatiara", "AM", -3.14, -58.44, "Grãos (Arco Norte)"),
    ("sao_francisco_do_sul", "Porto de São Francisco do Sul", "SC", -26.24, -48.64, "Grãos, siderúrgicos"),
]

# id, nome, tipo, UF, lat, lon, potência MW, fonte
USINAS = [
    ("itaipu", "UHE Itaipu Binacional", "UHE", "PR", -25.408, -54.589, 14000, "Hídrica"),
    ("belo_monte", "UHE Belo Monte", "UHE", "PA", -3.126, -51.775, 11233, "Hídrica"),
    ("tucurui", "UHE Tucuruí", "UHE", "PA", -3.832, -49.647, 8370, "Hídrica"),
    ("jirau", "UHE Jirau", "UHE", "RO", -9.255, -64.645, 3750, "Hídrica"),
    ("santo_antonio", "UHE Santo Antônio", "UHE", "RO", -8.802, -63.951, 3568, "Hídrica"),
    ("ilha_solteira", "UHE Ilha Solteira", "UHE", "SP", -20.383, -51.362, 3444, "Hídrica"),
    ("xingo", "UHE Xingó", "UHE", "SE", -9.626, -37.792, 3162, "Hídrica"),
    ("paulo_afonso_iv", "UHE Paulo Afonso IV", "UHE", "BA", -9.405, -38.205, 2462, "Hídrica"),
    ("angra", "Central Nuclear Almirante Álvaro Alberto (Angra 1 e 2)", "UTN", "RJ", -23.008, -44.458,
     1990, "Nuclear"),
]

# id, nome, modal, extensão km, nós conectados (UFs e portos em sequência)
CORREDORES = [
    ("br163", "BR-163 (Cuiabá–Santarém)", "rodoviário", 1800, ["uf:MT", "uf:PA", "porto:santarem"]),
    ("br116", "BR-116 (eixo litorâneo-interior)", "rodoviário", 4500,
     ["uf:RS", "uf:SC", "uf:PR", "uf:SP", "uf:RJ", "uf:MG", "uf:BA", "uf:PE", "uf:CE"]),
    ("norte_sul", "Ferrovia Norte-Sul", "ferroviário", 2200, ["uf:SP", "uf:GO", "uf:TO", "uf:MA", "porto:itaqui"]),
    ("carajas", "Estrada de Ferro Carajás", "ferroviário", 892, ["uf:PA", "uf:MA", "porto:itaqui"]),
    ("malha_norte", "Malha Ferroviária Norte (MT–Santos)", "ferroviário", 1900, ["uf:MT", "uf:MS", "uf:SP",
                                                                                 "porto:santos"]),
    ("tiete_parana", "Hidrovia Tietê-Paraná", "hidroviário", 2400, ["uf:GO", "uf:MG", "uf:SP", "uf:MS", "uf:PR"]),
    ("madeira", "Hidrovia do Madeira", "hidroviário", 1060, ["uf:RO", "uf:AM", "porto:itacoatiara"]),
    ("arco_norte_tocantins", "Corredor Tocantins (Arco Norte)", "hidroviário", 1700,
     ["uf:TO", "uf:PA", "porto:vila_do_conde"]),
]

# sigla, nome, site, tipos que regula
ORGAOS = [
    ("IBGE", "Instituto Brasileiro de Geografia e Estatística", "https://www.ibge.gov.br", []),
    ("BCB", "Banco Central do Brasil", "https://www.bcb.gov.br", []),
    ("INPE", "Instituto Nacional de Pesquisas Espaciais", "https://www.inpe.br", []),
    ("ANEEL", "Agência Nacional de Energia Elétrica", "https://www.gov.br/aneel", ["usina"]),
    ("ANTAQ", "Agência Nacional de Transportes Aquaviários", "https://www.gov.br/antaq", ["porto"]),
    ("ANP", "Agência Nacional do Petróleo, Gás Natural e Biocombustíveis", "https://www.gov.br/anp", []),
    ("ANAC", "Agência Nacional de Aviação Civil", "https://www.gov.br/anac", ["aeroporto"]),
]
