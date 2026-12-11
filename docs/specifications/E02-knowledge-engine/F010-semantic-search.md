# F010 — Semantic Search

> **Epic:** E02 — Knowledge Engine
> **Stato:** IMPLEMENTED — API di libreria V1; VERIFIED su Windows
> **Modulo primario:** `monthasdevmind.knowledge.search.semantic`
> **Versione specifica:** 1.3
> **Ultimo aggiornamento:** 2026-12-10
> **Approvazioni:** Hervé ha approvato F010-D01–D06 e, in fase 2C, i chiarimenti 2C-A e 2C-B. La fase 2E allinea la documentazione; non modifica codice, test o CI.

## 1. Obiettivo e risultato atteso

Recuperare i chunk più simili a una query mediante confronto vettoriale riproducibile.

### Risultato osservabile

- `SemanticSearch.search()` restituisce una lista ordinata di `SemanticHit(chunk_id, score, rank, source_file, excerpt, metadata)`, oppure un errore tipizzato.
- Cosine in `[-1, 1]`, senza trasformazione in `[0, 1]`; tie-break deterministico per chunk ID quando gli score sono esattamente uguali.

## 2. Stato, perimetro e dipendenze

### Stato

| Stato | Evidenza e perimetro |
|---|---|
| **IMPLEMENTED** | `SemanticSearch`, `SemanticHit`, `SemanticHitMetadata`, `ReadinessDescriptor`, `VectorIndex` e gerarchia di `SemanticSearchError` in `knowledge.search`; integrazione in sola lettura F008/F009, cosine esatta e Top-K. L'adattatore F008 è privato. |
| **VERIFIED** | Sorgenti e test confrontati con D01–D06 e 2C-A/2C-B. Suite locale Windows AMD64, CPython 3.13.18, SQLite 3.54.1; risultati e skip in §6. |
| **NOT VERIFIED** | Esecuzione CI del branch su Windows/Linux/macOS; Linux e macOS non eseguiti localmente. Nessun benchmark su corpus ampi, misura di branch coverage o garanzia di ordinamento bit per bit dei quasi-pareggi. |
| **DEFERRED** | F012: produzione, persistenza e aggiornamento di attestazioni fidate di readiness. F011: ricerca lessicale e fusione. Nessuna integrazione CLI o cloud in V1. |

### In scope

- Cosine similarity iniziale implementata e testata.
- Escludere vettori di uno spazio non identico.
- Applicare filtri prima dello scoring.
- Limitare gli excerpt; nessun export del contenuto completo in V1.
- `top_k` configurabile entro limite massimo.
- Interfaccia VectorIndex sostituibile; implementazione baseline locale.
- Risultati includono riferimenti verificabili al chunk.

### Fuori scope

- Ricerca lessicale e fusione ranking (F011); produzione della readiness e indicizzazione (F012).
- CLI, trasporto remoto, ANN, nuovi indici o accesso SQLite privato, nuove dipendenze, scritture nello store e avanzamento del baseline F005.

### Dipendenze

- [F008 — Knowledge Store](F008-knowledge-store.md)
- [F009 — Embedding Provider](F009-embedding-provider.md)
- [Contratto condiviso E02](E02-SHARED-CONTRACT.md), normativo per i confini F008/F009.

### Vincoli trasversali

- Python 3.13; gestione dipendenze e comandi tramite `uv`.
- Standard library preferita; ogni nuova dipendenza deve essere motivata, pin/lock aggiornata e verificata.
- Architettura modulare, type hints completi sulle API pubbliche e docstring sui contratti non ovvi.
- V1 esclusivamente locale; nessuna integrazione cloud.
- Nessuna dipendenza runtime, import, file generato o configurazione obbligatoria di Sertor.
- Compatibilità con le API e i test esistenti; modifiche breaking richiedono decisione architetturale separata.
- Determinismo ove possibile: ordinamenti, ID, serializzazioni e tie-break devono essere documentati.
- Nessun commit, push, merge o modifica distruttiva durante l’implementazione senza approvazione umana esplicita.

