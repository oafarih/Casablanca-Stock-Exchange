
from pathlib import Path

# Paths
DATA_PATH = Path(__file__).resolve().parents[1] / "data"
# Scraping
DELAY_TV = 2.0
DELAY_CSE = 0.5
HEADERS_CSE = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}
# Exracting
ASSETS = [
    "CARTIER SAADA", "COSUMAR", "DARI COUSPATE", "LESIEUR CRISTAL", "MUTANDIS SCA", "UNIMER", "AFMA",
    "AGMA", "ATLANTASANAD", "SANLAM MAROC", "WAFA ASSURANCE", "ATTIJARIWAFA BANK", "BANK OF AFRICA",
    "BCP", "BMCI", "CDM", "CFG BANK", "CIH", "AFRIC INDUSTRIES SA", "ALUMINIUM DU MAROC",
    "CIMENTS DU MAROC", "COLORADO", "JET CONTRACTORS", "LafargeHolcim Maroc", "SGTM S.A",
    "SONASID", "TGCC S.A", "OULMES", "SOCIETE DES BOISSONS DU MAROC", "MAGHREB OXYGENE",
    "SNEP", "AUTO HALL", "AUTO NEJMA", "ENNAKL", "FENIE BROSSETTE", "LABEL VIE", "REALISATIONS MECANIQUES",
    "STOKVIS NORD AFRIQUE", "TAQA MOROCCO", "CMGP GROUP", "PROMOPHARM S.A.", "SOTHEMA",
    "STROC INDUSTRIE", "RISMA", "DISTY TECHNOLOGIES", "DISWAY", "HPS", "IB MAROC.COM",
    "INVOLYS", "M2M Group", "MICRODATA", "S.M MONETIQUE", "MANAGEM", "MINIERE TOUISSIT",
    "REBAB COMPANY", "SMI", "ALLIANCES", "DOUJA PROM ADDOHA", "RESIDENCES DAR SAADA",
    "AFRIQUIA GAZ", "TOTALENERGIES MARKETING MAROC", "AKDITAL", "VICENNE", "SODEP-Marsa Maroc",
    "CASH PLUS S.A", "EQDOM", "MAGHREBAIL", "MAROC LEASING", "SALAFIN", "ARADEI CAPITAL", "BALIMA",
    "IMMORENTE INVEST", "DELTA HOLDING", "ZELLIDJA S.A", "MED PAPER", "ITISSALAT AL-MAGHRIB", "CTM"
]
INDEXES = [
    'MASI', 'MASI RENTABILITE BRUT', 'MASI RENTABILITE NET', 'MASI (USD)', 'MASI (EUR)',
    'MASI 20', 'MASI MID AND SMALL CAP', 'MASI ESG', 'MASI AGROALIMENTAIRE / PRODUCTION', 'MASI ASSURANCES',
    'MASI BATIMENT ET MATERIAUX DE CONSTRUCTION', 'MASI BANQUES', 'MASI BOISSONS', 'MASI CHIMIE',
    'MASI DISTRIBUTEURS', 'MASI ELECTRICITE', 'MASI INDUSTRIE AGRICOLE', 'MASI INDUSTRIE PHARMACEUTIQUE',
    'MASI INGENIERIES ET BIENS D’EQUIPEMENT INDUSTRIELS', 'MASI PARTICIPATION ET PROMOTION IMMOBILIERES',
    'MASI LOISIRS ET HOTELS', 'MASI MATERIELS,LOGICIELS ET SERVICES INFORMATIQUES', 'MASI MINES',
    'MASI PETROLE ET GAZ', 'MASI SYLVICULTURE ET PAPIER', 'MASI SANTE', 'MASI SERVICES DE TRANSPORT',
    'MASI SOCIETE DE FINANCEMENT ET AUTRES ACTIVITES FINA', 'MASI SOCIETES DE PORTEFEUILLES - HOLDINGS',
    'MASI SOCIETES DE PLACEMENT IMMOBILIER', 'MASI TELECOMMUNICATIONS', 'MASI TRANSPORT'
]
SECTORS = [
    "Agroalimentaire et Production", "Assurances", "Banques", "Bâtiment et Matériaux de Construction",
    "Boissons", "Chimie", "Distributeurs", "Electricité", "Industrie Agricole", "Industrie Pharmaceutique",
    "Ingénieries et Biens d'Equipement Industriels", "Loisirs et Hôtels", "Matériels, Logiciels et Services Informatiques",
    "Mines", "Participation et promotion immobilières", "Pétrole et Gaz", "Santé", "Services de transport",
    "Sociétés de financement et Autres Activités Financières", "Sociétés de placement immobilier",
    "Sociétés de Portefeuilles / Holdings", "Sylviculture et Papier", "Télécommunications", "Transport"
]
SECTORS_ABREVIATION = [
    'AGR', 'ASS', 'BAN', 'BMC', 'BOI', 'CHI',
    'DIS', 'ELC', 'IAG', 'IBE', 'IMM', 'LH',
    'LSI', 'MIN', 'PEG', 'PHA', 'SAN', 'SDT',
    'SFA', 'SP', 'SPH', 'SPI', 'TCO', 'TRP'
]
SEGMENTS = [
    "Principal A", "Principal B", "Principal F", "Alternatif A"
]
TABLE_TITLES_DAILY = {
    "ASSET_OHLC": [
        "marche principal - actions\n",
        "mmaarrcchhee pprriinncciippaall -- aaccttiioonnss\n"
    ],
    "ASSET_TRANSACTIONS": [
        "physionomie des transactions\n",
        "pphhyyssiioonnoommiiee ddeess ttrraannssaaccttiioonnss\n"
    ],
    "INDEX_PRICE": [
        "indices",
        "iinnddiicceess"
    ]
}
TABLE_TITLES_MONTHLY = {
    "MASI_PRICE": [
        "evolution journaliere des indices masi et masi 20\n",
        "eevvoolluuttiioonn jjoouurrnnaalliieerree ddeess iinnddiicceess mmaassii eett mmaassii 2200\n"
    ],
    "INDEX_OHLC": [
        "evolution mensuelle des indices\n",
        "eevvoolluuttiioonn mmeennssuueellllee ddeess iinnddiicceess\n"
    ],
    "SECTOR_VOLUME": [
        "statistiques parsecteur\n",
        "ssttaattiissttiiqquueess ppaarr sseecctteeuurr\n"
    ],
    "SEGMENT_VOLUME": [
        "statistiques par compartiment\n",
        "ssttaattiissttiiqquueess ppaarr ccoommppaarrttiimmeenntt\n"
    ],
    "ASSET_CAPITALIZATION": [
        "capitalisation boursiere\n",
        "ccaappiittaalliissaattiioonn bboouurrssiieerree\n"
    ],
    "ASSET_CENTRAL_MKT_VOLUME": [
        "statistiques par instrument\ncumul mois - marche central\n",
        "ssttaattiissttiiqquueess ppaarr iinnssttrruummeenntt\nccuummuull mmooiiss -- mmaarrcchhee cceennttrraall\n"
    ],
    "ASSET_BLOCK_MKT_VOLUME": [
        "statistiques par instrument -marche de blocs-mensuel\n",
        "ssttaattiissttiiqquueess ppaarr iinnssttrruummeenntt --mmaarrcchhee ddee bbllooccss--mmeennssuueell\n"
    ]
}
FR_MONTHS_MAP = {
    "janvier": "01", "février": "02", "mars": "03",
    "avril": "04", "mai": "05", "juin": "06",
    "juillet": "07", "août": "08", "septembre": "09",
    "octobre": "10", "novembre": "11", "décembre": "12"
}