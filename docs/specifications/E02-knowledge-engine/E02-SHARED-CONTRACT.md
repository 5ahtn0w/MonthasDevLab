# E02 — Contratto condiviso F008/F009

> **Versione:** 1.0
> **Data di approvazione:** 2026-12-10, fase P2.1
> **Stato:** APPROVED — contratto V1; F008 e F009 non implementate
> **Specifiche:** [F008 — Knowledge Store](F008-knowledge-store.md) · [F009 — Embedding Provider](F009-embedding-provider.md)

## 1. Stato e decisioni

**APPROVED** indica un requisito normativo per V1. **IMPLEMENTED** riguarda soltanto le API F001–F007 già presenti. **NOT VERIFIED** riguarda il comportamento del futuro codice F008/F009, inclusi determinismo binario, persistenza e sicurezza sulle piattaforme target. **DEFERRED** indica funzionalità escluse da V1. L'approvazione del contratto non è un via libera per commit o pubblicazione.

| ID | Decisione | Stato |
|---|---|---|
| P2-01 | Identità F005, chiavi su percorsi relativi esatti, rifiuto conservativo degli alias e ID `c1:` F006 invariati. | APPROVED |
| P2-02 | Pubblicazione atomica, CAS, batch limitati e cursori legati alla revisione. | APPROVED |
| P2-03 | Identità dello spazio a cinque campi esatti, codec binary64 condiviso, al massimo uno spazio attivo per documento. | APPROVED |
| P2-04 | Espansione SHA-256 deterministica e versionata, vettori unitari, stringa vuota valida. | APPROVED |
| P2-05 | Limiti numerici di §6, batch sequenziali tutto-o-errore, nessun trasporto cloud in V1. | APPROVED |
| P2-06 | SQLite locale e privato, schema iniziale, rifiuto degli schemi sconosciuti e infrastruttura esplicita di migrazione senza migrazioni storiche fittizie. | APPROVED |
| P2-07 | Autorizzazione alle mutazioni obbligatoria e iniettata, nessun permesso implicito; solo authorizer di test controllati fino all'integrazione F023/F036. | APPROVED |
| P2-08 | Preservare il confine F012: nessun avanzamento automatico del baseline F005, nessuna atomicità tra database. | APPROVED |

## 2. Confini con le API esistenti

| Stato e feature | Vincolo per F008/F009 |
|---|---|
| IMPLEMENTED F001/F002 | `RepositoryScanner.scan()` e `scan_with_metadata()` restituiscono candidati e `FileMetadata`; non costituiscono autorizzazione a leggere o pubblicare. |
| IMPLEMENTED F003/F004 | `ContentReader(policy=...)` legge UTF-8 mantenendo BOM e newline; non usare il modo legacy senza policy. `FileAccessPolicy` controlla il percorso e rivaluta l'oggetto aperto. Per ottenere digest raw e testo dallo stesso buffer protetto, riusare i primitivi F004/F005 (ad es. `open_protected_binary`); non abbinare due letture indipendenti. |
| IMPLEMENTED F005 | Riusare `compute_repository_identity`, `normalize_relative_path` e `policy_fingerprint`. Per pianificare senza commit esistono `load_baseline`, `collect_snapshot`, `collect_change_evidence` e `compare_snapshots`. `RepositoryChangeOrchestrator.detect_changes()` esegue `commit_baseline` prima di restituire: non è un'API di pianificazione. |
| IMPLEMENTED F006/F007 | `TextChunker` restituisce `list[Chunk]`; `CodeAwareChunker` restituisce `CodeChunkingResult`, con simboli e chunk F006 avvolti. La pubblicazione usa il risultato **tipizzato**, non il dizionario F007 che omette il testo. Nessuna modifica alle API esistenti. |

Un archivio F008 è vincolato a una sola identità F005: `v1:` seguito da SHA-256 esadecimale di `UTF8(os.path.normcase(str(root_risolta_strict)))`. Non si persiste la root assoluta. Spostare il DB entro storage privato ammesso non cambia l'identità; spostare la root indicizzata sì. Un'identità diversa viene rifiutata.

