# F012 — Incremental Indexing

> **Epic:** E02 — Knowledge Engine
> **Stato:** APPROVED — architettura V1, contratti 2A, accesso protetto, supporto piattaforme e contratto privato delle evidenze. Produzione delle evidenze e pianificazione F012 non implementate; fase 2B bloccata.
> **Modulo primario:** `monthasdevmind.knowledge.indexing`
> **Versione specifica:** 1.10
> **Ultimo aggiornamento:** 2026-12-12
> **Approvazione:** Hervé, 2026-12-11, fase 1.3. Registrazione documentale; nessuna autorizzazione a commit o mutazioni di produzione.
> **Approvazione dei chiarimenti v1.4:** Hervé, 2026-12-11, fase 2A-C2. Solo registrazione documentale; nessuna autorizzazione a implementazione o commit.
> **Approvazione dei requisiti v1.6:** Hervé, 2026-12-11, fase 2B-C2. Solo registrazione documentale; nessuna autorizzazione a implementazione o commit.
> **Approvazione piattaforme V1:** Hervé, 2026-12-11, fase 2B-H1B. Opzione C approvata; nessuna autorizzazione a implementazione o commit.
> **Approvazione del contratto privato v1.9:** Hervé, 2026-12-12, fase 2B-E1A. Registrazione documentale; nessuna autorizzazione a implementare o a eseguire il commit.

## 1. Obiettivo e risultato atteso

Aggiornare l’indice elaborando soltanto aggiunte, modifiche ed eliminazioni confermate.

### Risultato osservabile

- Report tipizzato con esito, conteggi e motivi per item; piano separato dall'esecuzione.
- Pubblicazione atomica del singolo batch F008; readiness emessa separatamente, solo dopo verifica.

## 2. Stato, perimetro e dipendenze

### Stato

| Stato | Perimetro |
|---|---|
| **APPROVED** | Hervé ha approvato F012-D01–D07, i massimi numerici V1, il freeze delle firme e dei campi v1.2 (invariati in §4) e l'opzione C per il supporto piattaforme (§5). Ownership, isolamento, recovery e readiness sono requisiti, non verifiche di implementazione. |
| **IMPLEMENTED** | A `e9f73f0` sono presenti modelli passivi e primitive private di accesso rigoroso con gate; non costituiscono pianificazione, esecuzione o abilitazione produttiva F012. Le API F004–F011 citate restano invariate. |
| **APPROVED (2B-E1A)** | Contratto privato di osservazione/evidenza e passaggio dell'inventario precedente (§5). Nessuna nuova API pubblica o autorizzazione a implementare; emissione dell'inventario fidato **DEFERRED**. |
| **VERIFIED** | Firme e vincoli upstream riscontrati nei sorgenti a `caba04e`; P2-01–P2-08 E02 e le decisioni F010/F011 restano normativi nei rispettivi perimetri. |
| **NOT VERIFIED** | Discovery F012 limitata, provenienza e isolamento del writer, gate e rilascio dopo crash, durabilità e recovery, correttezza runtime, prestazioni e portabilità multipiattaforma. |
| **DEFERRED** | Autorizzazione e abilitazione produttiva F023/F036; ulteriori esclusioni sotto «Fuori scope». |

### In scope

- Aggiunti/modificati: policy, read, chunk, embed, store.
- Eliminazioni verificate: rimuovere il documento e i suoi figli tramite F008; esclusione e incertezza restano distinte.
- Skip solo se fonte e pubblicazione corrente sono compatibili e complete; un cambio di solo mtime non richiede rechunking.
- Dry-run rigoroso, al massimo un batch atomico per job, riconciliazione esplicita e readiness separata.

### Fuori scope

- Scheduling e file watching; responsabilità E05.
- **DEFERRED:** avanzamento/replace del baseline F005, best-effort, checkpoint multi-batch, retry automatici, persistenza/trasporto delle attestazioni, cache durevole, CLI e cloud. Nessuna integrazione F013+. Le mutazioni di produzione restano subordinate ai contratti approvati F023/F036.

### Dipendenze

- [F005 — Repository Change Detection](../E01-repository-intelligence/F005-repository-change-detection.md)
- [F007 — Code-Aware Chunker](F007-code-aware-chunker.md)
- [F008 — Knowledge Store](F008-knowledge-store.md)
- [F009 — Embedding Provider](F009-embedding-provider.md)
- [F006 — Text Chunker](F006-text-chunker.md), [F010 — Semantic Search](F010-semantic-search.md), [F011 — Hybrid Search](F011-hybrid-search.md)
- [Contratto condiviso E02](E02-SHARED-CONTRACT.md); accesso protetto F004.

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

- Vista corrente verificata, inventario pubblicato fidato quando presente, policy F004, pipeline versionata e spazio F009 esatto. Un `ChangeSet` isolato non prova provenienza, copertura o assenza.
- Budget espliciti, modalità dry-run e autorizzazione F008 obbligatoria all'esecuzione mutante.

### Comportamenti obbligatori

- Pianificare e validare prima di pubblicare. Riconciliare replay o crash contro lo stato osservato; mai riutilizzare alla cieca piano, token o autorizzazione.
- Nessun avanzamento F005 e nessuna readiness implicita, neppure dopo commit o con zero risultati.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Decisioni architetturali

| ID | Requisito V1 | Alternativa non scelta | Sicurezza / compatibilità | Test discriminante | Implementazione da verificare | Stato |
|---|---|---|---|---|---|---|
| F012-D01 | Piano protetto, dry-run terminale; inventario con discovery limitata fuori da F005. | `detect_changes()` o limite soltanto a scansione conclusa. | Nessun DB/baseline mutato; F005 invariato. | Bootstrap, dry-run su DB assente, traversal oltre cap. | Adapter limitato da convalidare contro F005. | **APPROVED** |
| F012-D02 | Baseline indipendente; un intento privato per batch e riconciliazione esplicita pre/post. | Replay automatico o transazione distribuita. | Nessun avanzamento F005 né fiducia in un record mancante. | Crash a ogni confine, diff pre/post e recovery negato. | Backend durevole e autorità recovery. | **APPROVED** |
| F012-D03 | Reuse protetto esatto; provider fidato configurato a 32 elementi per batch. | Cache cross-repository o lettura privata di generazioni obsolete. | F006–F009 invariati; nessun egress/fallback. | Digest, spazio, pipeline, copertura e conteggio dispatch. | Validazione della composizione locale di produzione. | **APPROVED** |
| F012-D04 | Store dedicato, unico writer isolato, gate non bloccante del sistema operativo e un batch con CAS per target F008. | Writer indipendenti coordinati solo via lock SQLite/token. | Nessuna CAS globale inventata; caller non può bypassare il gate. | Contesa, owner crash, writer estraneo, invalidazione, rollback. | Prova multipiattaforma dell'isolamento e del gate. | **APPROVED** |
| F012-D05 | Inventario indipendente; `observed_snapshot` monouso, emissione esplicita per scope esatto. | Conteggio righe o descrittori cached/rinnovati automaticamente. | Nessuna autorità dai descrittori; F010/F011 invariati. | Zero-chunk mancante, extra, scope e token stale, apertura/scrittura concorrente. | Evidenza operativa di ownership; nessuna garanzia live. | **APPROVED** |
| F012-D06 | Autorità distinta per lettura, mutazioni, recovery ed emissione; fail-closed e diagnostica redatta. | Authorizer permissivo, adozione automatica o purge su esclusione. | F004/F008 invariati; abilitazione produttiva condizionata a F023/F036. | Diniego, revoca, esclusioni, cause/context e nessun egress. | Integrazione produttiva e operazioni amministrative separate. | **APPROVED** |
| F012-D07 | Cap numerici cumulativi, serializzazione F008 autorevole, cancellazione cooperativa. | Derivare RSS/tempo dal payload o spezzare il job. | Nessun prefisso mutante; limiti F008/F009 preservati. | Esatto/oltre cap e guasti/timeout durante verifica e commit. | Convalida dei contatori, del preflight e dei punti di cancellazione. | **APPROVED** |

### D01 — Pianificazione e dry-run

- **Iniziale:** usare tutti i file dell'inventario osservato a budget (§D07), anche quando `compare_snapshots(None, current)` restituisce un delta vuoto. `collect_snapshot(policy, ...)` è il riferimento F005 per la semantica, non prova un traversal a budget. Un bootstrap mutante richiede uno store preesistente con provenienza nota, inizializzato separatamente e con autorità esplicita. F012 non apre né crea database.
- **Incrementale:** confrontare l'ultimo inventario pubblicato fidato con la vista corrente via `collect_change_evidence(previous, current, policy)` e `compare_snapshots(previous, current, *, exclusions=…, verified_absent=…)`. F005 `VERIFY_ALL` legge e hasha i candidati; il risparmio riguarda chunking, embedding e scritture, non la discovery. Legare piano, snapshot, policy e repository; una lista di path o un delta non autenticato non basta.
- **No-op:** verificare la pubblicazione corrente, non solo il digest F005. Con zero mutazioni ammissibili non chiamare `apply_batch()`, non cambiare revisione o timestamp e non emettere readiness automaticamente. Un inventario mancante o non verificabile non è un no-op.
- **Dry-run:** piano terminale non eseguibile; nessuna creazione/apertura DB da parte di F012, chiamata provider, pubblicazione, scrittura del baseline, checkpoint o readiness. Sono ammessi discovery protetta, snapshot fidato fornito dal chiamante ed eventuali letture da un handle F008 già aperto in sola lettura. Senza handle o inventario non dichiarare completo il piano di mutazione: lo stato store resta non verificato. `RepositoryStateStore.load_baseline(*, policy_fingerprint=…)` è una lettura logica ma la prima connessione può creare il database e inizializzare lo schema; non usarla nel dry-run rigoroso. `detect_changes()` avanza il baseline anche senza modifiche e non va invocato.

Il piano lega internamente snapshot precedente/corrente, inventario, prove di assenza/esclusione, policy, pipeline, spazio, token e revisioni dei target osservabili. Classifica in ordine deterministico aggiunte, modifiche, sostituzioni a digest invariato, rimozioni, skip e casi non verificabili; il dry-run non attesta fattibilità del provider o dimensione esatta della pubblicazione. Il valore `undetermined` non diventa un piano mutante mediante conversione o riutilizzo.

### D02 — Baseline, crash e riconciliazione

Il baseline F005 non costituisce un registro dei commit F008. V1 non chiama `commit_baseline(snapshot, *, expected_baseline_id=…)` né `replace_baseline`; un avanzamento esplicito CAS richiede approvazione futura, dopo verifica F008, senza atomicità fra DB. Non riscrivere un baseline più recente.

