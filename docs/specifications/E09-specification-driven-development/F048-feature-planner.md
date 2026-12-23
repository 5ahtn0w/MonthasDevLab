# F048 — Feature Planner

> **Epic:** E09 — Specification-Driven Application Development
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.planning.features`
> **Livello di autonomia massimo:** L1 (proposta)
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-09

## 1. Obiettivo e risultato atteso

Convertire requisiti e architettura in un **piano di feature** eseguibile in sequenza: feature con perimetro, dipendenze, criteri di accettazione e ordine consigliato, in forma di grafo aciclico, pronte per essere implementate una alla volta (stile spec-driven di questo repository).

### Obiettivi funzionali

- Raggruppare requisiti in feature coese, ciascuna mappata a componenti ([F047](F047-architecture-designer.md)).
- Determinare dipendenze tra feature e un ordinamento topologico deterministico.
- Stimare la dimensione relativa (S/M/L) con criteri dichiarati, non stime in ore.
- Produrre per ogni feature una bozza di scheda nel formato [TEMPLATE-feature.md](../TEMPLATE-feature.md).

### Risultato osservabile

- Un `FeaturePlan` con feature, archi di dipendenza, ondate di esecuzione (`waves`), percorso critico e requisiti non pianificati.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**.

### In scope

- Raggruppamento per componente e per dipendenza tra requisiti.
- Ordinamento topologico con tie-break documentato (priorità MoSCoW, poi ID).
- Rilevamento di cicli e proposta di rottura (feature "contratto" separata), senza applicarla.
- Valutazione dell'impatto su codice esistente quando fornito un grafo ([F016](../E03-code-intelligence/F016-change-impact-analysis.md)).
- Bozze di schede feature come testo (artefatti L1).

### Fuori scope

- Stime di tempo/costo, assegnazione a persone, calendario.
- Esecuzione del piano: il coordinamento di agenti appartiene a [F020](../E04-agent-framework/F020-agent-orchestrator.md).
- Scrittura delle schede nel repository (richiede F036).

### Dipendenze

| Feature | Uso |
|---|---|
| [F045](F045-requirements-extractor.md), [F046](F046-requirements-validator.md) | Requisiti, priorità e stato di validazione. |
| [F047](F047-architecture-designer.md) | Componenti, relazioni e copertura. |
| [F016 — Change Impact Analysis](../E03-code-intelligence/F016-change-impact-analysis.md) | Opzionale: impatto su codice esistente per feature che lo modificano. |
| [F020 — Agent Orchestrator](../E04-agent-framework/F020-agent-orchestrator.md) | Solo consumatore del piano; nessuna dipendenza di compilazione. |
| [F042](../E08-developer-experience/F042-configuration-manager.md) | Soglie di dimensione e numeri massimi. |

### Vincoli trasversali

Principi del [README delle specifiche](../README.md) e convenzioni del [README E09](README.md).

## 3. Requisiti funzionali

### Input

- `RequirementSet`, `ValidationReport`, `ArchitectureProposal` con `status="draft"`, `PlanningOptions` (`max_feature_size`, `id_prefix` default `"F"`, `start_number`, `assist: bool=False`).

### Comportamenti obbligatori

1. FR-1: rifiutare architetture `invalid` e requisiti con validazione `blocked`/`unknown` senza override esplicito.
2. FR-2: ogni `PlannedFeature` ha `feature_key` stabile (slug da componente e tema), `title`, `component_ids`, `requirement_ids`, `depends_on`, `size` (`S`|`M`|`L`), `acceptance_criteria` (da requisiti di tipo criterio, o segnalati come mancanti) e `risk_notes`.
3. FR-3: un requisito appartiene a una sola feature; requisiti non assegnabili sono in `unplanned_requirement_ids`.
4. FR-4: il grafo delle dipendenze è aciclico; in caso di ciclo il piano è `status="invalid"` con `cycles` e proposta di rottura non applicata.
5. FR-5: `waves` = livelli topologici; all'interno di un livello l'ordine è per priorità decrescente poi `feature_key`.
6. FR-6: `size` deriva da regole documentate (numero di requisiti, componenti coinvolti, presenza di NFR); una feature `L` oltre `max_feature_size` è segnalata come "da dividere".
7. FR-7: numerazione proposta delle feature (`F053`, …) solo come suggerimento; collisioni con ID già in uso nel catalogo sono rilevate se è fornito l'elenco degli ID esistenti.
8. FR-8: `critical_path` è la catena di dipendenze più lunga; a parità, ordine lessicografico.
9. FR-9: `render_feature_card(feature)` produce testo Markdown nel formato del template, con sezioni 1–10 e senza risultati presunti.

### Invarianti

- Nessun requisito scompare: `planned + unplanned == tutti`.
- Il piano non modifica requisiti, architettura né repository.
- A parità di input, piano e Markdown identici.

## 4. Contratti tecnici

### Modulo e componenti

- `monthasdevmind.planning.features`: `FeaturePlanner`, `FeaturePlan`, `PlannedFeature`, `PlanningOptions`, `PlanningError`, `CyclicDependencyError` (solo per API strette; il piano usa `status`).

```python
@dataclass(frozen=True)
class PlannedFeature:
    feature_key: str
    title: str
    component_ids: tuple[str, ...]
    requirement_ids: tuple[str, ...]
    depends_on: tuple[str, ...]
    size: str                          # "S" | "M" | "L"
    acceptance_criteria: tuple[str, ...]
    missing_acceptance: bool
    risk_notes: tuple[str, ...] = ()
    needs_split: bool = False

