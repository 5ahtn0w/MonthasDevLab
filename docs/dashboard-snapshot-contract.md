# Contratto di `DashboardSnapshot` (F041) — versione 0

Forma dei dati che il backend della dashboard consegna all'interfaccia. Va fissata prima di scrivere
backend e interfaccia, così i due lati lavorano in parallelo. Fonte dei requisiti:
`docs/specifications/E08-developer-experience/F041-developer-dashboard.md`.

## Regole

1. **Sola lettura.** Nessuna chiamata del backend modifica indice, storico o configurazione.
2. **Ogni sezione dichiara il proprio stato.** `state` vale `ok`, `partial`, `empty`, `unavailable` o
   `error`. `empty` è un risultato valido senza elementi; `unavailable` significa che il servizio che
   dovrebbe dare il dato non esiste o non è raggiungibile; `error` porta `diagnostics`. Un risultato
   parziale non viene mai presentato come completo.
3. **I nomi dei degradi sono quelli del motore**, senza traduzione: `index_missing`, `index_stale`,
   `index_incomplete`, `index_not_semantic`, `graph_stale`, `ollama_unavailable`,
   `freshness_unchecked`, `recommendations_truncated`, `ranked_truncated`, `findings_truncated`.
4. **Ordine deterministico.** Le raccomandazioni per `rank` crescente; a parità, per `stream_id`.
5. **Tempi in UTC ISO-8601**, percorsi relativi alla radice della repository con `/`.
6. **Paginazione.** `limit` predefinito 50, massimo 100; `next_cursor` nullo all'ultima pagina.
   Il cursore è opaco: si rimanda così com'è. `page.total` conta l'insieme filtrato, non la pagina.
   Un `limit` fuori intervallo, un cursore non valido o un filtro sconosciuto ricevono `400` con
   `{"error": "invalid_limit" | "invalid_cursor" | "invalid_filter" | "invalid_query"}`.
7. **Il testo che viene dalla repository è testo.** Il backend non produce HTML; l'interfaccia lo
   scrive con `textContent`.

## Forma

```json
{
  "schema": "dashboard-snapshot/0",
  "generated_at": "2026-12-22T19:30:00Z",
  "refresh_seconds": 5,
  "repository": { "name": "example", "root": "/abs/path", "head": "abc1234" },
  "degraded": [ { "code": "index_stale", "detail": "", "hint_command": "monthasdevmind index" } ],
  "sections": {
    "status": {
      "state": "ok",
      "diagnostics": ["freshness_unchecked"],
      "data": { "indexed": true, "files": 0, "chunks": 0, "vectors": 0, "mode": "semantic",
                "freshness": { "checked_at": "", "stale": false, "watcher": "watching",
                               "last_index_at": "", "last_index_status": "ok" } }
    },
    "recommendations": {
      "state": "partial",
      "diagnostics": ["recommendations_truncated"],
      "page": { "limit": 50, "next_cursor": null, "total": 0 },
      "data": [
        {
          "stream_id": "", "status": "", "category": "", "severity": "", "rule_id": "",
          "title": "", "target": "", "hypothesis": false, "updated_at": "", "regression": false,
          "score": 0, "priority": "", "rank": 1, "rank_reason": "", "breakdown": {}
        }
      ]
    },
    "trend": {
      "state": "ok", "diagnostics": [],
      "data": {
        "total": 0, "by_status": { "open": 0 },
        "by_category_status": [ { "category": "", "status": "", "count": 0 } ],
        "created_per_day": { "2026-12-22": 0 }, "regressions": 0
      }
    },
    "quality": {
      "state": "ok", "diagnostics": [],
      "data": {
        "complete": true,
        "counts": { "total": 0, "by_severity": {}, "by_tool": {} },
        "tools": [ { "name": "", "status": "", "reason": "", "truncated": false, "findings": 0 } ]
      }
    },
    "recent_analyses": {
      "state": "ok", "diagnostics": [],
      "data": [ { "run_id": "", "kind": "index", "trigger": "change", "status": "ok", "finished_at": "",
                  "duration_ms": 0, "counts": { "indexed": 0 }, "reason": "", "correlation_id": "" } ]
    },
    "pending_approvals": { "state": "unavailable", "diagnostics": ["autonomy_missing"], "data": [] },
    "errors": {
      "state": "ok", "diagnostics": [],
      "page": { "limit": 50, "next_cursor": null, "total": 0 },
      "data": [ { "at": "", "level": "", "operation": "", "code": "", "message": "", "correlation_id": "" } ]
    }
  }
}
```

## Stati e diagnostiche per sezione

