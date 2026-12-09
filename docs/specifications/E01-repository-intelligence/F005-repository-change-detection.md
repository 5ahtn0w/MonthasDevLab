# F005 — Repository Change Detection

> **Epic:** E01 — Repository Intelligence
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.knowledge.changes`
> **Versione specifica:** 1.6
> **Ultimo aggiornamento:** 2026-12-09

## 1. Obiettivo e risultato atteso

Confrontare lo stato corrente con l’ultimo snapshot valido e identificare file aggiunti, modificati ed eliminati.

### Risultato osservabile

- `ChangeSet(added, modified, deleted, unchanged, snapshot_id)` con percorsi relativi ordinati.
- Prima scansione: snapshot iniziale e liste di cambiamento vuote, salvo modalità bootstrap esplicita.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**. Lo stato reale deve essere confermato ispezionando sorgenti e test; la sola presenza di questo documento non prova l’implementazione.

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

- Le eccezioni di dominio devono conservare la causa tecnica tramite exception chaining, senza esporre segreti.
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

I messaggi riportano solo codici e conteggi, mai contenuto né percorsi assoluti; la causa tecnica si conserva con exception chaining.

### Test richiesti per decisione

- **C1:** bootstrap con collezioni vuote e `previous_snapshot_id=None`; seconda scansione senza cambi (`previous_snapshot_id` valorizzato).
- **C2:** file cresciuto oltre il limite -> `newly_excluded`, non `deleted`; file diventato sensibile o symlink -> `newly_excluded`; file realmente cancellato -> `deleted`; assenza non verificabile (errore di permesso) -> `IncompleteSnapshotError`; file escluso che torna idoneo -> `added`.
- **C3:** file che cambia durante l'hash -> retry; retry esauriti -> `IncompleteSnapshotError`; baseline invariato.
- **C4:** nessun fallback al reader legacy; symlink fuori dalla root; file sensibile; regressione su `test_reader` e `test_policy_integration`; test di parità con `_read_protected` sugli stessi input.
- **C5:** i comandi di §8 terminano con exit 0.
- **C6:** `verify_all` rileva modifica con stesso size e mtime; modalità `metadata_assisted` dichiarata nell'output e non predefinita.
- **Persistenza:** database fuori dalla root (percorso dentro la root rifiutato); identità diversa -> `RepositoryIdentityMismatchError`; nessun contenuto di file nel database.
- **Errori:** ogni classe è sottoclasse di `ChangeDetectionError`; i messaggi non contengono percorsi assoluti; la causa è concatenata.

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
| Q1 | Codice per un percorso del baseline presente, ancora idoneo per la policy ma fuori dallo scanner (estensione, `EXCLUDED_DIRS`) | `not_eligible` definito in F005 |
| Q2 | **APPROVED (3C.2, vedi §5-quinquies)** Forma con cui si segnalano i fallimenti non ritentati (policy, permessi, file mancante) | Convertirli in `IncompleteSnapshotError` con exception chaining e solo codici nei messaggi |
| Q3 | **APPROVED (3C.2)** Classificazione di `invalid_path`/`invalid_metadata` come fallimenti | Fail closed (snapshot incompleto) |
| Q4 | **APPROVED (3C.2)** Contenuto di `snapshot_id`: includere `mtime_ns` dei `FileFingerprint` | Sì (content-addressed, escluso solo `collected_at`) |
| Q5 | **APPROVED (3C.2)** Collisioni per case/Unicode (`NFC` + `casefold`) | `IncompleteSnapshotError` solo con `case_sensitive=False` |
| Q6 | Campo `verification_mode` additivo in `ChangeSet` (modello 2A) | Approvare in Fase 3D |
| Q7 | **APPROVED (3C.2)** Tipo di eccezione per `OPTIMIZED` non supportata | `NotImplementedError` (nessuna eccezione F005 nella gerarchia approvata) |
| Q8 | **APPROVED (3C.2)** Secondo passaggio di scansione per file aggiunti/rimossi durante la raccolta | Non in V1: snapshot coerente per file, non atomico sul repository |
| Q9 | **APPROVED (3C.2)** Reason code utente uguale a `io_error`/`permission_denied` interpretato come fallimento | Accettato (fail closed); documentare |
| Q10 | A4-A8 (file non UTF-8, root canonica, identità del repository, `db_path`, nuovo baseline) | Restano alla fase 4 |

Le proposte dettagliate per Q2-Q5 e Q7-Q9 e il contratto di `RepositorySnapshot`/`collect_snapshot` sono in §5-quinquies (stato: **APPROVED in 3C.2**, non ancora implementato).

## 5-quinquies. Snapshot Contract (Fase 3C.0 proposta, 3C.2 approvata il 2026-12-09)

**Stato: Q2, Q3, Q4, Q5, Q7, Q8, Q9 e Q11 APPROVED da Hervé (3C.2).** Il contratto di `RepositorySnapshot`/`collect_snapshot` qui sotto è il contratto approvato, ma NON ancora implementato (implementazione in 3C, previa nuova approvazione). Q1 e Q6 restano aperte (3D), Q10 alla fase 4. Verificata sui sorgenti reali (HEAD `dfebb84`). Non modifica A1, A2, A3, A9 (§5-quater) né le API F001-F004 e 2A-2C.

### Decisioni proposte (Q2-Q5, Q7-Q9)

| ID | Testo originale | Proposta | Stato |
|---|---|---|---|
| Q2 | Forma con cui si segnalano i fallimenti non ritentati (policy, permessi, file mancante) | `AccessDeniedError`, `OSError` e `ValueError` (violazione di radice) sollevati da `fingerprint_file` sono convertiti in `IncompleteSnapshotError` con exception chaining (`raise ... from exc`); messaggi pubblici con soli codici e conteggi, mai percorsi assoluti; nessun retry. `TypeError` si propaga (errore di programmazione) | APPROVED (3C.2) |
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

- **Q2:** `AccessDeniedError`, `PermissionError`, file sparito e `ValueError` di radice -> un solo tentativo e `IncompleteSnapshotError` con `__cause__` originale; il messaggio non contiene il percorso assoluto del repository né del file; `TypeError` propagato.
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
- Q1 (`not_eligible`) e Q6 (`ChangeSet.verification_mode`) restano aperte e non bloccano la 3C; Q10 alla fase 4.

### Rischi residui

- Un file che cresce durante l'hash può dare `AccessDeniedError(TOO_LARGE)`: non ritentato (A2), lo snapshot risulta incompleto.
- Collisioni di nome e forma Unicode dipendono dal filesystem (Windows verificato; Linux/macOS no).
- Un `touch` cambia `snapshot_id` anche senza modifiche al contenuto (Q4).
- Concorrenza sul filesystem (TOCTOU, file creati o sostituiti durante la raccolta) non eliminabile in V1 (Q8).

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

### Esito implementazione

Da compilare dopo l’implementazione con: file modificati, decisioni, test eseguiti, risultati, limiti residui e approvazione umana. Questa sezione non deve essere precompilata con risultati presunti.