**Intento locale durevole obbligatorio (APPROVED):** sotto il gate del writer (§D04), prima dell'unica chiamata mutante la composizione registra e conferma durevolmente un intento pendente con ID job, ownership, token pre-atteso, inventari pre e post attesi, target/azioni/CAS, evidenza di snapshot e impronte delle pubblicazioni attese (incluse proiezioni chunk/simboli/vettori e a zero chunk). Custodire fuori dalla root, con accesso privato come per lo store; nessun testo, vettore, credenziale, grant riutilizzabile o export diagnostico. Mantenere un solo intento pendente e l'ultimo inventario confermato; non è un checkpoint di lavoro né un'attestazione durevole. Non invocare `apply_batch()` se l'intento non è confermabile. Backend, aggiornamento durevole, recovery e gestione crash del registro sono **NOT VERIFIED**; senza questi prerequisiti, niente esecuzione mutante nella composizione produttiva.

| Interruzione | Comportamento |
|---|---|
| Prima o durante il provider | Nessun `apply_batch()` ammesso; scartare candidati/output volatili. Al restart verificare ownership e inventario confermato prima di un nuovo piano. |
| Dopo il provider, prima della transazione | Senza intento confermato non si è potuto mutare; con intento pendente assumere esito ignoto al restart anche se l'operatore ritiene che la chiamata non sia partita. |
| Durante la transazione | F008 e SQLite determinano commit o rollback del singolo batch. Processo interrotto o `CommitOutcomeUnknownError` non prova rollback. Non rilanciare il batch. |
| Dopo commit, prima dell'inventario confermato/ricevuta | Nessuna readiness. Riconciliare con l'intento; non dichiarare rollback né ripetere le mutazioni. |
| Dopo conferma, prima/durante emissione readiness | Le attestazioni non sono persistite: un crash azzera la capacità di usarle. Con inventario confermato, serve una nuova emissione esplicita dopo verifica; non ripubblicare i dati. |

**Recovery autorizzato separatamente:** acquisire il gate locale, verificare epoca/ownership/autorità e la catena dell'intento e confrontare lo stato sotto token stabile con `observe_store()`, `observe(path)`, `get_document(path)`, pagine e lookup protetti. Controllare generazioni, digest/dimensione, pipeline/spazio, identità/ordine dei chunk, simboli e vettori, documenti vuoti attesi e assenze, e verificare nuovamente la vista sorgenti. Per `not_applied` occorre il token pre e la corrispondenza integrale dello stato pre; per `applied` occorre la stessa epoca, il passaggio di revisione atteso per quel batch e la corrispondenza integrale dello stato post. Non creare intenti mutanti per un no-op noto; un caso non distinguibile o non verificabile rimane ignoto. Se protezioni F008 negano fonte, digest o slice, non bypassarle per completare la prova. Una conferma riconciliata aggiorna soltanto il registro di ownership; non invoca altre mutazioni né emette readiness. Intento assente, manomesso o ambiguo con stato non comprovabile, writer estraneo o token divergente: quarantena logica `not_ready`. Solo una nuova operazione esplicitamente autorizzata può uscire dalla quarantena, mediante prova o nuovo bootstrap; mai un replay automatico. Nessuna atomicità tra registro, filesystem, provider, baseline e SQLite.

### D03 — Ingestione e riuso

`KnowledgeStore.admit_source(path)` restituisce testo UTF-8 originale, digest raw, dimensione e legame repository/policy. Confrontare con la vista pianificata e usare lo stesso buffer in `TextChunker.chunk_text(text, source_file)` o `CodeAwareChunker.chunk_text(text, source_file, *, language=None)`. Conservare BOM, CRLF, coordinate in code point, ID `c1:`, metadati/simboli F007 e fallback tipizzato. Non riscrivere il testo e non chiamare `chunk_file()` su un buffer già ammesso. La discovery F005 e la rilettura di ammissione F008 prima della pubblicazione restano letture distinte.

Saltare una pubblicazione solo se digest raw, policy, fingerprint canonico della pipeline, spazio a cinque campi e copertura completa concordano. Riutilizzare un vettore solo se una lettura pubblica protetta prova autorizzazione corrente, generazione attiva, corrispondenza del digest UTF-8 esatto del chunk, pipeline e spazio identici, vettore valido e copertura completa della pubblicazione di origine. Non riutilizzare da altri repository, spazi ignoti, fonti vecchie non autorizzate, cache nascoste o SQL privato. F008 può negare la rilettura della vecchia generazione quando la sorgente corrente non coincide: non aggirarlo. Rigenerare i mancanti con `ProviderRegistry.resolve(space)` e `embed_texts(texts)`, in sequenza e senza retry/fallback. Comporre un `EmbeddingSet` completo in ordine di ordinale, anche vuoto con spazio esplicito. Un errore provider tardivo impedisce l'intero batch; il provider hash non attesta qualità semantica.

### D04 — Pubblicazione e CAS

Preparare e validare tutte le `Publication` tipizzate, le prove di cancellazione e i target prima di mutare. Chiamare al massimo una volta `apply_batch(changes, *, authorization=…)`, solo con target distinti e autorizzazione esplicita. `Upsert` copre sorgente nuova/digest cambiato, `Replace` pubblicazione diversa con digest raw invariato, `Delete` rimozione verificata. Un rename consuma due target. F012 applica i propri cap prima di invocare F008 e delega il conteggio canonico finale al preflight di `apply_batch()`, che rifiuta l'eccedenza prima della transazione. Non esiste uno stimatore pubblico F008 del payload: non importare helper privati né promettere una stima canonica esatta in dry-run.

Il CAS F008 usa la generazione dei documenti presenti o la revisione store per le assenze, contro un unico stato pre-scrittura. `apply_batch()` non accetta un `StoreToken` globale atteso; una scrittura estranea può lasciare validi i token dei documenti presenti. Occorrono proprietà documentata dello store e coordinamento dei writer per poter emettere ricevute fidate; osservazioni esterne non sostituiscono un CAS globale. Una mutazione materiale avanza la revisione e le generazioni cambiate; un replay identico con token corrente non scrive, ma un token stale fallisce. Non ritentare il CAS. L'atomicità copre solo la transazione SQLite F008; filesystem, provider, baseline e readiness restano indipendenti. Nessun checkpoint multi-batch o best-effort V1.

**Unico writer mediato, non writer volontariamente cooperanti.** Una composizione locale fidata controlla tutti gli handle e i grant mutanti per lo store dedicato, comprese le operazioni amministrative `invalidate`; esegue le letture di search con handle F008 in sola lettura. I client/agent non ricevono accesso scrivibile, credenziali o evidenza di mutazione e non condividono l'identità di servizio. Imporre il confine con identità/processo isolati e ACL/mode dello storage, senza ampliare la DACL F008 per dare accesso diretto ai client. La sola modalità `READ_ONLY` di un handle, il `StoreToken`, SQLite e il possesso di un file di lock non escludono un processo con accesso diretto in scrittura. F008 non applica questo mandato da solo; se l'esclusività non è verificabile o si osserva un writer estraneo, bloccare mutazioni F012, ricevute e readiness. Un writer privilegiato con accesso fuori dal confine resta fuori garanzia.

**Gate locale obbligatorio (APPROVED):** lock esclusivo non bloccante del sistema operativo su oggetto stabile e privato provisionato fuori dalla root, identificato dalla risorsa fisica e dal record di ownership (non da path alias, PID o UUID che ruota a invalidazione). Il processo fidato detiene l'handle per l'intera sezione critica: rilettura di piano/inventario/token, provider se non ancora eseguito, intento, transazione, verifica e conferma. Usare lo stesso gate per amministrazione, recovery e coppia emissione/consumo readiness. Contesa: fallire esplicitamente, senza attesa F012, steal o retry. Rilasciare in `finally`; la chiusura dell'handle/processo deve rilasciare il lock kernel, non l'intento pendente. Non rimuovere o sostituire il file di lock per sbloccare. Un solo gate per operazione, mai bloccare più store o attendere il gate dentro una transazione SQLite; acquisire prima il gate e poi accedere allo store, senza callback rientranti. L'attesa lock interna F008 rimane distinta. Primitive, isolamento e rilascio dopo crash su Windows/POSIX sono **NOT VERIFIED**; nessuna garanzia di fencing verso writer non mediati.

### D05 — Readiness fidata e freschezza

Distinguere presenza di vettori, consistenza interna, copertura del corpus dichiarato e autorizzazione corrente. L'inventario atteso proviene dall'enumerazione protetta delle fonti ammissibili e da una pipeline nota, non dalle righe SQLite. Vincolare identità repository, fingerprint policy e pipeline, spazio F009 esatto, generazioni attive e `StoreToken` a quattro campi (`store_id`, `repository_id`, `policy_fingerprint`, `store_revision`). L'inventario include i documenti a zero chunk. Verificare tramite API pubbliche i documenti nominati (digest, generazione, spazio, conteggi), gli ID/ordinali dei chunk e le proiezioni vettoriali compatibili; una parità di conteggi con identità diverse non vale. Rifiutare record mancanti o extra, inconsistenze e drift durante le pagine; osservare il token prima e dopo la verifica.

**Ownership V1 (APPROVED, NOT VERIFIED):** uno store dedicato all'intero corpus ammissibile di una singola root canonica risolta, non a un sottoinsieme scelto dopo aver visto i risultati. La composizione registra al bootstrap autorizzato uno store F008 appena creato, con inventario vuoto noto e `StoreToken` osservato. Il registro privato lega root canonica, identità F005 (la root non è esposta da `StoreToken`), policy, risorsa fisica, UUID/epoca F008, perimetro di discovery, pipeline e spazio a cinque campi. L'inventario versionato conserva l'identità delle fonti esatte (anche vuote), digest/dimensioni, snapshot F005 osservato, generazioni e identità/proiezioni pubblicate. L'identità interna dell'inventario è il digest di un manifest canonico e versionato in ordine POSIX esatto, relativo a ownership, fonti e pubblicazioni; il record lega separatamente l'identificatore F005 e il token osservati. Né il digest né la presenza di un record di configurazione sono prova di provenienza da soli: il registro è custodito dal proprietario isolato con catena di transizioni da verificare. Dopo un restart occorre ristabilire questa prova e risolvere eventuali intenti pendenti prima di ogni nuova mutazione o attestazione.

Riutilizzare lo store solo con la stessa ownership, epoca, configurazione esatta e inventario confermato o riconciliato. Non adottare righe arbitrarie, svuotare store estranei o trasferire ownership implicitamente. Cambi di root, policy, pipeline, spazio, epoca o proprietario richiedono disabilitazione del vecchio binding e provisioning autorizzato di uno store nuovo per V1; migrazione/trasferimento in-place e inventario importato sono fuori perimetro. Una `invalidate` autorizzata resta operazione amministrativa distinta; non autorizza il riuso automatico dell'epoca nuova. F008 non enumera tutti i documenti: le pagine chunk non rivelano record extra a zero chunk. Per quelli, la completezza dipende dall'epoca vuota attestata, dalla catena del writer esclusivo e dalla verifica puntuale di **ogni** documento atteso, non da una pretesa scansione completa delle chiavi. Un record extra osservato, una catena non verificabile o store sconosciuto impediscono readiness.