## 3. Requisiti funzionali

### Input

- Query non vuota, `top_k`, filtri opzionali e `EmbeddingSpace` selezionato esplicitamente.
- Readiness attendibile per il corpus, i filtri, la revisione e lo spazio richiesti; vettori indicizzati nello stesso spazio a cinque campi.

### Comportamenti obbligatori

- Cosine similarity iniziale implementata e testata.
- Escludere vettori incompatibili prima dello scoring.
- Applicare filtri e autorizzazione prima dello scoring; ricontrollare i vincitori prima di restituirli.
- Restituire solo excerpt limitati, più corti del chunk completo.
- `top_k` configurabile entro limite massimo.
- Interfaccia VectorIndex sostituibile; implementazione baseline locale.
- Risultati includono riferimenti verificabili al chunk.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Decisioni architetturali

| ID | Contratto V1 | Stato |
|---|---|---|
| F010-D01 | Solo API pubbliche di lettura F008; spazio esatto `(provider, model, version, dimension, normalization)`; provider locale esplicito via F009; niente SQL privato o fallback. | APPROVED |
| F010-D02 | `ReadinessDescriptor` immutabile, attendibile e iniettato esplicitamente; legato a `StoreToken`, spazio, ambito esatto e conteggio atteso. Non è autorizzazione né prova di completezza; nessuna inferenza automatica. Distinguere pronto-vuoto, non pronto, incompleto, incompatibile e corrotto. F012 produrrà le attestazioni attendibili. | APPROVED |
| F010-D03 | Cosine esatta via `math.fsum`, score negativi inclusi, heap limitata, ordinamento per score decrescente poi ID canonico crescente; rank da 1. | APPROVED |
| F010-D04 | Conservare autorizzazione e rivalidazione F008; cursori vincolati alla revisione, ricontrollo dei vincitori e token finale. Mai saltare dinieghi, ritentare o restituire un prefisso. | APPROVED |
| F010-D05 | Budget inclusivi per query, top-K, pagine, righe, byte, coordinate ed excerpt; superamento esplicito senza troncamento dei risultati. | APPROVED |
| F010-D06 | API solo libreria con errori tipizzati e redatti. Nessun contenuto nei log, nessuna catena non sicura, nessuna modifica CLI, indicizzazione o avanzamento automatico del baseline F005. | APPROVED |

**Riscontro sul codice:** D01 usa le tre operazioni pubbliche F008 di lettura e `ProviderRegistry.resolve()` F009; D02 richiede un descrittore esplicito, non un'autorizzazione; D03 applica cosine e heap con tie-break esatto; D04 applica il ricontrollo 2C-A e il token finale; D05 applica budget cumulativi e prefisso limitato; D06 espone solo l'API di libreria con errori redatti e la categoria condivisa 2C-B. Nessuna deviazione non approvata riscontrata. Per la sola sintassi dei percorsi e i limiti numerici, il codice riusa helper/limiti di validazione interni F008/F009: non sono accessi alla persistenza, né API pubbliche aggiuntive.

| Chiarimento | Decisione approvata |
|---|---|
| **2C-A — rilettura vincitori** | Per i soli lookup puntuali interni dei vincitori, `get_chunk(chunk_id, include_embedding=True)` sostituisce `include_embedding=False`. Serve a verificare lo spazio esatto a cinque campi, oltre a ID chunk, repository, percorso, generazione e digest del contenuto. La rilettura conserva i controlli F008 di autorizzazione, digest sorgente e slice; i vettori restano interni e non compaiono in `SemanticHit` né nel suo export. La proiezione delle pagine resta invariata (`include_embedding=True`). |
| **2C-B — indisponibilità** | `SearchUnavailableError` è l'unico tipo pubblico per l'indisponibilità del provider o dello store. Le due dipendenze sono gestite ai rispettivi confini interni; nessuna sottoclasse pubblica per origine e nessuna causa grezza esposta. Timeout, cancellazione e configurazione restano categorie distinte. |

