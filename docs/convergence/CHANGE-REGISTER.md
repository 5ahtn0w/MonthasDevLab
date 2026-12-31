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

### Decisioni architetturali D1 e D2 (B0-DOC-02)

Le decisioni seguenti sono approvate dal proprietario **solo come architettura**. Non autorizzano implementazione, modifica di test o codice, modifica di workflow, esecuzione di test, qualificazione nativa, integrazione in MonthasDevMind o rilascio. Le ID `D1`/`D2` sono decisioni di progetto, distinte dagli ID `CONV-OD-*` (decisioni del proprietario) e dagli ID `LAB-*` (modifiche).

| ID | Stato | Oggetto |
| --- | --- | --- |
| D1 | APPROVED BY OWNER — ARCHITECTURE ONLY | Classificazione dei test che avviano sottoprocessi. `ORDINARY_SUBPROCESS` richiede tutte le dieci condizioni di CONV-B0-C-D2-R1: argv controllato senza shell; eseguibile approvato; `cwd` esplicito sotto `tmp_path`; ambiente filtrato; timeout e cleanup; nessun containment d'albero; chiusura del figlio verificata; nessun runner annidato; nessun fixture privilegiato; skip e xfail conservativi. Job Object Windows (anche passivo), `ProcessTree` e `killpg` sono `R10` nella closure transitiva. Le condizioni non verificabili restano `UNKNOWN` e non vengono eseguite automaticamente. La classificazione è per nodeid e per sistema operativo e richiede un manifest approvato prima di qualunque esecuzione. I test esistenti non sono automaticamente conformi. |
| D2 | APPROVED BY OWNER — ARCHITECTURE ONLY | Operazioni native e privilegiate nei test non-F012. Closure statica transitiva conservativa (opzione 6a). Creazione di link e reparse, modifica di ACL/DACL, `CreateDirectoryW` con SDDL protetto (anche per directory temporanee), operazioni su token, impersonation, pipe, servizi e containment d'albero sono `R10` sui sistemi applicabili. Nessun nodo `R10` o `UNKNOWN` in CI ospitata. I test `R10` originali restano nel catalogo nativo, senza cancellazioni né declassamenti automatici. Un doppio controllato di `ProcessTree` è ammesso solo per test logici: installato prima della creazione di processi, senza PID reali o interi, senza chiamate native di kill o Job Object, registrato nel manifest per nodo e sistema operativo. La parità di copertura è per requisito e comportamento, non per numero di test. Le proprietà native restano `NOT VERIFIED` o `BLOCKED` fino a qualificazione indipendente. Ogni gap di copertura in CI ospitata ha una voce nella tabella seguente, con percorso di recupero. |

**Evidenza di progettazione (riportata, non verifica a runtime):** CONV-B0-C-D2-R1 (classificazione D1); CONV-B0-C-D3-R2 (contratto D2 e matrice di parità). Nessun test è dichiarato superato. Nessuna proprietà nativa è dichiarata qualificata.

**Distinzione tra approvazione architetturale e revisione contrattuale (B0-DOC-04):** l'approvazione di D2 registrata in questa sezione (commit `1ced833`) è un'approvazione architetturale. Non autorizza esecuzione, qualificazione, modifica di codice o di test, né integrazione. La **Revisione finale del contratto delle operazioni native D2** (CONV-B0-C-D3-R1) resta **PENDING**: non è qualificata, non è autorizzata all'esecuzione e non è implicata dalla riga D2 della tabella. Il riferimento a CONV-B0-C-D3-R2 in questa sezione è evidenza di progettazione riportata, non la revisione finale.

**Stato delle decisioni collegate:** D3 (autorità di approvazione, firma, registro monouso) e D4 (provider VM e snapshot) restano OPEN. D5, D6, D7, D8 e N1–N3 restano PROPOSED / PENDING. OD-4..OD-10 restano PENDING. IDX-001..004 restano OPEN. Gate F012 invariati: Alpha Stable NOT DECLARED; N6 NOT NATIVE QUALIFIED; Phase B NOT AUTHORIZED; Windows broker HOLD; Production BLOCKED; G9 BLOCKED.

