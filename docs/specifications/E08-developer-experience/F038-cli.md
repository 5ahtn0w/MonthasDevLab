# F038 — CLI

> **Epic:** E08 — Developer Experience
> **Stato:** Alpha 0.1 implementato per il sottoinsieme `scan`, `changes`, `chunk` (verificato, §12). Il perimetro completo di F038 è **DEFERRED**. Alpha CLI sperimentale `index` (F012, §15): implementato nel codice, solo Windows NTFS, dry-run, non autoritativo; fuori dal perimetro Alpha 0.1 e non di produzione.
> **Modulo primario:** `monthasdevmind.cli`
> **Versione specifica:** 1.12 — allineamento di §15.9 alla decisione D1 di F012 v1.50 (avvertenza esplicita non autoritativa nel testo; etichetta JSON invariata)
> **Ultimo aggiornamento:** 2026-12-19

## 1. Obiettivo e risultato atteso

Esporre i principali casi d’uso tramite CLI coerente, scriptabile e sicura.

### Risultato osservabile

- Output umano o `--format json`; exit code stabile per success, validation, not-found, policy-denied, partial, internal.

## 2. Stato, perimetro e dipendenze

### Stato

**Alpha 0.1 implementato** per `scan`, `changes` e `chunk`: stato e prove in §12. Il resto del perimetro (`index`, `search`, `impact`, `analyze`, `recommendations`, `status`, `config validate`, azioni mutanti) è **DEFERRED**. `index` resta fuori dal perimetro Alpha 0.1; l'Alpha CLI sperimentale `index` di F012 (§15) è implementata nel codice, solo Windows NTFS, dry-run e non autoritativa, senza produzione.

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

**Fallback mirato documentato (2B-ALPHA-D8).** Quando la suite Windows completa non può essere eseguita in sicurezza sull'host (rischi di giunzioni, mutazione di token, impersonation, processi figli, duplicazione di handle nativi, come da R10 di F012), si applica il fallback di questa sezione con test mirati. Per l'Alpha CLI F012 la registrazione è in `docs/evidence/F012-2B-ALPHA-EVIDENCE-01.md` (E1 e E2) e `docs/evidence/F012-2B-ALPHA-EVIDENCE-02.md` (E3): 26 node ID pytest distinti da 5 esecuzioni riportate dall'utente (USER-PROVIDED WINDOWS HOST EVIDENCE, non verificate indipendentemente); Ruff `check` e `format --check` su `src`, incluso `src/monthasdevmind/tests`, riportati PASSED (USER-PROVIDED STATIC CHECK EVIDENCE). Il risultato mirato non equivale a un passaggio della suite completa. CI sul branch (B4) non è completata: NOT EXECUTED.

**Aggiornamento documentale E4/E6 (2B-ALPHA-E6-R17, v1.10).** Il riferimento storico di 26 node ID pytest da 5 esecuzioni resta valido per Evidence-01 ed Evidence-02 (E1, E2, E3). E4, registrata in `docs/evidence/F012-2B-ALPHA-EVIDENCE-03.md`, aggiunge 1 nodo e 1 invocazione documentati: totale attraverso E4 = 27 nodi distinti da 6 invocazioni, riportate dall'utente (USER-PROVIDED WINDOWS HOST EVIDENCE). E6-R7 ed E6-R10 (`docs/evidence/F012-2B-ALPHA-EVIDENCE-04.md`) aggiungono 2 singoli passaggi nativi osservati (1 passed ciascuno, exit 0; OBSERVED da log di sessione mutabile). Il totale risultante di 29 nodi / 8 invocazioni è PROVVISORIO. Non è un passaggio di suite completa e non costituisce qualificazione CI o nativa.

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

## 11. Sottoinsieme Alpha 0.1 — decisioni D-CLI-1…10 (design, Fase A1.1)

**Stato:** direzione APPROVATA da Hervé (2026-12-10); decisioni Q1–Q11 risolte in A1.2 (§11.13). **IMPLEMENTATO in Alpha 0.1** (fasi A2–A5). Lo stato verificato è in §12; le sezioni §11.1–§11.13 restano la cronologia delle decisioni. Restano DEFERRED: `index`, `search`, `impact`, `analyze`, `recommendations`, `status`, `config validate` e ogni azione mutante.

### 11.1 Perimetro

- Comandi: `scan`, `changes`, `chunk`.
- Opzione comune: `--json`. Nessun `--format` in Alpha (vedi Q1).
- Nessun file di configurazione obbligatorio in V1 (D-CLI-2).

### 11.2 Entry point e packaging (D-CLI-1)

- `pyproject.toml`: `[project.scripts] monthasdevmind = "monthasdevmind.cli:main"`. Il comando `uv run monthasdevmind` resta valido.
- `cli.py`: `main(argv: Sequence[str] | None = None) -> int`. `__main__.py`: `raise SystemExit(main())`.
- Parsing con `argparse` (libreria standard). Nessuna dipendenza runtime.
- Q8: il `main()` segnaposto di `monthasdevmind/__init__.py` viene sostituito dalla CLI; `monthasdevmind.main` non è più un'API pubblica.
- `--help` e `--version` non creano directory, non aprono database e non leggono file.

### 11.3 Contratti dei comandi

```
monthasdevmind scan [REPOSITORY] [--json] [--show-denied]
monthasdevmind changes [REPOSITORY] [--state-dir DIR] [--json] [--show-denied]
monthasdevmind chunk FILE [--repository ROOT] [--json]
```

- `REPOSITORY` e `ROOT` default: directory corrente (D-CLI-6). Non si richiede `.git`.
- `FILE`: relativo a `ROOT` oppure assoluto sotto `ROOT`.
- `--state-dir` è accettato solo da `changes`; altrove è errore d'uso.
- `--show-denied` mostra solo percorsi relativi POSIX dei negati; di default compaiono solo i conteggi per `reason_code` (Q3). Nessun percorso assoluto è mai stampato.

### 11.4 Validazione degli argomenti

- `REPOSITORY`/`ROOT`: `resolve(strict=True)` deve riuscire ed essere una directory; altrimenti errore d'uso (exit 2).
- `FILE` fuori dalla radice o non normalizzabile: errore d'uso (exit 2, `ValueError` di `chunk_file`). Un file negato da F004 segue l'exit 3.
- `--state-dir` deve essere risolvibile; il database risultante non può stare dentro il repository (verificato da F005, vedi 11.8).
- Nessuna opzione per disattivare esclusioni, limiti di dimensione, controlli su binari o symlink (D-CLI-10).
- `chunk_size` e `overlap` non sono esposti in Alpha: valgono i default 1000/150 (Q4).

### 11.5 Codici di uscita (D-CLI-3, D-CLI-8)

| Codice | Categoria | Quando |
|---|---|---|
| 0 | `ok` | Esecuzione riuscita e completa, anche con modifiche rilevate (D-CLI-3). |
| 1 | `internal` | Eccezione non prevista: messaggio generico, nessun traceback. |
| 2 | `usage` | Argomenti non validi, `REPOSITORY`/`ROOT` non valido, `FILE` fuori radice. Coincide con l'uscita di `argparse`. |
| 3 | `policy_denied` | `AccessDeniedError` di F004 durante `chunk`. |
| 4 | `configuration` | `ConfigurationError` di F004/F005 (policy, archivio dentro il repository, identità non valida). |
| 5 | `change_detection` | Famiglia `ChangeDetectionError` di F005: `IncompleteSnapshotError`, `PolicyFingerprintMismatchError`, `BaselineConflictError`, `RepositoryIdentityMismatchError`, `StateStoreError` e sottoclassi. |
| 6 | `chunking` | `ChunkingError`, `ChunkingLimitError`, `ChunkSourceError`. |
| 7 | `partial` | `scan` con `scan_errors` maggiore di zero (vedi 11.15): output con `complete: false`, mai exit 0. Le sole negazioni di policy non producono exit 7. |

Il mapping va applicato dalla classe più specifica alla più generica. Ogni eccezione non elencata è `internal` (1).

### 11.6 Definizioni verificate (D-CLI-7)

Verificate su `RepositoryScanner` (`scanner.py`, metodi `scan`, `scan_with_metadata`, `denials`):

| Metrica | Definizione per Alpha | Stato |
|---|---|---|
| `eligible` | Numero di voci restituite da `scan_with_metadata()`. | Misurata. |
| `policy_denied` | Numero di voci di `denials` con categoria `policy` (vedi 11.15). File e directory sono contati insieme: il tipo non è distinto in V1. | Misurata. |
| `scan_errors` | Numero di voci di `denials` con categoria `scan_error` (vedi 11.15): I/O, permessi, race o metadati non validabili. | Misurata. |
| `denied_by_reason` | Conteggio per `reason_code` di tutte le voci di `denials`, di entrambe le categorie. | Misurata. |
| `complete` | `true` se e solo se `scan_errors` è zero. Le negazioni di policy non rendono la scansione incompleta. | Derivata. |
| Candidati, scoperti, esclusi dallo scanner | Non riportati. L'API non espone i file scartati in silenzio (directory in `EXCLUDED_DIRS`, estensioni non supportate). Non vengono stimati né dedotti (Q2). | Non riportati. |

Il conteggio `policy_denied` non è un numero di file: non va presentato come tale. I file scartati in silenzio non compaiono in nessun conteggio.

### 11.7 Schemi JSON (D-CLI-5)

Regole comuni: UTF-8, `ensure_ascii=true`, `sort_keys=true`, `schema_version: 1`, liste ordinate per percorso relativo POSIX (ordine dei code point). Nessun percorso assoluto, nessun contenuto di file.

Successo, `scan`:

```json
{
  "command": "scan",
  "complete": true,
  "counts": {"eligible": 0, "policy_denied": 0, "scan_errors": 0},
  "denied_by_reason": {},
  "denials": [],
  "eligible": [],
  "not_reported": ["candidates", "discovered", "excluded_by_scanner"],
  "repository": "<nome base>",
  "schema_version": 1
}
```

`denials` contiene voci `{"category": "policy" | "scan_error", "path": <relativo> o null, "reason_code": <codice>}` solo con `--show-denied`; altrimenti è `[]`. `denied_by_reason` è una mappa con chiavi ordinate.

Successo, `changes`:

```json
{
  "added": [],
  "baseline": "created",
  "command": "changes",
  "deleted": [],
  "has_changes": false,
  "modified": [],
  "previous_snapshot_id": null,
  "repository": "<nome base>",
  "schema_version": 1,
  "snapshot_id": "s1:<hex>",
  "unchanged_count": 0
}
```

`baseline` vale `created` al primo avvio (`previous_snapshot_id` null) e `updated` negli avvii successivi. Al primo avvio `added`, `modified` e `deleted` sono vuote e `unchanged_count` è 0 (Q6). Le liste sono percorsi relativi.

Successo, `chunk`:

```json
{
  "chunk_count": 1,
  "chunks": [
    {"chunk_id": "c1:<hex>", "content_hash": "<sha256>", "end_offset": 1000,
     "length": 1000, "ordinal": 0, "start_offset": 0}
  ],
  "command": "chunk",
  "schema_version": 1,
  "source_file": "docs/a.md"
}
```

Errore con `--json`: su stdout, con `exit` diverso da zero:

```json
{"command": "chunk", "error": {"category": "policy_denied", "kind": "access_denied", "reason_code": "sensitive_file"},
 "schema_version": 1}
```