Corretto sul codice del backend (22/12): i punti sotto sostituiscono ciò che l'esempio lasciava intendere.

| Sezione | Stati possibili | Diagnostiche |
|---|---|---|
| `status` | `ok`; `partial` se l'ultimo giro d'indice non è arrivato in fondo; `empty` con `data: {"indexed": false}` se la repository non è mai stata indicizzata; `unavailable` se il registro dei percorsi manca | `freshness_unchecked` sempre quando indicizzata; `index_incomplete`, `index_missing`, `index_stale` |
| `recommendations` | `ok`, `empty` (storico presente, nessun elemento per quel filtro), `unavailable` (storico mai scritto), `error` | `recommendation_history_missing`, `read_failed:<Tipo>`. Avere più pagine non è `partial`: `recommendations_truncated` non viene emesso |
| `trend` | come `recommendations` | come `recommendations` |
| `quality` | `ok`, `partial` (uno strumento manca o è troncato), `unavailable` senza indice, `error` | `tool_<stato>:<nome>` per ogni strumento non `ok` (per esempio `tool_unavailable:ruff`), `findings_truncated`, `graph_stale`, `index_missing` |
| `errors` | `ok`, `empty` (registro presente, nessun errore), `unavailable` (nessun registro su file), `error` | `error_log_missing`, `read_failed:<Tipo>` |
| `recent_analyses` | `ok`, `empty` (storico presente, nessuna analisi), `unavailable` (il monitor non ha mai girato), `error` | `analysis_history_missing`, `read_failed:<Tipo>` |
| `pending_approvals` | `ok`, `empty` (registro presente, nessuna richiesta in attesa), `unavailable` (nessun registro), `error` | `autonomy_missing`, `read_failed:<Tipo>` |

- `refresh_seconds` dice all'interfaccia ogni quanto richiedere l'istantanea (configurabile, minimo 1).
  Il rapporto di qualità è riusato dal backend finché l'indice non cambia, per al più 60 secondi.
- `status.data.mode` vale `semantic` solo se ogni chunk ha il suo vettore, altrimenti `lexical`.
- `status.data.freshness` c'è solo se il monitor (`monthasdevmind monitor run`) ha scritto il suo
  stato. La diagnostica dice come leggerlo: nessuna = il monitor ha guardato negli ultimi tre
  intervalli (almeno 90 s), è in ascolto e non ci sono modifiche da indicizzare; `index_stale` =
  ci sono modifiche viste e non ancora indicizzate con esito `ok`; `freshness_unchecked` = monitor
  mai partito, fermo, degradato o con un controllo troppo vecchio. Il campo `stale` da solo non
  basta: va letto insieme alla diagnostica.
- `recent_analyses`: solo analisi concluse, dalla più recente. `kind` vale `index`, `quality`,
  `pull_request` o `recommendations` (aggiornamento dello storico delle raccomandazioni: i conteggi
  sono `created`, `updated`, `unchanged`, `regressions`, `reopened`, `observed_closed`,
  `skipped_superseded`, `skipped`, solo quelli diversi da zero). `correlation_id` è l'identificativo
  dell'operazione, lo stesso che compare nelle righe di `errors`: lega un'analisi al suo registro;
  stringa vuota se l'analisi non ne ha uno. `trigger` vale `startup`, `change`, `schedule` o `manual`; `status` è uno stato
  finale (`ok`, `partial`, `failed`, `cancelled`, `timed_out`, `skipped`, `unavailable`).
- `recommendations`: `rank` è calcolato sull'insieme filtrato (con `status=open` la prima ha `rank` 1).
  `updated_at` è in UTC con `Z`. I filtri `status` e `category` accettano solo i valori del motore.
- `errors`: righe dal più recente. `level` vale `DENIED` per i rifiuti del registro di audit degli
  agenti, `ERROR`, `CRITICAL` o `WARNING` per le righe del log su file (solo se il log è in formato
  JSON). I campi assenti sono stringhe vuote, mai `null`.
- `degraded` raccoglie, senza ripetizioni, i degradi che un comando risolve; `detail` è il nome della
  sezione che lo ha segnalato.
- Nel corpo JSON i caratteri `<`, `>` e `&` sono scritti come sequenze `\u003c`, `\u003e`, `\u0026`:
  dopo `JSON.parse` il testo è identico all'originale.

## Da dove viene ogni sezione

