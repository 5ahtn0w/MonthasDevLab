# MonthasDevLab - Handoff CI DENY-ALL v1.0 (checkpoint CONV-B0-C-D2-CI-DOC-01)

Compilato per un solo batch documentale nel worktree isolato CI. Non sostituisce `UNKNOWN` con affermazioni non verificate. Nessun test, nessun pytest, nessuna esecuzione di workflow.

## Identità
- **Handoff ID:** LAB-20261226-001
- **Data UTC:** 2026-12-26T18:16Z
- **Agente / responsabile:** agente GitHub Copilot CLI, sotto autorizzazione del proprietario per la modifica CI e per questo batch documentale. Responsabile della revisione: UNASSIGNED.
- **Feature / Epic / obiettivo:** CI ospitata: sostituzione dei test ospitati con un gate DENY-ALL e controlli statici di qualità. Obiettivo: rendere esplicito che pytest non è eseguito su runner ospitati, senza default-allow.
- **Repository / branch:** MonthasDevLab, branch `ci/deny-all-preparation`, worktree `C:/Users/herve.monthe.wansi/Repos/MonthasDevLab-CI`.
- **Base commit / HEAD finale:** base `c650788`. HEAD del branch invariato a `c650788`: le modifiche sono non committate.
- **Baseline Mind usata (SHA e branch):** non verificata in questo batch. Riferimento di analisi da AGENTS §6: `f6b70c6` su `feature/F012-incremental-indexing`. Nessuna modifica a MonthasDevMind.
- **Tipo:** CONTRACT-CHANGE, SECURITY-IMPACT, BLOCKED (unità di cambiamento); DOC-ONLY (questo handoff e la voce di registro).
- **Origine evidenza:** osservata direttamente per i controlli Git, il contenuto di `ci.yml`, actionlint e il parsing AST dello script; riportata dall'agente per lo stato di protezione del repository; ricostruita retrospettivamente: nessuna.

## Delta verificabile
- **File nuovi:** `docs/convergence/CI-DENY-ALL-HANDOFF.md` (questo file, batch CONV-B0-C-D2-CI-DOC-01).
- **File modificati:** `.github/workflows/ci.yml` (modifica non committata da CONV-B0-C-D2-CI-WORKFLOW-IMPL-01: 47 inserzioni, 22 cancellazioni); `docs/convergence/CHANGE-REGISTER.md` (una sola voce aggiunta in fondo, questo batch).
- **File rimossi:** nessuno.
- **Diff / commit / PR:** nessun commit, nessun push, nessuna PR. Le quattro modifiche F3 presenti in `main` non sono in questo ramo e non vanno copiate.
- **Comportamento prima -> dopo:**
  - Prima: job `test` con matrice ubuntu/windows/macos, `uv sync --locked`, controllo Sertor a runtime (`find_spec('sertor_core')`), `uv run pytest -q` in modalità default-allow, Ruff lint e format.
  - Dopo: job `hosted-test-safety` con uscita 1 incondizionata e nessun pytest; job `static-quality` indipendente con Ruff check e format isolati (`uv tool run --isolated`, Ruff 0.17.6) e controllo statico delle dichiarazioni Sertor.
- **API, CLI, schema, exit code, compatibilità:** i nomi dei check cambiano: `Test on ${{ matrix.os }}` (tre istanze) diventa `hosted-test-safety` e `static-quality`. Trigger (`pull_request`, `push` su `main`, `workflow_dispatch`), `permissions: contents: read` e `concurrency` restano invariati. Nessun exit code di CLI o di prodotto cambia.
- **Dipendenze introdotte o cambiate:**
  - `actions/checkout@v4` con `persist-credentials: false` su entrambi i job;
  - `actions/setup-python@v5` (Python 3.13);
  - `astral-sh/setup-uv` pinnato a SHA `1db35dd8eee11c5894872e0b383ae6c406cf738d` (v10.4.0, uv 0.13.13);
  - Ruff 0.17.6, versione bloccata in `uv.lock` (riga 97), scaricata da PyPI da `uv tool run --isolated` senza verifica di hash;
  - nessuna dipendenza di progetto installata dai job statici.

