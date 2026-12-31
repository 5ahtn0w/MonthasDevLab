# MonthasDevLab - Handoff CI-WAVE1-FIXTURE-A v1.0

Compilato dal template `HANDOFF-TEMPLATE.md`. Una scheda per batch. Dove un dato non è verificato resta `UNKNOWN` o `NOT VERIFIED`.

## Identità
- **Handoff ID:** LAB-20261230-001
- **Data UTC:** 2026-12-30T14:00Z
- **Agente / responsabile:** agente Copilot CLI, sotto revisione del proprietario
- **Feature / Epic / obiettivo:** CI ospitata, fixture di test: hardening di `conftest.py` e spostamento del fixture nativo del proprietario del token Windows in un modulo plugin esplicito (Batch A di CONV-B0-C-D2-CI-WAVE1)
- **Repository / branch:** MonthasDevLab-CI, `ci/deny-all-preparation`
- **Base commit / HEAD finale:** `3c78c17` / `3c78c17` (modifiche non committate)
- **Baseline Mind usata (SHA e branch):** non verificata in questo batch (riferimento AGENTS §6: `f6b70c6` su `feature/F012-incremental-indexing`). Nessuna operazione su MonthasDevMind.
- **Tipo:** TEST-ONLY, SECURITY-IMPACT, BLOCKED
- **Origine evidenza:** osservata direttamente (verifiche statiche); riportata dall'agente per l'esecuzione runtime, che non è avvenuta.

## Delta verificabile
- **File nuovi:**
  - `src/monthasdevmind/tests/support_native_owner.py` (blob candidato `1284b6f88bb5d92821e04c32e9ac151d8a15c679`)
  - `docs/convergence/CI-WAVE1-FIXTURE-A-HANDOFF.md` (questo file)
- **File modificati:**
  - `src/monthasdevmind/tests/conftest.py` (blob candidato `f24e30356eee9bc4173f5824825e5f38b615f9b3`; 13 inserzioni, 74 cancellazioni)
  - `docs/convergence/CHANGE-REGISTER.md` (solo aggiunta in fondo, voce LAB-20261230-001)
- **File rimossi:** nessuno.
- **Ambito di codice esatto:** due file (`conftest.py` e `support_native_owner.py`). Nessun altro file di codice è toccato.
- **Diff / commit / PR:** nessun commit, nessuna PR, nessun push. Commit locale da autorizzare separatamente.
- **Comportamento prima -> dopo:**
  - Prima: il conftest caricato da ogni sessione contiene il fixture di sessione autouse `_proprietario_windows`, che su Windows modifica il TokenOwner del processo.
  - Dopo: il conftest non contiene codice nativo. `_proprietario_windows` è in `support_native_owner.py`, con scope di sessione e senza autouse. Il fixture di gate `_proprietario_windows_gate` (autouse, sessione) esiste solo quando il modulo è caricato in modo esplicito.
  - `_restore_monthasdevmind_logger` e `_umask_di_prova` usano `try/finally`. Il percorso normale resta invariato.
- **API, CLI, schema, exit code, compatibilità:** nessun contratto di prodotto modificato. Cambia solo il fixture di test. Compatibilità Windows: vedere sezione Rischi.
- **Dipendenze introdotte o cambiate:** nessuna dipendenza esterna nuova.

## Sicurezza e contratti
- **Policy, path, ACL, IPC, processi, rete, segreti, dati:** il fixture spostato modifica il TokenOwner del processo di test su Windows (operazione nativa, classificata R10 dal D2). Nessun segreto, token o contenuto sensibile è incluso in questo handoff.
- **Impatto F012/F038 e gate Alpha/Production:** nessuno sul codice di prodotto. F012 non è modificata. Alpha Stable Limited, N6, Phase B e produzione restano bloccati.
- **Autorizzazioni richieste e ottenute (per singola azione):**
  - Modifica di codice di test: autorizzata dal proprietario (Batch A).
  - Scrittura dei due documenti: autorizzata dal proprietario (CONV-B0-C-D2-CI-WAVE1-A-DOC-01).
  - Commit locale: non ancora autorizzato.
  - Push, PR, configurazione del check obbligatorio, esecuzione di test o pytest: non autorizzati.
- **Failure modes, fail-closed, rollback e recupero:**
  - Rollback: ripristinare `conftest.py` dal commit `3c78c17` ed eliminare `support_native_owner.py`. Il rollback non riattiva pytest nella CI ospitata.
  - Un'eccezione nel cleanup del logger ora si propaga invece di essere ignorata, e pytest la riporta come errore di teardown.
- **Problemi aperti / severità / riproduzione:**
- `OPEN`: regressione Windows per esecuzioni senza il plugin nativo (severità alta, non verificata).
  - Regressione Windows per esecuzioni senza il plugin nativo (severità alta, non verificata).
  - Importabilità runtime di `monthasdevmind.tests.support_native_owner` come plugin `-p` (non verificata).
  - Il gate nativo non è ancora definito.
  - Upstream del branch `ci/deny-all-preparation` non configurato (deviazione).

