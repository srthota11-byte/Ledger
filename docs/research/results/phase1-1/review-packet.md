# Blind development review packet

Review status: pending independent human labels. Use only each description and direction.
Do not consult the generator, answer key, predictions, or external merchant databases.

Assign one category when the text reasonably supports a single spending activity:
Food and dining = prepared food/drink; Groceries = food retail; Utilities = household
service providers; Transportation = mobility/fuel/parking; Shopping = general goods;
Entertainment = leisure admissions/games; Healthcare = clinical/pharmacy;
Education = instruction.

Otherwise abstain and record ambiguous (multiple plausible activities), out_of_scope
(activity outside these eight), or insufficient (no adequate activity evidence).
Do not guess a business from an unfamiliar name. Direction does not establish financial
transaction kind, spending purpose, or category. No amounts/accounts/notes are available.
Mark the original-text evidence supporting your category, if any, and a merchant span
only when observable; do not guess a canonical company. Merchant identification and
category evidence are separate judgments. Offsets are half-open Unicode code points.
For each item return: item ID, category or abstain, reason, evidence span(s), merchant
span or none, confidence/uncertainty notes. Leave unresolved judgments explicit.

| Item | Description | Direction |
|---|---|---|
| R001 | SQ *PELUMO #6184 CA | debit |
| R002 | SQ *PELUMO PRINTED NOVELS #6184 CA | debit |
| R003 | Fern Market Cafe | debit |
| R004 | POS Miveki 9109 NY | credit |
| R005 | POS PELUNU FILM SCREENING 6733 NY | credit |
| R006 | POS PELUNU CINEMA 6733 NY | credit |
| R007 | SQ *KELEKI COOKED SUPPER #4264 CA | debit |
| R008 | TST-Ruviq #7414 TX | debit |
| R009 | SQ *PELUMO BOOKSTORE #6184 CA | debit |
| R010 | TST-Zaniq prescription medicines #6710 TX | debit |
| R011 | PAYPAL *Kelumo 9843 ONLINE | credit |
| R012 | TST-Ruviq Electric #7414 TX | debit |
| R013 | Orbit Books and Classes | credit |
| R014 | POS PELUNU 6733 NY | credit |
| R015 | BILL: Amber Property Management | debit |
| R016 | TST-Ruviq household electricity #7414 TX | debit |
| R017 | WEB: Velvet Hardware, branch 7 | debit |
| R018 | CARD / Marigold Café / ONLINE | debit |
| R019 | TST-Zaniq Pharmacy #6710 TX | debit |
| R020 | PAYPAL *ZANEKI TUITION 2940 ONLINE | credit |
| R021 | SQ *KELEKI CAFE #4264 CA | debit |
| R022 | SQ *KELEKI #4264 CA | debit |
| R023 | PAYPAL *ZANEKI 2940 ONLINE | credit |
| R024 | Fictional Pay | credit |
| R025 | PAYPAL *Kelumo vehicle garaging 9843 ONLINE | credit |
| R026 | TST-Zaniq #6710 TX | debit |
| R027 | CLASS PAYMENT: Lark Tutoring | credit |
| R028 | POS Miveki fresh vegetables 9109 NY | credit |
| R029 | PAYPAL *ZANEKI ACADEMIC INSTRUCTION 2940 ONLINE | credit |
| R030 | POS Miveki Market 9109 NY | credit |
| R031 | METRO ** Moonrise Transit ** | credit |
| R032 | PAYPAL *Kelumo Parking 9843 ONLINE | credit |