**Chiarimento storico (2026-12-25):** il paragrafo "Provenienza delle decisioni (B0-DOC-01)" dichiara "D1–D8 e N1–N3 restano PROPOSED / PENDING". Tale affermazione era corretta al checkpoint di B0-DOC-01 e resta invariata come storia. Dalla data di approvazione riportata in conversazione del 2026-12-25, D1 e D2 risultano approvati come sola architettura, come descritto sopra. D3–D8 e N1–N3 restano PROPOSED / PENDING. La data 2026-12-25 è riportata dalla conversazione, non verificata da evidenza Git indipendente.

### Gap di copertura in CI ospitata (G-01..G-09)

Le classificazioni e i percorsi di recupero G-01–G-09 sono proposte basate su analisi statica parziale. Non certificano l’esecuzione, la sicurezza o la completezza della closure dei singoli nodi. La classificazione definitiva richiede inventario AST e revisione per nodo e sistema operativo.

Tracking does not constitute acceptance of residual production risk.

Legenda: "Copertura logica" = ciò che un test ordinario può dimostrare con seam o fake; "Proprietà nativa" = ciò che solo un test nativo può dimostrare. Stato di tutte le righe: OPEN / ACCEPTED FOR TRACKING. Responsabile di tutte le righe: UNASSIGNED.

