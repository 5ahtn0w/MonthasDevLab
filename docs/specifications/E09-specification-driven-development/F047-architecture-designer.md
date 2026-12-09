# F047 — Architecture Designer

> **Epic:** E09 — Specification-Driven Application Development
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.design.architecture`
> **Livello di autonomia massimo:** L1 (proposta)
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-09

## 1. Obiettivo e risultato atteso

Trasformare un insieme di requisiti validati in una **proposta di architettura** strutturata: componenti, responsabilità, interfacce, decisioni (ADR) e vincoli, con tracciabilità verso i requisiti. La proposta è un artefatto da revisionare; non scrive codice.

### Obiettivi funzionali

- Derivare componenti e confini dai requisiti e dai vincoli (non funzionali inclusi).
- Registrare le decisioni progettuali come ADR con alternative e motivazioni.
- Segnalare requisiti non coperti da alcun componente e componenti senza requisiti.
- Quando esiste codice, confrontare la proposta con il grafo di codice esistente.

### Risultato osservabile

- Un `ArchitectureProposal` con componenti, relazioni, ADR, mappa requisito → componente, rischi e domande aperte, esportabile in Markdown e JSON.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**.

### In scope

- Stili architetturali predefiniti e dichiarati (es. `modular_monolith`, `layered`, `hexagonal`, `cli_tool`, `library`); la scelta è un input o una proposta motivata, mai implicita.
- Mappatura requisito → componente con copertura calcolata.
- Vincoli: Python 3.13, locale, multipiattaforma, provider-independent (ereditati dal progetto o specificati dall'utente).
- Diagrammi testuali (Mermaid come testo; nessun rendering).
- Modalità assistita opzionale per proporre componenti e ADR, validata strutturalmente.

### Fuori scope

- Generazione di codice o scheletri ([F050](F050-application-bootstrapper.md)).
- Pianificazione delle feature ([F048](F048-feature-planner.md)).
- Scelta autonoma di tecnologie con dipendenze esterne senza approvazione.

### Dipendenze

| Feature | Uso |
|---|---|
| [F045](F045-requirements-extractor.md), [F046](F046-requirements-validator.md) | `RequirementSet` e `ValidationReport`; la progettazione è rifiutata se lo stato è `blocked` o `unknown`, salvo override esplicito registrato. |
| [F015 — Code Graph](../E03-code-intelligence/F015-code-graph.md) | Opzionale: componenti esistenti e dipendenze per progetti già avviati. |
| [F023 — Agent Execution Policies](../E04-agent-framework/F023-agent-execution-policies.md) | Autorizzazione dell'uso del provider assistito e di eventuali agenti. |
| [F042](../E08-developer-experience/F042-configuration-manager.md), [F043](../E08-developer-experience/F043-observability-logs.md) | Configurazione e osservabilità. |

### Vincoli trasversali

Principi del [README delle specifiche](../README.md) e convenzioni del [README E09](README.md).

## 3. Requisiti funzionali

### Input

- `RequirementSet`, `ValidationReport` (obbligatorio), `DesignConstraints` (stile, lingua, piattaforme, tecnologie vietate/ammesse), `existing_graph` opzionale, `DesignOptions`.

### Comportamenti obbligatori

1. FR-1: rifiuto se `ValidationReport.status` ∈ {`blocked`, `unknown`} senza `override_reason` esplicito; l'override è incluso nella proposta e nel log.
2. FR-2: ogni `Component` ha `component_id` (slug stabile), `responsibility`, `kind`, `requirement_ids`, `provides`/`requires` (interfacce) e `layer` opzionale.
3. FR-3: la proposta calcola `coverage`: requisiti coperti, non coperti, e componenti orfani; requisiti non coperti sono elencati, mai ignorati.
4. FR-4: ogni decisione è un `DecisionRecord` con `decision_id`, contesto, scelta, alternative, conseguenze e `requirement_ids`; le decisioni su tecnologie esterne sono `status="proposed"` e richiedono revisione.
5. FR-5: il grafo delle dipendenze tra componenti deve essere aciclico; cicli sono segnalati con `ArchitectureViolation` e la proposta ha `status="invalid"`.
6. FR-6: i vincoli non funzionali (prestazioni, sicurezza, portabilità) sono associati a componenti o a decisioni; un NFR senza destinazione è un rischio esplicito.
7. FR-7: con `existing_graph`, la proposta indica componenti riusati, modificati o nuovi; non cancella né rinomina elementi esistenti.
8. FR-8: output deterministico: ordinamento per `component_id`, relazioni per coppia, ADR per ID.
9. FR-9: esportazione Markdown con diagramma Mermaid testuale e tabella di tracciabilità.

### Invarianti

- Nessuna proposta contiene dipendenze esterne marcate `approved`; l'approvazione appartiene a F036 e agli umani.
- La copertura dichiarata è calcolata dal modello, non dichiarata a mano.

## 4. Contratti tecnici

### Modulo e componenti

- `monthasdevmind.design.architecture`: `ArchitectureDesigner`, `ArchitectureProposal`, `Component`, `Relation`, `DecisionRecord`, `DesignConstraints`, `DesignOptions`, `ArchitectureViolation`, `DesignError`.

```python
@dataclass(frozen=True)
class Component:
    component_id: str
    responsibility: str
    kind: str                         # "module" | "service" | "adapter" | "store" | "cli" | "library"
    requirement_ids: tuple[str, ...]
    provides: tuple[str, ...] = ()
    requires: tuple[str, ...] = ()

