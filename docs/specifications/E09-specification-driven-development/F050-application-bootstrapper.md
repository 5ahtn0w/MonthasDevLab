# F050 — Application Bootstrapper

> **Epic:** E09 — Specification-Driven Application Development
> **Stato atteso:** IMPLEMENTED-CANDIDATE; NOT TESTED; NOT QUALIFIED (candidato F3 non committato)
> **Modulo primario:** `monthasdevmind.bootstrap`
> **Livello di autonomia massimo:** L2 (applicazione supervisionata)
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-09

## 1. Obiettivo e risultato atteso

Generare lo **scheletro iniziale** di una nuova applicazione (struttura di progetto, configurazione, test di fumo, documentazione di base) a partire da un'architettura approvata e da un piano di feature, scrivendo **solo in un workspace isolato** e **solo dopo un'approvazione umana** specifica.

### Obiettivi funzionali

- Produrre un `BootstrapPlan` (elenco di file e contenuti previsti) in modalità dry-run, senza scrivere nulla.
- Dopo approvazione, applicare il piano in un workspace isolato.
- Verificare lo scheletro generato (installazione, lint, test di fumo) tramite i servizi E07.
- Generare per ogni feature del piano una scheda e un test segnaposto marcati come non implementati.

### Risultato osservabile

- Dry-run: `BootstrapPlan` con file, hash dei contenuti, dipendenze dichiarate e rischi. Applicazione: `BootstrapResult` con file scritti, esiti di verifica e riferimento al workspace.

## 2. Stato, perimetro e dipendenze

### Stato

**IMPLEMENTED-CANDIDATE; NOT TESTED; NOT QUALIFIED** (candidato F3 non committato). Da implementare per ultima in E09, dopo F023, F033 e F036 (vedi ordine nel [README E09](README.md)).

### In scope

- Template di progetto Python 3.13 gestito con `uv` (`pyproject.toml`, layout `src/`, `tests/`, configurazione Ruff e pytest), con **zero dipendenze runtime** per default.
- Template per stili architetturali supportati da [F047](F047-architecture-designer.md); componenti → package e moduli vuoti con docstring.
- Generazione di test di fumo e di test segnaposto `skip` con motivo esplicito che rimanda al requisito.
- File di tracciabilità iniziali ([F049](F049-requirements-traceability.md)) come annotazioni.
- Dry-run, applicazione e verifica separati.

### Fuori scope

- Generazione di logica applicativa di feature (decisione D4 approvata: template deterministici in F050; agenti AI tramite E07, [F032](../E07-autonomous-development/F032-change-proposal-generator.md), con approvazione F036 prima di ogni modifica).
- Creazione di repository remoti, commit, push, PR (F037 con approvazione).
- Installazione di dipendenze esterne non presenti nell'allowlist approvata.
- Scrittura nel repository principale.

### Dipendenze

| Feature | Uso |
|---|---|
| [F047](F047-architecture-designer.md), [F048](F048-feature-planner.md) | Architettura `draft` approvata e piano di feature. |
| [F023 — Agent Execution Policies](../E04-agent-framework/F023-agent-execution-policies.md) | Autorizzazione di scrittura, allowlist dei comandi, limiti. |
| [F033 — Isolated Workspace](../E07-autonomous-development/F033-isolated-workspace.md) | Directory/worktree isolato; unica destinazione di scrittura. |
| [F034 — Automated Test Execution](../E07-autonomous-development/F034-automated-test-execution.md) | Esecuzione di installazione, lint e test di fumo nello scheletro. |
| [F036 — Human Approval Workflow](../E07-autonomous-development/F036-human-approval-workflow.md) | Grant legato a `plan_id`, hash del piano, azione e destinazione. |
| [F037 — Pull Request Preparation](../E07-autonomous-development/F037-pull-request-preparation.md) | Solo a valle: la pubblicazione non è eseguita da F050. |

### Vincoli trasversali

