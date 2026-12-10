# F008 — Knowledge Store

> **Epic:** E02 — Knowledge Engine
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.knowledge.store`
> **Versione specifica:** 1.1
> **Ultimo aggiornamento:** 2026-12-10

## 1. Obiettivo e risultato atteso

Persistire documenti, chunk e metadati in un archivio locale transazionale e versionato.

### Risultato osservabile

- Pubblicazione atomica di documenti, chunk, simboli ed embedding opzionali; letture e pagine legate alla revisione.
- API e record immutabili definiti nel [contratto condiviso E02 v1.0](E02-SHARED-CONTRACT.md#3-f008--api-e-record-v1).

## 2. Stato, perimetro e dipendenze

### Stato

**APPROVED**: P2-01–P2-08 nel [contratto condiviso E02 v1.0](E02-SHARED-CONTRACT.md), fonte normativa per F008/F009. F008 resta **da implementare**; comportamento e piattaforme **NOT VERIFIED**.

### In scope

- Backend iniziale SQLite con foreign key abilitate.
- Vincoli unici su document key e chunk ID.
- Sostituzione chunk atomica per documento.
- Schema iniziale e infrastruttura forward-only esplicita, senza migrazioni storiche; salvaguardie per futuri passi distruttivi.
- Separare repository interface dal backend.
- Supportare batch e paginazione; evitare `SELECT *` non limitati nelle API pubbliche.
- Persistenza di embedding opzionali tramite il contratto passivo, senza dipendenza dal runtime F009.

### Fuori scope

- Sincronizzazione cloud, database distribuito o atomicità fra DB. **DEFERRED**: integrazione produttiva F023/F036 e orchestrazione F012.

### Dipendenze

- [F002 — File Metadata Extraction](../E01-repository-intelligence/F002-file-metadata-extraction.md)
- [F003 — Content Reader](../E01-repository-intelligence/F003-content-reader.md), [F004 — File Filtering & Security](../E01-repository-intelligence/F004-file-filtering-security.md) e [F005 — Repository Change Detection](../E01-repository-intelligence/F005-repository-change-detection.md)
- [F006 — Text Chunker](F006-text-chunker.md)
- [F007 — Code-Aware Chunker](F007-code-aware-chunker.md) per pubblicazioni con metadati strutturali tipizzati.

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

- Pubblicazione da sorgente ammessa, risultato tipizzato F006/F007, metadati ed embedding opzionali. La chiave documento è separata dal digest dei byte e dal token CAS.

### Comportamenti obbligatori

- Rispettare identità, schema, pubblicazione atomica, CAS, cursori e limiti del [contratto condiviso E02](E02-SHARED-CONTRACT.md). Nessun avanzamento automatico del baseline F005.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Modulo e componenti

- Modulo primario: `monthasdevmind.knowledge.store`
- Componenti: `KnowledgeStore`, `SQLiteKnowledgeStore` e modelli di dominio. Firme e schemi sono nel [contratto condiviso E02, §3](E02-SHARED-CONTRACT.md#3-f008--api-e-record-v1).
- Le API pubbliche usano `pathlib.Path`, dataclass/enum e tipi di dominio invece di dizionari non tipizzati quando opportuno.
- I modelli serializzabili espongono una rappresentazione JSON-compatible versionata; i datetime sono UTC ISO-8601.
- Le dipendenze infrastrutturali sono iniettate tramite costruttore o factory per consentire test con fake.

### Contratto di output

- Record immutabili e versionati con timestamp UTC. Il risultato assente valido non rappresenta un errore, un diniego o una lettura obsoleta. Nessun embedding obbligatorio per pubblicare.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Tassonomia di dominio nel [contratto condiviso E02, §7](E02-SHARED-CONTRACT.md#7-sicurezza-autorizzazione-ed-errori). Rifiutare DB sconosciuti senza mutazione; lock wait limitata, senza retry CAS o replay automatico. Conservare solo cause tecniche sicure.
- Non usare `except Exception: pass`; ogni soppressione deve essere mirata, motivata e osservabile.
- Timeout, cancellation e indisponibilità devono avere stati distinti quando applicabili.

### Sicurezza e privacy

- Query parametrizzate.
- Path relativi e contenuto solo di file consentiti.
- File DB locale non incluso in Git.

- Applicare least privilege, validare i confini del repository e usare default conservativi.
- Non registrare contenuto integrale, prompt, token, chiavi, `.env` o dati potenzialmente sensibili.
- Ogni mutazione richiede autorizzazione esplicita tramite authorizer iniettato e fail-closed. In V1 solo authorizer di test controllati; integrazione produttiva F023/F036 rinviata.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [ ] CRUD documenti/chunk.
- [ ] Replace atomico e rollback.
- [ ] Cascade delete.
- [ ] Vincoli unici e paginazione.
- [ ] Creazione dello schema iniziale, rifiuto di schemi ignoti e salvaguardie di migrazione; nessuna fixture di una migrazione storica.
- [ ] Riapertura persistente del database.
- [ ] Test di regressione delle feature dipendenti direttamente interessate.
- [ ] Test con filesystem/clock/processi/provider sostituiti da fixture o fake: nessun accesso esterno non deterministico.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Nessun documento espone chunk parzialmente sostituiti.
- [ ] Lo schema è documentato e versionato.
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
uv run ruff check src tests
uv run ruff format --check src tests
git status --short
git diff --check
```

Se la suite completa non è eseguibile, eseguire almeno i test mirati e dichiarare esplicitamente cosa non è stato verificato. Non scrivere “tutto passa” senza riportare i comandi eseguiti e i relativi exit code.

## 9. Prompt operativo per GitHub Copilot Agent

```text
Implementa F008 solo dopo autorizzazione, seguendo il contratto condiviso
E02-SHARED-CONTRACT.md v1.0 come fonte normativa.

CONTESTO
- Epic: E02 — Knowledge Engine
- Modulo primario: monthasdevmind.knowledge.store
- Dipendenze funzionali: F002–F007; usare il contratto embedding passivo, non il runtime F009.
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
1. Implementa identità, pubblicazione CAS, schema SQLite iniziale, batch e cursori come da contratto condiviso.
2. Usa la lettura protetta e l'autorizzazione separata alle mutazioni; nessun permesso implicito.
3. Predisponi l'infrastruttura di migrazione senza inventare versioni pregresse.

TEST MINIMI
- CRUD documenti/chunk.
- Replace atomico e rollback.
- Cascade delete.
- Vincoli unici e paginazione.
- Bootstrap, rifiuto di schemi ignoti e controlli di migrazione; seguire anche la matrice del contratto condiviso.
- Riapertura persistente del database.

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
| 2026-12-10 | 1.1 | Contratto condiviso approvato | Allineamento a P2-01–P2-08; nessuna implementazione. |

### Esito implementazione

Da compilare dopo l’implementazione con: file modificati, decisioni, test eseguiti, risultati, limiti residui e approvazione umana. Questa sezione non deve essere precompilata con risultati presunti.
