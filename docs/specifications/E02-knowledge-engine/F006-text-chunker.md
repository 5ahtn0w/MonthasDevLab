# F006 — Text Chunker

> **Epic:** E02 — Knowledge Engine
> **Stato:** Implementata (Fasi 6B-6E); validazione Windows eseguita; Linux e macOS NOT EXECUTED (vedi §11)
> **Modulo primario:** `monthasdevmind.knowledge.chunking.text`
> **Versione specifica:** 1.5
> **Ultimo aggiornamento:** 2026-12-09

## 1. Obiettivo e risultato atteso

Suddividere testo in chunk sovrapposti, deterministici e tracciabili senza perdita di contenuto.

### Risultato osservabile

- `Chunk(chunk_id, source_file, ordinal, start_offset, end_offset, content, content_hash)`.
- Lista ordinata; testo vuoto -> lista vuota.

## 2. Stato, perimetro e dipendenze

### Stato

**IMPLEMENTATA** (Fasi 6B-6E, commit `ef7c5e7`, `cdeddd3`, `d45c14f`, `af80dac`). Il pacchetto `monthasdevmind.knowledge.chunking` esiste; `Chunk`, `TextChunker` (`chunk_text`, `chunk_file`) ed errori sono implementati e testati su Windows. Le decisioni D1-D10, X1-X5, C9-C11 ed E1 sono APPROVED (§5-bis). La verifica su Linux e macOS è **NOT EXECUTED**. Lo stato dettagliato è in §11.

### In scope

- Usare offset Python documentati come indici Unicode.
- Preferire confini newline/spazi entro una finestra, senza creare chunk vuoti.
- Garantire avanzamento anche con righe più lunghe del limite.
- Calcolare ID deterministico da sorgente normalizzata, offset e hash contenuto.
- La ricostruzione che elimina la sovrapposizione deve riprodurre il testo.
- Non superare `chunk_size` (D6: nessuna modalità di eccezione; solo chunking a caratteri).

### Fuori scope

- Comprendere sintassi del codice; responsabilità F007.

### Dipendenze

- [F003 — Content Reader](../E01-repository-intelligence/F003-content-reader.md)
- [F004 — File Filtering & Security](../E01-repository-intelligence/F004-file-filtering-security.md)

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

- Testo, percorso sorgente e parametri `chunk_size=1000`, `overlap=150`.
- Vincolo `chunk_size >= 2` e `0 <= overlap < chunk_size` (C9, APPROVED).

### Comportamenti obbligatori

- Usare offset Python documentati come indici Unicode.
- Preferire confini newline/spazi entro una finestra, senza creare chunk vuoti.
- Garantire avanzamento anche con righe più lunghe del limite.
- Calcolare ID deterministico da sorgente normalizzata, offset e hash contenuto.
- La ricostruzione che elimina la sovrapposizione deve riprodurre il testo.
- Non superare `chunk_size` (D6: nessuna modalità di eccezione; solo chunking a caratteri).

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Modulo e componenti

- Modulo primario: `monthasdevmind.knowledge.chunking.text`
- Componenti/API previsti: `TextChunker`, `Chunk`
- Le API pubbliche usano `pathlib.Path`, dataclass/enum e tipi di dominio invece di dizionari non tipizzati quando opportuno.
- I modelli serializzabili espongono una rappresentazione JSON-compatible versionata; i datetime sono UTC ISO-8601.
- Le dipendenze infrastrutturali sono iniettate tramite costruttore o factory per consentire test con fake.

### Contratto di output

- `Chunk(chunk_id, source_file, ordinal, start_offset, end_offset, content, content_hash)`.
- Lista ordinata; testo vuoto -> lista vuota.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Parametri invalidi -> `ValueError`.
- Percorso sorgente non normalizzato -> `ValueError` (D2: nessuna normalizzazione silenziosa).

- Le eccezioni di dominio non concatenano mai eccezioni tecniche che contengono percorsi o contenuto (D7, allineato alla decisione di sicurezza F005 5C-1); si conserva solo una categoria diagnostica sicura.
- Non usare `except Exception: pass`; ogni soppressione deve essere mirata, motivata e osservabile.
- Timeout, cancellation e indisponibilità devono avere stati distinti quando applicabili.

### Sicurezza e privacy

- Non loggare contenuto.
- Applicare F004 prima del chunking.

- Applicare least privilege, validare i confini del repository e usare default conservativi.
- Non registrare contenuto integrale, prompt, token, chiavi, `.env` o dati potenzialmente sensibili.
- Le operazioni mutanti richiedono policy F023 e, quando previsto, approvazione F036.

## 5-bis. Approved Architectural Decisions D1-D10, X1-X5, C9, C10, C11 and Contracts (Fasi 1.2-1.5, 2026-12-09)

**Stato:** D1-D10 (Fase 1.2), X1-X5 (Fase 1.3), C9, C10, E1 (Fase 1.4) e C11 (Fase 1.5) sono **APPROVED** da Hervé. Nessuna proposta aperta. Il codice è implementato (§11); i contratti seguenti sono quelli realizzati. Verificato sui sorgenti reali (branch `feature/F006`, HEAD `4292772`): `ContentReader(policy)` protetto (UTF-8, `newline=""`, fail-closed), `FileAccessPolicy`/`PolicyConfig`, `AccessDeniedError`, `ConfigurationError`, `normalize_relative_path` (pubblico in `changes.py`). Il pacchetto `chunking` non esiste. F001-F005 non vengono modificati.

### Decisioni approvate

