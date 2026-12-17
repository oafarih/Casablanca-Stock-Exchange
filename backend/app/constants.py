# Paths
from pathlib import Path

ROOT_PATH = Path(__file__).resolve().parents[2]
# Buckets
BUCKET_SCRAPED = "cse-scraped"
BUCKET_EXTRACTED = "cse-extracted"
BUCKET_READY = "cse-ready"
# Scraping
HEADERS_CSE = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}
HEADERS_BOURSE_NEWS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
}
NAME_CHANGE = {
    "AGMA LAHLOU-TAZI": "AGMA",  # changed in 2018-06-08
    "BRASSERIES DU MAROC": "SOCIETE DES BOISSONS DU MAROC",  # changed in 2018-09-27
    "BMCE BANK": "BANK OF AFRICA",  # changed in 2020-03-23
    "ATLANTA": "ATLANTASANAD",  # changed in 2020-10-21
    "TOTAL MAROC": "TOTALENERGIES MARKETING MAROC",  # changed in 2021-10-26
    "SAHAM ASSURANCE": "SANLAM MAROC",  # changed in 2022-06-24
    "LafargeHolcim Maroc": "Holcim Maroc S.A",  # changed in 2026-06-04
}
ISIN_CHANGE = {
    "MA0000011835": "MA0000012437",  # changed in 2020-03-23 / BANK OF AFRICA
    "MA0000011926": "MA0000012445",  # changed in 2020-07-22 / ATTIJARIWAFA BANK
    "MA0000011645": "MA0000012833",  # changed in 2021-07-13 / SOTHEMA
    "MA0000012502": "MA0000012833",  # changed in 2021-07-13 / SOTHEMA
    "MA0000011447": "MA0000012593",  # changed in 2022-12-07 / MED PAPER
    "MA0000011611": "MA0000012619",  # changed in 2023-10-09 / HPS
    "MA0000011843": "MA0000012700",  # changed in 2024-10-21 / STOKVIS NORD AFRIQUE
    "MA0000012692": "MA0000012700",  # changed in 2024-10-21 / STOKVIS NORD AFRIQUE
    "MA0000011058": "MA0000012866",  # changed in 2026-07-27 / MANAGEM
}
ASSETS = {
    "MA0000010951": "AFRIQUIA GAZ",
    "MA0000012585": "AKDITAL",
    "MA0000011819": "ALLIANCES",
    "MA0000011710": "ATLANTASANAD",
    "MA0000012445": "ATTIJARIWAFA BANK",
    "MA0000012437": "BANK OF AFRICA",
    "MA0000011884": "BCP",
    "MA0000010811": "BMCI",
    "MA0000010381": "CDM",
    "MA0000010506": "CIMENTS DU MAROC",
    "MA0000012718": "CMGP GROUP",
    "MA0000012247": "COSUMAR",
    "MA0000011454": "CIH",
    "MA0000011850": "DELTA HOLDING",
    "MA0000011512": "DOUJA PROM ADDOHA",
    "MA0000012320": "Holcim Maroc S.A",
    "MA0000011488": "ITISSALAT AL-MAGHRIB",
    "MA0000012080": "JET CONTRACTORS",
    "MA0000011801": "LABEL VIE",
    "MA0000012031": "LESIEUR CRISTAL",
    "MA0000012866": "MANAGEM",
    "MA0000011462": "RISMA",
    "MA0000012007": "SANLAM MAROC",
    "MA0000010365": "SOCIETE DES BOISSONS DU MAROC",
    "MA0000012833": "SOTHEMA",
    "MA0000012312": "SODEP-Marsa Maroc",
    "MA0000012783": "SGTM S.A",
    "MA0000010019": "SONASID",
    "MA0000012205": "TAQA MOROCCO",
    "MA0000012262": "TOTALENERGIES MARKETING MAROC",
    "MA0000010928": "WAFA ASSURANCE",
    "MA0000012296": "AFMA",
    "MA0000012114": "AFRIC INDUSTRIES SA",
    "MA0000010936": "ALUMINIUM DU MAROC",
    "MA0000010969": "AUTO HALL",
    "MA0000011009": "AUTO NEJMA",
    "MA0000011991": "BALIMA",
    "MA0000011868": "CARTIER SAADA",
    "MA0000010340": "CTM",
    "MA0000011793": "MINIERE TOUISSIT",
    "MA0000011421": "DARI COUSPATE",
    "MA0000011637": "DISWAY",
    "MA0000011942": "ENNAKL",
    "MA0000010357": "EQDOM",
    "MA0000011587": "FENIE BROSSETTE",
    "MA0000012619": "HPS",
    "MA0000011132": "IB MAROC.COM",
    "MA0000012387": "IMMORENTE INVEST",
    "MA0000011678": "M2M Group",
    "MA0000011215": "MAGHREBAIL",
    "MA0000010985": "MAGHREB OXYGENE",
    "MA0000010035": "MAROC LEASING",
    "MA0000012593": "MED PAPER",
    "MA0000012395": "MUTANDIS SCA",
    "MA0000010993": "REBAB COMPANY",
    "MA0000012239": "RESIDENCES DAR SAADA",
    "MA0000011744": "SALAFIN",
    "MA0000011660": "PROMOPHARM S.A.",
    "MA0000011595": "REALISATIONS MECANIQUES",
    "MA0000010415": "OULMES",
    "MA0000012106": "S.M MONETIQUE",
    "MA0000010068": "SMI",
    "MA0000011728": "SNEP",
    "MA0000012700": "STOKVIS NORD AFRIQUE",
    "MA0000012056": "STROC INDUSTRIE",
    "MA0000012023": "UNIMER",
    "MA0000010571": "ZELLIDJA S.A",
    "MA0000012460": "ARADEI CAPITAL",
    "MA0000012767": "CASH PLUS S.A",
    "MA0000012627": "CFG BANK",
    "MA0000012528": "TGCC S.A",
    "MA0000012759": "VICENNE",
    "MA0000010944": "AGMA",
    "MA0000011934": "COLORADO",
    "MA0000012536": "DISTY TECHNOLOGIES",
    "MA0000011579": "INVOLYS",
    "MA0000012163": "MICRODATA",
    "MA0000012858": "T2S GROUP HOLDING",
}
REMOVED_ASSETS = {
    "MA0000010639": "DIAC SALAF",  # suspended in 2013-03-15 / Judicial liquidation order
    "MA0000010803": "SAMIR",  # suspended in 2015-08-06 / Judicial liquidation order
    "MA0000011777": "DELATTRE LEVIVIER MAROC",  # suspended in 2023-01-10 / Judicial liquidation order
    "MA0000010332": "HOLCIM ( Maroc )",  # delisted in 2016-08-11 / Merger with Lafarge Ciments
    "MA0000010464": "AXA CREDIT",  # delisted in 2017-10-13 / Public buyout by AXA Assurance
    "MA0000012064": "TASLIF",  # delisted in 2019-02-06 / Merger with SALAFIN
    "MA0000011140": "NEXANS MAROC",  # delisted in 2021-12-13 / Public buyout by NEXANS Participations
    "MA0000012049": "CENTRALE DANONE",  # delisted in 2022-06-27 / Public buyout by Compagnie Gervais Danone
    "MA0000011439": "LYDEC",  # delisted in 2022-12-30 / Acquisition by Veolia
    "MA0000011686": "TIMAR",  # delisted in 2024-06-10 / Acquisition by Financière Clasquin Euromed
}
INDEXES = [
    "MASI",
    "MASI RENTABILITE BRUT",
    "MASI RENTABILITE NET",
    "MASI (USD)",
    "MASI (EUR)",
    "MASI 20",
    "MASI MID AND SMALL CAP",
    "MASI ESG",
    "MASI AGROALIMENTAIRE / PRODUCTION",
    "MASI ASSURANCES",
    "MASI BATIMENT ET MATERIAUX DE CONSTRUCTION",
    "MASI BANQUES",
    "MASI BOISSONS",
    "MASI CHIMIE",
    "MASI DISTRIBUTEURS",
    "MASI ELECTRICITE",
    "MASI INDUSTRIE AGRICOLE",
    "MASI INDUSTRIE PHARMACEUTIQUE",
    "MASI INGENIERIES ET BIENS D’EQUIPEMENT INDUSTRIELS",
    "MASI PARTICIPATION ET PROMOTION IMMOBILIERES",
    "MASI LOISIRS ET HOTELS",
    "MASI MATERIELS,LOGICIELS ET SERVICES INFORMATIQUES",
    "MASI MINES",
    "MASI PETROLE ET GAZ",
    "MASI SYLVICULTURE ET PAPIER",
    "MASI SANTE",
    "MASI SERVICES DE TRANSPORT",
    "MASI SOCIETE DE FINANCEMENT ET AUTRES ACTIVITES FINA",
    "MASI SOCIETES DE PORTEFEUILLES - HOLDINGS",
    "MASI SOCIETES DE PLACEMENT IMMOBILIER",
    "MASI TELECOMMUNICATIONS",
    "MASI TRANSPORT",
]
SECTORS = {
    "AGR": "Agroalimentaire et Production",
    "ASS": "Assurances",
    "BAN": "Banques",
    "BMC": "Bâtiment et Matériaux de Construction",
    "BOI": "Boissons",
    "CHI": "Chimie",
    "DIS": "Distributeurs",
    "ELC": "Electricité",
    "IAG": "Industrie Agricole",
    "IBE": "Ingénieries et Biens d'Equipement Industriels",
    "IMM": "Participation et promotion immobilières",
    "LH": "Loisirs et Hôtels",
    "LSI": "Matériels, Logiciels et Services Informatiques",
    "MIN": "Mines",
    "PEG": "Pétrole et Gaz",
    "PHA": "Industrie Pharmaceutique",
    "SAN": "Santé",
    "SDT": "Services de transport",
    "SFA": "Sociétés de financement et Autres Activités Financières",
    "SP": "Sylviculture et Papier",
    "SPH": "Sociétés de Portefeuilles / Holdings",
    "SPI": "Sociétés de placement immobilier",
    "TCO": "Télécommunications",
    "TRP": "Transport",
}
TABLE_TITLES_DAILY = {
    "PRICES": [
        "actions\n",
        "aaccttiioonnss\n",
        "marche principal - actions\n",
        "mmaarrcchhee pprriinncciippaall -- aaccttiioonnss\n",
    ],
    "TRANSACTIONS": [
        "physionomie des transactions\n",
        "pphhyyssiioonnoommiiee ddeess ttrraannssaaccttiioonnss\n",
    ],
    "INDEX": ["indices", "iinnddiicceess"],
}
# Financials
SYMBOLS_INDUSTRY = {
    "ATW": "Banking",
    "BOA": "Banking",
    "BCP": "Banking",
    "CIH": "Banking",
    "BCI": "Banking",
    "CDM": "Banking",
    "CFG": "Banking",
    "SLF": "Banking",
    "EQD": "Banking",
    "SAH": "Insurance",
    "WAA": "Insurance",
    "ATL": "Insurance",
    "AFM": "Insurance",
    "ADI": "Real_Estate",
    "ADH": "Real_Estate",
    "RDS": "Real_Estate",
    "ARD": "Real_Estate",
    "BAL": "Real_Estate",
    "IMO": "Real_Estate",
    "CAP": "Real_Estate",
    "MAB": "Real_Estate",
    "MLE": "Real_Estate",
    "IAM": "Other",
    "MSA": "Other",
    "TQM": "Other",
    "CMG": "Other",
    "RIS": "Other",
    "DHO": "Other",
    "ZDJ": "Other",
    "CTM": "Other",
    "STR": "Other",
    "MDP": "Other",
    "AFI": "Other",
    "ALM": "Other",
    "CMA": "Other",
    "COL": "Other",
    "JET": "Other",
    "LHM": "Other",
    "GTM": "Other",
    "TGC": "Other",
    "SID": "Other",
    "MNG": "Other",
    "CMT": "Other",
    "SMI": "Other",
    "REB": "Other",
    "CRS": "Other",
    "CSR": "Other",
    "DRI": "Other",
    "LES": "Other",
    "MUT": "Other",
    "UMR": "Other",
    "GAZ": "Other",
    "TMA": "Other",
    "LBV": "Other",
    "SNA": "Other",
    "SRM": "Other",
    "FBR": "Other",
    "NKL": "Other",
    "NEJ": "Other",
    "ATH": "Other",
    "AKT": "Other",
    "VCN": "Other",
    "SOT": "Other",
    "PRO": "Other",
    "SBM": "Other",
    "OUL": "Other",
    "DWY": "Other",
    "DYT": "Other",
    "HPS": "Other",
    "INV": "Other",
    "IBC": "Other",
    "MIC": "Other",
    "S2M": "Other",
    "M2M": "Other",
    "SNP": "Other",
    "MOX": "Other",
    "AGM": "Other",
}
