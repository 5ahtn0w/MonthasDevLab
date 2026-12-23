# F026 — Pull Request Analyzer

> **Epic:** E05 — Continuous Monitoring
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.monitoring.pr_analysis`
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-07

## 1. Obiettivo e risultato atteso

Analizzare diff e metadati di una pull request senza commentare o modificare il provider remoto per default.

### Risultato osservabile

- Report con summary, impacted components, quality/security findings, missing tests/docs, evidence e incomplete reasons.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**. Lo stato reale deve essere confermato ispezionando sorgenti e test; la sola presenza di questo documento non prova l’implementazione.

### In scope

- Analisi primaria su snapshot immutabile identificato da SHA.
- Diff parser limita file e bytes; file binari marcati.
- Mappare linee finding alle linee diff quando possibile.
- Verificare test correlati via F016 e qualità via F017.
- Nessun commento remoto automatico; output locale/strutturato.
- Cache per base/head SHA.
- Report dichiara dati troncati o non disponibili.

### Fuori scope

- Approval/merge automatico della PR.

### Dipendenze

- [F016 — Change Impact Analysis](../E03-code-intelligence/F016-change-impact-analysis.md)
- [F017 — Code Quality Analyzer](../E03-code-intelligence/F017-code-quality-analyzer.md)
- [F020 — Agent Orchestrator](../E04-agent-framework/F020-agent-orchestrator.md)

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

- Snapshot PR normalizzato: base/head SHA, file diff, titolo/descrizione e limiti.
- Adapter SCM opzionale esplicitamente configurato.

### Comportamenti obbligatori

- Analisi primaria su snapshot immutabile identificato da SHA.
- Diff parser limita file e bytes; file binari marcati.
- Mappare linee finding alle linee diff quando possibile.
- Verificare test correlati via F016 e qualità via F017.
- Nessun commento remoto automatico; output locale/strutturato.
- Cache per base/head SHA.
- Report dichiara dati troncati o non disponibili.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Modulo e componenti

- Modulo primario: `monthasdevmind.monitoring.pr_analysis`
- Componenti/API previsti: `PullRequestAnalyzer`, `PullRequestSnapshot`, `PullRequestReport`, `ScmProvider`
- Le API pubbliche usano `pathlib.Path`, dataclass/enum e tipi di dominio invece di dizionari non tipizzati quando opportuno.
- I modelli serializzabili espongono una rappresentazione JSON-compatible versionata; i datetime sono UTC ISO-8601.
- Le dipendenze infrastrutturali sono iniettate tramite costruttore o factory per consentire test con fake.

### Contratto di output

- Report con summary, impacted components, quality/security findings, missing tests/docs, evidence e incomplete reasons.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Diff malformato -> report failed, non analisi parziale non segnalata.
- Rate limit/provider unavailable -> usare snapshot fornito o riportare unavailable.

- Le eccezioni di dominio devono conservare la causa tecnica tramite exception chaining, senza esporre segreti.
- Non usare `except Exception: pass`; ogni soppressione deve essere mirata, motivata e osservabile.
- Timeout, cancellation e indisponibilità devono avere stati distinti quando applicabili.

### Sicurezza e privacy

- Token SCM solo via secret source.
- Redazione dati sensibili.
- Permessi read-only per default.

- Applicare least privilege, validare i confini del repository e usare default conservativi.
- Non registrare contenuto integrale, prompt, token, chiavi, `.env` o dati potenzialmente sensibili.
- Le operazioni mutanti richiedono policy F023 e, quando previsto, approvazione F036.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [ ] PR piccola e multi-file.
- [ ] Binary/truncated diff.
- [ ] Mapping linee.
- [ ] Provider rate limit simulato.
- [ ] Nessuna chiamata write/comment.
- [ ] Test di regressione delle feature dipendenti direttamente interessate.
- [ ] Test con filesystem/clock/processi/provider sostituiti da fixture o fake: nessun accesso esterno non deterministico.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Ogni finding cita file/linea o ragione di assenza.
- [ ] Nessun side effect remoto.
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
Implementa la feature F026 — Pull Request Analyzer di MonthasDevMind.

CONTESTO
- Epic: E05 — Continuous Monitoring
- Modulo primario: monthasdevmind.monitoring.pr_analysis
- Dipendenze funzionali: F016, F017, F020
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
1. Analisi primaria su snapshot immutabile identificato da SHA.
2. Diff parser limita file e bytes; file binari marcati.
3. Mappare linee finding alle linee diff quando possibile.
4. Verificare test correlati via F016 e qualità via F017.
5. Nessun commento remoto automatico; output locale/strutturato.
6. Cache per base/head SHA.
7. Report dichiara dati troncati o non disponibili.

TEST MINIMI
- PR piccola e multi-file.
- Binary/truncated diff.
- Mapping linee.
- Provider rate limit simulato.
- Nessuna chiamata write/comment.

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

Implementata il 23/12/2026 in `monitoring/pr_analysis.py`, comando `monitor pr`. Decisioni: `ScmProvider` ha il solo metodo `snapshot`, quindi nessuna scrittura è esprimibile; `LocalGitScm` è l'unico provider incluso; qualità e impatto valgono solo se la copia di lavoro è il commit di testa e i file toccati sono puliti, altrimenti il report lo dichiara; un report incompleto non entra in cache. Test: 12 in `test_monitoring_pr_analysis.py` più il giro da comando in `test_monitoring_service.py`. Limiti: nessun provider remoto (GitHub) e quindi nessun titolo o descrizione della PR; i nomi di file con spazi nell'intestazione del diff sono letti dal lato `b/`. Approvazione umana: in attesa.