Principi del [README delle specifiche](../README.md) e convenzioni del [README E09](README.md). Questa è l'unica feature E09 che scrive su disco: si applica la regola L2.

## 3. Requisiti funzionali

### Input

- `ArchitectureProposal` (`draft`), `FeaturePlan` (`ready_for_review`), `BootstrapOptions` (`project_name`, `package_name`, `style`, `python_version="3.13"`, `include_ci: bool=False`), un `ApprovalGrant` (F036) per l'applicazione.

### Comportamenti obbligatori

1. FR-1: `plan()` è puro: non scrive, non esegue comandi, non accede alla rete; restituisce `BootstrapPlan` con `plan_hash`.
2. FR-2: `apply()` richiede un grant valido legato a `plan_hash`, azione `bootstrap.apply` e destinazione; senza grant, grant scaduto, già usato o con hash diverso → rifiuto (`approval_required`/`approval_invalid`). Nessuna approvazione implicita.
3. FR-3: la destinazione deve essere un workspace F033 vuoto o nuovo; destinazione non vuota, symlink, fuori dalla root consentita o coincidente col repository principale → rifiuto.
4. FR-4: ogni percorso da scrivere è calcolato con normalizzazione e verificato dentro la destinazione prima di scrivere; nomi ricavati dalla specifica sono sanificati (slug ASCII, whitelist di caratteri) e non possono contenere `..`, separatori, nomi riservati Windows o `.git`.
5. FR-5: scrittura per file con creazione esclusiva e **senza rinomina**. Il file temporaneo è creato in modo esclusivo nella cartella del file finale; il nome finale è reso visibile solo con un collegamento fisico (`os.link`) che fallisce se il nome esiste. Se il file esiste, rifiuto, mai sovrascrittura. Dove i collegamenti fisici non sono disponibili, la scrittura fallisce in modo chiuso con esito `io_error` e non scrive il file: nessun ripiego su rinomina.
6. FR-6: in caso di errore a metà, il workspace è lasciato così com'è con un elenco dei file confermati come pubblicati e l'esito `partial` restituito (comportamento corrente per gli errori gestiti); nessuna cancellazione automatica oltre ai file temporanei propri. **IMPLEMENTATO NEL CANDIDATO, NON COMMITTATO (NOT TESTED; NOT QUALIFIED):** un file la cui pubblicazione è indeterminata (collegamento avviato ma non concluso) non è incluso nell'elenco dei file scritti e sarà registrato nell'audit come `uncertain`. Questo è un esito indeterminato, non una prova che il file esista o non esista.
7. FR-7: i comandi di verifica (`uv sync`, `uv run pytest`, `uv run ruff check`) passano da F034/F023 con allowlist, senza `shell=True` e con timeout; `uv sync` richiede rete solo se il piano dichiara dipendenze e solo con esplicito consenso.
8. FR-8: il template non include Sertor, token, `.env`, percorsi locali o dipendenze non dichiarate.
9. FR-9: l'esito include elenco dei file con hash, esiti dei comandi con exit code e stato `applied`/`partial`/`failed`; mai "ok" senza esecuzione reale.

### Invarianti

- `plan()` ripetuto produce lo stesso `plan_hash`.
- Un grant vale per un solo piano e una sola applicazione.
- Il repository principale non è mai modificato.

## 4. Contratti tecnici

### Modulo e componenti

- `monthasdevmind.bootstrap`: `ApplicationBootstrapper`, `BootstrapPlan`, `PlannedFile`, `BootstrapResult`, `BootstrapOptions`, `BootstrapError`, `BootstrapReasonCode`, `ProjectTemplate` (Protocol), `TemplateRegistry`.

