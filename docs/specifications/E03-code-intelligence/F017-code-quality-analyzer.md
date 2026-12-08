# F017 — Code Quality Analyzer

> **Epic:** E03 — Code Intelligence
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.intelligence.quality`
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-07

## 1. Obiettivo e risultato atteso

Raccogliere finding di qualità da analizzatori statici e regole interne in un formato uniforme e verificabile.

### Risultato osservabile

- `QualityFinding(rule_id, severity, message, file, line, column, evidence, tool, fixable)`.
- Report con conteggi e strumenti non disponibili.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**. Lo stato reale deve essere confermato ispezionando sorgenti e test; la sola presenza di questo documento non prova l’implementazione.

### In scope

- Plugin baseline: metriche AST interne e adapter Ruff se installato.
- Eseguire tool esterni con argomenti in lista, cwd controllata, timeout e output limitato.
- Parsing robusto del formato JSON versione supportata.
- Deduplicare finding equivalenti.
- Se un tool manca, riportarlo come unavailable; non concludere assenza problemi.
- Severità mappata con tabella documentata.
- Nessuna auto-correzione in questa feature.

### Fuori scope

- Modifica automatica o giudizio semantico completo.

### Dipendenze

- [F013 — Symbol Extraction](F013-symbol-extraction.md)
- [F014 — Dependency Analyzer](F014-dependency-analyzer.md)
- [F042 — Configuration Manager](../E08-developer-experience/F042-configuration-manager.md)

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

- File/snapshot consentiti, configurazione plugin e limiti di esecuzione.

### Comportamenti obbligatori

- Plugin baseline: metriche AST interne e adapter Ruff se installato.
- Eseguire tool esterni con argomenti in lista, cwd controllata, timeout e output limitato.
- Parsing robusto del formato JSON versione supportata.
- Deduplicare finding equivalenti.
- Se un tool manca, riportarlo come unavailable; non concludere assenza problemi.
- Severità mappata con tabella documentata.
- Nessuna auto-correzione in questa feature.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Modulo e componenti

- Modulo primario: `monthasdevmind.intelligence.quality`
- Componenti/API previsti: `CodeQualityAnalyzer`, `QualityFinding`, `AnalyzerPlugin`
- Le API pubbliche usano `pathlib.Path`, dataclass/enum e tipi di dominio invece di dizionari non tipizzati quando opportuno.
- I modelli serializzabili espongono una rappresentazione JSON-compatible versionata; i datetime sono UTC ISO-8601.
- Le dipendenze infrastrutturali sono iniettate tramite costruttore o factory per consentire test con fake.

### Contratto di output

- `QualityFinding(rule_id, severity, message, file, line, column, evidence, tool, fixable)`.
- Report con conteggi e strumenti non disponibili.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Timeout/exit code inatteso -> errore plugin isolato.
- Output non valido -> plugin failed, nessun parse permissivo.

- Le eccezioni di dominio devono conservare la causa tecnica tramite exception chaining, senza esporre segreti.
- Non usare `except Exception: pass`; ogni soppressione deve essere mirata, motivata e osservabile.
- Timeout, cancellation e indisponibilità devono avere stati distinti quando applicabili.

### Sicurezza e privacy

- Niente `shell=True`.
- Allowlist di eseguibili e path sotto root.
- Output/log redatti e limitati.

- Applicare least privilege, validare i confini del repository e usare default conservativi.
- Non registrare contenuto integrale, prompt, token, chiavi, `.env` o dati potenzialmente sensibili.
- Le operazioni mutanti richiedono policy F023 e, quando previsto, approvazione F036.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [ ] Regole AST su fixture.
- [ ] Adapter Ruff simulato: success, finding, timeout, JSON invalido.
- [ ] Deduplicazione e mapping severità.
- [ ] Tool assente.
- [ ] Output enorme troncato.
- [ ] Test di regressione delle feature dipendenti direttamente interessate.
- [ ] Test con filesystem/clock/processi/provider sostituiti da fixture o fake: nessun accesso esterno non deterministico.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Ogni finding ha tool e rule ID.
- [ ] Un plugin fallito non falsifica gli altri.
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
Implementa la feature F017 — Code Quality Analyzer di MonthasDevMind.

CONTESTO
- Epic: E03 — Code Intelligence
- Modulo primario: monthasdevmind.intelligence.quality
- Dipendenze funzionali: F013, F014, F042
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
1. Plugin baseline: metriche AST interne e adapter Ruff se installato.
2. Eseguire tool esterni con argomenti in lista, cwd controllata, timeout e output limitato.
3. Parsing robusto del formato JSON versione supportata.
4. Deduplicare finding equivalenti.
5. Se un tool manca, riportarlo come unavailable; non concludere assenza problemi.
6. Severità mappata con tabella documentata.
7. Nessuna auto-correzione in questa feature.

TEST MINIMI
- Regole AST su fixture.
- Adapter Ruff simulato: success, finding, timeout, JSON invalido.
- Deduplicazione e mapping severità.
- Tool assente.
- Output enorme troncato.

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
