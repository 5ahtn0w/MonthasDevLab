# F004 — File Filtering & Security

> **Epic:** E01 — Repository Intelligence
> **Stato atteso:** Implementata (Fasi 2-3); CI Windows/Linux/macOS verde su PR #2; in attesa di revisione umana
> **Modulo primario:** `monthasdevmind.knowledge.policy`
> **Versione specifica:** 1.2
> **Ultimo aggiornamento:** 2026-12-09

## 1. Obiettivo e risultato atteso

Centralizzare la decisione se un file possa essere enumerato, letto, indicizzato o inviato a un componente AI.

### Risultato osservabile

- `PolicyDecision(allowed: bool, reason_code: str, detail: str | None)` senza contenuto sensibile.
- Metodi distinti `evaluate_path` e `evaluate_metadata` per evitare letture premature.

## 2. Stato, perimetro e dipendenze

### Stato

**Implementata** nei moduli `policy.py`, `scanner.py` e `reader.py` (vedi [§11](#11-implementazione-reale-e-documentazione-tecnica)). L'implementazione e la verifica sono state confermate ispezionando sorgenti e test, non dedotte da questo documento. Il comportamento su Linux e macOS è verificato dalla CI nei limiti dei test esistenti (vedi [§11.9](#119-matrice-di-compatibilità)); restano non verificati hard link, filesystem di rete e scambi concorrenti reali.

### In scope

- Escludere almeno `.git/`, `.venv/`, `.sertor/`, `node_modules/`, `__pycache__/`, `.env`, `.env.*`, `*.pem`, `*.key`, `*.pfx`.
- Applicare limite massimo configurabile, default conservativo documentato.
- Rilevare binari tramite NUL nei primi bytes e/o estensione; il probe deve essere limitato.
- Risolvere e confrontare i percorsi con `Path.resolve(strict=False)` senza consentire traversal.
- Gestire symlink con policy esplicita; default rifiuto quando la destinazione è esterna.
- Le regole utente possono essere più restrittive; per indebolire i default sensibili serve opt-in esplicito.
- Fornire codici motivo stabili per test e audit.

### Fuori scope

- Antivirus, DLP enterprise o classificazione di segreti completa.

### Dipendenze

- [F001 — Repository Scanner](F001-repository-scanner.md)
- [F002 — File Metadata Extraction](F002-file-metadata-extraction.md)
- [F003 — Content Reader](F003-content-reader.md)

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

- Root autorizzata, percorso candidato e metadati F002.
- Regole configurabili per directory, glob, estensioni e dimensione.
- Default deny per path fuori root, file speciali e symlink esterni.

### Comportamenti obbligatori

- Escludere almeno `.git/`, `.venv/`, `.sertor/`, `node_modules/`, `__pycache__/`, `.env`, `.env.*`, `*.pem`, `*.key`, `*.pfx`.
- Applicare limite massimo configurabile, default conservativo documentato.
- Rilevare binari tramite NUL nei primi bytes e/o estensione; il probe deve essere limitato.
- Risolvere e confrontare i percorsi con `Path.resolve(strict=False)` senza consentire traversal.
- Gestire symlink con policy esplicita; default rifiuto quando la destinazione è esterna.
- Le regole utente possono essere più restrittive; per indebolire i default sensibili serve opt-in esplicito.
- Fornire codici motivo stabili per test e audit.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Modulo e componenti

- Modulo primario: `monthasdevmind.knowledge.policy`
- Componenti/API implementati: `FileAccessPolicy`, `PolicyDecision`, `ExclusionRule`, `PolicyConfig`, `ReasonCode`, `RuleScope`, `SymlinkPolicy`, `ConfigurationError`, `AccessDeniedError`
- Le API pubbliche usano `pathlib.Path`, dataclass/enum e tipi di dominio invece di dizionari non tipizzati quando opportuno.
- I modelli serializzabili espongono una rappresentazione JSON-compatible versionata; i datetime sono UTC ISO-8601.
- Le dipendenze infrastrutturali sono iniettate tramite costruttore o factory per consentire test con fake.

### Contratto di output

- `PolicyDecision(allowed: bool, reason_code: str, detail: str | None)` senza contenuto sensibile.
- Metodi distinti `evaluate_path` e `evaluate_metadata` per evitare letture premature.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Configurazione invalida -> `ConfigurationError` prima della scansione.
- File scomparso -> decisione deny con codice `not_found` o errore documentato.
- Errore di permessi -> deny; non assumere che il file sia sicuro.

- Le eccezioni di dominio devono conservare la causa tecnica tramite exception chaining, senza esporre segreti.
- Non usare `except Exception: pass`; ogni soppressione deve essere mirata, motivata e osservabile.
- Timeout, cancellation e indisponibilità devono avere stati distinti quando applicabili.

### Sicurezza e privacy

- Fail closed.
- Non leggere interamente il file per classificarlo.
- Mai inviare file negati ai componenti AI.
- Non includere valori segreti nei messaggi.

- Applicare least privilege, validare i confini del repository e usare default conservativi.
- Non registrare contenuto integrale, prompt, token, chiavi, `.env` o dati potenzialmente sensibili.
- Le operazioni mutanti richiedono policy F023 e, quando previsto, approvazione F036.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [x] Tutte le esclusioni default.
- [x] Glob configurabili e precedenza regole.
- [x] File sopra/sotto soglia.
- [x] Binary probe e file testuale con Unicode.
- [x] Traversal `..`, symlink interno ed esterno.
- [x] Regole malformate e fail closed.
- [x] Integrazione scanner-reader: file negato mai aperto.
- [x] Test di regressione delle feature dipendenti direttamente interessate.
- [x] Test con filesystem/clock/processi/provider sostituiti da fixture o fake: nessun accesso esterno non deterministico.

> Spunte = coperte da test eseguiti su Windows (locale e CI), Linux e macOS (CI), con le eccezioni indicate in [§11.9](#119-matrice-di-compatibilità): i test junction sono solo Windows.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [x] Ogni decisione ha un codice motivo.
- [x] Nessun test può dimostrare una lettura di file negato.
- [x] pytest e Ruff passano (locale su Windows; CI su Windows, Linux e macOS, run #2 su `c7e2dcd`).
- [x] Le API pubbliche sono tipizzate e documentate; non restano segnaposto incompleti o branch non testati introdotti dalla feature. (Il ramo `_opened_path` per Linux e macOS è esercitato dalla CI; la sostituzione con un FIFO dopo il controllo non è testata.)
- [x] Non sono introdotti riferimenti runtime a Sertor né file locali/sensibili nel repository. ("sertor" compare solo come nome di directory esclusa.)
- [x] La documentazione della feature e gli eventuali esempi corrispondono al comportamento verificato.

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
Implementa la feature F004 — File Filtering & Security di MonthasDevMind.

CONTESTO
- Epic: E01 — Repository Intelligence
- Modulo primario: monthasdevmind.knowledge.policy
- Dipendenze funzionali: F001, F002, F003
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
1. Escludere almeno `.git/`, `.venv/`, `.sertor/`, `node_modules/`, `__pycache__/`, `.env`, `.env.*`, `*.pem`, `*.key`, `*.pfx`.
2. Applicare limite massimo configurabile, default conservativo documentato.
3. Rilevare binari tramite NUL nei primi bytes e/o estensione; il probe deve essere limitato.
4. Risolvere e confrontare i percorsi con `Path.resolve(strict=False)` senza consentire traversal.
5. Gestire symlink con policy esplicita; default rifiuto quando la destinazione è esterna.
6. Le regole utente possono essere più restrittive; per indebolire i default sensibili serve opt-in esplicito.
7. Fornire codici motivo stabili per test e audit.

TEST MINIMI
- Tutte le esclusioni default.
- Glob configurabili e precedenza regole.
- File sopra/sotto soglia.
- Binary probe e file testuale con Unicode.
- Traversal `..`, symlink interno ed esterno.
- Regole malformate e fail closed.
- Integrazione scanner-reader: file negato mai aperto.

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
| 2026-12-08 | 1.1 | Implementata (Fasi 2-3), in attesa di CI e revisione | Aggiunto [§11](#11-implementazione-reale-e-documentazione-tecnica) con comportamento reale, decisioni Q1-Q4, matrice di compatibilità e rischi residui. |
| 2026-12-09 | 1.2 | Implementata, CI verde, in attesa di revisione umana | Matrice di compatibilità (§11.9) aggiornata con i risultati CI di PR #2; limiti di sicurezza invariati. |

### Esito implementazione

Vedi [§11](#11-implementazione-reale-e-documentazione-tecnica). L'approvazione umana finale non è ancora stata data.

## 11. Implementazione reale e documentazione tecnica

Questa sezione descrive il comportamento **effettivamente implementato** (verificato sui sorgenti `policy.py`, `scanner.py`, `reader.py`, `models.py`). In caso di differenza con le sezioni precedenti, prevale questa sezione.

### 11.1 Decisioni architetturali approvate

| ID | Decisione | Effetto nel codice |
|---|---|---|
| Q1 | `ContentReader()` resta retrocompatibile; la policy è opzionale. I futuri componenti autonomi devono usare la modalità protetta. | `ContentReader(policy: FileAccessPolicy \| None = None)`. Senza policy il percorso F003 è invariato; con policy si usa `_read_protected`, senza ricadute sul comportamento legacy. |
| Q2 | Filtro di sicurezza predefinito in `RepositoryScanner`; API pubbliche e ordinamento deterministico invariati. | Senza policy esplicita lo scanner crea `FileAccessPolicy(PolicyConfig(root=repository_path))`. L'output di `scan()` resta ordinato (`sorted`). |
| Q3 | I symlink rotti sono negati con `broken_symlink` senza interrompere la scansione. | `_check_links` restituisce `BROKEN_SYMLINK` con precedenza su `symlink_denied`/`symlink_external`, per ogni `SymlinkPolicy`. Lo scanner registra la negazione in `denials` e continua. |
| Q4 | Controllo della dimensione via metadati nello scanner; probe binario e limite sui byte effettivi nel reader protetto. | `scan_with_metadata()` chiama `evaluate_metadata` (dimensione, estensione binaria). Il reader protetto applica `evaluate_probe` e un limite sui byte realmente letti. |

### 11.2 Contratti delle API pubbliche

- `PolicyDecision(allowed: bool, reason_code: str, detail: str | None = None)`: dataclass immutabile (`frozen`, `slots`), mai con contenuto dei file.
- `PolicyConfig(root: Path, max_file_size_bytes=1_048_576, binary_probe_bytes=8192, symlink_policy=SymlinkPolicy.DENY_EXTERNAL, extra_rules=(), binary_extensions=DEFAULT_BINARY_EXTENSIONS, weakened_defaults=frozenset(), case_sensitive=False)`: immutabile e validata alla costruzione (`ConfigurationError`).
- `ExclusionRule(pattern: str, scope: RuleScope = RuleScope.FILE, reason_code: str = ReasonCode.USER_RULE)`: può solo restringere l'accesso; il pattern è un nome (nessun separatore, `[` bilanciate).
- `FileAccessPolicy(config)`: stateless dopo la costruzione.
  - `config` (proprietà).
  - `evaluate_directory(path)`: la directory può essere attraversata? Le directory raggiunte via link non sono mai seguite.
  - `evaluate_path(path)`: il file può essere considerato? Usa solo metadati del filesystem (`lstat`, `stat`, `resolve`).
  - `evaluate_metadata(metadata: FileMetadata)`: rivalida `absolute_path` con `evaluate_path`, poi `relative_path`, estensione binaria e dimensione.
  - `evaluate_opened(requested, actual)`: rivaluta il percorso reale di un handle già aperto (con `DENY_ALL` il percorso aperto deve coincidere con quello richiesto).
  - `evaluate_probe(head: bytes)`: pura; esamina solo i primi `binary_probe_bytes`.
- `RepositoryScanner(repository_path: str, policy: FileAccessPolicy | None = None)`:
  - `scan() -> list[Path]`: filtro a livello di percorso; **non** controlla la dimensione.
  - `scan_with_metadata() -> list[FileMetadata]`: sottoinsieme di `scan()` che supera anche i controlli sui metadati (dimensione, estensione binaria).
  - `denials -> tuple[tuple[Path, PolicyDecision], ...]`: elementi negati dell'ultima scansione, ordinati per percorso.
  - Policy con `root` diversa dal repository -> `ConfigurationError`; root non valida -> `ValueError` (come in F001).
- `ContentReader(policy: FileAccessPolicy | None = None).read(path) -> str`:
  - Modalità legacy (`policy=None`): invariata rispetto a F003.
  - Modalità protetta: ogni negazione solleva `AccessDeniedError(decision)`, con la `PolicyDecision` in `.decision`.
- `FileMetadata`: invariato rispetto a F002 (`absolute_path`, `relative_path`, `extension`, `size_bytes`, `last_modified`).

### 11.3 Regole di sicurezza predefinite

- Directory escluse (qualsiasi componente del percorso): `.git`, `.venv`, `.sertor`, `node_modules`, `__pycache__`.
- File sensibili (solo nome del file): `.env`, `.env.*`, `*.pem`, `*.key`, `*.pfx`.
- Estensioni binarie (`DEFAULT_BINARY_EXTENSIONS`): 34 estensioni, tra cui `.png`, `.jpg`, `.zip`, `.dll`, `.exe`, `.pdf`, `.sqlite`.
- Confronto dei nomi senza distinguere maiuscole/minuscole (`case_sensitive=False` di default); vengono ignorati `:stream`, punti e spazi finali (trattamento dei nomi Windows).
- Ordine di valutazione in `_evaluate_location`: confinamento nella root -> esclusioni -> link -> tipo (`stat`). Il confinamento non è indebolibile.
- Le esclusioni predefinite si disattivano solo elencandole in `weakened_defaults` (opt-in esplicito); una regola utente non può essere annullata in questo modo.

### 11.4 Codici motivo (`ReasonCode`, stabili)

`allowed`, `invalid_path`, `outside_root`, `excluded_directory`, `sensitive_file`, `user_rule`, `symlink_denied`, `symlink_external`, `broken_symlink`, `not_found`, `not_regular_file`, `not_a_directory`, `binary_extension`, `too_large`, `binary_content`, `invalid_metadata`, `permission_denied`, `io_error`.

### 11.5 Gestione degli errori

- Configurazione invalida -> `ConfigurationError` (sottoclasse di `ValueError`) alla costruzione di `PolicyConfig`/`ExclusionRule`/`FileAccessPolicy`.
- Errori del filesystem durante la valutazione -> decisione di rifiuto: `permission_denied` per `PermissionError`, `io_error` per le altre `OSError`. `detail` contiene solo il **tipo** dell'eccezione, mai percorsi o messaggi.
- Scanner: `os.walk(onerror=...)` registra le directory illegibili in `denials` (`permission_denied`/`io_error`) e continua con le altre; gli errori `stat` in `scan_with_metadata()` diventano `io_error`.
- Reader protetto (fail closed): se il percorso reale dell'handle non è ottenibile -> `AccessDeniedError(io_error)`. `PermissionError` da `os.open` e `UnicodeDecodeError` si propagano come in F003. Non esiste alcun ripiego sul reader legacy.

### 11.6 Comportamento dei link

- Si considerano link i symlink e, su Windows, le junction (`os.path.isjunction`).
- `DENY_EXTERNAL` (default): link con destinazione esterna -> `symlink_external`; link interni -> ammessi per i file, dopo aver rivalutato le esclusioni sulla destinazione; link a directory -> sempre `symlink_denied` (non seguiti).
- `DENY_ALL`: ogni link funzionante -> `symlink_denied`.
- Link con destinazione inesistente -> `broken_symlink` con entrambe le policy.
- Reader protetto: dopo l'apertura il percorso reale dell'handle viene rivalutato con `evaluate_opened`; con `DENY_ALL` deve coincidere con quello richiesto.

### 11.7 Limiti di dimensione e rilevamento binario

- Limite predefinito: 1 MiB (`1_048_576` byte), configurabile; il confronto è inclusivo (`size == limit` ammesso).
- Scanner: `scan()` non controlla la dimensione; `scan_with_metadata()` esclude i file oltre il limite (`too_large`). Un file troppo grande può quindi comparire in `scan()` ma non in `scan_with_metadata()`.
- Reader protetto: controlla `st_size` dell'handle aperto, poi legge al massimo `limit + 1` byte (limite indipendente da `st_size`) -> `too_large`.
- Binari: estensione binaria (`binary_extension`) e probe sui primi `binary_probe_bytes` (default 8192): un byte NUL -> `binary_content`. Nel reader i NUL oltre il probe sono comunque rifiutati. Il testo UTF-16 è rifiutato per i NUL. La validità UTF-8 non è verificata dalla policy ma dalla decodifica stretta del reader (`UnicodeDecodeError`).

### 11.8 Verifiche eseguite

Eseguite il 2026-12-08 su Windows, nel repository locale (HEAD `c7e2dcd`):

| Comando | Exit code | Esito |
|---|---:|---|
| `uv run pytest -q` | 0 | 174 passed, 1 skipped |
| `uv run ruff check src` | 0 | All checks passed |
| `uv run ruff format --check src` | 0 | 10 file già formattati |
| `git diff --check` | 0 | nessun problema |

Test raccolti: 175 (`test_policy.py` 112, `test_policy_integration.py` 48, `test_reader.py` 12, `test_scanner.py` 3). Skip: 1 (`test_policy.py::test_evaluate_path_fifo_is_not_a_regular_file`, motivo: named pipe richiede POSIX). I test vivono in `src/monthasdevmind/tests/`; non esiste una cartella `tests` nella root, quindi i comandi della [§8](#8-verifiche-obbligatorie) si applicano a `src`.

### 11.9 Matrice di compatibilità

Legenda: **VERIFIED** = eseguito con esito positivo; **NOT VERIFIED** = mai eseguito; **SKIPPED** = test saltato; **FAILED** = eseguito con esito negativo. Esistenza di codice per una piattaforma non implica che sia supportata.

Fonte dei risultati CI: GitHub Actions, workflow `CI`, run #2 su `c7e2dcd` (PR #2), conclusione `success` per i tre job. Ubuntu: 170 passed, 5 skipped; macOS: 170 passed, 5 skipped; Windows: 174 passed, 1 skipped; `ruff check src` e `ruff format --check src` (10 file) passano su tutti e tre. I 5 skip su Ubuntu e macOS sono attribuiti ai 5 test junction (`windows_only`) per **inferenza** (numero coincidente, 175 test raccolti su tutti gli OS); i nomi degli skip non sono stati estratti dal log (non eseguito `-rs`). Ambiente CI: Python 3.13 (Ubuntu 26.04 x86_64, macOS arm64, Windows); altre versioni o architetture non sono verificate.

| Area | Windows | Linux | macOS |
|---|---|---|---|
| Suite di test | VERIFIED (locale: 174 passed, 1 skipped; CI: 174 passed, 1 skipped) | VERIFIED (CI: 170 passed, 5 skipped) | VERIFIED (CI: 170 passed, 5 skipped) |
| Ruff check / format | VERIFIED (locale e CI) | VERIFIED (CI) | VERIFIED (CI) |
| Installazione pulita `uv sync --locked` e assenza di `sertor_core` | VERIFIED (CI) | VERIFIED (CI) | VERIFIED (CI) |
| Policy: esclusioni, confinamento, size, probe | VERIFIED | VERIFIED (CI) | VERIFIED (CI) |
| Symlink (file e directory) | VERIFIED | VERIFIED (CI; suite verde, skip non identificati) | VERIFIED (CI; suite verde, skip non identificati) |
| Junction (5 test) | VERIFIED (locale) | SKIPPED (non applicabile: solo Windows) | SKIPPED (non applicabile: solo Windows) |
| Percorso reale dell'handle (`_opened_path`) | VERIFIED (`GetFinalPathNameByHandleW`) | VERIFIED (CI, `/proc/self/fd`) | VERIFIED (CI, `F_GETPATH`) |
| FIFO come file non regolare | SKIPPED (richiede POSIX) | VERIFIED (CI, inferito: il test FIFO non risulta tra gli skip attesi) | VERIFIED (CI, inferito) |
| `O_NONBLOCK` nell'apertura | non applicabile | VERIFIED solo come assenza di regressioni nelle letture protette; la sostituzione del file con un FIFO dopo il controllo non è testata | idem Linux |
| Hard link | NOT VERIFIED (non rilevati) | NOT VERIFIED (non rilevati) | NOT VERIFIED (non rilevati) |
| Filesystem con nomi case-insensitive su Linux, normalizzazione Unicode (macOS), permessi reali | NOT VERIFIED | NOT VERIFIED | NOT VERIFIED |

I risultati CI non estendono le garanzie oltre i test eseguiti: la matrice non copre hard link, filesystem di rete, reparse point diversi dalle junction né scambi concorrenti reali (i TOCTOU sono simulati con `monkeypatch`).

### 11.10 Limiti di sicurezza e rischi residui

- **TOCTOU.** Il rischio è ridotto, non eliminato. Il reader protetto apre con `os.open`, rivaluta il percorso reale dell'handle e verifica tipo e dimensione con `fstat` sull'oggetto aperto: uno scambio avvenuto prima dell'apertura viene intercettato. Restano possibili: modifica del contenuto durante la lettura (il limite sui byte resta valido), e variazioni del percorso tra la lettura del percorso reale dell'handle e l'uso del risultato. Sono testati solo scambi simulati con `monkeypatch` di `os.open`.
- **Hard link.** Non rilevati. Un nome dentro la root che è hard link a un file esterno o sensibile ha un percorso interno ed è un file regolare, quindi passa i controlli. Mitigazioni possibili: controllo `st_nlink > 1` (solo euristica), denylist dev/inode, volume dedicato per il repository, `fs.protected_hardlinks` su Linux. Il solo percorso non basta: servono controlli del filesystem.
- **Reparse point Windows.** Symlink e junction sono riconosciuti; altri reparse point (mount point, placeholder cloud) no. Non testati. Gli alias 8.3 non sono espansi: un percorso con alias diverso dalla root è negato (`outside_root`).
- **Comportamento specifico del filesystem.** Filesystem di rete o virtuali possono non supportare l'ottenimento del percorso reale dell'handle: in tal caso il reader nega (`io_error`). Filesystem case-insensitive su Linux, normalizzazione Unicode (macOS) e permessi reali non sono stati provati (la CI non li copre). I test sui permessi usano `monkeypatch`, non permessi reali.
- **Modalità legacy.** Per Q1 `ContentReader()` senza policy resta non protetto: va usato solo da codice che non tratta input non fidato.
- **Scanner.** Stato mutabile e non thread-safe (`denials` riflette l'ultima scansione). I link a directory non sono seguiti.
- **Altro.** Il contenuto dei file non è classificato (nessuna rilevazione di segreti nel contenuto: fuori scope).
