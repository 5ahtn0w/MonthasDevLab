# MonthasDevMind — Specifiche delle feature

Questa cartella contiene le specifiche operative complete delle **52 feature** di MonthasDevMind (F001–F043 e l'epic E09, F044–F052). Ogni scheda definisce obiettivo, perimetro, dipendenze, requisiti, contratti, sicurezza, test, accettazione, verifiche e un prompt operativo per implementare **una sola feature alla volta**.

## Principi non negoziabili

- Python 3.13; gestione dipendenze e comandi tramite `uv`.
- Standard library preferita; ogni nuova dipendenza deve essere motivata, pin/lock aggiornata e verificata.
- Architettura modulare, type hints completi sulle API pubbliche e docstring sui contratti non ovvi.
- Funzionamento locale per default; integrazioni cloud solo opzionali e con opt-in esplicito.
- Nessuna dipendenza runtime, import, file generato o configurazione obbligatoria di Sertor.
- Compatibilità con le API e i test esistenti; modifiche breaking richiedono decisione architetturale separata.
- Determinismo ove possibile: ordinamenti, ID, serializzazioni e tie-break devono essere documentati.
- Nessun commit, push, merge o modifica distruttiva durante l’implementazione senza approvazione umana esplicita.

## Epic

- **E01 — Repository Intelligence:** Esplorare il repository in modo sicuro e produrre una rappresentazione affidabile di file, metadati e modifiche. Feature F001–F005.
- **E02 — Knowledge Engine:** Trasformare codice e documentazione in conoscenza persistente, indicizzabile e ricercabile localmente. Feature F006–F012.
- **E03 — Code Intelligence:** Comprendere simboli, dipendenze, impatti e qualità del codice tramite analisi verificabili. Feature F013–F017.
- **E04 — Agent Framework:** Definire agenti specializzati, coordinamento, memoria e politiche di esecuzione con controllo umano. Feature F018–F023.
- **E05 — Continuous Monitoring:** Rilevare e analizzare cambiamenti in modo incrementale, schedulato e tracciabile. Feature F024–F027.
- **E06 — Recommendation Engine:** Generare, ordinare, storicizzare e migliorare raccomandazioni fondate su evidenze. Feature F028–F031.
- **E07 — Autonomous Development:** Preparare modifiche in ambienti isolati, verificarle e sottoporle ad approvazione umana. Feature F032–F037.
- **E08 — Developer Experience:** Offrire CLI, MCP, integrazione editor, configurazione e osservabilità coerenti. Feature F038–F043.
- **E09 — Specification-Driven Application Development:** Importare specifiche, estrarre e validare requisiti, progettare l'architettura, pianificare feature, mantenere la tracciabilità e validare l'accettazione, con autonomia progressiva e approvazione umana per le operazioni consequenziali. Feature F044–F052. Vedi [README E09](E09-specification-driven-development/README.md).

## Catalogo completo

| ID | Feature | Epic | Stato iniziale | Dipendenze |
|---|---|---|---|---|
| F001 | [Repository Scanner](E01-repository-intelligence/F001-repository-scanner.md) | E01 | Implementata da verificare | — |
| F002 | [File Metadata Extraction](E01-repository-intelligence/F002-file-metadata-extraction.md) | E01 | Implementata da verificare | F001 |
| F003 | [Content Reader](E01-repository-intelligence/F003-content-reader.md) | E01 | Da implementare | F001, F002 |
| F004 | [File Filtering & Security](E01-repository-intelligence/F004-file-filtering-security.md) | E01 | Da implementare | F001, F002, F003 |
| F005 | [Repository Change Detection](E01-repository-intelligence/F005-repository-change-detection.md) | E01 | Da implementare | F001, F002, F004 |
| F006 | [Text Chunker](E02-knowledge-engine/F006-text-chunker.md) | E02 | Da implementare | F003, F004 |
| F007 | [Code-Aware Chunker](E02-knowledge-engine/F007-code-aware-chunker.md) | E02 | Da implementare | F006 |
| F008 | [Knowledge Store](E02-knowledge-engine/F008-knowledge-store.md) | E02 | Da implementare | F002, F006 |
| F009 | [Embedding Provider](E02-knowledge-engine/F009-embedding-provider.md) | E02 | Da implementare | F006, F008, F042 |
| F010 | [Semantic Search](E02-knowledge-engine/F010-semantic-search.md) | E02 | Da implementare | F008, F009 |
| F011 | [Hybrid Search](E02-knowledge-engine/F011-hybrid-search.md) | E02 | Da implementare | F008, F010 |
| F012 | [Incremental Indexing](E02-knowledge-engine/F012-incremental-indexing.md) | E02 | Da implementare | F005, F007, F008, F009, F011 |
| F013 | [Symbol Extraction](E03-code-intelligence/F013-symbol-extraction.md) | E03 | Da implementare | F003, F004 |
| F014 | [Dependency Analyzer](E03-code-intelligence/F014-dependency-analyzer.md) | E03 | Da implementare | F013 |
| F015 | [Code Graph](E03-code-intelligence/F015-code-graph.md) | E03 | Da implementare | F013, F014, F008 |
| F016 | [Change Impact Analysis](E03-code-intelligence/F016-change-impact-analysis.md) | E03 | Da implementare | F011, F015 |
| F017 | [Code Quality Analyzer](E03-code-intelligence/F017-code-quality-analyzer.md) | E03 | Da implementare | F013, F014, F042 |
| F018 | [Base Agent](E04-agent-framework/F018-base-agent.md) | E04 | Da implementare | F011, F042, F043 |
| F019 | [Agent Registry](E04-agent-framework/F019-agent-registry.md) | E04 | Da implementare | F018 |
| F020 | [Agent Orchestrator](E04-agent-framework/F020-agent-orchestrator.md) | E04 | Da implementare | F018, F019, F021, F023 |
| F021 | [Agent Communication](E04-agent-framework/F021-agent-communication.md) | E04 | Da implementare | F018 |
| F022 | [Agent Memory](E04-agent-framework/F022-agent-memory.md) | E04 | Da implementare | F008, F018, F021 |
| F023 | [Agent Execution Policies](E04-agent-framework/F023-agent-execution-policies.md) | E04 | Da implementare | F018, F019, F042 |
| F024 | [Git Change Watcher](E05-continuous-monitoring/F024-git-change-watcher.md) | E05 | Da implementare | F005, F012, F023 |
| F025 | [Scheduled Analysis](E05-continuous-monitoring/F025-scheduled-analysis.md) | E05 | Da implementare | F012, F017, F020, F042, F043 |
| F026 | [Pull Request Analyzer](E05-continuous-monitoring/F026-pull-request-analyzer.md) | E05 | Da implementare | F016, F017, F020 |
| F027 | [Analysis History](E05-continuous-monitoring/F027-analysis-history.md) | E05 | Da implementare | F008, F025, F026 |
| F028 | [Recommendation Generator](E06-recommendation-engine/F028-recommendation-generator.md) | E06 | Da implementare | F016, F017, F020 |
| F029 | [Recommendation Scoring](E06-recommendation-engine/F029-recommendation-scoring.md) | E06 | Da implementare | F028 |
| F030 | [Recommendation History](E06-recommendation-engine/F030-recommendation-history.md) | E06 | Da implementare | F027, F028, F029 |
| F031 | [Recommendation Feedback](E06-recommendation-engine/F031-recommendation-feedback.md) | E06 | Da implementare | F030 |
| F032 | [Change Proposal Generator](E07-autonomous-development/F032-change-proposal-generator.md) | E07 | Da implementare | F016, F028, F023 |
| F033 | [Isolated Workspace](E07-autonomous-development/F033-isolated-workspace.md) | E07 | Da implementare | F023, F032, F042 |
| F034 | [Automated Test Execution](E07-autonomous-development/F034-automated-test-execution.md) | E07 | Da implementare | F023, F033, F043 |
| F035 | [Change Validation](E07-autonomous-development/F035-change-validation.md) | E07 | Da implementare | F016, F017, F032, F034 |
| F036 | [Human Approval Workflow](E07-autonomous-development/F036-human-approval-workflow.md) | E07 | Da implementare | F023, F032, F035 |
| F037 | [Pull Request Preparation](E07-autonomous-development/F037-pull-request-preparation.md) | E07 | Da implementare | F033, F035, F036 |
| F038 | [CLI](E08-developer-experience/F038-cli.md) | E08 | Da implementare | F012, F016, F028, F036, F042, F043 |
| F039 | [MCP Server](E08-developer-experience/F039-mcp-server.md) | E08 | Da implementare | F011, F016, F028, F023, F042, F043 |
| F040 | [VS Code Integration](E08-developer-experience/F040-vscode-integration.md) | E08 | Da implementare | F038, F039 |
| F041 | [Developer Dashboard](E08-developer-experience/F041-developer-dashboard.md) | E08 | Da implementare | F027, F030, F043 |
| F042 | [Configuration Manager](E08-developer-experience/F042-configuration-manager.md) | E08 | Da implementare | — |
| F043 | [Observability & Logs](E08-developer-experience/F043-observability-logs.md) | E08 | Da implementare | F042 |
| F044 | [Specification Importer](E09-specification-driven-development/F044-specification-importer.md) | E09 | Da implementare | F001, F003, F004, F042, F043 |
| F045 | [Requirements Extractor](E09-specification-driven-development/F045-requirements-extractor.md) | E09 | Da implementare | F044 (opz. F009, F042, F043) |
| F046 | [Requirements Validator](E09-specification-driven-development/F046-requirements-validator.md) | E09 | Da implementare | F045 (opz. F011, F042, F043) |
| F047 | [Architecture Designer](E09-specification-driven-development/F047-architecture-designer.md) | E09 | Da implementare | F045, F046 (opz. F015, F023, F042, F043) |
| F048 | [Feature Planner](E09-specification-driven-development/F048-feature-planner.md) | E09 | Da implementare | F045, F046, F047 (opz. F016, F042) |
| F049 | [Requirements Traceability](E09-specification-driven-development/F049-requirements-traceability.md) | E09 | Da implementare | F045, F048 (F008, F013, F015, F034 via interfacce) |
| F050 | [Application Bootstrapper](E09-specification-driven-development/F050-application-bootstrapper.md) | E09 | Da implementare | F047, F048, F023, F033, F034, F036 |
| F051 | [Specification Change Analyzer](E09-specification-driven-development/F051-specification-change-analyzer.md) | E09 | Da implementare | F044, F045, F049 (opz. F005, F016) |
| F052 | [Acceptance Validation](E09-specification-driven-development/F052-acceptance-validation.md) | E09 | Da implementare | F045, F049, F034, F035, F036 |

## Ordine raccomandato

1. Verificare F001 e F002 contro il codice reale.
2. Implementare F003–F005 per completare ingestione e rilevamento modifiche.
3. Costruire F006–F012 in ordine, mantenendo storage e provider sostituibili.
4. Implementare F013–F017 prima del framework agenti, così gli agenti consumano evidenze reali.
5. Costruire F018–F023 con policy F023 prima di abilitare qualunque azione mutante.
6. Aggiungere monitoraggio F024–F027 e raccomandazioni F028–F031.
7. Implementare F032–F037 solo con workspace isolato, test e approvazione umana.
8. Completare l’esperienza F038–F043; F042 e F043 possono essere anticipate quando servono alle altre feature.
9. Implementare E09 (F044–F052) dopo E01–E04 e F042/F043: prima la pipeline di analisi F044 → F045 → F046, poi F047 → F048, poi F049, F051 e F052. F050 per ultimo, solo dopo F023, F033 e F036. Quattro decisioni architetturali (D1–D4) sono approvate e registrate nel [README E09](E09-specification-driven-development/README.md#decisioni-architetturali-d1d4).

## Come usare una scheda

1. Confermare lo stato reale ispezionando codice e test.
2. Leggere dipendenze e contratti; non implementare feature future per anticipazione.
3. Copiare il prompt operativo della scheda in GitHub Copilot Agent.
4. Revisionare il piano prima di modificare file.
5. Eseguire test e verifiche indicati.
6. Compilare il registro di esito solo con risultati realmente osservati.
7. Approvare separatamente commit e push.

## Convenzioni

- I percorsi nei documenti sono proposte architetturali: se il repository reale usa nomi diversi, preservare la compatibilità e documentare la decisione.
- “Implementata da verificare” significa che la conversazione precedente indica un’implementazione, ma la Definition of Done richiede ispezione diretta.
- “Da implementare” non autorizza modifiche automatiche.
- Gli esempi JSON sono contratti logici; i modelli Python devono essere tipizzati e versionati.
- Errori e fallback devono essere osservabili; `unknown` non equivale a `pass` e “non trovato” non equivale a “non disponibile”.

## Verifica documentale

Il pacchetto è valido quando:

- sono presenti esattamente 52 file `F###-*.md` con ID univoci F001–F052;
- ogni file contiene le 10 sezioni standard;
- non sono presenti segnaposto incompleti o collegamenti Markdown interni mancanti;
- ogni feature ha un prompt operativo, test specifici e criteri di accettazione;
- il manifest `SPECIFICATION-MANIFEST.md` riporta hash SHA-256 dei file.

Vedi anche [TEMPLATE-feature.md](TEMPLATE-feature.md) per lo standard editoriale e [SPECIFICATION-MANIFEST.md](SPECIFICATION-MANIFEST.md) per l’inventario verificato.
