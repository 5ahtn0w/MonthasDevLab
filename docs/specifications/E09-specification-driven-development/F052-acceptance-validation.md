# F052 — Acceptance Validation

> **Epic:** E09 — Specification-Driven Application Development
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.acceptance`
> **Livello di autonomia massimo:** L1 (proposta; la conferma finale è umana)
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-09

## 1. Obiettivo e risultato atteso

Valutare se un'implementazione soddisfa i requisiti e i criteri di accettazione, combinando evidenze **reali** (esiti di test eseguiti, controlli statici, tracciabilità) e producendo un verdetto per requisito, mai un verdetto globale non motivato. La decisione finale di accettazione resta umana.

### Obiettivi funzionali

- Associare a ogni criterio di accettazione le evidenze disponibili (test eseguiti con esito, hash del sorgente, data).
- Calcolare lo stato per requisito: `satisfied`, `not_satisfied`, `partially_satisfied`, `unverified`, `stale_evidence`.
- Produrre un `AcceptanceReport` con le lacune e le verifiche mancanti.
- Preparare, ma non emettere, la richiesta di approvazione umana.

### Risultato osservabile

- Un `AcceptanceReport` con verdetti per requisito, evidenze citate, conteggi per stato e un `release_readiness` consultivo (`not_ready` | `ready_for_review`), mai `accepted`.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**.

### In scope

- Raccolta di evidenze da tracciabilità ([F049](F049-requirements-traceability.md)), esecuzioni di test ([F034](../E07-autonomous-development/F034-automated-test-execution.md)) e validazioni di modifica ([F035](../E07-autonomous-development/F035-change-validation.md)).
- Regola di soddisfacimento: un requisito è `satisfied` solo se tutti i suoi criteri di accettazione hanno almeno un'evidenza `passed` con hash di sorgente corrente e nessuna evidenza `failed` non risolta.
- Requisiti senza criteri di accettazione → `unverified` (mai `satisfied`).
- Evidenze con hash diverso dal sorgente corrente → `stale_evidence`.
- Preparazione di una `ApprovalRequest` per F036 contenente il report; l'emissione della decisione resta umana.

### Fuori scope

- Esecuzione dei test (F034) e verifica delle modifiche (F035): F052 consuma i loro risultati.
- Dimostrare che un test copra semanticamente un criterio oltre il link dichiarato/verificato.
- Accettazione o rilascio automatico.

### Dipendenze

| Feature | Uso |
|---|---|
| [F045](F045-requirements-extractor.md) | Requisiti e criteri di accettazione (`kind="acceptance_criterion"`). |
| [F049](F049-requirements-traceability.md) | Link `verified`/`declared`, stato `stale`. |
| [F034 — Automated Test Execution](../E07-autonomous-development/F034-automated-test-execution.md) | Esiti di test con exit code. |
| [F035 — Change Validation](../E07-autonomous-development/F035-change-validation.md) | Esiti di validazione (lint, regressione) come evidenza. |
| [F036 — Human Approval Workflow](../E07-autonomous-development/F036-human-approval-workflow.md) | Destinazione della richiesta di approvazione; decisione umana. |

### Vincoli trasversali

Principi del [README delle specifiche](../README.md) e convenzioni del [README E09](README.md).

## 3. Requisiti funzionali

### Input

- `RequirementSet`, `TraceabilityMatrix`, `EvidenceBundle` (esiti test e validazioni con hash di sorgente, exit code, durata, ambiente), `AcceptanceOptions` (`require_acceptance_criteria: bool=True`, `max_evidence_age`: `timedelta | None`).

### Comportamenti obbligatori

1. FR-1: ogni evidenza ha `evidence_id`, `kind` (`test`, `lint`, `validation`), `status` (`passed`, `failed`, `skipped`, `error`, `unknown`), `source_sha256`, `executed_at` (UTC), `command_exit_code` e riferimento al test/comando.
2. FR-2: `skipped`, `error` e `unknown` non equivalgono a `passed`: un criterio coperto solo da evidenze skipped è `unverified`.
3. FR-3: un requisito è `satisfied` solo quando ogni criterio ha ≥ 1 evidenza `passed` con hash corrente e nessuna `failed`; se alcuni criteri sono soddisfatti e altri no → `partially_satisfied`; se esiste `failed` → `not_satisfied`.
4. FR-4: le evidenze con `source_sha256` diverso dal corrente sono `stale` e non contano come soddisfacimento; un'evidenza più vecchia di `max_evidence_age` è `stale`.
5. FR-5: i collegamenti `inferred` non costituiscono evidenza di soddisfacimento; sono riportati come "candidati da confermare".
6. FR-6: se l'`EvidenceBundle` è incompleto o mancante, i requisiti interessati sono `unverified` e il report è `complete=False`.
7. FR-7: `release_readiness="ready_for_review"` solo se: report completo, nessun `not_satisfied`, nessun `unverified`, nessun `stale_evidence`; altrimenti `not_ready` con motivi elencati. Non esiste lo stato `accepted`.
8. FR-8: `prepare_approval_request(report)` produce un oggetto per F036 con hash del report, requisiti non soddisfatti e rischi; non registra alcuna decisione.
9. FR-9: ordinamento deterministico per stato, poi ID requisito.

### Invarianti

- Nessun verdetto positivo senza evidenza `passed` reale e corrente.
- Il report indica sempre il commit/hash di sorgente e l'ambiente delle evidenze.
- Il risultato su una piattaforma non è esteso ad altre (`environment` incluso nelle evidenze).

## 4. Contratti tecnici

### Modulo e componenti

- `monthasdevmind.acceptance`: `AcceptanceValidator`, `AcceptanceReport`, `RequirementVerdict`, `Evidence`, `EvidenceBundle`, `VerdictStatus`, `AcceptanceOptions`, `AcceptanceError`.

```python
class VerdictStatus(StrEnum):
    SATISFIED = "satisfied"; NOT_SATISFIED = "not_satisfied"
    PARTIALLY_SATISFIED = "partially_satisfied"; UNVERIFIED = "unverified"
    STALE_EVIDENCE = "stale_evidence"

