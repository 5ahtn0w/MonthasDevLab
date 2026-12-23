# F046 — Requirements Validator

> **Epic:** E09 — Specification-Driven Application Development
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.specs.validation`
> **Livello di autonomia massimo:** L0 (sola lettura)
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-09

## 1. Obiettivo e risultato atteso

Valutare la qualità di un `RequirementSet` ([F045](F045-requirements-extractor.md)): individuare ambiguità, contraddizioni, lacune, requisiti non verificabili e duplicati, producendo un report con evidenze e domande per l'autore della specifica.

### Obiettivi funzionali

- Segnalare linguaggio ambiguo, requisiti non testabili e termini non definiti.
- Individuare contraddizioni candidate tra coppie di requisiti.
- Individuare lacune (es. requisito senza criterio di accettazione, attore non definito, errore non specificato).
- Produrre domande di chiarimento ordinate per gravità.

### Risultato osservabile

- Un `ValidationReport` con `findings` tipizzati, evidenze (`SourceRef`), gravità e stato complessivo `ready` | `needs_clarification` | `blocked`.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**.

### In scope

- Controlli deterministici (regole e lessici it/en configurabili).
- Rilevamento di contraddizioni **candidate** con regole: stessa entità/azione con modalità opposte (deve / non deve), valori numerici o soglie discordanti, vincoli mutuamente esclusivi dichiarati.
- Verificabilità: requisiti senza criterio misurabile ("veloce", "facile", "adeguato").
- Controllo di coerenza interna: ID espliciti duplicati, riferimenti a requisiti inesistenti.
- Ricerca di contesto opzionale via [F011](../E02-knowledge-engine/F011-hybrid-search.md) per termini non definiti.
- Analisi assistita opzionale tramite `AssistProvider`.

### Fuori scope

- Correzione automatica o riscrittura delle specifiche.
- Dimostrazione formale di coerenza: i risultati sono segnalazioni, non prove.
- Validazione dell'implementazione ([F052](F052-acceptance-validation.md)).

### Dipendenze

| Feature | Uso |
|---|---|
| [F045](F045-requirements-extractor.md) | `RequirementSet`, `Requirement`, `AssistProvider`. |
| [F011 — Hybrid Search](../E02-knowledge-engine/F011-hybrid-search.md) | Opzionale: contesto per termini non definiti nel glossario/corpus. |
| [F042](../E08-developer-experience/F042-configuration-manager.md) | Lessici, soglie e opt-in assistito. |
| [F043](../E08-developer-experience/F043-observability-logs.md) | Eventi senza testo. |

### Vincoli trasversali

Principi del [README delle specifiche](../README.md) e convenzioni del [README E09](README.md).

## 3. Requisiti funzionali

### Input

- `RequirementSet`; `ValidationOptions` (lessici, `severity_overrides`, `assist: bool=False`, `max_findings` default 1000, `glossary: tuple[str, ...] = ()`).

### Comportamenti obbligatori

1. FR-1: ogni `Finding` ha `finding_id` stabile, `category`, `severity`, `requirement_ids`, `evidence: tuple[SourceRef, ...]`, `message` (testo fisso da catalogo), `suggested_question` e `origin`.
2. FR-2: categorie: `ambiguity`, `contradiction_candidate`, `gap`, `untestable`, `undefined_term`, `duplicate`, `inconsistent_reference`.
3. FR-3: gravità: `blocker`, `major`, `minor`, `info`. Una contraddizione candidata con alta confidenza di regola è `blocker`; con bassa confidenza `major` con `confidence="low"`.
4. FR-4: stato complessivo: `blocked` se esiste un `blocker`; `needs_clarification` se esistono `major`; altrimenti `ready`. Se la validazione è incompleta (`complete=False`) lo stato non può essere `ready`: è `unknown`.
5. FR-5: ogni finding rinvia a evidenze reali; nessun finding senza `SourceRef`.
6. FR-6: i controlli sono funzioni pure registrate in un registro ordinato; ogni regola ha ID (`VAL-AMB-001`…) e può essere disabilitata da configurazione, e la disabilitazione è riportata nel report.
7. FR-7: ordinamento dei finding: gravità, categoria, ID del primo requisito, `finding_id`.
8. FR-8: un risultato assistito è marcato `origin="assisted"` e non può innalzare da solo lo stato a `blocked`; può solo aggiungere `needs_review`.
9. FR-9: input vuoto → report `unknown` con finding `gap` "nessun requisito", non `ready`.

### Invarianti

- Un'assenza di finding indica "nessun problema rilevato dalle regole attive", non correttezza provata: il report elenca le regole eseguite e quelle disabilitate.
- Determinismo in modalità a regole.

## 4. Contratti tecnici

### Modulo e componenti

- `monthasdevmind.specs.validation`: `RequirementsValidator`, `ValidationReport`, `Finding`, `FindingCategory`, `Severity`, `ValidationOptions`, `ValidationRule` (Protocol).

```python
@dataclass(frozen=True)
class Finding:
    finding_id: str
    rule_id: str
    category: FindingCategory
    severity: Severity
    requirement_ids: tuple[str, ...]
    evidence: tuple[SourceRef, ...]
    message: str
    suggested_question: str | None
    confidence: str = "high"      # "high" | "low"
    origin: str = "rule"
    needs_review: bool = False