### API esistenti riusate

In F008 `KnowledgeStore.observe_store() -> StoreToken`, `get_chunk(chunk_id, /, *, include_embedding=False) -> ChunkRecord | None` e `iterate_chunks(*, path=None, space=None, include_embedding=False, limit=50, cursor=None) -> Page[ChunkRecord]` sono API pubbliche. `Page` espone `items` e `next_cursor`; `StoreToken` espone `store_id`, `repository_id`, `policy_fingerprint` e `store_revision`. L'adattatore locale prende un handle F008 già aperto in `OpenMode.READ_ONLY`; non ne modifica modalità o lifecycle. F008 si occupa di permessi, revisione, query SQLite e letture protette. In F009 `ProviderRegistry.resolve(space, /) -> EmbeddingProvider` e `EmbeddingProvider.embed_texts(texts, /) -> list[EmbeddingVector]` sono API pubbliche. `EmbeddingVector` espone `space`, `content_hash` e `values`. Nessuna API F008/F009 fornisce un'attestazione di copertura.

### Firme implementate — `monthasdevmind.knowledge.search.semantic`

I tipi `Path`, `Protocol` e `dataclass` sono standard; `ChunkRecord`, `Cursor`, `Page`, `StoreToken` provengono dall'API pubblica F008, `EmbeddingSpace` e `ProviderRegistry` da F009. La gerarchia pubblica degli errori è elencata in §5.

```python
class VectorIndex(Protocol):
    def observe_store(self) -> StoreToken: ...
    def iterate_chunks(
        self, *, space: EmbeddingSpace, path: Path | None = None,
        limit: int = 32, cursor: Cursor | None = None,
    ) -> Page[ChunkRecord]: ...
    def get_chunk(self, chunk_id: str, /) -> ChunkRecord | None: ...

@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class ReadinessDescriptor:
    store_token: StoreToken
    space: EmbeddingSpace
    expected_chunks: int
    source_file: Path | None = None
    file_suffix: str | None = None

@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class SemanticHitMetadata:
    generation: int
    start_offset: int
    end_offset: int
    start_line: int | None = None
    end_line: int | None = None

@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class SemanticHit:
    chunk_id: str
    score: float
    rank: int
    source_file: Path
    excerpt: str
    metadata: SemanticHitMetadata

    def to_dict(self) -> dict[str, object]: ...

class SemanticSearch:
    def __init__(
        self, *, index: VectorIndex, providers: ProviderRegistry,
        readiness: ReadinessDescriptor | None = None,
    ) -> None: ...

    def search(
        self, query: str, /, *, space: EmbeddingSpace, top_k: int = 10,
        source_file: Path | None = None, file_suffix: str | None = None,
    ) -> list[SemanticHit]: ...
```

`VectorIndex` è una dipendenza fidata, non un sandbox. L'adattatore privato inoltra le pagine a F008 con `include_embedding=True`, spazio e percorso esatti. Per il ricontrollo puntuale applica 2C-A. Ogni pagina mantiene l'ordine F008 (percorso POSIX esatto, ordinale, ID) e usa il cursore opaco; ritorni fuori ordine, ID ripetuti o cursori ripetuti sono corruzione. L'adattatore non espone API di scrittura. Il chiamante mantiene la proprietà di indice e registry e fornisce l'handle F008 già aperto in `READ_ONLY`; non si aprono risorse né si registrano provider all'import o al costruttore.

`source_file` è un solo `Path` canonico relativo al repository, con spelling e case esatti secondo F008. `file_suffix` è l'ultimo suffisso esatto e case-sensitive secondo `Path.suffix` (per esempio `.py`); accettare un solo punto iniziale e almeno un carattere successivo, senza ulteriori punti, separatori, caratteri di controllo o whitespace. Due filtri si intersecano; non sono glob, MIME o strategia F007. Il suffisso si applica ai record già autorizzati, prima dello scoring; F008 non lo filtra in SQL.