@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    kind: str
    status: str
    source_sha256: str
    executed_at: datetime
    command_exit_code: int | None
    reference: str
    environment: str                 # es. "windows-py3.13"

@dataclass(frozen=True)
class RequirementVerdict:
    requirement_id: str
    status: VerdictStatus
    evidence_ids: tuple[str, ...]
    reasons: tuple[str, ...]
    candidates_to_confirm: tuple[str, ...] = ()

@dataclass(frozen=True)
class AcceptanceReport:
    verdicts: tuple[RequirementVerdict, ...]
    counts: Mapping[str, int]
    release_readiness: str           # "not_ready" | "ready_for_review"
    readiness_reasons: tuple[str, ...]
    source_sha256: str
    complete: bool
    schema_version: int = 1

class AcceptanceValidator:
    def __init__(self, options: AcceptanceOptions | None = None, *, clock=None) -> None: ...
    def validate(self, requirements: RequirementSet, matrix: TraceabilityMatrix,
                 evidence: EvidenceBundle, *, current_source_sha256: str) -> AcceptanceReport: ...
    def prepare_approval_request(self, report: AcceptanceReport) -> "ApprovalRequest": ...
```

- `clock` iniettabile; `ApprovalRequest` è il tipo di F036 (o un adapter).

### Contratto di output

- `AcceptanceReport` JSON-compatible; Markdown derivato.

### Compatibilità

- Nessuna modifica a F034/F035/F036; i loro risultati sono letti tramite adapter.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- `EvidenceBundle` assente o con schema incompatibile → `AcceptanceError` o report `unverified` secondo il caso, sempre con `complete=False`.
- Evidenze contraddittorie sullo stesso criterio (passed e failed): prevale `failed`, con motivo esplicito.
- Hash sorgente corrente mancante → rifiuto (`current_source_unknown`): nessuna validazione senza riferimento.

### Sicurezza e privacy

- Nessuna esecuzione di test o comandi da parte di F052; nessun accesso a rete.
- Le evidenze sono dati e non contengono output integrale dei test: solo esito, exit code e riferimento; output eventuale troncato e redatto.
- Il report non può autorizzare rilascio, merge o pubblicazione: l'approvazione passa da F036 con decisione umana; nessuna approvazione implicita da timeout.
- Il verdetto dichiara l'ambiente delle evidenze: un esito Windows non è un esito Linux.

## 6. Piano di test

### Test unitari

- [ ] Tutti i rami di stato (`satisfied`, `not_satisfied`, `partially_satisfied`, `unverified`, `stale_evidence`).
- [ ] `skipped`/`error`/`unknown` mai trattati come `passed`.
- [ ] Hash diverso → `stale_evidence`; `max_evidence_age`.
- [ ] Link `inferred` non conta; `candidates_to_confirm` popolato.
- [ ] Evidenze contraddittorie: prevale `failed`.
- [ ] `release_readiness` solo `ready_for_review`/`not_ready`; mai `accepted`.

### Test di integrazione

- [ ] F044 → F045 → F049 + evidenze fake: report completo con verdetti attesi.
- [ ] Modifica del sorgente (hash) dopo i test → tutti i verdetti coinvolti `stale_evidence`.
- [ ] Bundle incompleto → `complete=False` e `not_ready`.
- [ ] `prepare_approval_request` con fake F036: nessuna decisione registrata.
- [ ] Idempotenza con clock fake.
- [ ] Ambiente delle evidenze riportato nel report.

### Qualità dei test

- Clock ed evidenze fake; asserzioni su stato, motivi e `complete`.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Nessun requisito è `satisfied` senza evidenza `passed` corrente per ogni criterio.
- [ ] Evidenze obsolete, skipped, error o inferred non producono verdetti positivi.
- [ ] `accepted` non esiste: la decisione è umana tramite F036.
- [ ] Il report dichiara hash di sorgente e ambiente.
- [ ] pytest e Ruff passano; nessun riferimento a Sertor.

### Definition of Done

- [ ] Perimetro rispettato (consumo di evidenze, nessuna esecuzione).
- [ ] Test nuovi e di regressione verdi; Ruff senza errori.
- [ ] Regole di verdetto documentate con esempi.
- [ ] Nessun file generato nel commit; nessun commit/push senza approvazione.

## 8. Verifiche obbligatorie

```powershell
uv run pytest -q
uv run ruff check src
uv run ruff format --check src
git status --short
git diff --check
```

Riportare exit code e limiti della verifica.

## 9. Prompt operativo per GitHub Copilot Agent

```text
Implementa la feature F052 — Acceptance Validation di MonthasDevMind.

