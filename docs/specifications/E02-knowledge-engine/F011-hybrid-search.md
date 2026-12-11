# F011 — Hybrid Search

> **Epic:** E02 — Knowledge Engine
> **Stato:** APPROVED — contratto V1; F011 non implementata
> **Modulo primario:** `monthasdevmind.knowledge.search.hybrid`
> **Versione specifica:** 1.2
> **Ultimo aggiornamento:** 2026-12-11
> **Fase 1.3:** Hervé ha approvato esplicitamente F011-D01–D06. Questa revisione registra solo l'approvazione; non implementa F011 e non autorizza il commit.

## 1. Obiettivo e risultato atteso

Combinare ricerca lessicale e semantica per aumentare copertura e precisione mantenendo spiegabile il ranking.

### Risultato osservabile

- Hit deduplicati con `semantic_score`, `lexical_score`, `combined_score`, rank e motivazione sintetica.

## 2. Stato, perimetro e dipendenze

### Stato

**APPROVED** indica il contratto V1, non codice **IMPLEMENTED**. F011 resta da implementare e il comportamento runtime è **NOT VERIFIED**. La produzione di attestazioni fidate è **DEFERRED** a F012.

### In scope

- Scansione lessicale Python limitata sui chunk autorizzati da F008.
- Fusione RRF fissa dei due canali completi, deduplicazione per chunk ID e tie-break stabile.
- API di libreria in sola lettura con readiness esplicita e output tipizzato.
- Nessuna affermazione sulla qualità senza benchmark.

### Fuori scope

- SQLite FTS5, backend lessicali pubblici, pesi configurabili, fallback e successo ibrido degradato.
- Produzione di readiness e indicizzazione (F012), reranking LLM, trasporto cloud e nuove API CLI.

### Dipendenze

- [F008 — Knowledge Store](F008-knowledge-store.md)
- [F009 — Embedding Provider](F009-embedding-provider.md), tramite F010
- [F010 — Semantic Search](F010-semantic-search.md)
- [Contratto condiviso E02](E02-SHARED-CONTRACT.md)

### Vincoli trasversali

- Python 3.13; gestione dipendenze e comandi tramite `uv`.
- Standard library preferita; ogni nuova dipendenza deve essere motivata, pin/lock aggiornata e verificata.
- Architettura modulare, type hints completi sulle API pubbliche e docstring sui contratti non ovvi.
- V1 locale, senza nuove dipendenze o trasporto di rete. La composizione fidata seleziona provider F009 locali; il registry non è un sandbox.
- Nessuna dipendenza runtime, import, file generato o configurazione obbligatoria di Sertor.
- Compatibilità con le API e i test esistenti; modifiche breaking richiedono decisione architetturale separata.
- Determinismo ove possibile: ordinamenti, ID, serializzazioni e tie-break devono essere documentati.
- Nessun commit, push, merge o modifica distruttiva durante l’implementazione senza approvazione umana esplicita.

## 3. Requisiti funzionali

### Input

- Query, `top_k`, filtri comuni e, per la ricerca ibrida, uno spazio F009 esplicito.
- Handle F008 in sola lettura e readiness iniettati dalla composizione fidata; per la ricerca ibrida, anche il registry F009. Le liste dei canali sono interne, non input utente.

### Comportamenti obbligatori

- Match per token interi; due canali completati e coerenti per la ricerca ibrida.
- RRF riproducibile dai rank esposti, deduplicazione tra canali e ordinamento deterministico.
- Mai restituire troncamenti dovuti a limiti, dinieghi o guasti come risultati completi.
- Nessuna affermazione sulla qualità senza benchmark.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Decisioni architetturali e variazioni rispetto a v1.0

| ID | Contratto V1 | Alternativa rinviata o esclusa | Stato |
|---|---|---|---|
| F011-D01 | Scansione Python autorizzata via F008; token Unicode interi, NFC e casefold solo per il match, score intero. | FTS5-first con fallback (v1.0), indice separato, plugin lessicali pubblici. | **APPROVED** |
| F011-D02 | RRF non pesata, costante 60, profondità fissa 100 per canale, confronto razionale esatto e ID crescente a parità. | Somma di score normalizzati e pesi configurabili (v1.0). | **APPROVED** |
| F011-D03 | Readiness fidata ed esplicita per entrambi i canali, token/scope identici, copertura completa, nessuna degradazione. | Disabilitazione del ramo o degradazione esplicita configurabile previste da v1.0; nessuna degradazione silenziosa. | **APPROVED** |
| F011-D04 | Composizione di API pubbliche F008/F010, letture protette, rilettura vincitori e token finale; nessuna mutazione o retry. | SQL privato, fusione delle sole proiezioni senza rivalidazione, avanzamento F005. | **APPROVED** |
| F011-D05 | Budget cumulativi e inclusivi; superamento esplicito tutto-o-errore. | Scansione illimitata o risultati parziali. | **APPROVED** |
| F011-D06 | API tipizzate, output immutabile e versionato, errori redatti con categorie fisse; sola libreria locale. | Eccezioni raw, catene non verificabili, CLI e trasporti nuovi. | **APPROVED** |