### Readiness: identità, copertura e sicurezza

**`ReadinessDescriptor` non è autorizzazione.** Non conferisce accesso né può sostituire le verifiche di F008/F004. È fornito esclusivamente dalla composizione applicativa fidata; non è un argomento libero dell'utente, non ha codec pubblico e non si ricava da conteggi autogenerati dallo store, dalla presenza di vettori o da una prima pagina vuota. F010 non implementa firma, persistenza, emissione, refresh o mutazione di descrittori. Un fake attendibile è ammesso solo nelle fixture, mai come fallback di produzione.

- Il corpus è l'insieme dei chunk previsti dall'indicizzazione completa delle sorgenti ammissibili alla policy attiva del repository identificato dal token, ristretto all'intersezione esatta dei filtri dichiarati. `None` per entrambi i filtri indica l'intero corpus, non l'ambito sconosciuto. Il conteggio atteso si riferisce ai chunk completi nello spazio dichiarato per quello scope; non si può dichiarare pronto un sottoinsieme arbitrario dei record presenti.
- Validare tipo esatto di token/spazio, sintassi dei filtri e `expected_chunks` intero non negativo, esclusi i booleani. Prima di invocare un provider o leggere pagine, confrontare con il token corrente tutti e quattro i campi, poi richiedere uguaglianza della coppia di filtri e quindi dello spazio. V1 non inferisce che un descrittore più ampio copra una richiesta più stretta. Provenienza ignota, descrittore assente o invocazione senza una fonte fidata: `IndexNotReadyError`; descrittore obsoleto o di altra istanza/repository/policy: `StaleReadinessError`; ambito non attestato: `IncompleteCoverageError`; ambito valido ma spazio diverso: `IncompatibleEmbeddingSpaceError`.
- Verificare che il numero di candidati autorizzati nello scope, dopo i filtri e prima del top-K, coincida con `expected_chunks`. Una divergenza non è “nessun risultato”: meno record implica `IncompleteCoverageError`, più record implica `IndexCorruptionError`. Record/vettori invalidi, mancanti in uno spazio annunciato, o discordanti con il chunk producono `IndexCorruptionError`. Nessuna distinzione viene dedotta scansionando altri spazi. Il conteggio non prova che siano presenti tutti i chunk corretti.
- Pronto-vuoto richiede `expected_chunks == 0`, descrittore corrente e attendibile, query/provider validi, scansione completata senza candidati né errori e verifica del token finale. Una pagina vuota da sola non è readiness. L'assenza del descrittore o copertura incompleta non deve chiamare il provider né leggere pagine quando è già nota dai metadati.
- F010 **non può provare autonomamente** la completezza del corpus, né un token DB può certificare che non siano apparse sorgenti sul filesystem. F012 è il futuro proprietario dell'attestazione dopo pubblicazione verificata; contratto di emissione, aggiornamento e persistenza rinviato. Nel frattempo, senza una fonte attendibile verificata separatamente, una composizione di produzione resta non pronta.

### Scoring, paginazione e output