@dataclass(frozen=True)
class Relation:
    source: str
    target: str
    kind: str                         # "depends_on" | "calls" | "publishes"

@dataclass(frozen=True)
class ArchitectureProposal:
    proposal_id: str
    style: str
    components: tuple[Component, ...]
    relations: tuple[Relation, ...]
    decisions: tuple[DecisionRecord, ...]
    uncovered_requirement_ids: tuple[str, ...]
    orphan_component_ids: tuple[str, ...]
    risks: tuple[str, ...]
    open_questions: tuple[str, ...]
    status: str                       # "draft" | "invalid"
    override_reason: str | None = None
    schema_version: int = 1

class ArchitectureDesigner:
    def __init__(self, options: DesignOptions | None = None, *,
                 assist: AssistProvider | None = None) -> None: ...
    def design(self, requirements: RequirementSet, validation: ValidationReport,
               constraints: DesignConstraints, *, existing_graph=None) -> ArchitectureProposal: ...
    def to_markdown(self, proposal: ArchitectureProposal) -> str: ...
```

- `proposal_id = "ARC-" + sha256(requirement_ids + constraints + style)[:10]`.

### Contratto di output

- JSON-compatible e Markdown; il Markdown è derivato dal modello, non viceversa.

### Compatibilità

- `existing_graph` è un'interfaccia minima iniettata (nodi e archi); nessuna dipendenza hard da F015 se non implementata.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Validazione bloccata senza override → `ValidationNotReadyError`.
- Stile sconosciuto → `UnknownStyleError`.
- Proposta assistita malformata (componenti duplicati, riferimenti a requisiti inesistenti) → scartata, fallback a regole con stato riportato.
- Cicli → `status="invalid"` con violazioni, non eccezione.

### Sicurezza e privacy

- L'output è un artefatto: nessuna scrittura nel repository da parte di F047 (scrittura solo tramite flussi F036).
- Nomi di componenti sanificati (slug ASCII) prima di diventare percorsi o identificatori; nessun percorso assoluto.
- Tecnologie esterne mai "approved" automaticamente; nessuna installazione.
- Prompt e requisiti non finiscono nei log.

## 6. Piano di test

### Test unitari

- [ ] Rifiuto con validazione `blocked`/`unknown`; override registrato.
- [ ] Copertura: requisiti non coperti e componenti orfani calcolati.
- [ ] Rilevamento cicli; ordinamento deterministico; slug stabili.
- [ ] Decisioni con tecnologie esterne sempre `proposed`.
- [ ] Esportazione Markdown (tabella di tracciabilità, Mermaid).

### Test di integrazione

- [ ] Pipeline F044 → F047 su specifica di esempio: ogni requisito mappato o elencato come non coperto.
- [ ] Con `existing_graph` fake: riuso/modifica/nuovo corretti, nessuna rimozione.
- [ ] Assistito fake con output malformato → fallback osservabile.
- [ ] Idempotenza (JSON/Markdown identici).
- [ ] Nessuna scrittura su filesystem (directory di test invariata).

### Qualità dei test

- Fake deterministici; asserzioni su ID, copertura, status e violazioni.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Ogni requisito è mappato a un componente o elencato come non coperto.
- [ ] Nessuna proposta con cicli è `draft`.
- [ ] La progettazione non parte da requisiti `blocked`/`unknown` senza override registrato.
- [ ] Nessuna dipendenza esterna è approvata implicitamente.
- [ ] pytest e Ruff passano; nessun riferimento a Sertor.

### Definition of Done

- [ ] Perimetro rispettato (nessun codice generato).
- [ ] Test nuovi e di regressione verdi; Ruff senza errori.
- [ ] Contratti documentati; nessun file generato nel commit; nessun commit/push senza approvazione.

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
Implementa la feature F047 — Architecture Designer di MonthasDevMind.

CONTESTO
- Epic: E09; modulo primario: monthasdevmind.design.architecture
- Dipendenze: F045, F046 (obbligatorie); F015/F023/F042/F043 opzionali o iniettate
- Python 3.13, uv, pytest, Ruff. Nessuna nuova dipendenza. Indipendenza da Sertor.

PRIMA DI MODIFICARE
1. Ispeziona il repository; verifica F045/F046. Se mancano, fermati.
2. Presenta un piano breve con rischi.

REQUISITI
1. Proposta deterministica: componenti, relazioni, ADR, copertura calcolata.
2. Rifiuto con validazione bloccata/sconosciuta, salvo override registrato.
3. Rilevamento cicli; tecnologie esterne sempre "proposed".
4. Integrazione opzionale con un grafo esistente iniettato; nessuna rimozione.
5. Esportazione Markdown/JSON; nessuna scrittura su disco.
6. Modalità assistita opzionale validata strutturalmente.

TEST MINIMI
- Quelli della sezione 6.

REGOLE
- Solo questa feature; standard library; nessuna rete; nessun codice applicativo generato.

VERIFICA
pytest, ruff check, ruff format --check, git diff --check, git status --short con exit code.
Non eseguire commit, push o merge. Fermati per revisione umana.
```

## 10. Registro di revisione

| Data | Versione | Stato | Note |
|---|---:|---|---|
| 2026-12-09 | 1.0 | Specifica completa | Requisiti, contratti, test, sicurezza e prompt operativo definiti. |

### Esito implementazione

Da compilare dopo l'implementazione con file modificati, decisioni, test, risultati, limiti residui e approvazione umana.
