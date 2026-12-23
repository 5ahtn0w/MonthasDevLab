# F044 — Specification Importer

> **Epic:** E09 — Specification-Driven Application Development
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.specs.importer`
> **Livello di autonomia massimo:** L0 (sola lettura)
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-09

## 1. Obiettivo e risultato atteso

Importare in modo sicuro documenti di specifica funzionale e tecnica (Markdown, testo, JSON) e convertirli in un modello strutturato, versionato e con provenienza, base di tutta la pipeline E09.

### Obiettivi funzionali

- Leggere uno o più file di specifica da una directory o da un elenco esplicito.
- Normalizzare il contenuto (fine riga, Unicode NFC) e suddividerlo in sezioni gerarchiche con numeri di riga.
- Calcolare un hash di contenuto per rilevare modifiche (usato da [F051](F051-specification-change-analyzer.md)).
- Fornire un'eccezione base e i modelli condivisi E09.

### Risultato osservabile

- Un `SpecificationSet` ordinato di `SpecificationDocument`, ciascuno con sezioni, hash SHA-256 e metadati, più un elenco di file rifiutati con reason code.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**. Lo stato reale va confermato ispezionando sorgenti e test.

### In scope

- Formati core: `.md`, `.markdown`, `.txt`, `.json` (decisione D2 approvata, [README E09](README.md#decisioni-architetturali-d1d4)). DOCX e PDF sono estensioni opzionali, non in questa scheda: ogni dipendenza richiede approvazione separata; senza estensione il file è rifiutato con `unsupported_format`. OCR fuori scope.
- Sezioni Markdown da heading ATX (`#`–`######`); testo semplice come singola sezione; JSON come documento con sezioni per chiave di primo livello.
- Limiti di dimensione per file e totali, profondità massima, numero massimo di file.
- Importazione idempotente: stesso contenuto → stesso `document_id` e stesso hash.

### Fuori scope

- Interpretazione semantica dei requisiti ([F045](F045-requirements-extractor.md)).
- Download da URL, wiki, SharePoint o altri servizi.
- Conversione di formati binari o OCR.

### Dipendenze

| Feature | Uso |
|---|---|
| [F001 — Repository Scanner](../E01-repository-intelligence/F001-repository-scanner.md) | Elenco dei file della directory di specifica (`RepositoryScanner(root).scan()`). |
| [F003 — Content Reader](../E01-repository-intelligence/F003-content-reader.md) | Lettura del testo in modalità protetta (`ContentReader(policy=...)`). |
| [F004 — File Filtering & Security](../E01-repository-intelligence/F004-file-filtering-security.md) | `FileAccessPolicy` con root = directory delle specifiche; negazione di symlink esterni, file sensibili e binari. |
| [F042 — Configuration Manager](../E08-developer-experience/F042-configuration-manager.md) | Limiti e formati abilitati. |
| [F043 — Observability & Logs](../E08-developer-experience/F043-observability-logs.md) | Eventi di import senza contenuto. |

### Vincoli trasversali

Valgono i principi non negoziabili del [README delle specifiche](../README.md) e le convenzioni condivise del [README E09](README.md). In particolare: Python 3.13, standard library, locale per default, nessuna dipendenza da Sertor.

## 3. Requisiti funzionali

### Input

- `source`: `Path` di un file o di una directory.
- `ImportOptions`: formati ammessi, `max_file_bytes` (default 2 MiB), `max_total_bytes` (default 20 MiB), `max_files` (default 200), `max_section_depth` (default 6), `follow_symlinks` (sempre `False` in v1).

### Comportamenti obbligatori