1. Validare tutti gli argomenti prima del provider: query di tipo `str` esatto, non vuota né di soli whitespace, UTF-8 strict entro il limite; spazio F009 esatto; filtri canonici e `top_k` intero esatto non booleano. Non modificare la query accettata (nessun trim, conversione di newline, normalizzazione Unicode o case folding). Dopo la readiness, risolvere esattamente lo spazio nel registry fidato locale e chiamare una sola volta `embed_texts([query])`. Richiedere un solo vettore e verificare cardinalità, identità, digest dell'input esatto, dimensione, finitezza e norma F009; un vettore nullo è un errore, non un `[]`. Il provider hash deterministico F009 verifica la pipeline e la riproducibilità, non è un modello di qualità semantica.
2. Far rispettare percorso e spazio prima dello scoring. Il suffisso si applica solo dopo l'autorizzazione F008. Consumare tutti i cursori fino alla pagina terminale, anche con heap piena. Per ogni candidato usare `math.fsum(q_i*v_i) / (sqrt(fsum(q_i*q_i))*sqrt(fsum(v_i*v_i)))` in ordine di coordinata; entrambe le norme sono misurate e si riusa quella della query. Il codice rispetta la tolleranza F009 per la norma quadrata (`1e-12`), rifiuta input malformati e prodotti/quozienti subnormali inesatti, ammette subnormali esatti e limita a `[-1, 1]` solo l'overshoot numerico ammissibile (fino a otto ULP misurate a `1.0`). Canonizza `-0.0` a `0.0`. Non scartare score negativi o nulli, non arrotondare prima di ordinare, non usare epsilon per le parità.
3. Tenere al massimo K candidati in heap, con lo stesso ordine usato per il risultato: score decrescente, poi ID `c1:` canonico crescente per score esattamente uguali. Rank consecutivi da 1. La scansione rifiuta ID duplicati anche fuori dal suffisso o dopo l'espulsione dalla heap; conserva solo riferimenti minimi per i vincitori e tracker limitati di ID/cursori, non l'intero corpus. Le fixture analitiche verificano il tie-break; l'ordine di quasi-parità disuguali non è garantito bit per bit tra piattaforme. Nessuna ricerca approssimata.
4. Ricontrollare ogni vincitore con `get_chunk` secondo 2C-A, poi confrontare tutti i campi di `observe_store()` con il token iniziale, anche per una sola pagina o zero hit. Un diniego, sorgente cambiata, cursore obsoleto, hit scomparsa o proiezione del vincitore non più coerente genera un errore. Nessun retry o risultato parziale. Il controllo finale non è un lease DB/filesystem; non promette di eliminare TOCTOU.
5. `SemanticHit.to_dict()` esporta solo `schema_version: 1`, `chunk_id`, `score`, `rank`, `source_file` in forma relativa POSIX, `excerpt`, e `metadata` (esattamente i cinque campi tipizzati, con `null` per righe assenti). Offset F006 in code point, intervallo semiaperto; righe F007 solo se presenti, entrambe con semantica F007 invariata. Niente hash, vettori, simboli, metadati arbitrari o testo integrale. L'excerpt è il prefisso di lunghezza `min(240, len(chunk.content) - 1)` in code point; per un chunk di un carattere è vuoto. La serializzazione è un export esplicito di dati autorizzati, non un formato di log.

### Limiti V1

| Risorsa | Limite inclusivo per richiesta |
|---|---:|
| Query | 8 KiB UTF-8 (8.192 byte) |
| `top_k` | Default 10, da 1 a 100; intero esatto, non booleano |
| Pagine | `limit=32` richiesto a F008; massimo 320 chiamate di pagina |
| Scansione | 10.000 record dalle pagine e 64 MiB (67.108.864 byte) cumulativi di testo chunk UTF-8 |
| Scoring | 8.388.608 coordinate (dimensione per candidato valutato) |
| Output | Al massimo K hit; massimo 240 code point per excerpt, mai il chunk intero |

Contare tutte le chiamate di pagina, anche terminali o vuote, e tutti i record/testi consegnati dalle pagine prima del filtro per suffisso. I budget di scansione sono cumulativi: non ammettere una pagina nello scoring se sfora un budget, non chiedere la 321ª pagina e non valutare coordinate oltre il limite. Il limite di 32 non sostituisce il cap F008 di 8 MiB per pagina. Le riletture di verifica sono al massimo K lookup puntuali, non ampliano la scansione né sono contabilizzate come nuovi candidati. Qualsiasi eccesso genera `SearchLimitError`, non top-K parziale. Non sono limiti rigidi di CPU, RSS, righe visitate internamente da SQLite o latenza. Costo indicativo `O(Nd + N log K)`, una pagina più K proiezioni e tracker limitati; I/O protetto ripetuto e materializzazione F008 non sono stati misurati su corpus ampi.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Gerarchia pubblica degli errori