```python
@dataclass(frozen=True)
class PlannedFile:
    relative_path: str            # POSIX, validato
    content_sha256: str
    size_bytes: int
    purpose: str

@dataclass(frozen=True)
class BootstrapPlan:
    plan_hash: str
    files: tuple[PlannedFile, ...]
    declared_runtime_dependencies: tuple[str, ...]
    commands: tuple[tuple[str, ...], ...]     # argv, mai stringhe di shell
    risks: tuple[str, ...]
    schema_version: int = 1

@dataclass(frozen=True)
class BootstrapResult:
    status: str                    # "applied" | "partial" | "failed"
    written: tuple[PlannedFile, ...]
    command_results: tuple["CommandOutcome", ...]
    reason_code: str | None
    schema_version: int = 1

class ApplicationBootstrapper:
    def __init__(self, *, workspaces, approvals, executor, policy, templates=None) -> None: ...
    def plan(self, architecture: ArchitectureProposal, features: FeaturePlan,
             options: BootstrapOptions) -> BootstrapPlan: ...
    def render(self, plan: BootstrapPlan, ...) -> Mapping[str, str]: ...
    def apply(self, plan: BootstrapPlan, grant: "ApprovalGrant", destination: Path) -> BootstrapResult: ...
```

- `workspaces`, `approvals`, `executor`, `policy` sono interfacce iniettate compatibili con F033, F036, F034 e F023; con fake nei test.
- `BootstrapReasonCode`: `approval_required`, `approval_invalid`, `destination_not_empty`, `destination_unsafe`, `path_rejected`, `file_exists`, `policy_denied`, `command_failed`, `io_error`.

### Contratto di output

- Piano e risultato JSON-compatible; il contenuto dei file è ricostruibile da `render()` e verificabile con l'hash.

### Compatibilità

- Nessuna modifica a F033/F034/F036; se la loro API reale differisce, adattare tramite un adapter documentato.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Fail-closed: qualunque controllo di policy, grant o percorso non verificabile nega l'operazione.
- Un comando di verifica fallito non cancella lo scheletro; il risultato è `failed` con exit code e output troncato e redatto.
- Distinzione: un errore gestito (`BootstrapError`) restituisce un `BootstrapResult` con esito `partial` (comportamento corrente).
- Interruzione propagata (`KeyboardInterrupt`, `SystemExit`, `GeneratorExit`): l'eccezione è rilanciata senza modifiche e `apply()` non restituisce alcun `BootstrapResult`. Il `partial` nel registro di audit, con motivo `interrupted`, è best-effort, con i file confermati in `written`. **IMPLEMENTATO NEL CANDIDATO (non committato; NOT TESTED):** l'elenco dei file indeterminati in `uncertain`. Le altre sottoclassi di `BaseException` non gestite seguono il comportamento di compatibilità esistente (catch-all, motivo `interrupted`); questa non è una classificazione semantica esaustiva.
- Errore non previsto (`Exception` non gestita, per esempio `MemoryError`): l'eccezione è rilanciata senza modifiche. Decisione DM-4 **APPROVED BY OWNER, ARCHITECTURE ONLY** (opzione C, CHANGE-REGISTER, CONV-B0-C-D2-F3-STATE-DEC-03): il motivo di audit è `null` con campo additivo `error_type` contenente il nome della classe; nessun nuovo `BootstrapReasonCode`. ARCHITECTURE-ONLY, DEFERRED: decisione approvata (DM-4 opzione C), non implementata nel candidato; comportamento corrente: catch-all di compatibilità `interrupted`. NOT TESTED; NOT QUALIFIED.
- Il registro di audit è best-effort: può mancare dopo un arresto improvviso o dopo un errore del registro. In quest'ultimo caso l'esito è `failed` con `audit_failed`.

### Sicurezza e privacy