`reason_code` è `null` se la categoria non ne ha uno. Senza `--json` gli errori vanno su stderr in forma `Errore: <categoria>` (più `reason_code` se presente).

Output umano: stesse informazioni in forma testuale. Il chunk non stampa il contenuto in nessuna modalità (D-CLI-4).

### 11.8 Directory di stato e database (D-CLI-2, D-CLI-9)

- Default per sistema operativo, risolto solo con variabili d'ambiente standard (nessuna dipendenza):
  - Windows: `%LOCALAPPDATA%\MonthasDevMind\state`.
  - macOS: `~/Library/Application Support/MonthasDevMind/state`.
  - Altri sistemi: `$XDG_STATE_HOME/monthasdevmind`, oppure `~/.local/state/monthasdevmind` se la variabile manca.
- Override: solo `--state-dir DIR`. Nessuna variabile d'ambiente in V1.
- Nome del database: `<hex>.sqlite3`, dove `<hex>` sono i 64 caratteri dopo `v1:` di `compute_repository_identity()`. SHA-256 completo, nessun troncamento: il rischio di collisione è quello crittografico di SHA-256.
- Un database per repository. Il nome non contiene percorsi.
- Creazione: solo da `changes`, con creazione della directory di stato se manca. `scan`, `chunk` e `--help` non creano nulla.
- Q9: nessun allentamento dei controlli di F005. Su POSIX la directory di stato è creata con modalità `0700` e il database non viene mai creato con permessi più ampi di quelli scelti da F005 (verifica in A3; NOT VERIFIED su Linux e macOS). Su Windows la protezione dipende dall'ACL del profilo utente; V1 non applica una ACL esplicita (NOT VERIFIED).
- Protezione da sovrascritture: la CLI non invoca `replace_baseline` e non cancella né sostituisce un database esistente. Identità non coerente → `RepositoryIdentityMismatchError` (exit 5). Fingerprint della policy diverso → `PolicyFingerprintMismatchError` (exit 5), senza migrazione automatica.
- Database dentro il repository, o symlink/hard link al database: rifiutati dai controlli esistenti di F005. Il codice di uscita segue la classe dell'errore (4 per `ConfigurationError`, 5 per la famiglia `ChangeDetectionError`).
- Q10: repository spostato → nuova identità → nuovo database e nuovo baseline. Il vecchio database resta intatto: la CLI non lo migra, non lo cancella e non lo collega al nuovo percorso.
- Il percorso del database non viene mai stampato.

### 11.9 Sicurezza e privacy

- Policy: `FileAccessPolicy(PolicyConfig(root=root))` con i default F004. Nessun flag per indebolirla (D-CLI-10).
- Output: solo percorsi relativi POSIX. I percorsi assoluti presenti in `RepositoryScanner.denials` non vengono mai stampati: la CLI li converte in relativi o li omette.
- Errori: solo categoria e `reason_code`. Messaggi originali di `OSError`, SQLite o `UnicodeDecodeError` non vengono mai stampati.
- Traceback: soppressi in ogni modalità. Nessuna modalità debug in Alpha (Q7).
- Contenuti: `chunk` non stampa il contenuto e non lo registra in nessun log.
- Nomi di file negati: nascosti di default (`--show-denied`), perché possono rivelare l'esistenza di file sensibili.
- Scrittura: la CLI non scrive mai nel repository. Scrive solo nella directory di stato.
- Nessuna rete, nessun processo esterno, nessun servizio cloud.
- Console Windows: l'output umano usa `errors="backslashreplace"` per i nomi Unicode non stampabili; il JSON usa `ensure_ascii=true`. Comportamento NOT VERIFIED sulla console reale (Q9).

### 11.10 Test richiesti (A2–A5)