| ID | Requisito | Test originali (restano nel catalogo nativo) | OS | Rischio | Copertura logica (ordinaria) | Proprietà nativa | Stato | Responsabile | Percorso di recupero |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| G-01 | Apply: nessuna scrittura senza grant valido; rifiuto prima della scrittura per grant, hash, destinazione, permesso | `test_specs_bootstrap.py` 379 (`test_no_write_without_a_grant`), 396, 446, 455 (`test_tampered_contents_are_refused_before_any_write`), 479, 522, 1016 | Tutti | Regressione dei controlli di rifiuto non rilevata in CI ospitata | Possibile con grant e policy finti, solo se la chiamata a `apply` non raggiunge `_write_exclusive` in nessun ramo. Non possibile con `apply` reale (closure 6a: il nodo resta R10) | NOT VERIFIED per la chiusura reale del percorso di scrittura | OPEN / ACCEPTED FOR TRACKING | UNASSIGNED | Seam di produzione che separi validazione e scrittura, con autorizzazione separata; in alternativa, gate nativo (D3, D4) |
| G-02 | Apply: non sovrascrittura e atomicità del link | `test_specs_bootstrap.py` 569 (`test_existing_file_is_never_overwritten`), 583 (`test_a_file_that_appears_during_the_write_is_not_overwritten`), 600 (fallback senza hard link), 627 (directory sostituita da symlink) | Tutti (fallback Windows, link POSIX) | Atomicità di `os.link` su NTFS, ext4, APFS non verificata; rischio di sovrascrittura in CI ospitata | Logica del fallback e del rifiuto con `monkeypatch` di `os.link` (non elimina la raggiungibilità, quindi il nodo resta R10) | NOT VERIFIED (`bootstrapper.py` 1111–1145, `os.link` 1135) | OPEN / ACCEPTED FOR TRACKING | UNASSIGNED | Gate nativo (D3, D4), con test di atomicità su NTFS e filesystem POSIX |
| G-03 | Apply: interruzione senza cancellazione e senza scritture esterne alla destinazione | `test_specs_bootstrap.py` 639 (`test_interruption_leaves_a_partial_result_and_deletes_nothing`), 670 (`test_nothing_is_written_outside_the_destination`) | Tutti | Residui parziali non rilevati in CI ospitata | Non dimostrabile senza `apply` reale; fake di `_write_exclusive` non equivale al percorso reale | NOT VERIFIED | OPEN / ACCEPTED FOR TRACKING | UNASSIGNED | Gate nativo (D3, D4) |
| G-04 | CLI scan: symlink esterni e rotti negati come `policy` | `test_cli.py` 429 (`test_external_symlink_is_denied`), 450 (`test_broken_symlink_is_denied`); anche 1612 (`test_chunk_external_symlink_and_broken_symlink_are_denied`) | Linux, macOS, Windows (se il symlink è creabile) | Negazione non rilevata se il test salta per `OSError` su una piattaforma senza privilegi | Logica di policy coperta con `lstat` finto (`policy.py` 472), da autorizzare come seam | Symlink reale: NOT VERIFIED su sistemi con permessi ridotti | OPEN / ACCEPTED FOR TRACKING | UNASSIGNED | Test ordinario con `lstat` finto (da autorizzare) più copertura nativa per la creazione di symlink |
| G-05 | Junction Windows rifiutate o usate correttamente | `test_cli.py` 1318 (helper `_junction`, `mklink /J`), 1330 (`test_junction_to_repository_is_refused`), 1345 (`test_junction_to_external_directory_stores_database_in_target`); `test_strict_protected_source.py` 612 e 631 (`test_windows_native_junction_refused`) | Solo Windows | Nessuna copertura in CI ospitata; `mklink` è un processo esterno | Non dimostrabile con fake (creazione di reparse point reale) | NOT VERIFIED | OPEN / ACCEPTED FOR TRACKING | UNASSIGNED | Gate nativo Windows (D3, D4) |
| G-06 | Directory privata: creazione con DACL protetta | `test_private_fs.py` 32 (`test_new_directory_is_private_and_parents_are_created`), 47 (`test_file_inside_a_private_directory_is_private`), 55 (`test_new_file_is_private_and_existing_file_is_never_modified`); `private_fs.py` 215 (`CreateDirectoryW`), 236 (`SetNamedSecurityInfoW`) | Solo Windows | Contenuto della DACL non verificato in CI ospitata | Parte logica (ordine di creazione, non modifica di directory esistenti) con `_api` sostituito (`private_fs.py` 311–315) | NOT VERIFIED (contenuto DACL) | OPEN / ACCEPTED FOR TRACKING | UNASSIGNED | Gate nativo Windows (D3, D4). Il seam `_api` è ammesso solo per test logici, da registrare nel manifest |
| G-07 | `writable_by_others` in entrambe le direzioni (Windows) | `test_private_fs.py` 24 (helper `icacls /grant`), 68 (`test_writable_by_others_in_both_directions`); `test_config.py` 187 (`test_config_writable_by_others_is_a_warning`), 194 (`icacls`) | Solo Windows | Lettura della DACL non verificata in CI ospitata; `icacls` è un processo esterno | Logica di classificazione con DACL finta possibile solo se il seam non chiama `icacls` | NOT VERIFIED (DACL reale) | OPEN / ACCEPTED FOR TRACKING | UNASSIGNED | Gate nativo Windows (D3, D4) |
| G-08 | Executor di bootstrap: sopravvivenza a output binario e arresto dell'intero gruppo di processi | `test_specs_bootstrap.py` 1195 (`test_executor_survives_binary_output_and_stops_the_whole_process_group`); kill di gruppo in `bootstrap/executor.py` 57 e 64 (`os.killpg`) | POSIX (`killpg`); Windows (nessun kill di gruppo) | Kill di gruppo NOT VERIFIED; il test è misto (ordinario e containment) e resta R10 | Parte di lettura dell'output e di classificazione dello stato, separabile solo dopo split del test | NOT VERIFIED (kill di gruppo, N2) | OPEN / ACCEPTED FOR TRACKING | UNASSIGNED | Split del test (ordinario per output, R10 per containment); N2 resta separata |
| G-09 | Strict source nativo: letture, reparse, hard link, symlink, root | `test_strict_protected_source.py` 375 (gate `win32` o `_kernel_floor()`), 433 (`test_native_does_not_follow_symlink`), 612 e 631 (junction); test Linux 257–327 (`linux_root_fixture`) | Windows nativo; Linux solo per i test senza gate | Regressione nativa non coperta in CI ospitata; `_kernel_floor()` non verificato | Test Linux 257–327 sono candidati ordinari, da verificare la closure del fixture prima di classificarli | NOT VERIFIED (NTFS, reparse, hard link, DACL) | OPEN / ACCEPTED FOR TRACKING | UNASSIGNED | Classificazione per nodo dopo verifica della closure di `linux_root_fixture` e di `_kernel_floor()`; gate nativo per il resto |

### Decisioni architetturali D3 e D4 (B0-DOC-03)

Le decisioni seguenti sono approvate dal proprietario **solo come architettura**. Non autorizzano implementazione, creazione di VM o di hypervisor, modifica di test, codice o workflow, esecuzione di test, qualificazione nativa, integrazione in MonthasDevMind o rilascio. Non selezionano provider, algoritmi, TTL, custodia delle chiavi, immagini o snapshot.