Ogni classe ha costruttore `() -> None`, codice `category: ClassVar[str]` fisso (nome in snake_case, senza suffisso `Error`), e messaggio redatto fisso. Non restituire eccezioni raw delle dipendenze.

```text
SemanticSearchError(Exception)
  InvalidQueryError(SemanticSearchError, ValueError)
  InvalidSearchArgumentError(SemanticSearchError, ValueError)
  SearchLimitError(SemanticSearchError)
  IndexNotReadyError(SemanticSearchError)
    StaleReadinessError(IndexNotReadyError)
    IncompleteCoverageError(IndexNotReadyError)
  IncompatibleEmbeddingSpaceError(SemanticSearchError)
  InvalidQueryVectorError(SemanticSearchError)
  IndexCorruptionError(SemanticSearchError)
  SearchAccessDeniedError(SemanticSearchError)
  SearchPolicyChangedError(SemanticSearchError)
  SearchSourceChangedError(SemanticSearchError)
  StaleSearchError(SemanticSearchError)
  SearchDependencyError(SemanticSearchError)
    SearchConfigurationError(SearchDependencyError)
    SearchTimeoutError(SearchDependencyError)
    SearchCancelledError(SearchDependencyError)
    SearchUnavailableError(SearchDependencyError)
```

`InvalidQueryError`: anche `ValueError`, per testo vuoto, solo whitespace, tipo o UTF-8 errati. `InvalidSearchArgumentError`: filtri, `top_k` o spazio non validi. `IndexNotReadyError` e sottoclassi indirizzano a ottenere un indice preparato e autorizzato; non avviano indexing. `InvalidQueryVectorError` mappa output F009 invalido o incoerente. `StoreLimitError` diventa `SearchLimitError`, `StoreCorruptionError` diventa `IndexCorruptionError`; diniego, cambio di policy e sorgente cambiata hanno categorie distinte. `StaleCursorError`, `RevisionConflictError` o mutazione osservata durante la ricerca diventano `StaleSearchError`. Un cursore F008 può avere già unificato revoca/conflitto in `StaleCursorError`; F010 non ricostruisce la causa. Provider non registrato o schema non supportato: `SearchConfigurationError`; timeout/busy e cancellazione hanno tipi distinti. L'indisponibilità/I/O di provider o store usa il condiviso `SearchUnavailableError` (2C-B). I guasti infrastrutturali non classificati usano `SearchDependencyError`. Gli interrupt di processo non sono intercettati come errori di ricerca.

### Sicurezza e privacy

- Il filtro per suffisso non è un confine di autorizzazione. Se un record non corrispondente al suffisso causa un errore F008 durante la pagina, fallisce l'intera richiesta; non aggirare il controllo.
- Nessun log automatico con query, sorgente, excerpt, path, simboli, token, hash, vettori o payload provider. `repr`, messaggi e traceback standard degli errori pubblici sono redatti: i confini costruiscono errori nuovi senza causa grezza né `__context__` sensibile anche dentro un `except` attivo. Il chiamante non deve acquisire i locali dei traceback né registrare hit o dati del provider.
- F010 non ha trasporto di rete o fallback; la composizione usa solo provider locali esplicitamente registrati da codice fidato. Il nome dello spazio non garantisce assenza di egress e il registry non isola plugin. Nessun trasporto cloud, esecuzione di sorgenti, subprocess o invio di query a Sertor.
- Nessuna autorizzazione implicita o lettura diretta via SQLite privata; F010 delega all'accesso protetto F008. Non crea, ripara, migra o popola lo store, non implementa F012 e non chiama `detect_changes()` o `commit_baseline`. Mutazioni e loro autorizzazione restano fuori perimetro.