## Sicurezza e contratti
- **Policy, path, ACL, IPC, processi, rete, segreti, dati:** `persist-credentials: false` riduce l'esposizione del token ai passi successivi. Il job DENY non esegue codice di progetto né installa dipendenze. Il file `ci.yml` del branch è controllato dalla PR su `pull_request`: una PR può modificarlo o rimuovere il job DENY finché la protezione del ramo non è verificata.
- **Impatto F012/F038 e gate Alpha/Production:** nessuno su F012/F038 e su MonthasDevMind. Alpha Stable Limited, N6, Phase B, broker Windows e produzione restano bloccati e invariati.
- **Autorizzazioni richieste e ottenute (per singola azione):**
  - modifica di `ci.yml` nel worktree CI: ottenuta (CONV-B0-C-D2-CI-WORKFLOW-IMPL-01);
  - creazione del branch e del worktree: ottenute;
  - download e uso di actionlint v1.7.12 per la validazione: ottenuti (CONV-B0-C-D2-CI-ACTIONLINT-VALIDATE-01);
  - documentazione in questo batch: ottenuta;
  - commit, push, PR, configurazione di check obbligatori, esecuzione di test o workflow: NON ottenute.
- **Failure modes, fail-closed, rollback e recupero:**
  - il job DENY esce sempre con 1 e non dipende da file o variabili;
  - rollback: ripristinare sempre lo stato DENY-ALL. Non ripristinare mai `pytest -q` in modalità default-allow sui runner ospitati;
  - uno stadio successivo di allowlist deve essere approvato per singolo passo e registrato; un run verde non autorizza il passo successivo.
- **Problemi aperti / severità / riproduzione:**
  - `BLOCKED` — protezione di `main` non verificata: il job DENY è rosso ma non blocca il merge finché `hosted-test-safety` non è obbligatorio. Lo stato NOT CONFIGURED è riferito dal proprietario tramite screenshot, non verificato dall'agente. Riproduzione: impostazioni del repository, da verificare dal proprietario.
  - `RISK` — una PR può modificare `ci.yml` e rimuovere il job DENY. Mitigazione: check obbligatorio con origine GitHub Actions e restrizioni, da configurare fuori dal repository.
  - `RISK` — il controllo Sertor è statico: verifica le dichiarazioni in `pyproject.toml` e `uv.lock`, non l'ambiente installato. Declassamento rispetto al controllo runtime precedente, da accettare esplicitamente.
  - `RISK` — copertura persa su runner ospitati: test runtime, Windows e macOS non sono più eseguiti in CI. Il comportamento nativo non è coperto finché non esiste uno stadio di allowlist o un gate nativo separato.
  - `RISK` — Ruff è scaricato da PyPI senza hash. Decisione owner OD-2 aperta.
  - `UNKNOWN` — sintassi YAML completa di `ci.yml` non verificata da parser: nessun parser disponibile e nessuna installazione autorizzata.