Dopo verifica, emettere solo per la coppia esatta `(source_file, file_suffix)`; `None` significa filtro assente, entrambi `None` l'intero corpus, e il suffisso è esatto e case-sensitive. Derivare gli attesi per l'intersezione dall'inventario verificato, non da un descrittore più ampio o da conteggi DB. F010 usa `ReadinessDescriptor`; F011 usa `LexicalReadinessDescriptor` e `HybridReadinessDescriptor`, con lo stesso conteggio attestato per i due canali, la stessa coppia e lo stesso token. La composizione passa i descrittori esistenti ai costruttori, esegue la query con gli stessi filtri/spazio su handle F008 in sola lettura e non cambia i modelli, gli errori o i codec upstream. Readiness non è autorizzazione: F004/F008 e i controlli query restano attivi.

| Esito | Significato V1 |
|---|---|
| `ready_empty` | Inventario indipendentemente verificato con zero chunk nello scope, anche con documenti vuoti verificati. |
| `ready_populated` | Identità e vettori verificati per un conteggio comune positivo; nessuna garanzia di match, latenza o successo entro i budget di search. |
| `not_ready` | Nessuna provenienza fidata, stato ignoto o verifica non completata. |
| `incomplete` | Fonte attesa, documento, chunk, vettore o scope non coperto. |
| `stale` | Token, policy, sorgenti, generazioni o criterio di freschezza non più correnti. |
| `incompatible` | Pipeline o spazio diverso, anche a parità di dimensione. |
| `corrupt` | Record extra, identità divergenti, duplicati o proiezioni invalide rispetto alla pubblicazione dichiarata. |

**Freschezza V1 approvata: `observed_snapshot`, monouso.** A richiesta esplicita, sotto lo stesso gate della query, rieseguire la verifica protetta dell'inventario, della membership e dei digest prima dell'emissione. Legare l'attestazione all'inventario, allo snapshot F005 effettivamente osservato in quella verifica, a policy/pipeline/spazio, all'istante finale e al token corrente. Un cambio di solo mtime può dare un nuovo ID snapshot senza cambiare digest o pubblicazione; non considerarlo prova di copertura diversa né aggiornare F005. La composizione consuma l'attestazione per **una sola query immediata**, nello stesso processo e prima di rilasciare il gate; scartarla al primo uso, all'abbandono, alla scadenza del budget, al restart o a drift noto. Non conservare oggetti search con attestazioni da riutilizzare; non emettere né rinnovare automaticamente in risposta a un errore o a un token stale. Un commit, un cambio di policy o un'invalidazione revocano le evidenze precedenti e richiedono una richiesta esplicita di nuova emissione. Nessuna emissione dopo job fallito, parziale, incompleto o ignoto senza riconciliazione verificata, né mentre il recovery è pendente.

Il filesystem non partecipa al gate: un'aggiunta o modifica dopo l'osservazione può non cambiare il token DB, e scansioni uguali non provano uno snapshot atomico. F008/F010/F011 continuano a rivalidare sorgenti e token, ma non promettono intercettare un file nuovo non indicizzato. Nessun TTL convertito in garanzia live o permanente; una garanzia live richiederebbe un confine snapshot/quiescenza non incluso in V1.

### Firme V1 approvate — `monthasdevmind.knowledge.indexing`

Il blocco v1.2 è congelato senza modifiche a firme, campi, default o tipi di ritorno; descrive interfacce approvate, non codice esistente. `Path`, `datetime`, `Callable` e `Literal` sono standard; `RepositorySnapshot`, `FileAccessPolicy`, `KnowledgeStore`, `MutationAuthorization`, `StoreToken`, `EmbeddingSpace`, `ProviderRegistry` e i descrittori di search sono tipi upstream. Il chiamante fidato della composizione possiede gli handle e il loro lifecycle. I valori sono immutabili, keyword-only ove costruibili e con `repr` redatto. Il commento storico sui massimi «proposti» nel blocco congelato rinvia ai massimi ora approvati in D07.

```python
class IndexingLimits:  # valori espliciti entro i massimi proposti in D07
    def __init__(
        self, *, max_eligible_files: int, max_visited_entries: int,
        max_changed_files: int, max_deleted_files: int, max_mutation_targets: int,
        max_source_bytes: int, max_chunks: int, max_symbols: int,
        max_chunk_utf8_bytes: int, max_embedding_inputs: int,
        max_provider_batches: int,
        max_embedding_input_bytes: int, max_embedding_coordinates: int,
        max_verification_pages: int,
        max_elapsed_seconds: float,
    ) -> None: ...

class IndexingJob:
    def __init__(
        self, *, space: EmbeddingSpace, limits: IndexingLimits,
        dry_run: bool = False,
    ) -> None: ...

class IndexingItemResult:  # prodotto da F012; reason è un codice fisso
    item_number: int
    outcome: Literal["processed", "skipped", "deleted", "failed", "not_applied"]
    reason: str
    def to_dict(self) -> dict[str, object]: ...

class IndexingPlan:  # opaco, emesso da plan(), non deserializzabile
    mode: Literal["initial", "incremental", "no_op", "undetermined"]
    dry_run: bool
    snapshot_id: str
    def to_dict(self) -> dict[str, object]: ...

class IndexingReport:  # prodotto da F012
    outcome: Literal["applied", "no_op", "not_applied", "commit_unknown",
                     "committed_unverified"]
    processed: int
    skipped: int
    deleted: int
    failed: int
    duration: float  # secondi monotoni
    snapshot_id: str
    items: tuple[IndexingItemResult, ...]
    def to_dict(self) -> dict[str, object]: ...

class PublicationReceipt:  # opaca, in-process, non esportabile
    """Provenienza, snapshot, inventario, pipeline, spazio e token verificati."""

class ReadinessPublication:  # solo composizione fidata; nessun export wire
    state: Literal["ready_empty", "ready_populated"]
    freshness: Literal["observed_snapshot"]
    observed_at: datetime  # UTC, istante del controllo finale
    hybrid: HybridReadinessDescriptor  # espone lexical e semantic per F011/F010

class IndexingError(Exception):
    category: str  # codice fisso e redatto
    report: IndexingReport | None

class IncrementalIndexer:
    def __init__(
        self, *, policy: FileAccessPolicy, store: KnowledgeStore | None,
        providers: ProviderRegistry | None, chunker: TextChunker | CodeAwareChunker,
        pipeline_fingerprint: str,
    ) -> None: ...

    def plan(
        self, job: IndexingJob, /, *,
        previous: PublicationReceipt | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> IndexingPlan: ...

    def run(
        self, plan: IndexingPlan, /, *, authorization: MutationAuthorization,
        cancelled: Callable[[], bool] | None = None,
    ) -> tuple[IndexingReport, PublicationReceipt]: ...

    def issue_readiness(
        self, receipt: PublicationReceipt, /, *,
        source_file: Path | None = None, file_suffix: str | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> ReadinessPublication: ...
```

Il chunker/configurazione e il fingerprint (SHA-256 del manifest canonico di versione, parametri e revisione della pipeline) sono legati dalla composizione fidata; né il fingerprint né il tipo del token conferiscono fiducia da soli. La costruzione non esegue I/O. Le firme non autorizzano composizioni arbitrarie: discovery a budget, registro, gate e controlli di autorità sono prerequisiti della composizione, non nuove API pubbliche F005/F008. `plan()` non chiama il provider; `store=None` ammette solo dry-run senza verifica dello store. `run()` rifiuta piani dry-run, di provenienza estranea o senza le dipendenze richieste; il no-op non chiama il provider né scrive. Un job mutante richiede handle F008 scrivibile già aperto e autorità applicabile. Una ricevuta è rilasciata solo dopo successo e verifica; resta interna alla composizione che la emette. `issue_readiness()` non muta lo store e non usa il provider: usa i massimi D07 per la verifica, non riapre il job mutante e rivalida scope, corpus e token. Per esiti non pronti solleva `IndexingError` redatto con categoria corrispondente; niente descrittori parziali.

Ordinare gli item per percorso POSIX esatto nel piano e usare numeri locali al piano nell'export; nessun percorso nell'output diagnostico. `to_dict()` usa allowlist JSON `schema_version: 1`: piano (`mode`, `dry_run`), item (`item_number`, `outcome`, `reason`), report (`outcome`, `processed`, `skipped`, `deleted`, `failed`, `duration`, `items`). `snapshot_id` è disponibile solo nella composizione fidata, non esportato; escludere token, hash, testo, vettori, metadati arbitrari e cause raw. I guasti sono errori, non un report di successo; eventuale report allegato distingue rollback certo, esito ignoto e commit certo non verificato, senza spacciare candidati per pubblicati. `not_applied` non è uno skip. Interruzioni cooperative prima del commit non avviano nuove operazioni; dopo l'inizio della transazione non promettere preemption, determinare e comunicare lo stato accertabile.

### Chiarimenti dei modelli v1.4 (APPROVED in Fase 2A-C2)

Le firme e i campi v1.3 restano invariati. `IndexingLimits` richiede tutti gli argomenti espliciti; i massimi approvati non cambiano e non sono default. Rifiutare i valori fuori limite, senza ridurli silenziosamente; i limiti non conferiscono autorità sulle risorse. Il limite di 32 input per batch provider e il tetto di 128 MiB del payload canonico non sono nuovi argomenti. `IndexingJob` espone soltanto `space`, `limits` e `dry_run`, senza campi pubblici per identità del job, identità repository o modalità del lifecycle. Identità, root e scope vengono legati dalla composizione fidata, non dal chiamante. Il piano opaco custodisce internamente le evidenze D01: l'export non permette di ricostruire un piano, un grant o una prova di assenza.

**Motivi per item.** La coppia `(outcome, reason)` è un'unione chiusa di coppie di letterali con i soli valori seguenti. La tipizzazione interna può usare `Literal`; l'annotazione pubblica `reason: str` e il valore JSON stringa restano invariati. Rifiutare ogni altra coppia, senza normalizzazione o inoltro di messaggi upstream.