@dataclass(frozen=True)
class FeaturePlan:
    plan_id: str
    features: tuple[PlannedFeature, ...]
    waves: tuple[tuple[str, ...], ...]
    critical_path: tuple[str, ...]
    unplanned_requirement_ids: tuple[str, ...]
    cycles: tuple[tuple[str, ...], ...]
    status: str                        # "ready_for_review" | "invalid"
    schema_version: int = 1

class FeaturePlanner:
    def __init__(self, options: PlanningOptions | None = None, *,
                 assist: AssistProvider | None = None) -> None: ...
    def plan(self, requirements: RequirementSet, validation: ValidationReport,
             architecture: ArchitectureProposal, *, existing_feature_ids: Sequence[str] = ()) -> FeaturePlan: ...
    def render_feature_card(self, feature: PlannedFeature, plan: FeaturePlan) -> str: ...
```

### Contratto di output

- `FeaturePlan` JSON-compatible; `plan_id = "PLN-" + sha256(feature_key e requirement_ids ordinati)[:10]`.

### Compatibilità

- Non importa o modifica il catalogo F001–F052; gli ID suggeriti sono solo testo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Architettura `invalid` → `PlanningError(reason_code="architecture_invalid")`.
- Ciclo → piano `invalid`, mai ordinamento forzato.
- Input contraddittori (requisito in due feature) → errore interno esplicito, non risultato silenzioso.
- Assistito non disponibile → fallback a regole con stato riportato.

### Sicurezza e privacy

- Nessun accesso a filesystem o rete; nessuna scrittura di schede.
- Slug sanificati; titoli derivati da testo non fidato sono troncati e privi di caratteri di controllo.
- Nessun contenuto dei requisiti nei log.
- Un piano non autorizza l'esecuzione: l'avvio di qualsiasi feature passa da F023/F036.

## 6. Piano di test

### Test unitari

- [ ] Raggruppamento per componente; requisito in una sola feature.
- [ ] Ordinamento topologico, `waves`, `critical_path`, tie-break.
- [ ] Cicli → `invalid`; proposta di rottura non applicata.
- [ ] Dimensioni S/M/L e `needs_split`.
- [ ] Rifiuto con architettura `invalid` e validazione bloccata.
- [ ] Collisione con `existing_feature_ids`.
- [ ] Rendering scheda: 10 sezioni, nessun risultato presunto.

### Test di integrazione

- [ ] F044 → F047 → F048 su specifica di esempio: nessun requisito perso.
- [ ] Piano con grafo esistente fake (impatto F016 simulato).
- [ ] Idempotenza (JSON e Markdown identici).
- [ ] Scheda renderizzata validata da un controllo strutturale del template.

### Qualità dei test

- Fake deterministici; verificare ordine, `status` e conteggi, non solo l'assenza di errori.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] `planned + unplanned` coincide con l'insieme dei requisiti.
- [ ] Nessun ordinamento è prodotto in presenza di cicli.
- [ ] Le feature senza criteri di accettazione sono marcate `missing_acceptance`.
- [ ] Le schede generate rispettano il template e non contengono esiti inventati.
- [ ] pytest e Ruff passano; nessun riferimento a Sertor.

### Definition of Done

- [ ] Perimetro rispettato (nessuna esecuzione, nessuna scrittura).
- [ ] Test nuovi e di regressione verdi; Ruff senza errori.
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
Implementa la feature F048 — Feature Planner di MonthasDevMind.

CONTESTO
- Epic: E09; modulo primario: monthasdevmind.planning.features
- Dipendenze: F045, F046, F047 (obbligatorie); F016/F042 opzionali o iniettate
- Python 3.13, uv, pytest, Ruff. Nessuna nuova dipendenza. Indipendenza da Sertor.

PRIMA DI MODIFICARE
1. Ispeziona il repository; verifica F045–F047. Se mancano, fermati.
2. Presenta un piano breve.

REQUISITI
1. Raggruppamento in feature, DAG, waves, percorso critico deterministici.
2. Nessun ordinamento con cicli; requisiti non pianificati elencati.
3. Dimensioni S/M/L con regole documentate; needs_split.
4. Rendering schede nel formato TEMPLATE-feature.md senza esiti presunti.
5. Nessuna scrittura su disco.

TEST MINIMI
- Quelli della sezione 6.

REGOLE
- Solo questa feature; standard library; nessuna rete; non eseguire il piano.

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

**File:** `src/monthasdevmind/planning/features.py`, comando `specs plan` (con `--card`, `--existing-id`) in `cli_specs.py`, chiave `specs.max_feature_size`. Test: `tests/test_specs_planning.py` (43) e `tests/test_specs_cli_design.py`.

**Come decide le regole.** Una funzionalità per componente dell'architettura (`feature_key` uguale al `component_id`). Un requisito che appartiene a più componenti va nella funzionalità `cross-cutting`; uno senza componente va in `unplanned_requirement_ids`. Le dipendenze vengono dalle relazioni `depends_on` dell'architettura e dai rinvii fra identificativi dichiarati. Le ondate sono i livelli topologici, ordinati per priorità e poi per chiave. Dimensione: il carico è il numero di requisiti che non sono criteri di accettazione; `S` fino a 3 senza requisiti di supporto, `L` oltre 12, o con più componenti, o con almeno 3 requisiti non funzionali o vincoli, `M` negli altri casi.

**Decisioni prese durante l'implementazione, da confermare:**

1. **Una funzionalità per componente, non per sottosezione.** La scheda dice «slug da componente e tema»: provato sui dati veri, il taglio per sottosezione dava 109 funzionalità minuscole, 56 delle quali senza criteri. Le sottosezioni restano come proposta di taglio nella nota «da dividere».
2. **«Da dividere»** scatta quando il carico supera `max_feature_size` (20 di default), con la nota che elenca i tagli possibili.
3. **Con un ciclo** il piano è `invalid`: niente ondate, niente percorso critico, niente numerazione; `cycle_breaks` propone a parole quale dipendenza togliere e non la toglie.
4. **La numerazione è un suggerimento**: segue l'ordine delle ondate e salta gli identificativi passati con `--existing-id`, che finiscono in `id_collisions`.
5. **I criteri di accettazione** sono il testo dei requisiti di tipo criterio dello stesso componente, passato dalla redazione dei segreti. È l'unico punto in cui il testo di un requisito entra nel piano.
6. **La scheda generata** ha le dieci sezioni del modello della repository (un test le confronta con `TEMPLATE-feature.md`), criteri non spuntati e nessun esito; un testo ostile in un requisito non può aggiungere una sezione.
7. **Ingressi contraddittori sono un errore esplicito**: componenti duplicati nell'architettura (`duplicate_component`) o un requisito finito in due funzionalità (`requirement_in_two_features`).
8. **Modalità assistita (D1):** può solo aggiungere note di rischio a funzionalità esistenti; al provider vanno chiavi e conteggi.

**Prova su dati reali:** `monthasdevmind specs plan --source docs/specifications` sulle 58 schede (884 requisiti, contati dopo la compilazione di questi esiti): 55 funzionalità in 2 ondate (47 e 8), 3 `S`, 37 `M`, 15 `L`, 3 da dividere, 2 senza criteri di accettazione, 1 requisito non pianificato ed elencato. 883 pianificati più 1 non pianificato fanno 884.

**Guardie provate nei due versi** (tolte dal codice una alla volta, i test falliscono): architettura non valida rifiutata; validazione bloccata rifiutata senza motivo; nessun ordinamento con un ciclo; requisito in due funzionalità; segreto nei criteri; criteri mancanti segnalati.

**Limiti residui:** le soglie delle dimensioni sono tarate su questa repository e non su altre. L'impatto sul codice esistente (F016) entra solo come nota di rischio quando chi chiama lo passa: la riga di comando non lo calcola. Il taglio di una funzionalità grande è proposto, non eseguito.

**Verifiche eseguite il 2026-12-23** (contenitore `python:3.13-slim` senza rete, pytest 9 e Ruff, dopo l'unione del ramo comune):

| Comando | Esito |
|---|---|
| `pytest -q` (suite intera) | exit 0: 3814 passati, 193 saltati (gli stessi saltati di prima della modifica) |
| `ruff check src` | exit 0 |
| `ruff format --check src` | exit 0, 242 file già formattati |

**Approvazione umana:** in attesa. Il lavoro è in commit locali su un ramo di lavoro; nessun push.