| ID | Stato | Decisione |
|---|---|---|
| D1 | APPROVED | `chunk_file()` usa `ContentReader` con una `FileAccessPolicy` esplicita; mai il reader permissivo legacy. |
| D2 | APPROVED | `source_file` è una stringa POSIX relativa e normalizzata; nessuna normalizzazione silenziosa a NFC. |
| D3 | APPROVED | `MAX_INPUT_CHARS = 1_048_576`, `MAX_CHUNKS = 10_000`; limiti validati prima di allocare i chunk; `0 <= overlap < chunk_size`. |
| D4 | APPROVED | Chunking deterministico a caratteri; preferenza per confini newline, poi spazi, poi taglio netto; CRLF preservato; avanzamento garantito, nessun contenuto perso. |
| D5 | APPROVED | Input vuoto -> nessun chunk; input di soli spazi -> un chunk. |
| D6 | APPROVED | Solo chunking a caratteri in V1; nessun chunking a token. |
| D7 | APPROVED | Le eccezioni pubbliche non espongono contenuto, percorsi sensibili, eccezioni originali con contenuto né catene sensibili; si conservano categorie diagnostiche sicure. |
| D8 | APPROVED | Surrogati Unicode isolati rifiutati; gli offset contano code point Python; i BOM sono preservati. |
| D9 | APPROVED | Modelli `Chunk` immutabili, `repr=False` per `content`, invarianti validate in `__post_init__`. |
| D10 | APPROVED | SHA-256 sull'UTF-8 del contenuto; `chunk_id = "c1:" + SHA-256(JSON canonico {source_file, start_offset, end_offset, content_hash})`; senza `ordinal`; `schema_version=1` nella serializzazione. |

### Decisioni X1-X5 (Fase 1.3)

| ID | Stato | Decisione |
|---|---|---|
| X1 | APPROVED | Ricerca all'indietro deterministica del confine in una finestra `w = chunk_size // 4` (nessun parametro pubblico nuovo); avanzamento garantito; mai chunk vuoti. (Sostituisce la formula `min(...)` della v1.1: l'avanzamento è garantito dal limite inferiore `lo`, non dalla finestra.) |
| X2 | APPROVED | `ChunkingError(Exception)`; `ChunkingLimitError(ChunkingError, ValueError)` per i limiti; `ChunkSourceError(ChunkingError)` per i fallimenti di lettura in `chunk_file`. Parametri invalidi restano `ValueError`/`TypeError` semplici. Definite in `chunking/text.py`; nessun nuovo modulo. |
| X3 | APPROVED | `chunk_file()` richiede una `FileAccessPolicy` esplicita; senza policy -> `ConfigurationError` (esistente, `policy.py`), prima di qualunque accesso al file; mai il `ContentReader` permissivo. |
| X4 | APPROVED | `MAX_INPUT_CHARS = 1_048_576`, `MAX_CHUNKS = 10_000`, `MAX_OUTPUT_CHARS = 16_777_216` (somma di `end - start` di tutti i chunk). Limiti verificati nella pianificazione, prima di allocare la collezione dei `Chunk`. Pianificazione ed esecuzione usano la **stessa** funzione di scelta dei confini. Chiude il rischio di amplificazione D3-bis (C7). |
| X5 | APPROVED | Una sequenza `\r\n` non viene mai separata: né dal confine finale di un chunk né dall'inizio del chunk successivo. Il testo originale è preservato esattamente. Chiude il limite documentato della v1.1 (I9). |

### Decisioni C9, C10 e contratto delle categorie di errore (Fase 1.4)

| ID | Stato | Decisione |
|---|---|---|
| C9 | APPROVED | `chunk_size >= 2` e `0 <= overlap < chunk_size`; valori non validi rifiutati nel costruttore, prima di elaborare qualunque testo. |
| C10 | APPROVED | Avanzamento stretto garantito: per ogni chunk non finale `next_start > current_start`; con `overlap > 0`, `next_start < current_end`; con `overlap == 0`, `next_start == current_end`. Nessun ciclo infinito. Se il confine preferito viola queste invarianti si sceglie il prossimo confine valido o il taglio netto; i `\r\n` sono preservati. |
| E1 | APPROVED | Attributo `category` stabile e non sensibile su `ChunkingError` e sottoclassi; mai contenuto, percorsi sensibili, credenziali o messaggi originali non sicuri; nessuna catena di eccezioni non sicura. Valori esatti definiti nel contratto `TextChunker`. |

Derivazione di C10 sull'implementazione (C11, **APPROVED** in Fase 1.5): per soddisfare insieme C10, X5 e i limiti approvati, `s_next = end - o` esatto e un candidato `end` è accettabile solo se anche `end - o` è un confine valido. Per alcune combinazioni di parametri minuscoli e testo con `\r\n` densi nessuna scelta è possibile (es. `overlap = 1` e testo di soli `\r\n`: ogni `end` valido ha `end - 1` dentro un `\r\n`; oppure `chunk_size = overlap + 1` con `\r\n` a cavallo dell'unico `end`). Proposta: fail-closed con `ChunkingError(category="unsplittable_boundary")`, senza risultato parziale. Alternative scartate: spezzare `\r\n` (viola X5), spostare l'inizio di ±1 (viola C10 o l'overlap per `overlap = 1`), superare `chunk_size` (viola I5). Verificato con un prototipo temporaneo: con parametri di default o realistici (100/15, 40/10) su testi CRLF densi l'errore non si verifica.

Dettagli esecutivi: C11 è APPROVED (Fase 1.5); C9, C10 ed E1 sono APPROVED (Fase 1.4).

### Contratto `Chunk` (modulo `monthasdevmind.knowledge.chunking.text`)

`@dataclass(frozen=True)` con i campi, nell'ordine:

| Campo | Tipo | Vincoli (validati in `__post_init__`) |
|---|---|---|
| `chunk_id` | `str` | `c1:` + 64 esadecimali minuscoli; uguale al valore ricalcolato |
| `source_file` | `str` | `normalize_relative_path(x) == x` (POSIX relativo; niente `..`, backslash, NUL, assoluto) |
| `ordinal` | `int` | `>= 0`; `bool` rifiutato |
| `start_offset` | `int` | `>= 0` |
| `end_offset` | `int` | `> start_offset` |
| `content` | `str` | non vuoto; `len(content) == end_offset - start_offset`; codificabile in UTF-8 (nessun surrogato); `field(repr=False)` |
| `content_hash` | `str` | 64 esadecimali minuscoli; uguale a SHA-256(UTF-8 di `content`) |

- Tipi errati -> `TypeError`; valori non validi -> `ValueError`; i messaggi sono fissi e non contengono mai il contenuto o percorsi.
- `to_dict() -> dict[str, Any]`: JSON-compatibile, con chiavi `schema_version` (1), `chunk_id`, `source_file`, `ordinal`, `start_offset`, `end_offset`, `content`, `content_hash`. Contiene il contenuto: il chiamante non deve loggarlo. Non si fornisce `from_dict` in V1.
- Il `repr` non include `content`; `str()` coincide con il `repr` della dataclass.
- **ID:** `payload = {"content_hash", "end_offset", "source_file", "start_offset"}`; `json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)` codificato in ASCII; `chunk_id = "c1:" + sha256(...).hexdigest()`. L'ID non dipende da `ordinal` né dai parametri di chunking, né da `collected_at` o dall'orologio.