- Path traversal, symlink, junction, nomi riservati Windows e confinamento nella destinazione: validati prima della scrittura e di nuovo all'apertura (stessa tecnica difensiva di [F004](../E01-repository-intelligence/F004-file-filtering-security.md); TOCTOU residuo da documentare come in F004).
- Contenuti derivati dalla specifica sono dato non fidato: mai usati come comandi, mai valutati come template eseguibile; il motore di template è sostituzione di segnaposto semplice, senza esecuzione di codice.
- Nessuna rete di default; nessuna installazione di pacchetti oltre l'allowlist approvata; nessun segreto generato.
- Audit append-only: piano, hash, grant (ID), destinazione, esiti.
- Nessun commit, push o merge da parte di F050.
- Registro di audit: file JSON Lines in sola aggiunta nella directory di stato (`bootstrap-audit.jsonl`), scritto con apertura in aggiunta per ogni riga. Non ha un numero di versione di schema: le modifiche ammesse sono solo aggiuntive (nuove chiavi opzionali); una chiave non viene rimossa né ridefinita. Il campo `uncertain` è **IMPLEMENTATO NEL CANDIDATO (non committato; NOT TESTED)**. Il registro non garantisce la completezza: può mancare dopo un arresto improvviso o un errore del registro.
- Durabilità: il bootstrap non esegue `fsync` né sui file scritti né sul registro. Non è qualificata alcuna garanzia di durabilità dopo perdita di alimentazione o arresto del sistema. Dopo un arresto, i file pubblicati possono risultare mancanti, presenti senza essere nel registro, o accompagnati da temporanei residui. Il riutilizzo della destinazione richiede una verifica manuale.

## 6. Piano di test

### Test unitari

- [ ] `plan()` puro e deterministico; `plan_hash` stabile.
- [ ] Sanificazione dei nomi: `..`, `/`, `\`, `CON`, `NUL`, Unicode ambiguo, nomi molto lunghi.
- [ ] Rifiuto senza grant, grant scaduto/riutilizzato/hash diverso.
- [ ] Destinazione non vuota, symlink, repository principale.
- [ ] Creazione esclusiva: file esistente → rifiuto.
- [ ] Template senza riferimenti a Sertor, `.env` o percorsi locali (test sul contenuto renderizzato).

### Test di integrazione

- [ ] Applicazione in `tmp_path` con fake F033/F036: struttura attesa, hash coincidenti col piano.
- [ ] Interruzione simulata durante la chiamata di collegamento → eccezione rilanciata; nel registro il file compare in `uncertain`, non in `written` (test presente nel candidato; NOT TESTED).
- [ ] Interruzione simulata dopo una pubblicazione confermata → nel registro il file compare in `written`; nessuna cancellazione (test presente nel candidato; NOT TESTED).
- [ ] Verifica con executor fake: `pytest` e `ruff` simulati; esito `failed` propagato.
- [ ] Nessuna scrittura fuori dalla destinazione (confronto dell'albero del repository di test prima/dopo).
- [ ] Scheletro risultante installabile in un test marcato `slow` (opzionale, saltato se `uv` o rete assenti, con motivo riportato).
- [ ] Idempotenza del piano e rifiuto della seconda applicazione sulla stessa destinazione.

### Qualità dei test

- `tmp_path`, fake di workspace, approvazioni ed executor; nessuna rete; skip solo con motivo esplicito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Nessuna scrittura senza grant valido specifico del piano.
- [ ] Nessuna scrittura fuori dal workspace isolato e nessuna sovrascrittura.
- [ ] Il dry-run non ha side effect (verificato).
- [ ] Gli esiti dichiarati corrispondono a comandi realmente eseguiti.
- [ ] Il template generato non contiene Sertor, segreti né dipendenze runtime non dichiarate.
- [ ] pytest e Ruff passano.

### Definition of Done

- [ ] Perimetro rispettato (solo scheletro).
- [ ] Test nuovi e di regressione verdi; Ruff senza errori.
- [ ] Limiti residui (TOCTOU, reparse point, hard link) documentati.
- [ ] Nessun file generato nel commit; nessun commit/push senza approvazione di Hervé.

## 8. Verifiche obbligatorie

```powershell
uv run pytest -q
uv run ruff check src
uv run ruff format --check src
git status --short
git diff --check
```

Riportare exit code e limiti della verifica; dichiarare i test saltati e il motivo.

## 9. Prompt operativo per GitHub Copilot Agent

```text
Implementa la feature F050 — Application Bootstrapper di MonthasDevMind.

