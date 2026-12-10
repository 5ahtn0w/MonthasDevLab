# F007 — Code-Aware Chunker

> **Epic:** E02 — Knowledge Engine
> **Stato:** V1 implementata; verificata su Windows, in attesa di CI multipiattaforma
> **Modulo primario:** `monthasdevmind.knowledge.chunking.code`
> **Versione specifica:** 1.3 (allineamento all'implementazione; D1–D10 invariate)
> **Ultimo aggiornamento:** 2026-12-10

## 1. Obiettivo e risultato atteso

Creare chunk che rispettino, quando possibile, confini di modulo, classe, funzione e metodo.

### Risultato osservabile

- Chunk F006 invariati, con nome e tipo del simbolo, righe e strategia nel risultato F007 separato.
- Fallback esplicitamente marcato per sintassi Python non valida o linguaggio/parser non supportato. Non è un recupero da errori di accesso, lettura, sicurezza o risorse.

## 2. Stato, perimetro e dipendenze

### Stato

**IMPLEMENTED** — Il contratto V1 di §11 è implementato in `monthasdevmind.knowledge.chunking.code`. **VERIFIED** — suite locale Windows e verifica statica della configurazione CI (§12). **NOT VERIFIED** — esecuzione CI sul ref F007, risultati nativi Linux/macOS e copertura esaustiva dei rami. **DEFERRED** — parser non Python, controlli semantici, isolamento del parser e soglie aggiuntive (§11.5).

### In scope

- Supporto iniziale Python tramite `ast` della standard library.
- Preservare decorator, header, docstring, commenti e contesto di modulo secondo §11.3.
- Per simboli oltre il budget, suddividere deterministicamente preservando metadati del simbolo.
- Conservare il contesto di modulo necessario come metadato, non duplicarlo senza limiti.
- Usare F006 per testo non Python o syntax error, registrando solo il reason code.
- Interfaccia adapter per linguaggi futuri senza modificare il contratto `Chunk`.

### Fuori scope

- Risoluzione dei nomi, type checking o parsing completo di tutti i linguaggi.

### Dipendenze

- [F006 — Text Chunker](F006-text-chunker.md), [F003 — Content Reader](../E01-repository-intelligence/F003-content-reader.md), [F004 — File Filtering & Security](../E01-repository-intelligence/F004-file-filtering-security.md). La forma relativa POSIX dei percorsi riusa la normalizzazione di [F005 — Repository Change Detection](../E01-repository-intelligence/F005-repository-change-detection.md) tramite F006.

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

- Contenuto sorgente, percorso e linguaggio/estensione.
- Budget massimo configurabile e fallback F006.

### Comportamenti obbligatori

- Supporto iniziale Python tramite `ast` della standard library.
- Preservare decorator, header, docstring, commenti e contesto di modulo secondo §11.3.
- Per simboli oltre il budget, suddividere deterministicamente preservando metadati del simbolo.
- Conservare il contesto di modulo necessario come metadato, non duplicarlo senza limiti.
- Usare F006 per testo non Python o syntax error, registrando solo il reason code.
- Interfaccia adapter per linguaggi futuri senza modificare il contratto `Chunk`.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Modulo e componenti

- Modulo primario: `monthasdevmind.knowledge.chunking.code`
- API implementate: `CodeAwareChunker`, `LanguageChunker`, `PythonAstChunker`, i modelli tipizzati, le enum e `CodeChunkingError` (§11.1–§11.2, §11.6).
- Le API pubbliche usano `pathlib.Path`, dataclass/enum e tipi di dominio invece di dizionari non tipizzati quando opportuno.
- `CodeChunkingResult.to_dict()` espone lo schema JSON-compatible v1; non ci sono timestamp nel risultato.
- Le dipendenze infrastrutturali sono iniettate tramite costruttore o factory per consentire test con fake.

### Contratto di output

- Il risultato F007 associa ai `Chunk` F006 una tabella di simboli e coordinate, senza estendere `Chunk`; firme e schema in §11.
- Il risultato rende visibile il fallback anche con zero chunk.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Sintassi non valida, linguaggio non supportato e parser dichiarato indisponibile sono i soli casi di fallback. Il fallback è dichiarato nel risultato, non nei log.
- Parametri budget di tipo errato → `TypeError`; valori fuori intervallo → `ValueError`.
- Le eccezioni di dominio ricostruite al confine pubblico non conservano cause o contesti tecnici con sorgente, percorsi assoluti o altri dati sensibili (§11.6).
- Non usare `except Exception: pass`; ogni soppressione deve essere mirata, motivata e osservabile.
- Timeout, cancellation e indisponibilità devono avere stati distinti quando applicabili.

### Sicurezza e privacy

- Nessuna esecuzione/import dinamico del codice.
- Parser puramente statico.

- Applicare least privilege, validare i confini del repository e usare default conservativi.
- Non registrare contenuto integrale, prompt, token, chiavi, `.env` o dati potenzialmente sensibili.
- Le operazioni mutanti richiedono policy F023 e, quando previsto, approvazione F036.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [x] Funzioni, classi, metodi, async, decorator e docstring.
- [x] Modulo senza simboli.
- [x] Sintassi non valida, linguaggio non supportato e parser dichiarato indisponibile.
- [x] Simbolo più grande del budget.
- [x] Linee/offset e ID deterministici.
- [x] Test di regressione delle feature dipendenti direttamente interessate.
- [x] Repository temporanei e fake per adapter, errori I/O e diagnostica; nessuna dipendenza dei test F007 da rete, clock, processi o provider esterni.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [x] Nessuna funzione piccola viene spezzata senza necessità; un intervallo entro budget non viene diviso, ma non può includere tratti appartenenti a un altro simbolo.
- [x] Ogni fallback è osservabile e testato.
- [x] pytest e Ruff passano su Windows (§12); la CI multipiattaforma resta da eseguire.
- [ ] Le API pubbliche sono tipizzate e documentate; non restano segnaposto incompleti o branch non testati introdotti dalla feature. Firme e comportamento sono documentati; l'assenza di rami non testati non è dimostrata (nessuna misurazione di branch coverage).
- [x] Non sono introdotti riferimenti runtime a Sertor né file locali/sensibili versionati.
- [x] La documentazione della feature corrisponde al comportamento verificato, con i limiti di validazione dichiarati in §12.

### Definition of Done

- [x] Implementazione limitata al perimetro approvato.
- [x] Test F007 e regressioni verdi su Windows; convalida CI ancora aperta.
- [x] Ruff senza errori.
- [x] Contratti, errori e scelte progettuali documentati.
- [x] Nessun file generato, database locale, segreto o traccia di Sertor nel diff F007.
- [x] Diff revisionato; risultati dei comandi riportati con exit code.
- [x] Nessun commit o push nella fase 2F; revisione umana e risultato CI pendenti.

## 8. Verifiche obbligatorie

Eseguire dalla root del repository:

```powershell
uv sync --locked
uv run pytest -q
uv run ruff check src
uv run ruff format --check src
git status --short
git diff --check
```

Se la suite completa non è eseguibile, eseguire almeno i test mirati e dichiarare esplicitamente cosa non è stato verificato. Non scrivere “tutto passa” senza riportare i comandi eseguiti e i relativi exit code.

## 9. Prompt operativo per GitHub Copilot Agent

```text
Implementa la feature F007 — Code-Aware Chunker di MonthasDevMind, solo dopo
l'autorizzazione esplicita a iniziare. Segui il contratto in §11.

CONTESTO
- Epic: E02 — Knowledge Engine
- Modulo primario: monthasdevmind.knowledge.chunking.code
- Dipendenze funzionali: F006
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
1. Supporto iniziale Python tramite `ast` della standard library.
2. Preservare decorator, header, docstring, commenti e contesto di modulo (§11.3).
3. Per simboli oltre il budget, suddividere deterministicamente preservando metadati del simbolo.
4. Conservare il contesto di modulo necessario come metadato, non duplicarlo senza limiti.
5. Usare F006 per testo non Python o syntax error, registrando solo il reason code.
6. Interfaccia adapter per linguaggi futuri senza modificare il contratto `Chunk`.

TEST MINIMI
- Funzioni, classi, metodi, async, decorators e docstring.
- Modulo senza simboli.
- Syntax error e linguaggio non supportato.
- Simbolo più grande del budget.
- Linee/offset e ID deterministici.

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
| 2026-12-10 | 1.1 | Contratto proposto | §11: API e modello F007, regole AST, coordinate, limiti, fallback e matrice di test. Nessun codice modificato. |
| 2026-12-10 | 1.2 | D1–D10 approvate | Formalizzato il contratto V1 con copertura integrale, trattamento dei commenti e i tre limiti AST autorizzati. Soglie aggiuntive rinviate; implementazione non avviata. |
| 2026-12-10 | 1.3 | V1 implementata, verifica Windows | Allineamento al codice, sanitizzazione F004 approvata nella fase 2D, revisione dei test e prontezza CI. Nessun cambiamento a D1–D10. |

### Esito implementazione

Implementazione in `chunking/code.py`, riuso della pianificazione privata di F006 in `chunking/text.py` e test dedicati in `test_code_chunking.py`. Il contratto approvato è in §11; evidenze, limiti della verifica e stato della CI sono in §12.

## 11. Contratto architetturale V1 (fase 1.2)

Decisioni **APPROVATE** da Hervé il 2026-12-10, fase 1.2:

| ID | Decisione | Stato |
|---|---|---|
| D1 | `CodeAwareChunker` con protocollo `LanguageChunker` e adapter `PythonAstChunker`. | APPROVATA |
| D2 | Riuso dei `Chunk` immutabili F006; metadati strutturali in un risultato tipizzato separato. | APPROVATA |
| D3 | Solo Python in V1, con `ast` della standard library. Nessuna nuova dipendenza runtime. | APPROVATA |
| D4 | Proprietà deterministica al simbolo più interno, nessuna duplicazione dei corpi padre e copertura integrale del sorgente. | APPROVATA |
| D5 | Preservare, quando possibile, decorator, header, docstring, commenti e contesto di modulo. | APPROVATA |
| D6 | Offset assoluti in code point Unicode con conversione corretta delle colonne AST in byte UTF-8. | APPROVATA |
| D7 | Limiti globali F006 invariati; AST: `MAX_AST_INPUT_CHARS = 262144`, `MAX_AST_NODES = 32768`, `MAX_AST_DEPTH = 128`. Dichiarare i limiti del parser in-process. | APPROVATA |
| D8 | Fallback F006 solo per `invalid_syntax`, `unsupported_language` e `parser_unavailable`. | APPROVATA |
| D9 | Nessun fallback dopo dinieghi di policy, errori I/O, esaurimento risorse o violazioni di validazione. | APPROVATA |
| D10 | API pubbliche F001–F006 e comportamento CLI Alpha 0.1 invariati. | APPROVATA |

Vincoli trasversali: preservare BOM e CRLF, non eseguire il sorgente né importare i moduli analizzati, non esporre contenuto nei log o catene di eccezioni sensibili, non restituire successi parziali e mantenere un ordine deterministico.

### 11.1 API e compatibilità

Firme pubbliche V1 per `monthasdevmind.knowledge.chunking.code`:

```python
class LanguageChunker(Protocol):
    @property
    def language(self) -> str: ...
    def parse(self, text: str, /) -> tuple[ParsedSymbol, ...]: ...

class PythonAstChunker:
    def __init__(self) -> None: ...
    @property
    def language(self) -> str: ...
    def parse(self, text: str, /) -> tuple[ParsedSymbol, ...]: ...

class CodeAwareChunker:
    def __init__(
        self, chunk_size: int = 1000, overlap: int = 150, *,
        policy: FileAccessPolicy | None = None,
        adapter: LanguageChunker | None = None,
    ) -> None: ...
    def chunk_text(
        self, text: str, source_file: str, *, language: str | None = None,
    ) -> CodeChunkingResult: ...
    def chunk_file(
        self, path: Path, *, language: str | None = None,
    ) -> CodeChunkingResult: ...
```

- `PythonAstChunker.language == "python"`. `adapter=None` seleziona l'adapter standard; l'iniezione è per adapter Python fidati e test. Nessuna registrazione automatica, plugin, import di codice analizzato o esecuzione. Un adapter con `language` diverso da `python` è configurazione non valida in V1. `parse()` non accede al filesystem, valida input e limiti AST anche se invocato direttamente e applica §11.3–§11.5.
- `language=None` deduce Python solo da `.py` (case-insensitive); altre estensioni, inclusa `.pyi`, o nessuna estensione conducono al fallback. Un hint esplicito non vuoto prevale sull'estensione dopo `strip().casefold()`; solo `python` è riconosciuto. Un hint esplicito vuoto è `ValueError`. L'hint riguarda solo il parser, mai la policy. Nessun rilevamento tramite shebang.
- `chunk_text()` opera sul testo già disponibile al chiamante: non autorizza accessi a file. `source_file` è una stringa UTF-8 valida, percorso relativo POSIX normalizzato secondo F006. `chunk_file()` richiede `Path` e una `FileAccessPolicy` esplicita (`ConfigurationError` se assente); deriva il percorso logico sotto la root come F006, poi usa `ContentReader(policy=policy)` una sola volta. Nessun `resolve()` anticipato del file che cancelli l'identità di un link e nessuna lettura diretta o permissiva. Gli errori di tipo e di valore seguono F006 (`TypeError` per tipo errato, anche `bool` nei budget; `ValueError` per valore non valido).
- F006 espone `TextChunker.chunk_text(text, source_file) -> list[Chunk]` e `TextChunker.chunk_file(path) -> list[Chunk]`; nessuno dei due accetta un offset base. Un chunk costruito su una sottostringa ha offset locali e un ID legato a quegli offset. Per il piano strutturale riusare internamente la costruzione canonica F006 sul **testo intero** con offset assoluti; non duplicare hash/ID e non promuovere helper privati ad API pubbliche. L'eventuale estrazione di helper interni non cambia il comportamento F006. Il fallback usa direttamente `TextChunker.chunk_text()` sul buffer intero già autorizzato.

### 11.2 Modello tipizzato e schema

Modelli V1: dataclass immutabili `frozen=True, slots=True`, tuple ordinate e `StrEnum` serializzate per valore.

| Tipo | Campi esatti |
|---|---|
| `SourceSpan` | `start_offset: int`, `end_offset: int`, `start_line: int`, `end_line: int` |
| `ParsedSymbol` | `symbol_name: str`, `symbol_kind: SymbolKind`, `parent_index: int \| None`, `span: SourceSpan`, `header_end_offset: int`, `docstring_span: SourceSpan \| None` |
| `CodeChunk` | `chunk: Chunk`, `symbol_index: int \| None`, `start_line: int`, `end_line: int` |
| `CodeChunkingResult` | `source_file: str`, `language: Literal["python"] \| None`, `strategy: ChunkStrategy`, `fallback_reason: FallbackReason \| None`, `symbols: tuple[ParsedSymbol, ...]`, `chunks: tuple[CodeChunk, ...]` |

- `SymbolKind`: `function`, `async_function`, `class`, `method`, `async_method`. `symbol_name` è il nome semplice restituito dall'AST; il nome qualificato si ricostruisce seguendo `parent_index`, senza ripeterlo in ogni voce. Gli indici sono zero-based e locali al risultato; un genitore precede sempre i figli. Definizioni omonime restano distinguibili per indice e intervallo. `symbol_index=None` indica contenuto di modulo o fallback, distinti da `strategy`. Ogni simbolo emesso è referenziato da almeno un chunk.
- `ChunkStrategy`: `python_ast` oppure `text_fallback`. `FallbackReason`: `invalid_syntax`, `unsupported_language`, `parser_unavailable`. Nel risultato `language` indica il linguaggio riconosciuto, anche se il parser Python fallisce; `None` per lingua non supportata. Un risultato strutturale ha `fallback_reason=None`; un fallback ha `symbols=()` e motivo non nullo.
- `CodeChunkingResult.to_dict() -> dict[str, Any]` emette esattamente `schema_version: 1` più i sei campi del risultato; tuple in array, enum in stringhe, opzionali assenti in memoria come `null` nel JSON. Ogni voce di `symbols` ha esattamente i campi di `ParsedSymbol`, con gli span come oggetti con le quattro chiavi di `SourceSpan`. Ogni voce di `chunks` ha `symbol_index`, `start_line`, `end_line`, `chunk`, dove `chunk` è la serializzazione F006 v1 **senza la sola chiave `content`**. Questo schema F007 non sostituisce `Chunk.to_dict()`, che contiene il sorgente. Per JSON canonico: `sort_keys=True`, `ensure_ascii=True`, `separators=(",", ":")`. Niente percorsi assoluti, testo o eccezioni del parser. Nomi simbolo e percorsi relativi sono dati potenzialmente sensibili: **non** loggare automaticamente il risultato o la serializzazione.

### 11.3 Selezione, annidamento e contesto

1. Usare `ast.parse(..., filename="<source>", mode="exec", type_comments=False)` sulla vista di §11.4. Selezionare `ClassDef`, `FunctionDef`, `AsyncFunctionDef` anche nei blocchi di controllo. Visita iterativa e ordine per offset iniziale crescente (per parità, intervallo più esterno prima, poi preordine AST). Le classi sono sempre `class`; le funzioni il cui più vicino genitore selezionato è una classe sono metodi, incluse le varianti async. Funzioni in funzioni/metodi sono funzioni annidate. Niente simboli per lambda, import, variabili o blocchi di controllo.
2. Lo span del simbolo inizia all'inizio della riga fisica del primo `@` (o della riga `def`/`async def`/`class` senza decorator) e finisce a `end_lineno`/`end_col_offset` del nodo, esclusivo. Trovare il vero token `@` anche se l'espressione del decorator inizia su un'altra riga. `header_end_offset` è dopo il `:` della suite, individuato via token Python: ultimo `:` al livello di parentesi dell'header prima del primo statement del corpo. La docstring è lo span del primo statement se è un'espressione con valore stringa letterale riconosciuta da AST come docstring; non acquisire testo aggiuntivo come metadato.
3. Suddividere il sorgente in intervalli contigui massimali: ogni carattere appartiene al simbolo selezionato più interno che lo contiene, altrimenti al modulo. I figli hanno chunk propri; il genitore emette solo tratti prima, tra o dopo i figli. Il legame `parent_index` è il contesto strutturale; `source_file` identifica il modulo, le parti esterne ai simboli restano chunk di modulo. Niente copia di import, docstring di modulo, preamboli o interi corpi nei chunk dei figli. Commenti fuori da uno span non sono associati per euristica; whitespace, commenti e righe vuote rimangono nella posizione originale. Il modulo senza simboli e quello vuoto sono successi strutturali, non fallback.
4. Non dividere un intervallo se rientra nel budget; non fondere proprietari diversi. Per un tratto troppo lungo, riservare al primo frammento di un simbolo il prefisso che include decorator e header, esteso fino alla fine della docstring se il prefisso esteso rientra nel tratto e nel budget. Se non rientra nemmeno l'header completo, applicare la regola di taglio ordinaria. Usare la preferenza di taglio F006 (newline, whitespace, poi qualsiasi confine valido), con `overlap=0` e il prefisso preservabile come limite inferiore per il primo taglio; se la finestra preferenziale non offre un taglio valido, cercare fino al limite inferiore. Se il prefisso termina fra CR e LF, il limite inferiore avanza fino a dopo LF; se non entra si tratta come prefisso non preservabile. Tutti i frammenti di un simbolo conservano il suo indice. Nessun riordino per tipo o nome.
5. Nei tagli interni a un intervallo, applicare prima la regola di taglio escludendo i confini strettamente interni ai token `COMMENT`; se non esiste alcun taglio valido e progressivo entro budget, consentire anche quei confini. Commenti inline o autonomi non vengono rimossi, spostati, duplicati o attribuiti a un simbolo fuori dal suo span. Un commento già separato da un confine di proprietà resta nel proprio intervallo. Il fallback conserva i commenti come testo e segue F006 senza aggiungere regole strutturali.

**Invariante di copertura:** per un successo `python_ast` non vuoto, il primo chunk inizia a `0`, ogni fine coincide con l'inizio del successivo e l'ultima fine è `len(text)`. La concatenazione dei contenuti ricostruisce il sorgente esatto, inclusi commenti, whitespace, BOM e terminatori. Per `text_fallback` l'unione degli intervalli copre lo stesso sorgente; l'overlap è esattamente quello di F006. In entrambi i casi gli span dei simboli sono solo metadati, non copie del contenuto. Nessuna lista parziale è un successo.

### 11.4 Coordinate, contenuto e identità

- Offset assoluti `[start_offset, end_offset)` in code point Python; il contenuto è esattamente `text[start_offset:end_offset]`. Nessuna normalizzazione Unicode, riscrittura o rimozione dal testo consegnato al chiamante. Il percorso usa la normalizzazione F006, non una normalizzazione Unicode aggiuntiva. `symbol_name` è invece l'identificatore restituito dall'AST, soggetto alla normalizzazione NFKC di Python: non è una copia letterale del token. Nessun confine tra CR e LF. Righe fisiche: `1`-based, entrambe inclusive, `end_line` è la riga dell'ultimo carattere incluso. CRLF conta come una terminazione, come LF o CR isolato; i caratteri del terminatore appartengono alla riga che chiudono. U+2028 e altri separatori Unicode non sono terminatori Python.
- Per AST e tokenizzazione si usa una vista con CRLF/CR convertiti in LF e un solo BOM iniziale rimosso; una mappa risale agli offset originali (incluso il BOM). Le colonne AST sono byte UTF-8 **della riga**: trovare il confine esatto di code point sul prefisso UTF-8 e poi riportarlo all'offset originale. Le colonne del tokenizer sono già in code point della vista, non byte. Non usare la colonna AST direttamente come indice e non applicare `str.splitlines()` alla cieca. Coordinate AST incoerenti, non convertibili o intervalli parzialmente sovrapposti sono errori di validazione, non fallback.
- Il file è UTF-8 secondo F003; un encoding cookie non cambia il decoder. Un BOM iniziale in un file valido è mantenuto nei chunk (nel primo tratto di modulo se non appartiene ad alcuno span). Zero caratteri implica zero chunk; nessun chunk vuoto. Ordinamento per offset crescente e ordinali F006 globali da zero. Hash e ID `c1:` F006 dipendono da contenuto, intervallo e percorso, non da strategia, simboli o ordinale; lo stesso intervallo con lo stesso contenuto e percorso mantiene lo stesso ID.

### 11.5 Budget e limiti di risorse

Limiti per chiamata/file, inclusivi. Sono limiti fissi V1, salvo `chunk_size` e `overlap`:

| Fase | Limite V1 | Categoria al superamento |
|---|---:|---|
| Ingresso comune | `MAX_INPUT_CHARS = 1_048_576` code point (F006) | `input_too_large` |
| Lettura da file | `policy.config.max_file_size_bytes` (default F004: 1.048.576 byte) | diniego F004 |
| Python, prima di creare la vista di parsing, tokenizzare o invocare l'adapter | `MAX_AST_INPUT_CHARS = 262_144` code point del sorgente originale, BOM e CRLF inclusi | `ast_input_too_large` |
| Python, dopo il parse e prima di estrarre i simboli | `MAX_AST_NODES = 32_768` visite a nodi `ast.AST` (radice inclusa; anche visite ripetute), `MAX_AST_DEPTH = 128` (radice a 0) | `ast_node_limit`, `ast_depth_limit` |
| Risultato, entrambi i percorsi | `MAX_CHUNKS = 10_000`, `MAX_OUTPUT_CHARS = 16_777_216` code point totali (overlap incluso), come F006 | `too_many_chunks`, `output_too_large` |

- `chunk_size >= 2`, `0 <= overlap < chunk_size`; default F006 `1000/150`. `chunk_size` è un massimo in code point per tutti i chunk; `overlap` si applica **solo** al fallback F006. Percorso strutturale senza overlap, così nessun carattere è duplicato per preservare il contesto.
- Applicare il limite F006 a tutti gli input e quello AST solo dopo aver selezionato Python, anche con un adapter iniettato. `PythonAstChunker.parse()` applica lo stesso controllo anche in uso diretto. Visitare l'AST iterativamente in preordine, controllando prima la profondità e poi il conteggio a ogni visita; interrompere al primo superamento. Tokenizzare in modo incrementale e conservare solo le informazioni necessarie per coordinate e taglio. Validare il piano e i limiti globali prima di materializzare i chunk strutturali; il fallback usa i limiti F006 sul sorgente intero.
- Queste soglie non garantiscono un tetto rigido di tempo o RSS: AST e tokenizzazione operano in-process, e i limiti su nodi e profondità intervengono dopo che il parser ha costruito l'albero. `RecursionError`, `MemoryError` e rifiuti riconosciuti per limiti del parser (anche se esposti come `SyntaxError`, ad es. parentesi troppo annidate o troppe cifre decimali) sono `ast_resource_exhausted`, non fallback. Non cambiare i limiti globali dell'interprete. Nessun timeout o processo isolato in V1.
- **Rinviati:** i tetti aggiuntivi della bozza v1.1 su token, livelli lessicali di parentesi/indentazione, cifre degli interi e byte dei metadati non fanno parte di D7; i limiti interni attivi dell'interprete restano applicabili.

### 11.6 Fallback, errori e sicurezza

| Condizione | Risultato pubblico |
|---|---|
| Linguaggio non supportato | `text_fallback` / `unsupported_language` |
| Parser Python dichiarato indisponibile dall'adapter | `text_fallback` / `parser_unavailable` |
| Sintassi invalida per tokenizer o AST | `text_fallback` / `invalid_syntax`, solo se non è un limite o un'altra violazione sotto |
| Diniego di F004 | `AccessDeniedError` con decisione pubblica negata e sanitizzata da F007; nessun fallback |
| Errore I/O, permessi, tipo di file, decodifica UTF-8 | `ChunkSourceError` con categoria F006 (`io_error`, `permission_denied`, `not_a_file`, `file_not_found`, `decode_error`); nessun fallback |
| Limite F006 o impossibilità di tagliare su confine valido | `ChunkingLimitError` o `ChunkingError` F006; nessun fallback aggiuntivo |
| Limite F007 | `CodeChunkingError`, categoria dalla colonna §11.5 o `ast_resource_exhausted` per `RecursionError`/`MemoryError`; nessun fallback |
| Tipo o valore degli argomenti non valido | `TypeError`/`ValueError` secondo §11.1; policy assente su `chunk_file()` → `ConfigurationError`; nessun fallback |
| NUL/surrogati, coordinate incoerenti, oppure errore inatteso/risposta dell'adapter non conforme al protocollo | `CodeChunkingError` con `invalid_source`, `invalid_coordinates` o `parser_error`, rispettivamente; nessun fallback |

- `CodeChunkingError(ChunkingError)` eredita `__init__(category: str) -> None` e la proprietà `category: str`; ammette solo `invalid_syntax`, `parser_unavailable`, `ast_input_too_large`, `ast_node_limit`, `ast_depth_limit`, `ast_resource_exhausted`, `invalid_source`, `invalid_coordinates`, `parser_error`. `parse()` segnala la sintassi invalida e l'indisponibilità dichiarata con questa classe. Solo `CodeAwareChunker` decide il fallback; `unsupported_language` è un esito di selezione, non un'eccezione dell'adapter. Non dedurre l'indisponibilità da un errore generico di import o del parser. I limiti del parser precedono la classificazione come `invalid_syntax`; non esporre la diagnostica usata per distinguerli. Le eccezioni non riconosciute di un adapter sono `parser_error`, non una decisione sulla sintassi.
- NUL e surrogati isolati nell'input in memoria sono `invalid_source`, anche per un linguaggio non supportato. Percorso non canonico, accessi vietati, errore di lettura o validazione non devono raggiungere l'adapter né il fallback. Per i file si usa il risultato della lettura protetta, non l'eleggibilità riportata dallo scanner. Nessun secondo accesso per il fallback e nessun ritorno parziale. Quando il fallback fallisce, propagare l'errore effettivo senza produrre un risultato marcato come riuscito.
- Il fallback chiama `TextChunker.chunk_text()` una volta sul buffer originale con gli stessi parametri F006. Preserva `Chunk`, ID, hash, offset, ordinali e overlap, aggiungendo soltanto righe, strategia e motivo nel risultato F007. Non scatta dopo diniego, I/O, coordinate o metadati invalidi, risorse o errori di programmazione. Un disaccordo del tokenizer dopo il successo dell'adapter durante la pianificazione non diventa fallback di sintassi.
- **Decisione approvata da Hervé nella fase 2D:** solo al confine pubblico di `CodeAwareChunker.chunk_file()`, ricostruire `AccessDeniedError(PolicyDecision(False, reason))` senza `detail` né catena tecnica. I motivi standard di diniego (`ReasonCode`) restano invariati; un motivo personalizzato viene ridotto a `user_rule`. Il diniego non può diventare permesso o fallback. F004 non è stato modificato e non applica globalmente questa sanitizzazione ai propri motivi personalizzati.
- F007 non apre o legge direttamente file: F003/F004 valutano il percorso e rivalutano l'oggetto aperto prima della lettura del contenuto. Controllano root, link, esclusioni, tipo e dimensione; rifiutano estensioni e probe binari, byte NUL e UTF-8 invalido. La policy resta obbligatoria anche per linguaggi non supportati.
- L'adapter non esegue né importa i moduli analizzati. Nessuna modifica o persistenza dei file sorgente, accesso di rete esplicito o dipendenza runtime da Sertor. Gli errori attesi sono a categorie fisse e non conservano nei messaggi o nelle catene pubbliche `SyntaxError` col testo, `UnicodeDecodeError` col buffer, eccezioni I/O con percorso assoluto o eccezioni non validate di adapter. Gli errori di programmazione inattesi della lettura, fuori dal contratto I/O F003/F006, si propagano senza fallback: la redazione non è una garanzia per traceback di debug arbitrari o per i frame del chiamante. Nessun log automatico di sorgente o metadati strutturali; il JSON F007 non include il contenuto dei chunk.

### 11.7 Matrice obbligatoria di verifica

| Livello | Casi minimi |
|---|---|
| Unità, selezione | Funzioni normali e async, classi e metodi async, definizioni nei blocchi di controllo, annidamento a più livelli, omonimi, esclusione delle lambda, modulo senza simboli e file vuoto; ordine e link ai genitori esatti. |
| Unità, chunk e coordinate | Decorator anche multilinea con espressione sulla riga successiva, header multilinea con `:` interni, docstring semplice e concatenata, commenti inline e tra simboli, taglio che evita un commento quando entra nel budget e commento troppo lungo, simbolo interamente nel budget, prefissi preservabili e non preservabili. Unicode multibyte prima della colonna finale, BOM, LF/CRLF/CR, U+2028 in una stringa e coordinate invalide restituite da un fake. |
| Unità, esiti e limiti | Selezione per estensione e override, sintassi invalida, parser indisponibile, fallback anche vuoto, `return` a livello modulo come esito sintattico AST, schema JSON con null e senza `content`; soglia/oltre soglia per ogni limite con fixture ridotte dove opportuno. Verificare che il limite in ingresso non invochi l'adapter; `RecursionError`, `MemoryError`, `SyntaxError` causato da limiti interni di Python 3.13 ed errore inatteso non devono chiamare F006. |
| Proprietà deterministiche | Per input generati con seed fisso e budget variabili: slice esatti, copertura integrale senza buchi né sovrapposizioni nel percorso AST, tutti i chunk non vuoti entro budget, niente tagli CRLF, ID/hash/ordinali stabili e risoluzione di ogni riferimento a simbolo. Fallback identico a F006 per oggetti `Chunk`, con i suoi limiti/overlap. |
| Integrazione e sicurezza | Repository temporaneo con F001–F004, una sola lettura protetta, file esterni/sensibili/binari/non UTF-8/troppo grandi, symlink e junction dove disponibili. Dinieghi, I/O e testo con NUL/surrogati senza fallback; sorgente con effetti collaterali mai eseguito; nessun contenuto/percorso assoluto in errori/diagnostica, nessuna scrittura o import del sorgente. Suite F001–F006 e CLI Alpha invariata. |
| Piattaforme | Windows, Linux e macOS con Python 3.13: lettura e confronto di offset su file LF/CRLF, Unicode NFC/NFD, BOM, percorsi relativi/assoluti e case del filesystem; skip solo per capacità assenti e con motivazione. |

### 11.8 Allineamento e rischi residui

- I metadati richiesti in §1/§4 non diventano campi di `Chunk`; sono rappresentati dal risultato F007. Il termine «file invalido» non comprende la lettura, la codifica, la policy o l'esaurimento delle risorse. Il chaining non può conservare dati che la diagnosi pubblica deve proteggere.
- La copertura integrale non richiede overlap nel percorso AST; il fallback conserva invece l'overlap F006. La preservazione di commenti e prefissi è subordinata a budget e confini di proprietà, non alla duplicazione. I tre limiti AST approvati sostituiscono le soglie aggiuntive proposte in v1.1. La validità è limitata a tokenizer/AST, non alla compilazione (`return` fuori funzione può quindi essere strutturale).
- **Filesystem:** race TOCTOU mitigata, non eliminata, dalla verifica dell'handle; symlink e junction sono trattati dalla policy, ma non ogni tipo di reparse point Windows. Sensibilità al case, alias e normalizzazione Unicode dipendono dal filesystem; F007 non unifica spelling, maiuscole e NFC/NFD via normalizzazione propria. Filesystem di rete (incluse share SMB/NFS) non convalidati: semantica di handle, percorso e race può differire; se F003 non verifica l'oggetto aperto, nega l'accesso.
- **Parser e coordinate:** nessun limite rigido di CPU-time o RSS, né garanzia formale di memoria nel caso peggiore; le diagnosi dei limiti del parser possono dipendere dalla versione di Python. Il taglio per code point può separare un grafema composto (accenti combinanti, sequenze emoji), senza perdere caratteri.
- **Privacy dei metadati:** i `Chunk` in memoria conservano il sorgente; il dizionario F007 omette `content` ma mantiene nomi simbolo, percorsi relativi e hash. Non considerarlo un risultato anonimo né loggarlo automaticamente.
- Nessuna deviazione riscontrata da D1–D10. La sanitizzazione della fase 2D precisa il contratto di errore senza modificare F004. F006 ha solo adattamenti privati per riuso; le API pubbliche F001–F006 e la CLI Alpha sono invariate.

## 12. Validazione della fase 2F e prontezza CI

Riferimento verificato: `979dfc9` su `feature/F007-code-aware-chunker`, Windows x64 (build 26200), CPython 3.13.18, uv 0.13.13. Nessuna modifica a sorgenti, test, dipendenze, lockfile o workflow nella fase 2F.

| Evidenza | Esito |
|---|---|
| Raccolta `uv run pytest --collect-only -q` | **PASSED**, exit `0`: 1.114 casi totali; raccolta mirata F007 exit `0`: 120 casi. |
| `uv run pytest -q` | **PASSED**, exit `0`: 1.101 passati (120 F007), 0 falliti, 13 saltati (nessuno F007). Include F001–F006 e CLI Alpha. |
| `uv sync --locked`, `uv run ruff check src`, `uv run ruff format --check src`, `git diff --check`, `git status --short` | **PASSED**, exit `0` per ciascuno. |
| Controllo CI di assenza di `sertor_core` nell'ambiente del progetto | **PASSED**, exit `0` in locale. Nessuna dipendenza runtime dichiarata in `pyproject.toml`. |
| Skip su Windows | **SKIPPED**: 6 permessi POSIX, 1 FIFO POSIX, 2 operazioni su file aperti non consentite, 1 nome con caratteri di controllo, 1 filesystem case-sensitive richiesto, 1 test Linux (`/proc/self/fd`) e 1 macOS (`F_GETPATH`). |
| CI F007 e suite native Linux/macOS | **NOT EXECUTED** in fase 2F. La lettura dei file di configurazione non dimostra compatibilità multipiattaforma. |

Tracciabilità: unità AST e coordinate Unicode, proprietà con seed fisso, budget e fallback (§11.7) sono coperti da `test_code_chunking.py`. I test end-to-end usano repository temporanei e confrontano lettura protetta e testo in memoria; includono dinieghi standard e personalizzati, symlink, UTF-8 e I/O simulato. Le junction Windows sono verificate nella suite F004 del reader protetto, non da un caso junction dedicato a F007; il test F007 di permesso negato non usa ACL reali. I criteri funzionali e le regressioni approvate sono coperti su Windows, senza prova esaustiva di tutti i rami. Su Linux/macOS restano da verificare i rispettivi backend degli handle, i permessi e il comportamento del filesystem.

`.github/workflows/ci.yml` configura `ubuntu-latest`, `windows-latest` e `macos-latest`, Python 3.13, uv 0.13.13, sync bloccata dal lockfile, controllo di indipendenza da Sertor, pytest e i due controlli Ruff. Si attiva per PR verso `main`, push a `main` o avvio manuale; un push al solo feature branch non basta. La configurazione è pronta senza modifiche: dopo revisione umana e pubblicazione autorizzata del ref, usare una PR verso `main` e verificare tutti e tre i job prima della chiusura di F007.
