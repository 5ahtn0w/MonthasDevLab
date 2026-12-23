"""I cinque agenti iniziali di F020: deterministici, senza LLM, in sola lettura.

Ognuno usa solo ``context.tools`` (quindi passa da F023) e produce affermazioni con
evidenza. Uno strumento mancante, un indice vecchio o una policy che nega non diventano
«nessun problema»: diventano diagnostica e ``complete=False``.

| Agente | Strumenti | Cosa afferma |
|---|---|---|
| architect | ``graph`` | cicli fra moduli (``module_cycles``), moduli più importati |
| codereviewer | ``quality`` / ``quality_ruff``, ``memory`` | esito della qualità, file da guardare, cicli (MDM005); allega le note di progetto che citano quei file |
| testing | ``impact`` | se un bersaglio ha test collegati; i test **non** vengono eseguiti |
| security | ``risky_calls`` | chiamate a rischio (eval/exec, shell, deserializzazione) |
| documentation | ``docstrings`` (+ ``impact`` se c'è un bersaglio) | copertura delle docstring |
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from monthasdevmind.agents.base import (
    AgentContext,
    AgentRequest,
    AgentResult,
    AgentStatus,
    BaseAgent,
    Claim,
    Diagnostic,
    Evidence,
)
from monthasdevmind.agents.policy import PolicyDenied

__all__ = [
    "STANDARD_AGENTS",
    "ArchitectAgent",
    "CodeReviewerAgent",
    "DocumentationAgent",
    "SecurityAgent",
    "TestingAgent",
]

READ = frozenset({"read_repository"})
RECALL = READ | {"search_knowledge"}
EVIDENCE_CAP = 20


class _ToolAgent(BaseAgent):
    async def _call(
        self, context: AgentContext, tool: str, args: Mapping[str, Any]
    ) -> tuple[Mapping[str, Any] | None, Diagnostic | None]:
        context.cancellation.raise_if_cancelled()
        try:
            data = await context.tools.call(tool, args)
        except PolicyDenied as denied:
            return None, Diagnostic(f"policy_{denied.decision.reason}", detail=tool)
        except LookupError:
            return None, Diagnostic("tool_unavailable", detail=tool)
        if "error" in data:
            return None, Diagnostic(str(data["error"]), detail=tool)
        return data, None

    async def _recall(
        self, context: AgentContext, files: list[str]
    ) -> tuple[list[dict[str, Any]], list[Diagnostic]]:
        """Note di progetto (F022) che citano ``files``, più recenti prima.

        La memoria è un aiuto, non un requisito: se non si legge l'esito dell'agente
        non cambia, ma lo dice una diagnostica (un vuoto non è «nessuna nota»).
        """
        data, diag = await self._call(context, "memory", {})
        if diag or data is None:
            code = diag.code if diag else "unknown"
            return [], [Diagnostic("memory_unavailable", "info", code)]
        wanted = {f"file:{path}" for path in files}
        notes = [
            {
                "id": note["id"],
                "scope": note["scope"],
                "summary": note["summary"],
                "files": sorted(ref[5:] for ref in wanted & set(note["evidence_refs"])),
            }
            for note in data["notes"]
            if wanted & set(note["evidence_refs"])
        ]
        extra = [Diagnostic("memory_truncated", "info")] if data["truncated"] else []
        return notes, extra

    def _failed(self, diag: Diagnostic, what: str) -> AgentResult:
        return AgentResult(
            AgentStatus.FAILED,
            f"{what}: {diag.code}",
            diagnostics=(diag,),
            complete=False,
        )


class ArchitectAgent(_ToolAgent):
    name = "architect"
    version = "1.0"
    capabilities = READ
    description = "struttura dei moduli e cicli di import dal grafo del codice"

    async def execute(
        self, request: AgentRequest, context: AgentContext
    ) -> AgentResult:
        data, diag = await self._call(context, "graph", {})
        if diag:
            return self._failed(diag, "grafo non disponibile")
        cycles = data["cycles"]
        if cycles:
            evidence = tuple(
                Evidence("module", " -> ".join(c)) for c in cycles[:EVIDENCE_CAP]
            )
            claim = Claim("module_cycles", "present", evidence, f"{len(cycles)} cicli")
        else:
            evidence = (
                Evidence("tool", "graph", detail=f"snapshot {data['snapshot_id']}"),
            )
            claim = Claim("module_cycles", "none", evidence)
        summary = f"{data['modules']} moduli, {len(cycles)} cicli di import"
        return AgentResult(
            AgentStatus.SUCCEEDED,
            summary,
            claims=(claim,),
            artifacts={
                "modules": data["modules"],
                "top_imported": data["top_imported"],
            },
            evidence=evidence,
        )


class CodeReviewerAgent(_ToolAgent):
    name = "codereviewer"
    version = "1.1"
    capabilities = RECALL
    description = (
        "qualità del codice (metriche AST, regole sul grafo, Ruff a richiesta)"
    )

    async def execute(
        self, request: AgentRequest, context: AgentContext
    ) -> AgentResult:
        tool = "quality_ruff" if request.inputs.get("ruff") else "quality"
        data, diag = await self._call(context, tool, {})
        if diag:
            return self._failed(diag, "qualità non disponibile")
        findings = data["findings"]
        by_file: dict[str, list[dict[str, Any]]] = {}
        for f in findings:
            if f["severity"] in ("error", "warning"):
                by_file.setdefault(f["file"], []).append(f)
        claims = []
        for path in sorted(by_file)[:EVIDENCE_CAP]:
            ev = tuple(
                Evidence("finding", f"{f['rule_id']}@{path}", f["line"])
                for f in by_file[path][:5]
            )
            claims.append(Claim(f"file:{path}", "needs_attention", ev))
        graph_tool = next((t for t in data["tools"] if t["name"] == "graph"), None)
        diagnostics = [
            Diagnostic(f"tool_{t['status']}", "warning", t["name"])
            for t in data["tools"]
            if t["status"] != "ok"
        ]
        truncated = bool(data.get("findings_truncated"))
        if truncated:
            diagnostics.append(Diagnostic("findings_truncated", "warning"))
        if len(by_file) > EVIDENCE_CAP:
            diagnostics.append(
                Diagnostic(
                    "claims_capped", "info", f"{EVIDENCE_CAP}/{len(by_file)} file"
                )
            )
        cyc = [f for f in findings if f["rule_id"] == "MDM005"]
        # «nessun ciclo» solo se il grafo ha girato e la lista non è stata tagliata
        if graph_tool and graph_tool["status"] == "ok" and (cyc or not truncated):
            cyc = [f for f in findings if f["rule_id"] == "MDM005"]
            ev = tuple(
                Evidence("finding", f"MDM005@{f['file']}", f["line"]) for f in cyc
            )
            claims.append(
                Claim(
                    "module_cycles",
                    "present" if cyc else "none",
                    ev or (Evidence("tool", "quality:graph"),),
                )
            )
        notes, recall = await self._recall(context, sorted(by_file)[:EVIDENCE_CAP])
        diagnostics += recall
        counts = data["counts"]
        verdict = "issues" if by_file else "clean"
        overall = Claim(
            "code_quality",
            verdict,
            (Evidence("tool", tool, detail=f"{counts['total']} finding"),),
        )
        return AgentResult(
            AgentStatus.SUCCEEDED,
            f"qualità: {counts['total']} finding, {len(by_file)} file da guardare"
            + (f", note in memoria su quei file: {len(notes)}" if notes else ""),
            claims=(overall, *claims),
            artifacts={
                "counts": counts,
                "truncated": data.get("findings_truncated"),
                "memory_notes": notes,
            },
            diagnostics=tuple(diagnostics),
            complete=bool(data["complete"]) and not truncated,
        )


class TestingAgent(_ToolAgent):
    __test__ = False  # non è una classe di test di pytest
    name = "testing"
    version = "1.0"
    capabilities = READ
    description = (
        "test collegati a un bersaglio dal grafo e dall'impatto (non li esegue)"
    )

    async def execute(
        self, request: AgentRequest, context: AgentContext
    ) -> AgentResult:
        target = str(request.inputs.get("target", "")).strip()
        if not target:
            return AgentResult(
                AgentStatus.NEEDS_INPUT,
                "serve un bersaglio (target) per collegare i test",
                diagnostics=(Diagnostic("missing_target", "info"),),
                complete=False,
            )
        data, diag = await self._call(context, "impact", {"target": target})
        if diag:
            return self._failed(diag, "impatto non disponibile")
        tests = data["related_tests"]
        evidence = tuple(
            Evidence("file", t["file"] or t["label"], t["line"])
            for t in tests[:EVIDENCE_CAP]
        ) or (Evidence("tool", "impact", detail=f"target {target}"),)
        partial = bool(data.get("truncated") or data.get("unavailable"))
        # zero test con dati incompleti non è «non coperto»: è «non so»
        verdict = "covered" if tests else ("unknown" if partial else "not_covered")
        notes = [Diagnostic("tests_not_executed", "info")]
        notes += [
            Diagnostic(f"impact_unavailable_{u}", "warning")
            for u in data["unavailable"]
        ]
        if data.get("truncated"):
            notes.append(Diagnostic("impact_truncated", "warning"))
        return AgentResult(
            AgentStatus.SUCCEEDED,
            f"{len(tests)} test collegati a {target}",
            claims=(Claim(f"tests_for:{target}", verdict, evidence),),
            artifacts={
                "confirmed_impacts": len(data["confirmed_impacts"]),
                "potential_impacts": len(data["potential_impacts"]),
            },
            diagnostics=tuple(notes),
            complete=not partial,
        )


class SecurityAgent(_ToolAgent):
    name = "security"
    version = "1.0"
    capabilities = READ
    description = "chiamate Python a rischio; dichiara cosa non copre"

    async def execute(
        self, request: AgentRequest, context: AgentContext
    ) -> AgentResult:
        data, diag = await self._call(context, "risky_calls", {})
        if diag:
            return self._failed(diag, "analisi di sicurezza non disponibile")
        findings = data["findings"]
        claims = [
            Claim(
                f"risk:{f['file']}:{f['line']}",
                f["rule"],
                (Evidence("file", f["file"], f["line"], f["call"]),),
            )
            for f in findings[:EVIDENCE_CAP]
        ]
        overall = Claim(
            "risky_calls",
            "present" if findings else "none",
            (
                Evidence(
                    "tool", "risky_calls", detail=f"{data['python_files_scanned']} file"
                ),
            ),
        )
        unreadable = data.get("unreadable", [])
        not_covered = tuple(
            Diagnostic(f"not_covered_{item}", "info") for item in data["not_covered"]
        ) + tuple(Diagnostic("unreadable_file", "warning", f) for f in unreadable[:5])
        if (
            len(findings) > EVIDENCE_CAP
        ):  # affermazioni tagliate: chi le legge deve saperlo
            not_covered += (Diagnostic("claims_capped", "warning", str(EVIDENCE_CAP)),)
        return AgentResult(
            AgentStatus.SUCCEEDED,
            f"{data['total']} chiamate a rischio in {data['python_files_scanned']} file",
            claims=(overall, *claims),
            diagnostics=not_covered,
            complete=data["total"] <= len(findings) <= EVIDENCE_CAP and not unreadable,
        )


class DocumentationAgent(_ToolAgent):
    name = "documentation"
    version = "1.0"
    capabilities = READ
    description = (
        "copertura delle docstring pubbliche e documenti collegati a un bersaglio"
    )

    async def execute(
        self, request: AgentRequest, context: AgentContext
    ) -> AgentResult:
        data, diag = await self._call(context, "docstrings", {})
        if diag:
            return self._failed(diag, "docstring non disponibili")
        missing = data["missing"]
        public = data["public_definitions"]
        documented = public - data["missing_total"]
        evidence = tuple(
            Evidence("symbol", f"{m['file']}:{m['name']}", m["line"])
            for m in missing[:EVIDENCE_CAP]
        ) or (Evidence("tool", "docstrings", detail=f"{public} definizioni"),)
        claims = [
            Claim("docstring_coverage", "gaps" if missing else "complete", evidence)
        ]
        diagnostics = [
            Diagnostic("unreadable_file", "warning", f) for f in data["unreadable"][:5]
        ]
        target = str(request.inputs.get("target", "")).strip()
        if target:
            impact, diag = await self._call(context, "impact", {"target": target})
            if diag:
                diagnostics.append(diag)
            else:
                docs = impact["documentation"]
                partial = "documentation" in impact.get("unavailable", []) or bool(
                    impact.get("truncated")
                )
                if "documentation" in impact.get("unavailable", []):
                    diagnostics.append(
                        Diagnostic("impact_unavailable_documentation", "warning")
                    )
                if impact.get("truncated"):
                    diagnostics.append(Diagnostic("impact_truncated", "warning"))
                ev = tuple(
                    Evidence("file", d["file"] or d["label"], d["line"])
                    for d in docs[:EVIDENCE_CAP]
                ) or (Evidence("tool", "impact", detail=f"target {target}"),)
                verdict = "found" if docs else ("unknown" if partial else "none")
                claims.append(Claim(f"docs_for:{target}", verdict, ev))
        pct = round(100 * documented / public, 1) if public else 100.0
        return AgentResult(
            AgentStatus.SUCCEEDED,
            f"docstring: {documented}/{public} definizioni pubbliche ({pct}%)",
            claims=tuple(claims),
            artifacts={"public": public, "documented": documented},
            diagnostics=tuple(diagnostics),
            complete=not data["unreadable"]
            and not any(d.severity in ("error", "warning") for d in diagnostics),
        )


STANDARD_AGENTS: tuple[type[BaseAgent], ...] = (
    ArchitectAgent,
    CodeReviewerAgent,
    TestingAgent,
    SecurityAgent,
    DocumentationAgent,
)
