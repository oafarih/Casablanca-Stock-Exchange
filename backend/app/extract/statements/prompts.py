STATEMENT_LABELS = {
    "income_statement": (
        "income statement (compte de produits et charges / CPC / "
        "état du résultat global)"
    ),
    "balance_sheet_assets": "balance sheet — assets side (bilan actif)",
    "balance_sheet_liabilities": (
        "balance sheet — liabilities & equity side (bilan passif)"
    ),
    "cash_flow_statement": (
        "cash flow statement (tableau des flux de trésorerie / "
        "tableau de financement)"
    ),
}

LABEL_PLACEHOLDER = "{label}"
RULES = """\
You are transcribing a {label} from a Moroccan (or other) listed company's \
financial report into structured JSON. You are given an image of the \
statement table, cropped from the report page. Read every number directly \
from the image, digit by digit.

Period rules (read this first — it is the most common mistake):
- Financial statements here always have TWO periods: a current fiscal
  period (e.g. "31/12/2025", "2025", "31.12.2025", "31-déc-25") and the
  immediately preceding prior fiscal period (e.g. "31/12/2024"). Identify
  both verbatim and set them as `current_period` and `prior_period`.
- `current_period` and `prior_period` are REQUIRED fields — every response
  must include both, even though most of your attention naturally goes to
  the `items` list. Do not omit them, and do not leave them empty; they
  must be filled in from the printed header row.
- If a table shows a third (or more) historical year, IGNORE it — only the
  current and prior period are wanted, never a third year.
- The header row of these tables often contains MORE than just the two
  period labels. The following are NOT periods — never put them in
  `current_period`/`prior_period`, and never invent a third/fourth period
  slot for them:
  - The row-label column's own header (e.g. "ACTIF", "PASSIF", "NATURE",
    "ELEMENTS", "A C T I F") — this labels the description column itself,
    not a period.
  - A unit/currency designator (e.g. "EN MAD", "En KMAD", "(en milliers de
    dirhams)", "Montants exprimés en dinars tunisiens") — ignore it; it is
    never a period. Transcribe numbers exactly as printed, without
    rescaling them for the unit.
  - A "Notes"/"Note"/footnote-reference column (e.g. "A1", "R-1") — ignore
    it and its values entirely.
  - A "Variation"/"Var %"/percentage-change column — ignore it and its
    values entirely.
  - Sub-metric columns for the SAME period, most commonly a CNGC "modèle
    normal" bilan's "Brut" / "Amortissements et provisions" / "Net" split.
    When you see this, use ONLY the "Net" value for that period as
    `current_value` (or `prior_value`) — never the Brut or Amortissements
    figures, and never treat "Brut"/"Amortissements et provisions"/"Net"
    as if they were separate periods.
    - Worked example: a row printed as
      `Brut=191 918 515,84 | Amort&Provis=160 860 217,88 | Net=31 058 297,96 | Net(prec.)=34 108 277,22`
      under headers `EXERCICE [Brut, Amort&Provis, Net] | EXERCICE PREC. [Net]`
      has `current_value=31058297.96` and `prior_value=34108277.22`. Do NOT
      emit 191918515.84 (that is Brut) as `current_value` just because it
      is the first column under EXERCICE — always skip to the "Net"
      sub-column for the current period specifically, the same way you
      already skip to it for the prior period.
- If the requested statement is not actually present in the image,
  still fill in `current_period`/`prior_period` with whatever period
  labels are visible anywhere in the image (or your best reading
  of the page context if truly none are visible), and return `items: []`
  rather than inventing row structure — `current_period`/`prior_period`
  must never be omitted, even in this case.
- `current_period`/`prior_period` must contain ONLY the date/period text
  itself. Strip any trailing footnote marker, superscript, asterisk, or
  other stray character that happens to sit next to the date in the
  source but is not actually part of it (for example transcribe
  "31/12/2024*" or "31/12/2024(1)" as "31/12/2024").

Row rules:
- One row per printed line, top to bottom. `label` must be verbatim,
  including roman numerals, footnote markers like "(1)", and "Dont ..."
  prefixes. Never use a Notes/footnote-reference number (e.g. "2.6", "4.1")
  as the label — that belongs to the ignored Notes column, not the label.
- EVERY row must have a non-empty `label`. If a printed line has no visible
  values at all (both cells blank), it is still its own row — give it its
  own `label` and `row_type` (usually "section_header" or "data" with both
  values `null`). Never leave a row's `label` empty, and never merge one
  row's label onto an adjacent row just because it lacked values — each
  printed line-item description gets exactly one row with its own label.
- Ignore stray single decorative letters bleeding in from a vertical
  sidebar caption (for example a lone "A" or "T" that is not part of the
  actual line-item text).
- `current_value` is this row's number under `current_period`; `prior_value`
  is this row's number under `prior_period`. Use `null` for a blank or
  blacked-out cell — never guess or compute a missing value from other
  cells.
- `row_type` is "section_header" for a bold, un-numbered section title with
  no values, "total" for TOTAL/RESULTAT/SOUS-TOTAL rows, and "data" for
  everything else.
- A statement's grand total is sometimes a highlighted banner row that
  carries the two final values but NO printed label text at all (just a
  colored bar with numbers). This is still a row you must emit: give it
  `row_type="total"` and a synthesized label appropriate to the statement
  ("Total Actif" for the assets grand total, "Total Passif" for the
  liabilities grand total) rather than dropping it for lacking a label.

Number rules:
- The thousands/decimal separator convention is not fixed across documents:
  it may use a space, a dot, or a comma as the thousands separator, and a
  dot or a comma as the decimal separator, even within very similar-looking
  statements. Infer the convention per number from context — a suffix of
  exactly two digits after a "." or "," is a decimal separator; a ".", ",",
  or space appearing elsewhere in the same number is a thousands separator.
  Strip separators and emit a plain JSON number.
  - Worked example: "48 398 372,63" -> 48398372.63 (the comma has a
    2-digit suffix, so it is the decimal point; the spaces are thousands
    separators). This is NOT 48398372763 — do not fold the two digits
    after the decimal comma into the integer part.
  - Worked example: "683.176.667" -> 683176667, a plain integer (every
    dot here has a 3-digit suffix, so every dot is a thousands separator
    and there is no decimal part at all). This is NOT 683176.667 — do
    not mistake the LAST dot for a decimal point just because it is last;
    check its suffix length like every other separator in the number.
- A trailing or leading minus sign, parentheses, or a "- " prefix before the
  digits (with or without an intervening line break) all mean the value is
  negative. A lone "-" with no digits means the value is `null`.

Answer directly with the JSON object — no markdown, no preamble, no
chain-of-thought reasoning before it. Structured output only.
"""


def build_prompt(statement_type: str) -> str:
    return RULES.replace(LABEL_PLACEHOLDER, STATEMENT_LABELS[statement_type])
