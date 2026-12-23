# F030 — Recommendation History

> **Epic:** E06 — Recommendation Engine
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.recommendations.history`
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-07

## 1. Obiettivo e risultato atteso

Conservare ciclo di vita, versioni e stato delle raccomandazioni con audit immutabile.

### Risultato osservabile

- Vista corrente ricostruita dagli eventi; query e trend per categoria/stato.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**. Lo stato reale deve essere confermato ispezionando sorgenti e test; la sola presenza di questo documento non prova l’implementazione.

### In scope

- Event store append-only su SQLite.
- Transizioni di stato validate.
- Optimistic concurrency tramite expected version.
- Fingerprint collega ricorrenze tra snapshot.
- Supersede non cancella la storia.
- Paginazione e filtri.
- Integra correlation ID con F027.

### Fuori scope

- Feedback qualitativo; F031.

### Dipendenze

- [F027 — Analysis History](../E05-continuous-monitoring/F027-analysis-history.md)
- [F028 — Recommendation Generator](F028-recommendation-generator.md)
- [F029 — Recommendation Scoring](F029-recommendation-scoring.md)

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

- Recommendation e eventi `created`, `updated`, `accepted`, `rejected`, `implemented`, `dismissed`, `superseded`.

### Comportamenti obbligatori

- Event store append-only su SQLite.
- Transizioni di stato validate.
- Optimistic concurrency tramite expected version.
- Fingerprint collega ricorrenze tra snapshot.
- Supersede non cancella la storia.
- Paginazione e filtri.
- Integra correlation ID con F027.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Modulo e componenti

- Modulo primario: `monthasdevmind.recommendations.history`
- Componenti/API previsti: `RecommendationRepository`, `RecommendationEvent`, `RecommendationQuery`
- Le API pubbliche usano `pathlib.Path`, dataclass/enum e tipi di dominio invece di dizionari non tipizzati quando opportuno.
- I modelli serializzabili espongono una rappresentazione JSON-compatible versionata; i datetime sono UTC ISO-8601.
- Le dipendenze infrastrutturali sono iniettate tramite costruttore o factory per consentire test con fake.

### Contratto di output

- Vista corrente ricostruita dagli eventi; query e trend per categoria/stato.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Transizione invalida -> errore dominio.
- Version conflict -> conflitto esplicito.
- Recommendation assente -> not found.

- Le eccezioni di dominio devono conservare la causa tecnica tramite exception chaining, senza esporre segreti.
- Non usare `except Exception: pass`; ogni soppressione deve essere mirata, motivata e osservabile.
- Timeout, cancellation e indisponibilità devono avere stati distinti quando applicabili.

### Sicurezza e privacy

- Attore e origine evento registrati.
- Scope progetto e retention.

- Applicare least privilege, validare i confini del repository e usare default conservativi.
- Non registrare contenuto integrale, prompt, token, chiavi, `.env` o dati potenzialmente sensibili.
- Le operazioni mutanti richiedono policy F023 e, quando previsto, approvazione F036.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [ ] Creazione e transizioni valide.
- [ ] Transizione invalida.
- [ ] Concorrenza/version conflict.
- [ ] Supersede e ricostruzione.
- [ ] Query/trend.
- [ ] Test di regressione delle feature dipendenti direttamente interessate.
- [ ] Test con filesystem/clock/processi/provider sostituiti da fixture o fake: nessun accesso esterno non deterministico.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Lo stato corrente è sempre ricostruibile.
- [ ] Nessuna modifica retroattiva degli eventi.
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
Implementa la feature F030 — Recommendation History di MonthasDevMind.

CONTESTO
- Epic: E06 — Recommendation Engine
- Modulo primario: monthasdevmind.recommendations.history
- Dipendenze funzionali: F027, F028, F029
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
1. Event store append-only su SQLite.
2. Transizioni di stato validate.
3. Optimistic concurrency tramite expected version.
4. Fingerprint collega ricorrenze tra snapshot.
5. Supersede non cancella la storia.
6. Paginazione e filtri.
7. Integra correlation ID con F027.

TEST MINIMI
- Creazione e transizioni valide.
- Transizione invalida.
- Concorrenza/version conflict.
- Supersede e ricostruzione.
- Query/trend.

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

### Esito implementazione

Da compilare dopo l’implementazione con: file modificati, decisioni, test eseguiti, risultati, limiti residui e approvazione umana. Questa sezione non deve essere precompilata con risultati presunti.

### Integrazione con F027 (23/12/2026)

Gli eventi dello storico e il record dell'analisi che li ha scritti portano lo stesso identificativo di correlazione. Due strade lo producono: `recommendations record` (analisi `recommendations`, origine manuale) e il job `recommendations` del monitor, acceso da `monitoring.recommendations_daily_at`. Si risale nei due versi: `recommendations list --correlation ID` e `recommendations show` indicano l'analisi, `monitor history --correlation ID` la trova. Se lo storico delle analisi non scrive, la registrazione delle raccomandazioni resta valida e il documento porta `analysis_history_error`. Nessun cambio di schema: il filtro legge il campo dal record già salvato.