### Contratto `TextChunker`

- Costanti pubbliche (X4): `MAX_INPUT_CHARS = 1_048_576`, `MAX_CHUNKS = 10_000`, `MAX_OUTPUT_CHARS = 16_777_216`. Un valore pari al limite è ammesso; superarlo di 1 è un errore.
- Errori (X2, contratto delle categorie), definiti in `chunking/text.py`: `ChunkingError(Exception)`; `ChunkingLimitError(ChunkingError, ValueError)`; `ChunkSourceError(ChunkingError)`.
  - Costruttore: `ChunkingError(category: str)` (idem per le sottoclassi); `category` è un attributo di sola lettura `str`. Il messaggio è fisso: `"Chunking failed: <category>"`; `str()` e `repr()` non contengono altro. Una categoria non ammessa per la classe -> `ValueError` a messaggio fisso (errore di programmazione).
  - Categorie stabili (parte del contratto pubblico; cambiarle è una modifica incompatibile): `ChunkingError`: `"unsplittable_boundary"`; `ChunkingLimitError`: `"input_too_large"` (`MAX_INPUT_CHARS`), `"too_many_chunks"` (`MAX_CHUNKS`), `"output_too_large"` (`MAX_OUTPUT_CHARS`); `ChunkSourceError`: `"file_not_found"` (`FileNotFoundError`), `"not_a_file"` (`IsADirectoryError`, `NotADirectoryError`), `"permission_denied"` (`PermissionError`), `"decode_error"` (`UnicodeDecodeError`), `"io_error"` (ogni altro `OSError`).
  - Le categorie sono letterali fissi: mai derivate da messaggi di eccezioni originali, mai con contenuto, percorsi, credenziali o numeri dipendenti dal contenuto. Nessuna eccezione è sollevata con `__cause__`/`__context__` (anche `__suppress_context__` irrilevante): l'eccezione originale non è né concatenata né conservata. `AccessDeniedError` (F004) passa invariata con il proprio codice motivo; `ValueError`/`TypeError` dei parametri restano semplici e senza `category`.
- `TextChunker(chunk_size: int = 1000, overlap: int = 150, *, policy: FileAccessPolicy | None = None)`
  - Parametri non `int` (anche `bool`) -> `TypeError`; `chunk_size < 2` (C9), `overlap < 0` o `overlap >= chunk_size` -> `ValueError`; `policy` non `None` né `FileAccessPolicy` -> `TypeError`.
  - Nessun I/O, nessuno stato mutabile dopo la costruzione, nessun side effect all'import.
- `chunk_text(self, text: str, source_file: str) -> list[Chunk]` — implementazione: solo `str` (deviazione A in §11; la firma originale ammetteva anche `PurePath`).
  - Funzione pura. Ordine dei controlli (tutti prima di creare qualunque `Chunk`): tipi (`text` deve essere `str`, altrimenti `TypeError`) -> `source_file` (D2) -> `len(text) <= MAX_INPUT_CHARS` (`ChunkingLimitError`, `category="input_too_large"`) -> assenza di surrogati isolati (`ValueError`, D8) -> fase di **pianificazione** che calcola solo le coppie `(start, end)` con la stessa funzione di scelta dei confini usata dall'esecuzione, e interrompe con `ChunkingLimitError` (`too_many_chunks` o `output_too_large`) appena il numero supera `MAX_CHUNKS` o la somma di `end - start` supera `MAX_OUTPUT_CHARS` (X4; senza accumulare altro) -> materializzazione dei `Chunk` dal piano, senza ricalcolare i confini.
  - `text == ""` -> `[]`. Altrimenti almeno un chunk, ordinato per `ordinal` crescente (da 0, senza buchi).
- `chunk_file(self, path: Path) -> list[Chunk]` (D1)
  - Senza `policy` -> `ConfigurationError` (X3), prima di qualunque accesso al file; mai fallback al reader permissivo.
  - `source_file`: `path` relativo è usato come tale (la policy lo risolve sotto la radice); `path` assoluto è reso relativo a `policy.config.root` con `relative_to` lessicale; se impossibile o se il risultato non è un percorso normalizzato valido -> `ValueError` a messaggio fisso (senza percorso).
  - La lettura avviene solo con `ContentReader(policy).read(...)`: F004 si applica prima del chunking. Il reader permissivo (`ContentReader()` senza policy) non è mai usato.
  - `AccessDeniedError` (F004; il messaggio contiene solo il codice motivo) si propaga invariato. Gli altri errori di lettura (`FileNotFoundError`, `IsADirectoryError`, `PermissionError`, `UnicodeDecodeError`, altri `OSError`) diventano `ChunkSourceError` con la sola `category` stabile (tabella sopra), sollevati **fuori** dal blocco `except` (nessun `__cause__` né `__context__`). Le eccezioni inattese non sono soppresse.
  - Il testo letto è poi passato a `chunk_text` con le stesse garanzie.

### Algoritmo e invarianti (D4, D5, D6, D8)

Sia `n = len(text)`, `c = chunk_size`, `o = overlap`, `w = c // 4` (X1). Un indice `p` (`0 < p < n`) è un **confine valido** se non vale `text[p-1] == "\r" and text[p] == "\n"` (X5); `0` e `n` sono sempre validi.

