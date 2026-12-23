# F037 — Pull Request Preparation

> **Epic:** E07 — Autonomous Development
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.autonomy.pr_preparation`
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-07

## 1. Obiettivo e risultato atteso

Preparare branch, commit e bozza di PR in modo supervisionato; nessun push o apertura PR senza grant specifico.

### Risultato osservabile

- PullRequestDraft con title, body, labels suggerite, commits, base/head, test evidence e rollback.

## 2. Stato, perimetro e dipendenze

### Stato

**Implementata nel perimetro locale 5B**. Vedere l’esito per le esclusioni.

### In scope

- Generare titolo/body deterministici e revisionabili.
- Commit locale richiede grant `git_commit`; push e create PR richiedono grant distinti.
- Mai force-push per default.
- Mai merge automatico.
- Body include scopo, modifiche, test, rischi, checklist e riferimenti.
- SCM gateway separa preparazione locale da side effect remoto.
- Dry-run produce comandi/payload senza eseguirli.

### Fuori scope

- Merge, auto-approval o deployment.

### Dipendenze

- [F033 — Isolated Workspace](F033-isolated-workspace.md)
- [F035 — Change Validation](F035-change-validation.md)
- [F036 — Human Approval Workflow](F036-human-approval-workflow.md)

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

- Workspace validato, proposal, validation report, approval grant e metadata repository.

### Comportamenti obbligatori

- Generare titolo/body deterministici e revisionabili.
- Commit locale richiede grant `git_commit`; push e create PR richiedono grant distinti.
- Mai force-push per default.
- Mai merge automatico.
- Body include scopo, modifiche, test, rischi, checklist e riferimenti.
- SCM gateway separa preparazione locale da side effect remoto.
- Dry-run produce comandi/payload senza eseguirli.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Modulo e componenti

- Modulo primario: `monthasdevmind.autonomy.pr_preparation`
- Componenti/API previsti: `PullRequestPreparer`, `PullRequestDraft`, `ScmWriteGateway`
- Le API pubbliche usano `pathlib.Path`, dataclass/enum e tipi di dominio invece di dizionari non tipizzati quando opportuno.
- I modelli serializzabili espongono una rappresentazione JSON-compatible versionata; i datetime sono UTC ISO-8601.
- Le dipendenze infrastrutturali sono iniettate tramite costruttore o factory per consentire test con fake.

### Contratto di output

- PullRequestDraft con title, body, labels suggerite, commits, base/head, test evidence e rollback.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Workspace dirty fuori proposal -> blocked.
- Validation blocker -> blocked.
- Grant errato/scaduto -> deny.
- Remote conflict/rate limit -> errore senza retry distruttivo.

- Le eccezioni di dominio devono conservare la causa tecnica tramite exception chaining, senza esporre segreti.
- Non usare `except Exception: pass`; ogni soppressione deve essere mirata, motivata e osservabile.
- Timeout, cancellation e indisponibilità devono avere stati distinti quando applicabili.

### Sicurezza e privacy

- Token minimo scope e solo secret store.
- Branch protetti.
- Nessun dato segreto in body/log.

- Applicare least privilege, validare i confini del repository e usare default conservativi.
- Non registrare contenuto integrale, prompt, token, chiavi, `.env` o dati potenzialmente sensibili.
- Le operazioni mutanti richiedono policy F023 e, quando previsto, approvazione F036.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [ ] Draft body.
- [ ] Dry-run.
- [ ] Commit/push/create con grant separati.
- [ ] Force-push negato.
- [ ] Validation blocker.
- [ ] Remote failure simulato.
- [ ] Test di regressione delle feature dipendenti direttamente interessate.
- [ ] Test con filesystem/clock/processi/provider sostituiti da fixture o fake: nessun accesso esterno non deterministico.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Senza grant non avviene alcun side effect Git/SCM.
- [ ] La bozza contiene tutte le evidenze di validazione.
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
Implementa la feature F037 — Pull Request Preparation di MonthasDevMind.

CONTESTO
- Epic: E07 — Autonomous Development
- Modulo primario: monthasdevmind.autonomy.pr_preparation
- Dipendenze funzionali: F033, F035, F036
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
1. Generare titolo/body deterministici e revisionabili.
2. Commit locale richiede grant `git_commit`; push e create PR richiedono grant distinti.
3. Mai force-push per default.
4. Mai merge automatico.
5. Body include scopo, modifiche, test, rischi, checklist e riferimenti.
6. SCM gateway separa preparazione locale da side effect remoto.
7. Dry-run produce comandi/payload senza eseguirli.

TEST MINIMI
- Draft body.
- Dry-run.
- Commit/push/create con grant separati.
- Force-push negato.
- Validation blocker.
- Remote failure simulato.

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

23/12/2026. La direzione 5B limita F037 al payload locale. Il comando
`autonomy prepare-pr` in cli_autonomy.py usa PullRequestPreparer,
PullRequestDraft e ScmWriteGateway in autonomy/pr_preparation.py.
Il README documenta uso e campi. PIANO.md indica il perimetro consegnato.

La raccomandazione deve essere ancora accettata. F036 deve confermare
l'approvazione attiva dell'ultimo giro per applicare le modifiche alla copia
di lavoro. Il comando controlla la corrispondenza con la sintesi approvata,
i nove controlli F035, ramo e base, indice e file del workspace F033.
Mantiene visibili controlli incerti e rischi. Riporta esiti dei test in ordine
di esecuzione, omettendo argomenti integrali, output e nonce.
Il permesso resta disponibile. Il ramo indicato è quello già isolato da F033.

Test Linux Python 3.13 con Git, rete disattivata, exit 0 per tutti i comandi.

- `python -m pytest -q -p no:cacheprovider src/monthasdevmind/tests/test_autonomy_cli.py -k prepare_pr`
  ha superato tre prove su repository Git temporanee. Coprono rifiuto senza
  approvazione, campi della bozza, ripetibilità, oscuramento, revoca e consumo,
  cambio ramo, validazione bloccata o incoerente, file aggiunti e modifiche
  prima e dopo lo staging. Durante il percorso positivo il test rifiuta socket
  Python e processi diversi da git rev-parse, symbolic-ref, status e diff.
- `python -m pytest -q -p no:cacheprovider src/monthasdevmind/tests` ha dato
  3468 superati e 193 saltati.
- `ruff check src`, `ruff format --check src` su 217 file e
  `git diff --cached --check` superati.

Nessuna modalità di scrittura SCM. Restano esclusi i flussi per concedere
commit, push e apertura remota, il force-push e le prove di errore remoto.
Il prodotto non espone tali azioni. Revisione finale e pubblicazione restano
alla persona. Nessun collaudo su Windows in questo giro.