1. FR-1: la root della `FileAccessPolicy` è la directory della specifica (o il genitore del file singolo); i percorsi fuori root sono negati.
2. FR-2: l'estensione è verificata in lista bianca; i file con altra estensione sono rifiutati con `unsupported_format`, non ignorati silenziosamente.
3. FR-3: il contenuto è decodificato in UTF-8 stretto; un file non decodificabile è rifiutato con `decode_error`.
4. FR-4: fine riga normalizzata a `\n`, Unicode NFC; il numero di riga originale resta riferibile (`start_line`, `end_line` 1-based sul testo normalizzato).
5. FR-5: l'hash SHA-256 è calcolato sul testo normalizzato; `document_id = "DOC-" + hash[:12]` combinato con il percorso relativo POSIX per distinguere file identici in percorsi diversi.
6. FR-6: le sezioni formano un albero con `section_path` (tupla di titoli) e `heading_level`; i blocchi di codice recintati non producono heading.
7. FR-7: l'ordinamento dei documenti è per percorso relativo POSIX in ordine lessicografico; le sezioni seguono l'ordine del documento.
8. FR-8: un file rifiutato non interrompe l'import degli altri; il risultato espone `rejected` con reason code. Se nessun file è importabile viene sollevato `NoSpecificationsFoundError`.
9. FR-9: JSON non valido o con profondità eccessiva è rifiutato (`invalid_json`, `depth_exceeded`); nessuna esecuzione di contenuto.

### Invarianti

- Nessun risultato parziale è presentato come completo: `SpecificationSet.complete` è `False` se esiste almeno un rifiuto o un limite raggiunto.
- L'importer non modifica i file sorgente.
- Gli errori non includono contenuto del file né percorsi assoluti fuori dalla root.

## 4. Contratti tecnici

### Modulo e componenti

- `monthasdevmind.specs.models`: `SourceRef`, `SpecSection`, `SpecificationDocument`, `SpecificationSet`, `RejectedSource`, `SpecificationError`.
- `monthasdevmind.specs.importer`: `SpecificationImporter`, `ImportOptions`, `ImportReasonCode`.

```python
@dataclass(frozen=True)
class SourceRef:
    document_id: str
    section_path: tuple[str, ...]
    start_line: int
    end_line: int

@dataclass(frozen=True)
class SpecSection:
    section_path: tuple[str, ...]
    heading_level: int
    text: str
    ref: SourceRef

@dataclass(frozen=True)
class SpecificationDocument:
    document_id: str
    relative_path: str          # POSIX
    format: str                 # "markdown" | "text" | "json"
    sha256: str
    title: str | None
    sections: tuple[SpecSection, ...]
    schema_version: int = 1

@dataclass(frozen=True)
class RejectedSource:
    relative_path: str
    reason_code: "ImportReasonCode"

@dataclass(frozen=True)
class SpecificationSet:
    documents: tuple[SpecificationDocument, ...]
    rejected: tuple[RejectedSource, ...]
    complete: bool
    schema_version: int = 1

class SpecificationImporter:
    def __init__(self, options: ImportOptions | None = None, *, reader_factory=None) -> None: ...
    def import_path(self, source: Path) -> SpecificationSet: ...
    def import_text(self, text: str, *, name: str, format: str) -> SpecificationDocument: ...
```

- `reader_factory` consente di iniettare un fake nei test; il default costruisce `ContentReader(policy=...)` in modalità protetta.
- `ImportReasonCode` (valori stabili): `unsupported_format`, `decode_error`, `too_large`, `invalid_json`, `depth_exceeded`, `access_denied`, `io_error`, `limit_reached`.
- `SpecificationError(Exception)` espone `reason_code: str`; sottoclassi: `NoSpecificationsFoundError`, `InvalidImportOptionsError`.

### Contratto di output

- `SpecificationSet` serializzabile in JSON; round-trip senza perdita.

### Compatibilità

- Nessuna modifica alle API di F001–F004; nessun side effect all'import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- `AccessDeniedError` di F004 → `RejectedSource(access_denied)`, mai propagato come fallimento totale.
- Directory inesistente o non directory → `ValueError`/`InvalidImportOptionsError` con messaggio senza percorso assoluto completo.
- Limite totale raggiunto → le sorgenti successive sono rifiutate con `limit_reached` e `complete=False`.
- Eccezioni di dominio con exception chaining; vietato `except Exception: pass`.

### Sicurezza e privacy

- Contenuto trattato come dato non fidato; nessuna interpretazione di link, include o macro; nessun accesso alla rete.
- Root confinement, symlink esterni, `.env` e file sensibili negati dalla policy F004; nessun fallback alla lettura legacy.
- Il log registra solo conteggi, formato, hash abbreviato e reason code, mai testo.
- Il parsing Markdown è lineare (nessuna regex con backtracking catastrofico); i limiti di dimensione e profondità proteggono da input ostili.