La chiave documento è `(repository_id, percorso relativo POSIX canonico esatto)`. Conservare spelling e case; rifiutare traversal, percorsi assoluti o qualificati da drive, backslash nel formato wire e nomi ambigui o non verificabili, inclusi alias Windows 8.3. Usare `NFC(casefold(NFC(path)))` con CPython 3.13/Unicode 15.1 **come chiave di collisione**, non come identità. Un rename che cambia solo case richiede `Delete` + `Upsert` nello stesso batch; si verifica l'unicità sullo stato finale. Il criterio può rifiutare coppie distinte su POSIX, senza fonderle silenziosamente.

Il digest documento è SHA-256 dei byte originali, non un token CAS. Il digest chunk e quello dell'input embedding usano UTF-8 esatto. Conservare `Chunk` e ID `c1:` verbatim, senza deduplicare diverse occorrenze dello stesso testo. Validare ID, hash, ordinali, slice e copertura con l'overlap previsto da F006 o con la proprietà strutturale F007. F007 possiede lingua, strategia, fallback, righe e simboli; F008 possiede generazioni, timestamp, fingerprint e persistenza. Solo una sorgente verificata vuota può avere zero chunk; un diniego o errore non è né vuoto né una cancellazione.

## 3. F008 — API e record V1

Firme approvate per `monthasdevmind.knowledge.store`:

```python
class KnowledgeStore(Protocol):
    def close(self) -> None: ...
    def observe(self, path: Path, /) -> RevisionToken: ...
    def observe_store(self) -> StoreToken: ...
    def admit_source(self, path: Path, /) -> AdmittedSource: ...
    def upsert_document(self, publication: Publication, /, *,
                        expected: RevisionToken,
                        authorization: MutationAuthorization) -> DocumentRecord: ...
    def replace_chunks(self, publication: Publication, /, *,
                       expected: RevisionToken,
                       authorization: MutationAuthorization) -> DocumentRecord: ...
    def delete_document(self, path: Path, /, *, expected: RevisionToken,
                        authorization: MutationAuthorization) -> bool: ...
    def apply_batch(self, changes: Sequence[Mutation], /, *,
                    authorization: MutationAuthorization) -> tuple[MutationResult, ...]: ...
    def get_document(self, path: Path, /) -> DocumentRecord | None: ...
    def get_chunk(self, chunk_id: str, /, *,
                  include_embedding: bool = False) -> ChunkRecord | None: ...
    def iterate_chunks(self, *, path: Path | None = None,
                       space: EmbeddingSpace | None = None,
                       include_embedding: bool = False, limit: int = 50,
                       cursor: Cursor | None = None) -> Page[ChunkRecord]: ...
    def iterate_symbols(self, path: Path, /, *, limit: int = 50,
                        cursor: Cursor | None = None) -> Page[SymbolRecord]: ...
    def invalidate(self, new_policy: FileAccessPolicy, /, *,
                   expected: StoreToken,
                   authorization: MutationAuthorization) -> StoreToken: ...

class SQLiteKnowledgeStore:
    @classmethod
    def open(cls, db_path: Path, policy: FileAccessPolicy, /, *, mode: OpenMode,
             authorizer: MutationAuthorizer,
             busy_timeout_seconds: float = 2.0) -> Self: ...
    @classmethod
    def create(cls, db_path: Path, policy: FileAccessPolicy, /, *,
               authorizer: MutationAuthorizer,
               authorization: MutationAuthorization) -> Self: ...
    @classmethod
    def migrate(cls, db_path: Path, policy: FileAccessPolicy, /, *,
                authorizer: MutationAuthorizer,
                authorization: MutationAuthorization) -> None: ...
```

`open` ammette `READ_ONLY` e `READ_WRITE_EXISTING`; non crea, ripara o migra. `Mutation` è l'unione tagged di `Upsert`, `Replace` e `Delete`; ogni operazione ha il proprio `expected`. I risultati seguono l'ordine di input; target duplicati sono un errore. `replace_chunks` richiede un documento esistente con lo stesso digest raw; per un digest diverso usare `upsert_document`. Entrambi pubblicano una generazione completa. `None` in una lookup significa solo assenza valida. Una pagina restituisce record ordinati e un cursore opaco se vi sono altri risultati; nessun risultato parziale viene presentato come completo.