CONTESTO
- Epic: E09; modulo primario: monthasdevmind.bootstrap; livello di autonomia massimo L2
- Dipendenze: F047, F048 (obbligatorie); F023, F033, F034, F036 tramite interfacce reali o adapter
- Python 3.13, uv, pytest, Ruff. Nessuna nuova dipendenza. Indipendenza da Sertor.

PRIMA DI MODIFICARE
1. Ispeziona il repository; verifica che F023, F033, F034, F036 esistano. Se mancano, FERMATI e riferisci:
   non implementare scritture senza approvazione e isolamento.
2. Presenta un piano con rischi.

REQUISITI
1. plan() puro (dry-run), plan_hash deterministico.
2. apply() solo con grant F036 legato a piano, azione e destinazione; fail-closed.
3. Scrittura solo in workspace isolato vuoto, creazione esclusiva, atomica, percorsi sanificati.
4. Verifica via executor con allowlist, senza shell=True; esiti reali.
5. Template senza Sertor, segreti o percorsi locali; nessuna rete di default.
6. Stati applied/partial/failed osservabili.

TEST MINIMI
- Quelli della sezione 6.

REGOLE
- Solo questa feature; standard library; nessun commit, push o merge; nessuna scrittura nel repository principale.

VERIFICA
pytest, ruff check, ruff format --check, git diff --check, git status --short con exit code.
Fermati per revisione umana.
```

## 10. Registro di revisione

| Data | Versione | Stato | Note |
|---|---:|---|---|
| 2026-12-09 | 1.0 | Specifica completa | Requisiti, contratti, test, sicurezza e prompt operativo definiti. |
| 2026-12-23 | 1.0 | Implementata in parte, in attesa di revisione | Criteri di accettazione coperti; manca l'aggancio a F036, F033, F034 e F023. Vedi «Esito implementazione». |
| 2026-12-26 | 1.0 | Allineamento documentale (CONV-B0-C-D2-F3-SPEC-01) | Chiariti pubblicazione con `os.link` senza rinomina, fallimento chiuso senza collegamenti, stati privati per file, nessuna garanzia di esattamente una volta, interruzione come eccezione rilanciata, registro best-effort, durabilità senza `fsync`. Il candidato F3 modifica codice e test nel worktree, non committati; le modifiche descritte sono implementate nel candidato. NOT TESTED; NOT QUALIFIED. |

### Esito implementazione

**Stato:** implementata in parte il 2026-12-23, in attesa di revisione dell'autore. I criteri di accettazione della sezione 7 sono coperti e provati; **resta fuori l'aggancio alle funzionalità di E07 e a F023** che i requisiti FR-2, FR-3 e FR-7 nominano (dettaglio nei limiti). Per questo non è dichiarata fatta.

**File:** `src/monthasdevmind/bootstrap/` (`bootstrapper.py`, senza processi né rete; `executor.py`, l'unico punto che avvia un comando), comando `specs bootstrap` in `cli_specs.py`. Test: `tests/test_specs_bootstrap.py` (79) e `tests/test_specs_cli_s3.py`.

**Come funziona.** `plan()` è puro: da architettura e piano di funzionalità calcola l'elenco dei file con dimensione e hash, i comandi di verifica, i rischi e un `plan_hash` che cambia se cambia una qualunque di queste cose. `apply()` scrive solo dopo, in quest'ordine: consenso della politica, permesso presente, destinazione sicura, contenuti uguali agli hash del piano, permesso valido per quel piano, quell'azione e quella destinazione, consumo del permesso. Lo scheletro è un progetto Python gestito con `uv`: `pyproject.toml` senza dipendenze di esecuzione, un pacchetto vuoto per componente con i requisiti come commenti `# req:`, un test di fumo, un test segnaposto saltato per funzionalità, le schede delle funzionalità e l'architettura in `docs/`.