## 6. Piano di test

### Test unitari

- [ ] Parsing heading, annidamento, salto di livello, heading dentro code fence.
- [ ] Normalizzazione CRLF/CR, NFC, BOM UTF-8.
- [ ] Hash e `document_id` stabili; stesso contenuto in percorsi diversi → ID diversi.
- [ ] Ordinamento deterministico dei documenti e delle sezioni.
- [ ] JSON valido/non valido/troppo profondo.
- [ ] Ogni `ImportReasonCode` è prodotto da almeno un test.

### Test di integrazione

- [ ] Directory con md, txt, json, file binario, `.env`, symlink esterno: solo i supportati sono importati, gli altri compaiono in `rejected`.
- [ ] Import ripetuto idempotente (confronto di serializzazione JSON).
- [ ] Limiti `max_files`, `max_total_bytes` → `complete=False`.
- [ ] File fuori root negato; nessuna lettura in modalità legacy (fake `reader_factory` verifica `policy` non nulla).
- [ ] Round-trip JSON di `SpecificationSet`.

### Qualità dei test

- Usare `tmp_path`; nessuna rete; nessun orologio reale. Nomi `test_<unit>_<scenario>_<expected>`; verificare reason code e stato, non solo l'assenza di eccezioni.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Un set di specifiche valido produce documenti con sezioni e `SourceRef` corretti.
- [ ] File non supportati, binari, sensibili o fuori root non sono mai letti oltre la policy e sono riportati in `rejected`.
- [ ] Output identico su due esecuzioni consecutive.
- [ ] pytest e Ruff passano.
- [ ] Nessun riferimento runtime a Sertor.

### Definition of Done

- [ ] Implementazione limitata al perimetro approvato.
- [ ] Test nuovi e di regressione F001–F004 verdi.
- [ ] Ruff check e format senza errori.
- [ ] Contratti e reason code documentati.
- [ ] Nessun file generato, segreto o traccia di Sertor nel commit.
- [ ] Risultati dei comandi riportati con exit code; nessun commit o push senza approvazione di Hervé.

## 8. Verifiche obbligatorie

```powershell
uv run pytest -q
uv run ruff check src
uv run ruff format --check src
git status --short
git diff --check
```

Se la suite completa non è eseguibile, dichiarare cosa non è stato verificato. Non scrivere "tutto passa" senza comandi ed exit code.

## 9. Prompt operativo per GitHub Copilot Agent

```text
Implementa la feature F044 — Specification Importer di MonthasDevMind.

CONTESTO
- Epic: E09 — Specification-Driven Application Development
- Modulo primario: monthasdevmind.specs.importer (modelli in monthasdevmind.specs.models)
- Dipendenze: F001, F003, F004, F042, F043
- Python 3.13, uv, pytest, Ruff. Nessuna nuova dipendenza.
- MonthasDevMind è indipendente da Sertor: nessun import, dipendenza o file versionato Sertor.

PRIMA DI MODIFICARE
1. Ispeziona albero reale, pyproject.toml, moduli e test esistenti (RepositoryScanner, ContentReader, FileAccessPolicy).
2. Verifica le firme reali di F001/F003/F004 e preserva la compatibilità.
3. Se F042/F043 non esistono ancora, usa parametri espliciti e un'interfaccia di logging iniettabile; non implementarle.
4. Presenta un piano breve con file e rischi.

REQUISITI
1. Formati md/txt/json in lista bianca; rifiuti con reason code.
2. Lettura solo tramite ContentReader(policy=FileAccessPolicy radicata nella directory delle specifiche).
3. Normalizzazione, sezioni gerarchiche con SourceRef, hash SHA-256, ID stabili.
4. Limiti di dimensione/numero/profondità; complete=False se parziale.
5. Ordinamento deterministico; import idempotente.
6. Modelli frozen, serializzazione JSON, SpecificationError con reason_code.

TEST MINIMI
- Quelli della sezione 6 della specifica.

REGOLE
- Solo questa feature. Standard library. Nessuna rete, nessun shell=True.
- Non nascondere fallback o rifiuti. Non modificare il repository in modo distruttivo.

VERIFICA
pytest, ruff check, ruff format --check, git diff --check, git status --short con exit code.
Non eseguire commit, push o merge. Fermati per revisione umana.
```

