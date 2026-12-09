# F050 — Application Bootstrapper

> **Epic:** E09 — Specification-Driven Application Development
> **Stato atteso:** Da implementare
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

**Da implementare**. Da implementare per ultima in E09, dopo F023, F033 e F036 (vedi ordine nel [README E09](README.md)).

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
5. FR-5: scrittura atomica per file (file temporaneo + rename) con creazione esclusiva; se il file esiste, rifiuto, mai sovrascrittura.
6. FR-6: in caso di errore a metà, il workspace è lasciato così com'è con un elenco dei file scritti e l'esito `partial`; nessuna cancellazione automatica oltre ai file temporanei propri.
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
- Interruzione → `partial` con elenco dei file scritti.

### Sicurezza e privacy

- Path traversal, symlink, junction, nomi riservati Windows e confinamento nella destinazione: validati prima della scrittura e di nuovo all'apertura (stessa tecnica difensiva di [F004](../E01-repository-intelligence/F004-file-filtering-security.md); TOCTOU residuo da documentare come in F004).
- Contenuti derivati dalla specifica sono dato non fidato: mai usati come comandi, mai valutati come template eseguibile; il motore di template è sostituzione di segnaposto semplice, senza esecuzione di codice.
- Nessuna rete di default; nessuna installazione di pacchetti oltre l'allowlist approvata; nessun segreto generato.
- Audit append-only: piano, hash, grant (ID), destinazione, esiti.
- Nessun commit, push o merge da parte di F050.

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
- [ ] Interruzione simulata → `partial` con elenco corretto, nessuna cancellazione.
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

### Esito implementazione

Da compilare dopo l'implementazione con file modificati, decisioni, test, risultati, limiti residui e approvazione umana.
