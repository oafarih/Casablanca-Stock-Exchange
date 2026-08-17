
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
HEADERS_BOURSE_NEWS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
}
WEBSOCKET_INTERCEPT = """
window.__wsMessages = [];
window.__wsRaw = [];

const OrigWebSocket = window.WebSocket;
window.WebSocket = function(url, protocols) {
    const ws = protocols ? new OrigWebSocket(url, protocols) : new OrigWebSocket(url);

    console.log('[WS] Opened:', url);
    window.__wsRaw.push({type: 'open', url: url});

    ws.addEventListener('message', function(event) {
        const data = event.data;
        window.__wsRaw.push({type: 'message', size: data.length, preview: data.slice(0, 300)});

        const parts = data.split('~m~');
        for (let i = 0; i < parts.length; i++) {
            const part = parts[i];
            if (part.startsWith('{') || part.startsWith('[')) {
                try {
                    const parsed = JSON.parse(part);
                    const str = JSON.stringify(parsed);
                    if (
                        str.includes('revenue') ||
                        str.includes('net_income') ||
                        str.includes('total_assets') ||
                        str.includes('cash_flow') ||
                        str.includes('gross_profit') ||
                        str.includes('earnings') ||
                        str.includes('series') ||
                        str.includes('financial') ||
                        str.includes('period') ||
                        (parsed.m && parsed.p)
                    ) {
                        window.__wsMessages.push({
                            url: url,
                            method: parsed.m || null,
                            data: parsed
                        });
                    }
                } catch(e) {}
            }
        }
    });

    return ws;
};
window.WebSocket.prototype = OrigWebSocket.prototype;
"""
# Exracting
# !!! dataframe names are one liners since 2018-10-02 // Code comp. column removed since 2019-12-09 !!!
NAME_CHANGE = {
    "LafargeHolcim Maroc": "Holcim Maroc S.A", # changed in 2026-06-04
    "ATLANTA": "ATLANTASANAD", # changed in 2020-10-21
    "BMCE BANK": "BANK OF AFRICA", # changed in 2020-03-23
    "TOTAL MAROC": "TOTALENERGIES MARKETING MAROC", # changed in 2021-10-26
    "AGMA LAHLOU-TAZI": "AGMA", # changed in 2018-06-08
    "SAHAM ASSURANCE": "SANLAM MAROC", # changed in 2022-06-24
    "BRASSERIES DU MAROC": "SOCIETE DES BOISSONS DU MAROC" # changed in 2018-09-27
}
ISIN_CHANGE = {
    "MA0000011835": "MA0000012437", # BMCE BANK to BANK OF AFRICA changed in 2020-03-23
    "MA0000011926": "MA0000012445", # ATTIJARIWAFA BANK changed in 2020-07-22
    "MA0000011645": "MA0000012833", # SOTHEMA changed in 2021-07-13
    "MA0000012502": "MA0000012833", # SOTHEMA changed in 2021-07-13
    "MA0000011611": "MA0000012619", # HPS changed in 2023-10-09
    "MA0000011447": "MA0000012593", # MED PAPER changed in 2022-12-07
    "MA0000011843": "MA0000012700", # STOKVIS NORD AFRIQUE changed in 2024-10-21
    "MA0000012692": "MA0000012700", # STOKVIS NORD AFRIQUE changed in 2024-10-21
    "MA0000011058": "MA0000012866"  # MANAGEM changed in 2026-07-27
}
ISINS = {
    'MA0000010951': 'AFRIQUIA GAZ',         'MA0000012585': 'AKDITAL',                 'MA0000011819': 'ALLIANCES',
    'MA0000011710': 'ATLANTASANAD',         'MA0000012445': 'ATTIJARIWAFA BANK',       'MA0000012437': 'BANK OF AFRICA',
    'MA0000011884': 'BCP',                  'MA0000010811': 'BMCI',                    'MA0000010381': 'CDM',
    'MA0000010506': 'CIMENTS DU MAROC',     'MA0000012718': 'CMGP GROUP',              'MA0000012247': 'COSUMAR',
    'MA0000011454': 'CIH',                  'MA0000011850': 'DELTA HOLDING',           'MA0000011512': 'DOUJA PROM ADDOHA', 
    'MA0000012320': 'Holcim Maroc S.A',     'MA0000011488': 'ITISSALAT AL-MAGHRIB',    'MA0000012080': 'JET CONTRACTORS',
    'MA0000011801': 'LABEL VIE',            'MA0000012031': 'LESIEUR CRISTAL',         'MA0000012866': 'MANAGEM',
    'MA0000011462': 'RISMA',                'MA0000012007': 'SANLAM MAROC',            'MA0000010365': 'SOCIETE DES BOISSONS DU MAROC',
    'MA0000012833': 'SOTHEMA',              'MA0000012312': 'SODEP-Marsa Maroc',       'MA0000012783': 'SGTM S.A',
    'MA0000010019': 'SONASID',              'MA0000012205': 'TAQA MOROCCO',            'MA0000012262': 'TOTALENERGIES MARKETING MAROC',
    'MA0000010928': 'WAFA ASSURANCE',       'MA0000012296': 'AFMA',                    'MA0000012114': 'AFRIC INDUSTRIES SA',
    'MA0000010936': 'ALUMINIUM DU MAROC',   'MA0000010969': 'AUTO HALL',               'MA0000011009': 'AUTO NEJMA',
    'MA0000011991': 'BALIMA',               'MA0000011868': 'CARTIER SAADA',           'MA0000010340': 'CTM',
    'MA0000011793': 'MINIERE TOUISSIT',     'MA0000011421': 'DARI COUSPATE',           'MA0000011637': 'DISWAY',
    'MA0000011942': 'ENNAKL',               'MA0000010357': 'EQDOM',                   'MA0000011587': 'FENIE BROSSETTE',
    'MA0000012619': 'HPS',                  'MA0000011132': 'IB MAROC.COM',            'MA0000012387': 'IMMORENTE INVEST',
    'MA0000011678': 'M2M Group',            'MA0000011215': 'MAGHREBAIL',              'MA0000010985': 'MAGHREB OXYGENE',
    'MA0000010035': 'MAROC LEASING',        'MA0000012593': 'MED PAPER',               'MA0000012395': 'MUTANDIS SCA',
    'MA0000010993': 'REBAB COMPANY',        'MA0000012239': 'RESIDENCES DAR SAADA',    'MA0000011744': 'SALAFIN',
    'MA0000011660': 'PROMOPHARM S.A.',      'MA0000011595': 'REALISATIONS MECANIQUES', 'MA0000010415': 'OULMES',
    'MA0000012106': 'S.M MONETIQUE',        'MA0000010068': 'SMI',                     'MA0000011728': 'SNEP',
    'MA0000012700': 'STOKVIS NORD AFRIQUE', 'MA0000012056': 'STROC INDUSTRIE',         'MA0000012023': 'UNIMER',
    'MA0000010571': 'ZELLIDJA S.A',         'MA0000012460': 'ARADEI CAPITAL',          'MA0000012767': 'CASH PLUS S.A',
    'MA0000012627': 'CFG BANK',             'MA0000012528': 'TGCC S.A',                'MA0000012759': 'VICENNE',
    'MA0000010944': 'AGMA',                 'MA0000011934': 'COLORADO',                'MA0000012536': 'DISTY TECHNOLOGIES',
    'MA0000011579': 'INVOLYS',              'MA0000012163': 'MICRODATA',               'MA0000012858': 'T2S GROUP HOLDING'
}
ASSETS = [
    'AFMA', 'AFRIC INDUSTRIES SA', 'AFRIQUIA GAZ', 'AGMA', 'AKDITAL', 'ALLIANCES',
    'ALUMINIUM DU MAROC', 'ARADEI CAPITAL', 'ATLANTASANAD', 'ATTIJARIWAFA BANK',
    'AUTO HALL', 'AUTO NEJMA', 'BALIMA', 'BANK OF AFRICA', 'BCP', 'BMCI',
    'CARTIER SAADA', 'CASH PLUS S.A', 'CDM', 'CFG BANK', 'CIH', 'CIMENTS DU MAROC',
    'CMGP GROUP', 'COLORADO', 'COSUMAR', 'CTM', 'DARI COUSPATE', 'DELTA HOLDING',
    'DISTY TECHNOLOGIES', 'DISWAY', 'DOUJA PROM ADDOHA', 'ENNAKL', 'EQDOM',
    'FENIE BROSSETTE', 'HPS', 'IB MAROC.COM', 'IMMORENTE INVEST', 'INVOLYS',
    'ITISSALAT AL-MAGHRIB', 'JET CONTRACTORS', 'LABEL VIE', 'LESIEUR CRISTAL',
    'Holcim Maroc S.A', 'M2M Group', 'MAGHREB OXYGENE', 'MAGHREBAIL',
    'MANAGEM', 'MAROC LEASING', 'MED PAPER', 'MICRODATA', 'MINIERE TOUISSIT',
    'MUTANDIS SCA', 'OULMES', 'PROMOPHARM S.A.', 'REALISATIONS MECANIQUES',
    'REBAB COMPANY', 'RESIDENCES DAR SAADA', 'RISMA', 'S.M MONETIQUE', 'SALAFIN',
    'SANLAM MAROC', 'SGTM S.A', 'SMI', 'SNEP', 'SOCIETE DES BOISSONS DU MAROC',
    'SODEP-Marsa Maroc', 'SONASID', 'SOTHEMA', 'STOKVIS NORD AFRIQUE',
    'STROC INDUSTRIE', 'T2S GROUP HOLDING', 'TAQA MOROCCO', 'TGCC S.A',
    'TOTALENERGIES MARKETING MAROC', 'UNIMER', 'VICENNE', 'WAFA ASSURANCE', 'ZELLIDJA S.A'
]
REMOVED_ASSETS = [
    "CENTRALE DANONE",
    "HOLCIM ( Maroc )",
    "LYDEC",
    "NEXANS MAROC",
    "DELATTRE LEVIVIER MAROC",
    "AXA CREDIT",
    "TIMAR",
    "TASLIF"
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
SECTORS_ABBREVIATION = [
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
        "actions\n",
        "aaccttiioonnss\n",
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