# MonthasDevLab - Convergence Change Register v1.0 (PROPOSTA)

**Stato:** DRAFT. Registro cumulativo; non equivale a certificazione o autorizzazione di merge.

## Convenzioni
- Un ID immutabile per unità di cambiamento: `LAB-YYYYMMDD-NNN` (oppure ID storico stabile già assegnato).
- Etichette: `NEW`, `MODIFIED`, `CONTRACT-CHANGE`, `SECURITY-IMPACT`, `TEST-ONLY`, `DOC-ONLY`, `BLOCKED`.
- Evidenza: `IMPLEMENTED`, `TESTED`, `VERIFIED`, `INFERRED`, `UNKNOWN`, `PRODUCTION-QUALIFIED` (solo con gate formale).
- Decisione: `PENDING`, `ADOPT`, `ADAPT`, `DEFER`, `EXCLUDE`. `PENDING` è il default.
- Una voce non va cancellata dopo correzione: aggiungere link a voce/commit risolutivo.

## Registro iniziale retrospettivo (da validare)
| ID | Feature / ambito | Etichette | Evidenza | Delta / riferimenti | Rischio aperto | Decisione |
| --- | --- | --- | --- | --- | --- | --- |
| LAB-RETRO-001 | CLI `index` persistente separato dal dry-run F012 | NEW, MODIFIED, CONTRACT-CHANGE, SECURITY-IMPACT, BLOCKED | IMPLEMENTED (ispezione statica parziale) | `src/monthasdevmind/cli.py`, `cli_local.py`, `knowledge/local_index.py`; Lab `39ecc94` | IDX-001..004, semantica `complete`, recupero/atomicità | PENDING |
| LAB-RETRO-002 | Framework agenti e orchestrazione | NEW, SECURITY-IMPACT | INFERRED (inventario e report, non test) | `src/monthasdevmind/agents/` | Grant, isolamento, cancellazione e bypass | PENDING |
| LAB-RETRO-003 | Workflow autonomia e approvazioni | NEW, SECURITY-IMPACT | INFERRED | `src/monthasdevmind/autonomy/` | Mutazioni, approvazione umana, test | PENDING |
| LAB-RETRO-004 | MCP e VS Code | NEW, SECURITY-IMPACT | INFERRED | `src/monthasdevmind/integrations/` | Superficie RPC, accessi, configurazione | PENDING |

> Le voci retrospettive sono candidate di analisi, non prove di completezza.

## Modello per nuove voci
| ID | Data UTC | Feature | Etichette | Baseline Mind | Base Lab -> HEAD Lab | File e diff | Contratti/API | Test/evidenze | Documenti aggiornati | Rischi/blocchi | Dipendenze | Decisione / approvatore |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LAB-YYYYMMDD-NNN | YYYY-MM-DD | Fxxx | NEW | SHA | SHA -> SHA | percorsi | nessuno / dettagli | UNKNOWN | elenco / N/A motivato | elenco | elenco | PENDING |

## Problemi noti da riconciliare
- `IDX-001`: possibile divergenza fra `IndexReport.complete` e `paths.json.complete`.
- `IDX-002`: `complete` mancante nel registro non viene validato come obbligatorio.
- `IDX-003`: registro mancante inizializzato come completo; valutare semantica del bootstrap.
- `IDX-004`: validazione parziale di versione e struttura del registro.

Non correggere né chiudere questi punti senza revisione del contratto e autorizzazione distinta.