| Record immutabile con slot | Campi e vincoli |
|---|---|
| `DocumentRecord` | `schema_version: int`, `repository_id: str`, `relative_path: Path`, `content_hash: str`, `size_bytes: int`, `policy_fingerprint: str`, `pipeline_fingerprint: str`, `generation: int`, `created_at: datetime`, `updated_at: datetime`, `chunk_count: int`, `symbol_count: int`, `code: CodeDocumentMetadata \| None`, `embedding_space: EmbeddingSpace \| None`, `metadata: FrozenJSONObject`. |
| `ChunkRecord` | `schema_version: int`, `repository_id: str`, `relative_path: Path`, `generation: int`, `chunk: Chunk`, `published_at: datetime`, `code: CodeChunkMetadata \| None`, `embedding: EmbeddingVector \| None`. |
| `CodeDocumentMetadata` | `language`, `strategy`, `fallback_reason` con i tipi F007. |
| `CodeChunkMetadata` | `start_line: int`, `end_line: int`, `symbol_index: int \| None`. |
| `SymbolRecord` | Chiave documento, generazione, indice simbolo e `ParsedSymbol` tipizzato F007; parentela nella stessa generazione. |
| `Publication` | `source: AdmittedSource`, `pipeline_fingerprint: str`, `result: tuple[Chunk, ...] \| CodeChunkingResult`, `metadata: FrozenJSONObject`, `embeddings: EmbeddingSet \| None`. |
| `EmbeddingSet` | `space: EmbeddingSpace`, `vectors: tuple[EmbeddingVector, ...]`; un vettore per chunk in ordine di ordinale, con digest uguale a `chunk.content_hash`. Set vuoto con spazio dichiarato diverso da `None`. |
| `AdmittedSource` | Snapshot effimero emesso dallo store: sorgente UTF-8 esatta, digest raw, dimensione e legame al documento/policy. Non è autorità di mutazione e non evita la rivalidazione. |

Record a partire dallo schema `1`; timestamp wire UTC ISO-8601 con sei cifre frazionarie e `Z`; percorsi wire relativi POSIX. Metadati strettamente JSON, immutabili ricorsivamente: chiavi stringa univoche (rifiutare duplicati in decode), numeri finiti e limiti di §6. Il fingerprint pipeline è SHA-256 esadecimale minuscolo di un manifest canonico versionato di chunker, configurazione che influisce sull'output e revisione dell'implementazione; una modifica invalida il riuso. Serializzazione predefinita senza testo o vettori; esportazione del payload esplicita. Rappresentazioni predefinite e diagnostica escludono percorsi, simboli, dati, hash, vettori e metadati.

## 4. F009 — API, identità e codec V1

`monthasdevmind.knowledge.embedding_contract` è passivo: contiene tipi e codec puri, senza I/O o import dei due runtime. F009 ne possiede la semantica e riesporta i tipi da `monthasdevmind.knowledge.embeddings`; F008 usa il contratto passivo, non provider o registry.

```python
# Record immutabili con slot e costruttori keyword-only.
EmbeddingSpace(*, provider: str, model: str, version: str, dimension: int,
               normalization: str = "l2-unit-v1")
EmbeddingVector(*, space: EmbeddingSpace, content_hash: str,
                values: tuple[float, ...])

class EmbeddingProvider(ABC):
    def __init__(self, *, space: EmbeddingSpace, batch_size: int = 32,
                 batch_timeout_seconds: float | None = None) -> None: ...
    @final
    def embed_texts(self, texts: Sequence[str], /) -> list[EmbeddingVector]: ...
    @abstractmethod
    def _embed_batch(self, texts: tuple[str, ...], /, *,
                     content_hashes: tuple[str, ...],
                     timeout_seconds: float | None
                     ) -> tuple[tuple[int, tuple[float, ...]], ...]: ...

class DeterministicHashProvider(EmbeddingProvider):
    def __init__(self, *, dimension: int = 256, batch_size: int = 32) -> None: ...

class ProviderRegistry:
    def __init__(self) -> None: ...
    def register(self, provider: EmbeddingProvider, /) -> None: ...
    def resolve(self, space: EmbeddingSpace, /) -> EmbeddingProvider: ...
```