**Dalla riga di comando.** `specs bootstrap --name NOME` mostra l'anteprima e non scrive. Per scrivere servono insieme `--write`, `--destination DIR` e `--approve` con l'hash del piano visto in anteprima: se nel frattempo la specifica cambia, l'hash non vale più. `--verify` avvia i comandi di verifica nello scheletro, sempre senza rete. Ogni scrittura lascia una riga in un registro in sola aggiunta nella directory di stato.

**Decisioni prese durante l'implementazione, da confermare:**

1. **Permesso, destinazione, politica ed esecutore sono interfacce iniettate**, con un'implementazione locale ciascuna: registro dei permessi in memoria (uso singolo, scadenza a cinque minuti, legato a piano, azione e destinazione), guardia della destinazione, politica che nega tutto finché non le si dice altro, esecutore senza shell. Senza registro dei permessi o senza guardia, `apply()` rifiuta.
2. **Dalla riga di comando l'approvazione è l'hash scritto a mano da chi lancia il comando.** È esplicita e legata al piano, ma non è un'approvazione di F036: vedi i limiti.
3. **La destinazione** deve essere assoluta, dentro la cartella che la contiene, nuova o vuota, non essere né attraversare un collegamento simbolico, e non stare dentro il repository analizzato o la cartella delle specifiche, né contenerli.
4. **Scrittura.** Ogni file passa per questi passi, senza rinomina in nessun punto:
   - *Creazione esclusiva:* il file temporaneo è creato in modo esclusivo nella cartella del file finale; il controllo di esistenza preliminare non è una garanzia.
   - *Pubblicazione:* `os.link(temporaneo, finale)`. È l'unico meccanismo di pubblicazione.
   - *Stati privati per file* (**IMPLEMENTATO NEL CANDIDATO (non committato; NOT TESTED)**: `_PublicationSlot` per file, solo nel processo, non esposto come API): `NOT_PUBLISHED` (il collegamento non è stato avviato, oppure è fallito con un errore del sistema operativo, incluso `file_exists`); `PUBLICATION_UNCERTAIN` (il collegamento è stato avviato e non è tornato né è fallito con un errore del sistema operativo, per esempio per un'interruzione durante la chiamata); `PUBLISHED_RECORDED` (il collegamento è tornato senza errore).
   - *Nessuna sovrascrittura:* se il nome finale esiste, il collegamento fallisce con `FileExistsError`, il file è `NOT_PUBLISHED` con esito `file_exists`, e il file esistente non viene toccato.
   - *Invariante obbligatoria:* nessuna sovrascrittura di un file esistente. L'atomicità del collegamento tra filesystem diversi e la qualificazione nativa restano NOT VERIFIED (G-02); questa specifica non dichiara validazione universale.
   - *Collegamenti non disponibili:* un errore del sistema operativo diverso da `FileExistsError` dà esito `io_error` per quel file. La scrittura fallisce in modo chiuso e il file non è scritto.
   - *Pulizia del temporaneo:* il temporaneo è rimosso dopo il collegamento, in ogni percorso gestito. Se la rimozione fallisce dopo una pubblicazione confermata, il file resta confermato, l'esito è `partial` con `io_error`, e il nome del temporaneo è allegato come diagnostica interna all'eccezione sollevata da `_write_exclusive`, non garantita nel `BootstrapResult` né nel record di audit pubblico. Il temporaneo residuo è rimosso dall'operatore.
   - *Nessuna garanzia di esattamente una volta:* ogni file è registrato al più una volta come confermato. Un file in stato indeterminato può essere o non essere sul disco, e non c'è una garanzia di esito unico attraverso un'interruzione.
   Un errore a metà dà `partial` con l'elenco dei file confermati. Non viene cancellato nulla tranne il temporaneo proprio.
5. **I nomi ricavati dalla specifica** passano da una sola funzione: ASCII minuscolo, lettere, cifre e trattino basso, mai vuoti, mai una parola riservata di Python o un nome riservato di Windows, mai `.git`, al massimo 40 caratteri. Ogni percorso è ricontrollato prima del piano e prima della scrittura.
6. **Il test segnaposto non porta l'annotazione `# req:`**: elenca i requisiti nel motivo del salto. Un test saltato annotato farebbe risultare «testato» un requisito che non lo è.
7. **`uv sync` compare fra i comandi solo se il piano dichiara dipendenze di esecuzione**, e parte solo con il consenso alla rete sia della politica sia della chiamata. Il modello fornito non ne dichiara, e la riga di comando non offre il consenso alla rete.
8. **Il file di integrazione continua** si genera solo con `--ci`.

**Prova su dati reali:** `specs bootstrap` sulle 58 schede di questa repository: anteprima di 170 file (55 pacchetti, 56 test, 56 documenti), piano dichiarato parziale perché l'ingresso lo è, nulla scritto. Rifiutati senza scrivere: scrittura senza destinazione, senza approvazione, con approvazione di un altro piano, destinazione dentro il repository e dentro la cartella delle specifiche. Con l'hash giusto: 170 file in una cartella nuova, il repository analizzato intatto. Nello scheletro, avviati davvero: `pytest` 55 passati e 55 saltati, `ruff check` e `ruff format --check` puliti. Seconda scrittura sulla stessa cartella: rifiutata. Questa prova ha trovato un difetto, corretto: i test segnaposto con il motivo lungo non passavano il formattatore.

**Guardie storiche provate nei due versi** (2026-12-23, tolte dal codice una alla volta, i test falliscono): scrittura senza consenso della politica e senza permesso; permesso riusato, scaduto, di un altro piano; esito del registro ignorato; destinazione fuori dalla radice, attraverso un collegamento, dentro il repository, non vuota; contenuti diversi dal piano; file comparso durante la scrittura; cartella scambiata con un collegamento; comando e rete senza consenso; esito dichiarato senza esecutore; dalla riga di comando, approvazione senza scrittura, scrittura senza approvazione, approvazione di un altro piano, repository non protetto. Due guardie sono doppie per costruzione e toglierne una sola non cambia l'esito: il primo controllo «il file esiste» (lo ripete la creazione del nome finale) e la politica della riga di comando (senza `--write` la scrittura non è nemmeno chiamata).

**Guardie presenti come test nel candidato (non eseguiti in questo batch):** collegamento fisico non disponibile rifiutato in modo chiuso, senza rinomina. **NOT TESTED** in questo batch. File comparso prima del collegamento non sovrascritto: test presente nel sorgente di lavoro, non rieseguito in questo batch. La guardia storica «ripiego senza ricontrollo» riguardava la rinomina, oggi rimossa.

**Limiti residui, dichiarati:**

- **Il permesso non è un `ApprovalGrant` di F036.** Il servizio di approvazione oggi accetta una sola azione, l'applicazione di una proposta di modifica su un albero di lavoro git, e lega il permesso a un commit di base che un progetto nuovo non ha. Per usarlo serve aggiungere l'azione `bootstrap.apply` a F036: è una modifica a E07, fuori da questo anello. L'interfaccia `GrantVerifier` è il punto d'innesto.
- **La destinazione non è uno spazio di lavoro di F033**, che crea alberi di lavoro di un repository esistente. La guardia locale applica le stesse regole di confinamento.
- **I comandi di verifica non passano da F034 né da F023.** F034 richiede un albero di lavoro git. L'esecutore locale non usa la shell, ha un tempo massimo, un ambiente ridotto e avvia solo i comandi scritti nel piano, ma la lista dei comandi ammessi di F034 e la politica di rete di F023 non sono consultate; l'assenza di rete è chiesta a `uv` con una variabile d'ambiente, non imposta dal sistema.
- **`uv` non è presente nell'ambiente di prova**: i comandi `uv run …` del piano sono provati con un esecutore finto e, sullo scheletro vero, con `python -m pytest` e `python -m ruff`. Con `--verify` e senza `uv` l'esito è `error` con motivo `command_not_found`, mai un successo.
- **Fra il controllo e la scrittura resta una finestra** in cui un altro processo può scambiare una cartella con un collegamento: il secondo controllo al momento della scrittura la restringe, non la chiude. Le giunzioni e i punti di analisi di Windows non sono provati (i test sui collegamenti simbolici sono saltati su Windows). Un collegamento fisico creato da altri verso un file dello scheletro non è rilevato.
- Solo lo stile a strati cambia la disposizione delle cartelle; gli altri stili di F047 danno un pacchetto per componente.
- Le schede delle funzionalità e il documento di architettura riportano il testo della specifica, ripulito dai segreti riconoscibili: quello che la specifica nomina compare nello scheletro.

**Verifiche storiche del 2026-12-23** (contenitore `python:3.13-slim` senza rete, pytest 9 e Ruff). Storiche: non rieseguite in questo allineamento, non sono evidenza di qualificazione attuale, e i conteggi possono non corrispondere al codice corrente.

| Comando | Esito |
|---|---|
| `pytest -q` (suite intera) | exit 0: 3981 passati, 193 saltati (gli stessi saltati di prima della modifica) |
| `ruff check src` | exit 0 |
| `ruff format --check src` | exit 0, 252 file già formattati |

**Revisione indipendente del 2026-12-23.** Una revisione ostile, fatta da chi non ha scritto il codice, ha riprodotto 13 difetti (3 gravi, 6 medi, 4 lievi). Corretti 12, ciascuno con un test nei due versi:

- il permesso vale per il contenuto del piano: `apply()` e `verify()` ricalcolano l'hash e rifiutano con `plan_mismatch` un piano alterato dopo il calcolo;
- `verify()` avvia comandi solo su uno scheletro scritto dalla stessa istanza con quel permesso; un esito costruito a mano è rifiutato;
- il repository analizzato è protetto anche senza cartella `.git`, insieme all'albero git che lo contiene;
- nessun collegamento simbolico è ammesso in alcun punto del percorso della destinazione;
- identificativi di componenti, funzionalità e requisiti sono accettati solo in forma di identificativo, quindi un oggetto costruito a mano non porta codice nei file generati;
- nomi resi uguali dalla pulizia non fanno più sparire un componente;
- l'uscita non UTF-8 di un comando non interrompe la verifica; allo scadere del tempo si ferma l'intero gruppo di processi (su Windows il solo processo avviato);
- un'interruzione a metà scrittura lascia la riga `partial` nel registro; un registro che non risponde a fine scrittura dà esito `failed` con `audit_failed` e l'elenco dei file scritti;
- la directory di stato è rifiutata dentro specifiche, repository e destinazione, e nasce solo dopo che i controlli sono passati;
- `--approve` prende un codice legato a piano e destinazione, mostrato dall'anteprima fatta con `--destination`; l'hash del piano da solo non basta più;
- un nome di pacchetto uguale a un modulo della libreria standard o a uno strumento di prova è rifiutato.

Resta aperto un difetto lieve: token e credenziali in forme che il riconoscitore comune di segreti non conosce (token GitLab e npm, URL con password, blocchi PEM) restano in chiaro nei testi copiati dalla specifica. La correzione appartiene al riconoscitore comune, non a questa funzionalità. Il codice di approvazione non ha scadenza: vale finché piano e destinazione non cambiano.

Verifica dopo le correzioni: suite intera 4040 passati e 193 saltati, `ruff check` e `ruff format --check` puliti; gli script della revisione rilanciati uno per uno sul codice corretto.

**Approvazione umana:** in attesa. Il lavoro è in commit locali su un ramo di lavoro; nessun push.