- Parsing: sottocomandi, default della directory corrente, `--state-dir` rifiutato su `scan` e `chunk`, `--help` e `--version` senza effetti collaterali.
- Validazione: `REPOSITORY` inesistente o non directory, `FILE` fuori radice, traversal, file assente. Tutti con exit 2 o categoria appropriata.
- Codici di uscita: una verifica per ogni riga della tabella 11.5, con verifica dell'ordine di mapping (`IncompleteSnapshotError` → 5, non 1).
- JSON: chiavi esatte, `schema_version=1`, ordinamento deterministico, `ensure_ascii`, errore con `--json` su stdout e exit diverso da zero.
- Privacy: nessun percorso assoluto, nessun contenuto sentinella e nessun traceback in stdout o stderr per tutti i comandi, anche in caso di errore.
- Archivio: default per sistema operativo (con variabili d'ambiente simulate), override, database fuori dal repository, creazione solo in `changes`, nessuna sovrascrittura, bootstrap al primo avvio, rilevamento di added/modified/deleted al secondo avvio, identità diversa → exit 5, fingerprint diverso → exit 5 senza sostituzione.
- Sicurezza: `.env` negato, symlink esterno negato in `scan` e `chunk`, binario negato, nessuna lettura di file negato (spia su `ContentReader`).
- Cross-platform: separatori, nomi Unicode, skip con motivo esplicito per symlink e junction. Windows: eseguito in locale. Linux e macOS: NOT EXECUTED fino alla CI.
- Non regressione: suite F001–F006 invariata (868 passed, 7 skipped in Windows).
- Q2: l'output di `scan` non contiene chiavi `candidates`, `discovered` né `excluded_by_scanner` tra i conteggi; file scartati in silenzio non compaiono da nessuna parte.
- Q3: nessun percorso assoluto in testo o JSON, anche con errori di walk fuori dalla radice (monkeypatch di `os.walk`); `--show-denied` mostra solo percorsi relativi.
- Q5: una negazione `permission_denied` o `io_error` produce `complete: false` ed exit 7; nessun esito `complete: true` con voci di questo tipo; `changes` con `IncompleteSnapshotError` esce con 5 e `kind: incomplete_snapshot`.
- Q6: primo `changes`: `baseline: created`, liste vuote, `unchanged_count: 0`; dopo la creazione di un file, il secondo `changes` lo elenca in `added`.
- Q8: `monthasdevmind.main` non esiste più; lo script `monthasdevmind` dichiarato in `pyproject.toml` punta a `monthasdevmind.cli:main`.
- Q9: database e directory creati senza permessi più ampi (POSIX); nessuna chiamata a `replace_baseline`; nessun `chmod` che allenti i permessi.
- Q10: repository copiato in un nuovo percorso → identità diversa, nuovo database, vecchio database invariato (hash del file).
- Q11: `BaselineConflictError` simulato → exit 5 con `kind: baseline_conflict`; `commit_baseline` invocato una sola volta (nessun retry).
- Q7: nessun traceback né testo "Traceback" in stdout o stderr, nemmeno con eccezione interna simulata (exit 1).

### 11.11 Domande aperte (superate: risolte in §11.13)

Le domande Q1–Q11 sono risolte in §11.13. Il testo che segue è conservato come cronologia della revisione A1.1.

- **Q1.** `--json` (approvato in D-CLI-5) contro `--format json` previsto da F038 §1 e §2. Alpha usa `--json`; F038 va allineata in una revisione successiva.
- **Q2.** Per misurare `discovered` ed `excluded_by_scanner` serve un contatore aggiuntivo in F001, e per distinguere file e directory serve un campo `kind` nelle negazioni. È una modifica additiva di un'API pubblica: richiede approvazione esplicita.
- **Q3.** Percorsi negati nascosti di default, mostrati con `--show-denied`. Confermare.
- **Q4.** Non esporre `--chunk-size` e `--overlap` in Alpha. Confermare.
- **Q5.** Scansione con errori di walk o di stat: exit 0 con `complete: false` e avviso su stderr, oppure exit 5?
- **Q6.** Primo avvio di `changes`: il bootstrap non elenca alcun file come `added`. Accettabile, oppure va mostrato il numero di file del baseline?
- **Q7.** Nessuna modalità debug in Alpha. Confermare.
- **Q8.** Rimozione del `main()` segnaposto da `monthasdevmind/__init__.py`: rompe l'import `from monthasdevmind import main`. Rimuovere, o mantenere un re-export?
- **Q9.** Permessi POSIX `0700` della directory di stato e comportamento su ACL Windows: da verificare in A3.
- **Q10.** Repository spostato: nuova identità, quindi nuovo baseline. Accettato in Alpha?
- **Q11.** `BaselineConflictError`: nessun retry automatico (F005, R5). L'output dice di rieseguire il comando. Confermare.

### 11.12 Fasi di implementazione

- **A2:** skeleton CLI, entry point, `__main__.py`, codici di uscita, `scan`.
- **A3:** `changes` con directory di stato e database per repository.
- **A4:** `chunk`.
- **A5:** test di sicurezza, cross-platform e documentazione d'uso.
- **A6:** pull request verso `main` e CI su ubuntu, windows e macos.

### 11.13 Decisioni Q1–Q11 e contratti finali (A1.2, 2026-12-10)

Decisioni approvate nella direzione di revisione. Diventano contratto vincolante all'avvio di A2.

| Q | Decisione | Effetto sul contratto |
|---|---|---|
| Q1 | `--json` in Alpha. Nessun `--format json`, salvo richiesta di compatibilità esplicita. | §11.3, §11.7. |
| Q2 | Solo metriche misurabili: `eligible`, `policy_denied` (con `denied_by_reason`). Nessun conteggio per file o directory scartati in silenzio. | §11.6. |
| Q3 | Nessun percorso assoluto nell'output di negazione. `--show-denied` mostra solo percorsi relativi POSIX. | §11.3, §11.7, §11.9. |
| Q4 | `chunk_size=1000` e `overlap=150`, i default approvati in F006. Nessun flag. | §11.3. |
| Q5 | Scansione incompleta mai riportata come completa: `complete: false` ed exit 7 (`partial`). | §11.5, §11.6, regola sotto. |
| Q6 | Il primo `changes` crea il baseline senza elencare file come `added`. | §11.7. |
| Q7 | Nessun traceback né modalità debug in V1. | §11.9. |
| Q8 | Il `main()` segnaposto viene sostituito dalla CLI. | §11.2. |
| Q9 | Nessun allentamento di SQLite e dei permessi di F005. | §11.8. |
| Q10 | Repository spostato: nuova identità e database separato; il vecchio database resta intatto. | §11.8. |
| Q11 | `BaselineConflictError` produce l'errore esplicito `baseline_conflict`. Nessun retry automatico. | §11.7, tabella kind. |

**Regola `complete` (Q5), aggiornata in A2.3.** `complete` è vero se e solo se `scan_errors` è zero (vedi §11.15). La formulazione A1.2, basata sui soli `io_error` e `permission_denied`, è superata.

**Exit code 7 (`partial`).** Non è un successo. D-CLI-3 resta valido: 0 significa esecuzione riuscita e completa; i codici diversi da zero sono errori o esiti incompleti.

**Kind degli errori.** Ogni errore con `--json` riporta `category`, `kind` e `reason_code`. `kind` è stabile e non sensibile:

| `category` (exit) | `kind` |
|---|---|
| `usage` (2) | `invalid_argument`, `repository_not_found`, `path_outside_root` |
| `internal` (1) | `internal_error` |
| `policy_denied` (3) | `access_denied` (con `reason_code`; un file inesistente produce `not_found`, coerentemente con la deviazione C di F006) |
| `configuration` (4) | `configuration_error` |
| `change_detection` (5) | `incomplete_snapshot`, `policy_fingerprint_mismatch`, `baseline_conflict`, `repository_identity_mismatch`, `state_store_busy`, `corrupted_state_store`, `unsupported_schema`, `state_store_error` |
| `chunking` (6) | valore di `ChunkingError.category`: `unsplittable_boundary`, `input_too_large`, `too_many_chunks`, `output_too_large`, `file_not_found`, `not_a_file`, `permission_denied`, `decode_error`, `io_error` |
| `partial` (7) | `incomplete_scan` (solo in `scan`, come `complete: false`, non come oggetto `error`) |

Mapping di `change_detection`: `IncompleteSnapshotError` → `incomplete_snapshot`; `PolicyFingerprintMismatchError` → `policy_fingerprint_mismatch`; `BaselineConflictError` → `baseline_conflict`; `RepositoryIdentityMismatchError` → `repository_identity_mismatch`; `StateStoreBusyError` → `state_store_busy`; `CorruptedStateStoreError` → `corrupted_state_store`; `UnsupportedSchemaError` → `unsupported_schema`; altre `StateStoreError` → `state_store_error`. Ordine: dalla classe più specifica alla più generica.

**Errore con `--json`:**

```json
{"command": "changes", "error": {"category": "change_detection", "kind": "baseline_conflict", "reason_code": null}, "schema_version": 1}
```

**Messaggi umani.** Solo categoria, `kind` e, se presente, `reason_code`. Per `baseline_conflict` il messaggio è: il baseline è cambiato durante l'esecuzione; rieseguire `changes`. Nessun nuovo tentativo automatico (Q11).

**Mapping dei percorsi.** `ValueError` di `chunk_file` (percorso fuori radice o non normalizzato) → `usage`/`path_outside_root`. `ConfigurationError` → `configuration`. `ChunkSourceError` → `chunking`.

**Blocker prima di A2 e A3.**

| ID | Blocker | Fase | Stato |
|---|---|---|---|
| B1 | Verifica di `uv run monthasdevmind --help` con il nuovo entry point (generazione dello script con `uv_build`). | A2 | NOT VERIFIED |
| B2 | Codifica dell'output su console Windows con nomi Unicode. | A2/A5 | NOT VERIFIED |
| B3 | Permessi POSIX `0700` della directory di stato e comportamento ACL su Windows. | A3 | NOT VERIFIED |
| B4 | Esecuzione della CI su Linux e macOS. | A6 | NOT EXECUTED |
| B5 | Regola `complete` conservativa: la distinzione completa di errori di walk e di policy richiederebbe una modifica additiva di F001. Non blocca A2–A5. | Futuro | Accettato in V1 |

Nessuna API di F001–F006 blocca il contratto: tutte le metriche e i codici definiti sono realizzabili con le API attuali (VERIFIED su sorgenti).

**Test obbligatori A2–A5** (oltre a §11.10): contratto `kind` per ogni riga della tabella sopra; `complete` per ogni combinazione di `reason_code`; exit 7 senza `error` object; output JSON con chiavi ordinate e `schema_version: 1` per tutti i comandi, anche in errore.

**Approvazione richiesta.** Approvare §11.13 (Q1–Q11, regola `complete`, exit 7, tabella `kind`) prima di A2.

### 11.15 Metriche di `scan`: classificazione dei motivi (A2.3, PROPOSTO)

**Stato:** PROPOSTO in A2.3, in attesa di approvazione. Sostituisce la definizione di `policy_denied` e di `complete` di §11.6 e §11.13. Nessun codice è modificato in questa fase.

**Fonti verificate su sorgenti (VERIFIED).** `RepositoryScanner` registra in `denials`: (a) errori di `os.walk` (onerror), con `PERMISSION_DENIED` o `IO_ERROR`; (b) directory negate da `evaluate_directory`; (c) file negati da `evaluate_path`; (d) in `scan_with_metadata()`, errori di `stat` con `IO_ERROR` e negazioni di `evaluate_metadata`. In `policy.py` gli errori del sistema operativo durante la valutazione producono `PERMISSION_DENIED` o `IO_ERROR` (`_os_error_decision`, `_check_links`). Le decisioni di regola (esclusioni, link, dimensione, tipo) producono gli altri codici.

**Classificazione di `ReasonCode`.**

| `reason_code` | Categoria | Motivo |
|---|---|---|
| `excluded_directory` | `policy` | Regola di esclusione di una directory. |
| `sensitive_file` | `policy` | Pattern sensibile di F004. |
| `user_rule` | `policy` | Regola utente (`extra_rules`). |
| `outside_root` | `policy` | Percorso fuori dalla radice. |
| `symlink_denied` | `policy` | Symlink non consentito dalla policy. |
| `symlink_external` | `policy` | Symlink verso l'esterno della radice. |
| `broken_symlink` | `policy` | Symlink con destinazione assente: stato deterministico del link. |
| `binary_extension` | `policy` | Estensione binaria. |
| `too_large` | `policy` | Dimensione oltre il limite. |
| `binary_content` | `policy` | Byte NUL: prodotto dal reader, non da `scan`. |
| `not_regular_file` | `policy` | Il percorso non è un file regolare. |
| `not_a_directory` | `policy` | Il percorso non è una directory. |
| `io_error` | `scan_error` | Errore di I/O di sistema (walk, stat, risoluzione del link, valutazione). |
| `permission_denied` | `scan_error` | Permesso negato dal sistema operativo (walk o valutazione). |
| `not_found` | `scan_error` | Voce scomparsa tra walk e valutazione (race): non è una regola di policy. |
| `invalid_metadata` | `scan_error` | Metadati non validabili: la voce non è valutata. |
| `invalid_path` | `scan_error` | Percorso non valido per la valutazione: la voce non è valutata. |
| `allowed` | non è una negazione | Non compare mai in `denials`. |

**Definizioni proposte.**

- `eligible`: numero di `FileMetadata` restituiti da `scan_with_metadata()`.
- `policy_denied`: numero di voci di `denials` di categoria `policy`. File e directory sono contati insieme.
- `scan_errors`: numero di voci di `denials` di categoria `scan_error`.
- `denied_by_reason`: conteggio per `reason_code` di tutte le voci di `denials`, chiavi ordinate.
- `complete`: `true` se e solo se `scan_errors` è zero.
- `not_reported`: invariato (`candidates`, `discovered`, `excluded_by_scanner`). I file con estensione non supportata e le directory in `EXCLUDED_DIRS` non compaiono in nessuna categoria.

**Compatibilità JSON (A2.2 → A2.3).**

- Le chiavi di primo livello restano invariate.
- `counts` riceve `scan_errors`: aggiunta compatibile.
- `counts.policy_denied` cambia significato: esclude gli errori di scansione. Il valore differisce dalla A2.2 solo se `scan_errors` è maggiore di zero. La A2.2 non è stata rilasciata, quindi non esistono consumatori esterni.
- Con `--show-denied`, ogni voce di `denials` riceve `category`: aggiunta compatibile.
- `denied_by_reason` mantiene il formato.
- Output umano: nuova riga `Errori di scansione: N`; l'avviso di incompletezza compare solo se `scan_errors` è maggiore di zero.

**Esempio (scansione con un errore di permesso e due negazioni di policy):**

```json
{"command": "scan", "complete": false,
 "counts": {"eligible": 3, "policy_denied": 2, "scan_errors": 1},
 "denied_by_reason": {"permission_denied": 1, "too_large": 1, "symlink_external": 1},
 "denials": [], "eligible": ["a.py", "b.py", "c.md"],
 "not_reported": ["candidates", "discovered", "excluded_by_scanner"],
 "repository": "<nome base>", "schema_version": 1}
```

**Exit code.**

- `scan_errors` uguale a zero: exit 0, anche con negazioni di policy.
- `scan_errors` maggiore di zero: exit 7. Il JSON è completo, con `complete: false` e senza oggetto `error`.
- Configurazione, uso e errori interni: invariati.

**Test obbligatori (A2.4, proposti).**

1. Classificazione: ogni `ReasonCode` diverso da `allowed` appartiene a una sola categoria. Un nuovo codice non classificato fa fallire il test.
2. Sole negazioni di policy (`too_large`, `symlink_external`, `broken_symlink`): `complete: true`, exit 0, `scan_errors: 0`.
3. `permission_denied` da walk: `scan_errors: 1`, `complete: false`, exit 7, `policy_denied: 0`.
4. `io_error` da walk e da stat: `scan_errors` corretto, exit 7.
5. `PermissionError` durante la valutazione: `permission_denied`, categoria `scan_error`.
6. `FileNotFoundError` durante la valutazione: `not_found`, categoria `scan_error`, exit 7.
7. Miscela: due negazioni di policy e un errore: `policy_denied: 2`, `scan_errors: 1`, `denied_by_reason` con entrambe le chiavi, exit 7.
8. Schema: chiavi di primo livello invariate, `counts.scan_errors` presente, `category` in `denials` con `--show-denied`, chiavi ordinate.
9. Output umano: riga `Errori di scansione`; avviso solo con errori.
10. Errore di walk sulla radice: `path` null, nessun percorso assoluto.
11. Regressione: i test A2.2 restano verdi, tranne quelli in cui `counts.policy_denied` cambia per errori di sistema (da aggiornare esplicitamente).

**Rischi residui.**

- F001 `scan_with_metadata()` registra ogni errore di `stat` come `io_error`, anche `PermissionError`. La categoria `scan_error` resta corretta, ma `denied_by_reason` può essere impreciso. Correzione proposta: mappatura in F001, modifica additiva da approvare. Non applicata.
- Le negazioni di policy non distinguono file e directory: F001 non espone `kind`.
- `policy_denied` non è un conteggio di file.
- `not_found` può nascondere una race reale; contarla come errore rende la scansione incompleta (scelta conservativa).
- `candidates`, `discovered` ed `excluded_by_scanner` restano non misurati.

## 10. Registro di revisione

| Data | Versione | Stato | Note |
|---|---:|---|---|
| 2026-12-07 | 1.0 | Specifica completa | Requisiti, contratti, test, sicurezza e prompt operativo definiti. |
| 2026-12-10 | 1.1 | Sottoinsieme Alpha 0.1 in design (Fase A1.1) | Aggiunta §11: D-CLI-1…10 approvate nella direzione architetturale; contratti di `scan`, `changes`, `chunk`; codici di uscita; schemi JSON; directory di stato; test; domande Q1–Q11 aperte. Nessun codice implementato. |
| 2026-12-10 | 1.2 | Contratto Alpha 0.1 finalizzato (Fase A1.2) | Q1–Q11 risolte (§11.13): metriche misurabili (`eligible`, `policy_denied`, `denied_by_reason`); `complete` conservativo per `io_error`/`permission_denied`; exit 7 `partial`; `kind` stabile per gli errori; `--show-denied` solo relativo; baseline del primo avvio senza `added`; permessi SQLite invariati; rilocazione con nuova identità; conflitti espliciti senza retry. Blocker B1–B5 elencati. Nessun codice implementato. |
| 2026-12-10 | 1.3 | Classificazione dei motivi di `scan` (Fase A2.3, proposta) | Aggiunta §11.15: classificazione di ogni `ReasonCode` in `policy` o `scan_error`; `policy_denied` e `scan_errors` distinti; `complete` = assenza di `scan_errors`; `counts.scan_errors` e `category` in `denials` (aggiunte compatibili); exit 7 solo per errori di scansione; test A2.4 proposti. Sostituisce §11.6 e la regola `complete` di §11.13. Nessun codice modificato. |
| 2026-12-10 | 1.4 | Allineamento finale Alpha 0.1 (Fase A6) | Aggiunta §12 con stato implementato, inventario, contratti JSON verificati su output reali, errori, sicurezza, rischi residui, limitazioni, deviazioni da §11 e prontezza CI. Stato di F038: Alpha 0.1 implementato; perimetro completo DEFERRED. Nessun codice modificato. |
| 2026-12-13 | 1.5 | Registrazione condizionata del contratto CLI Alpha `index` 2B-P5-L2-D1 | Aggiunta §13: `index` dry-run iniziale sperimentale, CLI-D1–D10 allineate a F012 v1.32. CONDITIONALLY APPROVED DIRECTION per superficie, output e integrazione privata; limiti (CLI-D4) e codici per categorie non approvate (CLI-D6) OPEN. Nessun codice, test o comando implementato; `index` di produzione e il perimetro completo restano DEFERRED. |
| 2026-12-14 | 1.6 | Contratto operativo Alpha `index` 2B-P5-L2-D2 | Aggiunta §14: profilo di 15 limiti PROPOSED (CLI-D4) entro i massimi F012; codici di uscita 0–7 invariati e 8–13 PROPOSED (CLI-D6); mappatura dei fallimenti, fallback per categorie non mappate e categorie OPEN; envelope di errore; confine privato limitato a `_run_alpha_dry_run()`; piattaforma exit 4 PROPOSED. Nessun codice, `ExitCode`, test o `IndexingLimits` modificato; `index` di produzione resta DEFERRED. |
| 2026-12-14 | 1.7 | Decisioni finali Alpha `index` 2B-P5-L2-D3A | Aggiunta §15: decisioni CONDITIONALLY APPROVED FOR ALPHA da F012 v1.34 (profilo di limiti privato, budget di 24 target, codici 8–14 non ancora in `ExitCode`, gruppo PLANNING_FAILURE 14, contenimento exit 1 delle sette categorie inattese, successo exit 0 non autoritativo, import privato limitato, Windows NTFS exit 4). Codici 0–7 invariati; nessun codice, test o `ExitCode` modificato; `index` di produzione resta DEFERRED. |
| 2026-12-17 | 1.8 | Allineamento di stato F038 e fallback mirato (2B-ALPHA-D8) | Aggiornati i riferimenti di stato correnti: `index` è implementato nel codice come Alpha CLI sperimentale F012 (§15), solo Windows NTFS, dry-run, non autoritativo, fuori dal perimetro Alpha 0.1 (§2, §12.1, §14.9, §15). `ExitCode` contiene 8–14; 12 resta riservato e non raggiungibile dal CLI v1 (OUT-D6). Registrato il fallback mirato di §8 con 26 node ID pytest distinti da 5 esecuzioni riportate dall'utente e Ruff check/format PASSED su `src` (evidenze F012-2B-ALPHA-EVIDENCE-01/02); la suite Windows completa non è eseguita per i rischi R10, quindi nessun passaggio di suite completa è dichiarato. CI su branch (B4) non completata. Nessun codice, test, dipendenza o F012 modificati; nessun nuovo comando, nuovo exit code o cambiamento di schema. |
| 2026-12-18 | 1.9 | Chiarimento di scope di B4 e nota CI (2B-ALPHA-D10) | Aggiornata §12.15: B4 (CI Linux e macOS, fase A6 di Alpha 0.1) riguarda solo il deliverable Alpha 0.1 (`scan`, `changes`, `chunk`) e non è ereditato automaticamente dalla CLI sperimentale `index` di F012 (decisione 2B-ALPHA-D9, Option A). B4 resta NOT EXECUTED e non è marcato completo. Aggiunta nota sulla non approvazione della suite Windows completa nella configurazione attuale (R10) e sull'assenza di esecuzione CI autorizzata. Nessun codice, test, dipendenza, evidenza o F012 modificati; nessun nuovo gate CI; nessun comando, exit code o schema modificato; storia dei blocker preservata. |
| 2026-12-19 | 1.10 | Aggiornamento documentale dei conteggi Alpha E4/E6 (2B-ALPHA-E6-R17) | Aggiunto in §8 il riferimento documentato: 27 node ID distinti da 6 invocazioni attraverso E4 (riportate dall'utente); E6-R7 ed E6-R10 aggiungono 2 nodi e 2 invocazioni osservate; totale 29 / 8 PROVVISORIO. Il riferimento storico 26/5 di Evidence-01 ed Evidence-02 resta valido. Nessun codice, test, dipendenza, workflow, CLI, comando, exit code o schema modificato; nessuna qualificazione CI o nativa; nessuna abilitazione di produzione; B4 resta NOT EXECUTED; storia dei blocker preservata. |
| 2026-12-19 | 1.11 | Allineamento F038 alle decisioni Alpha Stable Limited approvate (2B-ALPHA-STABLE-CONTRACT-REGISTRATION-R4-A) | Aggiunta §15.9: JSON come interfaccia candidata di `index`; testo sperimentale; mappatura codici §15.2–§15.6; exit 4 `platform_unsupported` prima dell'accesso; eccezione privata unica; profilo di quindici valori come da F012 v1.49 (fonte autorevole; `max_elapsed_seconds` cooperativo); `changes` fuori perimetro; G9 BLOCKED globalmente. D5, D6, D8, D10 differite. Nessun comando, exit code, schema, codice, test o dipendenza modificato; nessuna dichiarazione Alpha Stable; nessuna qualificazione nativa; nessuna abilitazione di produzione. |
| 2026-12-19 | 1.12 | Allineamento di §15.9 alla decisione D1 di F012 v1.50 (2B-ALPHA-STABLE-AS4-R6) | Sostituita l'espressione ambigua «con etichetta non autoritativa» con un'avvertenza esplicita di risultato non autoritativo per il testo umano; l'etichetta JSON resta `ALPHA_DRY_RUN_NON_AUTHORITATIVE`. Aggiornato il riferimento di stato e dei rimandi a F012 v1.50 in §15.9. Nessun comando, exit code, schema JSON, codice, test, dipendenza o manifest modificato; nessuna qualificazione nativa; nessuna dichiarazione Alpha Stable; nessuna abilitazione di produzione; D5, D6, D8, D10 invariate. |

### Esito implementazione

**Alpha 0.1 — implementato e verificato (2026-12-10, Windows).** Dettagli in §12.

- File applicativi del perimetro: `src/monthasdevmind/cli.py`, `src/monthasdevmind/__main__.py`, `src/monthasdevmind/__init__.py`, `src/monthasdevmind/tests/test_cli.py`, `pyproject.toml` (entry point). F001–F006 non modificati.
- Commit della baseline Alpha: `b1c305c`, `32f7c4c`, `1dd25a6`, `ecf6982`, `552a5bb` (A5.2).
- Test: `uv run pytest -q` exit 0, 981 passed, 13 skipped (994 raccolti). Skip POSIX-only su Windows e skip per capacità del sistema, motivati nel test.
- `uv run ruff check src` exit 0; `uv run ruff format --check src` exit 0; `git diff --check` exit 0.
- Help verificati: `monthasdevmind --help`, `scan --help`, `changes --help`, `chunk --help` e `--version` exit 0.
- Linux e macOS: NOT EXECUTED. La CI su questi sistemi non è ancora stata eseguita sul branch Alpha (B4).
- Approvazione umana: da registrare da Hervé dopo questa revisione.

## 12. Stato implementato Alpha 0.1 (Fase A6)

Questa sezione è la fonte dello stato implementato. §11 resta la cronologia delle decisioni. Legenda: **IMPLEMENTED** = presente nei sorgenti; **VERIFIED** = provato da test automatici o da esecuzione reale (piattaforma indicata); **NOT VERIFIED** = non provato; **DEFERRED** = fuori dal perimetro Alpha 0.1.

### 12.1 Inventario

| Area | Stato | Note |
|---|---|---|
| Entry point `monthasdevmind = monthasdevmind.cli:main` | IMPLEMENTED, VERIFIED (Windows) | `pyproject.toml`; `uv run monthasdevmind --help`, `--version`. |
| `python -m monthasdevmind` | IMPLEMENTED, VERIFIED (Windows) | `__main__.py`; test `test_python_module_entry_point_runs`. |
| Parser argparse con sottocomandi | IMPLEMENTED, VERIFIED | `_build_parser()` in `cli.py`. |
| `scan` | IMPLEMENTED, VERIFIED (Windows) | §12.4. |
| `changes` | IMPLEMENTED, VERIFIED (Windows); POSIX NOT VERIFIED | §12.5, §12.9, §12.10. |
| `chunk` | IMPLEMENTED, VERIFIED (Windows) | §12.6. |
| Output umano | IMPLEMENTED, VERIFIED (Windows) | Console reale oltre ai test: NOT VERIFIED. |
| Output JSON | IMPLEMENTED, VERIFIED (Windows) | §12.4–§12.7. |
| Codici di uscita 0–7 | IMPLEMENTED, VERIFIED | §12.7; test `test_exit_code_values_match_f038_contract`. |
| Validazione del repository | IMPLEMENTED, VERIFIED | §12.3. |
| Integrazione `FileAccessPolicy` | IMPLEMENTED, VERIFIED | §12.8. |
| Directory di stato SQLite | IMPLEMENTED, VERIFIED (Windows); POSIX NOT VERIFIED | §12.9. |
| Bootstrap del baseline | IMPLEMENTED, VERIFIED | §12.10. |
| Rilevamento modifiche | IMPLEMENTED, VERIFIED | §12.10. |
| Metadati dei chunk | IMPLEMENTED, VERIFIED | §12.6. |
| Gestione degli errori | IMPLEMENTED, VERIFIED | §12.7. |
| `index`, `search`, `impact`, `analyze`, `recommendations`, `status`, `config validate` | DEFERRED | Fuori Alpha 0.1. |
| Azioni mutanti, `--dry-run`, conferme, approval workflow (F036) | DEFERRED | Fuori Alpha 0.1. |
| `--format json` | DEFERRED | Alpha usa solo `--json` (Q1). |
| `--debug` con traceback redatto | DEFERRED | Q7: nessuna modalità debug in Alpha. |
| `establish_baseline()` da CLI | DEFERRED | Non esposto. |
| `--chunk-size` / `--overlap` | DEFERRED | Valgono 1000/150 di F006 (Q4). |
| File di configurazione (F042) | DEFERRED | Nessun file obbligatorio in V1 (D-CLI-2). |

Il solo sottoinsieme Alpha 0.1 è implementato. F038 completa non è implementata. Nota di allineamento (2B-ALPHA-D8): `index` resta fuori dal perimetro Alpha 0.1 (riga sopra). L'Alpha CLI sperimentale `index` di F012 (§15) è implementato nel codice, solo Windows NTFS, dry-run e non autoritativo; non è produzione e non è qualificato nativamente.

### 12.2 Architettura CLI

- `main(argv=None) -> int` in `cli.py`; con `argv=None` usa `sys.argv[1:]`. `__main__.py` esegue `raise SystemExit(main())`.
- `_ArgumentParser.error` solleva `_UsageError`: il messaggio di argparse non viene mai stampato. `--help` e `--version` terminano con 0 senza risolvere il repository e senza aprire database (test `test_help_does_not_resolve_the_repository`).
- Sottocomandi obbligatori (`COMANDO`). Opzioni per comando:
  - `scan [REPOSITORY] [--json] [--show-denied]`
  - `changes [REPOSITORY] [--state-dir DIR] [--json] [--show-denied]`
  - `chunk FILE [--repository ROOT] [--json]`
- `--state-dir` con `scan` o `chunk` è un errore d'uso (exit 2).
- Dispatch tramite `_COMMANDS`. Un `CliError` produce l'exit della sua categoria, su stdout con `--json` o su stderr in forma umana. Qualsiasi altra eccezione produce exit 1 `internal_error`, senza dettagli né traceback.

### 12.3 Validazione del repository

- `REPOSITORY` e `ROOT` valgono di default la directory corrente. Non serve `.git`.
- La radice viene risolta con `resolve(strict=True)` e deve essere una directory.
- Stringa vuota: `usage`/`invalid_argument`, exit 2. Percorso inesistente: `usage`/`repository_not_found`, exit 2. File invece di directory: `usage`/`invalid_argument`, exit 2.
- `FILE` è relativo a `ROOT`, oppure assoluto e contenuto in `ROOT`. Un percorso fuori radice o con traversal produce `usage`/`path_outside_root`, exit 2. La CLI non risolve il percorso del file, per non seguire symlink prima della policy.

### 12.4 `scan`

Output umano: righe `Repository`, `File eleggibili`, `Negazioni di policy`, `Errori di scansione`, una riga per `reason_code` con il conteggio, `Completa: si` oppure `Completa: no` con avviso, riga `Non riportati`. Con `--show-denied` compaiono le negazioni (`  <percorso> [<reason_code>] (<categoria>)`), poi i file eleggibili.

Output JSON reale (`scan --json --show-denied` su repository temporaneo con un file di 1 MiB):

```json
{"command": "scan", "complete": true, "counts": {"eligible": 2, "policy_denied": 1, "scan_errors": 0}, "denials": [{"category": "policy", "path": "big.md", "reason_code": "too_large"}], "denied_by_reason": {"too_large": 1}, "eligible": ["app.py", "docs/guide.md"], "not_reported": ["candidates", "discovered", "excluded_by_scanner"], "repository": "example-repo", "schema_version": 1}
```

| Campo | Contenuto | Condizione |
|---|---|---|
| `schema_version` | `1` | Sempre. |
| `command` | `"scan"` | Sempre. |
| `repository` | Nome base della radice (`"(radice)"` se assente) | Sempre. |
| `eligible` | Percorsi relativi POSIX, ordinati | Sempre. |
| `counts.eligible` | Numero di `eligible` | Sempre. |
| `counts.policy_denied` | Negazioni di categoria `policy` | Sempre. |
| `counts.scan_errors` | Negazioni di categoria `scan_error` | Sempre. |
| `denied_by_reason` | Conteggi per `reason_code`, chiavi ordinate | Sempre; `{}` senza negazioni. |
| `denials` | Lista di `{category, path, reason_code}` | `[]` senza `--show-denied`. `path` può essere `null` (errore di walk sulla radice). |
| `complete` | `true` se e solo se `scan_errors` è zero | Sempre. |
| `not_reported` | `["candidates", "discovered", "excluded_by_scanner"]` | Sempre. |

Exit: 0 se `complete` è `true`. Exit 7 se `scan_errors` è maggiore di zero: l'output JSON è completo, con `complete: false`, e non contiene un oggetto `error`. File con estensione non supportata, `.env` e directory in `EXCLUDED_DIRS` sono ignorati in silenzio e non contano in nessun campo (VERIFIED con test).

### 12.5 `changes`

Output umano: `Repository`, `Baseline: creato (primo avvio; ...)` oppure `Baseline: aggiornato`, poi `File aggiunti`, `File modificati`, `File eliminati` con i relativi percorsi, `Invariati`, `Esclusi di recente`, con `--show-denied` le righe `  <percorso> [<reason_code>]`, infine `Esito: completato`. Gli errori vanno su stderr.

Output JSON reale (seconda esecuzione senza modifiche):

```json
{"added": [], "baseline": "updated", "command": "changes", "deleted": [], "has_changes": false, "modified": [], "newly_excluded": [], "newly_excluded_count": 0, "previous_snapshot_id": "s1:8cb486e0db2e429cac2387e0a8ab0b20008e84e9d85f437d40aea238b7546b9c", "repository": "example-repo", "schema_version": 1, "snapshot_id": "s1:8cb486e0db2e429cac2387e0a8ab0b20008e84e9d85f437d40aea238b7546b9c", "unchanged_count": 2}
```

| Campo | Contenuto | Condizione |
|---|---|---|
| `schema_version`, `command`, `repository` | `1`, `"changes"`, nome base | Sempre. |
| `baseline` | `"created"` oppure `"updated"` | `created` se `previous_snapshot_id` è `null`. |
| `added`, `modified`, `deleted` | Percorsi relativi POSIX, ordinati | Sempre; al primo avvio sono vuoti. |
| `has_changes` | `true` se `added`, `modified` o `deleted` non sono vuoti | Sempre. `newly_excluded` non incide. |
| `unchanged_count` | Intero | Sempre; `0` al primo avvio. |
| `newly_excluded_count` | Intero | Sempre. |
| `newly_excluded` | Lista di `{path, reason_code}` | Sempre presente; popolata solo con `--show-denied`, altrimenti `[]`. |
| `previous_snapshot_id` | `null` al primo avvio, altrimenti `s1:<sha256>` | Sempre. |
| `snapshot_id` | `s1:<sha256>` del nuovo snapshot | Sempre. |

Un file che diventa non eleggibile con prova verificata è in `newly_excluded`, non in `deleted` (test `test_file_that_becomes_ineligible_is_newly_excluded_not_deleted`). Exit 0 solo dopo commit riuscito del nuovo baseline; per gli errori vedi §12.7.

### 12.6 `chunk`

Output JSON reale (`chunk docs/guide.md --repository <repo> --json`):

```json
{"chunk_count": 1, "chunks": [{"chunk_id": "c1:aa64e3da81635bb186b63c232f35c7cc84ab7612233565790ef3a71677976812", "content_hash": "2ced68a1a84344a0599743c32c291c81bf538531170f64e1383a85512a687503", "end_offset": 28, "length": 28, "ordinal": 0, "start_offset": 0}], "command": "chunk", "repository": "example-repo", "schema_version": 1, "source_file": "docs/guide.md"}
```

| Campo | Contenuto |
|---|---|
| `schema_version`, `command` | `1`, `"chunk"`. |
| `repository` | Nome base della radice. Non è nell'esempio di §11.7 (deviazione, §12.14). |
| `source_file` | Percorso relativo POSIX normalizzato del file. |
| `chunk_count` | Uguale a `len(chunks)`. Un file vuoto dà `0`. |
| `chunks[].ordinal` | Indice sequenziale da 0. |
| `chunks[].start_offset`, `end_offset` | Offset in code point Unicode (F006). |
| `chunks[].length` | `end_offset - start_offset`. |
| `chunks[].chunk_id` | Identificatore deterministico con prefisso `c1:`. |
| `chunks[].content_hash` | SHA-256 esadecimale del contenuto del chunk. |

Non esiste alcun campo `content`. Output umano: `Repository`, `File`, `Chunk totali`, poi una riga per chunk `  <ordinal>: inizio=<start> fine=<end> chunk_id=<id> hash=<hash>`. Il chunking usa i default F006 (1000/150), non esposti in CLI.

### 12.7 Errori e codici di uscita

| Exit | Categoria | Quando (implementato) |
|---|---|---|
| 0 | `ok` | Esecuzione riuscita e completa. |
| 1 | `internal` | Eccezione non prevista: `internal_error`, nessun dettaglio. |
| 2 | `usage` | Argomenti non validi, repository inesistente o non directory, `FILE` fuori radice. |
| 3 | `policy_denied` | `AccessDeniedError` di F004 in `chunk`. |
| 4 | `configuration` | `ConfigurationError`: directory di stato non valida, non creabile o non elencabile; directory di stato dentro il repository; database o identità non validi. |
| 5 | `change_detection` | Famiglia `ChangeDetectionError` di F005, incluso DB esistente non leggibile (`state_store_error`). |
| 6 | `chunking` | `ChunkingError` e sottoclassi. |
| 7 | `partial` | Solo `scan` con `scan_errors > 0`, come `complete: false` (§12.4). |

Errore con `--json` su stdout:

```json
{"command": "chunk", "error": {"category": "policy_denied", "kind": "access_denied", "reason_code": "sensitive_file"}, "schema_version": 1}
```

- `command` è `null` per errori d'uso prima del sottocomando. `reason_code` è `null` quando la categoria non ne ha uno.
- Errore umano su stderr: `Errore: <category> (<kind>): <messaggio> [motivo: <reason_code>]`. Il messaggio è specifico solo per i `kind` presenti in `_HUMAN_MESSAGES`; per gli altri mostra `errore` (limitazione, §12.13).

Kind implementati:

| Category | Kind |
|---|---|
| `usage` | `invalid_argument`, `repository_not_found`, `path_outside_root` |
| `internal` | `internal_error` |
| `policy_denied` | `access_denied` (con `reason_code`) |
| `configuration` | `configuration_error` |
| `change_detection` | `incomplete_snapshot`, `policy_fingerprint_mismatch`, `baseline_conflict`, `repository_identity_mismatch`, `state_store_busy`, `corrupted_state_store`, `unsupported_schema`, `state_store_error` |
| `chunking` | Valore di `ChunkingError.category` (vedi `knowledge/chunking/text.py`), come `kind` |

Mappatura di `change_detection` dalla classe più specifica alla più generica (`_CHANGE_KINDS`). Nessun retry automatico (Q11). Nessun messaggio contiene percorsi assoluti, contenuti, eccezioni di sistema o nomi di database.

### 12.8 Sicurezza e integrazione con la policy

- `scan`: `FileAccessPolicy(PolicyConfig(root))` e `RepositoryScanner.scan_with_metadata()`. Lo scanner non legge il contenuto (test `test_scan_does_not_read_content_so_binary_content_is_still_listed`).
- `changes`: `FileAccessPolicy`, `RepositoryChangeOrchestrator` e `RepositoryStateStore`. Nessuna lettura di contenuto oltre ai controlli F005.
- `chunk`: `FileAccessPolicy` e `TextChunker.chunk_file` (F006, che usa il `ContentReader` protetto). La CLI non apre il file sorgente. L'unico `open()` in `cli.py` apre il database esistente per verificarne la leggibilità (A5.2).
- Nessun flag per disattivare esclusioni, limiti, controlli su binari o symlink (D-CLI-10). Nessun fallback permissivo del reader.
- Nessun percorso assoluto negli output pubblici; nessun traceback; nessun contenuto di file in output o nei log (test `test_file_contents_never_appear_in_output`).
- `replace_baseline` non è mai chiamato dalla CLI (test `test_changes_never_calls_replace_baseline`). Nessun retry CAS (test `test_cas_conflict_is_explicit_and_never_retried`).
- Nessuna dipendenza runtime da Sertor: nessun import di `sertor_core` in `src/`, controllo `find_spec` nel workflow CI.

### 12.9 Directory di stato e database

- **Default per sistema operativo** (ambiente simulato nei test):
  - Windows: `%LOCALAPPDATA%\MonthasDevMind\state`. VERIFIED.
  - macOS: `~/Library/Application Support/MonthasDevMind/state`. Solo ramo di codice; NOT VERIFIED.
  - Altri: `$XDG_STATE_HOME/monthasdevmind` se la variabile è assoluta, altrimenti `~/.local/state/monthasdevmind`. Solo ramo di codice; NOT VERIFIED.
- **Override** `--state-dir DIR`: risolto con `resolve()`. Un percorso relativo è risolto rispetto alla directory corrente (VERIFIED su Windows).
- **Dentro il repository**: rifiutato dopo la risoluzione, exit 4, senza creare nulla (test `test_state_dir_inside_repository_is_refused_without_creating_anything`).
- **Creazione**: solo in `changes`. `scan` e `chunk` non creano directory né database.
- **POSIX**: creazione con modalità `0700`. Una directory esistente con permessi per gruppo o altri è rifiutata con exit 4 (test con `0o705`, `0o750`, `0o770`). NOT VERIFIED su Linux e macOS.
- **Windows (A5.2)**: la directory è creata senza `mode`, quindi eredita l'ACL del padre. La CLI non modifica ACL. Una directory esistente che l'utente corrente non riesce a elencare viene rifiutata con exit 4 e non viene ricreata (test `test_inaccessible_existing_state_directory_is_refused_not_recreated`). VERIFIED con `uv run` (token High) e con `python.exe` diretto (token Medium): entrambe le directory risultano elencabili da PowerShell.
- **Database**: un file per repository, `<hex>.sqlite3`, dove `<hex>` sono i 64 caratteri SHA-256 dell'identità `v1:`. Il nome non contiene percorsi.
- **Database esistente non leggibile** (accesso negato): exit 5 `state_store_error`, senza dettagli, database invariato (test `test_database_access_denied_is_state_store_error_exit_5`).
- **Symlink e junction**: lo `--state-dir` viene risolto, quindi una junction verso l'esterno è seguita: il database finisce nel target (VERIFIED). Una junction verso il repository è rifiutata con exit 4 (VERIFIED, test). Symlink, hard link e journal non regolari del database sono rifiutati dai controlli F005, coperti dai test di `test_state_store.py`.
- **Repository spostato**: nuova identità, nuovo database, vecchio database invariato (test `test_repository_relocation_creates_separate_database`).

### 12.10 Bootstrap e rilevamento modifiche

- **Primo `changes`**: crea il baseline, `baseline: created`, nessun file in `added`, `unchanged_count: 0`. Exit 0 solo dopo commit riuscito (VERIFIED con test ed esecuzione reale).
- **Esecuzioni successive**: confronto con l'ultimo snapshot. Riportano `added`, `modified`, `deleted` e `unchanged_count`.
- **File diventato non eleggibile con prova verificata**: `newly_excluded`, non `deleted` (VERIFIED con test).
- **Fingerprint della policy diverso**: exit 5 `policy_fingerprint_mismatch`, nessuna migrazione automatica (test).
- **Conflitto CAS**: exit 5 `baseline_conflict`, nessun retry (test).
- **Esecuzioni concorrenti**: quattro `changes` in parallelo sullo stesso database hanno dato exit 0, senza traceback, con `quick_check` = `ok` (VERIFIED manualmente, **non** nella suite automatica).
- **File tracciato diventato binario**: exit 5 `incomplete_snapshot`, baseline invariato (VERIFIED con esecuzione reale, **non** coperto da un test CLI: gap in §12.15).

### 12.11 Garanzie di sicurezza

- Confinamento alla radice e applicazione di `FileAccessPolicy` (F004) con i default; nessun flag per disattivarla.
- Nessun fallback permissivo del reader; nessun attraversamento di symlink esterni o rotti (`symlink_external`, `broken_symlink`).
- Nessun contenuto di file in output, log o database (il DB contiene solo metadati e hash).
- Nessun percorso assoluto in output pubblici. Nessun traceback in uscite normali o di errore.
- Nessuna modifica di file sorgente da `scan`, `changes` o `chunk` (test `test_scan_does_not_modify_the_repository`, `test_chunk_does_not_modify_source`, `test_changes_never_writes_inside_the_repository`).
- Database fuori dal repository; identità del repository validata; nessuna sostituzione automatica del baseline; nessun retry CAS automatico.
- Nessun errore silenziosamente trasformato in successo: errori di scansione producono `complete: false` ed exit 7.

### 12.12 Rischi residui

- **TOCTOU**: tra la validazione della policy e la lettura del file esiste una finestra. Mitigazione in F003/F004 (I/O protetto); residuo non eliminato.
- **Sensibilità alle maiuscole**: su Windows l'identità usa `normcase`; il test per filesystem case-sensitive è saltato (NOT VERIFIED).
- **Normalizzazione Unicode**: nessuna normalizzazione. Percorsi non NFC nel baseline precedente sono rifiutati con `IncompleteSnapshotError` (fail-closed).
- **Reparse point Windows** (junction): seguite per la directory di stato; il controllo "dentro il repository" è fatto sul target risolto.
- **Race sui percorsi SQLite**: il controllo di leggibilità precede l'apertura, senza atomicità.
- **Manomissione del database da parte di un utente autorizzato**: nessuna firma del baseline. Solo `PRAGMA quick_check` e i controlli di integrità di F005 rilevano alterazioni.
- **File system di rete**: lock e permessi non verificati (NOT VERIFIED).
- **Windows con token elevato** (A5.1): `uv run` produce directory di stato con owner `BUILTIN\Administrators`; l'utente accede tramite ACE ereditata. Comportamento NOT VERIFIED su macchine senza il token elevato.

### 12.13 Limitazioni note di Alpha 0.1

1. `scan` riporta solo metriche misurabili: `eligible`, `policy_denied`, `scan_errors`, `denied_by_reason`, `complete`. Candidati, scoperti ed esclusi dallo scanner non sono riportati.
2. `scan` non legge il contenuto dei file.
3. Un file può risultare eleggibile in `scan` ed essere negato da `chunk` con `binary_content` (exit 3).
4. `changes` fallisce in modo chiuso (exit 5, `incomplete_snapshot`, baseline invariato) se un file tracciato diventa binario e la prova non è verificabile. Il blocco dura finché il file non torna compatibile. Non esiste un comando per riallineare il baseline.
5. Il primo `changes` crea il baseline senza eventi `ADDED`.
6. Nessuna operazione `establish_baseline()` da CLI.
7. Nessuna modalità debug con traceback.
8. Nessun chunking basato su token.
9. Nessuna preservazione dei grapheme cluster.
10. Validazione Linux e macOS in attesa della CI (B4).
11. Messaggi umani generici per la maggior parte dei `kind` di `change_detection`: ad esempio `incomplete_snapshot` è mostrato come `errore`.
12. `--chunk-size` e `--overlap` non sono esposti.
13. Su Windows con token elevato la directory di stato ha owner `Administrators` (§12.12).

### 12.14 Deviazioni da §11

Le deviazioni sono documentate qui; §11 non viene riscritto.

- `changes` JSON aggiunge `newly_excluded` e `newly_excluded_count`, che l'esempio di §11.7 non elenca. Non risulta un'approvazione registrata in §11.
- `chunk` JSON aggiunge `repository`, che l'esempio di §11.7 non elenca.
- `scan` `counts` include `scan_errors`, come da §11.15 approvato.
- Il kind `incomplete_scan` della tabella di §11.13 non viene emesso: un `scan` parziale è `complete: false` con exit 7 e senza oggetto `error` (§11.15).
- Il messaggio specifico per `baseline_conflict` previsto da §11.13 non è implementato: il testo è generico.
- Errori di creazione o accesso della directory di stato: exit 4 `configuration_error` (A5.2). Prima erano exit 5.
- Database esistente non leggibile: exit 5 `state_store_error` (A5.2).
- Windows: nessuna ACL esplicita (Q9 confermata); l'ereditarietà è verificata. Il punto Q9 è ora VERIFIED su Windows.

### 12.15 Test, copertura e prontezza CI

**Esito locale (Windows, 2026-12-10):**

- `uv sync --locked`: exit 0.
- `uv run pytest -q`: exit 0, 981 passed, 13 skipped, 994 raccolti.
- Test CLI: 119 raccolti in `test_cli.py`.
- `uv run ruff check src`: exit 0. `uv run ruff format --check src`: exit 0. `git diff --check`: exit 0.

**Skip e motivazioni (tutti con motivo esplicito):**

- POSIX-only su Windows: `test_cli.py` (1 creazione con `0700`, 1 directory di gruppo leggibile rifiutata, 3 casi parametrizzati `0o705`/`0o750`/`0o770`) e `test_state_store.py` (1).
- Capacità del sistema o filesystem: caratteri di controllo nel nome (1), eliminazione di file aperto (1), sostituzione di file aperto (1), named pipe (1), filesystem case-sensitive (1).
- Piattaforma specifica: `/proc/self/fd` solo Linux (1), solo macOS (1).

**Copertura esistente:**

| Area | Coperta | Esecuzione |
|---|---|---|
| Directory di stato su Windows | Sì: ACL ereditata, directory inaccessibile non ricreata, junction verso repository e verso esterno | Eseguita su Windows. |
| Permessi POSIX | Sì: `0700` alla creazione; `0705`, `0750`, `0770` rifiutati | Saltata su Windows; NOT EXECUTED. |
| Schemi JSON | Sì: scan, changes, chunk, errori | Eseguita. |
| Codici di uscita | Sì: contratto e singoli comandi; exit 7 con monkeypatch di `os.walk` | Eseguita. |
| Bootstrap | Sì: primo avvio, avvio vuoto, ripetizione | Eseguita. |
| Conflitti CAS | Sì: `baseline_conflict`, nessun retry | Eseguita. |
| Negazioni di policy | Sì: fingerprint diverso, `.env`, symlink, binari, directory, oversize | Eseguita. |
| Privacy degli errori | Sì: nessun percorso assoluto, nessun traceback, nessun contenuto sentinella | Eseguita. |

**Gap noti:**

- Nessun test automatico per un file tracciato che diventa binario in `changes` (`incomplete_snapshot`). Osservato solo manualmente.
- Nessun test automatico di concorrenza tra processi.
- Exit 7 da errori reali di filesystem: testato solo con monkeypatch.
- Output su console reale Windows con nomi Unicode: solo test di non-crash (`test_ascii_console_output_does_not_crash_on_unicode_names`).
- Il ramo macOS e Linux delle directory di default non è eseguito.

**CI (`.github/workflows/ci.yml`, non modificato):**

- Matrice `ubuntu-latest`, `windows-latest`, `macos-latest`; `fail-fast: false`.
- Python 3.13 (`actions/setup-python@v5`), uv `0.13.13`, `uv sync --locked`.
- Controllo indipendenza da Sertor: `find_spec('sertor_core') is None`.
- Esecuzione: `uv run pytest -q`, `uv run ruff check src`, `uv run ruff format --check src`.
- Trigger: `pull_request` e `push` verso `main`, più `workflow_dispatch`. Il branch `feature/alpha-0.1-cli` non è ancora in PR: nessuna esecuzione CI sul branch.

**Stato dei blocker di §11.13:**

| ID | Stato aggiornato |
|---|---|
| B1 (entry point) | VERIFIED su Windows (`uv run monthasdevmind --help`). |
| B2 (console Unicode) | Parzialmente VERIFIED (test di non-crash); console reale NOT VERIFIED. |
| B3 (permessi e ACL) | VERIFIED su Windows (A5.2); POSIX NOT VERIFIED. |
| B4 (CI Linux e macOS) | NOT EXECUTED: richiede PR e CI sul branch. Scope: fase A6 di Alpha 0.1 (§11.12), deliverable `scan`, `changes`, `chunk`. Non è ereditato automaticamente dalla CLI sperimentale `index` di F012 (§15; decisione F012 2B-ALPHA-D9, Option A). Non marcato completo. |
| B5 (regola `complete`) | Accettato in V1, come in §11.13. |

**Nota di scope CI (2B-ALPHA-D10).** La suite Windows completa non è approvata per l'esecuzione nella configurazione attuale (R10 di F012: creazione di giunzioni via `mklink /J`, mutazione del token default-owner, impersonation, processi figli, duplicazione di handle nativi, link simbolici e hard link). Hosted CI non risolve automaticamente questi rischi. Nessuna esecuzione CI è autorizzata da questa nota. La decisione F012 2B-ALPHA-D9 (Option A) non modifica lo stato di B4 per F038 Alpha 0.1.

## 13. Contratto CLI Alpha sperimentale `index` (registrazione condizionata v1.5, fase 2B-P5-L2-D1)

**Stato.** Registrazione documentale. `index` non è implementato: questa sezione non modifica §12, che resta la fonte dello stato implementato. La produzione dell'indicizzazione e il perimetro completo di F038 restano DEFERRED. Non è qualificazione nativa, readiness o autorità di produzione. Le decisioni complete sono in F012 v1.32 ("Contratto CLI Alpha sperimentale v1.32"); qui si riportano le regole d'interfaccia.

### 13.1 Comando

```
monthasdevmind index [REPOSITORY] --dry-run --json
```

- `REPOSITORY` default come in §11.3 (directory corrente, D-CLI-6), validato come in §11.4.
- `--dry-run` obbligatorio: il comando non ha modalità mutante. `--json` come in §11.7.
- Solo modalità iniziale (CLI-D2). `--previous`, `--incremental`, `--publish`, `--recover`, `--enroll` e `--apply` non sono registrati e producono errore d'uso (exit 2).
- L'help e il campo `label` dichiarano il comando come Alpha sperimentale non autoritativo.

### 13.2 Policy, identità e piattaforma

- Policy: `FileAccessPolicy(PolicyConfig(root=root))` come in §11.9 (CLI-D3). Nessun flag per indebolirla, nessun override dell'identità del repository.
- Piattaforma: solo Windows NTFS (CLI-D8). Altre piattaforme falliscono chiuse prima di ogni osservazione della sorgente, senza fallback POSIX. Nessuna qualificazione nativa è dichiarata.
- Il comando non crea né apre la directory o il database di stato (`changes` resta l'unico comando che scrive lo stato; §11.8).

### 13.3 Limiti (CLI-D4 — OPEN)

`IndexingLimits` richiede tutti gli argomenti espliciti e non ha default approvati. I massimi di F012 sono tetti inclusivi, non valori operativi. Fino a una decisione approvata il comando non deve essere implementato con valori stimati o con `_MAXIMA` come default. Le opzioni candidate (opzioni obbligatorie per campo, valori di composizione approvati, o configurazione F042 DEFERRED) richiedono decisione separata.

### 13.4 Codici di uscita (CLI-D6)

| Codice | Categoria | Stato |
|---|---|---|
| 0 | `ok` | PROPOSED per il dry-run completato; non implica readiness; da confermare. |
| 1 | `internal` | APPROVED REUSE (§11.5). |
| 2 | `usage` | APPROVED REUSE (§11.5), incluse le opzioni non ammesse di 13.1. |
| 4 | `configuration` | APPROVED REUSE per `ConfigurationError`; piattaforma non supportata PROPOSED. |
| — | `source_denied`, `source_changed`, `policy_changed`, `limit`, `cancelled`, `timeout` e le altre categorie F012 non elencate | OPEN. Nessuna mappatura; nessun `partial` (7) per errori terminali. |

### 13.5 Output JSON (CLI-D5)

Esempio di successo, con chiavi ordinate:

```json
{"command": "index", "dry_run": true, "label": "ALPHA_DRY_RUN_NON_AUTHORITATIVE",
 "mode": "initial", "previous_binding": "not_applicable", "schema_version": 1,
 "snapshot_id": "s1:<hex>", "targets": [{"operation": "added", "path": "docs/a.md"}]}
```

- Percorsi relativi POSIX validati; nessun percorso assoluto, identificatore nativo di sicurezza, token interno, segreto di enrollment, `PublicationReceipt` o affermazione di readiness.
- Nessun campo `complete` o `counts`: non devono implicare completezza di scansione o autorità.
- Errore con `--json`: forma di §11.7 con `command` = `index`; `kind` per le categorie OPEN non è definito.
- Output umano: stesse informazioni più la riga di label; nessun messaggio dell'eccezione sorgente.

### 13.6 Integrazione privata (CLI-D7)

`cli.py` può chiamare `_run_alpha_dry_run()` da `knowledge/indexing/_alpha_pipeline.py`. Nessuna API pubblica di indicizzazione, nessun nuovo entry point in `pyproject.toml`, nessuna seconda implementazione. L'import privato è un'eccezione sperimentale che richiede approvazione prima dell'implementazione.

## 14. Contratto operativo Alpha `index` (registrazione condizionata v1.6, fase 2B-P5-L2-D2)

**Stato.** PROPOSED per approvazione condizionata (CLI-D4, CLI-D6). Non è implementato: `ExitCode`, `cli.py`, `IndexingLimits`, `_MAXIMA` e i test restano invariati. Le decisioni normative sono in F012 v1.33 ("Contratto operativo Alpha CLI v1.33"); questa sezione riporta l'interfaccia. `index` di produzione, readiness e autorità di produzione restano DEFERRED o BLOCKED.

### 14.1 Profilo limiti (CLI-D4 — PROPOSED)

Valori di composizione candidati per l'Alpha, non default di `IndexingLimits`. Nessun override da CLI.

| Campo | Valore proposto | Massimo F012 |
|---|---:|---:|
| `max_eligible_files` | 256 | 1.024 |
| `max_visited_entries` | 2.048 | 8.192 |
| `max_changed_files` | 24 | 24 |
| `max_deleted_files` | 8 | 8 |
| `max_mutation_targets` | 24 | 32 |
| `max_source_bytes` | 16.777.216 | 64 MiB |
| `max_chunks` | 1.024 | 4.096 |
| `max_symbols` | 2.048 | 8.192 |
| `max_chunk_utf8_bytes` | 2.097.152 | 8 MiB |
| `max_embedding_inputs` | 512 | 2.048 |
| `max_provider_batches` | 16 | 64 |
| `max_embedding_input_bytes` | 2.097.152 | 8 MiB |
| `max_embedding_coordinates` | 524.288 | 2.097.152 |
| `max_verification_pages` | 64 | 256 |
| `max_elapsed_seconds` | 30.0 | 60 s |

`max_mutation_targets` = 24 limita `changed + deleted` (controllo `_check_budget`): il tetto combinato è 24, più stretto del massimo approvato di 32. Da confermare.

### 14.2 Codici di uscita (CLI-D6)

| Codice | Costante | Stato |
|---|---|---|
| 0 | `OK` | Invariato (§11.5); significato di successo in 14.3 |
| 1 | `INTERNAL` | Invariato; fallback PROPOSED per categorie non mappate (14.4) |
| 2 | `USAGE` | Invariato; opzioni non ammesse di `index` |
| 3 | `POLICY_DENIED` | Invariato; non usato da `index` |
| 4 | `CONFIGURATION` | Invariato; `ConfigurationError`, configurazione e piattaforma non supportata |
| 5 | `CHANGE_DETECTION` | Invariato; non usato da `index` |
| 6 | `CHUNKING` | Invariato; non usato da `index` |
| 7 | `PARTIAL` | Invariato; non usato da `index`, mai per errori terminali |
| 8 | `SOURCE_DENIED` | PROPOSED |
| 9 | `SOURCE_CHANGED` | PROPOSED |
| 10 | `POLICY_CHANGED` | PROPOSED |
| 11 | `LIMIT` | PROPOSED |
| 12 | `CANCELLED` | PROPOSED |
| 13 | `TIMEOUT` | PROPOSED |

I codici 8–13 non sono ancora in `ExitCode`. Non sono riutilizzati i codici 3, 5, 6 e 7.

### 14.3 Successo (exit 0)

PROPOSED. Significa solo che il dry-run Alpha non autoritativo è completato. Non significa indice pubblicato, store aggiornato, enrollment fidato, `PublicationReceipt` emesso, readiness raggiunta o indicizzazione di produzione. Requisiti: `label` = `ALPHA_DRY_RUN_NON_AUTHORITATIVE`, `dry_run` = true, nessun campo `complete` o di readiness.

### 14.4 Mappatura dei fallimenti

| Categoria F012 | Exit | `kind` | Stato |
|---|---:|---|---|
| `configuration` | 4 | `configuration_error` | APPROVED REUSE |
| piattaforma non supportata | 4 | `platform_unsupported` | PROPOSED |
| `source_denied` | 8 | `source_denied` | PROPOSED |
| `source_changed` | 9 | `source_changed` | PROPOSED |
| `policy_changed` | 10 | `policy_changed` | PROPOSED |
| `limit` | 11 | `resource_limit` | PROPOSED |
| `cancelled` | 12 | `cancelled` | PROPOSED |
| `timeout` | 13 | `timeout` | PROPOSED |

### 14.5 Categorie senza mappatura approvata

- **Raggiungibili nell'Alpha** (`incomplete`, `invalid_plan`, `stale`, `conflict`): OPEN. Nessun fallback a exit 1, perché sono errori di dominio noti e il §11.5 riserva 1 a eccezioni non previste. L'implementazione deve fermarsi per queste categorie.
- **Non raggiungibili nell'Alpha** (`mutation_denied`, `provider_failure`, `store_unavailable`, `commit_unknown`, `not_ready`, `corrupt`, `incompatible`): fallback PROPOSED a exit 1 con `category` = `internal` e `kind` = `internal_error`. Per `store_unavailable` e `provider_failure` il requisito di stati distinti per le indisponibilità (riga 110 di F038) è in conflitto con il fallback: OPEN.
- Comune a tutte le categorie non mappate: nessun successo, nessun `partial` (7), nessun traceback, nessun messaggio grezzo, nessun percorso, nessun fallback di esecuzione, nessun retry.

### 14.6 Envelope di errore

```json
{"command": "index", "error": {"category": "source_denied", "kind": "source_denied", "reason_code": null}, "schema_version": 1}
```

- Le categorie sono i nomi F012 riusati come stringhe al confine CLI, non nuove categorie di `IndexingError`.
- I nuovi `kind` non collidono con il vocabolario esistente (`invalid_argument`, `repository_not_found`, `internal_error`, `not_implemented`, `access_denied`, `path_outside_root`, `configuration_error`, `incomplete_snapshot`, `policy_fingerprint_mismatch`, `baseline_conflict`, `repository_identity_mismatch`, `state_store_busy`, `corrupted_state_store`, `unsupported_schema`, `state_store_error`).
- Vicinanza semantica tra `policy_changed` (10) e `policy_fingerprint_mismatch` (5): kind distinti, da confermare.
- Messaggi umani fissi; nessun percorso, SID, messaggio nativo, diagnostica SQLite o segreto.

### 14.7 Confine privato (CLI-D7 — PROPOSED)

Unica eccezione: `cli.py` → `monthasdevmind.knowledge.indexing._alpha_pipeline._run_alpha_dry_run()`, solo per il dry-run iniziale sperimentale. `IndexingLimits` e `IndexingError` si importano dal pacchetto pubblico `monthasdevmind.knowledge.indexing`. Non autorizza altri import privati (`_plan_initial_dry_run`, `_plan_incremental`, `_evidence`, `_job`, `_manifest_*`, `_registry_transitions`, `_ipc_contract`, `_lifecycle`).

### 14.8 Piattaforma (CLI-D8 — PROPOSED)

Solo Windows NTFS. Le altre piattaforme falliscono chiuse prima dell'osservazione della sorgente, con exit 4 e `platform_unsupported`. Nessun fallback POSIX; nessuna qualificazione nativa dichiarata.

### 14.9 Stato e decisioni non risolte

- PROPOSED: profilo limiti, codici 8–13, fallback, kind nuovi, `platform_unsupported`.
- APPROVED REUSE: exit 0–7 invariati; 1, 2 e 4 secondo §11.5 e F012 v1.32.
- Stato corrente (2B-ALPHA-D8): il dry-run iniziale sperimentale di §15 è IMPLEMENTED nel codice (solo Windows NTFS); HOST TESTED solo per evidenze user-reported in `docs/evidence`; NATIVE QUALIFIED: no; PRODUCTION ENABLED: no. Questa sezione descrive la proposta v1.6; le decisioni correnti sono in §15.
- Superato da §15 (v1.7) limitatamente alle decisioni su CLI-D4, codici 8–14 e successo. La verifica e registrazione delle condizioni dell'approvazione CONDITIONAL resta aperta; gli altri punti elencati sotto "Non risolto (storico)" sono conservati come cronologia e non costituiscono automaticamente decisioni correnti.
- Non risolto (storico): approvazione di CLI-D4; approvazione dei codici 8–13 e del loro inserimento in `ExitCode` (il test `test_exit_code_values_match_f038_contract` andrà aggiornato solo con approvazione); mappatura delle categorie raggiungibili (`incomplete`, `invalid_plan`, `stale`, `conflict`); fallback per categorie non raggiungibili e conflitto per `store_unavailable` e `provider_failure`; tetto combinato di `changed + deleted`; successo con exit 0; vicinanza di `policy_changed` con `policy_fingerprint_mismatch`.

## 15. Decisioni finali del contratto Alpha `index` (CONDITIONALLY APPROVED FOR ALPHA, fase 2B-P5-L2-D3A)

**Stato.** CONDITIONALLY APPROVED FOR ALPHA per il solo dry-run iniziale sperimentale e non autoritativo. Implementato nel codice (2B-ALPHA-D8): `ExitCode` contiene i codici 8–14 (cli.py:58–72); `cli.py` espone `index --dry-run` solo su Windows NTFS (cli.py:183–199, 876–897). Non autorizza produzione, qualificazione nativa, readiness, pubblicazione, `PublicationReceipt` o enrollment fidato. La fonte normativa è F012 v1.34 ("Decisioni finali del contratto Alpha CLI v1.34"), con le precisazioni di F012 v1.46. §14 resta come storia della proposta v1.6.

> **Nota non normativa (CONV-OD-001, 2026-12-24).** Il contratto di §15 riguarda solo index --dry-run. Nella CLI Lab 96b8e11 il parser non impone più --dry-run (cli.py:262–265); senza il flag viene raggiunto il percorso persistente cli_local.run_index (cli.py:970–977). La guardia Windows del dry-run si trova nel ramo cli.py:979–980. Il ramo dry-run risulta preservato staticamente, senza equivalenza runtime verificata. Restano OPEN: OD-10 sul parser, il contratto distinto dell'indice persistente, le protezioni native non verificate e IDX-001..004. I riferimenti di linea originari di §15 si riferiscono a MonthasDevMind, non a Lab. Nessuno Stato, requisito normativo o gate è modificato.

### 15.1 Comando e limiti

- Comando: `monthasdevmind index [REPOSITORY] --dry-run --json` (come §13.1). Solo modalità iniziale; nessun `--previous`, `--incremental`, `--publish`, `--recover`, `--enroll` o `--apply`.
- Limiti: profilo di 15 valori di F012 v1.34 §"Limiti Alpha" (CLI-D4), privato e senza override CLI. Non sono default pubblici di `IndexingLimits`.
- Budget iniziale: al massimo 24 target eleggibili. Oltre 24 il comando fallisce chiuso con exit 11 `LIMIT`, senza piano parziale, senza troncamento e senza pubblicazione.

### 15.2 Codici di uscita

- 0–7 invariati (§11.5). Non riutilizzati 3, 5, 6, 7 con significati nuovi.
- 8 `SOURCE_DENIED`, 9 `SOURCE_CHANGED`, 10 `POLICY_CHANGED`, 11 `LIMIT`, 12 `CANCELLED` (riservato, non raggiungibile dal CLI v1), 13 `TIMEOUT`, 14 `PLANNING_FAILURE`: CONDITIONALLY APPROVED FOR ALPHA; presenti in `ExitCode` (cli.py:58–72). `CANCELLED` (12) resta riservato e non raggiungibile dal CLI v1: il percorso KeyboardInterrupt nativo non è mappato a 12 (OUT-D6, F012 v1.46), e `cli.py` non passa alcun callback di annullamento alla pipeline (cli.py:887).
- Nessun codice 15–17.

### 15.3 Mappatura

| Categoria F012 | Exit | `category` | `kind` |
|---|---:|---|---|
| `configuration` | 4 | `configuration` | `configuration_error` |
| piattaforma non Windows (pre-controllo CLI) | 4 | `configuration` | `platform_unsupported` |
| `source_denied` | 8 | `source_denied` | `source_denied` |
| `source_changed` | 9 | `source_changed` | `source_changed` |
| `policy_changed` | 10 | `policy_changed` | `policy_changed` |
| `limit` | 11 | `limit` | `resource_limit` |
| `cancelled` | 12 | `cancelled` | `cancelled` |
| `timeout` | 13 | `timeout` | `timeout` |
| `incomplete` | 14 | `planning_failure` | `incomplete` |
| `invalid_plan` | 14 | `planning_failure` | `invalid_plan` |
| `stale` | 14 | `planning_failure` | `stale` |
| `conflict` | 14 | `planning_failure` | `conflict` |

Le 18 categorie di F012 sono coperte: le 11 sopra e le sette del punto 15.4.

### 15.4 Categorie inattese

`mutation_denied`, `provider_failure`, `store_unavailable`, `commit_unknown`, `not_ready`, `corrupt` e `incompatible` non sono attese dal percorso iniziale. Se una di esse raggiunge il confine del CLI: exit 1, `category` = `internal`, `kind` = `internal_error`, messaggio fisso, nessuna categoria originale né eccezione esposta, nessun retry, nessun risultato. È un contenimento del percorso inatteso e non una mappatura di queste categorie a INTERNAL. Percorsi futuri che le producono richiedono mappature separate.

### 15.5 Envelope di errore

- Forma F038 §11.7: `{"command": "index", "error": {"category": ..., "kind": ..., "reason_code": null}, "schema_version": 1}`.
- Per il gruppo 14, `category` = `planning_failure` e `kind` = categoria F012 specifica (`incomplete`, `invalid_plan`, `stale`, `conflict`).
- Nessun errore terminale produce un risultato di successo o `partial` (7).
- Messaggi fissi; nessun percorso nativo, SID, messaggio nativo, diagnostica SQLite, traceback o segreto.

### 15.6 Successo

Exit 0 significa solo che il dry-run iniziale sperimentale e non autoritativo è completato. Il JSON richiede `label` = `ALPHA_DRY_RUN_NON_AUTHORITATIVE` e `dry_run` = true. Non devono comparire `complete`, readiness o pubblicazione. Non significa indice pubblicato, store aggiornato, enrollment fidato, `PublicationReceipt` emesso o indicizzazione di produzione completata.

### 15.7 Confine privato e piattaforma

- Import consentito solo `cli.py` → `knowledge.indexing._alpha_pipeline` → `_run_alpha_dry_run()`. `IndexingLimits` e `IndexingError` dal pacchetto pubblico `knowledge.indexing`. Nessun altro import privato, nessun previous snapshot, nessun CLI incrementale.
- Piattaforma: solo Windows NTFS. Il CLI controlla la piattaforma prima della pipeline e fallisce chiuso con exit 4 `platform_unsupported`, senza fallback POSIX. Un binding nativo fallito su Windows resta `incomplete` ed esce con 14.

### 15.8 Stato

- CONDITIONALLY APPROVED FOR ALPHA: 15.1–15.7.
- IMPLEMENTED, HOST TESTED per questa interfaccia, NATIVE QUALIFIED, PRODUCTION ENABLED: no.
- Prima dell'implementazione va aggiornato il test `test_exit_code_values_match_f038_contract` (oggi copre 0–7) insieme alla modifica di `ExitCode`, previa approvazione dell'implementazione.

### 15.9 Registrazione decisioni Alpha Stable Limited (fase 2B-ALPHA-STABLE-CONTRACT-REGISTRATION-R4-A)

**Stato.** Le decisioni approvate dall'utente sono registrate come **USER-APPROVED** entro lo scope di F012 v1.50. **ALPHA STABLE LIMITED NOT DECLARED.** F012 è la fonte autorevole; questa sezione non duplica il contratto.

- **Interfaccia candidata (D1):** JSON come interfaccia stabile candidata di `index`: `index --dry-run --json`, con `label` = `ALPHA_DRY_RUN_NON_AUTHORITATIVE`. L'uscita testuale `index --dry-run` resta raggiungibile ma sperimentale, con avvertenza esplicita di risultato non autoritativo (`Dry-run Alpha sperimentale: risultato non autoritativo.`); il letterale dell'etichetta non è richiesto nel testo umano.
- **Codici di uscita (D2):** mappatura di §15.2–§15.6 approvata come candidata. Nessun successo parziale. Categorie non mappate: exit 1 `internal`, messaggio fisso.
- **Piattaforma (D7):** exit 4, categoria `configuration`, tipo `platform_unsupported`, prima di qualunque accesso al repository. Nessun fallback POSIX.
- **Import privato (D3):** unica eccezione `cli.py` → `knowledge.indexing._alpha_pipeline._run_alpha_dry_run`. Nessun altro import privato; nessun export pubblico.
- **Profilo limiti (D4):** profilo di quindici valori CLI-D4 approvato; autorità in F012 v1.50, tabella «Limiti Alpha (CLI-D4)». `max_elapsed_seconds` = 30.0 è cooperativo, non timeout rigido sull'I/O nativo. Nessun override da CLI.
- **Confine `changes` (D9):** `changes` e la relativa baseline SQLite restano fuori da F012 Alpha Stable Limited; nessuna modifica di stato o implementazione.
- **G9 (D11):** E4, E6-R7 ed E6-R10 registrate come esecuzioni native individualmente autorizzate (F012 v1.50). G9 resta **BLOCKED** globalmente. Nessuna esecuzione nativa futura è autorizzata.
- **Decisioni differite:** D5 (REQUIRES ADDITIONAL TECHNICAL REVIEW); D6 (CONDITIONAL, NATIVE EVIDENCE MISSING); D8 (HOLD; P4-D3 OPEN; rischio residuo non accettato); D10 (SEPARATE DOCUMENTATION AUTHORIZATION).
- **Preservazione:** nessuna qualificazione nativa dichiarata; nessuna abilitazione di produzione; G4/G5/G6, N6P-D3, IPC-D8/D9, P4-D3/D5, C3 globale e N1–N15 invariati.