| Sezione | Origine nel codice | Disponibile |
|---|---|---|
| `status` | stato dell'indice come in `integrations/mcp/tools.py` (`index_status`) | sì |
| `recommendations` | `RecommendationView.to_json` e `ScoredRecommendation.to_json` (`recommendations/history.py`, `scoring.py`) | sì |
| `trend` | `trend()` in `recommendations/history.py` | sì |
| `quality` | `QualityReport.to_json` (`intelligence/quality.py`) | sì |
| `errors` | `AuditLog.read()` (`observability.py`); le metriche in memoria non si mostrano | sì, solo ciò che è su file |
| `recent_analyses` | `AnalysisRunRecord.to_json` (`monitoring/history.py`), le 20 analisi concluse più recenti | sì: `unavailable` con `analysis_history_missing` finché il monitor non ha girato |
| `pending_approvals` | registro delle approvazioni (F036) | sì: `unavailable` con `autonomy_missing` finché non esiste un registro, `empty` se nessuna richiesta è in attesa |

## Punti d'accesso locali

- `GET /api/snapshot` → l'istantanea intera, con la prima pagina delle sezioni paginate.
- `GET /api/recommendations?cursor=…&limit=…&status=…&category=…` → pagine successive e filtri.
- `GET /api/errors?cursor=…&limit=…` → pagine successive del registro.
- `GET /api/proposal?id=cp-…` → una proposta in attesa di decisione con il suo diff intero (risposta 18B
  dell'autore): `{ "schema": "dashboard-proposal/0", "proposal_id", "intent", "rationale", "base_sha",
  "risk_level", "origin", "diff" }`. `diff` è il testo unificato per intero, senza tetto di righe (il tetto
  è quello del motore, 1 MB), oppure `null` se la proposta è solo un piano. Risponde solo per le proposte
  che hanno una richiesta in attesa in `pending_approvals`: decisa, scaduta o sconosciuta → `404`
  `not_found`; identificativo malformato → `400` `invalid_id`; archivio illeggibile → `500` `read_failed`.
  L'archivio si apre in sola lettura e non viene mai creato da qui.
- `GET /api/recommendation?id=rh-…` → una raccomandazione per intero: la riga della classifica come
  in `recommendations.data` (posizione calcolata sull'insieme senza filtri) più
  `"schema": "dashboard-recommendation/0"` e `recommendation`, il documento del motore con
  `description`, `proposed_solution`, `verification_steps`, `evidence` (`kind`, `source`, `ref`,
  `file`, `line`, `detail`), `affected_files`, `confidence`, `effort`, `impact`, `change_risk`
  (`null` = non misurato). Sconosciuta, o storico mai scritto → `404` `not_found`; identificativo
  malformato → `400` `invalid_id`; storico illeggibile → `500` `read_failed`. L'interfaccia la
  chiede quando si apre una voce, anche una che non sta nelle pagine già caricate.
- Ascolto su `127.0.0.1`, porta configurabile (`dashboard.port`, predefinita 8741, oppure `--port`);
  un indirizzo non locale è rifiutato. Ogni metodo diverso da `GET` riceve `405` con `Allow: GET`;
  una richiesta con `Host` non locale riceve `403`.
- Ogni altro percorso serve un file di `src/monthasdevmind/dashboard/static/` (`/` → `index.html`),
  solo con estensione `.html`, `.css`, `.js`, `.json`, `.svg`, `.png`, `.ico`, `.woff2`. La CSP vieta
  script e stili in linea e ogni risorsa esterna: script e fogli di stile vanno in file propri.
  Senza interfaccia installata `/` risponde `404` con `interface_not_installed` e le API funzionano.
- Avvio: `monthasdevmind dashboard --repository ROOT`; `--snapshot` stampa l'istantanea ed esce.

## Cambi di versione

Un campo aggiunto non cambia `schema`. Un campo tolto, rinominato o con significato diverso porta
`dashboard-snapshot/1` e una nota qui. Chi trova un campo sbagliato rispetto al codice corregge
questo file nello stesso commit della correzione.

## Approvazioni in attesa

`pending_approvals.data` elenca le richieste senza decisione e non scadute, dalla più vecchia.
La dashboard le mostra soltanto: la decisione si prende dal comando indicato in `decide_command`,
con il nome di chi decide. Il permesso monouso non compare mai nell'istantanea.

```json
{
  "request_id": "ar-…", "proposal_id": "cp-…",
  "action": "apply_working_tree", "target": "ramo di destinazione",
  "requested_at": "2026-12-22T19:30:00Z", "expires_at": "2026-12-25T19:30:00Z",
  "changed_files": ["update:src/a.py"], "tests_passed": true,
  "blockers": [], "unknown": [], "risks": [],
  "decide_command": "monthasdevmind autonomy decide --id cp-…"
}
```

`tests_passed` è vero solo se il piano di test aveva almeno un comando e tutti sono passati.
Con `blockers` non vuoto la richiesta resta visibile ma non può essere approvata.
