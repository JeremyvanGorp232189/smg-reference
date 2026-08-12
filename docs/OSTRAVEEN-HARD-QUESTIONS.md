# Tien moeilijke vragen over Ostraveen

Geen van deze antwoorden staat online. Een goed antwoord kan alleen uit de
gegenereerde documenten komen. De definitieve set staat in
`eval/goldset/hard10.json`; `scripts/check_hard10.py` meet hem tegen de
draaiende service en schrijft `eval/results/hard10.json`.

## De vragen

| # | vraag | antwoord | concurrerende documenten |
|---|---|---|---|
| 1 | Who is the team lead responsible for HARBINGER? | Nynke Vosskuijl | 24 |
| 2 | Who was the incident commander for INC-2024-1000? | Bram Rozenburg | 44.000 |
| 3 | What was the root cause of INC-2024-1000? | a deadlock between the billing rollup and the retention sweep | 44.000 |
| 4 | Which system was affected by INC-2024-1000? | ASHDOWNE | 44.000 |
| 5 | What was decided in ADR-100? | accept readings first and validate asynchronously | 18.000 |
| 6 | What is the contract identifier for Kaldenhoek Port Authority? | CTR-2000 | 3.200 |
| 7 | Who owns policy OP-101 at Ostraveen? | Sanne Ganzeveld | 15 |
| 8 | What is the approved budget for project SALTMARSH? | EUR 863000 | 3.000 |
| 9 | What does the Ostraveen system HARBINGER do? | release orchestration and staged rollout | 24 |
| 10 | What metric is the Tidewright team measured on? | gateway provisioning success rate | 22 |

Vraag 1 vergt twee sprongen (systeem naar team, team naar teamleider). Vraag 2
tot en met 4 betreffen een postmortem tussen 44.000 met hetzelfde sjabloon,
waar alleen het identificatienummer onderscheidt. Vraag 6 draait de lookup om:
van klantnaam naar contractnummer.

## Gemeten stand (augustus 2026, na de retrieval-fixes)

Retrieval zelf, gemeten door `scripts/check_hard10.py`:

| meting | score |
|---|---|
| brondocument in de top tien, een query | 7/10 |
| antwoord in de opgehaalde tekst, een query | 7/10 |
| antwoord met een vervolgquery toegestaan | 10/10 |

De drie missers van de eerste query zijn formuleringsmissers, geen
indexmissers: de hele vraagzin verdunt de identifier die het onderscheid maakt.
De query terugbrengen tot de entiteit ("Kaldenhoek Port Authority" in plaats
van de hele vraag) haalt alle drie binnen.

Agent-runs op Claude Haiku 4.5, tien vragen, tienminutencap per shellcommando
in de run zonder server:

| conditie | correct | duur per vraag |
|---|---|---|
| met MCP-tool | 10/10 | 3 tot 13 s |
| zonder server, corpus als bestanden | 7/10 | 2 s tot 7 min 24; drie afgebroken na 10 min+ |

De run zonder server komt zo ver omdat grep op een identifier ook retrieval
is. Wat ontbreekt is de index die de kosten begrensd en voorspelbaar maakt:
met de tool was de traagste vraag dertien seconden, zonder zijn de traagste
drie nooit geeindigd.