- **Funzione unica di scelta `plan_next(text, s)`** (usata identica da pianificazione ed esecuzione; `s` è l'inizio del chunk corrente, `0` per il primo; `lo = s + o + 1`):
  1. `hi = min(s + c, n)`. Se `hi == n`, `end = n` (ultimo chunk).
  2. Altrimenti un indice `p` è **accettabile** se `lo <= p <= hi`, `p` è un confine valido **e** `p - o` è un confine valido (inizio successivo `p - o`, X5; per `o = 0` coincide con `p`). Si cerca la `p` accettabile più grande in `[max(lo, hi - w), hi]` con `text[p-1] == "\n"`; se assente, con `text[p-1].isspace()`; se assente, si scende da `hi` a `lo` e si prende la prima `p` accettabile (taglio netto o «prossimo confine valido»).
  3. Se nessuna `p` è accettabile, `chunk_text` solleva `ChunkingError` con `category="unsplittable_boundary"` (C11, APPROVED): nessun `\r\n` viene spezzato, `chunk_size` non è violato, l'overlap non è ridotto, nessuna invariante C10 è violata e nessun risultato parziale è restituito. L'errore è deterministico: stesso input e stessi parametri producono sempre lo stesso errore nello stesso punto della pianificazione (prima della materializzazione).
  4. Il chunk è `text[s:end]`; l'inizio successivo è **sempre** `s_next = end - o` (nessuno spostamento dell'inizio).
- Ci si ferma quando `end == n`. `lo = s + o + 1` garantisce `end - o >= s + 1` (C10) e almeno 1 carattere nuovo per chunk (mai chunk vuoti).
- Il costo è limitato: ogni chunk esamina al più `c` posizioni, il totale è limitato da `MAX_CHUNKS`, `MAX_OUTPUT_CHARS` e `MAX_INPUT_CHARS`; il caso `unsplittable_boundary` termina subito.