| `outcome` | `reason` ammessi | Condizione |
|---|---|---|
| `processed` | `added`, `modified`, `replaced` | Aggiunta, aggiornamento per digest diverso o sostituzione a digest invariato, rispettivamente; solo a commit e verifica completati. |
| `skipped` | `unchanged`, `excluded` | Pubblicazione invariata e verificata, oppure esclusione di una fonte che il registro fidato prova non essere mai stata pubblicata nell'epoca corrente. Un'esclusione di una fonte pubblicata, un diniego o un'assenza incerta non sono skip. |
| `deleted` | `verified_absence` | Rimozione effettiva, autorizzata, commessa e verificata; non una semplice osservazione di assenza o un candidato `Delete`. |
| `failed` | `invalid_plan`, `configuration`, `limit`, `source_denied`, `mutation_denied`, `source_changed`, `policy_changed`, `conflict`, `provider_failure`, `store_unavailable`, `timeout`, `cancelled`, `not_ready`, `incomplete`, `stale`, `incompatible`, `corrupt` | Solo guasto attribuibile con evidenza a quell'item. Un guasto globale o un commit ambiguo non identifica un item fallito. |
| `not_applied` | `batch_not_applied`, `outcome_unknown`, `verification_pending` | Candidato senza pubblicazione verificata. Il motivo distingue rispettivamente mancato commit certo, commit ignoto e commit certo non verificato. Il solo outcome dell'item non prova assenza di scritture. |

**Invarianti dei report.** `items` è una tupla di `IndexingItemResult` immutabili. Gli item sono numerati da 1 nel piano completo, nell'ordine POSIX esatto dei target. Il report conserva quei numeri in ordine strettamente crescente, anche se omette item non classificabili; non rinumera gli item. Ciascun contatore è un intero non negativo (non `bool`) ed è uguale al numero di item del proprio outcome. La somma dei quattro contatori più il numero di `not_applied` è `len(items)`. `duration` è finita, non negativa e misurata in secondi monotoni dall'inizio della pianificazione alla conclusione osservata; non è una garanzia di latenza. `snapshot_id` è l'identificatore F005 della vista corrente legata al piano, non un identificatore inventato per un errore senza snapshot. Non allegare un report se manca un piano attendibile, uno snapshot valido o una classificazione supportata da evidenza.

| Outcome del report | Condizioni e item consentiti |
|---|---|
| `applied` | Unico batch commesso e stato post-pubblicazione verificato integralmente. Almeno un `processed` o `deleted`; gli altri item sono `skipped`. Nessun `failed` o `not_applied`. Non basta il commit. |
| `no_op` | Nessuna pubblicazione materiale e stato corrente verificato per l'intero piano. Solo `skipped`, anche nessun item. Nessun provider, batch o avanzamento F005; non è un dry-run né lo stato di uno store ignoto. |
| `not_applied` | Nessuna chiamata mutante iniziata oppure mancato commit accertato. Solo `skipped`, `failed` e `not_applied` con `batch_not_applied`. |
| `commit_unknown` | Una chiamata mutante potrebbe aver commesso, senza evidenza conclusiva. Solo `skipped`, `failed` per guasti indipendentemente accertati e `not_applied` con `outcome_unknown`. Categoria `commit_unknown` prioritaria rispetto al sintomo (anche cancellazione o timeout). |
| `committed_unverified` | Commit materiale certo ma verifica integrale non conclusa o negativa. Solo `skipped`, `failed` per guasti accertati e `not_applied` con `verification_pending`. La categoria dell'errore identifica il blocco della verifica, non un rollback. |