@dataclass(frozen=True)
class ValidationReport:
    status: str                    # "ready" | "needs_clarification" | "blocked" | "unknown"
    findings: tuple[Finding, ...]
    rules_run: tuple[str, ...]
    rules_disabled: tuple[str, ...]
    complete: bool
    schema_version: int = 1

class RequirementsValidator:
    def __init__(self, options: ValidationOptions | None = None, *,
                 rules: Sequence[ValidationRule] | None = None,
                 search=None, assist: AssistProvider | None = None) -> None: ...
    def validate(self, requirements: RequirementSet) -> ValidationReport: ...
```

- `finding_id = "FND-" + sha256(rule_id + sorted(requirement_ids))[:10]`.
- `search` è un oggetto iniettato compatibile con F011; se assente, `undefined_term` è valutato solo contro `glossary`.

### Contratto di output

- `ValidationReport` JSON-compatible, con elenco di domande aggregato per gravità.

### Compatibilità

- Aggiungere nuove regole non cambia gli ID delle esistenti.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Una regola che solleva eccezione non interrompe le altre: produce un finding `info` `rule_failed` e `complete=False`.
- Provider assistito non disponibile → fallback a regole, stato riportato.
- `max_findings` superato → report troncato con `complete=False` e conteggio dei finding omessi.

### Sicurezza e privacy

- Nessun accesso a filesystem o rete diretto; la ricerca F011 passa per l'oggetto iniettato e la sua policy.
- I messaggi dei finding provengono da un catalogo fisso; le citazioni di testo sono limitate (≤ 200 caratteri) e passano per redazione di segreti.
- Contenuto assistito trattato come dato non fidato (vedi F045).

## 6. Piano di test

### Test unitari

- [ ] Ogni regola con casi positivo, negativo e limite (it/en).
- [ ] Contraddizione deve/non deve, soglie numeriche discordanti, falsi positivi noti.
- [ ] Stato complessivo in tutti i rami, incluso `unknown`.
- [ ] Stabilità di `finding_id`; ordinamento.
- [ ] Regola disabilitata riportata; regola con eccezione isolata.

### Test di integrazione

- [ ] Pipeline F044 → F045 → F046 su specifica con ambiguità e contraddizioni note: attesi finding precisi con `SourceRef` corretti.
- [ ] Specifica pulita → `ready` con elenco delle regole eseguite.
- [ ] Provider assistito fake: non può produrre `blocked` da solo.
- [ ] `max_findings` e `complete=False`.
- [ ] Idempotenza (JSON identico).

### Qualità dei test

- Verificare `rule_id`, severità, evidenze e stato; nessuna rete.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Ogni finding è tracciabile a requisiti e righe sorgente.
- [ ] Stato `ready` mai emesso con validazione incompleta o input vuoto.
- [ ] Le contraddizioni sono presentate come *candidate*, con confidenza.
- [ ] Il report dichiara regole eseguite e disabilitate.
- [ ] pytest e Ruff passano; nessun riferimento a Sertor.

### Definition of Done

- [ ] Perimetro rispettato; nessuna riscrittura automatica.
- [ ] Test nuovi e F044/F045 verdi; Ruff senza errori.
- [ ] Catalogo regole documentato.
- [ ] Nessun file generato o segreto nel commit; nessun commit/push senza approvazione.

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
Implementa la feature F046 — Requirements Validator di MonthasDevMind.

CONTESTO
- Epic: E09; modulo primario: monthasdevmind.specs.validation
- Dipendenze: F045 (obbligatoria); F011/F042/F043 opzionali o iniettate
- Python 3.13, uv, pytest, Ruff. Nessuna nuova dipendenza. Indipendenza da Sertor.

PRIMA DI MODIFICARE
1. Ispeziona il repository; verifica che F044 e F045 esistano. Se mancano, fermati.
2. Presenta un piano breve.

REQUISITI
1. Registro di regole pure con ID stabili; categorie e gravità della specifica.
2. Contraddizioni solo come "candidate" con confidenza.
3. Stato complessivo ready/needs_clarification/blocked/unknown; mai ready se incompleto o vuoto.
4. Isolamento degli errori di regola; troncamento osservabile.
5. Analisi assistita opzionale che non può produrre blocked da sola.

TEST MINIMI
- Quelli della sezione 6.

REGOLE
- Solo questa feature; nessuna riscrittura delle specifiche; standard library; nessuna rete.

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

**File:** `src/monthasdevmind/specs/validation.py`, comando `specs validate` in `cli_specs.py`. Test: `tests/test_specs_validation.py` (46).

**Catalogo delle regole** (documentato anche in testa al modulo):

| Regola | Categoria | Gravità | Cosa segnala |
|---|---|---|---|
| `VAL-GAP-000` | gap | major | nessun requisito in ingresso |
| `VAL-AMB-001` | ambiguity | minor | termini vaghi («adeguato», «some») |
| `VAL-AMB-002` | ambiguity | major | segnaposto («TBD», «da definire») |
| `VAL-TST-001` | untestable | major | qualità senza una misura («veloce») |
| `VAL-CON-001` | contradiction_candidate | blocker, oppure major con `confidence="low"` | stessa frase obbligata e vietata; solo molto simile → bassa confidenza |
| `VAL-CON-002` | contradiction_candidate | blocker | stessa frase con soglie o misure diverse |
| `VAL-GAP-001` | gap | major | requisiti funzionali senza criteri di accettazione nel documento |
| `VAL-GAP-002` | gap | minor | obbligo senza soggetto |
| `VAL-UND-001` | undefined_term | minor | sigle fuori dal glossario |
| `VAL-DUP-001` | duplicate | minor | requisiti quasi uguali |
| `VAL-DUP-002` | duplicate | info | stesso testo in più punti |
| `VAL-REF-001` | inconsistent_reference | major | stesso identificativo dichiarato due volte nello stesso documento |
| `VAL-REF-002` | inconsistent_reference | major | rinvio a un identificativo assente |
| `VAL-AST-001` | quella proposta | minor | segnalazione assistita, da rivedere |

**Decisioni prese durante l'implementazione, da confermare:**

1. **Le segnalazioni di servizio non hanno evidenze.** FR-5 chiede un `SourceRef` per ogni segnalazione, ma FR-9 (ingresso vuoto) e la regola fallita non hanno righe a cui rinviare: sono le uniche due con `evidence` vuota.
2. **Lo stato dipende solo dalle segnalazioni a regole.** Una segnalazione assistita resta `minor`, `needs_review=True`, `confidence="low"` e non cambia lo stato del rapporto: è più stretto di FR-8, che vieta solo di arrivare a `blocked`.
3. **Ingresso vuoto → `unknown` anche a regola spenta**: il controllo è nel calcolo dello stato, non solo nella regola `VAL-GAP-000`.
4. **Un identificativo di regola sbagliato è un errore** (`unknown_rule`), in `disabled_rules` come in `severity_overrides`: un refuso non deve lasciare accesa in silenzio la regola che si voleva spegnere.
5. **`VAL-CON-002` guarda solo soglie e misure** (numero dopo «entro», «almeno», «at most»…, o prima di un'unità): «tipo 1» e «tipo 2» sono varianti numerate.
6. **`VAL-REF-001` vale per documento**: ogni documento può numerare da capo i propri requisiti.
7. I messaggi vengono da un catalogo fisso e non citano la specifica; le domande usano identificativi e termini del lessico. L'unico testo della sorgente che può entrarci è una sigla, tagliata a 200 caratteri e passata dalla redazione.
8. `search` è un oggetto con `search(query, top_k=...)`: la ricerca lessicale di F011 ha questa firma; quella ibrida richiede anche lo spazio di embedding e va incapsulata da chi la inietta.
9. Il comando esce con 0 solo con stato `ready` e validazione completa; con 7 negli altri casi, e lo stato è nel documento.

**Prova su dati reali:** `monthasdevmind specs validate --source docs/specifications` su questa repository: 880 requisiti, 72 segnalazioni (1 major, 33 minor, 38 info), stato `needs_clarification`, exit 7 perché l'import è incompleto (il `.docx`). Nessuna contraddizione candidata. Le decisioni 5 e 6 e l'esclusione dei codici con cifre («F001», «D1») dalle sigle vengono dalla lettura di quel risultato.

**Guardie provate nei due versi:** ogni regola ha il caso colpevole e il caso innocente. Tolti dal codice, il controllo sull'ingresso vuoto, quello sulla validazione incompleta, il tetto di gravità delle segnalazioni assistite e il rifiuto delle regole sconosciute fanno fallire i test.

**Limiti residui:** non sono coperti i vincoli mutuamente esclusivi dichiarati né la lacuna «errore non specificato», elencati nel perimetro della scheda. La lacuna sui criteri di accettazione è per documento, non per singolo requisito: il legame requisito-criterio arriva con F049. Le sigle non definite restano rumorose sulle parole scritte in maiuscolo per enfasi. Sui dati reali le contraddizioni sono provate solo su casi costruiti: nelle 58 schede non ce ne sono.

**Verifiche eseguite il 2026-12-23** (contenitore `python:3.13-slim` senza rete, pytest 9 e Ruff):

| Comando | Esito |
|---|---|
| `pytest -q` (suite intera) | exit 0: 3598 passati, 193 saltati (gli stessi saltati di prima della modifica) |
| `ruff check src` | exit 0 |
| `ruff format --check src` | exit 0, 224 file già formattati |

**Approvazione umana:** in attesa. Il lavoro è in commit locali su un ramo di lavoro; nessun push.