CONTESTO
- Epic: E09; modulo primario: monthasdevmind.acceptance
- Dipendenze: F045, F049 (obbligatorie); F034, F035, F036 tramite adapter
- Python 3.13, uv, pytest, Ruff. Nessuna nuova dipendenza. Indipendenza da Sertor.

PRIMA DI MODIFICARE
1. Ispeziona il repository; verifica F045, F049 e le API reali di F034/F035/F036. Se mancano, usa adapter e riferisci.
2. Presenta un piano breve.

REQUISITI
1. Verdetti per requisito con le regole della sezione 3; nessun verdetto positivo senza evidenza passed corrente.
2. skipped/error/unknown/inferred non contano; evidenze obsolete → stale_evidence.
3. release_readiness consultivo; nessuno stato "accepted".
4. prepare_approval_request senza registrare decisioni.
5. Report con hash di sorgente e ambiente.

TEST MINIMI
- Quelli della sezione 6.

REGOLE
- Solo questa feature; standard library; nessuna rete; non eseguire test o comandi.

VERIFICA
pytest, ruff check, ruff format --check, git diff --check, git status --short con exit code.
Non eseguire commit, push o merge. Fermati per revisione umana.
```

## 10. Registro di revisione

| Data | Versione | Stato | Note |
|---|---:|---|---|
| 2026-12-09 | 1.0 | Specifica completa | Requisiti, contratti, test, sicurezza e prompt operativo definiti. |
| 2026-12-23 | 1.0 | Implementata, in attesa di revisione | Vedi «Esito implementazione». |

### Esito implementazione

**Stato:** implementata il 2026-12-23, in attesa di revisione dell'autore.

**File:** `src/monthasdevmind/acceptance/` (`validator.py`), `same_test` spostata in `traceability/service.py` perché la usano sia `specs trace` sia l'accettazione, comando `specs accept --evidence FILE` in `cli_specs.py`. Test: `tests/test_specs_acceptance.py` (33) e `tests/test_specs_cli_s3.py`.

**Come funziona.** Il validatore non avvia nulla: riceve requisiti, matrice e prove, e dà un verdetto per ogni requisito che non sia a sua volta un criterio di accettazione. Contano solo i criteri legati al requisito in modo dichiarato; un criterio è provato da un test solo se il collegamento criterio-test è dichiarato o verificato e non obsoleto. Una prova è corrente se porta lo stesso hash dei sorgenti di adesso e non supera l'età massima.

**Regole di verdetto, con esempi:**

| Situazione | Verdetto |
|---|---|
| Due criteri, due test passati sui sorgenti di adesso | `satisfied` |
| Due criteri, uno passato e l'altro senza prova | `partially_satisfied` |
| Un criterio con una prova passata e una fallita, entrambe correnti | `not_satisfied` (vince il fallimento, con il motivo) |
| Un test saltato, in errore o di esito ignoto | `unverified` |
| Test passato, ma su sorgenti con un altro hash, o troppo vecchio | `stale_evidence` |
| Test collegato solo per deduzione | `unverified`, con il test fra i candidati da confermare |
| Requisito senza criteri dichiarati | `unverified` (`no_acceptance_criteria`) |
| Nessun file di prove | tutti `unverified`, rapporto incompleto |

`release_readiness` vale `ready_for_review` solo con rapporto completo, tutti i requisiti `satisfied` e nessuna prova di lint o di validazione corrente non passata; altrimenti `not_ready` con i motivi. Lo stato `accepted` non esiste: costruire un rapporto con quel valore solleva un errore.

**Decisioni prese durante l'implementazione, da confermare:**

1. **Un fallimento su sorgenti superati non blocca**: non è più una prova, come non lo è un successo superato.
2. **Le prove di lint e di validazione sono cancelli generali**: non soddisfano nessun requisito, ma una sola non passata e corrente tiene `not_ready`.
3. **Un test fallito collegato direttamente al requisito** lo rende `not_satisfied` anche con tutti i criteri passati.
4. **Con `require_acceptance_criteria` spento**, un requisito senza criteri è giudicato dai suoi test diretti dichiarati.
5. **Una prova `passed` con codice d'uscita diverso da zero è rifiutata** come non valida, così come gli identificativi duplicati e la data senza fuso.
6. **Hash corrente nel comando:** l'impronta di tutti i sorgenti letti (percorso e hash di ogni file). Basta toccare un file perché le prove di prima risultino superate: è prudente, non fine.
7. **Un elenco semplice di esiti** (la forma di `trace --evidence`) non dice su quali sorgenti è stato raccolto: le sue prove non risultano mai correnti e il rapporto resta incompleto. Per un verdetto positivo serve la forma con `source_sha256`, `environment`, `executed_at` e `complete`.
8. `specs accept` non registra e non promuove collegamenti: la matrice è letta in memoria.

**Prova su dati reali:** `specs accept` sulle 58 schede di questa repository: 685 requisiti giudicati, tutti `unverified`, `not_ready`, rapporto incompleto. È il risultato giusto: nessun criterio è legato a un requisito in modo dichiarato e nessun test porta un'annotazione. Con un file di prove vero per forma (un test passato della suite e un lint fallito) il test risulta fra le prove senza un test dichiarato e il lint compare fra i motivi. Il verdetto positivo è provato su una repository costruita, da riga di comando: pronto con la prova corrente, non più pronto con hash diverso, rapporto non dichiarato completo, test fallito, test saltato, lint fallito, elenco semplice, e dopo aver toccato un sorgente.

**Guardie provate nei due versi** (tolte dal codice una alla volta, i test falliscono): `passed` con codice diverso da zero, sorgente corrente ignota, prove duplicate, prova su sorgenti superati, collegamento obsoleto che porta prove, collegamento dedotto usato come prova, fallimento ignorato, saltato contato come passato, criterio dedotto contato come criterio, `satisfied` con un criterio su due, pronto con rapporto incompleto, lint fallito che non blocca, stato `accepted` costruibile.

**Limiti residui, dichiarati:**

- **Le prove non arrivano da sole da F034 e F035**: si passano con un file scritto da chi chiama. Il campo durata, citato fra gli ingressi della scheda, non è nel modello.
- **La richiesta di approvazione non entra nel servizio di F036**: `prepare_approval_request` produce l'oggetto (hash del rapporto, requisiti non soddisfatti, rischi, ambienti, nessuna decisione) e il comando lo stampa, ma il servizio di approvazione oggi accetta una sola azione, l'applicazione di una proposta di modifica.
- Il risultato vale per gli ambienti dichiarati nelle prove, elencati nel rapporto; nessuna estensione ad altri.
- Finché le specifiche non nominano il requisito dentro il criterio, su questa repository il verdetto resta `unverified` per costruzione (limite già scritto in F049).

**Verifiche eseguite il 2026-12-23** (contenitore `python:3.13-slim` senza rete, pytest 9 e Ruff):

| Comando | Esito |
|---|---|
| `pytest -q` (suite intera) | exit 0: 3981 passati, 193 saltati (gli stessi saltati di prima della modifica) |
| `ruff check src` | exit 0 |
| `ruff format --check src` | exit 0, 252 file già formattati |

**Revisione indipendente del 2026-12-23.** Una revisione ostile, fatta da chi non ha scritto il codice, ha riprodotto 12 difetti su questa funzionalità (4 gravi, 5 medi, 3 lievi). Corretti 11, ciascuno con un test nei due versi:

- lo stato su cui una prova vale copre ogni file del repository, di qualunque linguaggio e dimensione, più il testo dei requisiti; restano fuori le cartelle che i test stessi riscrivono e i file che la politica vieta di aprire;
- un sorgente non leggibile rende il rapporto incompleto con l'avviso `sources_incomplete`;
- la prova di una funzione non vale per il metodo con lo stesso nome in una classe;
- per ogni test dichiarato conta l'esito corrente più recente, e servono tutti i test dichiarati: un errore dopo un successo toglie `satisfied`;
- un test fallito o in errore sui sorgenti correnti blocca anche se nessun requisito lo nomina;
- `complete` vale solo come booleano vero; un esito che si contraddice, una prova con hash ma senza data o ambiente, un ambiente con ritorni a capo o caratteri di controllo e un file annidato oltre misura sono rifiutati come file di prove non valido;
- una prova datata nel futuro non è corrente; l'hash del rapporto è lo stesso per lo stesso giudizio.

Resta un limite dichiarato: senza `--max-evidence-age-days` una prova vecchia vale finché non cambia nulla nel repository e nelle specifiche. L'opzione esiste, l'età massima predefinita no.

Verifica dopo le correzioni: suite intera 4040 passati e 193 saltati, `ruff check` e `ruff format --check` puliti; gli script della revisione rilanciati uno per uno sul codice corretto.

**Approvazione umana:** in attesa. Il lavoro è in commit locali su un ramo di lavoro; nessun push.
