# F003 — Content Reader

> **Epic:** E01 — Repository Intelligence
> **Stato:** Implemented - Pending Human Approval
> **Modulo primario:** `monthasdevmind.knowledge.reader`
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-07

## 1. Obiettivo e risultato atteso

Leggere in sicurezza il contenuto testuale dei file candidati senza modificarli né eseguirli.

### Risultato osservabile

- `read(file_path: Path) -> str`; stringa vuota per file vuoto.
- Il testo restituito conserva newline e caratteri esattamente come decodificati.

## 2. Stato, perimetro e dipendenze

### Stato

**Implemented - Pending Human Approval**. Implementazione verificata ispezionando sorgenti e test (vedi «Esito implementazione»); in attesa di revisione e approvazione umana prima di commit/push.

### In scope

- Aprire il file in sola lettura testuale con encoding esplicito UTF-8.
- Verificare l’esistenza e rifiutare directory prima della lettura.
- Non normalizzare newline, trim, BOM o spazi in modo implicito.
- Non eseguire import, eval, template o macro contenuti nel file.
- Prevedere integrazione con F004 per root, dimensione e binarietà senza duplicare la policy.
- Il reader deve essere stateless e riutilizzabile.

### Fuori scope

- Rilevamento automatico della codifica, OCR e parsing semantico.

### Dipendenze

- [F001 — Repository Scanner](F001-repository-scanner.md)
- [F002 — File Metadata Extraction](F002-file-metadata-extraction.md)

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

- `file_path: Path` che identifica un file regolare.
- Codifica iniziale `utf-8`; eventuali codifiche future devono essere esplicite.

### Comportamenti obbligatori

- Aprire il file in sola lettura testuale con encoding esplicito UTF-8.
- Verificare l’esistenza e rifiutare directory prima della lettura.
- Non normalizzare newline, trim, BOM o spazi in modo implicito.
- Non eseguire import, eval, template o macro contenuti nel file.
- Prevedere integrazione con F004 per root, dimensione e binarietà senza duplicare la policy.
- Il reader deve essere stateless e riutilizzabile.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Modulo e componenti

- Modulo primario: `monthasdevmind.knowledge.reader`
- Componenti/API previsti: `ContentReader`
- Le API pubbliche usano `pathlib.Path`, dataclass/enum e tipi di dominio invece di dizionari non tipizzati quando opportuno.
- I modelli serializzabili espongono una rappresentazione JSON-compatible versionata; i datetime sono UTC ISO-8601.
- Le dipendenze infrastrutturali sono iniettate tramite costruttore o factory per consentire test con fake.

### Contratto di output

- `read(file_path: Path) -> str`; stringa vuota per file vuoto.
- Il testo restituito conserva newline e caratteri esattamente come decodificati.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- `FileNotFoundError` per file inesistente.
- `IsADirectoryError` per directory.
- `UnicodeDecodeError` per bytes non UTF-8.
- `PermissionError` propagato; nessun fallback permissivo.

- Le eccezioni di dominio devono conservare la causa tecnica tramite exception chaining, senza esporre segreti.
- Non usare `except Exception: pass`; ogni soppressione deve essere mirata, motivata e osservabile.
- Timeout, cancellation e indisponibilità devono avere stati distinti quando applicabili.

### Sicurezza e privacy

- Solo lettura e nessuna esecuzione.
- La versione integrata deve richiedere l’esito positivo della policy F004.
- Non registrare contenuti completi nei log.

- Applicare least privilege, validare i confini del repository e usare default conservativi.
- Non registrare contenuto integrale, prompt, token, chiavi, `.env` o dati potenzialmente sensibili.
- Le operazioni mutanti richiedono policy F023 e, quando previsto, approvazione F036.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [ ] File Python e Markdown.
- [ ] File vuoto.
- [ ] File Unicode valido.
- [ ] File inesistente e directory.
- [ ] Sequenza di bytes UTF-8 non valida.
- [ ] Contenuto con newline finali e spazi preservati.
- [ ] Verifica che il file non venga modificato.
- [ ] Test di regressione delle feature dipendenti direttamente interessate.
- [ ] Test con filesystem/clock/processi/provider sostituiti da fixture o fake: nessun accesso esterno non deterministico.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Il risultato coincide byte-per-byte dopo ricodifica UTF-8 per input valido.
- [ ] Tutti gli errori previsti sono espliciti.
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
Implementa la feature F003 — Content Reader di MonthasDevMind.

CONTESTO
- Epic: E01 — Repository Intelligence
- Modulo primario: monthasdevmind.knowledge.reader
- Dipendenze funzionali: F001, F002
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
1. Aprire il file in sola lettura testuale con encoding esplicito UTF-8.
2. Verificare l’esistenza e rifiutare directory prima della lettura.
3. Non normalizzare newline, trim, BOM o spazi in modo implicito.
4. Non eseguire import, eval, template o macro contenuti nel file.
5. Prevedere integrazione con F004 per root, dimensione e binarietà senza duplicare la policy.
6. Il reader deve essere stateless e riutilizzabile.

TEST MINIMI
- File Python e Markdown.
- File vuoto.
- File Unicode valido.
- File inesistente e directory.
- Sequenza di bytes UTF-8 non valida.
- Contenuto con newline finali e spazi preservati.
- Verifica che il file non venga modificato.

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
| 2026-12-08 | 1.0 | Implemented - Pending Human Approval | Implementazione e verifiche registrate in «Esito implementazione». |

### Esito implementazione

**Stato:** Implemented - Pending Human Approval (nessun commit, push o merge eseguito). Data: 2026-12-08.

**File creati**

- `src/monthasdevmind/knowledge/reader.py` — `ContentReader.read(file_path: Path) -> str`.
- `src/monthasdevmind/tests/test_reader.py` — 12 test.

Nessun file esistente modificato; `RepositoryScanner` e `FileMetadata` invariati.

**Decisioni**

- Apertura con `encoding="utf-8"` e `newline=""`: newline, BOM e spazi preservati senza normalizzazione.
- Controlli espliciti: `FileNotFoundError` (inesistente), `IsADirectoryError` (directory); `UnicodeDecodeError` e `PermissionError` propagati senza fallback.
- Reader stateless, nessuna dipendenza esterna, nessun side effect all’import.

**Verifiche eseguite**

| Comando | Esito |
|---|---|
| `uv run pytest -v` | PASS — 15 test passati (12 F003 + 3 scanner), exit 0 |
| `uv run ruff check src` | PASS, exit 0 |
| `uv run ruff format --check` sui soli file F003 | PASS, exit 0 |
| `git add -N` sui due file nuovi + `git diff --check` | PASS, exit 0 |
| `uv run ruff format --check src` (globale) | FAIL, exit 1 |

**Fallimenti di formattazione globali preesistenti (non toccati, fuori perimetro F003)**

- `src/monthasdevmind/knowledge/models.py`
- `src/monthasdevmind/knowledge/scanner.py`
- `src/monthasdevmind/tests/test_scanner.py`

**Limiti residui**

- L’integrazione con F004 (root consentita, dimensione massima, rilevamento binari, esito della policy) non è implementata: F004 non esiste ancora. Finché non sarà integrata, `ContentReader` non applica alcuna policy di sicurezza e legge qualunque percorso gli venga passato.
- Nessun rilevamento automatico della codifica (fuori scope).
- Nessun limite di dimensione: il file viene letto interamente in memoria.
- I test sono in `src/monthasdevmind/tests/`; `ruff check`/`format --check` sono stati eseguiti su `src`, non su una cartella `tests` separata.