**Variazioni approvate rispetto a v1.0:** la scansione Python sostituisce FTS5-first; la RRF fissa sostituisce pesi configurabili e somma normalizzata; la ricerca ibrida richiede entrambi i canali, senza fallback silenzioso né successo degradato a un solo canale.

Python e FTS5 non sono backend intercambiabili per V1: F008 non ha uno schema FTS5 né un'API pubblica per `MATCH`. Non si modifica F008, F009 o F010; non si riusano helper privati. Le firme seguenti sono approvate ma non disponibili nel codice.

### Firme pubbliche approvate — `monthasdevmind.knowledge.search.hybrid`

`Path`, `StrEnum`, `Literal` e `dataclass` sono standard. `KnowledgeStore` e `StoreToken` sono di F008; `EmbeddingSpace` e `ProviderRegistry` sono di F009; `ReadinessDescriptor` e `SemanticHitMetadata` sono di F010. Tutti i record sottostanti sono frozen, slotted e keyword-only, con `repr` senza dati.

```python
class RankFusionStrategy(StrEnum):
    RRF = "rrf-v1"

@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class LexicalReadinessDescriptor:
    store_token: StoreToken
    expected_chunks: int
    source_file: Path | None = None
    file_suffix: str | None = None
    tokenizer_version: Literal["unicode-token-v1"] = "unicode-token-v1"

@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class HybridReadinessDescriptor:
    lexical: LexicalReadinessDescriptor
    semantic: ReadinessDescriptor

@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class LexicalHit:
    chunk_id: str
    source_file: Path
    excerpt: str
    metadata: SemanticHitMetadata
    lexical_score: int
    rank: int

    def to_dict(self) -> dict[str, object]: ...

@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class SearchHit:
    chunk_id: str
    source_file: Path
    excerpt: str
    metadata: SemanticHitMetadata
    lexical_score: int | None
    semantic_score: float | None
    lexical_rank: int | None
    semantic_rank: int | None
    combined_numerator: int
    combined_denominator: int
    rank: int

    @property
    def combined_score(self) -> float: ...

    @property
    def reason(self) -> Literal["lexical", "semantic", "both"]: ...

    def to_dict(self) -> dict[str, object]: ...

class LexicalSearch:
    def __init__(
        self, *, store: KnowledgeStore,
        readiness: LexicalReadinessDescriptor | None = None,
    ) -> None: ...

    def search(
        self, query: str, /, *, top_k: int = 10,
        source_file: Path | None = None, file_suffix: str | None = None,
    ) -> list[LexicalHit]: ...

class HybridSearch:
    def __init__(
        self, *, store: KnowledgeStore, providers: ProviderRegistry,
        readiness: HybridReadinessDescriptor | None = None,
        strategy: RankFusionStrategy = RankFusionStrategy.RRF,
    ) -> None: ...

    def search(
        self, query: str, /, *, space: EmbeddingSpace, top_k: int = 10,
        source_file: Path | None = None, file_suffix: str | None = None,
    ) -> list[SearchHit]: ...
```

L'handle fidato è già aperto in `READ_ONLY` dal chiamante, che ne mantiene il lifecycle. Nessuna apertura, registrazione provider o I/O negli import o costruttori. `strategy` accetta solo il membro RRF, non stringhe o pesi. Non si espongono cursori, modalità degradate o codec di readiness.

### Query, filtri e match lessicale