### Rischi residui e integrazione rinviata

- **Copertura e concorrenza:** F012 resta responsabile di attestare la copertura dopo la pubblicazione verificata. Un token DB non certifica lo stato completo del filesystem; i ricontrolli riducono la finestra TOCTOU ma non garantiscono uno snapshot atomico tra database e sorgenti.
- **Autorizzazione e disponibilità:** un cambio di policy può revocare la ricerca durante la scansione. Una pagina ampia può fallire su una sorgente negata o obsoleta anche se non corrisponde al suffisso; non aggirare i controlli per recuperare risultati. Una scrittura concorrente può invalidare la ricerca anche se non tocca i vincitori.
- **Prestazioni e portabilità:** la scansione esatta rilegge sorgenti e materializza record F008. Se lo spazio richiesto è sparso, il lavoro interno SQLite per trovare una pagina può superare quello desumibile dal numero di record consegnati. Non esiste un benchmark su corpus ampi. Per score quasi uguali l'ordine tra piattaforme può differire negli ultimi bit; non introdurre tie artificiali.
- **Risultati derivati sensibili:** anche un hit autorizzato può rivelare testo parziale, percorso o relazioni tra query e corpus tramite score e ordine. L'export non è un formato di log né concede accessi ulteriori.

## 6. Copertura dei test e risultati

| Suite | VERIFIED su Windows (raccolti / passati) | Scenari verificati |
|---|---:|---|
| `test_semantic_search_models.py` | 86 / 86 | Modelli immutabili, scope e token, protocollo di sola lettura, allowlist dell'export, categorie di errore e redazione anche in `except` attivi. |
| `test_semantic_search_ranking.py` | 46 / 46 | Proprietà con seed fisso nelle dimensioni 1/8/9/256/2048, tolleranza F009, cancellazione numerica, NaN/Inf, subnormali, overshoot, zero con segno, parità esatte/quasi-parità, permutazioni e oracolo full-sort. |
| `test_semantic_search_integration.py` | 101 / 101 | Readiness, filtri e query verbatim, SQLite in sola lettura con F009 reale e controllato, vettori mancanti/corrotti, revoca e mutazioni tardive, tutti i campi dei vincitori incluso cambio di spazio, limiti, excerpt e diagnostica. Nei test con store temporanei non è stata osservata mutazione del DB o del baseline F005, né egress nelle fixture con socket sorvegliati. |
| Alpha CLI (`test_cli.py`, parte della suite completa) | 119 / 113 | Regressioni CLI; 6 skip di piattaforma. Nessuna estensione CLI introdotta da F010. |

**Suite completa F001–F010 e Alpha CLI (fase 2E):** 1.623 raccolti, 1.610 passati, 0 falliti, 13 skip; nessuno skip F010. Windows AMD64, CPython 3.13.18, SQLite 3.54.1. Motivi degli skip da pytest: permessi POSIX non applicabili (6), named pipe POSIX (1), nome con caratteri di controllo non supportato (1), eliminazione o sostituzione di file aperti non permessa (2), test solo Linux (1) o solo macOS (1), filesystem case-sensitive richiesto (1). Conteggi di casi, non misure di branch coverage.

**NOT VERIFIED:** nessuna esecuzione Linux/macOS confermata per il branch; l'ispezione del workflow non sostituisce una suite eseguita. La matrice resta da eseguire prima di dichiarare la verifica multipiattaforma.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- **VERIFIED su Windows:** ranking, tie-break, rank e limiti D03/D05; hit autorizzati e rivalidati; errori distinti per readiness, corruzione e consistenza; nessun successo parziale. Le verifiche di §6 e §8 non certificano la completezza del corpus né l'atomicità filesystem.
- **IMPLEMENTED:** API pubbliche tipizzate, documentate e di sola libreria; nessun accesso SQLite privato, fallback, mutazione, indexing, avanzamento F005 o estensione CLI.
- **NOT VERIFIED:** esecuzione della matrice CI sul branch e prestazioni su grandi corpus.

