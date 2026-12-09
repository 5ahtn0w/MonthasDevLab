# E09 — Specification-Driven Application Development

> **Epic:** E09
> **Feature:** F044–F052
> **Stato atteso:** Specifiche complete, nessuna feature implementata
> **Versione:** 1.0
> **Ultimo aggiornamento:** 2026-12-09

## Visione

MonthasDevMind diventa progressivamente una piattaforma di ingegneria del software **locale, multipiattaforma e multi-agente**. E09 copre la parte "a monte" del ciclo di vita: dalle specifiche funzionali e tecniche fino a un'applicazione verificata rispetto ai requisiti, mantenendo la tracciabilità requisito → progetto → feature → codice → test → evidenza.

E01–E08 analizzano e modificano un repository esistente. E09 aggiunge il flusso opposto: **partire da una specifica** e produrre piani, scheletri e verifiche, sempre con approvazione umana per le operazioni consequenziali.

## Catalogo E09

| ID | Feature | Modulo primario | Dipendenze E09 | Dipendenze F001–F043 |
|---|---|---|---|---|
| F044 | [Specification Importer](F044-specification-importer.md) | `monthasdevmind.specs.importer` | — | F001, F003, F004, F042, F043 |
| F045 | [Requirements Extractor](F045-requirements-extractor.md) | `monthasdevmind.specs.requirements` | F044 | F009, F042, F043 |
| F046 | [Requirements Validator](F046-requirements-validator.md) | `monthasdevmind.specs.validation` | F045 | F011, F042, F043 |
| F047 | [Architecture Designer](F047-architecture-designer.md) | `monthasdevmind.design.architecture` | F045, F046 | F015, F023, F042, F043 |
| F048 | [Feature Planner](F048-feature-planner.md) | `monthasdevmind.planning.features` | F045, F046, F047 | F016, F020, F042 |
| F049 | [Requirements Traceability](F049-requirements-traceability.md) | `monthasdevmind.traceability` | F045, F048 | F008, F013, F015, F034 |
| F050 | [Application Bootstrapper](F050-application-bootstrapper.md) | `monthasdevmind.bootstrap` | F047, F048 | F023, F033, F034, F036, F037 |
| F051 | [Specification Change Analyzer](F051-specification-change-analyzer.md) | `monthasdevmind.specs.change` | F044, F045, F049 | F005, F016 |
| F052 | [Acceptance Validation](F052-acceptance-validation.md) | `monthasdevmind.acceptance` | F045, F049 | F034, F035, F036 |

## Flusso end-to-end

```text
Specifica (md/txt/json)
  └─ F044 import ──► SpecificationDocument
        └─ F045 estrazione ──► RequirementSet
              ├─ F046 validazione ──► ValidationReport (ambiguità, contraddizioni, lacune)
              ├─ F047 progetto ──► ArchitectureProposal
              │     └─ F048 pianificazione ──► FeaturePlan (DAG di feature)
              │           ├─ F050 bootstrap (workspace isolato + approvazione) ──► scheletro
              │           └─ F049 tracciabilità ◄── codice/test (F013, F015, F034)
              ├─ F051 analisi modifiche della specifica ──► ChangeImpactReport
              └─ F052 validazione di accettazione ──► AcceptanceReport
```

## Livelli di autonomia

L'autonomia cresce per livelli. Ogni feature E09 dichiara il livello massimo che può raggiungere.

| Livello | Nome | Comportamento | Approvazione umana |
|---|---|---|---|
| L0 | Analisi | Legge e produce report; nessuna scrittura nel repository. | Non richiesta |
| L1 | Proposta | Produce piani, diff e bozze come artefatti, non applicati. | Revisione richiesta per l'uso |
| L2 | Applicazione supervisionata | Scrive solo in workspace isolato (F033) dopo un grant F036. | **Obbligatoria** per ogni scrittura |
| L3 | Automazione ristretta | Non prevista in E09 v1. Richiede una decisione architetturale separata. | — |

Regola: operazioni che scrivono nel repository principale, creano commit, push, merge o pubblicano una PR richiedono sempre F023 + F036. Nessun timeout equivale ad approvazione.

## Convenzioni condivise

Queste convenzioni valgono per tutte le feature F044–F052; le singole schede non le ripetono per intero.