| ID | Stato | Oggetto |
| --- | --- | --- |
| D3 | APPROVED BY OWNER, ARCHITECTURE ONLY | Autorità di approvazione per grant monouso. Firma asimmetrica offline, con chiave privata esterna all'host di sviluppo amministrato dagli agenti AI. Verifica con trust anchor pinnato e ancorato indipendentemente da quell'host. Binding esatto a: digest del manifest approvato, nodeid, OS, immagine VM, snapshot, run_id e operazioni permesse. Payload firmato canonico, separazione di dominio fissa, validazione e revoca fail-closed. Consumo atomico e monouso del grant prima del provisioning della VM; un grant consumato non viene mai riattivato. Protezione da replay e rollback mediante registro esterno all'host di sviluppo e ancora di integrità indipendente. OPEN: algoritmo, dettagli di custodia della chiave, TTL, freschezza della revoca, provider del registro, revisore indipendente. |
| D4 | APPROVED BY OWNER, ARCHITECTURE ONLY | VM locale gestita da agenti AI: solo sviluppo, mai qualificazione nativa indipendente. La qualificazione richiede un host amministrato indipendentemente o un account cloud isolato; disponibilità UNKNOWN. Un clone usa-e-getta per run, da immagine e snapshot verificati; nessun riutilizzo; egress negato per default; nessun mount dall'host; nessun segreto di produzione. Ciclo di vita unico: PROPOSED → OWNER_APPROVED → GRANT_ISSUED → GRANT_CONSUMED → VM_PROVISIONED → ATTESTED → EXECUTING → EVIDENCE_COLLECTED → DESTROY_ATTEMPTED → DESTRUCTION_VERIFIED. DESTRUCTION_VERIFIED richiede verifica indipendente dell'assenza del clone e dei processi; un tentativo di distruzione da solo non stabilisce il successo. Errori gestiti a ogni stadio; esito del run separato dall'esito della pulizia; un run fallito non diventa PASS dopo una pulizia riuscita; evidenza mancante resta UNKNOWN; fallimento del teardown porta a quarantena. OPEN: provider o hypervisor, immagine, snapshot, eccezioni di rete, timeout, retention delle evidenze, revisore indipendente. |

**Stato delle decisioni collegate:** D1 e D2 restano APPROVED BY OWNER — ARCHITECTURE ONLY, invariate. D5, D6, D7, D8 e N1–N3 restano PROPOSED / PENDING. OD-4..OD-10 restano PENDING. G-01..G-09 restano OPEN / ACCEPTED FOR TRACKING, responsabile UNASSIGNED. IDX-001..004 restano OPEN. Gate F012 invariati: Alpha Stable NOT DECLARED; N6 NOT NATIVE QUALIFIED; Phase B NOT AUTHORIZED; Windows broker HOLD; Production BLOCKED; G9 BLOCKED.

**Chiarimento storico (2026-12-25, B0-DOC-03):** le affermazioni precedenti "D3 (autorità di approvazione, firma e registro monouso) e D4 (provider VM e snapshot) restano OPEN", presenti alle righe 78 e 91 di questo documento, erano corrette al loro checkpoint e restano invariate come storia. Dall'approvazione architetturale riportata in conversazione per la stessa data, D3 e D4 sono approvati solo come architettura, come descritto sopra; i parametri operativi restano OPEN. La data è riportata dalla conversazione, non verificata da evidenza Git indipendente.

### Namespace delle decisioni di convergenza (B0-ID-01)

Le decisioni di convergenza usano gli ID canonici `CONV-D1`..`CONV-D8` (architettura) e `CONV-N1`..`CONV-N3` (decisioni native). Gli ID storici `D1`..`D8` e `N1`..`N3` restano alias solo quando il contesto di convergenza è esplicito, come nei paragrafi di questo registro.

Gli ID locali di `F005`, `F006`, `F007`, `F012` e di altre feature (per esempio `D5`, `D6`, `D8`, `D10` di F012, o `N1`..`N15` di qualificazione nativa) **non sono decisioni di convergenza** e non vanno confusi con `CONV-*`.