### Definition of Done

- Implementazione limitata al perimetro approvato; contratti, errori e scelte documentati.
- Test e Ruff verdi sulla piattaforma verificata; diff e integrità del manifest verificati senza includere file generati, database, segreti o tracce Sertor.
- Revisione umana e matrice CI del branch ancora richieste; nessun commit o push in fase 2E.

## 8. Verifiche obbligatorie

Eseguire dalla root del repository dopo l'implementazione:

```powershell
uv sync --locked
uv run pytest -q
uv run ruff check src
uv run ruff format --check src
git diff --check
git status --short
```

Questi comandi hanno restituito exit `0` nella verifica locale Windows di fase 2E. Anche il controllo di indipendenza da Sertor del workflow ha restituito exit `0` nell'ambiente sincronizzato.

### Readiness CI

Il workflow esistente `.github/workflows/ci.yml` dichiara la matrice `ubuntu-latest`, `windows-latest` e `macos-latest`, senza fail-fast, con Python 3.13. Ogni job installa le dipendenze con `uv sync --locked`, verifica l'assenza di `sertor_core` e avvia pytest, Ruff lint e Ruff format. Si attiva per PR verso `main`, push su `main` o avvio manuale; il push alla sola feature branch non è un trigger automatico. **Workflow verificato per ispezione; matrice non eseguita o confermata per F010.** Al controllo della fase 2E GitHub non elencava run CI per `feature/F010-semantic-search`.

## 9. Prompt operativo originario (storico)

Riferimento della fase di implementazione; non descrive lo stato corrente e non autorizza nuovo lavoro, commit o avvii di CI.

```text
Implementa F010 — Semantic Search solo in una fase autorizzata separatamente,
seguendo il contratto approvato.

CONTESTO
- Epic: E02 — Knowledge Engine
- Modulo primario: monthasdevmind.knowledge.search.semantic
- Dipendenze funzionali: F008, F009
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
1. Cosine similarity iniziale implementata e testata.
2. Richiedere spazio esatto a cinque campi e readiness attendibile, senza inventare F012.
3. Applicare filtri e autorizzazione prima dello scoring e ricontrollare i vincitori.
4. Limitare excerpt senza restituire contenuto completo in V1.
5. `top_k` configurabile entro limite massimo.
6. Interfaccia VectorIndex sostituibile; implementazione baseline locale.
7. Risultati includono riferimenti verificabili al chunk.

TEST MINIMI
- Ranking su vettori controllati.
- Tie-break e top_k.
- Filtri per file/tipo.
- Spazio incompatibile anche a parità di dimensione.
- Indice pronto-vuoto, readiness assente/obsoleta, corruzione e query vuota.
- Determinismo su due esecuzioni.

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
| 2026-12-10 | 1.1 | Freeze documentale, PROPOSED | F010-D01–D06, firme, readiness, ranking, limiti, sicurezza e test obbligatori; implementazione non avviata. |
| 2026-12-10 | 1.2 | Approvazione registrata, APPROVED | Hervé ha approvato F010-D01–D06 in fase 1.3. Limiti ed excerpt v1.1 invariati; attestazioni F012 rinviate; F010 non implementata. |
| 2026-12-10 | 1.3 | IMPLEMENTED / VERIFIED su Windows | Fase 2E: firme, limiti e sicurezza allineati al codice; chiarimenti 2C-A e 2C-B registrati; risultati Windows e readiness CI distinti. |

### Esito implementazione

La fase 2E ha verificato l'implementazione e i test presenti a `9f0961c` (`feature/F010-semantic-search`), senza modificare applicazione, test, dipendenze o workflow. Sono stati aggiornati questa specifica e il solo riferimento F010 nel manifest. Restano la revisione umana, l'esecuzione CI sul branch e i limiti in §5; F012 resta responsabile delle attestazioni di readiness.