- `query` è un `str` esatto, non vuoto né solo whitespace, UTF-8 strict entro 8.192 byte. Lessicale e ibrido usano gli stessi limiti lessicali; F010 riceve sempre il testo originario, preservando BOM, composizione Unicode e newline. `top_k` è `int` esatto, mai booleano.
- `source_file` è `Path` relativo canonico F008, con spelling/case esatti (confrontare la forma POSIX, non l'uguaglianza Windows di `Path`). `file_suffix` è l'ultimo `Path.suffix`, esatto e case-sensitive: un solo punto iniziale, almeno un carattere successivo, nessun altro punto, separatore, whitespace, controllo o surrogato. I filtri si intersecano; coppia esatta rispetto all'attestazione, `None` significa assenza del filtro. F008 autorizza le pagine prima di applicare il suffisso, che non è un confine di accesso.
- `unicode-token-v1`: proiezione `NFC(casefold(NFC(text)))` del testo, con le tabelle Unicode di CPython 3.13 (15.1). Un token inizia con una lettera (`L*`), numero (`N*`) o `_`; prosegue con gli stessi caratteri o con un segno combinante (`M*`). Un segno senza token attivo non lo inizia. Ogni altro carattere separa. Nessun operatore, frase, glob, stemming o match parziale; si confronta solo `Chunk.content`. Contare le occorrenze query prima di deduplicare; un token query oltre il limite non viene troncato. Un testo query valido ma senza token completa comunque la scansione lessicale e restituisce zero match.
- Score lessicale = numero di termini query distinti trovati integralmente nel chunk; solo score positivi entrano nel ranking. Ordinamento per score intero decrescente e ID canonico `c1:` crescente, rank da 1. Conservare l'originale per digest, percorsi, offset ed excerpt; non salvare la proiezione lessicale. La ricerca autonoma restituisce al massimo K hit dopo i controlli finali.

### Fusione, ranking e serializzazione

Entrambe le liste devono completarsi con successo. Per la ricerca ibrida si usano al massimo i primi **100** candidati di ciascun canale, indipendentemente da `top_k`; i rank di canale sono consecutivi da 1. Per ogni ID dell'unione:

```text
RRF(chunk_id) = sum(1 / (60 + rank_channel(chunk_id))
                    for channel in (lexical, semantic)
                    if chunk_id appears in that channel)
```

Assenza dalla lista completata = contributo zero, non uno score nativo zero. Uno score cosine zero o negativo resta un contributo valido se il candidato è presente. Ogni ID compare una sola volta nell'unione; ripetizioni entro lo stesso canale, rank non consecutivi o riferimenti discordanti per lo stesso ID sono corruzione. Ordinare per RRF razionale esatta decrescente (ad es. con `fractions.Fraction`), quindi ID crescente nelle parità esatte; nessuna approssimazione o epsilon prima di ordinare. Rank finali da 1, prima K dopo la fusione. Non è fusione esaustiva del corpus; l'ordinamento resta condizionato dai rank F010, inclusi i quasi-pareggi binary64.

`LexicalHit.to_dict()` esporta i suoi sei campi e `schema_version: 1`. `SearchHit.to_dict()` esporta tutti i suoi campi, le proprietà `combined_score` e `reason`, e `schema_version: 1`. Almeno un canale deve essere presente; score e rank di un canale assente sono entrambi `null`. I rank sono interi esatti in `1..100`; `lexical_score` è un intero esatto in `1..32` e `semantic_score` è finito in `[-1, 1]`. Numeratore e denominatore sono interi positivi in forma ridotta, coerenti con i rank; `combined_score` è la loro divisione in binary64, soltanto informativa. `reason` è determinato dai canali presenti. Non ci sono timestamp o altre chiavi. I costruttori rifiutano record incoerenti con `InvalidHybridArgumentError`; una proiezione incoerente restituita da una dipendenza è corruzione.

Per entrambi i record: percorso relativo POSIX, ID F006, `metadata` con solo `generation`, `start_offset`, `end_offset`, `start_line`, `end_line` (offset semiaperti in code point; entrambe le righe `null` se assenti). Excerpt dal chunk originale riletto: prefisso lungo `min(240, len(content) - 1)` code point; vuoto per un chunk di un carattere. È testo autorizzato, **non** markup sicuro: il consumatore deve applicare escaping nel proprio contesto. Nessun hash, vettore, token store, simbolo o metadato arbitrario in wire o diagnostica.

### Readiness e consistenza

**Readiness non è autorizzazione e non prova autonomamente la completezza del corpus.** Descrittori immutabili provenienti esclusivamente dalla composizione fidata; non si accettano dalla query e non si inferiscono da righe, vettori, una pagina vuota o un conteggio costruito durante la ricerca. F011 V1 non produce attestazioni di readiness, neppure per la produzione. Emissione, persistenza e aggiornamento delle attestazioni fidate restano responsabilità di F012 (**DEFERRED**); senza F012 o una fonte fidata verificata separatamente non si dichiara pronta una composizione produttiva.

1. Prima di pagine o provider: validare tipi esatti, filtri, token completo (`store_id`, `repository_id`, `policy_fingerprint`, `store_revision`), versione del tokenizer e conteggio atteso intero non negativo, non booleano. Per hybrid, richiedere token, coppia di filtri e conteggi identici nei descrittori e verificare lo spazio F009 esatto a cinque campi (`provider`, `model`, `version`, `dimension`, `normalization`). Confrontare il token attestato con `observe_store()`. Nessuna estensione implicita dello scope.
2. Il canale lessicale usa `iterate_chunks(path=…, space=None, include_embedding=False, limit=32, cursor=…)`: `space=None` non filtra lo spazio. Contare tutti i chunk autorizzati nello scope prima del match, inclusi quelli che non trovano termini. Il semantico usa `SemanticSearch.search(..., space=…, top_k=100, source_file=…, file_suffix=…)`, con il descrittore F010 e un adattatore **privato F011** che implementa il `VectorIndex` pubblico sullo stesso handle. L'adattatore proietta embedding per pagine e ricontrolli interni F010 come in 2C-A. F008 filtra lo spazio esatto, F010 verifica il proprio conteggio prima del Top-K. La composizione richiede la copertura dello stesso corpus: nello stesso token/scope la proiezione semantica è un sottoinsieme della scansione lessicale; la doppia verifica dello stesso conteggio attestato rifiuta embedding mancanti senza dedurre completezza del filesystem. Meno record del previsto = copertura incompleta; più record o record invalidi = corruzione.
3. Usare cursor opachi fino alla pagina terminale, anche a heap piena; nessuna paginazione pubblica. Rifiutare cursori ripetuti, ID duplicati e ordine non crescente `(percorso POSIX, ordinale, ID)`. Confrontare `observe_store()` anche fra i canali. Richiedere successo di entrambi: `expected_chunks == 0` e scansioni riuscite sotto la readiness corrente consentono `[]`; su corpus popolato la lista lessicale può essere vuota senza errore. Un canale mancante, incompleto, revocato o indisponibile non è una lista vuota e non consente degradazione. Per un solo canale intenzionale utilizzare `LexicalSearch` o F010 direttamente.
4. Rileggere i vincitori finali con `get_chunk()`: confrontare ID, repository, percorso esatto, generazione e digest della proiezione lessicale se disponibile; F010 non esporta un digest, quindi per una hit solo semantica verificare l'identità F006 e la validazione digest/slice F008 senza inventarne uno. Richiedere `include_embedding=True` solo per i vincitori con contributo semantico nella rilettura puntuale F011 e verificare lo spazio esatto; per i soli lessicali usare `False`. Costruire metadati ed excerpt dalla rilettura dopo i controlli. Verificare il token finale anche senza hit. Lookup assente o riferimenti cambiati = errore stale; payload invalido = corruzione. Non c'è retry, lease filesystem o snapshot atomico tra database e sorgenti.

### Budget inclusivi e cumulativi

| Risorsa | Limite V1 approvato |
|---|---:|
| Query strict UTF-8 | 8.192 byte |
| Token query normalizzati | 32 occorrenze prima della deduplica; 128 code point per token |
| Paginazione per canale | 32 righe richieste per chiamata, 320 chiamate massime |
| Scansione per canale | 10.000 record consegnati, 64 MiB (67.108.864 byte) cumulativi di `Chunk.content` in UTF-8 |
| Scoring semantico | 8.388.608 coordinate (limite F010 invariato) |
| Fusione | 100 candidati per canale, 200 ID distinti nell'unione; `top_k` 1–100, default 10 |
| Output | Al massimo K hit; 240 code point per excerpt e sempre meno del chunk |

Contare ogni pagina anche se vuota o terminale, e record/byte prima del suffisso o del match. Il tetto per canale implica al massimo 640 chiamate, 20.000 record e 128 MiB nelle due scansioni, contando le visite ripetute. Nessuna elaborazione di ranking da una pagina che eccede il budget; nessuna chiamata oltre il limite. Le riletture sono separate: al massimo 100 lookup interni F010 e K finali. Scorrere una pagina alla volta, heap limitate e riferimenti minimi; non accumulare testo o tutti i token del corpus. Superamento = `HybridLimitError`, mai un prefisso di successo. Questi limiti non garantiscono CPU, RSS, tempo reale, righe visitate internamente da SQLite o letture protette ripetute; un chunk viene normalizzato per volta e nessun budget è un benchmark.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Gerarchia pubblica approvata

Ogni classe ha firma `() -> None`, messaggio fisso uguale a `category: ClassVar[str]` (nome in snake_case senza `Error`). Nessun payload o argomento testuale. La gerarchia è comune a `LexicalSearch` e `HybridSearch` e non modifica le eccezioni F010.

```text
HybridSearchError(Exception)
  InvalidHybridQueryError(HybridSearchError, ValueError)
  InvalidHybridArgumentError(HybridSearchError, ValueError)
  HybridLimitError(HybridSearchError)
  HybridNotReadyError(HybridSearchError)
    StaleHybridReadinessError(HybridNotReadyError)
    IncompleteHybridCoverageError(HybridNotReadyError)
  IncompatibleHybridSpaceError(HybridSearchError)
  InvalidHybridQueryVectorError(HybridSearchError)
  HybridIndexCorruptionError(HybridSearchError)
  HybridAccessDeniedError(HybridSearchError)
  HybridPolicyChangedError(HybridSearchError)
  HybridSourceChangedError(HybridSearchError)
  StaleHybridSearchError(HybridSearchError)
  HybridDependencyError(HybridSearchError)
    HybridConfigurationError(HybridDependencyError)
    HybridTimeoutError(HybridDependencyError)
    HybridCancelledError(HybridDependencyError)
    HybridUnavailableError(HybridDependencyError)
```

Query invalida = `InvalidHybridQueryError`; filtri/K/strategia/tipo di spazio invalidi = `InvalidHybridArgumentError`; sforamento = `HybridLimitError`. Descrittore assente o invalido = `HybridNotReadyError`; token attestato obsoleto o non uguale tra i due descrittori = `StaleHybridReadinessError`; scope non attestato, conteggi attestati diversi o deficit dopo la scansione = `IncompleteHybridCoverageError`; spazio diverso con attestazione altrimenti valida = `IncompatibleHybridSpaceError`. Dare precedenza a token, poi scope/conteggio, poi spazio prima di eseguire i canali. Output query F010 invalido = `InvalidHybridQueryVectorError`. Record/proiezioni/rank corrotti o conteggio eccedente = `HybridIndexCorruptionError`; cursore obsoleto, lookup scomparso o revisione cambiata durante la ricerca = `StaleHybridSearchError`.

Tradurre errori pubblici F008/F010 mantenendo le distinzioni per diniego, cambio policy, sorgente cambiata, configurazione, timeout/busy, cancellazione e indisponibilità. Non tentare di ricostruire una revoca già classificata da F008 come cursore stale. `HybridUnavailableError` è condiviso per store/provider; altri guasti tecnici non classificati = `HybridDependencyError`. Non intercettare gli interrupt di processo. Ricostruire errori fissi e omettere `__cause__` e `__context__`, anche con un `except` del chiamante attivo; non esportare traceback locals. Questo sostituisce l'obbligo generico di chaining di v1.0.

### Sicurezza e privacy

- Stessi filtri e stesso handle autorizzato F008/F004; non aprire sorgenti o SQLite direttamente. Un agente, una readiness o un cursore non concedono accesso. Un diniego durante una pagina invalida la richiesta anche per una riga fuori suffisso.
- Nessuna query, percorso, sorgente, excerpt, token, hash, vettore o payload sensibile in errori, log o `repr`. L'export autorizzato è per i consumatori, non per la diagnostica.
- Nessun egress, subprocess, esecuzione sorgenti, fallback provider o invio a Sertor da F011. Impiegare solo provider locali fidati, senza supporre che un nome di spazio li isoli.
- Nessuna scrittura, cache persistente, indicizzazione o aggiornamento del baseline F005. Mutazioni con F023/F036 e produzione di attestazioni F012 fuori perimetro.

### Rischi residui e rinvii

- TOCTOU filesystem e revoche; nessuna atomicità DB/filesystem. Una scrittura estranea può invalidare l'intera ricerca.
- Scansioni ampie, pagine accorciate, I/O protetto ripetuto e spazi sparsi possono amplificare CPU e memoria; l'impatto non è ancora misurato. I budget non sono garanzie rigide di CPU o RSS. Aumentare i limiti o introdurre FTS5 richiede misure e approvazione separata.
- Recall limitato alla top-100 di ciascun canale, quasi-pareggi semantici dipendenti dalla piattaforma e nessuna affermazione di qualità; il provider hash F009 non è un modello di qualità semantica.
- Excerpt, percorsi, score e rank autorizzati restano dati derivati sensibili; la disponibilità produttiva dipende da attestazioni fidate F012 o fonte verificata separatamente.

## 6. Piano di test

### Test unitari obbligatori

- [ ] Token Unicode, NFC/NFD, casefold (anche espansione), segni combinanti, `_`, punteggiatura, match intero, termine ripetuto e ordinamento; originali BOM/CRLF invariati per F010; query vuota, tipo/surrogati invalidi e limite byte/token esatto e oltre.
- [ ] RRF nota con soli lessicali, soli semantici e comuni; cosine zero/negativa; parità razionale con rank scambiati e ID crescente; input permutati, duplicati entro/tra canali e riferimenti discordanti; `top_k`, limite 100 e unione 200.
- [ ] Descrittori immutabili, token/scope esatti, conteggi e spazio incompatibile; ready-empty distinto da mancante, stale, incompleto o corrotto. Nessuna inferenza o ramo disabilitato.
- [ ] Versione e allowlist JSON, rank e score null coerenti, excerpt breve in code point; `repr`, cause, contesti e traceback standard senza secret sentinel, anche in `except` attivo; timeout/cancellazione/indisponibilità distinti.

### Test di integrazione obbligatori

- [ ] F008 SQLite `READ_ONLY` con repository temporanei, F010 reale e F009 locale controllato. Stessi token, corpus e scope; percorso, suffisso e intersezione con case esatto; copertura incompleta per embedding mancante; corpus vuoto e canale lessicale senza match.
- [ ] Diniego (anche fuori suffisso), policy revocata, sorgente stale, cursore stale, scrittura fra canali/pagine o durante la rilettura, spazio cambiato, token finale anche senza hit. Nessuna ripartenza, parziale o scrittura.
- [ ] Budget pagina/record/byte/coordinate esatti e oltre, conteggio prima del filtro, pagine corte, nessuna elaborazione della pagina fuori budget, nessuna esposizione di vettori né egress o avanzamento F005.
- [ ] Suite F001–F010, Alpha CLI e nuovi F011; CPython 3.13 su Windows/Linux/macOS, con skip motivati e risultati effettivi per piattaforma.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Ogni punteggio combinato è riproducibile dai contributi esposti.
- [ ] Nessun hit viola i filtri.
- [ ] Entrambi i canali validano la copertura attestata dello stesso corpus e i vincitori sono riletti prima del token finale; errore esplicito in assenza di readiness o al superamento dei limiti.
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
uv run ruff check src
uv run ruff format --check src
git status --short
git diff --check
```

Se la suite completa non è eseguibile, eseguire almeno i test mirati e dichiarare esplicitamente cosa non è stato verificato. Non scrivere “tutto passa” senza riportare i comandi eseguiti e i relativi exit code.

## 9. Prompt operativo originario (storico)

Testo v1.0 conservato per tracciabilità. Non è un mandato di implementazione e non prevale sul contratto approvato in v1.2.

```text
Implementa la feature F011 — Hybrid Search di MonthasDevMind.

CONTESTO
- Epic: E02 — Knowledge Engine
- Modulo primario: monthasdevmind.knowledge.search.hybrid
- Dipendenze funzionali: F008, F010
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
1. Baseline lessicale SQLite FTS5 quando disponibile, con fallback chiaramente segnalato.
2. Fusione predefinita Reciprocal Rank Fusion o somma normalizzata; formula documentata.
3. Deduplicazione per chunk ID.
4. Tie-break stabile.
5. Configurazione pesi validata e normalizzata.
6. Possibilità di disabilitare un ramo senza cambiare contratto.
7. Nessuna affermazione sulla qualità senza benchmark.

TEST MINIMI
- Match solo lessicale, solo semantico e comune.
- Deduplicazione e formula RRF.
- Pesi invalidi e ramo indisponibile.
- Filtri coerenti.
- Tie-break e top_k.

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
| 2026-12-11 | 1.1 | Freeze documentale, PROPOSED | D01–D06, firme, budget, readiness e test proposti. F011 non implementata; approvazione di Hervé richiesta. |
| 2026-12-11 | 1.2 | Approvazione registrata, APPROVED | Hervé ha approvato F011-D01–D06 in fase 1.3. Firme e budget v1.1 invariati; attestazioni fidate rinviate a F012. F011 non implementata. |

### Esito implementazione

Da compilare dopo l’implementazione con: file modificati, decisioni, test eseguiti, risultati, limiti residui e approvazione umana. Questa sezione non deve essere precompilata con risultati presunti.