- Identità esatta: `(provider, model, version, dimension, normalization)`. Identificatori testuali ASCII `[a-z0-9][a-z0-9._-]{0,63}`; nessun trimming o case folding. Default: `local / sha256-expand / v1 / 256 / l2-unit-v1`. Parità di dimensione da sola non rende compatibili gli spazi. Batch, timeout e versione codec non fanno parte dell'identità. Ogni altro cambiamento che altera l'output richiede una nuova revisione immutabile dello spazio.
- `EmbeddingVector.cache_key` è `(space, content_hash)`, con digest SHA-256 esadecimale minuscolo dell'input UTF-8 strict, senza trim o conversioni di Unicode o newline. Documenti e query usano la stessa trasformazione in V1; un futuro provider asimmetrico dovrà dichiarare i ruoli compatibili. Il registry parte vuoto, respinge duplicati e spazi sconosciuti e non fa fallback.
- `EmbeddingSpace.to_dict()/from_dict()` usa esattamente `schema_version`, `provider`, `model`, `version`, `dimension`, `normalization`; il vettore usa `schema_version`, `space`, `content_hash`, `values_b64` (Base64 canonico con padding). Entrambi gli schemi record valgono `1`. `EmbeddingVector.to_blob()` e `from_blob(*, space, content_hash, blob)` usano lo stesso codec SQLite v1: coordinate IEEE-754 binary64 little-endian senza header, `8 * dimension` byte. Rifiutare campi extra, versioni sconosciute, Base64 non canonico, lunghezze errate e `-0.0` sul wire; lo zero canonico è `+0.0`. Nessun rilevamento automatico del formato o conversione float32.

### Algoritmo esatto `local / sha256-expand / v1`

1. `H = SHA256(strict_utf8(text))`, con i 32 byte raw del digest. Per `c = 0, 1, ...`, calcolare `SHA256(b"monthasdevmind.embedding.sha256-expand\x00" || b"\x01" || uint32_be(dimension) || H || uint32_be(c))`; `||` è concatenazione di byte.
2. Leggere ogni digest come otto interi unsigned big-endian a 32 bit. Per ciascun `u`, calcolare `x = 2*u + 1 - 2**32`. Concatenare i blocchi nell'ordine e tenere le prime `dimension` coordinate.
3. Porre `S = sum(x*x)` e `Q = 2**52`. Per ogni `x`, calcolare `P = (abs(x)*Q)**2`, `q = isqrt(P // S)` e `T = (2*q + 1)**2 * S`. Incrementare `q` se `4*P > T`, o se `4*P == T` e `q` è dispari. Restituire `q/Q` con il segno di `x`, canonizzando zero a `+0.0`. Gli intermedi sono interi esatti; arrotondamento ties-to-even sulla griglia fissa, senza `sqrt` floating-point.
4. Richiedere dimensione esatta, coordinate binary64 finite in `[-1, 1]` e `abs(fsum(v*v for v in values) - 1.0) <= 1e-12`. Rifiutare vettori nulli, non unitari o malformati senza riparazione implicita. Il provider hash verifica il funzionamento della pipeline, non la qualità semantica.

Validare l'intera richiesta (tipi, UTF-8 strict, limiti) prima del primo hook. Eseguire batch contigui uno alla volta; l'hook restituisce esattamente posizioni relative `0..n-1` nell'ordine. Il wrapper associa spazio e digest e rende pubblici tutti i vettori soltanto a successo completo. `[]` restituisce `[]` senza dispatch; `[""]` produce un vettore valido non nullo. Nessun troncamento, deduplica, retry, fallback, cache condivisa o I/O di rete.

