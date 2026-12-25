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

## Decisioni del proprietario

Gli ID CONV-OD-* identificano decisioni del proprietario, distinti dagli ID LAB-* delle modifiche. Una decisione non autorizza automaticamente implementazione, integrazione o rilascio.

### CONV-OD-001: separazione dell'Indice Locale V1 da F012

- Data: 2026-12-24
- Tipo: decisione architetturale
- Stato decisione: APPROVED BY OWNER
- Implementazione: CANDIDATE / NOT QUALIFIED
- Integrazione in MonthasDevMind: NOT AUTHORIZED
- Contratto CLI persistente: OPEN
- Ambito: Lab 96b8e11, knowledge/local_index.py, cli_local.py e ramo non-dry-run di cli.py
- Etichette: NEW, CONTRACT-CHANGE, SECURITY-IMPACT, BLOCKED
- Evidenza: IMPLEMENTED da ispezione statica; test non eseguiti; qualificazione non verificata
- Riferimento: LAB-RETRO-001; D-01, D-03, D-12, D-15, D-18

Decisione: Local Index V1 rimane un candidato separato da F012. Il ramo Alpha index --dry-run risulta preservato staticamente, ma non è stata dimostrata equivalenza a runtime. La modifica al parser Lab, che non richiede più --dry-run, resta aperta sotto OD-10.

Non autorizza merge, cherry-pick, rebase, adozione in Mind, esecuzione di test o modifica del contratto CLI persistente.

Gate invariati: Alpha Stable NOT DECLARED; N6 NOT NATIVE QUALIFIED; Phase B NOT AUTHORIZED; Windows broker HOLD; Production BLOCKED; G9 BLOCKED. IDX-001..004 OPEN.

### Decisioni aperte

| ID | Stato | Oggetto |
| --- | --- | --- |
| OD-2 | APPROVED BY OWNER: M1 = PARTIAL | Stato M1: parziale. Local Index V1 resta un candidato separato, non qualificato; nessuna qualificazione nativa F012. |
| OD-3 | APPROVED BY OWNER — ARCHITECTURE ONLY, Option B | Separare la CI ordinaria hosted dai test F012/R10 a gate nativo, con selezione fail-closed. Implementazione, esecuzione di test e modifiche ai workflow NON AUTORIZZATE. |
| OD-4 | PENDING | Limiti di ricerca aumentati a 100k |
| OD-5 | PENDING | Dipendenza tzdata Windows |
| OD-6 | PENDING | Snapshot AGENTS: 39ecc94 storico, 96b8e11 baseline |
| OD-7 | PENDING | Rigenerazione manifest dopo congelamento documentale |
| OD-8 | PENDING | Handoff retrospettivi dei commit Lab |
| OD-9 | PENDING | Quattro righe non-F del manifest |
| OD-10 | PENDING | Parser Lab: --dry-run non più obbligatorio; correzione, ripristino o contratto distinto |

Nessuna decisione PENDING è autorizzata da questo batch.

### Provenienza delle decisioni (B0-DOC-01)

- OD-2 e OD-3 sono decisioni del proprietario, registrate in questo documento su indicazione diretta del proprietario.
- Una decisione del proprietario non equivale ad autorizzazione di implementazione, esecuzione di test, modifica di workflow, integrazione in MonthasDevMind o qualificazione.
- D1–D8 e N1–N3 restano PROPOSED / PENDING. D3 (autorità di approvazione, firma e registro monouso) e D4 (provider VM e snapshot) restano OPEN.
