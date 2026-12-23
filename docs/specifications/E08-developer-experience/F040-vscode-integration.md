# F040 — VS Code Integration

> **Epic:** E08 — Developer Experience
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.integrations.vscode`
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-07

## 1. Obiettivo e risultato atteso

Integrare MCP/CLI con VS Code senza richiedere modifiche manuali fragili o dipendenze da Sertor.

### Risultato osservabile

- Snippet/config validati, comandi documentati e diagnostiche mappate a file/linea.

## 2. Stato, perimetro e dipendenze

### Stato

**Fase 1 implementata**. Collaudo nell’editor ancora da eseguire.

### In scope

- Fase 1: documentazione e generator di configurazione MCP workspace-local esclusa da Git se contiene path locali.
- Comandi: start/check server, search, impact, analyze changes.
- Path cross-platform e uso di `uv run`.
- Health check chiaro senza avviare processi duplicati.
- Diagnostic format compatibile con Problems quando possibile.
- Nessuna modifica automatica di settings utente.
- Estensione VS Code dedicata è fase successiva e richiede specifica separata.

### Fuori scope

- Pubblicare un’estensione sul marketplace nella prima iterazione.

### Dipendenze

- [F038 — CLI](F038-cli.md)
- [F039 — MCP Server](F039-mcp-server.md)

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

- Workspace root, configurazione VS Code e stato server MCP.

### Comportamenti obbligatori

- Fase 1: documentazione e generator di configurazione MCP workspace-local esclusa da Git se contiene path locali.
- Comandi: start/check server, search, impact, analyze changes.
- Path cross-platform e uso di `uv run`.
- Health check chiaro senza avviare processi duplicati.
- Diagnostic format compatibile con Problems quando possibile.
- Nessuna modifica automatica di settings utente.
- Estensione VS Code dedicata è fase successiva e richiede specifica separata.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Modulo e componenti

- Modulo primario: `monthasdevmind.integrations.vscode`
- Componenti/API previsti: `VS Code configuration assets`, `CommandAdapter`, `DiagnosticMapper`
- Le API pubbliche usano `pathlib.Path`, dataclass/enum e tipi di dominio invece di dizionari non tipizzati quando opportuno.
- I modelli serializzabili espongono una rappresentazione JSON-compatible versionata; i datetime sono UTC ISO-8601.
- Le dipendenze infrastrutturali sono iniettate tramite costruttore o factory per consentire test con fake.

### Contratto di output

- Snippet/config validati, comandi documentati e diagnostiche mappate a file/linea.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- VS Code/uv non rilevato -> istruzione azionabile.
- Config invalida -> validation result, nessuna sovrascrittura.

- Le eccezioni di dominio devono conservare la causa tecnica tramite exception chaining, senza esporre segreti.
- Non usare `except Exception: pass`; ogni soppressione deve essere mirata, motivata e osservabile.
- Timeout, cancellation e indisponibilità devono avere stati distinti quando applicabili.

### Sicurezza e privacy

- Non inserire token nei settings.
- Conferma prima di scrivere file workspace.
- Tool MCP read-only default.

- Applicare least privilege, validare i confini del repository e usare default conservativi.
- Non registrare contenuto integrale, prompt, token, chiavi, `.env` o dati potenzialmente sensibili.
- Le operazioni mutanti richiedono policy F023 e, quando previsto, approvazione F036.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [ ] Generator config Windows/Linux path.
- [ ] Config esistente non sovrascritta.
- [ ] Health check success/failure.
- [ ] Diagnostic mapping.
- [ ] Assenza riferimenti Sertor.
- [ ] Test di regressione delle feature dipendenti direttamente interessate.
- [ ] Test con filesystem/clock/processi/provider sostituiti da fixture o fake: nessun accesso esterno non deterministico.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Setup ripetibile e documentato.
- [ ] Nessun setting utente modificato implicitamente.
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
Implementa la feature F040 — VS Code Integration di MonthasDevMind.

CONTESTO
- Epic: E08 — Developer Experience
- Modulo primario: monthasdevmind.integrations.vscode
- Dipendenze funzionali: F038, F039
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
1. Fase 1: documentazione e generator di configurazione MCP workspace-local esclusa da Git se contiene path locali.
2. Comandi: start/check server, search, impact, analyze changes.
3. Path cross-platform e uso di `uv run`.
4. Health check chiaro senza avviare processi duplicati.
5. Diagnostic format compatibile con Problems quando possibile.
6. Nessuna modifica automatica di settings utente.
7. Estensione VS Code dedicata è fase successiva e richiede specifica separata.

TEST MINIMI
- Generator config Windows/Linux path.
- Config esistente non sovrascritta.
- Health check success/failure.
- Diagnostic mapping.
- Assenza riferimenti Sertor.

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

23/12/2026, fase 1. Il modulo `src/monthasdevmind/integrations/vscode.py` genera
la configurazione MCP stdio e sei task locali. Il README descrive installazione
esplicita, uso, limiti e disattivazione. Stato aggiornato in PIANO.md.
Il controllo locale verifica prerequisiti e configurazione senza avviare
processi. La verifica del server usa index_status sulla connessione esistente.
Analyze changes filtra quality sui percorsi Git tracciati modificati da HEAD.
Nessuna estensione dedicata o pubblicazione in questa fase.

Prove Linux nel contenitore Python 3.13 con Git, tutte con exit 0.

- `python -m pytest -q -p no:cacheprovider src/monthasdevmind/tests/test_vscode.py`
  ha superato 15 test, inclusi percorsi Windows simulati, mancata conferma,
  file preesistenti, symlink, stato locale, formato Problems e analisi parziale.
- `python -m pytest -q -p no:cacheprovider src/monthasdevmind/tests` ha dato
  3441 superati e 193 saltati.
- `ruff check src` e `ruff format --check src` superati, 214 file formattati.
- `git diff --cached --check` e `git status --short` verificati prima del commit.

Fuori dall'editor, prova con uv e sostituzione delle variabili in un workspace
Git con spazi. Cinque task di analisi con exit 0, tra cui una diagnostica
MDM003 su example.py alla riga 1. Initialize, ping, tools/list e le cinque
chiamate MCP hanno risposto. Sul progetto reale index_status ha restituito
291 file e impact ha confermato la dipendenza di _canonical_relative da
normalize_relative_path.

Nessuna prova grafica eseguita. Sul computer dell'autore verificare PATH,
espansione delle variabili, autorizzazione del server, avvio e arresto senza
duplicati, input dei task, selezione del file, apertura dalla vista Problems
e ripetizione su Windows. Revisione dell'autore in attesa.