## 5. SQLite V1 — schema e transazioni

`application_id=0x4D444D4B`, `user_version=1`, tabelle `STRICT`, collazione binaria, SQL parametrizzato, proiezioni esplicite e `foreign_keys=ON` su ogni connessione.

| Tabella | Chiavi e invarianti |
|---|---|
| `store_meta` | Singleton con identità F005, UUID casuale dell'istanza, revisione store monotona signed 64 bit, fingerprint policy attiva e versione schema alias. |
| `documents` | PK `path`; `alias_key` univoca; digest raw, dimensione, fingerprint pipeline, generazione, timestamp UTC, riepilogo F007, conteggi, `space_id` opzionale e metadati canonici. Univocità `(path, generation)` e `(path, generation, space_id)` per FK esatte. |
| `symbols` | PK `(path, generation, symbol_index)`; FK documento con cascade e FK opzionale al genitore nella stessa generazione. |
| `chunks` | PK `chunk_id`; univocità `(path, generation, ordinal)` e `(path, generation, chunk_id, content_hash)`; FK documento con cascade e FK opzionale a simbolo della stessa generazione. Testo esatto, digest, offset e righe opzionali. |
| `embedding_spaces`, `vectors` | Spazi univoci per tutti e cinque i campi. PK `vectors.chunk_id`; FK a chunk e digest esatti, documento/generazione/spazio esatti e coppia spazio/dimensione. `codec_version=1`, BLOB lungo `8 * dimension`. Elisione a cascata dei figli e rimozione degli spazi non usati. Nessuna cache globale. |

**Scrittura.** Ammettere e rivalidare la sorgente via F004 fuori dal lock; hashing raw e decodifica dagli stessi byte. Completare chunking, embedding e preflight prima di `BEGIN IMMEDIATE`. Nella transazione riverificare identità dello store, policy attiva e CAS; pubblicare un'intera generazione (o batch di generazioni) e avanzare la revisione solo per modifiche materiali. I lettori vedono la generazione precedente o quella nuova completa. Replay identico con token corrente: no-op, preserva revisioni e timestamp; token obsoleto: conflitto anche se i dati sono identici. Successo solo dopo commit; se l'esito è ignoto, osservarlo esplicitamente senza replay automatico.

**CAS.** Un token lega UUID dello store, repository, policy attiva e percorso esatto quando applicabile. Per documento presente lega la generazione; per documento assente lega la revisione globale osservata. Il token store lega la revisione globale. Ogni transazione materiale assegna una revisione strettamente crescente, anche ai documenti che cambia. Questo evita ABA presente e creazione/cancellazione senza tombstone; una scrittura estranea può invalidare un token di assenza. Nessun refresh o retry CAS automatico; solo attesa lock entro il budget.

**Lettura.** Paginazione keyset per `(path COLLATE BINARY, ordinal, chunk_id COLLATE BINARY)`; simboli per indice. Cursore legato a istanza, schema, policy, revisione globale, filtri/proiezione e ultima chiave. Una scrittura materiale fra pagine invalida il cursore. Ogni pagina usa uno snapshot DB breve; nessuna transazione resta aperta fra pagine. Prima di restituire dati, rivalidare accesso F004 corrente e digest della sorgente, una volta per documento distinto per pagina. Diniego, modifica o verifica impossibile producono un errore esplicito, non una pagina filtrata silenziosamente.

**Schema e backup.** Creazione esplicita dello schema iniziale; versione `0` solo se bootstrap vuoto dimostrato e autorizzato, non per un DB SQLite qualunque. Rifiutare DB estranei, corrotti o con schema sconosciuto senza mutarli. Predisporre infrastruttura forward-only esplicita; nessuna migrazione storica o fixture di uno schema precedente in V1. Prima di un futuro passo distruttivo: escludere writer, creare backup SQLite privato e coerente, verificarne schema, scopo, `quick_check` e `foreign_key_check`, pubblicarlo in modo durevole, poi mutare e aggiornare `user_version` nella transazione di migrazione. Ruotare l'UUID dopo migrazione distruttiva o ripristino autorizzato. Al massimo un backup distruttivo per store: un secondo richiede prima smaltimento esplicito o archiviazione approvata. Revisione del backup a 30 giorni, non cancellazione automatica.

