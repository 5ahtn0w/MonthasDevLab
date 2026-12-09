# F005 — Repository Change Detection

> **Epic:** E01 — Repository Intelligence
> **Stato atteso:** Implementato (core); validazione Linux/macOS NOT EXECUTED; in attesa di approvazione umana (vedi §5-decies)
> **Modulo primario:** `monthasdevmind.knowledge.changes`
> **Versione specifica:** 1.16
> **Ultimo aggiornamento:** 2026-12-09

## 1. Obiettivo e risultato atteso

Confrontare lo stato corrente con l’ultimo snapshot valido e identificare file aggiunti, modificati ed eliminati.

### Risultato osservabile

- `ChangeSet(added, modified, deleted, unchanged, snapshot_id)` con percorsi relativi ordinati.
- Prima scansione: snapshot iniziale e liste di cambiamento vuote, salvo modalità bootstrap esplicita.

## 2. Stato, perimetro e dipendenze

### Stato

**IMPLEMENTED (core, verificato sui sorgenti in 5E; stato storico "Da implementare" superato).** `establish_baseline()` è **DEFERRED** (non implementato). La validazione su Linux e macOS è **NOT EXECUTED**. Inventario e stato dettagliati in §5-decies; non si dichiara compatibilità multipiattaforma finché la CI non è stata eseguita su questo branch.

### In scope

- Chiave logica: percorso relativo POSIX normalizzato.
- Persistenza atomica in transazione; snapshot incompleto non diventa baseline.
- SHA-256 è la prova autorevole di modifica; `verify_all` è la modalità predefinita. L'ottimizzazione basata su dimensione/mtime è opzionale e dichiara le garanzie ridotte (§5-ter, C6).
- Rilevare eliminazioni confrontando l’insieme delle chiavi.
- Aggiornare la baseline solo dopo completamento riuscito.
- Esporre schema versionato e migrazione iniziale.
- Non mantenere contenuto dei file nel database.

### Fuori scope

- Monitoraggio realtime e comprensione semantica delle modifiche.

### Dipendenze

- [F001 — Repository Scanner](F001-repository-scanner.md)
- [F002 — File Metadata Extraction](F002-file-metadata-extraction.md)
- [F004 — File Filtering & Security](F004-file-filtering-security.md)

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

- Elenco di file consentiti e metadati.
- Database SQLite locale.
- SHA-256 calcolato in streaming con blocchi limitati.

### Comportamenti obbligatori

- Chiave logica: percorso relativo POSIX normalizzato.
- Persistenza atomica in transazione; snapshot incompleto non diventa baseline.
- SHA-256 è la prova autorevole di modifica; `verify_all` è la modalità predefinita. L'ottimizzazione basata su dimensione/mtime è opzionale e dichiara le garanzie ridotte (§5-ter, C6).
- Rilevare eliminazioni confrontando l’insieme delle chiavi.
- Aggiornare la baseline solo dopo completamento riuscito.
- Esporre schema versionato e migrazione iniziale.
- Non mantenere contenuto dei file nel database.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Modulo e componenti

- Modulo primario: `monthasdevmind.knowledge.changes`
- Componenti/API previsti: `RepositoryStateStore`, `ChangeDetector`, `ChangeSet`, `FileFingerprint`
- Le API pubbliche usano `pathlib.Path`, dataclass/enum e tipi di dominio invece di dizionari non tipizzati quando opportuno.
- I modelli serializzabili espongono una rappresentazione JSON-compatible versionata; i datetime sono UTC ISO-8601.
- Le dipendenze infrastrutturali sono iniettate tramite costruttore o factory per consentire test con fake.

### Contratto di output

- `ChangeSet(added, modified, deleted, unchanged, snapshot_id)` con percorsi relativi ordinati.
- Prima scansione: snapshot iniziale e liste di cambiamento vuote, salvo modalità bootstrap esplicita.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Database corrotto -> errore esplicito e nessuna sovrascrittura automatica.
- File che cambia durante hashing -> retry limitato o stato `unstable`; mai hash incoerente accettato.
- Errore I/O -> scansione fallita senza avanzare la baseline.

- Le eccezioni di dominio non devono esporre segreti né percorsi assoluti. Per F005 (5C.1) le eccezioni tecniche originali (`OSError`, `sqlite3.Error`) che possono contenere percorsi **non** si concatenano: la categoria sicura resta nel messaggio e la concatenazione è ammessa solo tra eccezioni di dominio già sanitizzate.
- Non usare `except Exception: pass`; ogni soppressione deve essere mirata, motivata e osservabile.
- Timeout, cancellation e indisponibilità devono avere stati distinti quando applicabili.

### Sicurezza e privacy

- Database con permessi locali appropriati.
- Hash solo di file approvati da F004.
- Query SQL parametrizzate.

- Applicare least privilege, validare i confini del repository e usare default conservativi.
- Non registrare contenuto integrale, prompt, token, chiavi, `.env` o dati potenzialmente sensibili.
- Le operazioni mutanti richiedono policy F023 e, quando previsto, approvazione F036.

## 5-bis. Approved Architectural Decisions D1-D6

Decisioni approvate da Hervé (2026-12-09) prima dell'implementazione. Sono verificate sui sorgenti F001-F004 reali (branch `feature/F005-repository-change-detection`, HEAD `ef4b101`); nessun codice F005 esiste ancora. Il codice F001-F004 non è modificato da questa registrazione.

### D1 — Persistenza degli snapshot