## Evidenze
| Check | Stato (IMPLEMENTED / TESTED / VERIFIED / INFERRED / UNKNOWN) | Comando o metodo | Ambiente e data | Exit code / risultato | Log o riferimento |
| --- | --- | --- | --- | --- | --- |
| Static review del diff `ci.yml` | VERIFIED | Lettura del file e controlli regex: triggers, permessi, `exit 1`, assenza di `if:`, `needs:`, `continue-on-error`, `uv sync`, `uv run`, matrice | Worktree CI, 2026-12-26 | Tutti i requisiti del batch soddisfatti | Report CONV-B0-C-D2-CI-WORKFLOW-REVIEW-01 |
| actionlint v1.7.12 su `ci.yml` | VERIFIED, con limiti | `actionlint.exe` (windows_amd64, SHA-256 verificato contro checksum file e digest di release), un solo argomento | Worktree CI, 2026-12-26 | Exit 0, stdout e stderr vuoti | Report CONV-B0-C-D2-CI-ACTIONLINT-VALIDATE-01 |
| ShellCheck e Pyflakes sugli script `run:` | UNKNOWN | Non disponibili nel PATH: non eseguiti | Worktree CI | Non applicabile | — |
| Parser YAML completo di `ci.yml` | UNKNOWN | Nessun parser disponibile (PyYAML, ruamel, Node yaml, Ruby): non installato | Worktree CI | Non eseguito | Report CONV-B0-C-D2-CI-YAML-VALIDATE-01 |
| Heredoc Python Sertor | VERIFIED (sintassi) | `ast.parse` su testo estratto dal blocco `run:` | Worktree CI | Parsing riuscito; non eseguito | Report CONV-B0-C-D2-CI-WORKFLOW-REVIEW-01 |
| `git diff --check` | VERIFIED | `git diff --check` nel worktree CI | Worktree CI | Exit 0 | Questo batch |
| Test unitari, integrazione, sicurezza, regressione | UNKNOWN | Non eseguiti: nessun test autorizzato | — | Non applicabile | — |
| Esecuzione del workflow su GitHub | UNKNOWN | Non eseguita: nessuna autorizzazione | — | Non applicabile | — |
| Protezione di `main` (check obbligatorio, ruleset, bypass) | UNKNOWN | Riferito dal proprietario (screenshot): NOT CONFIGURED. Non verificato dall'agente (API autenticata non disponibile) | Impostazioni GitHub, non accessibili | Non verificato | Report CONV-B0-C-D2-CI-PROTECTION-01 |

- **Skip, xfail, test non eseguiti e motivi:** nessun test eseguito. La suite pytest non è stata raccolta né eseguita. Motivo: non autorizzato.
- **Copertura misurata (non stimata):** non misurata. Nessuna esecuzione di test.
- **Limiti della verifica:** actionlint non esegue il workflow e non prova il comportamento su GitHub. Il controllo Sertor è statico. Lo stato di protezione è riferito e non verificato.

## Documentazione sincronizzata
- [ ] Specifiche della feature aggiornate: N/A motivato. La modifica è CI del Lab e non cambia un contratto di prodotto.
- [ ] `SPECIFICATION-MANIFEST.md` aggiornato: N/A motivato. Nessuna specifica di prodotto modificata.
- [ ] README / comandi utente aggiornati: N/A motivato. Nessun comando utente cambia.
- [ ] PIANO / roadmap aggiornati: N/A motivato. Nessuno stato di avanzamento di feature cambia.
- [ ] ADR / contratti sicurezza aggiornati: N/A motivato. Nessuna decisione architetturale nuova; le decisioni owner restano nel registro.
- [x] Traceability / evidenze / changelog aggiornati: voce `LAB-20261226-001` in `CHANGE-REGISTER.md` e questo handoff.

## Proposta per MonthasDevMind
- **Decisione proposta:** DEFER. La CI del Lab non ha un equivalente diretto in MonthasDevMind in questo batch.
- **Motivazione e valore:** il gate DENY-ALL migliora la sicurezza della CI ospitata del Lab. Non c'è evidenza che Mind richieda lo stesso cambiamento.
- **Prerequisiti e ordine di integrazione:** protezione di `main` verificata dal proprietario; allowlist approvata per stadi successivi; decisione owner su OD-1, OD-2, OD-3.
- **Test e gate richiesti prima dell'adozione:** verifica del check obbligatorio; validazione sintattica YAML con parser autorizzato; revisione proprietario del diff; nessun test eseguito finché non autorizzato.
- **Rischi residui:** vedi sezione Sicurezza. Copertura nativa assente in CI ospitata.
- **Approvazione del proprietario:** NON ANCORA CONCESSA per commit, push, PR, merge o configurazione del check obbligatorio.
- **Azioni non autorizzate:** merge, push, commit, PR, test, pytest, esecuzione del workflow, modifiche alle impostazioni GitHub, qualsiasi modifica a MonthasDevMind.

## Stato dei gate
- F012 Alpha Stable Limited: invariato. Phase B, N6 e Production: BLOCKED. D2 Final Native Operations Contract Review: PENDING, NOT QUALIFIED.