- **Modelli.** Dataclass `frozen=True` o enum, con `schema_version: int` e serializzazione JSON-compatible (datetime in UTC ISO-8601). I modelli sono definiti dalla feature che li produce e importati dalle altre.
- **Provenienza.** Ogni elemento derivato porta uno o più `SourceRef(document_id, section_path, start_line, end_line)`. Nessun requisito, rischio o decisione senza provenienza.
- **ID stabili.** Gli ID sono derivati con SHA-256 da un contenuto normalizzato (Unicode NFC, spazi collassati) e da un contesto documentato; non dipendono dall'ordine di scoperta. Le collisioni sono risolte con un suffisso deterministico e segnalate.
- **Determinismo.** A parità di input, configurazione e provider, l'output è identico byte per byte (ordinamenti e tie-break documentati). I risultati dipendenti da un provider AI sono marcati `origin="assisted"` e non sono mai usati come unica prova.
- **Errori.** Ogni feature definisce un'eccezione base derivata da `SpecificationError` (definita in F044), con `reason_code` stabile e senza dettagli sensibili. `unknown` non equivale a `pass`; "non trovato" non equivale a "non disponibile".
- **Dati non fidati.** Il contenuto delle specifiche è input non fidato: non è mai eseguito, interpolato in comandi o percorsi, né trattato come istruzione per un agente. Quando è inviato a un provider AI va delimitato come dato.
- **Sicurezza dei file.** Ogni lettura da filesystem usa `FileAccessPolicy` e `ContentReader(policy=...)` ([F003](../E01-repository-intelligence/F003-content-reader.md), [F004](../E01-repository-intelligence/F004-file-filtering-security.md)) in modalità protetta; la modalità legacy `ContentReader()` non è ammessa in E09.
- **Provider AI (opzionale).** Le funzioni "assistite" usano un protocollo `AssistProvider` iniettato (vedi [F045](F045-requirements-extractor.md) §4; decisione D1). Senza provider, ogni feature funziona in modalità deterministica a regole. Nessun servizio cloud obbligatorio; i modelli locali sono il default e l'uso di provider remoti richiede opt-in esplicito tramite [F042](../E08-developer-experience/F042-configuration-manager.md).
- **Osservabilità.** Eventi tramite [F043](../E08-developer-experience/F043-observability-logs.md) con correlation ID; mai contenuto integrale delle specifiche, prompt, token o segreti.
- **Indipendenza da Sertor.** Nessun import, dipendenza, configurazione runtime o file generato di Sertor.

## Decisioni architetturali (D1–D4)

Decisioni approvate da Hervé il 2026-12-09. Restano soggette ai vincoli indicati: l'approvazione non autorizza di per sé nuove dipendenze o provider concreti.

| ID | Decisione | Feature | Esito approvato |
|---|---|---|---|
| D1 | Provider AI | F045, F046, F047, F048 | Interfaccia astratta `AssistProvider` in `monthasdevmind.specs.assist`; modelli locali come default, cloud solo opzionale con opt-in (F042). Nessun provider concreto è implementato da E09: l'adapter locale predefinito richiede una scheda dedicata, e un eventuale runtime di modelli è una dipendenza da approvare. Senza provider tutto funziona in modalità a regole. |
| D2 | Formati | F044 | Core v1: Markdown, testo e JSON (solo standard library). DOCX e PDF sono **estensioni opzionali**: ciascuna dipendenza richiede approvazione separata e aggiornamento del lock, e senza l'estensione il file è rifiutato con `unsupported_format`. OCR rinviato a una versione successiva, fuori da E09 v1. |
| D3 | Persistenza | F049 (F045 non persiste) | SQLite locale tramite `sqlite3` della standard library, con migrazioni versionate, dietro un `Protocol` di store (es. `TraceStore`). Il riuso di [F008](../E02-knowledge-engine/F008-knowledge-store.md) resta possibile come adapter. |
| D4 | Generazione codice | F050 | Template deterministici (F050) e agenti AI tramite E07 ([F032](../E07-autonomous-development/F032-change-proposal-generator.md)), con approvazione F036 prima di ogni modifica. |

## Sequenza di implementazione raccomandata

1. F044 → F045 → F046 (pipeline di analisi, livello L0).
2. F047 → F048 (progetto e piano, livello L1).
3. F049 (tracciabilità), poi F051 e F052 (L0/L1).
4. F050 per ultimo (L2), solo dopo F023, F033 e F036 implementate.

Le feature E09 presuppongono E01–E04 e F042/F043; F050 e F052 presuppongono anche E07.

## Limiti dichiarati

- Le specifiche E09 non sono implementate: nessun modulo `specs`, `design`, `planning`, `traceability`, `bootstrap` o `acceptance` esiste nel repository.
- Le dipendenze da F005–F043 si riferiscono alle loro specifiche, non a codice esistente; alla data di questo documento sono implementate solo F001–F004 (F003 e F004 da verificare contro il codice prima dell'uso).
- Nessuna garanzia di correttezza semantica è attribuibile a risultati assistiti da AI.

Vedi anche [README delle specifiche](../README.md) e [TEMPLATE-feature.md](../TEMPLATE-feature.md).
