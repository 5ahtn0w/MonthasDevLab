# F038 — CLI

> **Epic:** E08 — Developer Experience
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.cli`
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-07

## 1. Obiettivo e risultato atteso

Esporre i principali casi d’uso tramite CLI coerente, scriptabile e sicura.

### Risultato osservabile

- Output umano o `--format json`; exit code stabile per success, validation, not-found, policy-denied, partial, internal.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**. Lo stato reale deve essere confermato ispezionando sorgenti e test; la sola presenza di questo documento non prova l’implementazione.

### In scope

- Baseline `argparse` standard library o dipendenza approvata.
- Comandi minimi: scan, index, search, impact, analyze, recommendations, status, config validate.
- Azioni mutanti separate e conferma/approval workflow.
- `--dry-run` per operazioni mutanti.
- Output JSON su stdout; log su stderr.
- Help ed esempi per ogni subcommand.
- Nessuna inizializzazione pesante su `--help`.

### Fuori scope

- TUI interattiva completa.

### Dipendenze

- [F012 — Incremental Indexing](../E02-knowledge-engine/F012-incremental-indexing.md)
- [F016 — Change Impact Analysis](../E03-code-intelligence/F016-change-impact-analysis.md)
- [F028 — Recommendation Generator](../E06-recommendation-engine/F028-recommendation-generator.md)
- [F036 — Human Approval Workflow](../E07-autonomous-development/F036-human-approval-workflow.md)
- [F042 — Configuration Manager](F042-configuration-manager.md)
- [F043 — Observability & Logs](F043-observability-logs.md)

### Vincoli trasversali

- Python 3.13; gestione dipendenze e comandi tramite `uv`.
- Standard library preferita; ogni nuova dipendenza deve essere motivata, pin/lock aggiornata e verificata.
- Architettura modulare, type hints completi sulle API pubbliche e docstring sui contratti non ovvi.
- Funzionamento locale per default; integrazioni cloud solo opzionali e con opt-in esplicito.
- Nessuna dipendenza runtime, import, file generato o configurazione obbligatoria di Sertor.
- Compatibilità con le API e i test esistenti; modifiche breaking richiedono decisione architetturale separata.
- Determinismo ove possibile: ordinamenti, ID, serializzazioni e tie-break devono essere documentati.
- Nessun commit, push, merge o modifica distruttiva durante l’implementazione senza approvazione umana esplicita.

## 3. Requisiti funzionali

### Input

- Argomenti, opzioni, stdin opzionale e configurazione risolta.

### Comportamenti obbligatori

- Baseline `argparse` standard library o dipendenza approvata.
- Comandi minimi: scan, index, search, impact, analyze, recommendations, status, config validate.
- Azioni mutanti separate e conferma/approval workflow.
- `--dry-run` per operazioni mutanti.
- Output JSON su stdout; log su stderr.
- Help ed esempi per ogni subcommand.
- Nessuna inizializzazione pesante su `--help`.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Modulo e componenti

- Modulo primario: `monthasdevmind.cli`
- Componenti/API previsti: `CLI entry point`, `CommandContext`, `ExitCode`
- Le API pubbliche usano `pathlib.Path`, dataclass/enum e tipi di dominio invece di dizionari non tipizzati quando opportuno.
- I modelli serializzabili espongono una rappresentazione JSON-compatible versionata; i datetime sono UTC ISO-8601.
- Le dipendenze infrastrutturali sono iniettate tramite costruttore o factory per consentire test con fake.

### Contratto di output

- Output umano o `--format json`; exit code stabile per success, validation, not-found, policy-denied, partial, internal.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Eccezioni dominio mappate a exit code e messaggio breve.
- `--debug` mostra traceback redatto; default no.

- Le eccezioni di dominio devono conservare la causa tecnica tramite exception chaining, senza esporre segreti.
- Non usare `except Exception: pass`; ogni soppressione deve essere mirata, motivata e osservabile.
- Timeout, cancellation e indisponibilità devono avere stati distinti quando applicabili.

### Sicurezza e privacy

- Nessun segreto in argv suggerito.
- Conferme non bypassabili in non-interactive senza grant.

- Applicare least privilege, validare i confini del repository e usare default conservativi.
- Non registrare contenuto integrale, prompt, token, chiavi, `.env` o dati potenzialmente sensibili.
- Le operazioni mutanti richiedono policy F023 e, quando previsto, approvazione F036.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [ ] Help e parsing.
- [ ] Ogni exit code.
- [ ] JSON valido senza log mescolati.
- [ ] Dry-run.
- [ ] Policy denied.
- [ ] Command service mocked.
- [ ] Test di regressione delle feature dipendenti direttamente interessate.
- [ ] Test con filesystem/clock/processi/provider sostituiti da fixture o fake: nessun accesso esterno non deterministico.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] CLI è usabile in CI senza prompt inattesi.
- [ ] Output JSON è versionato.
- [ ] pytest e Ruff passano.
- [ ] Le API pubbliche sono tipizzate e documentate; non restano segnaposto incompleti o branch non testati introdotti dalla feature.
- [ ] Non sono introdotti riferimenti runtime a Sertor né file locali/sensibili nel repository.
- [ ] La documentazione della feature e gli eventuali esempi corrispondono al comportamento verificato.

### Definition of Done

- [ ] Implementazione limitata al perimetro approvato.
- [ ] Test nuovi e di regressione verdi.
- [ ] Ruff senza errori sui file modificati.
- [ ] Contratti, errori e scelte progettuali documentati.
- [ ] Nessun file generato, database locale, segreto o traccia di Sertor incluso nel commit.
- [ ] Diff revisionato; risultati dei comandi riportati con exit code.
- [ ] Nessun commit o push eseguito senza approvazione di Hervé.

## 8. Verifiche obbligatorie

Eseguire dalla root del repository:

```powershell
uv run pytest -q
uv run ruff check src tests
uv run ruff format --check src tests
git status --short
git diff --check
```

Se la suite completa non è eseguibile, eseguire almeno i test mirati e dichiarare esplicitamente cosa non è stato verificato. Non scrivere “tutto passa” senza riportare i comandi eseguiti e i relativi exit code.

## 9. Prompt operativo per GitHub Copilot Agent

```text
Implementa la feature F038 — CLI di MonthasDevMind.