## 6. Limiti approvati

I limiti sono inclusivi e concorrenti; KiB/MiB/GiB indicano potenze di 1024. Nessuna garanzia di occupazione heap esatta.

| F008 | Limite V1 |
|---|---|
| Percorso | 4.096 byte UTF-8; 255 byte per segmento. |
| Sorgente | Minore fra il cap F004 e 1.048.576 byte; al massimo 1.048.576 code point. |
| Documento | 10.000 chunk, 32.768 simboli, 16.777.216 code point cumulativi nei chunk, 64 MiB UTF-8 cumulativi nei chunk e 64 MiB di BLOB vettoriali. |
| Metadati chiamante | 16 KiB JSON canonico, profondità 16, 1.024 nodi. |
| Batch mutazioni | 32 target distinti e 128 MiB di payload canonico. |
| Pagina | Default 50; massimo 100 righe e 8 MiB di payload proiettato. Rifiutare una singola riga sovradimensionata. |
| DB e lock | DB principale 1 GiB; attesa default 2 s, configurabile fra 1 ms e 5 s; journal e backup richiedono spazio separato. |

| F009 | Limite V1 |
|---|---|
| Dimensione | Default 256; da 1 a 2.048. |
| Dimensione batch | Default 32; da 1 a 64. |
| Elementi per chiamata | 256. |
| Input UTF-8 | 4 MiB per elemento, 8 MiB per chiamata; contare i duplicati. |
| Output per chiamata | 262.144 coordinate (2 MiB di soli byte delle coordinate). |
| Deadline | Nessuna per il provider locale integrato. **DEFERRED** per trasporti futuri: default 10 s per batch, massimo 30 s, applicati dal trasporto stesso. |

## 7. Sicurezza, autorizzazione ed errori

- **Autorizzazione:** il `MutationAuthorizer` iniettato valida `MutationAuthorization` per azione, repository, target e scope; vale anche per creazione, migrazione, invalidazione e cancellazione. Una lettura riuscita, un booleano o una richiesta di agente non concedono autorità. Negare per default; usare solo authorizer controllati nei test. **DEFERRED**: integrazione F023/F036, prerequisito per abilitare mutazioni di produzione.
- **Revoca:** una policy incompatibile blocca l'apertura normale e il servizio dei dati. `invalidate` autorizzato purga atomicamente le righe attive e sostituisce il fingerprint; handle precedenti, token e cursori non sono più validi. Nessun rebuild automatico. Riverificare la sorgente riduce TOCTOU ma non lo elimina; il CAS DB non è un lease del filesystem.
- **Storage:** stato locale e privato fuori dalla root indicizzata. Verificare tipo, owner, permessi e identità del percorso; rifiutare link, junction/reparse point, percorsi di rete e DB con più hard link. Su POSIX directory `0700` e file `0600`; su Windows DACL protetta ed ereditabile verificata, limitata al principal in esecuzione e all'accesso `SYSTEM` richiesto. `chmod` non basta. Stesse regole per journal, file temporanei, lock e backup. `journal_mode=DELETE`, `synchronous=FULL`, `secure_delete=ON`; niente storico contenuti, tombstone o cache durevole. La cancellazione logica non garantisce erasure da supporti, backup o valori già restituiti.
- **Privacy:** nessun log automatico di testo, vettori, hash, percorsi, simboli, credenziali o payload del provider. Conservare una causa tecnica solo se sicura; altrimenti ometterla dalla diagnostica pubblica. F009 V1 non include SDK opzionali, rete, secret lookup o trasporto cloud. Il registry ammette codice fidato, non isola plugin.