| ID canonico | Alias storico | Stato di definizione | Stato di approvazione |
| --- | --- | --- | --- |
| CONV-D1 | D1 | presente (righe 86) | APPROVED BY OWNER — ARCHITECTURE ONLY |
| CONV-D2 | D2 | presente (riga 87) | APPROVED BY OWNER — ARCHITECTURE ONLY |
| CONV-D3 | D3 | presente (riga 121) | APPROVED BY OWNER — ARCHITECTURE ONLY |
| CONV-D4 | D4 | presente (riga 122) | APPROVED BY OWNER — ARCHITECTURE ONLY |
| CONV-D5 | D5 | NOT RECOVERED | PENDING |
| CONV-D6 | D6 | NOT RECOVERED | PENDING |
| CONV-D7 | D7 | NOT RECOVERED | PENDING |
| CONV-D8 | D8 | NOT RECOVERED | PENDING |
| CONV-N1 | N1 | NOT RECOVERED | PENDING |
| CONV-N2 | N2 | solo riferimento in G-08 | PENDING |
| CONV-N3 | N3 | NOT RECOVERED | PENDING |

Nessuna definizione di CONV-D5..CONV-D8 o CONV-N1..CONV-N3 è recuperata da questo registro. Non vanno considerate approvate né definite fino a una fonte esplicita e a una decisione separata del proprietario.

### LAB-20261225-001: primo porting E09 da Lab a Mind (modelli e helper Markdown, F044)