- **ID / Stato:** D1 — APPROVED
- **Decisione:** SQLite tramite `sqlite3` della libreria standard; schema versionato con `PRAGMA user_version`; scritture in transazione con `BEGIN IMMEDIATE`; aggiornamento del baseline con compare-and-swap (concorrenza ottimistica sull'id del baseline atteso); corruzione del database gestita esplicitamente; nessun contenuto di file né segreto nel database.
- **Motivazione tecnica:** persistenza locale, portabile e leggera, senza dipendenze esterne; atomicità garantita dal motore.
- **Conseguenze funzionali:** `RepositoryStateStore` espone lettura del baseline e commit con id atteso; un commit con id atteso diverso fallisce senza modificare nulla. L'avanzamento del baseline è un'operazione esplicita separata dal rilevamento.
- **Conseguenze di sicurezza:** query sempre parametrizzate; database corrotto o con schema non supportato -> errore esplicito, mai sovrascrittura automatica; permessi locali restrittivi dove la piattaforma li supporta; il percorso del database non deve essere un symlink.
- **Compatibilità:** nessuna API F001-F004 coinvolta; il database non deve poter essere scansionato come file del repository.
- **Test richiesti:** persistenza atomica; rollback su errore; migrazione dello schema; aggiornamenti concorrenti del baseline; database corrotto.
- **Limiti noti:** su Windows i permessi POSIX non sono applicabili (si affida alle ACL ereditate); `BEGIN IMMEDIATE` serializza le scritture, non le letture.

### D2 — Fingerprint del contenuto

- **ID / Stato:** D2 — APPROVED
- **Decisione:** SHA-256 in streaming con buffer a dimensione fissa, senza caricare il file intero; riuso dei controlli di sicurezza F004; validazione dell'handle aperto; rilevamento delle modifiche concorrenti quando possibile; mai aggirare `FileAccessPolicy`; mai calcolare l'hash di file negati. Dimensione e mtime sono solo suggerimenti di ottimizzazione: l'hash resta il segnale autorevole.
- **Motivazione tecnica:** rilevamento deterministico e affidabile delle modifiche reali di contenuto.
- **Conseguenze funzionali:** un file con mtime alterato ma stesso hash è invariato; un file con stesso size e mtime ma contenuto diverso va rilevato quando l'mtime è troppo vicino all'istante dello snapshot (guardia "racily clean": in quel caso si ricalcola l'hash).
- **Conseguenze di sicurezza:** si hashano i byte dell'oggetto effettivamente aperto e verificato; il confronto di `fstat` prima e dopo l'hash individua file instabili.
- **Compatibilità:** `ContentReader.read()` restituisce testo UTF-8 e non è adatto allo streaming binario (vedi D5). `FileMetadata.last_modified` è un `datetime`, senza `st_mtime_ns`: per il pre-filtro si usa la precisione disponibile o si legge `fstat` sull'handle.
- **Test richiesti:** contenuto identico; contenuto modificato; file vuoto; file grande; file negato; file modificato durante l'hash.
- **Limiti noti:** modifiche con identici size e mtime entro la risoluzione del filesystem possono sfuggire al pre-filtro (mitigato dalla guardia); l'hash non prova l'integrità tra due snapshot successivi.

### D3 — Rilevamento delle rinomine

- **ID / Stato:** D3 — APPROVED
- **Decisione:** nessun rilevamento automatico delle rinomine in F005 V1. Un file rinominato compare come DELETED al percorso precedente e ADDED al nuovo. Non si deducono rinomine dal solo hash uguale. Versioni future potranno offrire suggerimenti separati con incertezza esplicita.
- **Motivazione tecnica:** evitare classificazioni ambigue, in particolare con contenuti duplicati.
- **Conseguenze funzionali:** `ChangeSet` non ha una categoria "renamed"; coerente con il requisito esistente "rinomina come delete+add".
- **Conseguenze di sicurezza:** nessuna inferenza basata sul contenuto; nessuna fuga di informazioni tra file.
- **Compatibilità:** nessun impatto su F001-F004. I consumatori a valle (es. indicizzazione) devono gestire delete+add.
- **Test richiesti:** rinomina come delete+add; contenuto duplicato; più hash identici.
- **Limiti noti:** costo di reindicizzazione per i file rinominati; su filesystem insensibili alle maiuscole una rinomina del solo case può risultare delete+add o nessun cambiamento, da documentare nei test per piattaforma.

### D4 — Snapshot incompleti

- **ID / Stato:** D4 — APPROVED
- **Decisione:** una scansione incompleta o instabile non aggiorna il baseline valido. Si introduce `IncompleteSnapshotError`; si distinguono le esclusioni di policy dai fallimenti di I/O; si rilevano le scansioni incomplete e i file che cambiano durante l'hash; il baseline precedente è preservato; non si generano falsi DELETED; non si presentano risultati parziali come completi.
- **Motivazione tecnica:** prevenire report errati causati da errori del filesystem o da modifiche concorrenti.
- **Conseguenze funzionali:** il rilevamento fallisce con eccezione invece di restituire un `ChangeSet` parziale. Un file instabile dopo il retry limitato rende lo snapshot incompleto (lo "stato `unstable`" citato in §5 è realizzato così).
- **Conseguenze di sicurezza:** i messaggi riportano solo reason code e tipo di errore, mai percorsi o contenuto sensibile.
- **Compatibilità:** `RepositoryScanner` non espone un flag di completezza. L'incompletezza si deriva da `RepositoryScanner.denials`: i reason code `permission_denied` e `io_error` (anche di directory non attraversabili) indicano un fallimento di I/O; gli altri (`sensitive_file`, `excluded_directory`, `symlink_*`, `too_large`, ecc.) sono esclusioni di policy. `scan_with_metadata()` registra in `denials` anche gli errori di `stat`. Non occorrono modifiche allo scanner se questa classificazione resta stabile e testata.
- **Test richiesti:** errore di permesso; file scomparso durante la scansione; modifica concorrente; scansione incompleta; baseline invariato dopo il fallimento.
- **Limiti noti:** `denials` è stato mutabile dell'istanza dello scanner, non sicuro tra thread; un file che supera il limite di dimensione è un'esclusione di policy (`too_large`), non un I/O error: vedi conflitto C2.

### D5 — Riuso del modello di sicurezza F004

- **ID / Stato:** D5 — APPROVED
- **Decisione:** F005 riusa il modello di sicurezza F004: nessuna duplicazione dei controlli, nessun aggiramento di `FileAccessPolicy`, nessun uso del reader legacy permissivo per l'hashing protetto. Se necessario si introduce un'API additiva per lo streaming binario sicuro; le API di `ContentReader` esistenti restano invariate; gli helper di sicurezza interni non sono esposti senza contratto esplicito; ogni evoluzione API F004 richiede revisione separata prima dell'implementazione.
- **Motivazione tecnica:** un unico confine di sicurezza per l'accesso ai file del repository.
- **Conseguenze funzionali:** la lettura a byte con verifica dell'handle oggi esiste solo dentro `ContentReader._read_protected()` e usa gli helper privati `_opened_path` / `_final_path_windows` e `FileAccessPolicy.evaluate_opened()`; per F005 serve un'API additiva pubblica e documentata (da progettare e rivedere).
- **Conseguenze di sicurezza:** si preservano confinamento nella root, divieto di symlink non autorizzati, rifiuto di file non regolari, limiti di dimensione e probe binario.
- **Compatibilità:** `ContentReader(policy=None)` mantiene il comportamento F003; con policy, la modalità protetta non ha fallback al legacy. `evaluate_opened()` è già pubblico sulla policy ma richiede il percorso reale dell'handle, calcolato dagli helper privati.
- **Test richiesti:** hashing protetto; symlink che esce dalla root; esclusione dei file sensibili; nessun fallback al reader legacy; regressione F001-F004.
- **Limiti noti:** restano i limiti F004 (TOCTOU residuo, hard link, reparse point Windows, comportamento dipendente dal filesystem); F005 non li elimina.

### D6 — Fingerprint della policy

- **ID / Stato:** D6 — APPROVED
- **Decisione:** ogni baseline persistito è associato a un fingerprint deterministico della policy di sicurezza effettiva. Include tutti i valori che influenzano l'idoneità dei file, con serializzazione stabile e ordinamento deterministico, senza segreti. Si rilevano i cambi di configurazione; i confronti tra fingerprint incompatibili sono rifiutati; dopo un cambio di policy serve un nuovo baseline; le esclusioni di policy non sono interpretate come eliminazioni.
- **Motivazione tecnica:** evitare falsi eventi quando cambia la configurazione di sicurezza.
- **Conseguenze funzionali:** un baseline con fingerprint diverso produce un errore dedicato (da nominare in fase di progettazione), non un `ChangeSet`.
- **Conseguenze di sicurezza:** il fingerprint non contiene percorsi assoluti né segreti; un indebolimento della policy non può far apparire come "aggiunti" file prima esclusi senza una nuova baseline esplicita.
- **Compatibilità:** `PolicyConfig` è una dataclass frozen con `root`, `max_file_size_bytes`, `binary_probe_bytes`, `symlink_policy`, `extra_rules`, `binary_extensions`, `weakened_defaults`, `case_sensitive`. L'idoneità dipende però anche da valori fuori da `PolicyConfig`: `RepositoryScanner.SUPPORTED_EXTENSIONS` e `RepositoryScanner.EXCLUDED_DIRS` (attributi di classe dello scanner) e dagli insiemi predefiniti `DEFAULT_EXCLUDED_DIRECTORIES` / `DEFAULT_SENSITIVE_FILE_PATTERNS` del modulo `policy`. Il fingerprint deve includerli, altrimenti un aggiornamento del codice che li cambia produrrebbe falsi add/delete. Il `root` non va serializzato in forma assoluta (vedi domanda O3).
- **Test richiesti:** fingerprint identici; regole di esclusione modificate; limiti di dimensione modificati; politica dei symlink modificata; serializzazione deterministica; rifiuto del baseline incompatibile.
- **Limiti noti:** modifiche del solo codice di valutazione (non dei dati) non cambiano il fingerprint; si può aggiungere una versione del fingerprint nello schema.

### Conflitti e ambiguità (stato iniziale; risolti con le decisioni approvate in §5-ter)

| ID | Requisito esistente | Conflitto / ambiguità | Impatto | Correzione minima proposta |
|---|---|---|---|---|
| C1 | §1/§4: "Prima scansione: snapshot iniziale e liste di cambiamento vuote" | Non chiarisce il contenuto di `unchanged` al bootstrap; con D4/D6 va chiarito anche il caso di baseline rifiutato | Test di bootstrap ambigui | Specificare che al bootstrap `added/modified/deleted/unchanged` sono vuoti e `snapshot_id` è quello nuovo |
| C2 | §3: "Rilevare eliminazioni confrontando l'insieme delle chiavi" | `scan_with_metadata()` esclude i file oltre il limite: un file che cresce oltre il limite sembrerebbe eliminato, contro D4 ("nessun falso DELETED") | Falsi DELETED | Tracciare gli esclusi per policy e non contarli come eliminati (decisione richiesta) |
| C3 | §3/§5: "retry limitato o stato `unstable`" | D4 non prevede uno stato `unstable` nel `ChangeSet` | Contratto di output | Interpretare `unstable` come causa di `IncompleteSnapshotError` |
| C4 | §5: "Hash solo di file approvati da F004" | Il reader protetto esistente restituisce testo, non byte in streaming | Serve API F004 additiva (D5) | Revisione separata dell'API additiva prima dell'implementazione |
| C5 | §8: `uv run ruff check src tests` | La cartella `tests/` non esiste: i test sono in `src/monthasdevmind/tests` | Comando di verifica fallisce o è ambiguo | Usare `src` (come F004) |
| C6 | §2: "Usare dimensione/mtime come pre-filtro" | D2 lo ammette solo come ottimizzazione; manca la guardia per mtime recenti | Falsi "invariato" | Documentare la guardia "racily clean" (già in D2) |

## 5-ter. Approved Resolutions C1-C6 and Persistence Decisions

Registrate in Fase 1.3 (2026-12-09) e verificate sui sorgenti F001-F004 reali (HEAD `ef4b101`). Le API pubbliche esistenti restano invariate. In caso di divergenza con testo precedente prevale questa sezione.

### Risoluzioni dei conflitti

| ID | Stato | Decisione approvata | Verifica sul codice |
|---|---|---|---|
| C1 | APPROVED | Il bootstrap restituisce collezioni di cambiamento vuote e `previous_snapshot_id=None`. | Nessun `ChangeSet` esiste ancora; il campo è additivo rispetto alla firma della spec. |
| C2 | APPROVED | Si introduce `newly_excluded`. Un file è `deleted` solo se la sua assenza è stata verificata; gli stati incerti del filesystem falliscono chiusi. | `scan_with_metadata()` registra `TOO_LARGE` in `denials`; `scan()` salta in silenzio estensioni non supportate ed `EXCLUDED_DIRS` (nessuna denial): l'assenza va verificata per singolo percorso. |
| C3 | APPROVED | Retry limitati per i file instabili; a retry esauriti `IncompleteSnapshotError`; il baseline non si aggiorna. | Nessun meccanismo equivalente in F001-F004. |
| C4 | APPROVED WITH CONDITIONS | API additiva di streaming binario protetto che riusa la logica di sicurezza F004. `ContentReader` non si modifica. Contratto esatto approvato in §5-ter (condizioni CC1-CC5). | La lettura verificata esiste solo in `ContentReader._read_protected()` con helper privati `_opened_path`, `_OPEN_FLAGS`. |
| C5 | APPROVED | Si usa il layout reale dei test; Ruff si esegue su `src`. §8 corretto. | `uv run ruff check src tests` termina con exit 1 (E902, cartella `tests/` inesistente); i test sono in `src/monthasdevmind/tests`. |
| C6 | APPROVED | SHA-256 autorevole; `verify_all` è il default affidabile; l'ottimizzazione su metadati è opzionale e dichiara le garanzie ridotte. | `FileMetadata.last_modified` è un `datetime` da float, senza `mtime_ns`. |

#### Semantica vincolante

- **C1:** `ChangeSet(added, modified, deleted, unchanged, snapshot_id, previous_snapshot_id, newly_excluded)`. Al bootstrap le quattro liste sono vuote e `previous_snapshot_id` è `None`. Dalla seconda scansione `previous_snapshot_id` è l'id del baseline confrontato.
- **C2:** un percorso nel baseline e assente dalla nuova scansione è `deleted` solo se la verifica sul singolo percorso (`lstat`) conferma l'assenza (`FileNotFoundError` / `NotADirectoryError`). Se il percorso esiste ma non è più idoneo, è `newly_excluded` (percorso relativo POSIX e codice motivo). Un errore diverso (permessi, I/O) o un esito non verificabile -> `IncompleteSnapshotError`. Un percorso escluso che torna idoneo è `added`.
- **C3:** il numero di retry è limitato e documentato come costante; un file è instabile se i metadati dell'handle (`fstat`) cambiano tra prima e dopo l'hash o se i byte letti non coincidono con la dimensione attesa.
- **C6:** la modalità di verifica è dichiarata nell'output (es. `verification` con valori `full` / `metadata_assisted`). La modalità `metadata_assisted` non è il default e documenta che può non rilevare modifiche con mtime ripristinato.

### Persistenza

- SQLite tramite `sqlite3` (decisione D1 invariata); nessun contenuto di file persistito.
- Percorso del database fornito dal chiamante; il database sta fuori dal repository analizzato.
- Identità del repository basata sul percorso radice canonico, memorizzata nei metadati del database. Una discrepanza genera `RepositoryIdentityMismatchError`.

### Gerarchia degli errori

```text
ChangeDetectionError
├── IncompleteSnapshotError
├── PolicyFingerprintMismatchError
├── BaselineConflictError
├── RepositoryIdentityMismatchError
└── StateStoreError
    ├── CorruptedStateStoreError
    └── UnsupportedSchemaError
```

I messaggi riportano solo codici, conteggi e la categoria sicura dell'errore (ad es. la classe dell'errore di I/O), mai contenuto né percorsi assoluti; l'eccezione tecnica originale non si concatena (`__cause__`/`__context__` assenti, 5C.1).

### Test richiesti per decisione

- **C1:** bootstrap con collezioni vuote e `previous_snapshot_id=None`; seconda scansione senza cambi (`previous_snapshot_id` valorizzato).
- **C2:** file cresciuto oltre il limite -> `newly_excluded`, non `deleted`; file diventato sensibile o symlink -> `newly_excluded`; file realmente cancellato -> `deleted`; assenza non verificabile (errore di permesso) -> `IncompleteSnapshotError`; file escluso che torna idoneo -> `added`.
- **C3:** file che cambia durante l'hash -> retry; retry esauriti -> `IncompleteSnapshotError`; baseline invariato.
- **C4:** nessun fallback al reader legacy; symlink fuori dalla root; file sensibile; regressione su `test_reader` e `test_policy_integration`; test di parità con `_read_protected` sugli stessi input.
- **C5:** i comandi di §8 terminano con exit 0.
- **C6:** `verify_all` rileva modifica con stesso size e mtime; modalità `metadata_assisted` dichiarata nell'output e non predefinita.
- **Persistenza:** database fuori dalla root (percorso dentro la root rifiutato); identità diversa -> `RepositoryIdentityMismatchError`; nessun contenuto di file nel database.
- **Errori:** ogni classe è sottoclasse di `ChangeDetectionError`; i messaggi non contengono percorsi assoluti; le eccezioni tecniche originali con percorsi non restano accessibili da `__cause__`, `__context__` né dal traceback (la concatenazione è ammessa solo tra eccezioni di dominio già sanitizzate; 5C.1).

### Ambiguità residue (richiedono decisione prima dell'implementazione)

| ID | Ambiguità | Raccomandazione (non approvata) | Fase |
|---|---|---|---|
| A1 | Codice motivo di `newly_excluded` quando il percorso non compare in `denials` (estensione non supportata, `EXCLUDED_DIRS`) | **APPROVED (§5-quater)** per i codici di `denials`; il codice per i percorsi fuori da `denials` (`not_eligible`) resta aperto (Q1) | 2 |
| A2 | Numero di retry e attesa tra i tentativi (C3) | **APPROVED (§5-quater):** 3 tentativi totali, nessuna attesa | 2 |
| A3 | Rappresentazione della modalità di verifica (C6) | **APPROVED (§5-quater):** `VerificationMode`; solo `VERIFY_ALL` in V1; campo in `ChangeSet` ancora aperto (Q6); guardia "racily clean" rinviata a `OPTIMIZED` | 2 / 5 |
| A4 | Hash di file non UTF-8 (il reader di testo li rifiuta) | Hashare comunque (rilevamento a livello di byte); documentare che i consumatori a valle possono non poterli leggere | 2 |
| A5 | Canonicalizzazione del percorso radice: `resolve()` più `os.path.normcase` | Su POSIX diverse maiuscole/minuscole o NFC/NFD della stessa radice danno un'identità diversa (fail closed); documentare | 4 |
| A6 | Identità memorizzata in chiaro o come digest | Digest SHA-256 versionato (`v1:` + percorso canonico) per non conservare percorsi assoluti | 4 |
| A7 | Errore per `db_path` dentro la radice o symlink | `ConfigurationError` (esistente in `policy.py`); non rientra nella gerarchia approvata | 4 |
| A8 | Operazione esplicita di nuovo baseline dopo `PolicyFingerprintMismatchError` / `RepositoryIdentityMismatchError` (nome e semantica) | Metodo dedicato e distinto dal commit ordinario | 4 |
| A9 | Contenuto del fingerprint di policy (D6): valori dello scanner e `DEFAULT_*` di `policy` | **APPROVED (§5-quater):** `p1:` + SHA-256 di JSON canonico | 2 |

### Contratto C4 — APPROVED WITH CONDITIONS (Fase 1.5, 2026-12-09)

Il contratto seguente è approvato con le condizioni CC1-CC5 qui sotto. Nessun codice è stato scritto. Non modifica `ContentReader` né altre API F001-F004.

**Condizioni di approvazione**

- **CC1:** `ContentReader` e gli helper di `reader.py` non vengono modificati; il riuso avviene per import (opzione A). L'opzione B richiede una nuova approvazione.
- **CC2:** test di parità obbligatori tra `open_protected_binary` e `ContentReader._read_protected` (stessi input, stesse decisioni di accesso), con patch del riferimento del nuovo modulo.
- **CC3:** nessun fallback al reader legacy e nessuna modalità permissiva; `policy` obbligatoria.
- **CC4:** il comportamento sui file non UTF-8 (A4) va confermato prima della Fase 2; il modulo non decodifica testo.
- **CC5:** l'implementazione è accettata solo con CI verde su Windows, Linux e macOS e con la suite F001-F004 invariata.

**Requisiti approvati**

- Il percorso è validato sul file realmente aperto (percorso reale dell'handle, tipo, dimensione).
- Mai esposto un handle o descrittore non ristretto; `ProtectedBinaryFile` è solo lettura.
- Il limite di byte è applicato sui byte effettivamente letti.
- Chiusura deterministica (anche in caso di eccezione); ogni operazione dopo la chiusura è negata con `ValueError`.
- Nega i file esclusi da F004 (sensibili, symlink esterni, estensioni binarie, troppo grandi).
- Supporta SHA-256 in streaming tramite `iter_chunks()` (`hashlib` resta in F005, non in `protected_io`).
- Errori: `AccessDeniedError` (policy), `OSError` (filesystem), `TypeError` (tipi), `ValueError` (valori, es. `size < 0` o `chunk_size <= 0`).
- Compatibile con Windows, Linux e macOS.

**Criteri di accettazione**

1. AC1: un file autorizzato è letto per intero in chunk e il suo SHA-256 coincide con `hashlib.sha256(bytes)`.
2. AC2: file sensibile, symlink esterno, estensione binaria e file oltre il limite sono negati con `AccessDeniedError` e codice motivo corretto.
3. AC3: un file che cresce oltre il limite durante la lettura è negato (`TOO_LARGE`).
4. AC4: dopo l'uscita dal contesto, anche per eccezione, il descrittore è chiuso e `read()` / `iter_chunks()` sollevano `ValueError`.
5. AC5: nessun attributo pubblico espone descrittore o file grezzo.
6. AC6: la sostituzione concorrente del file è rilevata da `is_unchanged()` oppure negata all'apertura; mai letta in silenzio come file autorizzato.
7. AC7: `policy` mancante o di tipo errato -> `TypeError`; nessun percorso di lettura senza policy.
8. AC8: suite F001-F004 invariata e verde; `ruff check src` e `ruff format --check src` a exit 0.
9. AC9: CI verde su Windows, Linux e macOS.

**Test richiesti (approvati)**

File autorizzato; file sensibile negato; symlink esterno negato; estensione binaria negata; file oltre il limite negato; limite effettivo sui byte letti; handle chiuso a fine contesto e dopo eccezione; lettura dopo chiusura negata; sostituzione concorrente del file; parità con `_read_protected`; compatibilità Windows/Linux/macOS; regressione F001-F004.

**Contratto (testo originale della proposta, ora approvato con condizioni)**

- **Modulo:** nuovo `monthasdevmind.knowledge.protected_io` (nessun side effect all'import).
- **Funzione pubblica:**

```python
def open_protected_binary(
    path: Path, policy: FileAccessPolicy
) -> AbstractContextManager[ProtectedBinaryFile]: ...
```

- **Tipi pubblici:**

```python
@dataclass(frozen=True, slots=True)
class OpenedFileInfo:
    size_bytes: int
    mtime_ns: int
    device: int | None
    inode: int | None

class ProtectedBinaryFile:
    @property
    def info(self) -> OpenedFileInfo: ...      # fstat dopo le verifiche, all'apertura
    def read(self, size: int = DEFAULT_CHUNK_SIZE) -> bytes: ...
    def iter_chunks(self, chunk_size: int = DEFAULT_CHUNK_SIZE) -> Iterator[bytes]: ...
    def is_unchanged(self) -> bool: ...        # confronta fstat attuale con info; False se non verificabile
```

- **Costante:** `DEFAULT_CHUNK_SIZE = 65_536`. `ProtectedBinaryFile` non è costruibile dai chiamanti.
- **Precondizioni:** `policy` obbligatoria; `None` o tipo errato -> `TypeError` (nessun fallback al reader legacy, nessuna modalità permissiva).
- **Sequenza di controlli (stessa di `_read_protected`):**
  1. `policy.evaluate_path(path)`.
  2. Estensione binaria nel percorso richiesto.
  3. Apertura sola lettura con gli stessi flag di `_read_protected` (`O_RDONLY`, `O_BINARY`, `O_CLOEXEC`, `O_NONBLOCK` dove disponibili).
  4. Percorso reale dell'handle; non verificabile -> negato (`IO_ERROR`, fail closed).
  5. `policy.evaluate_opened(path, reale)` ed estensione binaria sul percorso reale.
  6. `fstat`: file regolare (`NOT_REGULAR_FILE`) e `st_size <= max_file_size_bytes` (`TOO_LARGE`).
  7. In lettura: tetto cumulativo sui byte (`TOO_LARGE`); primi `binary_probe_bytes` con `evaluate_probe`; NUL nel resto -> `BINARY_CONTENT`.
- **Errori:** violazioni di policy -> `AccessDeniedError` con `PolicyDecision`; gli `OSError` dell'apertura (`FileNotFoundError`, `PermissionError`, ...) si propagano immutati; lettura dopo la chiusura -> `ValueError`.
- **Non esposti:** descrittore, oggetto file grezzo, percorso reale, helper di sicurezza interni. Nessuna decodifica del testo; nessuno stato condiviso tra chiamate.
- **Riuso:** il modulo importa `_OPEN_FLAGS` e `_opened_path` da `reader.py` senza modificarli (opzione A, raccomandata ora); lo spostamento degli helper nel nuovo modulo, con `ContentReader` riscritto sopra, richiederebbe una revisione separata. Nota: i test esistenti usano `monkeypatch` su `reader_module._opened_path`: un import `from reader import _opened_path` non è intercettato da quel patch, quindi servono test di parità propri per il nuovo modulo.
- **Opzione B (non raccomandata ora):** estrarre la sequenza in una funzione condivisa e riscrivere `ContentReader._read_protected` su di essa; elimina la duplicazione ma modifica codice F004 e rompe i patch dei test esistenti senza un adattamento.
- **Compatibilità:** nessuna API esistente cambia; `ContentReader.read()` resta identico.
- **Limiti noti:** restano TOCTOU residuo, hard link e reparse point Windows documentati in F004; `is_unchanged()` rileva solo cambiamenti dei metadati dell'handle, non garantisce l'integrità del contenuto.

## 5-quater. Approved Snapshot Decisions A1, A2, A3, A9 (Fase 3A.1, 2026-12-09)

Decisioni approvate da Hervé dopo la valutazione della Fase 3A. Verificate sui sorgenti reali (HEAD `3b8d450`: `changes.py`, `hashing.py`, `policy.py`, `scanner.py`). Nessun codice applicativo o test è stato modificato; le fasi 2A-2C e F001-F004 restano invariate. I punti non approvati sono elencati in "Questioni architetturali aperte" e non vanno implementati senza decisione.

### A1 — Codici motivo di esclusione — APPROVED

- `ExcludedFile.reason` usa codici stabili normalizzati: i valori stringa di `ReasonCode` (F004) sono preservati; non si duplica l'enum.
- Un codice motivo non appartenente a `ReasonCode` (es. `ExclusionRule.reason_code` definito dall'utente) è normalizzato a `user_rule`. Regola di contratto: `reason = valore se è un valore di ReasonCode, altrimenti "user_rule"`; il testo libero dell'utente non entra mai in `newly_excluded`.
- `permission_denied` e `io_error` non sono mai `newly_excluded`: sono fallimenti e rendono lo snapshot incompleto.
- Dettagli sensibili (`PolicyDecision.detail`, pattern, percorsi assoluti, nomi di regole) non si registrano né si serializzano.
- Un file assente è `deleted` solo con verifica per singolo percorso (C2); non è mai `newly_excluded`.

### A2 — Politica di retry — APPROVED

- Al massimo 3 tentativi totali per file (costante documentata, es. `MAX_HASH_ATTEMPTS = 3`); nessuna attesa tra i tentativi.
- Si ritenta solo `IncompleteSnapshotError` causata da instabilità del file (C3). A tentativi esauriti: `IncompleteSnapshotError`.
- Non si ritentano: negazioni di policy (`AccessDeniedError`), errori di permesso, file mancanti, violazioni della radice.
- Non si ritenta l'intero snapshot. Il limite complessivo è 3 hash per file.
- `fingerprint_file` (Fase 2C) resta invariato: il ciclo di retry sta nel collettore, con numero di tentativi e funzione di hash iniettabili per test deterministici.

### A3 — Modalità di verifica — APPROVED

- `VerificationMode` (`StrEnum`) con `VERIFY_ALL` e `OPTIMIZED`.
- In V1 è supportata solo `VERIFY_ALL` (predefinita: SHA-256 di ogni file idoneo).
- `OPTIMIZED` non riusa mai hash in cache in silenzio: ogni richiesta di `OPTIMIZED` fallisce in modo esplicito finché non sarà approvata una fase dedicata.
- L'uguaglianza di dimensione/mtime non prova l'uguaglianza del contenuto; condizioni di riuso e guardia "racily clean" saranno definite alla fase di `OPTIMIZED`.

### A9 — Fingerprint della policy — APPROVED

- Formato: `p1:<SHA-256 esadecimale minuscolo del JSON canonico>`; JSON UTF-8 con chiavi ordinate, senza spazi e con `ensure_ascii=True`.
- Include tutte le regole effettive di idoneità, con versione dell'algoritmo: `max_file_size_bytes`, `binary_probe_bytes`, `symlink_policy`, `case_sensitive`, `binary_extensions`, `weakened_defaults`, le esclusioni predefinite effettive (directory e pattern sensibili meno quelli indeboliti), `extra_rules` (pattern, scope, reason code), `RepositoryScanner.SUPPORTED_EXTENSIONS` ed `EXCLUDED_DIRS`.
- Le collezioni non ordinate sono ordinate; `extra_rules` mantiene l'ordine originale perché il primo match determina il reason code (precedenza).
- Esclusi: la radice del repository (l'identità sta nello store), segreti e contenuti.
- Valori di configurazione non supportati sono rifiutati (nessun `repr()` come ripiego).
- Limite noto (D6): modifiche al solo codice di valutazione non cambiano il fingerprint.

### Architettura dello snapshot

- Modelli immutabili. Tre identità separate: identità dello snapshot (`snapshot_id`), identità del repository (store, fase 4: A5/A6) e fingerprint della policy.
- `snapshot_id` non dipende dal timestamp di raccolta.
- Uno snapshot incompleto solleva eccezione e non esiste come oggetto; non aggiorna mai il baseline (l'aggiornamento spetta solo allo store).

### Contratto del modello (definito, NON implementato)

```python
@dataclass(frozen=True, slots=True)
class RepositorySnapshot:
    snapshot_id: str                    # "s1:" + SHA-256 del JSON canonico, escluso collected_at
    policy_fingerprint: str             # "p1:" + 64 hex minuscole
    verification: VerificationMode      # in V1 solo VERIFY_ALL
    collected_at: datetime              # UTC, con timezone; non entra in snapshot_id
    files: tuple[FileFingerprint, ...]  # ordinati per relative_path, senza duplicati
    schema_version: int = SCHEMA_VERSION
```

- Invarianti: `files` ordinato e senza percorsi duplicati; `policy_fingerprint` ben formato; `collected_at` con timezone UTC; `snapshot_id` coerente con il contenuto; nessuna root assoluta, nessun contenuto di file.
- `to_dict()`/`from_dict()` JSON-compatibili e deterministici (datetime ISO-8601 UTC).
- API additive previste: `policy_fingerprint(policy, ...) -> str` (Fase 3B), `collect_snapshot(policy, ...) -> RepositorySnapshot` (Fase 3C, scanner costruito internamente dalla policy), `compare_snapshots(...) -> ChangeSet` (Fase 3D).

### Test richiesti (A1, A2, A3, A9, snapshot)

- **A1:** codici `ReasonCode` preservati; reason utente sconosciuto -> `user_rule`; `permission_denied`/`io_error` -> `IncompleteSnapshotError`, mai `newly_excluded`; nessun dettaglio/pattern/percorso assoluto nei messaggi o nella serializzazione.
- **A2:** instabile due volte poi stabile -> successo al terzo tentativo; instabile sempre -> `IncompleteSnapshotError` dopo esattamente 3 tentativi; nessuna attesa (nessuna chiamata a `sleep`); `AccessDeniedError`, `PermissionError`, file mancante e fuori radice non ritentati (1 tentativo); nessun retry dell'intero snapshot.
- **A3:** `VERIFY_ALL` predefinita; `OPTIMIZED` fallisce esplicitamente e non usa hash in cache; `VerificationMode` ha esattamente i due valori.
- **A9:** digest identico a parità di configurazione e ordine diverso dei set; digest diverso per ogni campo di idoneità modificato, incluse estensioni dello scanner e `weakened_defaults`; digest diverso se si inverte l'ordine di `extra_rules`; prefisso `p1:` e versione dell'algoritmo; root non inclusa (stesso digest per root diverse); valore non supportato rifiutato; nessun segreto.
- **Snapshot:** `snapshot_id` indipendente da `collected_at`; stesso albero sotto root diverse -> stesso id; ordinamento e unicità dei percorsi; round-trip della serializzazione; snapshot incompleto -> eccezione e baseline invariato; file vuoto, bootstrap, ripetizione idempotente.

### Questioni architetturali aperte (NON approvate)

| ID | Questione | Raccomandazione |
|---|---|---|
| Q1 | **APPROVED (3D.0, ridefinita; vedi §5-sexies)** Comportamento con baseline assente (`previous=None`): ChangeSet di bootstrap a collezioni vuote. La domanda originale (codice `not_eligible`) è chiusa: Q13 APPROVED (3D.1), nessun nuovo `ReasonCode` | Bootstrap: collezioni vuote, `previous_snapshot_id=None`, nessun file `added`/`deleted` |
| Q2 | **APPROVED (3C.2, vedi §5-quinquies)** Forma con cui si segnalano i fallimenti non ritentati (policy, permessi, file mancante) | Convertirli in `IncompleteSnapshotError` con solo codici e categoria sicura nei messaggi, senza concatenare l'eccezione originale (revisionata in 5C.1; prima: con exception chaining) |
| Q3 | **APPROVED (3C.2)** Classificazione di `invalid_path`/`invalid_metadata` come fallimenti | Fail closed (snapshot incompleto) |
| Q4 | **APPROVED (3C.2)** Contenuto di `snapshot_id`: includere `mtime_ns` dei `FileFingerprint` | Sì (content-addressed, escluso solo `collected_at`) |
| Q5 | **APPROVED (3C.2)** Collisioni per case/Unicode (`NFC` + `casefold`) | `IncompleteSnapshotError` solo con `case_sensitive=False` |
| Q6 | **APPROVED (3D.0; spostamento di `VerificationMode` APPROVED in 3D.1, vedi §5-sexies)** Campo `verification_mode` additivo in `ChangeSet` (modello 2A) | Campo con default `VERIFY_ALL`, `OPTIMIZED` rifiutata in V1 |
| Q7 | **APPROVED (3C.2)** Tipo di eccezione per `OPTIMIZED` non supportata | `NotImplementedError` (nessuna eccezione F005 nella gerarchia approvata) |
| Q8 | **APPROVED (3C.2)** Secondo passaggio di scansione per file aggiunti/rimossi durante la raccolta | Non in V1: snapshot coerente per file, non atomico sul repository |
| Q9 | **APPROVED (3C.2)** Reason code utente uguale a `io_error`/`permission_denied` interpretato come fallimento | Accettato (fail closed); documentare |
| Q10 | A4-A8 (file non UTF-8, root canonica, identità del repository, `db_path`, nuovo baseline) | In parte risolta da S3-S6, S10 e S12 (APPROVED, 4A.1, §5-septies); A4 (file non UTF-8) resta da confermare |

Le proposte dettagliate per Q2-Q5 e Q7-Q9 e il contratto di `RepositorySnapshot`/`collect_snapshot` sono in §5-quinquies (stato: **APPROVED in 3C.2**, non ancora implementato).

## 5-quinquies. Snapshot Contract (Fase 3C.0 proposta, 3C.2 approvata il 2026-12-09)

**Stato: Q2, Q3, Q4, Q5, Q7, Q8, Q9 e Q11 APPROVED da Hervé (3C.2).** Il contratto di `RepositorySnapshot`/`collect_snapshot` qui sotto è il contratto approvato, implementato in 3C (commit `4d3cac3`). Q1 e Q6 sono formalizzate in §5-sexies (3D.0), Q10 alla fase 4. Verificata sui sorgenti reali (HEAD `dfebb84`). Non modifica A1, A2, A3, A9 (§5-quater) né le API F001-F004 e 2A-2C.

### Decisioni proposte (Q2-Q5, Q7-Q9)

| ID | Testo originale | Proposta | Stato |
|---|---|---|---|
| Q2 | Forma con cui si segnalano i fallimenti non ritentati (policy, permessi, file mancante) | `AccessDeniedError`, `OSError` e `ValueError` (violazione di radice) sollevati da `fingerprint_file` sono convertiti in `IncompleteSnapshotError` sollevata fuori dal blocco `except` (nessun `__cause__`/`__context__`, nessun `raise ... from exc` sull'eccezione originale); messaggi pubblici con soli codici, conteggi e categoria sicura (es. `PermissionError`), mai percorsi assoluti; nessun retry. `TypeError` e gli errori inattesi si propagano (errore di programmazione) | APPROVED (3C.2); revisionata in 5C.1 (difetto 5C-1) |
| Q3 | Classificazione di `invalid_path`/`invalid_metadata` come fallimenti | Insieme dei codici di fallimento in `denials`: `permission_denied`, `io_error`, `not_found`, `not_a_directory`, `invalid_path`, `invalid_metadata`; ogni altro codice è un'esclusione di policy. Estende Q3: `not_found` e `not_a_directory` in `denials` indicano un elemento sparito o sostituito durante la scansione. Mai classificati come `newly_excluded` | APPROVED (3C.2) |
| Q4 | Contenuto di `snapshot_id`: includere `mtime_ns` dei `FileFingerprint` | `snapshot_id = "s1:" + SHA-256` del JSON canonico di schema, `policy_fingerprint`, `verification` e `files` (con `mtime_ns`); escluso solo `collected_at`; serializzazione canonica deterministica. Il rilevamento dei cambiamenti di contenuto resta basato solo su SHA-256 (`mtime_ns` non prova uguaglianza di contenuto) | APPROVED (3C.2) |
| Q5 | Collisioni per case/Unicode (`NFC` + `casefold`) | Con `case_sensitive=False` due percorsi distinti con la stessa chiave `NFC` + `casefold` rendono lo snapshot incompleto; con `True` sono ammessi. I percorsi memorizzati non sono normalizzati; non si sceglie mai silenziosamente un percorso | APPROVED (3C.2) |
| Q7 | Tipo di eccezione per `OPTIMIZED` non supportata | `collect_snapshot(verification=OPTIMIZED)` solleva `NotImplementedError` prima di ogni accesso al filesystem; il costruttore di `RepositorySnapshot` rifiuta `OPTIMIZED` con `ValueError`; un valore non `VerificationMode` dà `TypeError`; `VerificationMode` ha i valori `VERIFY_ALL` e `OPTIMIZED`, in V1 solo `VERIFY_ALL` è supportata | APPROVED (3C.2) |
| Q8 | Secondo passaggio di scansione per file aggiunti/rimossi durante la raccolta | Nessun secondo passaggio in V1; lo snapshot è coerente per singolo file, non atomico sull'intero repository. Rischi residui di modifiche concorrenti documentati come limite (TOCTOU, file creati dopo il proprio passaggio) | APPROVED (3C.2) |
| Q9 | **APPROVED (3C.2)** Reason code utente uguale a `io_error`/`permission_denied` interpretato come fallimento | Accettato (fail closed): al più abortisce lo snapshot, mai un bypass; documentato | APPROVED (3C.2) |

Nuova questione scoperta in questa fase:

| ID | Questione | Proposta | Stato |
|---|---|---|---|
| Q11 | `fingerprint_file` calcola il percorso relativo con `Path(os.path.abspath(path)).relative_to(policy.config.root)` senza normalizzare `root`: con una `root` relativa (es. `Path(".")`) solleva `ValueError` anche per file validi (verificato). Lo scanner invece usa la root risolta | `collect_snapshot` richiede una `policy.config.root` assoluta (altrimenti `ConfigurationError`) e passa a `fingerprint_file` il percorso lessicale `policy.config.root / relative_path`. `fingerprint_file()` e `hashing.py` NON vengono modificati: l'alternativa del fix additivo è scartata | APPROVED (3C.2) |

### Contratto approvato: `RepositorySnapshot` (modulo `monthasdevmind.knowledge.snapshot`)

```python
class VerificationMode(StrEnum):
    VERIFY_ALL = "verify_all"
    OPTIMIZED = "optimized"

SNAPSHOT_ID_PREFIX = "s1:"

@dataclass(frozen=True, slots=True)
class RepositorySnapshot:
    snapshot_id: str
    policy_fingerprint: str
    verification: VerificationMode
    collected_at: datetime
    files: tuple[FileFingerprint, ...]
    schema_version: int = SCHEMA_VERSION
```

- **Invarianti (`__post_init__`):** `policy_fingerprint` aderente a `p1:[0-9a-f]{64}`; `verification` è un `VerificationMode` e in V1 solo `VERIFY_ALL` (altrimenti `ValueError`); `collected_at` è un `datetime` con timezone, normalizzato a UTC; `files` è una collezione di `FileFingerprint` ordinata per `relative_path` (confronto per code point, indipendente dalla piattaforma) e senza duplicati (`ValueError`); `schema_version == SCHEMA_VERSION`; `snapshot_id` coincide con il valore calcolato dal contenuto, altrimenti `ValueError`.
- **Costruzione:** il costruttore valida; `RepositorySnapshot.build(files, policy_fingerprint, verification, collected_at)` calcola `snapshot_id` e ordina i file.
- **`snapshot_id`:** `"s1:" + SHA-256 (hex minuscolo)` del JSON canonico `{"schema_version", "policy_fingerprint", "verification", "files": [FileFingerprint.to_dict()...]}` con chiavi ordinate, separatori compatti, `ensure_ascii=True`. Indipendente da `collected_at`, dalla radice e da percorsi assoluti.
- **Serializzazione:** `to_dict()` con `schema_version`, `snapshot_id`, `policy_fingerprint`, `verification` (valore), `collected_at` (ISO-8601 UTC), `files` (`FileFingerprint.to_dict()`); `from_dict()` ricostruisce e rivalida (id incoerente o dati non validi -> `ValueError`, che lo store tradurrà in `CorruptedStateStoreError`). Nessuna root assoluta, nessun contenuto, nessuna lista di esclusi.
- **Identità separate:** identità dello snapshot (`snapshot_id`), fingerprint della policy (`policy_fingerprint`) e identità del repository (store, fase 4) non si mescolano.
- **Completezza:** non esiste un campo di stato; un'istanza è completa per costruzione, uno snapshot incompleto solleva `IncompleteSnapshotError`.

### Contratto approvato: `collect_snapshot`

```python
MAX_HASH_ATTEMPTS = 3

def collect_snapshot(
    policy: FileAccessPolicy,
    *,
    verification: VerificationMode = VerificationMode.VERIFY_ALL,
    clock: Callable[[], datetime] = _utc_now,
    max_attempts: int = MAX_HASH_ATTEMPTS,
    fingerprinter: Callable[[Path, FileAccessPolicy], FileFingerprint] = fingerprint_file,
) -> RepositorySnapshot: ...
```

- **Argomenti:** `policy` non `FileAccessPolicy` o `verification` non `VerificationMode` -> `TypeError`; `max_attempts` deve essere un intero tra 1 e `MAX_HASH_ATTEMPTS` (mai oltre il limite A2), altrimenti `ValueError`; `OPTIMIZED` -> `NotImplementedError`; root non assoluta -> `ConfigurationError` (Q11).
- **Scanner:** `RepositoryScanner(str(policy.config.root), policy)` costruito internamente: scanner e hashing usano la stessa policy; nessuna modifica a F001. Si usa `scan_with_metadata()` e `denials`.
- **Policy:** `policy_fingerprint(policy)` calcolato all'inizio e ricalcolato alla fine; se differisce (costanti dello scanner modificate durante la raccolta) -> `IncompleteSnapshotError`.
- **Esclusi:** i percorsi negati con codici non di fallimento (Q3) non entrano nello snapshot e non vengono mai hashati; non si registrano nello snapshot (la classificazione `newly_excluded` è della fase 3D).
- **Fallimenti di I/O:** `denials` con codici di fallimento -> `IncompleteSnapshotError` con soli codici e conteggi (nessun percorso); file sparito tra scansione e hash (`OSError`) -> `IncompleteSnapshotError`.
- **Hash:** `fingerprinter(policy.config.root / relative_path, policy)` per ogni file in ordine; mai `ContentReader`.
- **Instabilità e retry:** si ritenta solo `IncompleteSnapshotError` di `fingerprint_file`, fino a `max_attempts` tentativi, senza attesa; esauriti -> `IncompleteSnapshotError`. Nessun retry dell'intero snapshot.
- **Completezza:** al termine si controllano duplicati e collisioni (Q5), la stabilità della root risolta e del fingerprint di policy; solo allora si costruisce lo snapshot con `collected_at = clock()` letto all'inizio. La funzione non scrive mai su disco né aggiorna un baseline.
- **Limiti:** TOCTOU residuo, hard link e reparse point Windows (come F004/F005); snapshot non atomico (Q8).

### Compatibilità verificata

- `FileFingerprint`: riuso di `to_dict()`/`from_dict()` e dell'ordinamento per `relative_path`; nessuna modifica.
- `ExcludedFile` e `ChangeSet`: non usati in 3C; nessuna modifica. `ChangeSet.verification_mode` resta rinviato alla 3D (Q6).
- `FileAccessPolicy` e `RepositoryScanner`: usati solo tramite API pubbliche (`config`, costruttore dello scanner con policy, `scan_with_metadata()`, `denials`).
- `fingerprint_file()`: invariato; il vincolo sulla root assoluta (Q11) è gestito nel collettore.
- `policy_fingerprint()`: invariato.

### API additive richieste

- `monthasdevmind.knowledge.snapshot`: `VerificationMode`, `RepositorySnapshot`, `collect_snapshot`, `MAX_HASH_ATTEMPTS`, `SNAPSHOT_ID_PREFIX`.
- Nessuna modifica a moduli esistenti: `hashing.py` e `fingerprint_file()` restano invariati (Q11 approvata senza fix).

### Test obbligatori per decisione approvata (3C)

- **Q2:** `AccessDeniedError`, `PermissionError`, file sparito e `ValueError` di radice -> un solo tentativo e `IncompleteSnapshotError` senza `__cause__` né `__context__` (5C.1); il messaggio riporta solo la categoria sicura e non contiene il percorso assoluto del repository né del file, nemmeno nel traceback formattato; `TypeError` propagato.
- **Q3:** per ciascuno dei sei codici (`permission_denied`, `io_error`, `not_found`, `not_a_directory`, `invalid_path`, `invalid_metadata`) una denial finta -> `IncompleteSnapshotError`; un'esclusione di policy (es. `sensitive_file`) -> file omesso e snapshot valido; nessun file negato viene hashato; nessuno dei sei codici produce `newly_excluded`.
- **Q4:** `mtime_ns` diverso -> id diverso; `collected_at` diverso -> id uguale; stessa struttura sotto radici diverse -> stesso id; ordine di inserimento dei file irrilevante; serializzazione canonica byte-identica; un contenuto diverso con stesso `mtime_ns` ha hash SHA-256 diverso (il rilevamento resta basato su SHA-256).
- **Q5:** `A.py`/`a.py` e varianti NFC/NFD con `case_sensitive=False` -> `IncompleteSnapshotError` senza scelta silenziosa; con `case_sensitive=True` ammessi (test dipendente dal filesystem, Linux/macOS non verificati).
- **Q7:** `OPTIMIZED` in `collect_snapshot` -> `NotImplementedError` senza accessi al filesystem né hash; costruttore `RepositorySnapshot` con `OPTIMIZED` o stringa non valida -> `ValueError`; tipo non `VerificationMode` -> `TypeError`; `VerificationMode` ha esattamente i due valori.
- **Q8:** una sola chiamata a `scan_with_metadata()`; file creato dopo il proprio passaggio non provoca errore; limiti residui documentati.
- **Q9:** regola utente con reason `io_error` e con `permission_denied` -> `IncompleteSnapshotError` (fail closed).
- **Q11:** root relativa -> `ConfigurationError` prima di ogni accesso al filesystem, messaggio senza percorsi; con root assoluta i percorsi passati a `fingerprinter` sono `root / relative_path` assoluti; `hashing.py` non modificato.
- **Retry (A2):** instabile due volte poi stabile -> 3 tentativi; sempre instabile -> esattamente 3 tentativi e nessuna attesa; `max_attempts` fuori dall'intervallo rifiutato.
- **Snapshot:** ordinamento deterministico, duplicati rifiutati, round-trip, id incoerente rifiutato, repository vuoto, fingerprint di policy non valido rifiutato, nessun uso di `ContentReader`.

### Contraddizioni e punti da chiarire (nessuna blocca la 3C)

- Q7 "valori non validi nel costruttore -> `ValueError`": interpretato come `ValueError` per `OPTIMIZED` e per stringhe non valide; `TypeError` per tipi errati.
- Q11 con root assoluta ma non risolta (symlink): lo scanner usa la root risolta; il collettore usa percorsi lessicali `config.root / relative_path` e verifica a fine raccolta che la root risolta non sia cambiata.
- Q1 e Q6 sono state formalizzate in §5-sexies (3D.0); Q10 resta alla fase 4. (Nota storica 3C.2: all'epoca Q1 e Q6 erano aperte.)

### Rischi residui

- Un file che cresce durante l'hash può dare `AccessDeniedError(TOO_LARGE)`: non ritentato (A2), lo snapshot risulta incompleto.
- Collisioni di nome e forma Unicode dipendono dal filesystem (Windows verificato; Linux/macOS no).
- Un `touch` cambia `snapshot_id` anche senza modifiche al contenuto (Q4).
- Concorrenza sul filesystem (TOCTOU, file creati o sostituiti durante la raccolta) non eliminabile in V1 (Q8).

## 5-sexies. Snapshot Comparison Decisions Q1, Q6, Q12, Q13 (Fase 3D.0 e 3D.1, 2026-12-09)

**Stato:** Q1, Q6 (3D.0), Q12, Q13 e lo spostamento di `VerificationMode` (3D.1) e Q14 (3D.3) sono APPROVED da Hervé. Restano PROPOSED il modulo `comparison.py` e l'assenza di bump di `SCHEMA_VERSION` (vedi "Ambiguità irrisolte").

Documentazione soltanto: nessun codice di 3D è implementato. Baseline verificata: branch `feature/F005-repository-change-detection`, HEAD `4d3cac3` (3C: `snapshot.py`, `RepositorySnapshot`, `collect_snapshot`). Contratti verificati sui sorgenti: `ChangeSet` (frozen, slots, `SCHEMA_VERSION = 1`, campi `added`, `modified`, `deleted`, `unchanged`, `snapshot_id`, `previous_snapshot_id=None`, `newly_excluded=()`), `RepositorySnapshot` e `FileFingerprint`.

### Q1 — Bootstrap (APPROVED, 3D.0)

Quando `previous is None`, `compare_snapshots` restituisce un `ChangeSet` con `added`, `modified`, `deleted`, `unchanged` e `newly_excluded` vuoti, `previous_snapshot_id=None` e `snapshot_id = current.snapshot_id`; lo snapshot iniziale è il baseline. Nessun file iniziale è `added` e nessuno è `deleted`. Il nome del campo esistente resta `snapshot_id` (nessuna rinomina in `current_snapshot_id`: sarebbe una modifica incompatibile della fase 2A). Coerente con C1 e con l'invariante esistente di `ChangeSet` ("il bootstrap richiede collezioni vuote").

### Contratto esatto (Q6 APPROVED, 3D.0 e 3D.1)

Contratto esatto (additivo, ultimo campo con default, il costruttore esistente resta valido):

```python
@dataclass(frozen=True, slots=True)
class ChangeSet:
    added: tuple[str, ...]
    modified: tuple[str, ...]
    deleted: tuple[str, ...]
    unchanged: tuple[str, ...]
    snapshot_id: str
    previous_snapshot_id: str | None = None
    newly_excluded: tuple[ExcludedFile, ...] = ()
    verification_mode: VerificationMode = VerificationMode.VERIFY_ALL
```

- Validazione in `__post_init__`: istanza di `VerificationMode` o stringa valida (coerciata); stringa non valida -> `ValueError`; tipo diverso -> `TypeError`; `OPTIMIZED` -> `ValueError` in V1 (stessa regola del costruttore di `RepositorySnapshot`).
- `to_dict()` aggiunge la chiave `"verification_mode"` (valore stringa); l'ordine delle chiavi e la serializzazione restano deterministici.
- `SCHEMA_VERSION` resta 1: nessun `ChangeSet` è persistito prima della fase 4 e lo stesso valore è usato dagli snapshot. I test esistenti (`test_changes.py`) controllano solo `schema_version` e l'uguaglianza tra due `to_dict()`, quindi restano compatibili.
- **Import circolare (APPROVED, 3D.1):** `snapshot.py` importa già `changes.py`; `changes.py` non può importare `snapshot.py`. `VerificationMode` viene definita in `changes.py` e riesportata da `snapshot.py` (`from monthasdevmind.knowledge.changes import VerificationMode`): `monthasdevmind.knowledge.snapshot.VerificationMode` resta importabile ed è la stessa classe (`is`), quindi tutti gli import esistenti restano validi. Nessun nuovo modulo e nessun import circolare (`changes.py` non importa mai `snapshot.py`).

### Contratto di `compare_snapshots` (Q12 APPROVED nei principi; modulo `knowledge/comparison.py` e nome del secondo parametro PROPOSED)

```python
def compare_snapshots(
    previous: RepositorySnapshot | None,
    current: RepositorySnapshot,
    *,
    exclusions: Mapping[str, str] | None = None,       # Q12 APPROVED
    verified_absent: AbstractSet[str] | None = None,   # Q14 APPROVED (3D.3)
) -> ChangeSet: ...
```

Funzione pura: nessun accesso a filesystem, policy, rete o orologio; le prove sono dati già raccolti dal chiamante (orchestratore 3E). Regole:

- `ADDED`: percorso solo in `current`. `MODIFIED`: stesso percorso, `content_hash` (SHA-256) diverso. `UNCHANGED`: stesso percorso, stesso `content_hash`. `size_bytes` e `mtime_ns` non decidono mai l'esito; nessuna rilevazione di rinomine (D3: un cambio di maiuscole o Unicode è `deleted` + `added`).
- **Percorsi solo in `previous`** (candidati): ognuno deve avere esattamente una prova.
  - In `exclusions` -> `NEWLY_EXCLUDED` (prova esplicita di policy).
  - In `verified_absent` -> `DELETED` (assenza verificata).
  - Nessuna prova -> `IncompleteSnapshotError` (fail closed): la cancellazione non si deduce mai dall'assenza del percorso in `current`. Il messaggio contiene solo il conteggio.
- Quindi senza prove `compare_snapshots(previous, current)` funziona solo se non ci sono percorsi solo in `previous`.
- **Contratto della prova di esclusione (`exclusions`):** mappa percorso relativo POSIX (normalizzato con `normalize_relative_path`) -> codice motivo `str`. Il chiamante la costruisce valutando il singolo percorso con `FileAccessPolicy` (stessi codici F004). Il codice è normalizzato come A1 (valore di `ReasonCode`, altrimenti `user_rule`); `allowed` o un codice di fallimento (`permission_denied`, `io_error`, `not_found`, `not_a_directory`, `invalid_path`, `invalid_metadata`) -> `IncompleteSnapshotError`, mai `newly_excluded`. Il risultato è `ExcludedFile(relative_path, reason_normalizzato)`. Nessun nuovo `ReasonCode` (Q13).
- **Contratto della prova di assenza (`verified_absent`):** insieme di percorsi relativi POSIX normalizzati la cui assenza è stata verificata per singolo percorso (C2: `lstat` conferma `FileNotFoundError`/`NotADirectoryError`, entro la radice autorizzata). Un percorso con esito non verificabile (permessi, I/O) non va incluso: l'orchestratore deve fallire prima con `IncompleteSnapshotError`.
- **Validazione delle prove:** `exclusions` non Mapping o `verified_absent` non insieme (una `str` non è accettata) -> `TypeError`; chiavi non stringhe -> `TypeError`; percorsi non normalizzabili o duplicati dopo la normalizzazione -> `ValueError`; un percorso in entrambe le prove o presente in `current` -> `IncompleteSnapshotError` (3D.3); un percorso della prova ignoto a `previous` -> `ValueError`; prove con `previous=None` -> `ValueError`. Con `previous=None` (Q1) non si accettano prove.
- Le prove non sono autenticabili dalla funzione pura: la correttezza dipende dall'orchestratore (rischio residuo).
- Validazioni degli snapshot: `current` non `RepositorySnapshot` o `previous` né `None` né `RepositorySnapshot` -> `TypeError`; `policy_fingerprint` diverso (con `previous` presente) -> `PolicyFingerprintMismatchError` (messaggio senza fingerprint completi né percorsi); `schema_version` diversa -> `ValueError` (difensivo: i costruttori già la impongono); percorsi duplicati o non ordinati in uno snapshot -> `ValueError` (difensivo); `verification` non `VERIFY_ALL` -> `ValueError`. `ChangeSet.verification_mode = current.verification`.
- Ordinamento: le quattro liste e `newly_excluded` sono ordinate per percorso (già garantito da `ChangeSet`); risultato indipendente dall'ordine di costruzione e delle prove; stesso `snapshot_id` in `previous` e `current` -> tutti `unchanged`, `has_changes` falso.
- Il confronto non aggiorna alcun baseline e non scrive su disco.

### Decisioni Q12 e Q13 (APPROVED, 3D.1)

| ID | Decisione | Stato |
|---|---|---|
| Q12 | Parametro opzionale keyword-only `exclusions` in `compare_snapshots()`; la funzione resta pura (nessun accesso al filesystem). `DELETED` solo con prova verificata di assenza; `NEWLY_EXCLUDED` solo con prova esplicita di policy; se l'assenza non è verificabile si fallisce chiusi (`IncompleteSnapshotError`); mai dedurre la cancellazione da un percorso mancante. Contratti delle prove nella sezione precedente. Rispetto alla proposta 3D.0 (percorsi senza prova = `deleted`) la decisione approvata è più restrittiva e la sostituisce | APPROVED (3D.1) |
| Q13 | Nessun nuovo `ReasonCode` `not_eligible` in F004; si riusano i codici F004 esistenti. L'idoneità specifica di F005 si rappresenta con i modelli di dominio F005 solo se necessario (oggi non serve: i percorsi senza prova falliscono chiusi) | APPROVED (3D.1) |
| Q14 | Secondo parametro keyword-only `verified_absent: AbstractSet[str] | None = None`; percorsi POSIX normalizzati, nessuna correzione silenziosa; `DELETED` solo con prova esplicita; prova mancante o contraddittoria -> `IncompleteSnapshotError`; produttore in 3E. Contratto esatto nella sezione "Contratto Q14" | APPROVED (3D.3) |

### Compatibilità

- `ChangeSet`: additivo con default; `FileFingerprint`, `ExcludedFile`, `RepositorySnapshot`, `collect_snapshot` e API F001-F004 invariati. `VerificationMode` si sposta in `changes.py` con riesportazione da `snapshot.py` (stessa classe, import esistenti validi); `test_snapshot.py` importa già `VerificationMode` da `snapshot`.
- Serializzazione di `ChangeSet`: nuova chiave `verification_mode`; nessun consumatore persistente esistente.

### Test obbligatori (3D)

- **Q1:** `previous=None` -> collezioni vuote, `previous_snapshot_id=None`, `snapshot_id=current.snapshot_id`, `is_bootstrap`; snapshot vuoto e non vuoto; nessun `added`/`deleted`.
- **Q6:** default `VERIFY_ALL`; costruttore 2A senza il nuovo campo invariato; `OPTIMIZED` e stringhe non valide -> `ValueError`; tipo errato -> `TypeError`; `to_dict()` contiene `verification_mode`, deterministico (JSON identico); frozen/slots; `snapshot.VerificationMode is changes.VerificationMode`; nessun import circolare (`import` pulito di entrambi i moduli in processo nuovo).
- **Confronto:** added, modified, deleted, unchanged; stesso hash con `mtime_ns` diverso -> `unchanged`; stesso `snapshot_id` -> tutto `unchanged`; rinomina e cambio di maiuscole -> `deleted` + `added`; ordine indipendente dall'ordine d'ingresso; percorsi Unicode; repository vuoti.
- **Validazioni:** `policy_fingerprint` diverso -> `PolicyFingerprintMismatchError` senza fingerprint nel messaggio; tipi errati -> `TypeError`; snapshot difensivamente invalidi -> `ValueError`; nessun accesso al filesystem (la funzione è pura).
- **Q12/Q13/Q14:**
  - nessun accesso al filesystem durante il confronto (open/stat/walk monkeypatchati a errore);
  - percorso solo in `previous` con prova in `exclusions` -> `newly_excluded` con codice F004 preservato; codice sconosciuto -> `user_rule`; nessun `not_eligible`;
  - percorso solo in `previous` in `verified_absent` -> `deleted`;
  - percorso solo in `previous` senza prova -> `IncompleteSnapshotError` (messaggio senza percorsi);
  - codice di fallimento o `allowed` in `exclusions` -> `IncompleteSnapshotError`;
  - percorso in entrambe le prove o prova per percorso presente in `current` -> `IncompleteSnapshotError` (3D.3); prova per percorso ignoto a `previous`, prove duplicate dopo la normalizzazione, o prove con `previous=None` -> `ValueError`;
  - tipi errati (`str` come insieme, chiavi non `str`) -> `TypeError`;
  - ordine delle prove irrilevante per il risultato;
  - nessun `newly_excluded` né `deleted` per percorsi presenti in `current`.

### Rischi residui

- Le prove (`exclusions`, `verified_absent`) non sono autenticabili da una funzione pura: un orchestratore (3E) errato può produrre `deleted` o `newly_excluded` non corretti. La raccolta per singolo percorso deve essere testata in 3E.
- Un file che cambia stato tra la verifica e il confronto (TOCTOU, Q8) non è rilevabile.
- Sensibilità a maiuscole e Unicode dipende dal filesystem; Linux e macOS non verificati senza CI.

### Contratto Q14: `verified_absent` (APPROVED, 3D.3)

**Decisione approvata da Hervé (3D.3):** `compare_snapshots()` resta pura; parametro `verified_absent: AbstractSet[str] | None = None`; percorsi già POSIX relativi normalizzati, rifiutati se non validi senza correzioni silenziose; `DELETED` solo con prova esplicita in `verified_absent`; un percorso non può essere insieme presente in `current`, verificato assente e `newly_excluded`; prova mancante o contraddittoria -> `IncompleteSnapshotError`; il produttore delle prove è implementato in 3E e NON in 3D. Le sezioni sotto dettagliano il contratto; dove la proposta 3D.2 prevedeva `ValueError` per prove contraddittorie, prevale la decisione approvata (`IncompleteSnapshotError`).

**Firma esatta proposta** (invariata rispetto a 3D.1):

```python
def compare_snapshots(
    previous: RepositorySnapshot | None,
    current: RepositorySnapshot,
    *,
    exclusions: Mapping[str, str] | None = None,
    verified_absent: AbstractSet[str] | None = None,
) -> ChangeSet: ...
```

**Input `verified_absent`:** `collections.abc.Set[str]` (`frozenset`/`set`) di percorsi relativi POSIX. Ogni elemento deve essere già in forma normalizzata (`normalize_relative_path(p) == p`: NFC, `/`, senza `.`/`..`, non assoluto, non vuoto, senza byte NUL); la funzione NON corregge silenziosamente (fail closed su input non canonico). `None` equivale all'insieme vuoto. `str`, `bytes`, liste o iteratori non sono accettati (`TypeError`: una `str` sarebbe iterata per carattere). Il tipo è volutamente primitivo: nessun nuovo modello pubblico in 3D.

**Semantica:** un percorso in `verified_absent` dichiara che un componente autorizzato ha verificato, DOPO la raccolta di `current`, che il percorso non esiste nella radice confinata. Non dichiara nulla sull'idoneità.

**Produttore delle prove (componente autorizzato, fase 3E; NON introdotto in 3D):** l'orchestratore di integrazione con lo stato del repository, non `compare_snapshots`. Obblighi approvati (3D.3): operare entro la radice autorizzata, usare controlli `lstat` confinati, applicare `FileAccessPolicy`, fallire chiuso nell'incertezza, non dedurre mai l'assenza dalla sola omissione dello scanner. Per ogni candidato (percorso solo in `previous`, ricavato da insiemi già in memoria), con radice assoluta autorizzata (Q11):
1. costruisce il percorso assoluto dalla radice e ne verifica il confinamento (nessuna uscita via symlink, come F004);
2. `lstat` senza seguire symlink; `FileNotFoundError`/`NotADirectoryError` -> assenza verificata -> `verified_absent`;
3. se il percorso esiste: `FileAccessPolicy` lo valuta; negato con codice F004 non di fallimento -> `exclusions[path] = codice` (esclusione, mai assenza); negato con codice di fallimento (Q3) o `allowed` (esiste ed è idoneo ma manca da `current`: snapshot incoerente/TOCTOU) -> `IncompleteSnapshotError`;
4. `PermissionError`, altri `OSError`, radice non più valida o verifica non completata per qualunque candidato -> `IncompleteSnapshotError` dell'intero confronto (nessuna prova parziale); mai un fallback a "non esiste".
Esclusione e assenza sono disgiunte per costruzione: un percorso appartiene a una sola prova. Il produttore non scrive il baseline e non espone percorsi assoluti negli errori.

**Validazione (ordine deterministico, tutti prima di ogni classificazione):**
| Caso | Esito |
|---|---|
| `verified_absent` o `exclusions` con tipo errato (`str`, lista, chiavi non `str`, valori non `str`) | `TypeError` |
| Percorso non normalizzato/non valido | `ValueError` (senza echo del percorso) |
| Duplicati: impossibili in un `Set`; in `exclusions` due chiavi equivalenti dopo normalizzazione | `ValueError` |
| Percorso in `verified_absent` ed `exclusions` (prova in conflitto) | `IncompleteSnapshotError` (approvato 3D.3: prova contraddittoria) |
| Percorso presente in `current` e in una prova (`verified_absent` o `exclusions`) | `IncompleteSnapshotError` (approvato 3D.3: prova contraddetta dallo snapshot) |
| Percorso di una prova assente da `previous` (non è un candidato) | `ValueError` |
| Qualsiasi prova con `previous=None` | `ValueError` |
| Percorso solo in `previous` senza alcuna prova | `IncompleteSnapshotError` (fail closed; verifica incompleta) |
| `exclusions` con `allowed` o codice di fallimento (Q3/Q9) | `IncompleteSnapshotError` |
| `policy_fingerprint` diverso | `PolicyFingerprintMismatchError` (prima di valutare le prove) |
Gli errori usano messaggi con soli conteggi: mai percorsi, fingerprint completi né contenuti.

**Fiducia:** `compare_snapshots` non può autenticare le prove (funzione pura); la correttezza dipende dal produttore 3E. Questo è un rischio residuo accettato e documentato, non un controllo di sicurezza.

**Test obbligatori Q14 (3D):** insieme vuoto/`None` con `previous` senza candidati -> ok; candidato con assenza -> `deleted`; candidato senza prova -> `IncompleteSnapshotError`; prova in conflitto con `exclusions` -> `IncompleteSnapshotError`; prova per percorso in `current` (con `verified_absent` o `exclusions`) -> `IncompleteSnapshotError`; prova per percorso fuori da `previous` -> `ValueError`; percorso non normalizzato (`./a`, `a//b`, `..`, assoluto, backslash, non NFC) -> `ValueError`; `str`/`list`/`bytes` -> `TypeError`; prove con `previous=None` -> `ValueError`; risultato indipendente dall'ordine di inserimento; nessun accesso al filesystem (open/stat/scandir/walk monkeypatchati a errore); messaggi senza percorsi; `ChangeSet.verification_mode` preservato. Test del produttore (verifica per singolo percorso, symlink esterno, `PermissionError`, file ricomparso) in 3E.

**Raccomandazione di fase:** in 3D implementare solo il parametro primitivo `verified_absent` (nessun modello di evidenza nuovo, firma stabile e testabile). Un eventuale modello tipizzato (`AbsenceEvidence` con provenienza/timestamp) e il produttore vanno rinviati a 3E (integrazione con lo stato), dove esistono radice, policy e baseline; il parametro `Set[str]` resta compatibile perché il modello potrà produrlo. Alternativa scartata per 3D: dataclass `AbsenceEvidence` (più superficie pubblica senza produttore che la giustifichi).

### Ambiguità irrisolte

- ~~**Q14:** nome e forma del parametro `verified_absent`~~ — risolta, APPROVED (3D.3).
- Modulo `knowledge/comparison.py` per `compare_snapshots` (non ancora approvato).
- Nessun bump di `SCHEMA_VERSION` con il nuovo campo `verification_mode` (proposto, non approvato esplicitamente).
- Orchestratore che raccoglie le prove (3E): firma, uso di `lstat` e `FileAccessPolicy`, gestione dei fallimenti.
- Q10 (A4-A8): A5-A8 risolte da S3-S6, S10 e S12 (APPROVED, 4A.1, §5-septies); A4 (hash di file non UTF-8) resta da confermare.

## 5-septies. SQLite State Store Decisions S1-S12 (Fase 4A / 4A.1, 2026-12-09)

**Stato (aggiornato in 4E, v1.12):** le decisioni S1-S12 sono APPROVED da Hervé (4A.1). Il contratto pubblico, lo schema versione 1 e il comportamento transazionale descritti sotto sono **IMPLEMENTATI** in `monthasdevmind.knowledge.state_store` (commit `db11ad1` fase 4B, `c90dca1` fase 4C, `1f0a5fe` fase 4D) e **verificati sui sorgenti reali** in 4E; nelle sezioni seguenti il testo descrive il comportamento implementato. Le parti che vanno oltre la lettera della proposta 4A.1 (connessione per istanza, rifiuto degli hard link, validazione strutturale dello schema, controllo del `-journal`) sono elencate in «Scostamenti dalla proposta 4A.1 e stato di implementazione (4E)» e **restano in attesa di approvazione esplicita di Hervé** (non sono marcate APPROVED). `StateStoreBusyError` è in `changes.py` (additiva, S7). `RepositorySnapshot`, `FileFingerprint` e la gerarchia degli errori (`StateStoreError`, `CorruptedStateStoreError`, `UnsupportedSchemaError`, `BaselineConflictError`, `RepositoryIdentityMismatchError`, `PolicyFingerprintMismatchError`) non sono modificati.

### Decisioni approvate

| ID | Stato | Decisione |
|---|---|---|
| S1 | APPROVED | Journal SQLite in modalità `DELETE` (esplicita con `PRAGMA journal_mode=DELETE`); WAL eventualmente rivalutato in seguito. |
| S2 | APPROVED | Si conservano il baseline attivo e gli ultimi 5 snapshot storici; il baseline attivo non si cancella mai; la retention si implementa solo dopo aver verificato la persistenza atomica. |
| S3 | APPROVED | Identità del repository diversa -> `RepositoryIdentityMismatchError`; mai reset o sovrascrittura automatica di un database di un altro repository. |
| S4 | APPROVED | `replace_baseline()` esplicito con compare-and-swap; mai sostituzione automatica dopo `PolicyFingerprintMismatchError`. |
| S5 | APPROVED | La directory padre del database non viene creata automaticamente. |
| S6 | APPROVED | Il costruttore riceve `db_path: Path` e `repository_root: Path`; nessuna `FileAccessPolicy` nel costruttore. |
| S7 | APPROVED | Nuova `StateStoreBusyError(StateStoreError)` per i timeout di lock del database. |
| S8 | APPROVED | Nessun `ChangeSet` persistito in V1: solo snapshot, fingerprint, metadati e riferimento al baseline attivo. |
| S9 | APPROVED | `collected_at` non deve essere monotono; l'ordine della storia è esplicito (colonna `sequence`), non basato sui timestamp. |
| S10 | APPROVED | Identità deterministica derivata dalla radice canonica; normalizzazione per piattaforma e comportamento in caso di spostamento documentati. |
| S11 | APPROVED | `quick_check` alla prima apertura del database e su richiesta esplicita; nessun controllo di integrità completo prima di ogni operazione. |
| S12 | APPROVED | Percorso del database assoluto; rifiutati percorsi relativi, URI SQLite, `:memory:`, percorsi dentro il repository analizzato e oggetti di filesystem non supportati. |

### Contratto pubblico (IMPLEMENTATO, verificato in 4E; modulo `monthasdevmind.knowledge.state_store`)

```python
APPLICATION_ID = 0x4D444D53          # "MDMS"
SCHEMA_USER_VERSION = 1
DEFAULT_BUSY_TIMEOUT_SECONDS = 5.0
RETAINED_HISTORICAL_SNAPSHOTS = 5

@dataclass(frozen=True, slots=True)
class SnapshotRecord:
    sequence: int
    snapshot_id: str
    policy_fingerprint: str
    collected_at: datetime
    file_count: int
    is_baseline: bool

def compute_repository_identity(repository_root: Path) -> str: ...

class RepositoryStateStore:
    def __init__(
        self,
        db_path: Path,
        repository_root: Path,
        *,
        busy_timeout: float = DEFAULT_BUSY_TIMEOUT_SECONDS,
    ) -> None: ...
    @property
    def repository_identity(self) -> str: ...
    @property
    def closed(self) -> bool: ...
    def __enter__(self) -> Self: ...
    def __exit__(self, exc_type, exc, traceback) -> None: ...
    def close(self) -> None: ...
    def load_baseline(
        self, *, policy_fingerprint: str | None = None
    ) -> RepositorySnapshot | None: ...
    def commit_baseline(
        self, snapshot: RepositorySnapshot, *, expected_baseline_id: str | None
    ) -> None: ...
    def replace_baseline(
        self, snapshot: RepositorySnapshot, *, expected_baseline_id: str | None
    ) -> None: ...
    def list_snapshots(self) -> tuple[SnapshotRecord, ...]: ...
    def check_integrity(self) -> None: ...
```

- **Costruttore:** valida i tipi (`db_path` e `repository_root` devono essere `pathlib.Path`, altrimenti `TypeError`; `busy_timeout` deve essere un numero non booleano) e i percorsi (S12) e calcola l'identità (S10); non apre il database e non crea file (l'apertura è pigra alla prima operazione). Non accetta `FileAccessPolicy` (S6). Violazioni dei percorsi e `busy_timeout` fuori da (0, 3600] -> `ConfigurationError` (esistente in `policy.py`; non rientra nella gerarchia `ChangeDetectionError`, interpretazione di A7).
- **Connessione e ciclo di vita:** una connessione `sqlite3` per istanza dello store (`isolation_level=None`, `uri=False`, `check_same_thread=True`), aperta pigramente alla prima operazione e legata al thread che la crea (uso da un altro thread -> `StateStoreError`). Lo store non è condivisibile tra thread: più thread o processi usano istanze distinte sullo stesso file. `close()` e il context manager (`__enter__` restituisce `self`, `__exit__` chiama `close()`) rilasciano la connessione; `close()` è idempotente; dopo `close()` lo store non è riutilizzabile (`StateStoreError`, `__enter__` compreso). Se la chiusura fallisce (es. thread diverso) il riferimento alla connessione è conservato e `close()` può essere ripetuto dal thread corretto. Un'apertura fallita chiude la connessione e lascia lo store riutilizzabile. Non esiste `__del__`: uno store non chiuso produce un `ResourceWarning` alla garbage collection.
- **Apertura (prima operazione):** rivalida identità e percorso; crea il file se assente (`O_CREAT|O_EXCL`, `0o600` su POSIX); `connect`; `PRAGMA` (vedi sotto); `quick_check` (S11); inizializzazione dello schema se il database è vuoto (`BEGIN IMMEDIATE` con ricontrollo dell'assenza di oggetti, per la concorrenza tra processi) e validazione dello schema.
- **`load_baseline`:** transazione di sola lettura; verifica identità e schema; restituisce `None` se non esiste baseline; ricostruisce `RepositorySnapshot` dal costruttore (il ricalcolo di `snapshot_id` rileva manomissioni -> `CorruptedStateStoreError`) e confronta `file_count`; se `policy_fingerprint` è fornito e diverso da quello del baseline -> `PolicyFingerprintMismatchError` (nessun reset; il controllo avviene dopo la validazione della coerenza). Non esegue retention.
- **`commit_baseline`:** compare-and-swap ordinario. `expected_baseline_id=None` richiede baseline assente; altrimenti l'id atteso deve coincidere con il baseline attivo, altrimenti `BaselineConflictError` senza modifiche. Il `policy_fingerprint` dello snapshot deve coincidere con quello del baseline attivo, altrimenti `PolicyFingerprintMismatchError`. `snapshot` non `RepositorySnapshot` o `expected_baseline_id` non `str`/`None` -> `TypeError`; lo snapshot viene ricostruito dal costruttore prima della transazione (snapshot manomesso -> `ValueError`; `VERIFY_ALL` imposto dal modello).
- **`replace_baseline` (S4):** stesso compare-and-swap e stessa validazione, ma ammette un `policy_fingerprint` diverso da quello del baseline attivo; è l'unico modo per avanzare dopo un `PolicyFingerprintMismatchError`, ed è sempre una chiamata esplicita del chiamante (non è mai invocata da `commit_baseline`). Non aggira l'identità del repository (S3): un'identità diversa solleva sempre `RepositoryIdentityMismatchError`. Con `expected_baseline_id=None` ed assenza di baseline equivale a `commit_baseline`.
- **`list_snapshots`:** transazione di sola lettura; snapshot conservati in ordine di `sequence` crescente (S9), con il flag `is_baseline`; valori anomali -> `CorruptedStateStoreError`; nessuna retention.
- **`check_integrity` (S11):** esegue `PRAGMA quick_check` sulla connessione (aperta se necessario); esito diverso da `ok` -> `CorruptedStateStoreError`.
- **Idempotenza:** persistere uno snapshot con `snapshot_id` già presente non lo duplica né lo riscrive; il contenuto esistente (fingerprint di policy, modalità, versione di schema, file) viene verificato e, se diverso -> `CorruptedStateStoreError` (nessuna sovrascrittura silenziosa).

### Schema SQLite versione 1 (IMPLEMENTATO)

`PRAGMA application_id` = `0x4D444D53` (`APPLICATION_ID`); `PRAGMA user_version` = 1 (`SCHEMA_USER_VERSION`); `PRAGMA busy_timeout` = `busy_timeout` in millisecondi; `PRAGMA trusted_schema=OFF`; `PRAGMA foreign_keys=ON`; `PRAGMA journal_mode=DELETE` (S1); `PRAGMA synchronous=FULL`. Ogni PRAGMA viene riletto e verificato dopo l'impostazione; un valore diverso -> `StateStoreError`.

```sql
CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
) WITHOUT ROWID;                       -- repository_identity, created_at

CREATE TABLE snapshots (
    sequence           INTEGER PRIMARY KEY AUTOINCREMENT,   -- ordine esplicito (S9)
    snapshot_id        TEXT NOT NULL UNIQUE,
    policy_fingerprint TEXT NOT NULL,
    verification       TEXT NOT NULL,
    collected_at       TEXT NOT NULL,                       -- ISO-8601 UTC
    schema_version     INTEGER NOT NULL,
    file_count         INTEGER NOT NULL CHECK (file_count >= 0)
);

CREATE TABLE snapshot_files (
    snapshot_id   TEXT    NOT NULL REFERENCES snapshots(snapshot_id) ON DELETE CASCADE,
    relative_path TEXT    NOT NULL,
    content_hash  TEXT    NOT NULL,
    size_bytes    INTEGER NOT NULL CHECK (size_bytes >= 0),
    mtime_ns      INTEGER NOT NULL CHECK (mtime_ns >= 0),
    PRIMARY KEY (snapshot_id, relative_path)
) WITHOUT ROWID;

CREATE TABLE baseline (
    id          INTEGER PRIMARY KEY CHECK (id = 1),         -- riga singola
    snapshot_id TEXT NOT NULL REFERENCES snapshots(snapshot_id),
    updated_at  TEXT NOT NULL
);
```

- `meta.repository_identity` = `v1:` + SHA-256 esadecimale minuscolo dell'UTF-8 del percorso canonico (S10); `meta.created_at` in UTC. Un database corrisponde a un solo repository.
- Si memorizzano solo percorsi relativi di file già ammessi da F004, hash, dimensione e `mtime_ns`: mai contenuti, segreti, percorsi assoluti o `ChangeSet` (S8). I nomi di tabella e colonna sono costanti; ogni valore è un parametro SQL (nessuna interpolazione).
- `mtime_ns` e `size_bytes` stanno nei 64 bit di `INTEGER` di SQLite.
- Migrazione: `user_version` 0 con database vuoto (nessuna tabella) -> inizializzazione alla versione 1; `application_id` diverso o `user_version` diverso da quello supportato (inferiore con tabelle, o superiore) -> `UnsupportedSchemaError` (mai downgrade, riparazione o sovrascrittura); tabella mancante, oggetti inattesi (tabelle, colonne, indici, trigger, viste) o struttura diversa dal DDL di riferimento -> `CorruptedStateStoreError`. **In V1 non esistono migrazioni automatiche.**
- **Strategia futura di migrazione (non implementata, da approvare):** per una `user_version` N+1 si introdurrà una catena esplicita `v(n)->v(n+1)` eseguita in una sola transazione `BEGIN IMMEDIATE` che aggiorna anche `user_version`, preceduta da `quick_check`, senza downgrade e senza migrazione implicita all'apertura (richiederà un'API esplicita e una nuova approvazione); la validazione strutturale verrà estesa con il DDL di riferimento della nuova versione.
- **Validazione dello schema (implementata):** all'apertura e all'interno di ogni transazione si confrontano `application_id`, `user_version`, `sqlite_master` (tipo, nome, tabella, SQL normalizzato), `table_xinfo`, `foreign_key_list` e `index_list` con uno schema di riferimento costruito in memoria dal DDL v1; si verificano inoltre l'identità del repository in `meta`, la coerenza di `snapshot_id` (ricalcolato) e di `file_count` alla lettura.

### Transazioni e concorrenza

- Scritture con `BEGIN IMMEDIATE` (D1), letture con `BEGIN`; schema e identità vengono rivalidati dentro ogni transazione; lettura del baseline e confronto con l'id atteso nella stessa transazione; qualsiasi eccezione -> `ROLLBACK` esplicito e baseline invariato. Gli errori `sqlite3`/`OverflowError`/`UnicodeEncodeError` sono tradotti fuori dai blocchi `except` (nessun `__cause__`/`__context__`), con solo la categoria nel messaggio.
- Sequenza di commit (`commit_baseline`/`replace_baseline`, condivisa in `_write_baseline`): (1) verifica identità, `user_version`, `application_id` e schema; (2) lettura del baseline; (3) id atteso diverso -> rollback e `BaselineConflictError`; (4) controllo del fingerprint (solo `commit_baseline`); (5) inserimento di snapshot e file con SQL parametrizzato (o verifica se lo snapshot esiste già); (6) aggiornamento del baseline (UPSERT sulla riga `id = 1`); (7) retention; (8) `COMMIT`. Un guasto in qualsiasi passo annulla l'intera transazione.
- **Retention (S2; implementata):** «gli ultimi 5 snapshot storici» = i 5 snapshot non attivi con `sequence` più alta, oltre al baseline attivo; gli altri vengono cancellati con `DELETE` parametrizzato prima su `snapshot_files` e poi su `snapshots` (senza affidarsi al solo `ON DELETE CASCADE`); il baseline attivo non è mai candidato alla cancellazione. La retention gira solo dentro `commit_baseline`/`replace_baseline`, nella stessa transazione, mai su operazioni di sola lettura né in background.
- Il timeout di lock (`busy_timeout`) produce `StateStoreBusyError` (S7); gli scrittori concorrenti (thread con store distinti e processi distinti, entrambi testati) sono serializzati e il secondo con lo stesso id atteso riceve `BaselineConflictError`. Filesystem di rete non supportati.

### Sicurezza del percorso e dei permessi (S5, S12)

- `db_path`: istanza di `Path`, assoluto; non `:memory:`, non URI, nessun componente `.`/`..` (su Windows nessun `:` nel nome; si usa sempre `sqlite3.connect(str(path), uri=False)`); la directory padre deve esistere ed essere una directory (non viene creata, S5); l'ultimo componente non è un symlink né una junction e, se esiste, è un file regolare con `st_nlink == 1` (hard link rifiutati); directory, dispositivi, FIFO e socket rifiutati. Un eventuale `-journal` esistente deve essere a sua volta un file regolare, non symlink/junction, con `st_nlink == 1`. I controlli girano nel costruttore, all'apertura e dopo la creazione del file.
- Il percorso risolto del database (padre risolto + nome) non deve stare dentro la radice risolta (confronto con `normcase`, anche con padre symlink); `repository_root` deve esistere ed essere una directory.
- Creazione del file: `os.open(..., O_CREAT | O_EXCL | O_NOFOLLOW | O_BINARY, 0o600)` prima della connessione (i flag non disponibili sulla piattaforma sono omessi); i permessi `0o600` hanno effetto su POSIX, su Windows si affida alle ACL ereditate (limite noto, come D1). I file ausiliari (`-journal`) risiedono accanto al database, quindi fuori dalla radice.
- **Rischi residui documentati (non eliminati):** il TOCTOU tra la validazione del percorso e la riapertura per nome da parte di SQLite (SQLite non offre `O_NOFOLLOW`) non è eliminato dai controlli; un `-journal` sostituito con symlink/hard link dopo l'apertura non è rilevato fino al controllo successivo; uno scrittore autorizzato può riscrivere il database in modo coerente (`snapshot_id` non è autenticato); filesystem di rete e comportamenti specifici di piattaforma non garantiti.
- Messaggi di errore: solo codici e conteggi; le eccezioni `sqlite3`/`OSError` originali non vengono concatenate (la causa viene sanitizzata, come in 3E) e non espongono percorsi assoluti né in messaggio, né in `__cause__`/`__context__`, né nel traceback.

### Identità del repository (S10)

- Percorso canonico = `Path.resolve(strict=True)` della radice, poi `os.path.normcase(str(...))`; identità = `v1:` + SHA-256 dell'UTF-8.
- **Windows:** `normcase` rende il confronto insensibile alle maiuscole e uniforma i separatori; lettere di unità, `subst` e percorsi UNC diversi producono identità diverse. **POSIX:** distinzione tra maiuscole e minuscole e nessuna normalizzazione Unicode (NFC/NFD): la stessa radice scritta in forme diverse può dare identità diverse (fail closed). **macOS:** filesystem tipicamente insensibile alle maiuscole ma `normcase` non le uniforma: stesso limite (documentato).
- **Spostamento o ridenominazione della radice:** l'identità cambia e il database esistente viene rifiutato con `RepositoryIdentityMismatchError` (S3); è richiesto un nuovo database. Un symlink alla radice si risolve nel suo bersaglio e dà la stessa identità.
- L'identità non è un segreto: il digest evita di conservare il percorso in chiaro ma un percorso noto è verificabile.

### Test obbligatori (per decisione)

- **S1:** `journal_mode` è `delete` dopo l'apertura; nessun file `-wal`/`-shm`; il file `-journal` non resta dopo un commit.
- **S2:** dopo 8 commit restano il baseline e 5 storici (ordine per `sequence`); il baseline attivo non viene mai cancellato, nemmeno se è il più vecchio; retention disabilitata finché non esistono i test di atomicità; la retention fallita fa rollback dell'intero commit.
- **S3:** database di un altro repository -> `RepositoryIdentityMismatchError` in lettura, commit e `replace_baseline`; il file del database resta byte per byte identico.
- **S4:** `replace_baseline` con id atteso corretto sostituisce anche con fingerprint diverso; con id errato -> `BaselineConflictError` senza modifiche; `commit_baseline` con fingerprint diverso -> `PolicyFingerprintMismatchError` e nessuna sostituzione automatica; identità diversa mai aggirata.
- **S5:** directory padre assente -> errore e nessuna directory creata; nessun file creato dal costruttore.
- **S6:** costruttore con `db_path`/`repository_root`; tipi non `Path` -> `TypeError`; nessun parametro `FileAccessPolicy`; la radice deve esistere.
- **S7:** lock tenuto da un'altra connessione oltre `busy_timeout` -> `StateStoreBusyError` (sottoclasse di `StateStoreError`, `ChangeDetectionError`) senza modifiche; messaggio senza percorsi.
- **S8:** nessuna tabella o colonna per `ChangeSet`; il contenuto del database contiene solo snapshot, fingerprint e metadati.
- **S9:** snapshot con `collected_at` non monotono (più vecchio di quello precedente) accettato; `list_snapshots` ordinato per `sequence`, non per timestamp.
- **S10:** stessa radice -> stessa identità; Windows: maiuscole/minuscole e separatori equivalenti; radice rinominata -> `RepositoryIdentityMismatchError`; symlink alla radice -> stessa identità (test saltato con motivo esplicito se i symlink non sono supportati); l'identità non contiene il percorso in chiaro.
- **S11:** `quick_check` eseguito una sola volta alla prima apertura dell'istanza (verificabile con un contatore o un `spy`) e su `check_integrity()`; database danneggiato -> `CorruptedStateStoreError`; nessun controllo completo prima di ogni operazione.
- **S12:** percorso relativo, `:memory:`, stringa URI `file:...`, percorso dentro la radice (anche tramite padre symlink), ultimo componente symlink, directory o file speciale -> `ConfigurationError`; nessun file creato.
- **Comuni:** persistenza atomica e rollback con fault injection a metà inserimento; compare-and-swap (id errato, `None` con baseline presente, `None` con database vuoto); concorrenza con thread e processi (un solo vincitore, nessun baseline parziale); database non-SQLite, troncato o con righe manomesse -> `CorruptedStateStoreError`; `user_version` ignoto o superiore -> `UnsupportedSchemaError` senza modifiche; round-trip identico (`snapshot_id` e `to_dict()`); nessun contenuto, segreto o percorso assoluto nel file del database (scansione dei byte); messaggi e catene di eccezioni senza percorsi assoluti; SQL parametrizzato (nome file e percorsi con apici e caratteri SQL); regressione F001-F005. Linux e macOS: NOT EXECUTED senza CI, test specifici di piattaforma con motivo di skip esplicito.

### Compatibilità verificata

- Nessuna API F001-F005 viene modificata. Modifiche additive previste: `StateStoreBusyError` in `changes.py` (S7) e il nuovo modulo `state_store.py`.
- `RepositorySnapshot` espone già `snapshot_id`, `policy_fingerprint`, `verification`, `collected_at` e `files`; il costruttore valida ordinamento, unicità dei percorsi e coerenza di `snapshot_id`, quindi la ricostruzione da righe del database è verificata. `SCHEMA_VERSION` (snapshot) resta 1.
- `compare_snapshots` e `collect_change_evidence` restano indipendenti dallo store.

### Scostamenti dalla proposta 4A.1 e stato di implementazione (4E; in attesa di approvazione di Hervé)

Nessuna decisione S1-S12 è stata modificata. I punti seguenti descrivono l'implementazione dove essa estende o differisce dal testo proposto in 4A.1; **non sono marcati APPROVED** e richiedono conferma esplicita:

1. **Connessione per istanza (DIFFERISCE):** la proposta 4A.1 prevedeva «una connessione per operazione»; l'implementazione usa una connessione per istanza, aperta pigramente, legata al thread creatore, con `close()`/context manager (vedi «Contratto pubblico»). Motivo: `quick_check` una sola volta (S11), nessuna riapertura a ogni operazione, confinamento di thread esplicito.
2. **Hard link rifiutati** (`st_nlink > 1`) per database e `-journal` (estensione di S12).
3. **Validazione strutturale dello schema** (non solo i nomi delle tabelle) e ri-validazione di schema e identità in ogni transazione.
4. **Semantica di `close()`** (idempotente, riferimento conservato se la chiusura fallisce, nessun riuso dopo la chiusura) e `ResourceWarning` per store non chiusi.
5. **`APPLICATION_ID = 0x4D444D53`** scelto in 4B (la proposta lo lasciava da definire).

Gerarchia degli errori (da `changes.py`): `ChangeDetectionError` -> `StateStoreError` -> {`CorruptedStateStoreError`, `UnsupportedSchemaError`, `StateStoreBusyError`}; `BaselineConflictError`, `PolicyFingerprintMismatchError`, `RepositoryIdentityMismatchError`, `IncompleteSnapshotError` sono sottoclassi dirette di `ChangeDetectionError`; `ConfigurationError` (`policy.py`) è esterna alla gerarchia.

Stato dei test: `test_state_store.py` copre inizializzazione, persistenza atomica e rollback con fault injection, CAS, retention, `replace_baseline`, `list_snapshots`, corruzione dello schema, identità, policy, confinamento di thread, pulizia delle risorse, assenza di percorsi nei messaggi, concorrenza con thread e con due processi reali. Validato solo su Windows; Linux/macOS: NOT EXECUTED (il workflow `ci.yml` ha la matrice ubuntu/windows/macos ma è attivo solo su `pull_request`/`push` verso `main` e `workflow_dispatch`, quindi nessun risultato CI sul branch F005).

### Ambiguità e blocchi residui per la 4B (storico, pre-implementazione)

- Nessun blocco tecnico noto. Da confermare prima della 4B: i contratti pubblici e lo schema qui definiti (PROPOSED); l'interpretazione di S2 («5 storici» oltre al baseline attivo); il valore di `application_id`; il valore predefinito di `busy_timeout` (5 s); `ConfigurationError` per gli errori di percorso (S12/A7); il significato di «apertura iniziale» per S11 (prima operazione dell'istanza); l'ordine delle fasi con la retention dopo la persistenza atomica.
- A4 (hash di file non UTF-8) resta da confermare, indipendente dallo store.
- Rischi: TOCTOU sul percorso del database tra la validazione e l'apertura; permessi non applicabili su Windows; lock e atomicità su filesystem di rete non garantiti; identità sensibile alla forma della radice; Linux/macOS non verificati.
- Fasi proposte: 4B errore additivo, validazione di `db_path`/radice, identità, schema e apertura con `quick_check`; 4C salvataggio e lettura atomici con rollback; 4D compare-and-swap, concorrenza e `StateStoreBusyError`; 4E retention (S2), migrazioni, corruzione e `replace_baseline`; 4F integrazione (collect -> evidence -> compare -> commit) e documentazione.

## 5-octies. Orchestrator Decisions O1-O5 (Fase 5A.1, 2026-12-09)

**Stato:** le decisioni O1-O5 sono APPROVED da Hervé (5A.1). Il contratto esatto di `RepositoryChangeOrchestrator`, il comportamento dei metodi e i test sono **PROPOSED** fino ad approvazione esplicita (fase 5B). Documentazione soltanto: `change_orchestrator.py` **non esiste** (NOT IMPLEMENTED). Baseline verificata sui sorgenti: branch `feature/F005-repository-change-detection`, HEAD `4c980ba`, working tree pulito all'inizio della fase.

### Decisioni approvate

| ID | Stato | Decisione |
|---|---|---|
| O1 | APPROVED | La radice della policy (`policy.config.root`) e la radice dello store devono identificare lo stesso repository; il mismatch è rifiutato prima di qualsiasi scansione o mutazione. |
| O2 | APPROVED | Repository invariato (`snapshot_id` uguale al baseline): `ChangeSet` senza modifiche; si usa comunque `commit_baseline()` con CAS; il record esistente è riusato, nessun duplicato; successo solo dopo il CAS. |
| O3 | APPROVED | Il chiamante possiede lo store; l'orchestratore non lo chiude; confinamento di thread SQLite preservato. |
| O4 | APPROVED | Mai sostituzione automatica dopo `PolicyFingerprintMismatchError`; operazione esplicita `establish_baseline()` con `replace_baseline()` e CAS; l'autorizzazione umana è al confine applicativo. |
| O5 | APPROVED | Nessuna seconda scansione completa in V1; si usano i controlli di stabilità esistenti; l'instabilità rilevata -> `IncompleteSnapshotError`; il baseline non avanza mai dopo un fallimento. |

### Verifica contro le API esistenti (VERIFIED sui sorgenti)

- **O1:** `compute_repository_identity(root)` (state_store.py) e `RepositoryStateStore.repository_identity` esistono; la policy espone `policy.config.root` (assoluta, directory esistente, `PolicyConfig`). Il confronto `compute_repository_identity(policy.config.root) == store.repository_identity` è fattibile e non richiede accessi al database.
- **O2:** `commit_baseline(snapshot, *, expected_baseline_id)` con lo stesso `snapshot_id` è idempotente: nessun duplicato, record esistente verificato e non riscritto (test `test_recommitting_same_snapshot_is_idempotent`); `snapshot_id` è indipendente da `collected_at`.
- **O3:** `close()` è esplicito; lo store usa `check_same_thread=True`. Compatibile.
- **O4:** `replace_baseline` esiste con CAS; `load_baseline(policy_fingerprint=...)` solleva `PolicyFingerprintMismatchError`; `load_baseline()` senza argomento legge il baseline senza controllo di policy.
- **O5:** `collect_snapshot` ritenta il singolo file fino a `MAX_HASH_ATTEMPTS` e poi solleva `IncompleteSnapshotError` («file instabile»); `collect_change_evidence` verifica l'assenza con `lstat` e fallisce chiuso.

### Contratto `RepositoryChangeOrchestrator` (PROPOSED; modulo `monthasdevmind.knowledge.change_orchestrator`)

```python
class RepositoryChangeOrchestrator:
    def __init__(
        self,
        policy: FileAccessPolicy,
        store: RepositoryStateStore,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None: ...
    def detect_changes(self) -> ChangeSet: ...
    def establish_baseline(self, *, expected_baseline_id: str | None) -> ChangeSet: ...
```

- **Costruttore:** `policy` non `FileAccessPolicy` o `store` non `RepositoryStateStore` -> `TypeError`; non apre il database, non scansiona, non scrive. Dipendenze iniettate; nessuna nuova dipendenza runtime. `clock` (opzionale) è inoltrato a `collect_snapshot` per i test. L'orchestratore non chiude mai lo store (O3) e non lo condivide tra thread.
- **Controllo O1 (all'inizio di ogni operazione, prima di scansione o mutazione):** `compute_repository_identity(policy.config.root) != store.repository_identity` -> `RepositoryIdentityMismatchError`; store chiuso -> `StateStoreError`.

**`detect_changes() -> ChangeSet`** (nessuna scrittura sul filesystem salvo le transazioni dello store):
1. Controllo O1.
2. `fingerprint = policy_fingerprint(policy)`; `baseline = store.load_baseline(policy_fingerprint=fingerprint)` -> `PolicyFingerprintMismatchError` prima di qualsiasi scansione (nessuna sostituzione, nessuna interpretazione come cancellazioni).
3. `current = collect_snapshot(policy, clock=...)` (`VERIFY_ALL`); `IncompleteSnapshotError` se incompleto o instabile (O5).
4. Se `baseline is None`: `changes = compare_snapshots(None, current)` (bootstrap, Q1). Altrimenti `evidence = collect_change_evidence(baseline, current, policy)` e `changes = compare_snapshots(baseline, current, exclusions=evidence.exclusions, verified_absent=evidence.verified_absent)`.
5. `store.commit_baseline(current, expected_baseline_id=baseline.snapshot_id if baseline else None)` — sempre, anche se `current.snapshot_id == baseline.snapshot_id` (O2).
6. Restituisce `changes` solo dopo il commit riuscito.

**`establish_baseline(*, expected_baseline_id) -> ChangeSet`** (operazione esplicita, mai invocata da `detect_changes`):
1. Controllo O1.
2. `baseline = store.load_baseline()` (senza controllo di policy); se `baseline` è `None` e `expected_baseline_id` non è `None`, o l'id differisce -> `BaselineConflictError` (anche letto fuori transazione: il CAS autoritativo è quello di `replace_baseline`).
3. `current = collect_snapshot(policy, clock=...)`; `IncompleteSnapshotError` se incompleto.
4. `store.replace_baseline(current, expected_baseline_id=expected_baseline_id)`.
5. Restituisce `compare_snapshots(None, current)` (esito di bootstrap: `previous_snapshot_id=None`, collezioni vuote), solo dopo il commit riuscito. Nessun confronto con il baseline precedente, perché policy diverse non sono confrontabili (A9).
- L'autorizzazione umana è responsabilità del livello applicativo (CLI o servizio che invoca il metodo): l'orchestratore richiede `expected_baseline_id` esplicito per rendere la chiamata intenzionale e non aggira mai l'identità (O1/S3), ma **non** può verificare l'approvazione umana.

**Confini transazionali e atomicità:** scansione e confronto non modificano nulla; l'unica mutazione è la singola transazione `BEGIN IMMEDIATE` di `commit_baseline`/`replace_baseline` (persistenza, aggiornamento del baseline, retention). Un fallimento in qualsiasi passo lascia il baseline invariato e non restituisce risultati parziali.

### Matrice degli errori (PROPOSED)

| Condizione | Eccezione | Retry | Baseline | Risultati parziali |
|---|---|---|---|---|
| Policy/radice non valida | `ConfigurationError`, `TypeError` | no (correggere) | invariato | no |
| Identità diversa (O1) | `RepositoryIdentityMismatchError` | no | invariato | no |
| Policy diversa | `PolicyFingerprintMismatchError` | no: richiede `establish_baseline` | invariato | no |
| Scansione incompleta o file instabile (O5) | `IncompleteSnapshotError` | sì | invariato | no |
| Assenza o esclusione non verificabile | `IncompleteSnapshotError` | sì | invariato | no |
| Database corrotto | `CorruptedStateStoreError` | no | invariato (nessuna riparazione) | no |
| Schema non supportato | `UnsupportedSchemaError` | no | invariato | no |
| Database occupato | `StateStoreBusyError` | sì (deciso dal chiamante) | invariato | no |
| Baseline cambiato (CAS) | `BaselineConflictError` | no automatico: il chiamante rilegge e ripete l'intero ciclo | invariato dal perdente | no |

### Test di integrazione obbligatori (PROPOSED, fase 5C)

Con `tmp_path`, clock fittizio, nessuna rete; database fuori dalla radice:
bootstrap; nessuna modifica (stesso `snapshot_id`, un solo record in `snapshots`, `has_changes` falso, CAS eseguito); file aggiunto, modificato, cancellato; file escluso di recente (`newly_excluded`, non `deleted`); `touch` senza cambio di contenuto; policy mismatch (nessuna scansione, baseline invariato); `establish_baseline` dopo cambio di policy (con id corretto e con id obsoleto -> `BaselineConflictError`); identità diversa (nessuna scansione); scansione incompleta e file instabile (baseline invariato); prove non verificabili; rollback SQLite con fault injection (nessun `ChangeSet` restituito); conflitto CAS; due orchestratori concorrenti con store distinti (thread e processi): un solo vincitore; esecuzione ripetuta senza modifiche; lo store non viene chiuso dall'orchestratore; nessun percorso assoluto nei messaggi; Windows/Linux/macOS con skip espliciti (Linux/macOS NOT EXECUTED senza CI).

### Problemi di compatibilità non risolti (REQUIRES HUMAN APPROVAL; esito: chiariti da R1-R6 in §5-nonies)

1. **«ChangeSet vuoto» (O2):** `compare_snapshots` restituisce `unchanged` popolato; «vuoto» va inteso come `has_changes == False` con `added`, `modified`, `deleted` e `newly_excluded` vuoti (non come tutte le collezioni vuote, riservato al bootstrap). Da confermare.
2. **Solo `mtime_ns` cambiato:** `snapshot_id` include `mtime_ns`, quindi un `touch` produce un nuovo `snapshot_id` pur con `has_changes == False`; O2 («stesso id») non copre il caso e verrà creato un nuovo record di snapshot. Da confermare che sia accettabile (comportamento coerente con la semantica di `snapshot_id`).
3. **`collected_at` del record riusato:** in O2 il record esistente non viene aggiornato, quindi `collected_at` del baseline resta quello della prima raccolta; `baseline.updated_at` è aggiornato.
4. **Autorizzazione umana (O4):** non verificabile dall'orchestratore; nessun parametro di tipo `authorized` proposto (offrirebbe una falsa sicurezza). Da confermare.
5. **Esito di `establish_baseline`:** `ChangeSet` di bootstrap con `previous_snapshot_id=None`; il legame con il baseline sostituito non è rappresentato. Alternativa (nuovo tipo) rinviata.
6. **Lettura fuori transazione:** `load_baseline` e `commit_baseline` sono transazioni distinte; la correttezza è garantita dal CAS, non da un lock tra le due.
7. **Rischi residui (O5):** nessuna seconda scansione: modifiche concorrenti tra file diversi dopo la loro lettura, o tra scansione e verifica dell'assenza, non sono rilevate (TOCTOU documentato); in più valgono i rischi residui di §5-septies.

## 5-nonies. Orchestrator Contract Finalization R1-R6 (Fase 5A.2, 2026-12-09)

**Stato:** le chiarificazioni R1-R6 sono APPROVED da Hervé (5A.2) e, insieme a O1-O5 (§5-octies), definiscono il contratto di `RepositoryChangeOrchestrator`. Il contratto qui sotto è il **contratto finalizzato**; resta NOT IMPLEMENTED (`change_orchestrator.py` non esiste) fino alla 5B. Il solo punto non esplicitamente approvato è il tipo di ritorno di `establish_baseline` (REQUIRES HUMAN APPROVAL). In caso di divergenza con §5-octies, prevale questa sezione. Verificata sui sorgenti: branch `feature/F005-repository-change-detection`, HEAD `4c980ba`.

### Chiarificazioni approvate

| ID | Stato | Chiarificazione |
|---|---|---|
| R1 | APPROVED | Un `ChangeSet` può contenere file `unchanged` con `has_changes == False`. «Nessuna modifica» non significa «tutte le collezioni vuote», eccetto per il bootstrap iniziale. |
| R2 | APPROVED | Le modifiche di contenuto sono decise dallo SHA-256; un cambio di solo `mtime_ns` non produce `MODIFIED`. |
| R3 | APPROVED | Se un `snapshot_id` esistente viene riusato, si conserva il `collected_at` originale memorizzato per quello snapshot. |
| R4 | APPROVED | `establish_baseline()` non è mai invocata automaticamente; l'autorizzazione umana è richiesta al confine applicativo; l'approvazione F036 non viene simulata né aggirata. |
| R5 | APPROVED | I conflitti CAS sollevano `BaselineConflictError`; nessun retry automatico. |
| R6 | APPROVED | Nessuna seconda scansione completa in F005 V1; l'instabilità rilevata solleva `IncompleteSnapshotError`; il baseline non avanza mai dopo una scansione incompleta. |

### Verifica di compatibilità con le API pubbliche (VERIFIED sui sorgenti)

- **R1:** `compare_snapshots` popola `unchanged` per i file con stesso hash; `ChangeSet.has_changes` considera solo `added`, `modified`, `deleted` (`newly_excluded` non conta come modifica). Compatibile.
- **R2:** `compare_snapshots` confronta `content_hash` (`before.content_hash != item.content_hash`); `mtime_ns` non partecipa al confronto. Compatibile. Nota: `mtime_ns` partecipa però a `snapshot_id` (vedi contraddizione A).
- **R3:** `_verify_stored_snapshot` verifica fingerprint, modalità, versione e file e non riscrive né `collected_at` né le righe; `commit_baseline`/`replace_baseline` aggiornano solo `baseline.updated_at`. Compatibile. `snapshot_id` è indipendente da `collected_at`.
- **R4:** `replace_baseline` è chiamabile solo esplicitamente; `detect_changes` non la invoca. F036 (`E07-autonomous-development/F036-human-approval-workflow.md`) è «Da implementare» (README delle specifiche): non esiste alcun meccanismo di approvazione con cui F005 possa integrarsi; F005 non lo simula.
- **R5:** `commit_baseline`/`replace_baseline` sollevano `BaselineConflictError` con rollback; l'orchestratore non intercetta né ritenta.
- **R6:** `collect_snapshot` solleva `IncompleteSnapshotError` per file instabili o scansione non riuscita; `collect_change_evidence` fallisce chiuso con la stessa eccezione; entrambe precedono il commit.

### Contratto finale (PROPOSED fino all'implementazione; modulo `monthasdevmind.knowledge.change_orchestrator`)

```python
class RepositoryChangeOrchestrator:
    def __init__(
        self,
        policy: FileAccessPolicy,
        store: RepositoryStateStore,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None: ...
    def detect_changes(self) -> ChangeSet: ...
    def establish_baseline(self, *, expected_baseline_id: str | None) -> ChangeSet: ...
```

**Costruttore**
- *Precondizioni:* `policy` è un `FileAccessPolicy`, `store` un `RepositoryStateStore`, `clock` `None` o callable senza argomenti che restituisce un `datetime` con fuso orario; altrimenti `TypeError`.
- *Postcondizioni:* nessuna scansione, nessun accesso al database, nessuna scrittura; nessuno stato mutabile oltre ai riferimenti. Se `clock is None` non viene passato a `collect_snapshot` (vale il suo default UTC).
- *Ciclo di vita dello store (O3):* lo store appartiene al chiamante; l'orchestratore non chiama mai `close()`, non lo riapre e non lo condivide tra thread: va usato dal thread che ha creato lo store. Store chiuso -> `StateStoreError` alla prima operazione.

**Controllo di identità (O1), primo passo di entrambi i metodi:** `compute_repository_identity(policy.config.root)` deve coincidere con `store.repository_identity`, altrimenti `RepositoryIdentityMismatchError`; avviene prima di qualsiasi scansione o mutazione.

**`detect_changes() -> ChangeSet`**
- *Precondizioni:* identità coerente; policy valida (radice assoluta); store utilizzabile.
- *Sequenza:* (1) controllo O1; (2) `load_baseline(policy_fingerprint=policy_fingerprint(policy))` — il mismatch solleva `PolicyFingerprintMismatchError` **prima della scansione**; (3) `collect_snapshot(policy[, clock=clock])` in `VERIFY_ALL`; (4) con baseline: `collect_change_evidence` + `compare_snapshots(baseline, current, exclusions=..., verified_absent=...)`; senza baseline: `compare_snapshots(None, current)` (bootstrap); (5) `commit_baseline(current, expected_baseline_id=baseline.snapshot_id if baseline else None)` sempre, anche con `current.snapshot_id == baseline.snapshot_id`; (6) restituisce il `ChangeSet`.
- *Postcondizioni:* il `ChangeSet` è restituito **solo** se il commit CAS è riuscito; in tal caso il baseline attivo è `current.snapshot_id` e `ChangeSet.snapshot_id` coincide con esso. In caso di eccezione il baseline è invariato e nessun risultato parziale è restituito.
- *Idempotenza:* due esecuzioni consecutive senza modifiche producono lo stesso `snapshot_id`, un solo record in `snapshots` (R3: `collected_at` originale conservato), `has_changes == False` e `unchanged` popolato (R1); un cambio del solo `mtime_ns` non genera `MODIFIED` (R2).
- *Transazioni:* scansione, prove e confronto sono privi di effetti; l'unica mutazione è la transazione `BEGIN IMMEDIATE` di `commit_baseline` (persistenza, baseline, retention). `load_baseline` e `commit_baseline` sono transazioni distinte: la correttezza è garantita dal CAS (R5), non da un lock tra le due.

**`establish_baseline(*, expected_baseline_id: str | None) -> ChangeSet`**
- *Precondizioni:* chiamata esplicita dal confine applicativo dopo autorizzazione umana (R4); non è mai invocata da `detect_changes` né da altro codice F005; `expected_baseline_id` è obbligatorio e keyword-only (`None` = nessun baseline atteso).
- *Sequenza:* (1) controllo O1; (2) `collect_snapshot` (`IncompleteSnapshotError` se incompleto, R6); (3) `replace_baseline(current, expected_baseline_id=expected_baseline_id)` — CAS autoritativo nella transazione `BEGIN IMMEDIATE`; id obsoleto -> `BaselineConflictError` (R5); un fingerprint di policy diverso è ammesso; (4) restituisce `compare_snapshots(None, current)`.
- *Postcondizioni:* baseline = `current.snapshot_id` solo a commit riuscito; altrimenti invariato. Il `ChangeSet` restituito è di tipo bootstrap (`previous_snapshot_id=None`, collezioni vuote) perché snapshot con policy diverse non sono confrontabili; non descrive differenze rispetto al baseline sostituito. **REQUIRES HUMAN APPROVAL:** tipo di ritorno `ChangeSet` (bootstrap) contro un tipo dedicato.
- *Idempotenza:* ripetere la chiamata con lo stesso `expected_baseline_id` dopo un successo dà `BaselineConflictError` (il baseline è già avanzato); se lo snapshot coincide col baseline attivo, `expected_baseline_id` uguale a quell'id lo riusa senza duplicati.
- *Non* verifica né simula l'approvazione F036 (R4); l'identità del repository non è mai aggirata (S3/O1).

### Gestione degli errori (finale)

Vale la matrice di §5-octies, con queste precisazioni: ogni fallimento lascia il baseline invariato e non restituisce risultati parziali; nessun retry automatico di alcun tipo (R5) e nessuna rete; `IncompleteSnapshotError` e `StateStoreBusyError` sono ritentabili dal chiamante con un nuovo ciclo completo; `BaselineConflictError`, `PolicyFingerprintMismatchError`, `RepositoryIdentityMismatchError`, `CorruptedStateStoreError` e `UnsupportedSchemaError` non sono ritentabili senza un intervento; le eccezioni dei componenti sono propagate senza mascheramento e senza percorsi assoluti nei messaggi.

### Test di integrazione obbligatori (fase 5C)

Quelli di §5-octies, con questi vincoli aggiuntivi verificabili:
- R1: nessuna modifica -> `has_changes` falso, `unchanged` non vuoto, bootstrap con tutte le collezioni vuote.
- R2: `touch` (solo `mtime_ns`) -> nessun `MODIFIED`; contenuto diverso a parità di dimensione -> `MODIFIED`.
- R3: secondo `detect_changes` senza modifiche -> `collected_at` del baseline uguale al primo (clock fittizio che avanza), un solo record in `snapshots`.
- R4: `detect_changes` con policy diversa non chiama mai `replace_baseline` (spy); `establish_baseline` non è invocato da nessun altro percorso.
- R5: due orchestratori con store distinti (thread e processi): un solo vincitore, l'altro `BaselineConflictError`, nessun retry (contatore dei tentativi uguale a 1).
- R6: file instabile o scansione incompleta -> `IncompleteSnapshotError`, baseline e database byte per byte invariati; nessuna seconda scansione (contatore di `collect_snapshot` uguale a 1).
- O3: lo store non è chiuso dall'orchestratore (`store.closed` falso dopo l'uso) e resta utilizzabile.
- O1: mismatch -> nessuna scansione (spy su `collect_snapshot`) e nessuna creazione del database.

### Contraddizioni e punti ancora aperti

- **A. R3 e solo `mtime_ns` (non è una contraddizione bloccante):** `snapshot_id` include `mtime_ns`; un `touch` produce quindi un `snapshot_id` nuovo e un nuovo record con il proprio `collected_at`. R3 si applica solo al riuso di un `snapshot_id` identico; R2 vale per il `ChangeSet` (nessun `MODIFIED`). Il baseline attivo cambia comunque id. Da confermare in 5B come comportamento voluto.
- **B. Tipo di ritorno di `establish_baseline`:** vedi sopra (REQUIRES HUMAN APPROVAL).
- **C. F036 non esiste ancora:** R4 non è applicabile tecnicamente in F005; il rispetto è una responsabilità del livello applicativo futuro. Nessuna verifica automatica possibile in 5B/5C oltre ai test «non invocato automaticamente».
- **D. `unchanged` nel bootstrap:** il bootstrap restituisce collezioni vuote anche se il repository contiene file; i consumatori non devono dedurre «nessun file» (limite già approvato in Q1).
- **E. Rischi residui (R6):** modifiche concorrenti tra file diversi o tra scansione e verifica dell'assenza non sono rilevate (TOCTOU); rischi di §5-septies invariati; Linux/macOS NOT EXECUTED.
- Nessuna contraddizione con S1-S12, O1-O5 o con le API F001-F005 esistenti.

## 5-decies. Final Status, Unicode Paths, Residual Risks and CI Readiness (Fase 5D.1 e 5E, 2026-12-09)

**Stato:** documentazione di chiusura. Etichette: **IMPLEMENTED** (presente nei sorgenti), **VERIFIED** (provato da test eseguiti su Windows), **NOT VERIFIED** (non provato), **DEFERRED** (rinviato). Verificato su HEAD `9b93959`, branch `feature/F005-repository-change-detection`. Nessuna decisione approvata è stata modificata; non si marca nulla come approvato senza approvazione esplicita di Hervé.

### Inventario delle API pubbliche (VERIFIED sui sorgenti)

| Modulo (`monthasdevmind.knowledge`) | API pubbliche | Stato |
|---|---|---|
| `changes` | `VerificationMode`, `normalize_relative_path`, `FileFingerprint`, `ExcludedFile`, `ChangeSet`; gerarchia `ChangeDetectionError` -> `IncompleteSnapshotError`, `PolicyFingerprintMismatchError`, `BaselineConflictError`, `RepositoryIdentityMismatchError`, `StateStoreError` -> `CorruptedStateStoreError`, `UnsupportedSchemaError`, `StateStoreBusyError` | IMPLEMENTED, VERIFIED |
| `protected_io` | `open_protected_binary`, `ProtectedBinaryFile` (`info`, `read`, `iter_chunks`, `is_unchanged`), `OpenedFileInfo` | IMPLEMENTED, VERIFIED (Windows) |
| `hashing` | `fingerprint_file` (SHA-256 in streaming, sola lettura, `OSError` grezzo ai chiamanti diretti) | IMPLEMENTED, VERIFIED |
| `policy_fingerprint` | `policy_fingerprint` | IMPLEMENTED, VERIFIED |
| `snapshot` | `RepositorySnapshot`, `collect_snapshot` | IMPLEMENTED, VERIFIED |
| `comparison` | `compare_snapshots` (pura; `exclusions`, `verified_absent`) | IMPLEMENTED, VERIFIED |
| `evidence` | `ChangeEvidence`, `collect_change_evidence` | IMPLEMENTED, VERIFIED |
| `state_store` | `RepositoryStateStore` (`repository_identity`, `closed`, `close`, `check_integrity`, `load_baseline`, `commit_baseline`, `replace_baseline`, `list_snapshots`), `SnapshotRecord`, `compute_repository_identity`, `RETAINED_HISTORICAL_SNAPSHOTS` | IMPLEMENTED, VERIFIED |
| `change_orchestrator` | `RepositoryChangeOrchestrator(policy, store, *, clock=None).detect_changes() -> ChangeSet` | IMPLEMENTED, VERIFIED |
| (nessuno) | `establish_baseline()` | **DEFERRED**: non esiste nei sorgenti; tipo di ritorno e approvazione F036 (R4) non decisi |

### Sintesi dell'implementazione (VERIFIED)

- **Raccolta dello snapshot:** `collect_snapshot` usa `RepositoryScanner` + `FileAccessPolicy` (F004), nessun aggiramento, nessun `ContentReader`; ID deterministico indipendente da `collected_at` (include `mtime_ns`); scansioni incomplete o file instabili dopo il retry limitato -> `IncompleteSnapshotError`.
- **Hashing:** SHA-256 in streaming su `ProtectedBinaryFile`; il contenuto non viene persistito.
- **Fingerprint della policy:** `policy_fingerprint` confrontato tra snapshot e policy; mismatch -> `PolicyFingerprintMismatchError`, nessuna migrazione automatica.
- **Assenza verificata:** `collect_change_evidence` usa `lstat` senza seguire link e `FileAccessPolicy`; `DELETED` solo con assenza provata, `NEWLY_EXCLUDED` solo con motivo valido; prove mancanti, contraddittorie o errori di filesystem -> `IncompleteSnapshotError` (mai `DELETED`).
- **Confronto:** SHA-256 è il segnale autorevole; un cambio di sola `mtime_ns` non produce `MODIFIED`; ordinamento deterministico; bootstrap senza eventi.
- **Persistenza SQLite:** schema versione 1, `BEGIN IMMEDIATE`, snapshot e baseline atomici, rollback su qualunque eccezione, CAS nella stessa transazione, retention = baseline attivo + 5 storici senza cancellare il baseline attivo, `replace_baseline` solo esplicito, database fuori dal repository (symlink, junction, hard link e journal non regolare rifiutati), `0o600` su POSIX.
- **Orchestratore:** identità -> fingerprint -> baseline -> snapshot -> prove -> confronto -> `commit_baseline` con `expected_baseline_id`; `ChangeSet` restituito solo dopo il commit; nessun retry automatico, nessun `replace_baseline`, store non chiuso.
- **Errori e sicurezza:** nessun percorso assoluto nei messaggi, nelle catene (`__cause__`/`__context__`) o nei traceback formattati (5C-1, §5); concatenazione solo tra eccezioni di dominio sanitizzate.

### Percorsi Unicode non canonici (correzione M1, commit `9b93959`)

- Percorso relativo **strutturalmente non valido** (non normalizzato da `normalize_relative_path`) -> `ValueError`.
- Percorso **non NFC** nello snapshot precedente che impedisce una raccolta affidabile delle prove -> `IncompleteSnapshotError` con messaggio senza percorsi (prima: `ValueError`, che bloccava il rilevamento con un'eccezione fuori contratto).
- Nessuna normalizzazione Unicode silenziosa: i nomi NFD sono conservati nello snapshot così come restituiti dal filesystem.
- Nessun falso `DELETED`; il baseline resta invariato dopo il fallimento (fail-closed).
- Collisioni NFC/NFD (con `case_sensitive=False`) rifiutate con `IncompleteSnapshotError` (Q5).
- **Limite V1:** il supporto completo ai nomi NFD **non è garantito**: un file NFD presente nel baseline e poi rimosso o escluso rende `detect_changes` fallito finché persiste la condizione. Il comportamento su filesystem che normalizzano i nomi (APFS/HFS+) è **NOT VERIFIED**; i relativi test si auto-saltano dove il nome non resta NFD.

### Rischi residui (nessuna protezione completa dichiarata)

| Rischio | Stato |
|---|---|
| TOCTOU del filesystem (nessuna seconda scansione tra raccolta, prove e commit) | Residuo; mitigato solo da `is_unchanged` durante l'hashing |
| Hard link: protetto solo per il database; i file del repository non sono verificati per hard link | Residuo |
| Windows reparse points (junction coperte, altri tipi NOT VERIFIED) | Residuo |
| Race sul percorso del database e del journal SQLite (controlli prima dell'apertura) | Residuo |
| Manomissione del database da parte di scrittori autorizzati | Non mitigata (`quick_check` rileva solo corruzione strutturale) |
| Differenze di normalizzazione Unicode tra filesystem | Residuo (vedi sopra) |
| Distinzione maiuscole/minuscole del filesystem | Residuo; collisioni rilevate solo con `case_sensitive=False` |
| File system di rete (locking SQLite e atomicità non garantiti) | NOT VERIFIED, sconsigliati |
| ACL di Windows (`0o600` non applicabile; permessi ereditati) | Residuo |

### Copertura dei test (Windows: 691 passed, 7 skipped)

- Test F005: `test_changes`, `test_hashing`, `test_protected_io`, `test_policy_fingerprint`, `test_snapshot`, `test_comparison`, `test_evidence`, `test_state_store` (inclusi thread e processi), `test_change_orchestrator` (thread), `test_change_detection_e2e`.
- Skip (tutti con motivo esplicito, nessun test rimosso o indebolito): eliminazione/sostituzione di file aperto non permessa (Windows), named pipe solo POSIX, solo Linux (`/proc/self/fd`), solo macOS, filesystem case-sensitive (solo Linux), permessi POSIX non applicabili a Windows; skip condizionali per symlink, hard link, junction e nomi Unicode.
- Test specifici di piattaforma: junction (Windows), `0o600` (POSIX), `/proc/self/fd` (Linux), macOS-only, case-sensitive (Linux).
- **Lacune note (NOT VERIFIED, non aggiunte):** orchestratore con due processi; radice cambiata durante la verifica finale; policy cambiata durante la raccolta; comportamento NFD su macOS; asserzioni deboli in `test_broken_symlink_does_not_break_or_leak` e `test_invalid_snapshot_is_rejected_by_store`.

### Prontezza CI (`.github/workflows/ci.yml`, non modificato)

- **VERIFIED sul file:** matrice `ubuntu-latest`, `windows-latest`, `macos-latest` (`fail-fast: false`); Python 3.13; uv 0.13.13; `uv sync --locked`; verifica di indipendenza da Sertor; `uv run pytest -q`; `ruff check src`; `ruff format --check src`.
- **Trigger:** solo `pull_request` e `push` su `main` e `workflow_dispatch`: un push sul branch di feature non avvia la CI. Per ottenere i risultati serve una PR verso `main` oppure un avvio manuale.
- **Linux e macOS: NOT EXECUTED.** Nessuna compatibilità dichiarata finché la CI non gira su questo branch (CC5). Rischi attesi: nomi NFD su macOS, filesystem case-insensitive, skip dei symlink.

### Aperti

`establish_baseline()` (DEFERRED), F036 assente (R4 non applicabile tecnicamente), specifiche F001-F004 che citano ancora la concatenazione di eccezioni, Definition of Done e criteri di accettazione non spuntati (richiedono CI multipiattaforma e approvazione umana).

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [ ] Bootstrap senza falsi positivi.
- [ ] Aggiunta, modifica, eliminazione e rinomina come delete+add.
- [ ] File invariato con mtime alterato ma stesso hash.
- [ ] Transazione rollback su errore.
- [ ] Percorsi Unicode e ordinamento.
- [ ] Database corrotto e schema non supportato.
- [ ] Test di regressione delle feature dipendenti direttamente interessate.
- [ ] Test con filesystem/clock/processi/provider sostituiti da fixture o fake: nessun accesso esterno non deterministico.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] L’output di esempio contiene liste corrette e deterministiche.
- [ ] La baseline non avanza in caso di fallimento.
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

## 9. Prompt operativo per GitHub Copilot Agent

```text
Implementa la feature F005 — Repository Change Detection di MonthasDevMind.

CONTESTO
- Epic: E01 — Repository Intelligence
- Modulo primario: monthasdevmind.knowledge.changes
- Dipendenze funzionali: F001, F002, F004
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
1. Chiave logica: percorso relativo POSIX normalizzato.
2. Persistenza atomica in transazione; snapshot incompleto non diventa baseline.
3. SHA-256 è la prova autorevole di modifica; `verify_all` è predefinito; l'ottimizzazione su dimensione/mtime è opzionale e dichiara le garanzie ridotte.
4. Rilevare eliminazioni confrontando l’insieme delle chiavi.
5. Aggiornare la baseline solo dopo completamento riuscito.
6. Esporre schema versionato e migrazione iniziale.
7. Non mantenere contenuto dei file nel database.

TEST MINIMI
- Bootstrap senza falsi positivi.
- Aggiunta, modifica, eliminazione e rinomina come delete+add.
- File invariato con mtime alterato ma stesso hash.
- Transazione rollback su errore.
- Percorsi Unicode e ordinamento.
- Database corrotto e schema non supportato.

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
| 2026-12-09 | 1.1 | Decisioni D1-D6 approvate | Aggiunta §5-bis con le decisioni approvate e i conflitti C1-C6 da risolvere; nessun requisito preesistente modificato. |
| 2026-12-09 | 1.2 | Risoluzioni C1-C6 e persistenza approvate | Aggiunta §5-ter; allineati §2, §3, §8 e §9 (C5, C6). Contratto API C4 solo proposto, in attesa di approvazione. |
| 2026-12-09 | 1.3 | Contratto C4 approvato con condizioni | C4 APPROVED WITH CONDITIONS (CC1-CC5), contratto `ProtectedBinaryFile`, criteri di accettazione AC1-AC9. Nessun codice. |
| 2026-12-09 | 1.4 | Decisioni snapshot A1, A2, A3, A9 approvate | Aggiunta §5-quater: A1/A2/A3/A9 APPROVED, contratto `RepositorySnapshot` definito (non implementato), test richiesti e questioni aperte Q1-Q10. Nessun codice. |
| 2026-12-09 | 1.5 | Proposte snapshot Q2-Q5, Q7-Q9, Q11 | Aggiunta §5-quinquies: decisioni proposte, contratto `RepositorySnapshot`/`collect_snapshot`, nuova questione Q11 (root relativa in `fingerprint_file`). Nessun codice. |
| 2026-12-09 | 1.6 | Decisioni Q2-Q5, Q7-Q9, Q11 approvate | §5-quinquies e tabella Q1-Q10: Q2, Q3, Q4, Q5, Q7, Q8, Q9, Q11 APPROVED da Hervé; Q11 senza modifica di `hashing.py`; test obbligatori per decisione e contraddizioni residue. Nessun codice. |
| 2026-12-09 | 1.7 | Q1 e Q6 formalizzate (3D.0) | Aggiunta §5-sexies: Q1 (bootstrap) e Q6 (`ChangeSet.verification_mode`) APPROVED; contratto proposto di `compare_snapshots`; nuove questioni Q12 (verifica cancellazioni, C2) e Q13 (`not_eligible`) PROPOSED. Nessun codice. |
| 2026-12-09 | 1.8 | Q12 e Q13 approvate (3D.1) | §5-sexies: Q12 (`exclusions`, funzione pura, `DELETED` solo con assenza verificata, fail closed), Q13 (nessun `not_eligible`) e spostamento di `VerificationMode` in `changes.py` APPROVED; contratti delle prove di esclusione e assenza; Q14 PROPOSED. Nessun codice. |
| 2026-12-09 | 1.9 | Contratto Q14 (3D.2) | §5-sexies: contratto esatto di `verified_absent`, produttore (3E), validazione, errori, test; modello di evidenza rinviato a 3E. Q14 resta PROPOSED. Nessun codice. |
| 2026-12-09 | 1.10 | Q14 approvata (3D.3) | §5-sexies: contratto `verified_absent` APPROVED; prove mancanti o contraddittorie -> `IncompleteSnapshotError`; produttore delle prove in 3E, non in 3D; test di regressione obbligatori. Nessun codice. |
| 2026-12-09 | 1.11 | Decisioni S1-S12 approvate (4A.1) | Aggiunta §5-septies: S1-S12 APPROVED (SQLite DELETE journal, retention baseline + 5 storici, identità, `replace_baseline`, `StateStoreBusyError`, `db_path` assoluto, `quick_check`); contratto `RepositoryStateStore`, schema versione 1 e test PROPOSED; Q10 in parte risolta. Nessun codice. |
| 2026-12-10 | 1.12 | Allineamento allo store SQLite (4E) | §5-septies: contratto, schema, transazioni, retention, sicurezza e ciclo di vita allineati all'implementazione (4B-4D); aggiunti scostamenti da approvare, strategia futura di migrazione e rischi residui. Nessun codice né test modificati. |
| 2026-12-09 | 1.13 | Decisioni O1-O5 (5A.1) | Aggiunta §5-octies: O1-O5 APPROVED (identità, repository invariato, ciclo di vita dello store, cambio di policy, modifiche concorrenti); contratto di `RepositoryChangeOrchestrator`, matrice degli errori, test e problemi di compatibilità PROPOSED. Nessun codice. |
| 2026-12-09 | 1.14 | Contratto orchestratore finalizzato (5A.2) | Aggiunta §5-nonies: R1-R6 APPROVED (unchanged, SHA-256, riuso snapshot, approvazione umana, CAS, stabilità); contratto finale di `RepositoryChangeOrchestrator`, precondizioni, postcondizioni, errori, test e contraddizioni residue. Nessun codice. |
| 2026-12-09 | 1.15 | Allineamento contratto di sicurezza (5C.1) | Difetto 5C-1 corretto in `snapshot.py`: le eccezioni tecniche con percorsi (`OSError`) non si concatenano; categoria sicura nel messaggio; concatenazione ammessa solo tra eccezioni di dominio sanitizzate. Aggiornati Q2 (APPROVED 3C.2, revisionata) e i requisiti di errore (righe di concatenazione). Solo documentazione. |
| 2026-12-09 | 1.16 | Chiusura documentale (5E) | Aggiunta §5-decies: inventario API, stato IMPLEMENTED/VERIFIED/NOT VERIFIED/DEFERRED, correzione M1 (percorsi non NFC -> `IncompleteSnapshotError`, `9b93959`), rischi residui, copertura test, prontezza CI. Stato aggiornato; `establish_baseline()` DEFERRED. Solo documentazione. |

### Esito implementazione

Da compilare dopo l’implementazione con: file modificati, decisioni, test eseguiti, risultati, limiti residui e approvazione umana. Questa sezione non deve essere precompilata con risultati presunti.