Invarianti (tutte verificabili da test):
- **I1** `text == ""` -> `[]`; un testo di soli spazi o newline (D5) -> almeno un chunk (copertura completa).
- **I2** Per ogni chunk: `0 <= start < end <= n` e `content == text[start:end]`; gli offset sono indici di code point (D8).
- **I3** Il primo chunk ha `start == 0` e l'ultimo `end == n`; nessun chunk successivo a quello con `end == n`.
- **I4 (C10, avanzamento stretto)** Per ogni chunk non finale: `start[i+1] > start[i]` e `end[i+1] > end[i]`; se `o > 0`, `start[i+1] < end[i]`; se `o == 0`, `start[i+1] == end[i]`; in ogni caso `start[i+1] == end[i] - o`. Il numero di iterazioni è limitato da `n` (ogni iterazione avanza `start` di almeno 1): nessun ciclo infinito possibile.
- **I5** `len(content) <= c` per ogni chunk (D6: nessuna modalità di eccezione).
- **I6** Ricostruzione: `text == c0.content + Σ_{i>=1} c_i.content[o:]`; nessun contenuto perso o duplicato oltre all'overlap.
- **I7** Determinismo: stesso `text`, stessi parametri e stesso `source_file` -> stessa lista (o stesso errore), stessi ID e offset, indipendentemente da orologio, piattaforma o ordine di esecuzione. Il piano e la materializzazione coincidono per costruzione.
- **I8** Se un chunk (non l'ultimo) termina prima di `start + c`, termina dopo un `"\n"` o dopo un carattere `isspace()` (con priorità al newline) oppure è un taglio netto/prossimo confine valido; la scelta è la posizione accettabile più alta.
- **I9 (CRLF, X5, C10, C11):** nessuna traduzione dei newline in nessun punto (offset sul testo decodificato con `newline=""`); **nessun** `end[i]` e **nessun** `start[i]` cade tra `\r` e `\n`; ogni `\r\n` compare intero in almeno un chunk; se i vincoli non sono soddisfacibili si fallisce con C11, non si spezza.
- **I12 (C11, fail-closed):** `chunk_text` restituisce o una lista completa che soddisfa I1-I11, oppure solleva `ChunkingError(category="unsplittable_boundary")`; non esiste un risultato parziale né un chunk emesso prima dell'errore. Il messaggio e la catena non contengono il testo. Il numero di iterazioni è limitato da `n` (C10), quindi non esistono cicli infiniti anche nei casi insoddisfacibili.
- **I13 (determinismo di C11):** per `(text, chunk_size, overlap)` il risultato, incluso l'errore, è identico tra esecuzioni e piattaforme; `unsplittable_boundary` non dipende dall'ordine di scelta dei candidati, che è fisso.
- **I10** Nessuna normalizzazione del testo (né NFC né altro); il BOM (U+FEFF) è un carattere come gli altri, preservato nella posizione originale; nessuna protezione dei grapheme (sequenze combinanti possono essere separate: limite documentato).
- **I11** Nessuna dipendenza esterna, nessuna rete, nessun logging o stampa del contenuto o dei percorsi.

### Test obbligatori (6B-6E; IMPLEMENTATI e verificati su Windows)

- **Modello:** costruzione valida; ogni vincolo violato (tipi, `bool`, offset, hash, ID, `source_file` non normalizzato/assoluto/con backslash, surrogati, contenuto vuoto); immutabilità; `repr` senza contenuto; `to_dict` con `schema_version=1` e round-trip dei valori; ID indipendente da `ordinal`; hash noto di riferimento (vettori fissi); stabilità dell'ID tra esecuzioni.
- **Algoritmo:** testo vuoto, di 1 carattere, esattamente `chunk_size`, `chunk_size + 1`; soli spazi, soli newline, soli `"\r\n"`; `overlap = 0` e `overlap = chunk_size - 1` (avanzamento a passo 1, completa e terminazione); `chunk_size = 2` (minimo) e `chunk_size = 1`/`0`/negativo rifiutati nel costruttore prima di qualunque testo (C9); riga lunga senza spazi; preferenza newline > spazio > taglio netto; finestra `c // 4` (confine appena dentro e appena fuori dalla finestra, `c < 4` -> solo taglio netto); **C10:** per ogni coppia di chunk consecutivi `start[i+1] > start[i]`, `start[i+1] == end[i] - o`, `start[i+1] < end[i]` se `o > 0`, `start[i+1] == end[i]` se `o == 0`, `end` strettamente crescente; terminazione con tutte le combinazioni `c in 2..8`, `o in 0..c-1` su testi di lunghezza 1..40 (nessun ciclo infinito: test con limite di iterazioni); preferenza del confine «prossimo valido» quando quello preferito violerebbe C10; **CRLF (X5):** `\r\n` a cavallo del taglio, a cavallo dell'inizio successivo (`end - o`), testo di soli `"\r\n"`, `\r\n` in posizione `hi - 1`/`hi`, verifica che nessun `start`/`end` cada tra `\r` e `\n` e che ogni `\r\n` compaia intero in un chunk; **C11 (APPROVED):** casi insoddisfacibili obbligatori: `chunk_size=2, overlap=1` su testo di `"\r\n"` ripetuti; `chunk_size` minimo (2) con overlap vicino a `chunk_size` (es. `chunk_size - 1`) su CRLF densi; testo CRLF/LF misto; ogni caso deve dare `ChunkingError` con `category == "unsplittable_boundary"` e nessuna lista (nessun risultato parziale), nessun `\r\n` spezzato, nessun `chunk_size` violato, overlap non ridotto; i casi risolvibili con gli stessi parametri (es. testo senza `\r\n` o con `\n` isolati) producono chunk validi; classificazione deterministica (stesso errore ripetuto N volte e tra esecuzioni diverse); terminazione con limite di iterazioni in ogni caso; parametri di default (1000/150) e realistici su testi CRLF densi non falliscono mai; `\r`/`\n` isolati trattati come caratteri normali; ricostruzione I6 con testo CRLF reale; `\r` e `\n` isolati trattati come caratteri normali; tabulazioni e spazi Unicode; Unicode multibyte e non-BMP, combinanti, BOM; nessun chunk ridondante finale; proprietà I1-I9 su testi casuali (alfabeto con `\r`, `\n`, spazi e caratteri non ASCII) con `random.Random(seed)` (senza nuove dipendenze) e su un insieme fisso di casi limite; equivalenza piano/esecuzione (stesse coppie `(start, end)`).
- **Categorie di errore (E1):** per ogni classe e ogni categoria della tabella: tipo, `category` esatta, messaggio esatto `"Chunking failed: <category>"`, `str`/`repr` senza altro; `category` di sola lettura; categoria non ammessa -> `ValueError`; mappatura `FileNotFoundError`/`IsADirectoryError`/`NotADirectoryError`/`PermissionError`/`UnicodeDecodeError`/altro `OSError` verificata con eccezioni simulate il cui messaggio contiene un percorso assoluto e un segreto sentinella: nessuna traccia in `str`, `repr`, `category`, `args`, catena (`__cause__`/`__context__` nulli) e traceback formattato; `ChunkingLimitError` è anche `ValueError` e `ChunkingError`; `AccessDeniedError` passa invariata.
- **Limiti (D3, X4):** `MAX_INPUT_CHARS` esatto e +1; `MAX_CHUNKS` esatto e +1; `MAX_OUTPUT_CHARS` esatto e +1 (somma di `end - start`); caso di amplificazione (input vicino a 1 MiB, `chunk_size` ≈ 500_000, `overlap = chunk_size - 50`) rifiutato con `ChunkingLimitError`; i limiti sono verificati prima di creare i `Chunk` (spia sul costruttore: nessuna istanza creata quando si supera un limite) e senza allocare la collezione completa; `ChunkingLimitError` è anche `ValueError` e `ChunkingError`; messaggio e `category` senza contenuto; `overlap` e `chunk_size` non validi.
- **Unicode (D8):** surrogati isolati rifiutati con messaggio senza contenuto; testo con `U+FFFD` accettato; nessuna normalizzazione NFC/NFD; offset in code point.
- **File (D1, D7, X2, X3):** `chunk_file` senza policy -> `ConfigurationError` senza accessi (spia: nessun `ContentReader` istanziato, nemmeno permissivo); `.env`/file sensibili, link esterni, file binario, file troppo grande, UTF-8 non valido, file inesistente, directory, permesso negato -> errori sicuri; `__cause__`/`__context__` nulli per i `ChunkSourceError`; nessun percorso assoluto né contenuto in `str`, `repr`, catene e traceback formattati; il reader permissivo non è mai istanziato (spia); CRLF di un file reale preservato negli offset; `source_file` corretto per percorso assoluto e relativo e rifiuto di quelli fuori radice.
- **Sicurezza e regressione:** nessun side effect all'import; nessun file scritto; nessun riferimento a Sertor; suite F001-F005 invariata.
- **Multipiattaforma:** il nucleo puro non dipende dalla piattaforma; i test di `chunk_file` usano `tmp_path` e skip con motivo esplicito per symlink, junction e nomi Unicode. Windows: da eseguire; Linux e macOS: **NOT EXECUTED** finché la CI non gira sul branch (CC5 di F005). Non si dichiara compatibilità senza esecuzione.

### Risoluzioni delle contraddizioni della specifica v1.0

| ID | Contraddizione | Risoluzione |
|---|---|---|
| C1 | §5 imponeva l'exception chaining; la decisione di sicurezza F005 5C-1 lo vieta per eccezioni con percorsi/contenuto | D7: nessun chaining di eccezioni tecniche; categoria sicura nel messaggio; §5 allineato |
| C2 | "normalizzazione o errore coerente" per il percorso sorgente | D2: errore `ValueError`, nessuna normalizzazione silenziosa |
| C3 | "salvo modalità esplicitamente documentata" per `chunk_size` | D6: nessuna modalità di eccezione; §2, §3 e §9 allineati |
| C4 | §8 citava `ruff check src tests`, ma la cartella `tests` di root non esiste (i test sono in `src/monthasdevmind/tests`) | Comandi allineati alla CI: `ruff check src`, `ruff format --check src` |
| C5 | "senza creare chunk vuoti" ambiguo | D5: vuoto = lunghezza 0; solo `""` produce `[]` |
| C6 | "finestra" dei confini non definita | X1 (APPROVED): `c // 4` |
| C7 | `MAX_CHUNKS` non basta a limitare l'output | X4 (APPROVED): `MAX_OUTPUT_CHARS` |
| C8 | F007 prevede un contratto `Chunk` con campi simbolo | Rinviato a F007; nessun re-export in `chunking/__init__.py` (D9) |
| C9 | X5 (mai spezzare `\r\n`) è incompatibile con `chunk_size = 1` e con il vincolo della v1.1 `chunk_size > 0` | APPROVED (Fase 1.4): `chunk_size >= 2`, `ValueError` altrimenti |
| C10 | X5 sull'inizio successivo e l'avanzamento stretto non erano formalizzati (v1.2 proponeva spostamenti dell'inizio e `max(0, ...)`, che violavano `next_start < current_end` per `overlap = 1` e consentivano `next_start == current_start`) | APPROVED (Fase 1.4): avanzamento stretto (I4); `lo = s + o + 1`, `s_next = end - o` esatto, candidati con inizio valido; nessuno spostamento dell'inizio; `max(0, ...)` non più necessario. Verificato con un prototipo temporaneo (300.000 testi casuali con `\r`, `\n`, spazi, `c` in 2..9, `o` in 0..c-1): I2-I6, I9 e C10 rispettati; il prototipo non è codice del progetto |
| C11 | APPROVED (Fase 1.5): quando `chunk_size`, `overlap` e la preservazione dei `\r\n` non sono soddisfacibili insieme, `ChunkingError(category="unsplittable_boundary")`. Mai violare `chunk_size`, mai ridurre l'overlap in silenzio, mai spezzare un `\r\n`, mai restituire una collezione parziale, mai ciclo infinito; errore deterministico e senza contenuto nel messaggio o nella catena |

### Rischi residui

- Nessun rischio di contraddizione aperto nel contratto di chunking dopo C11; restano i rischi di implementazione (test di proprietà e C11 con parametri estremi) da verificare in 6B-6E.
- Separazione di sequenze combinanti/grapheme (I10): limite documentato (CRLF ora non più).
- Nomi NFD in `source_file`: l'ID dipende dalla forma del nome; nessuna normalizzazione (D2).
- TOCTOU della lettura e `config.root` lessicale in `chunk_file` (F004/F003 invariati).
- Linux/macOS NOT EXECUTED.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [ ] Testo vuoto, corto, esattamente al limite e oltre il limite.
- [ ] Overlap zero e massimo valido.
- [ ] Righe molto lunghe e Unicode multibyte.
- [ ] Determinismo di ID e offset.
- [ ] Proprietà di ricostruzione senza perdita.
- [ ] Test di regressione delle feature dipendenti direttamente interessate.
- [ ] Test con filesystem/clock/processi/provider sostituiti da fixture o fake: nessun accesso esterno non deterministico.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [x] Ogni chunk ha offset validi e ID stabile. (VERIFIED: test Chunk e proprietà, Windows)
- [x] Copertura del testo completa. (VERIFIED: ricostruzione I6 nei test di proprietà)
- [x] Parametri non validi (C9) rifiutati nel costruttore prima di elaborare il testo. (VERIFIED)
- [x] Avanzamento stretto (C10) e terminazione garantiti per ogni input accettato. (VERIFIED: test di proprietà e limite di iterazioni per costruzione)
- [x] Casi insoddisfacibili (C11) producono esclusivamente `ChunkingError` con `category == "unsplittable_boundary"`, senza risultati parziali, senza violare `chunk_size`, senza ridurre l'overlap, senza spezzare `\r\n`. (VERIFIED: confronto con oracolo esaustivo)
- [x] Le categorie di errore sono stabili e il messaggio non contiene contenuto né percorsi (E1). (VERIFIED: test di privacy)
- [x] pytest e Ruff passano. (VERIFIED su Windows; Linux/macOS NOT EXECUTED)
- [x] Le API pubbliche sono tipizzate e documentate; non restano segnaposto incompleti o branch non testati introdotti dalla feature. (VERIFIED: nessun segnaposto in text.py)
- [x] Non sono introdotti riferimenti runtime a Sertor né file locali/sensibili nel repository. (VERIFIED: find_spec('sertor_core') None; nessun file sensibile)
- [x] La documentazione della feature e gli eventuali esempi corrispondono al comportamento verificato. (VERIFIED: §11)


### Definition of Done

- [x] Implementazione limitata al perimetro approvato. (VERIFIED: nessuna modifica a F001-F005)
- [x] Test nuovi e di regressione verdi. (VERIFIED su Windows: 868 passed, 7 skipped)
- [x] Ruff senza errori sui file modificati. (VERIFIED: ruff check src e format --check src)
- [x] Contratti, errori e scelte progettuali documentati. (VERIFIED: §11)
- [ ] Nessun file generato, database locale, segreto o traccia di Sertor incluso nel commit. (DA VERIFICARE al momento del commit da parte di Hervé)
- [x] Diff revisionato; risultati dei comandi riportati con exit code. (VERIFIED: §11 e log)
- [x] Nessun commit o push eseguito senza approvazione di Hervé. (VERIFIED)

## 8. Verifiche obbligatorie

Eseguire dalla root del repository:

```powershell
uv run pytest -q
uv run ruff check src
uv run ruff format --check src
git status --short
git diff --check
```

Se la suite completa non è eseguibile, eseguire almeno i test mirati e dichiarare esplicitamente cosa non è stato verificato. Non scrivere “tutto passa” senza riportare i comandi eseguiti e i relativi exit code.

## 9. Prompt operativo per GitHub Copilot Agent

```text
Implementa la feature F006 — Text Chunker di MonthasDevMind.

CONTESTO
- Epic: E02 — Knowledge Engine
- Modulo primario: monthasdevmind.knowledge.chunking.text
- Dipendenze funzionali: F003, F004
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
1. Usare offset Python documentati come indici Unicode.
2. Preferire confini newline/spazi entro una finestra, senza creare chunk vuoti.
3. Garantire avanzamento anche con righe più lunghe del limite.
4. Calcolare ID deterministico da sorgente normalizzata, offset e hash contenuto.
5. La ricostruzione che elimina la sovrapposizione deve riprodurre il testo.
6. Non superare `chunk_size` (nessuna modalità di eccezione).

TEST MINIMI
- Testo vuoto, corto, esattamente al limite e oltre il limite.
- Overlap zero e massimo valido.
- Righe molto lunghe e Unicode multibyte.
- Determinismo di ID e offset.
- Proprietà di ricostruzione senza perdita.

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
| 2026-12-09 | 1.1 | Decisioni D1-D10 approvate (Fase 1.2) | Aggiunta §5-bis: D1-D10 APPROVED, contratti `Chunk`/`TextChunker`, invarianti, test obbligatori, risoluzione delle contraddizioni C1-C8 e dettagli X1-X5 PROPOSED (X4 richiede approvazione). Allineati §2, §3, §5, §8 e §9. Solo documentazione. |
| 2026-12-09 | 1.2 | Decisioni X1-X5 approvate (Fase 1.3) | §5-bis: X1-X5 APPROVED; `MAX_OUTPUT_CHARS` (X4) chiude D3-bis; algoritmo con funzione unica di scelta per pianificazione ed esecuzione; CRLF mai spezzato né a fine né a inizio chunk (X5); invarianti I3-I9 riformulate; gerarchia errori X2; test obbligatori estesi; nuove contraddizioni C9 (`chunk_size >= 2`) e C10 PROPOSED. Solo documentazione. |
| 2026-12-09 | 1.3 | C9, C10 ed E1 approvate (Fase 1.4) | §5-bis: C9, C10 ed E1 APPROVED; avanzamento stretto (I4) con `s_next = end - o` esatto e candidati con inizio valido; contratto `category` stabile; C11 PROPOSED. Solo documentazione. |
| 2026-12-09 | 1.5 | Implementazione e documentazione finale (Fase 6F) | Stato portato a IMPLEMENTATA: §2, §5-bis, §7 e §11 allineati al codice e ai test reali (Windows). Nessuna decisione approvata modificata. Linux e macOS NOT EXECUTED. Solo documentazione: nessuna modifica al codice o ai test. |
 §5-bis: C11 APPROVED; invarianti I12 (fail-closed, nessun parziale) e I13 (determinismo) aggiunte; test C11 obbligatori; criteri di accettazione §7 aggiornati; nessuna contraddizione aperta. Solo documentazione. | §5-bis: C9, C10 ed E1 APPROVED; avanzamento stretto (I4) con `s_next = end - o` esatto e candidati con inizio valido (sostituisce spostamenti/`max(0, ...)` della v1.2); contratto `category` con categorie stabili per `ChunkingError`, `ChunkingLimitError`, `ChunkSourceError`; test obbligatori estesi; nuova C11 (`unsplittable_boundary`) PROPOSED. Solo documentazione. |

## 11. Esito implementazione (Fase 6F, 2026-12-09)

Commit di riferimento: `ef7c5e7` (modello), `cdeddd3` (algoritmo), `d45c14f` (chunk_file), `af80dac` (test). HEAD al momento della verifica: `af80dac`.

### 11.1 Stato

| Voce | Stato | Nota |
|---|---|---|
| Modello `Chunk` e gerarchia di errori | IMPLEMENTED, VERIFIED | Windows. |
| `TextChunker.chunk_text` (algoritmo D4, X1-X5, C9-C11) | IMPLEMENTED, VERIFIED | Confronto con oracolo esaustivo. |
| `TextChunker.chunk_file` con F003/F004 | IMPLEMENTED, VERIFIED | Windows. |
| Test di proprietà, confini, Unicode, limiti, privacy | IMPLEMENTED, VERIFIED | Windows: 177 test nel modulo. |
| Esecuzione su Linux | NOT VERIFIED | Nessuna CI eseguita sul branch. |
| Esecuzione su macOS | NOT VERIFIED | Nessuna CI eseguita sul branch. |
| Riferimenti Windows reparse point (junction) per F006 | NOT VERIFIED | Coperti solo indirettamente da F003/F004. |
| Strategia a token | DEFERRED | Fuori da V1 (D6). |
| `from_dict` / deserializzazione di `Chunk` | DEFERRED | Non prevista in V1; il test "schema_version non valido" non è applicabile (vedi 11.7). |
| Chunking dei grafemi | DEFERRED | Fuori da V1 (I10). |
| `Chunk` condiviso con F007 (campi simbolo) | DEFERRED | Vedi C8. |

### 11.2 Inventario API pubbliche

Modulo `monthasdevmind.knowledge.chunking.text`:

- Costanti: `CHUNK_SCHEMA_VERSION = 1`, `MAX_INPUT_CHARS = 1_048_576`, `MAX_CHUNKS = 10_000`, `MAX_OUTPUT_CHARS = 16_777_216`.
- `Chunk` (`@dataclass(frozen=True, slots=True)`): campi `chunk_id`, `source_file`, `ordinal`, `start_offset`, `end_offset`, `content` (`repr=False`), `content_hash`. Validazione in `__post_init__`. Metodo `to_dict() -> dict[str, Any]` con `schema_version`, `chunk_id`, `source_file`, `ordinal`, `start_offset`, `end_offset`, `content`, `content_hash`.
- `ChunkingError(category: str)`: base, categoria `unsplittable_boundary`. Proprietà di sola lettura `category`. Messaggio fisso `Chunking failed: <category>`.
- `ChunkingLimitError(ChunkingError, ValueError)`: `input_too_large`, `too_many_chunks`, `output_too_large`.
- `ChunkSourceError(ChunkingError)`: `file_not_found`, `not_a_file`, `permission_denied`, `decode_error`, `io_error`.
- `TextChunker(chunk_size: int = 1000, overlap: int = 150, *, policy: FileAccessPolicy | None = None)`:
  - `chunk_text(text: str, source_file: str) -> list[Chunk]`.
  - `chunk_file(path: Path) -> list[Chunk]`.

Modulo `monthasdevmind.knowledge.chunking`: `__init__.py` vuoto, nessun re-export. Le funzioni `_select_end`, `_plan_boundaries`, `_build_chunk`, `_read_protected` e `_relative_source` sono private.

### 11.3 Allineamento alle decisioni approvate

- D1-D10, X1-X5, C9-C11 ed E1 sono rispettati dal codice e dai test (§5-bis).
- Nessuna decisione approvata è stata modificata.
- Contraddizioni: nessuna aperta sul contratto di chunking. Il finding L1 riguarda il caso dei percorsi (vedi 11.7).

### 11.4 Deviazioni documentate dall'implementazione

- **A.** `source_file` accetta solo `str`. Un `PurePath` produce `TypeError`. La firma v1.4 ammetteva `str | PurePath`.
- **B.** `policy` è opzionale per `chunk_text()`. Per `chunk_file()` è obbligatoria: senza policy si ha `ConfigurationError` prima di qualunque accesso.
- **C.** Quando F004 nega il file prima della lettura, `AccessDeniedError` ha precedenza. Vale per `.env`, file esterni, symlink rotti, directory, file mancanti, binari, contenuto con NUL e file oltre il limite.
- **D.** `FileNotFoundError` e `IsADirectoryError` diventano `ChunkSourceError` (`file_not_found`, `not_a_file`) solo se sollevati durante una lettura già autorizzata da F004. Il caso normale è coperto da F004; il percorso di `ChunkSourceError` è raggiungibile solo in race.
- **E.** La sensibilità al caso dei nomi segue il filesystem nativo in V1 (vedi finding L1).

### 11.5 Algoritmo e confini

- Finestra di ricerca `chunk_size // 4` (X1). Preferenza: newline, poi spazio, poi il confine valido più vicino al limite superiore.
- Un confine è accettabile se non cade tra `\r` e `\n` e se anche l'inizio successivo `end - overlap` non cade tra `\r` e `\n` (X5, C10).
- Se nessun confine è accettabile, `ChunkingError("unsplittable_boundary")` (C11). Non viene restituito nessun risultato parziale.
- `start` successivo = `end - overlap` esatto, senza spostamenti (C10: avanzamento stretto).
- Pianificazione ed esecuzione usano la stessa funzione `_select_end`.
- Gli offset contano code point Python. Nessuna normalizzazione Unicode; il BOM è preservato.
- Il chunk vuoto non viene mai prodotto: `lo = start + overlap + 1` garantisce almeno un carattere nuovo.

### 11.6 Sicurezza e privacy

- `chunk_file()` richiede una `FileAccessPolicy` esplicita. Non esiste nessun fallback al `ContentReader` permissivo.
- La lettura passa solo da `ContentReader(policy=...)`, quindi dai controlli F004: confinamento nella root, symlink esterni e rotti negati, file sensibili esclusi, binari rifiutati, dimensione massima applicata.
- Il percorso relativo alla root viene derivato lessicalmente. Fuori dalla root, traversal o percorso non normalizzato producono `ValueError` a messaggio fisso.
- Il reader riceve sempre un percorso assoluto costruito sotto la root.
- Errori di sorgente: categorie stabili, nessun `__cause__` né `__context__`, nessun byte o contenuto nel messaggio. `UnicodeDecodeError` non viene esposto.
- Il codice non scrive file, non logga contenuti e non modifica la sorgente (verificato in test).
- `Chunk.repr` e `str()` non contengono il contenuto.

### 11.7 Rischi residui e limiti noti

- **TOCTOU** tra valutazione della policy e lettura, già noto da F003/F004.
- **Reparse point Windows** (junction): non verificati per F006.
- **Differenze di filesystem Unicode**: NFC e NFD sono trattati come stringhe distinte; il comportamento di macOS (HFS/APFS) per i nomi NFD non è verificato.
- **Sensibilità al caso (finding L1, LOW)**: su Windows `relative_to` ignora il caso e accetta un percorso assoluto con maiuscole diverse sotto la root; su Linux viene rifiutato con `ValueError`. Non è un bypass, perché F004 valuta il percorso reale. Correzione proposta (normcase) non applicata: richiede approvazione.
- **Grafemi**: nessuna garanzia che i cluster Unicode restino integri (V1).
- **Output e complessità**: l'overlap alto può amplificare l'output; i limiti lo bloccano prima dell'allocazione dei `Chunk`. Non esiste una dimostrazione formale di complessità: i tempi misurati su Windows sono solo indicativi.
- **Chunk insoddisfacibili**: alcune combinazioni CRLF/overlap sono matematicamente impossibili; C11 le segnala. Un oracolo esaustivo conferma che nei casi testati l'errore compare solo in quei casi.
- **"schema_version non valido"**: non è testabile su `Chunk` perché la spec non prevede deserializzazione in V1.
- **Test di directory e file mancanti**: su Windows producono `AccessDeniedError` (`not_regular_file`, `not_found`). Il comportamento su Linux non è verificato.

### 11.8 Test (Windows, eseguiti)

- Modulo `test_chunking_text.py`: 177 test (collezione verificata con pytest).
- Test di proprietà deterministici con seed fissi (`random.Random`), nessuna dipendenza nuova.
- Oracolo esaustivo per C11 su 1.200 casi casuali più la matrice di confini (11 testi × `chunk_size` in {2, 3, 4, 7} × overlap in {0, 1, c−1}).
- Skip nel modulo F006: nessuno sull'host Windows. Gli skip condizionali (symlink, nomi Unicode) hanno motivo esplicito.
- Skip complessivi della suite: 7, tutti preesistenti in F001-F005 (symlink, junction, named pipe, permessi POSIX, case sensitivity, Linux/macOS-only).

Discrepanza di conteggio risolta: il file di test a `d45c14f` raccoglie 115 test (non 112 come riportato in 6D). A `af80dac` ne raccoglie 177. La suite passa da 806 a 868 passed perché 6E ha aggiunto 62 test. Il delta di 6E era +62, non +65 come riportato in precedenza.

### 11.9 Compatibilità CI

Il workflow `.github/workflows/ci.yml` esegue su `ubuntu-latest`, `windows-latest` e `macos-latest`, con Python 3.13, `uv` 0.13.13, `uv sync --locked`, il controllo di indipendenza da Sertor, `uv run pytest -q`, `uv run ruff check src` e `uv run ruff format --check src`. Si attiva su pull request verso `main`, push su `main` e `workflow_dispatch`.

- Locale (Windows): `uv sync --locked` exit 0; controllo `sertor_core` assente exit 0.
- Linux e macOS: **NOT EXECUTED**. Il branch non è ancora in una pull request verso `main`, quindi la CI non è stata eseguita.

### 11.10 Verifiche eseguite in questa fase (exit code reali)

- `uv run pytest -q`: exit 0. 868 passed, 7 skipped (preesistenti), 16.8 s.
- `uv run ruff check src`: exit 0.
- `uv run ruff format --check src`: exit 0 (32 file).
- `git diff --check`: exit 0.
- `git status --short`: solo `M` su questa spec e sul manifest.

Piattaforma: Windows (locale). Linux e macOS: NOT EXECUTED.

### 11.11 Approvazione

Questa sezione documenta lo stato reale al commit `af80dac`. L'approvazione finale spetta a Hervé. Il commit va eseguito da Hervé, non dall'agente.