Gli ultimi tre outcome possono comparire solo in un report allegato a `IndexingError`, non come esito normale di `run()`. I tre impongono contatori `processed = deleted = 0`; `failed` può essere zero se il guasto riguarda il job. Un `skipped` in un report di errore descrive solo una classificazione già verificata, non prova completezza. Il dry-run restituisce solo un piano; tentare `run()` con quel piano è `invalid_plan`, senza report di esecuzione. Una cancellazione riconosciuta prima del commit con mancata applicazione certa è `cancelled` (`not_applied` se c'è un report); con commit ignoto o certo non verificato vale la matrice. Non trasformare in cancellazione retroattiva un esito già verificato. Il recovery pendente blocca nuovi job mutanti e readiness con `not_ready`, senza emettere un nuovo report di esecuzione né riscrivere il report originario. Solo riconciliazione esplicitamente autorizzata secondo D02; nessun replay o avanzamento del baseline.

**Confine di fiducia (APPROVED).** L'emissione di `PublicationReceipt` e l'emissione fidata di `ReadinessPublication` restano **DEFERRED** oltre la Fase 2A. La ricevuta non ha costruttore pubblico, codec o persistenza automatica. Un valore strutturalmente valido, un token F008 o descrittori F010/F011 non provano proprietà, copertura, commit o autorizzazione. `IndexingJob` non conferisce autorità di mutazione o readiness, e nessuno di questi valori autorizza l'avanzamento del baseline F005. Le evidenze di pubblicazione, inventario (incluse le fonti a zero chunk), scope e token restano private alla composizione; nessuna factory permissiva.

**NOT VERIFIED.** Restano da verificare la validazione delle coppie outcome/motivo e dei contatori, la precedenza dell'esito di commit in presenza di cancellazione, la redazione delle eccezioni con un `except` attivo e l'isolamento delle evidenze private. La registrazione non verifica discovery, ownership, coordinamento o recovery e non abilita la produzione.

### D07 — Risorse e cancellazione

I limiti upstream sono simultanei e inclusivi; un job F012 non può alzarli. MiB/GiB indicano potenze di 1024.

| Confine | Limite upstream verificato |
|---|---|
| F006/F007 | 10.000 chunk, 16.777.216 code point cumulativi nei chunk; AST Python: 262.144 code point di input, 32.768 nodi, profondità 128. |
| F008 sorgente/documento | Minore tra cap F004 e 1 MiB raw, al massimo 1.048.576 code point; 10.000 chunk, 32.768 simboli, 64 MiB di testo chunk UTF-8 e 64 MiB di BLOB vettoriali per documento. |
| F008 batch e storage | 32 target distinti e 128 MiB di payload canonico (envelope, testo escapato e vettori Base64 inclusi). Pagine fino a 100 righe/8 MiB; SQLite `SQLITE_LIMIT_LENGTH` 4 MiB; DB principale fino a 1 GiB; attesa lock 1 ms–5 s, default 2 s. Journal e temporanei non compresi nel cap DB. |
| F009 | Dimensione 1–2.048; batch interno 1–64; fino a 256 input per `embed_texts()`, 4 MiB UTF-8 per item, 8 MiB complessivi, 262.144 coordinate per chiamata. Nessun hard timeout nel provider locale integrato. |

### Massimi job V1 approvati da Hervé

Questi massimi sono requisiti applicativi **APPROVED**, inclusivi e cumulativi nei rispettivi ambiti, da applicare congiuntamente ai limiti upstream più restrittivi. È ammesso al massimo un batch F008 per job e nessun batch in dry-run o no-op. L'applicazione effettiva dei limiti F012 è **NOT VERIFIED**.

| Contatore | Massimo | Classe e motivazione |
|---|---:|---|
| File ammissibili per inventario | 1.024 | **HARD APPLICATION LIMIT**; limita i riferimenti di ownership e i lookup puntuali, inclusi i documenti vuoti. |
| Voci visitate dalla discovery, incluse escluse e directory | 8.192 | **HARD APPLICATION LIMIT** sul totale delle visite del job, anche ripetute; impedisce che poche fonti ammissibili nascondano un traversal senza limite. |
| File nuovi/modificati o da ripubblicare | 24 | **HARD APPLICATION LIMIT**; lascia spazio a rimozioni nello stesso batch. Include bootstrap, anche su store nuovo per cambio pipeline, non gli skip. |
| Rimozioni verificate da pubblicare | 8 | **HARD APPLICATION LIMIT**; limita l'impatto di una cancellazione estesa. Un rename conta in entrambe le categorie. |
| Target distinti complessivi | 32 | **HARD APPLICATION LIMIT** F008 e F012 V1: 24 + 8, senza sostituire i limiti separati. |
| Byte raw sorgenti | 64 MiB | **HARD APPLICATION LIMIT** sui byte di discovery/ammissione ammessi al job, inclusi passaggi ripetuti; limita il volume elaborato senza promettere un tetto alle riletture interne F008. Resta il cap F004/F008 per fonte. |
| Chunk e loro UTF-8 per pubblicazione | 4.096 e 8 MiB | **HARD APPLICATION LIMIT** cumulativi; limitano record e amplificazione da overlap indipendentemente da quanti input siano riusati. |
| Simboli da pubblicare | 8.192 | **HARD APPLICATION LIMIT** cumulativo; due simboli per chunk come ordine di grandezza di budget, non rapporto imposto ai documenti. |
| Input embedding e loro UTF-8 | 2.048 e 8 MiB | **HARD APPLICATION LIMIT** sui mancanti/rigenerati, contando ogni input effettivo e duplicati; 2.048 consente al massimo 64 gruppi pieni da 32. |
| Coordinate vettoriali | 2.097.152 | **HARD APPLICATION LIMIT**, massimo separato sia per coordinate di tutti i vettori candidati (anche riusati) sia per coordinate richieste a F009; equivale a 16 MiB binary64 raw per contatore. Vincola job ad alta dimensione prima del limite input. |
| Dispatch provider | 64 batch, fino a 32 input per batch | **HARD APPLICATION LIMIT**; allinea granularità di annullamento al batch configurato ed evita passaggi non contabilizzati. |
| Payload canonico F008 | 128 MiB | **HARD APPLICATION LIMIT** upstream, mantenuto V1 perché F008 è l'unico misuratore canonico pubblico al confine di mutazione; include escaping, metadati e Base64. |
| Chiamate di pagina per verifica | 256 | **HARD APPLICATION LIMIT** totale per operazione, anche pagine vuote/terminali e proiezioni separate; limita round trip quando F008 accorcia le pagine. |
| Tempo job | 60 s monotoni | **CONFIGURABLE LIMIT** cooperativo, massimo approvato, non deadline forzata; impedisce di avviare nuovo lavoro dopo spesa/attesa eccessiva. |

`IndexingLimits` richiede valori positivi espliciti: una composizione può configurare solo valori uguali o più bassi dei massimi F012 esposti, senza superare i limiti F008/F009. L'approvazione riguarda i massimi, non introduce default nella firma congelata. Payload canonico e granularità provider restano fissi in V1. Il writer fidato crea direttamente il provider locale con `batch_size=32` e lo registra; chiama `embed_texts()` con al più 32 elementi e verifica prima di ogni chiamata i tetti F009 (anche byte e coordinate). Ogni chiamata non vuota corrisponde a un singolo hook per questa configurazione; `ProviderRegistry.resolve()` da solo non prova la granulometria. Una configurazione non verificabile è rifiutata, non aggira il wrapper né chiama l'hook privato. Non riempire il job fino a un limite ignorando gli altri.

Applicare i contatori durante raccolta/preparazione, prima di trattenere nuovo payload o invocare altro lavoro. Le cardinalità dei chunk e simboli possono essere note solo dopo una chiamata bounded al chunker upstream per un documento; scartare l'eccedenza prima di accumulare candidati o mutare. Il conteggio dei byte di ammissione via `admit_source()` può essere confermato solo a ritorno: pre-caricare il budget con la dimensione osservata, verificare digest/dimensione e respingere l'eccedenza; una singola rilettura interna F008 non è preemptibile. I cap byte misurano il lavoro ammesso da F012, non tutte le letture effettive dal filesystem. Contare le visite durante un'enumerazione streaming protetta iniettata dalla composizione, con regole di eleggibilità compatibili con F005/F004 e prove pubbliche F005 per assenza; non proporre una nuova API upstream. È **OPEN** la verifica dell'adapter (incluse equivalenza e contabilizzazione): `collect_snapshot()` materializza la scansione, un cap post-raccolta non soddisfa il traversal a budget. Senza capacità dimostrata, non ammettere il job mutante o attestare readiness per quella composizione.

**ESTIMATED RESOURCE USE:** 16 MiB di coordinate raw producono circa 21,3 MiB di solo Base64 se interamente serializzate; testo escapato, metadata, strutture Python, indici, journal, proiezioni e riletture aggiungono costi. Non accumulare corpo completo del corpus, serializzazioni duplicate o tutte le pagine; conservare evidenze/minimi riferimenti e il solo batch limitato. **NOT GUARANTEED:** limite rigido a RSS, CPU, latenza/tempo effettivo, spazio totale su disco, righe SQLite visitate o byte letti internamente. Il conteggio canonico autorevole è nel preflight F008 prima della transazione SQLite: l'intento del coordinatore può già esistere, ma nessun dato indice viene pubblicato se il cap è superato. Non riprodurre il codec privato per anticipare quel controllo.

La finestra del job parte con la pianificazione e comprende attesa fra piano ed esecuzione, lavoro e verifica post-commit. Un'emissione esplicita separata ha propri contatori e finestra entro gli stessi massimi applicabili; non può rendere valido un job mutante fallito. Controllare tempo/cancellazione a confini di fase, file, chiamata provider e pagina, e immediatamente prima di chiamare `apply_batch()`. Nessuna garanzia di preemption della lettura, del provider o del commit, né nuovo blocco F012 dentro SQLite. Esaurimento prima della transazione: niente pubblicazione. Esaurimento dopo un commit già avvenuto: `committed_unverified` se il commit è noto, altrimenti `commit_unknown`, nessun successo o readiness; riconciliazione esplicita, nessun replay o rollback implicito.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Categorie pubbliche V1 di `IndexingError`: `invalid_plan`, `configuration`, `limit`, `source_denied`, `mutation_denied`, `source_changed`, `policy_changed`, `conflict`, `provider_failure`, `store_unavailable`, `timeout`, `cancelled`, `commit_unknown`, più gli esiti di readiness non riusciti in §D05 (incluso `corrupt`). Un fallimento di un item impedisce il batch, non autorizza il salto silenzioso.
- Il rollback F008 accertato e l'esito di commit ignoto sono distinti; l'assenza già verificata con CAS corrente può essere un no-op idempotente.
- Sostituire il chaining obbligatorio v1.0 con diagnostica fissa senza `__cause__`/`__context__` sensibili, anche dentro un `except` attivo del chiamante. Nessun traceback con locali, nessun `except Exception: pass`, nessun retry/fallback silenzioso.

#### Mapping errori v1.4 (APPROVED in Fase 2A-C2)

| Scenario verificato al confine F012 | Categoria pubblica esistente |
|---|---|
| Argomento o configurazione non validi, incluso uno spazio malformato | `configuration` |
| Piano dry-run, estraneo, non ammesso, incoerente o con target duplicati | `invalid_plan` |
| Superamento di un limite numerico non temporale (F012 o upstream) | `limit` |
| Accesso alla fonte negato / variazione accertata di sorgente | `source_denied` / `source_changed` |
| Prova di assenza non verificabile, senza diniego o variazione accertata | `incomplete` |
| Grant F008 assente o rifiutato / policy cambiata durante piano o job | `mutation_denied` / `policy_changed` |
| CAS F008 fallito oppure collisione di alias nel batch | `conflict` |
| Provider non disponibile, errore di esecuzione o output non valido | `provider_failure` |
| Store non utilizzabile (I/O, busy F008, schema non supportato) | `store_unavailable` |
| Tempo esaurito / cancellazione cooperativa riconosciuta | `timeout` / `cancelled`, soggetti alla precedenza dell'esito di commit |
| Commit ambiguo della chiamata mutante | `commit_unknown` |
| Recovery pendente, gate indisponibile per contesa o ownership/esclusività non dimostrabili | `not_ready` |
| Identità di ownership osservata incompatibile con il registro fidato, record estranei o corruzione accertata | `corrupt` |
| Verifica readiness: copertura non completa / token, policy, sorgenti o generazioni non correnti / pipeline o spazio differente | `incomplete` / `stale` / `incompatible` |

Classificare per evidenza e fase, non per stringa upstream. Un input malformato non equivale a uno spazio valido ma incompatibile con l'attestazione; una provenienza non dimostrabile non equivale a una divergenza accertata. Fuori da una chiamata mutante ambigua, usare la categoria specifica riscontrata, senza ridurla a `not_ready`; nessun nuovo codice per recovery o ownership e nessuna nuova sottoclasse pubblica di `IndexingError`. Errori previsti: messaggio fisso, nessun testo sorgente/query, path, digest, vettore, payload o eccezione raw di provider o SQLite, nemmeno attraverso `__cause__`, `__context__` o traceback formattato. Provare il caso con `except` attivo del chiamante. Non convertire errori di programmazione inattesi in report di successo.

### D06 — Sicurezza e privacy

- Mai bypassare F004, verificare root/policy e sorgente aperta; non dedurre sicurezza universale per hard link di sorgente e reparse point Windows dai controlli dei link del DB. TOCTOU e revoca tra controlli restano possibili.
- Separare accesso, ammissione e autorità di mutazione; nessun authorizer permissivo in produzione, permessi impliciti per agenti o mutazione baseline. F023/F036 restano la condizione per abilitare mutazioni di produzione. Test solo con authorizer controllati.
- Nessun SQL privato, esecuzione sorgenti o egress di default. Selezionare provider locali fidati; il registry non è un sandbox. Rispettare storage F008 privato locale, modalità POSIX, DACL Windows, sidecar e regole sui link; non creare una seconda persistenza informale.
- Nessun testo, percorsi, hash, vettori o payload provider in log/errori/report serializzati. Non registrare argomenti, buffer, simboli, segreti o dati di autorizzazione.

| Autorità | Confine V1 approvato |
|---|---|
| Discovery, dry-run e ammissione | Caller fidato con scope di lettura F004, inclusi controlli su root e oggetto aperto; per letture DB un handle F008 in sola lettura già aperto. Non richiedere grant mutante per dry-run, non concederne uno come effetto collaterale. Un diniego blocca la parte non verificabile, senza provider o scrittura. |
| Mutazione | `MutationAuthorization` F008 è evidenza opaca; il `MutationAuthorizer` iniettato deve accettarla per azione, repository, target e fingerprint policy. Non è un booleano di fiducia e non deriva da piano, accesso F004 o agent. Non aggirare i controlli F008, anche per create/migrate/invalidate, che rimangono esterni. |
| Recovery | Autorità operativa esplicita e distinta dal grant originale: consente ispezione protetta e aggiornamento del registro privato per l'epoca indicata, non scrittura F008/baseline. Un eventuale nuovo job richiede grant nuovo. |
| Readiness | Solo emissore fidato della composizione che possiede il registro e il gate, con accesso protetto allo scope. Autorità di emissione distinta da grant mutante e dal chiamante della query. Nessuna autorizzazione è trasmessa dal descrittore. |

L'authorizer F008 controlla prima della transazione e non offre a F012 una revoca atomica rispetto al commit. Serializzare le invalidazioni mediate sotto il gate e controllare policy/autorità ai confini; se si scopre drift dopo il commit, non dichiarare rollback né readiness. Solo authorizer controllati nelle fixture. **Autorizzazione produttiva DEFERRED:** dipende da futuri contratti F023/F036 approvati e dalla verifica del confine di deployment. F012 non è implementata e la revisione non autorizza l'indicizzazione di produzione. Nessuna configurazione di produzione permissiva in loro assenza.

### Accesso protetto alla sorgente v1.6 (APPROVED in Fase 2B-C2)

**APPROVED** indica il requisito per il percorso rigoroso F012; **NOT IMPLEMENTED / NOT VERIFIED** indica che tale percorso e le sue garanzie di piattaforma non sono presenti o provati. La verifica del blocco esistente non è una verifica dell'hardening. La fase 2B rimane bloccata fino a implementazione e verifica separate della capacità rigorosa.

**Blocco verificato a `4d2efaa`.** In `protected_io.py:216–257`, `open_protected_binary(path, policy)` apre in sola lettura, rivalida il percorso effettivo tramite F004 e usa `fstat` per tipo e dimensione. Non verifica `st_nlink` o l'assenza di tutti i tipi di reparse point sull'oggetto aperto prima del probe `handle.read(...)` (riga 243). Il chiamante ottiene il contesto solo alla riga 257; `OpenedFileInfo` non espone il conteggio dei link, e `is_unchanged()` non lo confronta. Una fixture Windows con due hard link interni e contenuto sintetico è stata ammessa; questo non dimostra copertura di reparse point diversi dalle junction. `FileAccessPolicy.evaluate_opened()` riceve percorsi, non l'handle. Un `stat` per nome prima o dopo l'apertura non dimostra che l'oggetto verificato sia quello letto. `KnowledgeStore.admit_source()` usa lo stesso lettore e richiede uno store già aperto: non risolve il blocco.

`collect_snapshot()` usa `scan_with_metadata()` materializzato; un limite applicato dopo la raccolta non soddisfa D07. `collect_change_evidence()` riconosce symlink e junction nella verifica per componenti, ma non stabilisce un confinamento ancorato agli oggetti directory contro le sostituzioni né prova la copertura di ogni reparse point Windows. `compare_snapshots()` resta il confronto puro e non autentica le prove che riceve.

**Confine di compatibilità approvato.** In F004/F005, preservare i percorsi legacy e preferire una capacità condivisa additiva e opt-in per l'apertura rigorosa e la visita/verifica per componenti ancorata alla radice. Riutilizzare policy, parsing e snapshot/comparazione esistenti. La scelta delle primitive e di eventuali firme additive è **DEFERRED**: non cambiare firme o comportamento per i chiamanti esistenti di `ContentReader`, `open_protected_binary`, `collect_snapshot`, `collect_change_evidence` o `compare_snapshots`; non alterare la semantica del confronto F005. L'adapter privato F012 deve usare solo capacità esplicitamente verificate, non `_fd`, aperture raw parallele, SQL privato o fallback permissivi. La successiva ammissione F008 dovrà applicare lo stesso controllo rigoroso prima di leggere nuovamente una sorgente F012, senza cambiare l'API di ammissione. Se una soluzione non preserva la compatibilità, fermarsi e sottoporre il conflitto a revisione separata.

**Guardia pre-read approvata.** Legare apertura e verifiche alla stessa radice autorizzata, allo spelling esatto richiesto e allo stesso oggetto aperto; un precontrollo per nome non basta. Per ogni apertura, **prima della prima lettura di contenuto**, incluso il probe binario, verificare F004 sulla richiesta e sull'oggetto effettivo, tipo regolare, identità verificabile, assenza di symlink, junction e reparse point non ammessi, numero di hard link esattamente uno e cap applicabili. Non reinterpretare un conteggio zero, ignoto o non affidabile come uno; rifiutare i file con più link. Solo dopo esito positivo leggere dallo stesso handle; non esporre un handle grezzo al chiamante. Mantenere il legame con la stessa identità durante la lettura; ricontrollare identità, attributi rilevanti e stabilità prima di accettare digest ed evidenza. In caso di sostituzione, drift rilevato o verifica incerta, scartare tutto senza retry. Nessun byte di un oggetto rifiutato dalla guardia iniziale deve raggiungere il probe.

| Piattaforma / caso | Requisito approvato |
|---|---|
| Linux | Aprire o verificare ciascun componente senza seguire link, relativamente a una directory già verificata. Verificare sul descrittore del file regolare identità e `st_nlink == 1` prima del probe. Preservare i permessi POSIX; il criterio sui link non si applica alle directory. Negare attraversamenti non confinabili; provare sostituzioni di file e directory e race durante la lettura. |
| macOS | Discovery rigorosa disabilitata per default in V1 (opzione C, sotto). In caso di futura qualificazione restano necessari i controlli su descrittori, link e permessi POSIX, più verifiche native sullo spelling e sulla normalizzazione Unicode del volume. La convalida Linux non vale come evidenza macOS. |
| Windows | Verificare su handle identità del file/volume, conteggio dei link e attributi di reparse. Non seguire symlink, junction o altri reparse point, inclusi tag sconosciuti e punti di mount; non usare un controllo sulla sola foglia come prova per gli antenati. Preservare le DACL protette, senza allentare o aggirare i permessi in caso di diniego. Provare il controllo con token elevati e non elevati dove applicabile. Se il backend non può ispezionare ogni componente senza risoluzione indiretta, negare l'operazione. |
| Alias di nome | Conservare il percorso POSIX realmente osservato senza conversioni di case o Unicode. Verificare lo spelling esatto anche su volumi insensibili al case; usare la chiave di collisione E02 P2-01 solo per rilevare ambiguità, non per identificare o fondere percorsi. Rename case-only o NFC/NFD-only restano rifiutati; un percorso non NFC preservato nello snapshot non produce una rimozione se F005 non può verificarla. |

**Visita confinata approvata.** Ancorare l'enumerazione a un oggetto root verificato e attraversare ogni directory solo dopo ammissione F004 e verifica della stessa identità; non entrare nelle sottodirectory escluse. Accertare appartenenza e spelling esatto per ogni componente; non seguire link o redirezioni, non riusare una verifica per un percorso o oggetto sostituito e non ricorrere ad accessi raw alternativi. Contare le voci incontrate, anche escluse, e i passaggi ripetuti nella visita a streaming entro il massimo D07 di 8.192 voci visitate e 1.024 file ammissibili per inventario, applicando eventuali limiti configurati inferiori. Limitare anche le risorse di attraversamento e rispettare la cancellazione cooperativa. Verificare identità root e fingerprint policy ai confini. Non restituire un inventario parziale in caso di esaurimento, errore o cambio rilevato.

**Assenza verificata approvata.** Per una rimozione partire da un target esatto dell'inventario fidato. Serve una prova positiva e recente dal genitore confinato e verificato: nome esatto mancante, oppure antenato non-directory la cui identità e natura sono accertate senza attraversare link. Un `not found` non contestualizzato, omissione dallo snapshot o dai risultati di ricerca, esclusione, permesso negato, alias, reparse non supportato o non verificabile ed errore I/O non sono assenza. Una sostituzione rilevata invalida la prova precedente; non autorizzare cancellazioni da una visita incompleta. Solo l'assenza verificata alimenta `verified_absent`; solo l'esclusione dimostrata alimenta `exclusions`. Se la fonte esclusa era pubblicata o l'esito è incerto, bloccare il piano mutante secondo D01 e la tabella di cancellazione. Mantenere separati prova e autorizzazione alla futura mutazione; nessuna cancellazione automatica, chiamata mutante F008, apertura DB o avanzamento F005 durante dry-run.

**Limiti approvati.** Il controllo si riferisce all'oggetto e all'istante osservati, non a una storia di link, uno snapshot atomico universale o un lease del filesystem. Una sostituzione del percorso di accesso non autorizza letture da un nuovo oggetto; letture già legate a un handle non provano che il percorso conservi identità e contenuto. Controlli ripetuti non eliminano ogni TOCTOU, ad esempio in presenza di modifiche transitorie o metadati ripristinati. Non dichiarare copertura completa dei reparse point senza verifica nativa, né equivalenza fra piattaforme senza test specifici. Se concorrenza o filesystem impediscono di stabilire una garanzia richiesta, negare l'operazione rigorosa. Discovery e ammissione non concedono autorizzazione né readiness; nessuna autorità implicita di mutazione e nessun avanzamento F005. Messaggi fissi: diniego `source_denied`, drift sorgente accertato `source_changed`, assenza non verificabile `incomplete`, cambio policy `policy_changed`, esaurimento budget `limit` o `timeout`. Nessuna eccezione tecnica o dato sorgente esportato.

**Regressioni obbligatorie (APPROVED; esecuzione NOT VERIFIED).** Conservare discovery, filtro e comportamento legacy F001–F005 e Alpha CLI; il percorso rigoroso non cambia i default legacy. F006/F007 ricevono lo stesso buffer ammesso (BOM, CRLF e digest raw invariati); coprire ammissione e rilettura F008; F009–F011, schemi e API F012 restano invariati. Eseguire la suite di regressione F001–F011, i modelli F012 e Alpha CLI su Windows, Linux e macOS. Per la capacità rigorosa su Windows e Linux, verificare nativamente anche:

- File regolare a un solo link; link multipli interni ed esterni; link count ignoto o non affidabile; symlink interno, esterno e rotto. Verificare **zero byte di contenuto letti**, probe incluso, per ogni rifiuto pre-read.
- Sostituzione della sorgente prima e durante la lettura; sostituzione di directory durante la visita. Verificare che non si legga da un oggetto sostitutivo non validato, né si accettino digest, inventario o prova di assenza dopo un cambio rilevato.
- Percorsi Unicode esatti, alias case-only e NFC/NFD, permesso negato, esclusione, assenza incerta e assenza verificata. Solo quest'ultima può produrre un candidato di rimozione; non eseguire una cancellazione come effetto della prova.
- Visita limitata ai confini esatti e appena oltre D07, dry-run senza mutazioni ed errori redatti anche in un `except` attivo, incluse le catene di eccezioni.
- Su Windows: identità dell'handle, junction interne/esterne, reparse non-junction non supportati, verifica delle DACL e token elevati e non elevati dove applicabile; distinguere prove native da fault injection per metadati o tag ignoti. Su Linux: identità e conteggio link dal descrittore, visita ancorata e permessi POSIX.

Non aggiungere skip o xfail per nascondere difetti. Dichiarare filesystem non supportati, limiti delle fixture e piattaforme non eseguite: un test sintetico o saltato non soddisfa una verifica nativa mancante.

### Supporto piattaforme V1 — Opzione C (APPROVED in Fase 2B-H1B)

**macOS.** La discovery rigorosa F012 è disabilitata per default in V1; non è previsto un opt-in V1 che aggiri il rifiuto. Rifiutare esplicitamente e in modo fail-closed la discovery e le operazioni F012 che ne dipendono, incluso il dry-run, prima di iniziare lookup o visita della sorgente e prima di leggere qualsiasi byte del suo contenuto. Nessun fallback ai percorsi legacy F004/F005, nessun inventario parziale o prova di assenza verificata, nessuna emissione di readiness, apertura o creazione di un database F008, pubblicazione F008, esecuzione di provider o avanzamento del baseline F005. Usare un messaggio fisso e redatto, senza path, dati sorgente, eccezioni raw o `__cause__`/`__context__` sensibili, anche con un `except` attivo nel chiamante.

La restrizione riguarda solo F012 e non disabilita il supporto macOS di F001–F011 o di Alpha CLI. Restano invariati firme pubbliche F004/F005, ammissione F008, contratti F010/F011 e firme F012. A `e9f73f0` sono presenti primitive private Windows nel perimetro NTFS testato e un backend Linux disabilitato in attesa di qualificazione nativa. Non sono implementate la produzione delle evidenze qui approvate né la discovery integrata con la pianificazione F012. Nessuna readiness, neppure dopo aver qualificato la discovery, senza ownership fidata e verifica indipendente secondo D05.

**Evidenza e limiti.** H1/H1A hanno riscontrato nei sorgenti Darwin che anche un lookup relativo a un descrittore può attraversare un mount o invocare un trigger prima che sia disponibile il descrittore figlio. I normali controlli sui percorsi non provano l'assenza universale di egress; i controlli post-apertura non annullano effetti già avvenuti. È una conclusione da revisione dei sorgenti, non una verifica nativa macOS. Valgono i limiti della guardia rigorosa: nessuno snapshot atomico universale, nessuna eliminazione di ogni race TOCTOU. Se non è possibile stabilire una garanzia richiesta, negare l'operazione.

**Opzione B (DEFERRED).** Un eventuale supporto futuro richiede un confine locale imposto dal sistema operativo e verificato in modo indipendente. Un guest macOS gestito e offline con repository predisposto su storage locale, senza interfacce di rete, cartelle condivise, trigger di automount raggiungibili o mount remoti, e con amministrazione fidata dei mount, è soltanto un ambiente candidato. Queste condizioni non sono dimostrate sufficienti; non autorizzano l'abilitazione.

**Test obbligatori macOS V1 (NOT VERIFIED).** Eseguire nativamente i casi di rifiuto, non saltarli né marcarli xfail perché la funzionalità è disabilitata. Verificare che il diniego esplicito preceda ogni lookup o lettura di contenuto sorgente e che non avvengano fallback legacy, apertura o creazione di DB F008, pubblicazione, mutazione del baseline F005, chiamate provider o emissione di readiness. Nessuna prova di assenza verificata o risultato parziale; messaggio e catena sanitizzati, anche con eccezione attiva del chiamante. Eseguire separatamente la regressione legacy, senza dedurre il funzionamento della discovery rigorosa dal successo di quei test.

### Cancellazione, esclusione e rename

| Scenario | Comportamento V1 approvato |
|---|---|
| Cancellazione verificata | Solo con prova positiva F005 di assenza, target appartenente all'inventario noto, nuova verifica prima della pubblicazione, CAS e autorità `Delete`. F008 valida autorità e CAS ma non prova l'assenza del file. |
| Esclusione policy | `newly_excluded` non equivale a `deleted`: non leggere né cancellare per inferenza. Se la fonte esclusa era pubblicata, bloccare job e readiness; solo decommission/provisioning separatamente autorizzati, nessuna pulizia implicita nel job. Una fonte esclusa che non ha mai fatto parte dell'inventario non diventa un target. |
| Permesso negato | Un diniego OS, F004 o F008 non è assenza. Bloccare job/readiness senza `Delete`, senza allentare la policy o tentare una lettura alternativa. |
| Assenza incerta | Errore I/O, identità ambigua o sola omissione: fallire senza `Delete`, commit del batch o readiness. |
| Rename ordinario | F005 non ha evento rename: con assenza confermata e nuovo path ammesso, `Delete` + `Upsert` nello stesso batch. ID F006 e fingerprint della pipeline non si ricavano dai vecchi offset/path; preservare il nuovo spelling. |
| Rename solo case | Non supportato in V1: F008 può fare `Delete` + `Upsert` atomico, ma F005 può vedere il vecchio spelling come ancora presente su filesystem insensibile al case. Rifiutare l'intero job, anche se la piattaforma corrente sembra consentirlo; supporto futuro condizionato a una prova portabile della chiave esatta. |
| Differenze NFC/NFD | Conservare spelling esatto per path Unicode rappresentabili e senza conflitto. NFC/casefold F008 rileva collisioni, non identifica la sorgente. Cambio solo normalizzazione o rimozione non-NFC senza prova F005 supportata: non supportati in V1, rifiutare il job senza correggere lo spelling o cancellare. |
| Sorgente mutata | Se ammissione, digest o rilettura divergono dal piano, fallire prima del commit quando rilevato; se rilevato a commit avvenuto, nessuna readiness, riconciliare senza dichiarare rollback. |
| Policy mutata | Negare piano/esecuzione/readiness obsoleti. Eventuale `invalidate(new_policy, *, expected, authorization)` F008 è separato e autorizzato; ruota l'epoca e purga lo store, non è un rebuild implicito né un avanzamento F005. |

**Rischi di implementazione (NOT VERIFIED):** verificare equivalenza, protezione e contatori della discovery streaming; scegliere e validare il backend durevole per ownership/intento e le primitive del gate su Windows/Linux/macOS, incluse identità isolate e rilascio dopo crash; dimostrare la composizione fidata del provider e la riconciliazione post-crash; definire provisioning/decommission e i confini operativi per recovery e readiness. Il codice attuale non fornisce tali confini. Senza prova di ownership, isolamento e recovery, negare mutazioni e readiness. L'integrazione autorizzativa produttiva F023/F036 è **DEFERRED**. Restano fuori V1 trasferimento/adozione, rename case-only o di sola normalizzazione, ripresa automatica, attestazione live e multi-batch.

### Contratto privato delle evidenze v1.9 (APPROVED in v1.10, fase 2B-E1A)

**Motivo e perimetro.** A `e9f73f0` le primitive rigorose forniscono l'elenco dei percorsi, il conteggio delle visite, byte ammessi e prove puntuali di assenza; non consegnano al pianificatore `mtime_ns` verificato né un motivo di esclusione distinto dall'incertezza. Il confronto F005 può ricevere prove dal chiamante ma non ne autentica la provenienza. Il contratto approva solo un confine privato tra osservazione rigorosa e confronto puro; non modifica D01–D07, P2-01, le firme pubbliche, i limiti o il comportamento legacy. La produzione delle evidenze e la pianificazione non sono implementate. Una singola osservazione riguarda una fonte ammessa: non prova la copertura del corpus.

**Osservazione presente.** Il produttore rigoroso emette un valore privato immutabile solo dopo una lettura ammessa e verificata. Il valore contiene o eredita da un legame immutabile di raccolta: identità canonica F005 del repository, scope esatto e fingerprint della policy; percorso POSIX relativo con spelling realmente osservato; identità opaca dell'oggetto aperto, dimensione in byte, `mtime_ns` effettivo, SHA-256 dei byte raw ammessi, stato puntuale di freschezza e ammissione rigorosa. L'identità logica F005 usa la root canonica verificata e la formula P2-01; non sostituisce la prova dell'ancoraggio fisico e non giustifica un nuovo lookup non protetto. L'ammissione attesta soltanto accesso e lettura rigorosi F004/F012: non è `AdmittedSource` F008 né un grant. Nessun handle nativo, buffer sorgente o path assoluto nel valore destinato al pianificatore; nessun digest, identificatore privato o metadato sorgente in export e diagnostica pubblici. La validità strutturale o l'immutabilità da sole non conferiscono fiducia: il consumatore deve riconoscere il produttore fidato della raccolta corrente.

**Provenienza e freschezza.**

1. Applicare il gate prima di accessi al repository. Ancorare il percorso e la policy; sull'handle aperto verificare tipo regolare, identità, confinamento, spelling, assenza di reindirizzamenti vietati, link count esattamente uno, dimensione e `mtime_ns`. Riservare il budget di byte residuo D07 usando la dimensione verificata prima della prima lettura, incluso il probe. Nessun `stat` per nome costituisce la prova.
2. Calcolare SHA-256 dai byte effettivamente ammessi sullo stesso handle, senza seconda lettura di contenuto o conversioni di testo: BOM e CRLF restano nel digest. La dimensione ammessa coincide con il numero di byte letti e verificati. `mtime_ns` deriva dal timestamp di ultima scrittura dello stesso oggetto, con conversione intera esatta nella stessa unità ed epoca usate da F005 (su NTFS i tick nativi non sono nanosecondi Unix). Non usare ChangeTime, l'ora di raccolta, valori inventati o conversioni via float. Se il valore o la sua equivalenza F005 non sono verificabili, negare l'osservazione.
3. Prima di accettare prova e digest, rivalidare handle, attributi rilevanti, identità, link count, dimensione, mtime e legame del nome con la root, lo scope e la policy. Su sostituzione, drift, eccedenza o verifica incompleta, scartare tutto senza retry. La freschezza significa osservazione puntuale nella raccolta corrente, non lease, snapshot atomico, TTL o attestazione di readiness. Una divergenza rilevata invalida la prova; ogni uso successivo che richiede freschezza deve riverificare entro lo stesso confine rigoroso, inclusa la nuova prova di assenza prima di un'eventuale pubblicazione.

**Esiti distinti.** Legare ogni prova al target esatto, al repository, alla policy e allo scope della stessa raccolta; per l'assenza è obbligatoria una visita completa. Nessun esito si deduce dalla sola omissione.

| Esito privato | Prova minima e proiezione F005 |
|---|---|
| Presente verificato | Osservazione ammessa con metadati e digest dal medesimo handle; può produrre `FileFingerprint`. |
| Assente verificato | Target esatto dell'inventario fidato, prova positiva e fresca dal genitore confinato (nome mancante o antenato verificato non-directory) senza alias o componenti incerti; solo questo esito alimenta `verified_absent`. |
| Esclusione dimostrata | Regola F004 applicabile al target o a un antenato confinato e verificato nello stesso scope, con motivo fisso ammesso da F005; solo questo esito alimenta `exclusions`. Non attraversare un sottoalbero escluso per leggerne le fonti. Una fonte prima pubblicata e ora esclusa blocca il piano mutante, non diventa `Delete`. |
| Diniego | Diniego di permesso, accesso o guardia; non è esclusione né assenza. Nessuna prova per F005; bloccare il piano mutante. |
| Stato incerto | Alias, errore I/O, incoerenza o prova obsoleta; nessuna prova di esclusione o assenza. Fallire chiusi. |
| Visita incompleta | Interruzione, limite, errore o copertura non dimostrata; non emettere un inventario riuscito né prove di assenza, neppure per il prefisso visitato. |

**Inventario precedente fidato (handoff APPROVED; emissione DEFERRED).** Solo il lifecycle fidato di D02/D04/D05 può consegnare un inventario completo confermato o riconciliato, con provenienza verificabile nell'epoca di ownership corretta. Legare identità logica e root verificata, fingerprint policy, scope esatto dell'intero corpus, epoca di ownership, `StoreToken` confermato e snapshot F005 osservato. Includere tutte le fonti ammissibili confermate, anche i documenti a zero chunk. Il valore descrive l'ultimo stato confermato, non l'attualità del filesystem; il consumatore deve respingere scope o provenienza incompatibili, stato revocato, epoca divergente o recovery pendente. Uno snapshot arbitrario, una lista di path, la presenza di righe o pagine F008, uno store senza righe o un baseline F005 vuoto/assente non sono inventari fidati. Il bootstrap usa le fonti effettivamente osservate e, se serve una base precedente vuota, richiede un vuoto noto dalla composizione autorizzata. Nessun costruttore pubblico, import/adozione o factory permissiva. Emissione dell'inventario fidato, dell'ownership, di `PublicationReceipt` e della readiness rimangono differite.

**Proiezione F005 senza I/O aggiuntivo.** Per ciascun presente ammesso, costruire `FileFingerprint(relative_path, content_hash, size_bytes, mtime_ns)` con valori verificati; usare `RepositorySnapshot.build(files=…, policy_fingerprint=…, verification=VerificationMode.VERIFY_ALL, collected_at=…)`. Il builder conserva ordinamento, unicità e algoritmo `snapshot_id` F005 (include `mtime_ns`, non `collected_at`); non ricostruire il digest dello snapshot in F012. `RepositorySnapshot` non contiene l'identità repository: mantenerla nel legame privato e verificare identità, policy e scope prima del confronto. Chiamare `compare_snapshots(previous, current, *, exclusions=…, verified_absent=…)` solo con prove non contraddittorie e provenienza verificata. Un bootstrap F005 senza `previous` ha un delta vuoto: D01 usa comunque le fonti realmente osservate. Nessuna nuova logica di confronto; case-only e sola normalizzazione restano rifiutati, come ogni prova di assenza che non rispetta il formato F005. Non usare il traversal di `collect_snapshot()` o `collect_change_evidence()`, `detect_changes()`, `load_baseline()` durante il dry-run rigoroso, SQL privato o avanzamento del baseline.

**Confini invariati e rischi residui.** Il gate H5 mantiene Linux non abilitato e macOS fail-closed prima del lookup; su Windows usare soltanto il percorso rigoroso nativo nel perimetro verificato e rifiutare condizioni non supportate. Nessun fallback legacy, accesso non autorizzato, egress di default, esecuzione sorgenti o provider, apertura/creazione DB durante dry-run, pubblicazione F008, intenti durevoli, readiness o autorità di mutazione. Errori fissi e redatti secondo §5, senza testo, path, digest, handle, dettagli nativi, locali nel traceback o `__cause__`/`__context__` sensibili, anche con eccezione attiva del chiamante. Restano da verificare equivalenza del timestamp e dei motivi, confine reale di ownership e comportamento nativo; nessuna garanzia universale su TOCTOU, filtri o egress dello storage.

**Test obbligatori (APPROVED; non implementati, NOT VERIFIED per questo contratto).**

- Con fixture isolate, provare che identità, dimensione, `mtime_ns` e SHA-256 appartengano all'handle letto; includere BOM/CRLF, timestamp sub-secondo, sostituzione prima e durante la lettura, drift e metadati non verificabili. Misurare zero byte prima della guardia o con prenotazione del budget negata, nessun byte ammesso oltre budget e nessuna seconda lettura.
- Verificare spelling Unicode, collisioni case-only/NFC-NFD, esclusione dimostrata distinta da assenza e diniego, visita incompleta e prova stantia. Nessun risultato parziale e nessuna cancellazione da alias, esclusione o incertezza.
- Accettare solo inventario precedente completo del lifecycle fidato, inclusi documenti a zero chunk; rifiutare snapshot fabbricato, prova estranea e identità, policy, scope o epoca divergenti. Verificare bootstrap noto e rifiuto di inferire il vuoto da un baseline o da righe F008.
- Verificare `snapshot_id` F005 con `mtime_ns` effettivo (un touch cambia l'ID senza cambiare l'esito per contenuto uguale), percorsi esatti, confronto puro con prove tipizzate e nessuna nuova semantica. Dry-run senza accesso o creazione DB, provider, mutazione, baseline o readiness.
- Provare messaggi e traceback redatti sotto un `except` attivo. Verificare guardia Windows e rifiuto Linux/macOS prima di lookup e lettura; distinguere prova nativa, simulazione e casi non eseguiti. Nessun bypass o skip per qualificare una piattaforma disabilitata.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [ ] Bootstrap a delta F005 vuoto, repository vuoto, dry-run su stato assente senza creare file né invocare provider/store mutante, no-op e ripetizione con piano fresco.
- [ ] Aggiunta, modifica, cancellazione e batch con più file; rename ordinario, case-only e path Unicode con collisioni/NFD, inclusi rifiuti verificabili; esclusione e assenza incerta non diventano cancellazioni.
- [ ] Cambio sorgente ad ammissione e rilettura; revoca policy, symlink/reparse point e hard link dove applicabile; nessun accesso a file sensibili o egress.
- [ ] Reuse esatto e rigetto per digest, pipeline, generazione, copertura, autorità o spazio errati; provider guasto al primo/ultimo batch; niente fallback, riuso cross-repository o report parziale.
- [ ] CAS presente/assente e scrittura estranea, rollback batch, store corrotto, commit ambiguo, crash prima/dopo commit e restart senza inventario; nessun replay automatico né avanzamento F005.
- [ ] Ready-empty con documento a zero chunk, ready-populated, copertura incompleta, record extra e conteggio uguale con ID errati, scope esatto e filtrato, readiness obsoleta dopo scrittura/revoca o drift solo filesystem.
- [ ] Ogni limite al valore esatto e un'unità oltre; cancellazione a ogni confine, stima conservativa payload e nessuna mutazione su eccedenza.
- [ ] Privacy di `repr`, export, log e traceback, cause/context anche dentro `except` attivo; assenza di testo, path, digest, vettori e payload provider.
- [ ] SQLite reale con directory temporanee protette e mutazioni di test; fixture e fake controllati per guasti. Regressioni F001–F011 e Alpha CLI; Python 3.13 su Windows, Linux e macOS con skip motivati e controlli locali su case/Unicode, ACL o mode, link e sidecar. Nessuna piattaforma dichiarata verificata senza esecuzione.
- [ ] D07: ogni contatore esatto e uno oltre, combinazioni 24+8/32, visite su directory quasi tutte escluse, passaggi ripetuti e overlap, coordinate anche con reuse, chiamata/hook 64/65 e payload canonico con escaping/Base64; verificare assenza di scritture indice sul rifiuto. Timer cooperativo con lavoro o commit in volo; nessuna affermazione di preemption.
- [ ] Ownership: root/identità/policy/epoca/pipeline/spazio diversi, store arbitrario e record estranei; documento atteso a zero chunk mancante, extra con chunk osservabile e rifiuto di provenienza non dimostrabile per extra a zero chunk. Nessun test deve simulare un enumeratore documenti F008 inesistente.
- [ ] Coordinamento con processi distinti e SQLite reale: contesa non bloccante, release a crash senza rimozione lock, ordine gate/SQLite, diniego a client non mediati, invalidazione sotto gate e mutazione estranea rilevata o composizione rifiutata. Variare token per CAS presente/assente e prima/dopo verifica.
- [ ] Fault injection prima/durante provider, prima/durante SQLite, dopo commit, prima/durante emissione. Restart con intento valido pre/post, intento perso o alterato, ripresa negata e recovery autorizzato; verificare nessuna nuova pubblicazione o baseline e nessuna readiness incerta.
- [ ] F010/F011 reali: `ready_empty`, `ready_populated`, vettore mancante/spazio errato, filtro esatto, token obsoleto e modifica solo filesystem. Attestazione monouso, nessun refresh dopo stale o errore e nessun riutilizzo dopo rilascio gate/restart.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Una modifica singola non reindicizza file invariati.
- [ ] Transazione F008 tutto-o-niente per il singolo batch; dopo errore lo stato è classificato senza avanzare F005, e nessuna readiness se non verificabile.
- [ ] Un'attestazione nasce solo da inventario indipendente, proiezioni esatte e token verificato; pronta-vuota distinta da copertura incompleta.
- [ ] Nessun job mutante o attestazione se isolamento, ownership, discovery a budget o prova di recovery non risultano dimostrabili. Scritture non mediate non sono trattate come cooperanti.
- [ ] Prima di abilitare produzione su una piattaforma, convalidare l'integrazione di autorità F023/F036, la persistenza locale dell'intento e il gate nativo; fino ad allora solo fixture autorizzate. Il rifiuto macOS V1 resta obbligatorio secondo l'opzione C.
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

## 8. Verifiche obbligatorie dopo l'implementazione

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

Testo v1.0 preservato per tracciabilità. Non prevale sui requisiti v1.3 e non autorizza implementazione; checkpoint, retry, best-effort e avanzamento baseline restano rinviati.

```text
Implementa la feature F012 — Incremental Indexing di MonthasDevMind.

CONTESTO
- Epic: E02 — Knowledge Engine
- Modulo primario: monthasdevmind.knowledge.indexing
- Dipendenze funzionali: F005, F007, F008, F009, F011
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
1. Aggiunti/modificati: policy, read, chunk, embed, store.
2. Eliminati: rimuovere documento, chunk, embedding e indici correlati.
3. Content hash invariato -> skip anche se mtime cambia.
4. Commit baseline F005 solo dopo successo secondo policy `all_or_nothing` o `best_effort` esplicita.
5. Idempotenza: ripetere lo stesso job non duplica record.
6. Checkpoint e retry limitati per batch grandi.
7. Dry-run non modifica store né baseline.

TEST MINIMI
- Add/modify/delete end-to-end.
- Skip per hash invariato.
- Idempotenza.
- Rollback per errore embedding/store.
- Dry-run.
- Best-effort vs all-or-nothing.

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
| 2026-12-11 | 1.1 | Freeze architetturale, PROPOSED | D01–D07, firme proposte, readiness osservata, limiti upstream e decisioni aperte. F012 non implementata né approvata. |
| 2026-12-11 | 1.2 | Risoluzione gap architetturali, PROPOSED | Massimi job numerici, ownership esclusiva, gate locale, recovery per intenti, readiness monouso, rimozioni supportate e confini di autorizzazione. Restano approvazioni e verifiche operative. |
| 2026-12-11 | 1.3 | Registrazione approvazione architetturale, APPROVED | Hervé approva D01–D07, massimi V1 e freeze delle firme v1.2. Nessuna implementazione o verifica runtime; autorizzazione produttiva differita. |
| 2026-12-11 | 1.4 | Chiarimento 2A-C1, PROPOSED | Vocabolario dei motivi, invarianti del report e mapping degli errori. Nessuna modifica alle firme, ai budget o alle decisioni approvate; emissione fidata non disponibile in 2A. |
| 2026-12-11 | 1.5 | Registrazione approvazione 2A-C2, APPROVED | Hervé approva i chiarimenti v1.4 su limiti, job, motivi, report ed errori. Firme e massimi invariati; emissione fidata differita oltre 2A. Nessuna implementazione. |
| 2026-12-11 | 1.6 | Chiarimento accesso protetto 2B-C1, PROPOSED | Guardia sull'oggetto aperto prima del probe, visita/assenza confinate, limiti e regressioni per piattaforma. Nessuna modifica upstream o approvazione implicita; 2B resta bloccata. |
| 2026-12-11 | 1.7 | Registrazione approvazione 2B-C2, APPROVED | Hervé approva guardia pre-read, visita confinata, assenza verificata, compatibilità, limiti e test per piattaforma. Hardening non implementato né verificato; 2B resta bloccata. |
| 2026-12-11 | 1.8 | Registrazione approvazione 2B-H1B, APPROVED | Opzione C: discovery rigorosa macOS disabilitata senza fallback; regressioni legacy preservate. Windows/Linux non implementati né verificati; opzione B differita. Nessuna implementazione o verifica runtime. |
| 2026-12-11 | 1.9 | Contratto delle evidenze 2B-E1, PROPOSED | Osservazione rigorosa con metadati verificati, esiti distinti, handoff privato dell'inventario e proiezione F005. Emissione differita; nessuna implementazione o verifica runtime di questa proposta. |
| 2026-12-12 | 1.10 | Registrazione approvazione 2B-E1A, APPROVED | Hervé approva il contratto v1.9: provenienza dei metadati, categorie di evidenza, handoff fidato, riuso F005 e test obbligatori. Emissione differita, gate invariati; nessuna implementazione o verifica runtime del contratto. |

### Esito implementazione

Pianificazione ed esecuzione F012 non implementate. I modelli passivi e le primitive rigorose esistenti non implementano il contratto delle evidenze approvato in v1.10. Dopo autorizzazione separata all'implementazione: A contratti/lifecycle, B pianificazione, C embedding, D pubblicazione, E readiness, F test di sicurezza e proprietà, G documentazione e CI. Non avviare la pianificazione prima di avere implementato e verificato il prerequisito delle evidenze; l'approvazione del contratto non autorizza il commit della revisione.
