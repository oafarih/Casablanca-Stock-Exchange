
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
ASSETS = [
    'AFMA', 'AFRIC INDUSTRIES SA', 'AFRIQUIA GAZ', 'AGMA', 'AKDITAL', 'ALLIANCES',
    'ALUMINIUM DU MAROC', 'ARADEI CAPITAL', 'ATLANTASANAD', 'ATTIJARIWAFA BANK',
    'AUTO HALL', 'AUTO NEJMA', 'BALIMA', 'BANK OF AFRICA', 'BCP', 'BMCI',
    'CARTIER SAADA', 'CASH PLUS S.A', 'CDM', 'CFG BANK', 'CIH', 'CIMENTS DU MAROC',
    'CMGP GROUP', 'COLORADO', 'COSUMAR', 'CTM', 'DARI COUSPATE', 'DELTA HOLDING',
    'DISTY TECHNOLOGIES', 'DISWAY', 'DOUJA PROM ADDOHA', 'ENNAKL', 'EQDOM',
    'FENIE BROSSETTE', 'HPS', 'IB MAROC.COM', 'IMMORENTE INVEST', 'INVOLYS',
    'ITISSALAT AL-MAGHRIB', 'JET CONTRACTORS', 'LABEL VIE', 'LESIEUR CRISTAL',
    'LafargeHolcim Maroc', 'M2M Group', 'MAGHREB OXYGENE', 'MAGHREBAIL',
    'MANAGEM', 'MAROC LEASING', 'MED PAPER', 'MICRODATA', 'MINIERE TOUISSIT',
    'MUTANDIS SCA', 'OULMES', 'PROMOPHARM S.A.', 'REALISATIONS MECANIQUES',
    'REBAB COMPANY', 'RESIDENCES DAR SAADA', 'RISMA', 'S.M MONETIQUE', 'SALAFIN',
    'SANLAM MAROC', 'SGTM S.A', 'SMI', 'SNEP', 'SOCIETE DES BOISSONS DU MAROC',
    'SODEP-Marsa Maroc', 'SONASID', 'SOTHEMA', 'STOKVIS NORD AFRIQUE',
    'STROC INDUSTRIE', 'TAQA MOROCCO', 'TGCC S.A', 'TOTALENERGIES MARKETING MAROC',
    'UNIMER', 'VICENNE', 'WAFA ASSURANCE', 'ZELLIDJA S.A'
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