| Dominio | Tassonomia pubblica |
|---|---|
| F008: input e limiti | `InvalidPublicationError`, `StoreLimitError`. |
| F008: accesso, autorità e policy | `SourceDeniedError`, `SourceChangedError`, `MutationDeniedError`, `PolicyMismatchError`. |
| F008: concorrenza e identità | `PathAliasConflictError`, `RevisionConflictError`, `StaleCursorError`. |
| F008: persistenza | `UnsupportedStoreSchemaError`, `StoreCorruptionError`, `StoreIOError`, `StoreBusyError`, `StoreCancelledError`, `CommitOutcomeUnknownError`. |
| F009 | `EmbeddingError` → `EmbeddingConfigurationError`, `EmbeddingInputError` (con `EmbeddingLimitError`), `EmbeddingValidationError`, `EmbeddingProviderError` (con `EmbeddingTimeoutError`, `EmbeddingCancelledError`, `EmbeddingUnavailableError`). |

## 8. Integrazioni, verifica e piattaforme

- **F010 (DEFERRED):** prima dello scoring filtrare per autorizzazione corrente, generazione attiva e identità di spazio esatta. Spazio incompatibile, query invalida e indice non pronto sono distinti da una ricerca valida senza risultati. Ranking e tie-break restano di F010.
- **F012 (DEFERRED):** pianificare con i primitivi F005 senza commit; al bootstrap usare lo snapshot autorizzato, non le liste di cambiamenti vuote. Fare dry-run senza scritture, limitare le chiamate embedding e riusare solo con digest file, policy, pipeline, spazio e completezza coincidenti. Pubblicare in batch F008 limitati prima di ogni avanzamento esplicito del baseline con CAS F005, secondo il successivo contratto F012. Nessun avanzamento automatico in F008/F009, nessun retry implicito e nessuna atomicità fra DB. Un'interruzione tra i due commit richiede riconciliazione esplicita. Un `all_or_nothing` non garantibile non può essere degradato in silenzio a `best_effort`; il disegno job-wide resta da approvare in F012.

| Verifica contrattuale futura | Scenari minimi (NOT VERIFIED) |
|---|---|
| F008 isolata, vettori passivi | SQLite reale: bootstrap/riapertura, CRUD, sorgente vuota, slice F006 e simboli/fallback F007, FK/cascade, atomicità e rollback, CAS presente/assente e ABA, replay e timestamp, busy ed esito commit ignoto, alias/rename, cursori e limiti esatti/oltre soglia, rifiuto di schemi ignoti. Testare le salvaguardie per backup senza dichiarare una migrazione storica. |
| F009 isolata, senza I/O | Golden bytes indipendenti per dimensioni 1, 8, 9 e 256; testo vuoto, Unicode e CRLF; batch invarianti e ripetibilità; codec, limiti, ordine/cardinalità, posizioni malformate, NaN/Inf, vettore nullo o non unitario, errore tardivo, timeout/cancellazione simulati e nessun fallback. |
| Integrazione F008/F009 | F003/F004 e F006/F007 reali → F009 → SQLite con BOM/CRLF e Unicode; parità binaria e digest; spazi incompatibili di pari dimensione; stesso testo in chunk distinti; rifiuto di hash/generazione obsoleti; errore iniziale o tardivo lascia intatta la generazione precedente; revoca, assenza di egress e diagnostica redatta. |
| Confini F010/F012 | Fixture downstream per spazio/generazione autorizzati, assenza valida, bootstrap, dry-run, cambio spazio, ordine pubblicazione/baseline, CAS obsoleto e recupero dopo interruzione. Nessuna implementazione downstream richiesta in P2.1. |
| Windows, Linux, macOS | Su CPython 3.13 verificare golden bytes identici, SQLite/fs reali, ACL o mode, persistenza dopo riapertura, alias, symlink/junction dove applicabile, UTF-8 e separatori. Distinguere skip motivati da piattaforme non eseguite. Nessuna compatibilità F008/F009 è attestata dalla sola specifica. |

## 9. Registro di revisione

| Data | Versione | Stato | Note |
|---|---:|---|---|
| 2026-12-10 | 1.0 | APPROVED | Prima registrazione P2-01–P2-08; solo documentazione. |
