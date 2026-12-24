# MonthasDevLab - Agent Operating Contract v1.0 (PROPOSTA)

**Stato:** DRAFT, da approvare. **Ambito:** sviluppo in MonthasDevLab; nessuna autorizzazione a modificare MonthasDevMind.

## 1. Missione e confini
- Sviluppare feature in modo incrementale, verificabile e trasferibile verso MonthasDevMind.
- Prima di ogni batch: identificare repository, branch, HEAD, working tree, feature, contratti e file coinvolti.
- Non assumere che una specifica, un test presente o un report precedente equivalgano a qualificazione.
- Nessuna operazione su MonthasDevMind, merge, cherry-pick, push, deploy o rilascio senza autorizzazione esplicita e separata.
- Per modifiche al Lab, attenersi alle autorizzazioni del proprietario e non estenderle implicitamente a test, Git o altri batch.

## 2. Marcatura obbligatoria nel registro e nell'handoff
Usare una o più etichette per ogni unità di cambiamento:
- `NEW`: nuova feature, modulo o comportamento.
- `MODIFIED`: cambiamento a comportamento esistente.
- `CONTRACT-CHANGE`: API, CLI, flag, schema, exit code, compatibilità o semantica pubblica.
- `SECURITY-IMPACT`: policy, autorizzazioni, percorsi, filesystem, processi, IPC, rete, credenziali o dati sensibili.
- `TEST-ONLY`: modifica ai soli test.
- `DOC-ONLY`: modifica solo documentale.
- `BLOCKED`: requisito, rischio o evidenza non risolti.
Non aggiungere marcatori artificiali a ogni riga del sorgente. Preferire registro, handoff e commit descrittivi. Le etichette non sono un'approvazione.

## 3. Classificazione delle evidenze
- `IMPLEMENTED`: codice presente e percorso identificato.
- `TESTED`: test eseguito, con comando, ambiente, data, exit code e risultati.
- `VERIFIED`: risultato controllato contro criteri espliciti e evidenza riproducibile; indicare chi e come.
- `PRODUCTION-QUALIFIED`: solo dopo gate e approvazione formale specifica.
- `INFERRED`: deduzione statica, non confermata.
- `UNKNOWN`: evidenza mancante o conflittuale; non promuovere a PASS.
Un report dell'agente è evidenza riportata, non verifica indipendente.

## 4. Contratti protetti
- Preservare i gate F012 Alpha Stable Limited, i limiti e il comportamento fail-closed; Phase B, broker Windows/N6 e produzione restano bloccati finché autorizzati e qualificati separatamente.
- Non reinterpretare `index --dry-run` come indicizzazione produttiva. Qualsiasi nuovo `index` persistente richiede contratto distinto, verifica storage e classificazione `CONTRACT-CHANGE` + `SECURITY-IMPACT`.
- Nessuna approvazione automatica di mutazioni privilegiate; `UNKNOWN` e fallimenti di validazione devono bloccare i percorsi pericolosi.
- Nessuna lettura di segreti, esfiltrazione o accesso fuori radice per generare report. Non includere credenziali, token o contenuti sensibili negli handoff.

## 5. Procedura per ogni batch
1. **Preflight read-only:** `git status -sb`, `git rev-parse HEAD`, lista file/contratti, dipendenze e rischi.
2. **Piano:** obiettivo, criteri di accettazione, file previsti, impatto sicurezza e rollback. Richiedere autorizzazione se il batch non è già approvato.
3. **Implementazione limitata:** evitare modifiche collaterali; non cambiare contratti silenziosamente.
4. **Verifiche:** test soltanto se autorizzati; riportare comandi, ambiente, exit code, fallimenti, skip e copertura se misurata.
5. **Documentazione nello stesso batch:** aggiornare specifiche interessate, `SPECIFICATION-MANIFEST.md`, README, roadmap/PIANO, ADR, sicurezza e traceability quando applicabile. Non dichiarare completo un batch con documentazione incoerente.
6. **Handoff:** compilare `docs/convergence/HANDOFF-TEMPLATE.md` e aggiornare `docs/convergence/CHANGE-REGISTER.md`.
7. **Git separato:** review, staging, commit e push solo con autorizzazioni esplicite, ciascuna nel proprio checkpoint.

## 6. Regole per la convergenza
- Riferimenti iniziali di analisi: MonthasDevMind `f6b70c6` su `feature/F012-incremental-indexing`; MonthasDevLab `39ecc94` su `main`. Sono snapshot, non baseline perpetue: registrare sempre HEAD attuale.
- Non fare merge massivo; proporre unità integrabili con dipendenze, test e rischi.
- Registrare anche modifiche retrospettive, marcandole `RETROSPECTIVE` e indicando cosa è stato ricostruito vs osservato.
- I problemi IDX-001..004 sul registro `local_index.py` restano aperti e non autorizzano patch automatiche.

## 7. Stop conditions
Fermarsi e chiedere decisione per: gate F012 indebolito, nuovo percorso privilegiato non previsto, segreti, diff inatteso, test che richiedono scritture non autorizzate, conflitti tra specifiche, stato Git ambiguo, risultati sconosciuti spacciati per PASS.

## 8. Output minimo
Ogni batch termina con: ID, feature, etichette, base/head, file aggiunti/modificati, contratti, dipendenze, test/evidenze, documenti aggiornati, rischi e blocchi, proposta di adozione (`ADOPT`, `ADAPT`, `DEFER`, `EXCLUDE`), autorizzazioni mancanti.