## Evidenze
| Check | Stato | Comando o metodo | Ambiente e data | Exit code / risultato | Log o riferimento |
| --- | --- | --- | --- | --- | --- |
| Static review | VERIFIED (statico) | `git -C <CI> diff --check`, `git diff --stat`, `git status --short` | Locale, 2026-12-30 | 0; 13/74; due file attesi | Revisione Batch A |
| AST parse | VERIFIED (statico) | parsing `ast` dei due file Python e del conftest HEAD | Locale, 2026-12-30 | OK per tutti | Revisione Batch A |
| Corpo fixture spostato | VERIFIED (statico) | confronto AST di `_proprietario_windows` con HEAD | Locale, 2026-12-30 | corpo identico | Revisione Batch A |
| Hash dei blob candidati | VERIFIED | `git hash-object` | Locale, 2026-12-30 | corrispondono ai valori attesi | Revisione Batch A |
| Unit tests | UNKNOWN | non eseguiti (non autorizzati) | - | - | - |
| Integration tests | UNKNOWN | non eseguiti (non autorizzati) | - | - | - |
| Security tests | UNKNOWN | non eseguiti (non autorizzati) | - | - | - |
| Regression tests | UNKNOWN | non eseguiti; regressione Windows non verificata | - | - | - |
| Importabilità del plugin nativo | UNKNOWN (non verificabile senza esecuzione) | - | - | - | - |

- **Skip, xfail, test non eseguiti e motivi:** nessun test eseguito. Nessuna esecuzione Windows.
- **Copertura misurata (non stimata):** non misurata.
- **Limiti della verifica:** tutte le verifiche sono statiche. La qualificazione runtime è assente. Lo stato è "rivisto staticamente, non qualificato a runtime".

## Documentazione sincronizzata
- [x] Specifiche della feature aggiornate o N/A motivato: N/A. Nessun contratto di prodotto modificato; il cambio riguarda il fixture di test.
- [x] `SPECIFICATION-MANIFEST.md` aggiornato o N/A motivato: N/A, stesso motivo.
- [x] README / comandi utente aggiornati o N/A motivato: N/A. Nessun comando utente cambia.
- [x] PIANO / roadmap aggiornati o N/A motivato: N/A. Nessun cambio di roadmap.
- [x] ADR / contratti sicurezza aggiornati o N/A motivato: N/A. Nessun ADR nuovo; il rischio di sicurezza è registrato in questo handoff.
- [x] Traceability / evidenze / changelog aggiornati o N/A motivato: changelog e registro aggiornati con la voce LAB-20261230-001. Evidenze in questo handoff.

**Dipendenze di compatibilità F012 (documento non modificato):** `docs/specifications/E02-knowledge-engine/F012-incremental-indexing.md`, riga 992 e riga 1054, descrivono "il fixture F008 Windows" che allinea il proprietario predefinito del processo al SID utente prima di creare i file. Il riferimento resta valido come descrizione storica del comportamento. Il fixture non è più caricato dalla CI ospitata: vive in `support_native_owner.py` e si attiva solo nel gate nativo esplicito. F012 non è stata modificata in questo batch e il riferimento va letto con questa nota.

## Proposta per MonthasDevMind
- **Decisione proposta:** ADAPT (adozione solo per la CI ospitata; il gate nativo è rinviato).
- **Motivazione e valore:** separa il codice nativo dal conftest caricato dalla CI, e rende esplicito il caricamento del fixture Windows.
- **Prerequisiti e ordine di integrazione:** revisione del proprietario; decisione sull'ancoraggio del validator alla base (Batch B); definizione del gate nativo.
- **Test e gate richiesti prima dell'adozione:** esecuzione Linux nel batch E autorizzato; esecuzione Windows nel gate nativo, separata; verifica runtime dell'importabilità del plugin.
- **Rischi residui:** regressione Windows per esecuzioni senza il plugin; importabilità runtime non verificata; gate nativo non ancora definito.
- **Approvazione del proprietario:** NON ANCORA CONCESSA.
- **Azioni non autorizzate:** commit, push, merge, PR, test, pytest, esecuzioni Windows, modifiche a MonthasDevMind, configurazione del check obbligatorio o del ruleset.

## Output minimo (AGENTS §8)
- **ID:** LAB-20261230-001
- **Feature:** CI ospitata, fixture di test (Batch A)
- **Etichette:** TEST-ONLY, SECURITY-IMPACT, BLOCKED
- **Base/HEAD:** `c650788` (Lab main) / `3c78c17` (CI branch), modifiche non committate
- **File aggiunti/modificati:** vedere sezione Delta verificabile
- **Contratti:** nessuno di prodotto; fixture di test
- **Dipendenze:** Batch B dipende da questa voce
- **Test/evidenze:** statiche; nessun test o pytest
- **Documenti aggiornati:** questo handoff e la voce del registro
- **Rischi e blocchi:** vedere sezione Sicurezza e contratti
- **Proposta di adozione:** ADAPT
- **Autorizzazioni mancanti:** commit locale, decisione sull'ancoraggio, approvazione del gate nativo

**Hosted CI resta DENY-ALL. D2 resta PENDING e NOT QUALIFIED.**