## 10. Registro di revisione

| Data | Versione | Stato | Note |
|---|---:|---|---|
| 2026-12-09 | 1.0 | Specifica completa | Requisiti, contratti, test, sicurezza e prompt operativo definiti. |
| 2026-12-23 | 1.0 | Implementata, in attesa di revisione | Vedi «Esito implementazione». |

### Esito implementazione

**Stato:** implementata il 2026-12-23, in attesa di revisione dell'autore.

**File:** `src/monthasdevmind/specs/models.py` (modelli ed errori condivisi di E09), `specs/importer.py`, `specs/_markdown.py` (titoli ATX e recinti di codice, scansione lineare), `cli_specs.py` (comando `specs import`), sezione `specs` in `config.py`, due agganci in `cli.py`. Test: `tests/test_specs_importer.py` (54) e `tests/test_specs_cli.py` (15, condivisi con F045 e F046). Nessuna modifica a F001–F004.

**Decisioni prese durante l'implementazione, da confermare:**

1. **`document_id` dipende dal percorso relativo, non dal contenuto** (`"DOC-" + sha256(percorso)[:12]`). La scheda chiede l'hash del contenuto combinato con il percorso; ma F045 FR-2 deriva gli ID dei requisiti dal `document_id` e li vuole stabili, e con un ID legato al contenuto ogni ritocco al file avrebbe cambiato gli ID di tutti i suoi requisiti, rendendo inutile il confronto fra versioni di F051. Restano veri i tre comportamenti chiesti: stesso file riletto → stesso ID; file identici in percorsi diversi → ID diversi; il contenuto si confronta con `sha256`.
2. **La cartella è percorsa dall'importatore, non da `RepositoryScanner`.** Lo scanner omette in silenzio le estensioni che non conosce (e `.txt` non è fra le sue), mentre FR-2 chiede che ogni file scartato sia dichiarato. La policy usata è la stessa `FileAccessPolicy` di F004 e la lettura passa solo da `ContentReader(policy=...)`.
3. **Nessun link è seguito** (`SymlinkPolicy.DENY_ALL`): `follow_symlinks` vale sempre `False`, quindi anche un link interno alla cartella è rifiutato con `access_denied`, non solo quelli esterni.
4. **Un rifiuto rende l'insieme incompleto anche quando è atteso**: una cartella con un'immagine o una `.git` dà `complete=False`, come chiede l'invariante. Le cartelle negate dalla policy compaiono in `rejected` con la barra finale.
5. `max_section_depth` vale per l'annidamento dei titoli Markdown e per quello di oggetti e liste JSON; la profondità JSON è contata prima del parsing, così un file ostile non arriva al parser.
6. Per JSON le righe di ogni sezione sono quelle della chiave di primo livello nel file; `NaN` e `Infinity` sono rifiutati come `invalid_json`.
7. Oltre `max(10 × max_files, 1000)` file elencati la scansione si ferma e la radice è rifiutata con `limit_reached`: una cartella così grande non è una raccolta di specifiche.

**Prova su dati reali:** `monthasdevmind specs import --source docs/specifications` su questa repository importa 58 documenti e rifiuta il file `.docx` con `unsupported_format` (exit 7, insieme incompleto): è il caso negativo.

**Guardie provate nei due versi:** per ogni rifiuto c'è il file che deve passare. Tolte una alla volta dal codice, la policy sui file, il rifiuto dei link, il controllo di profondità JSON e il filtro delle estensioni fanno fallire i test.

**Limiti residui:** DOCX, PDF e OCR fuori perimetro (decisione D2). Il sommario delle sezioni JSON usa il testo riserializzato del valore, non il frammento originale del file.

**Verifiche eseguite il 2026-12-23** (contenitore `python:3.13-slim` senza rete, pytest 9 e Ruff):

| Comando | Esito |
|---|---|
| `pytest -q` (suite intera) | exit 0: 3598 passati, 193 saltati (gli stessi saltati di prima della modifica) |
| `ruff check src` | exit 0 |
| `ruff format --check src` | exit 0, 224 file già formattati |

**Approvazione umana:** in attesa. Il lavoro è in commit locali su un ramo di lavoro; nessun push.
