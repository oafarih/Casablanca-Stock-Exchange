const SHORT_NAMES: Record<string, string> = {
  'MASI AGROALIMENTAIRE / PRODUCTION': 'Agroalimentaire',
  'MASI ASSURANCES': 'Assurances',
  'MASI BATIMENT ET MATERIAUX DE CONSTRUCTION': 'Bâtiment et matériaux',
  'MASI BANQUES': 'Banques',
  'MASI BOISSONS': 'Boissons',
  'MASI CHIMIE': 'Chimie',
  'MASI DISTRIBUTEURS': 'Distributeurs',
  'MASI ELECTRICITE': 'Électricité',
  'MASI INDUSTRIE AGRICOLE': 'Industrie agricole',
  'MASI INDUSTRIE PHARMACEUTIQUE': 'Industrie pharmaceutique',
  'MASI INGENIERIES ET BIENS D’EQUIPEMENT INDUSTRIELS': 'Ingénierie et équipement',
  'MASI PARTICIPATION ET PROMOTION IMMOBILIERES': 'Promotion immobilière',
  'MASI LOISIRS ET HOTELS': 'Loisirs et hôtels',
  'MASI MATERIELS,LOGICIELS ET SERVICES INFORMATIQUES': 'Informatique',
  'MASI MINES': 'Mines',
  'MASI PETROLE ET GAZ': 'Pétrole et gaz',
  'MASI SYLVICULTURE ET PAPIER': 'Sylviculture et papier',
  'MASI SANTE': 'Santé',
  'MASI SERVICES DE TRANSPORT': 'Services de transport',
  'MASI SOCIETE DE FINANCEMENT ET AUTRES ACTIVITES FINA': 'Sociétés de financement',
  'MASI SOCIETES DE PORTEFEUILLES - HOLDINGS': 'Holdings',
  'MASI SOCIETES DE PLACEMENT IMMOBILIER': 'Placement immobilier',
  'MASI TELECOMMUNICATIONS': 'Télécommunications',
  'MASI TRANSPORT': 'Transport',
}

export const MAX_COMPARED = 5
export const DEFAULT_COMPARED = ['MASI', 'MASI 20', 'MASI MID AND SMALL CAP']

export type Compared = { name: string; slot: number }

export function shortIndexName(name: string): string {
  return SHORT_NAMES[name] ?? name
}

export function addCompared(compared: readonly Compared[], name: string): Compared[] {
  if (compared.length >= MAX_COMPARED || compared.some((item) => item.name === name)) return [...compared]
  const used = new Set(compared.map((item) => item.slot))
  const slot = [...Array(MAX_COMPARED).keys()].find((candidate) => !used.has(candidate)) ?? 0
  return [...compared, { name, slot }]
}

export function removeCompared(compared: readonly Compared[], name: string): Compared[] {
  return compared.filter((item) => item.name !== name)
}

export function initialCompared(available: readonly string[]): Compared[] {
  return DEFAULT_COMPARED.filter((name) => available.includes(name)).reduce<Compared[]>(addCompared, [])
}