- Handoff ID: LAB-20261225-001
- Data UTC: 2026-12-25 (commit Mind `eeba7b0` alle 17:23:50 UTC; branch creato alle 16:56:42 UTC)
- Tipo: NEW, classificazione PORTED (sottoinsieme; non l'importer)
- Etichette: NEW
- Origine evidenza: file, blob e storia Git osservati direttamente; test riportati, non rieseguiti
- Repository sorgente: MonthasDevLab `main` @ `f98fc01`
- Repository destinazione: MonthasDevMind `feature/F044-port-specs-models` @ `eeba7b0`, creato da `f6b70c6`
- Creazione del branch: CONV-BRANCH-01 (dichiarata dal proprietario, REPORTED). Il reflog conferma `branch: Created from HEAD` da `f6b70c6` alle 17:56:42 +0100; l'autore non è nel reflog.
- Stato: IMPLEMENTED ON FEATURE BRANCH / PUSHED / NOT MERGED / NOT PRODUCTION QUALIFIED
- Pubblicazione: `origin/feature/F044-port-specs-models` punta a `eeba7b0` nel ref di tracciamento locale. Il remoto non è stato contattato in questo handoff; lo stato reale del remoto non è verificato.

**File nel commit `eeba7b0` (quattro, tutti aggiunti, nessun file modificato o rimosso):**
- `src/monthasdevmind/specs/__init__.py`, 5 righe, blob `7a7bdabc7df193e4787dae72eaf7c9c6432ba534`. Differenza intenzionale da Lab: docstring di perimetro (modelli e helper Markdown; importazione non ancora presente).
- `src/monthasdevmind/specs/models.py`, 194 righe, blob `d61e957e669f31f3a6578847c480045357943d5d`. Copia byte-identica di Lab (stesso blob).
- `src/monthasdevmind/specs/_markdown.py`, 83 righe, blob `4a70579e3e3bb3522f9e7ddf0fb9a21bbddc0ba8`. Copia byte-identica di Lab (stesso blob).
- `src/monthasdevmind/tests/test_specs_models_markdown.py`, 199 righe, blob `d71fe2c9f166a49ec5f5e6862940211252eaf792`. Nuovo; import solo da `specs` e stdlib/pytest.

**Differenze intenzionali:** `__init__.py` diverso da Lab (per scelta). Tre casi ATX aggiunti nel checkpoint CONV-TEST-FIX-01, su autorizzazione del proprietario, prima del commit `eeba7b0`. L'identità dell'esecutore tecnico non è attestata.

**Evidenze e livello di verifica:**
- Presenza dei quattro file nel commit: VERIFIED (`git diff-tree`).
- Identità byte-per-byte di `models.py` e `_markdown.py` con Lab: VERIFIED (blob ID).
- Isolamento dei test (solo `specs`, stdlib, `pytest`): VERIFIED staticamente.
- Conteggio casi raccoglibili: 36 (VERIFIED staticamente, sul blob).
- Esito dei test: `36 passed in 0.19s` — REPORTED IN THIS HANDOFF (PowerShell fornito dal proprietario, CONV-TEST-RUN-02); non rieseguito.
- Ruff, analisi statica e collection: non eseguiti.

**Sottoinsieme E09 portato: implementato e test isolati riportati come PASS.** Il sottoinsieme non è marcato BLOCKED per la sola incompletezza dell'importer.

**Limiti dell'importer F044 (non portato):**
- Portati solo modelli (`models.py`) e helper Markdown (`_markdown.py`). `importer.py`, `requirements.py`, `change.py`, `validation.py`, `assist.py` non sono portati.
- Conflitto C-1 (FR-5): in Lab l'ID del documento dipende dal solo percorso; la specifica Mind richiede contenuto e percorso. **OPEN.**
- Conflitto C-2 (§2): la specifica indica `RepositoryScanner`; Lab usa una scansione propria. **OPEN.**
- `normalize_statement` è portata invariata; è usata da F045 per gli ID dei requisiti e non è contratto F044.
- `from_json` non valida versione né tipi.

**Gate invariati:** nessun gate F012 o IDX promosso. Alpha Stable NOT DECLARED; N6 NOT NATIVE QUALIFIED; Phase B NOT AUTHORIZED; Windows broker HOLD; Production BLOCKED; G9 BLOCKED; IDX-001..004 OPEN. D1..D4 restano approvati solo come architettura; CONV-D5..D8 e CONV-N1..N3 restano PENDING; G-01..G-09 restano OPEN / ACCEPTED FOR TRACKING.

**Nessuna dichiarazione `SECURITY-IMPACT`:** il codice portato usa solo la libreria standard, senza I/O, processi, rete, ACL o codice nativo (VERIFIED con lettura degli import). Nessuna dichiarazione di prontezza per produzione.

**Proprietario dell'handoff:** Herve Monthe Wansi. Approvazione per merge: NON CONCESSA.

**Prossimo checkpoint di integrazione (richiede approvazione separata per ciascun punto):**
1. Eseguire i test su Mind per verificare indipendentemente `36 passed` (oggi REPORTED).
2. Decidere la baseline canonica di F044 (C-1, C-2).
3. Decidere se integrare il branch in Mind. Il merge non è autorizzato da questo handoff.

### LAB-20261226-001: CONV-B0-C-D2-CI-DOC-01 (CI ospitata DENY-ALL, documentazione)

- **Data UTC:** 2026-12-26T18:16Z. **Checkpoint:** CONV-B0-C-D2-CI-DOC-01.
- **Feature:** CI ospitata: job `hosted-test-safety` (DENY-ALL incondizionato, nessun pytest) e `static-quality` (Ruff check e format isolati con Ruff 0.17.6, controllo statico Sertor).
- **Etichette:** CONTRACT-CHANGE, SECURITY-IMPACT, BLOCKED; DOC-ONLY per questa voce.
- **Baseline Mind:** non verificata in questo batch (riferimento AGENTS §6: `f6b70c6` su `feature/F012-incremental-indexing`). Nessuna modifica a MonthasDevMind.
- **Base Lab -> HEAD Lab:** `c650788` -> `c650788` (branch `ci/deny-all-preparation`, worktree `MonthasDevLab-CI`). Modifiche non committate.
- **File e diff:** `.github/workflows/ci.yml` modificato (47 inserzioni, 22 cancellazioni); `docs/convergence/CI-DENY-ALL-HANDOFF.md` nuovo; questa voce in fondo al registro.
- **Contratti/API:** i nomi dei check cambiano da `Test on ${{ matrix.os }}` (tre istanze) a `hosted-test-safety` e `static-quality`. Trigger, `permissions: contents: read` e `concurrency` invariati. Nessun pytest su runner ospitati.
- **Test/evidenze:**
  - actionlint v1.7.12 windows_amd64 (SHA-256 verificato): VERIFIED, exit 0 su `ci.yml`, con limiti (ShellCheck e Pyflakes non disponibili).
  - Parser YAML completo: UNKNOWN (nessun parser disponibile).
  - Heredoc Sertor: sintassi verificata con `ast.parse`, non eseguito.
  - Nessun test, pytest o esecuzione di workflow (non autorizzati).
  - Protezione di `main`: NOT CONFIGURED, riferito dal proprietario, non verificato.
- **Documenti aggiornati:** `CI-DENY-ALL-HANDOFF.md` e questa voce. N/A motivato per specifiche, `SPECIFICATION-MANIFEST.md`, README, PIANO e ADR: nessun contratto di prodotto modificato.
- **Rischi/blocchi:** DENY visibile ma non bloccante senza check obbligatorio; una PR può modificare `ci.yml`; Sertor statico (declassamento rispetto al controllo runtime); copertura runtime, Windows e macOS assente in CI ospitata; Ruff scaricato da PyPI senza hash (OD-2). Il rollback deve preservare DENY-ALL e non ripristinare mai pytest in modalità default-allow.
- **Dipendenze:** `actions/checkout@v4`, `actions/setup-python@v5`, `astral-sh/setup-uv` (SHA `1db35dd8eee11c5894872e0b383ae6c406cf738d`, uv 0.13.13), Ruff 0.17.6 (`uv.lock` riga 97).
- **Decisione / approvatore:** PENDING. Nessuna approvazione implicita. Commit, push, PR e configurazione del check obbligatorio non autorizzati. D2 resta PENDING e NOT QUALIFIED.

### LAB-20261230-001: CONV-B0-C-D2-CI-WAVE1-A (fixture di test della CI ospitata, handoff e documentazione)

- **Data UTC:** 2026-12-30T14:00Z. **Checkpoint:** CONV-B0-C-D2-CI-WAVE1-A-DOC-01.
- **Feature:** hardening di `conftest.py` per la CI ospitata; spostamento del fixture nativo `_proprietario_windows` (token owner su Windows) in `src/monthasdevmind/tests/support_native_owner.py`, senza autouse, attivabile solo dal gate nativo esplicito.
- **Etichette:** TEST-ONLY, SECURITY-IMPACT, BLOCKED.
- **Baseline Mind:** non verificata in questo batch (riferimento AGENTS §6: `f6b70c6` su `feature/F012-incremental-indexing`). Nessuna modifica a MonthasDevMind.
- **Base Lab -> HEAD Lab:** `c650788` -> `c650788` (branch `ci/deny-all-preparation` a `3c78c17`, worktree `MonthasDevLab-CI`). Modifiche non committate.
- **File e diff:** `src/monthasdevmind/tests/conftest.py` modificato (13 inserzioni, 74 cancellazioni); `src/monthasdevmind/tests/support_native_owner.py` nuovo; `docs/convergence/CI-WAVE1-FIXTURE-A-HANDOFF.md` nuovo; questa voce in fondo al registro.
- **Hash dei blob candidati (non approvati):** conftest `f24e30356eee9bc4173f5824825e5f38b615f9b3`; support `1284b6f88bb5d92821e04c32e9ac151d8a15c679`.
- **Contratti/API:** nessun contratto di prodotto; nessun cambio a CLI, schema o exit code. Cambia il fixture di test caricato dalla CI ospitata.
- **Test/evidenze:** `git diff --check` exit 0; `git diff --stat` 13/74; AST parse OK per i due file Python; corpo del fixture spostato identico a HEAD (AST). Nessun pytest, nessuna collection, nessuna esecuzione Windows. Esecuzione runtime NON VERIFICATA. Importabilità del plugin nativo NON VERIFICATA.
- **Documenti aggiornati:** `CI-WAVE1-FIXTURE-A-HANDOFF.md` e questa voce. N/A motivato per specifiche, `SPECIFICATION-MANIFEST.md`, README, PIANO e ADR: nessun contratto di prodotto modificato. F012 non modificata; i riferimenti storici al fixture Windows F008 (righe 992 e 1054) sono registrati come dipendenza di compatibilità nell'handoff.
- **Rischi/blocchi:** regressione Windows aperta per esecuzioni senza il plugin nativo; importabilità runtime del plugin non verificata; gate nativo non ancora definito; upstream del branch non configurato (deviazione). La CI resta DENY-ALL.
- **Dipendenze:** Batch B (manifest e validator) dipende da questa voce e dalla decisione sull'ancoraggio alla base. Nessuna dipendenza esterna nuova.
- **Decisione / approvatore:** PENDING. Nessuna approvazione implicita. Commit locale, push, PR e configurazione del check obbligatorio non autorizzati. D2 resta PENDING e NOT QUALIFIED.