CONTESTO
- Epic: E08 — Developer Experience
- Modulo primario: monthasdevmind.cli
- Dipendenze funzionali: F012, F016, F028, F036, F042, F043
- Python 3.13, uv, pytest e Ruff.
- MonthasDevMind deve restare indipendente da Sertor: Sertor può aiutare a cercare
  conoscenza durante lo sviluppo, ma non deve comparire in import, dipendenze,
  configurazioni runtime o file versionati.

PRIMA DI MODIFICARE
1. Ispeziona l’albero reale, pyproject.toml, i moduli e i test esistenti.
2. Verifica lo stato reale della feature; non dedurlo dalla documentazione.
3. Cerca le API delle dipendenze e preserva la compatibilità.
4. Presenta un piano breve con file da creare/modificare e rischi.

REQUISITI SPECIFICI
1. Baseline `argparse` standard library o dipendenza approvata.
2. Comandi minimi: scan, index, search, impact, analyze, recommendations, status, config validate.
3. Azioni mutanti separate e conferma/approval workflow.
4. `--dry-run` per operazioni mutanti.
5. Output JSON su stdout; log su stderr.
6. Help ed esempi per ogni subcommand.
7. Nessuna inizializzazione pesante su `--help`.

TEST MINIMI
- Help e parsing.
- Ogni exit code.
- JSON valido senza log mescolati.
- Dry-run.
- Policy denied.
- Command service mocked.

REGOLE DI IMPLEMENTAZIONE
- Implementa soltanto questa feature e il minimo adeguamento necessario.
- Preferisci la standard library; motiva ogni nuova dipendenza.
- Usa tipi di dominio, errori espliciti, ordinamento deterministico e dependency injection.
- Non usare shell=True, rete o servizi cloud salvo requisito esplicito e testato.
- Non nascondere fallback, dati mancanti o verifiche non eseguite.
- Non modificare il repository principale con azioni distruttive.

VERIFICA
Esegui pytest mirato, suite completa, Ruff check, Ruff format --check,
git diff --check e git status --short. Riporta comando, exit code e sintesi.
Non eseguire commit, push o merge. Fermati e chiedi revisione umana.
```

## 10. Registro di revisione

| Data | Versione | Stato | Note |
|---|---:|---|---|
| 2026-12-07 | 1.0 | Specifica completa | Requisiti, contratti, test, sicurezza e prompt operativo definiti. |

### Esito implementazione

Da compilare dopo l’implementazione con: file modificati, decisioni, test eseguiti, risultati, limiti residui e approvazione umana. Questa sezione non deve essere precompilata con risultati presunti.
