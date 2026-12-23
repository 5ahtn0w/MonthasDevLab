"""Comando ``agents`` (E04, F018–F023): ``list``, ``plan`` (dry-run), ``run``.

Separato da cli.py come cli_intelligence/cli_config; usa gli stessi codici di uscita.
Gli agenti sono in sola lettura (F023 nega ogni azione mutante); ``plan`` e ``run``
richiedono ``agents.enabled`` nella configurazione oppure ``--enable`` (consenso
esplicito da riga di comando). Il registro di audit va nella directory di stato,
fuori dal repository.

Esito di ``run``: 0 completo; 7 parziale (uno strumento mancante, uno step fallito o
saltato); 9 indice o grafo vecchio; 4 indice mancante; 3 bloccato dalla policy;
13 scadenza globale.
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from typing import Any


def add_parsers(subparsers: Any) -> None:
    agents = subparsers.add_parser(
        "agents",
        help="agenti in sola lettura: elenco, piano, esecuzione",
        description=(
            "Framework agenti (E04). list = agenti registrati; plan = piano senza "
            "eseguire; run = esecuzione coordinata in sola lettura dopo `index`."
        ),
        epilog=(
            "Esempio: monthasdevmind agents run --repository . --enable "
            "--target normalize_relative_path --json"
        ),
    )
    agents.add_argument("action", choices=("list", "plan", "run"))
    agents.add_argument("--repository", default=None, metavar="ROOT")
    agents.add_argument(
        "--state-dir", default=None, metavar="DIR", help="directory di stato"
    )
    agents.add_argument(
        "--agent",
        action="append",
        default=None,
        metavar="NAME",
        help="limita il piano a questi agenti (ripetibile)",
    )
    agents.add_argument("--target", default=None, help="simbolo o modulo bersaglio")
    agents.add_argument("--ruff", action="store_true", help="qualità anche con Ruff")
    agents.add_argument(
        "--enable", action="store_true", help="consenso esplicito agli agenti"
    )
    agents.add_argument("--json", action="store_true", help="output JSON")


def build(root: Path, state_dir: Path, config) -> tuple[Any, Any]:
    import time

    from monthasdevmind.agents.orchestrator import AgentOrchestrator
    from monthasdevmind.agents.policy import (
        BudgetLedger,
        ExecutionPolicy,
        PolicyEvaluator,
    )
    from monthasdevmind.agents.registry import AgentRegistry
    from monthasdevmind.agents.specialists import STANDARD_AGENTS
    from monthasdevmind.agents.tools import TOOL_SPECS, subprocess_runner
    from monthasdevmind.observability import AuditLog

    policy = ExecutionPolicy.from_config(config)
    audit = AuditLog(state_dir / "agents-audit.jsonl")
    evaluator = PolicyEvaluator(
        policy, ledger=BudgetLedger(policy.budget, time.monotonic), audit=audit
    )
    registry = AgentRegistry(check=evaluator)
    for agent in STANDARD_AGENTS:
        registry.register(agent)
    registry.freeze()
    a = config.agents
    orchestrator = AgentOrchestrator(
        registry,
        evaluator,
        tools=TOOL_SPECS,
        runner=subprocess_runner(root, state_dir),
        max_parallel=a.max_parallel,
        max_steps=a.max_steps,
        step_timeout=a.step_timeout,
        global_timeout=a.max_seconds,
        audit=audit,
    )
    return registry, orchestrator


def run_agents(args: argparse.Namespace, root: Path, state_dir: Path, cli) -> int:
    from monthasdevmind.agents.orchestrator import PlanError

    config = args.app_config
    registry, orchestrator = build(root, state_dir, config)
    if args.action == "list":
        document = {
            "command": "agents",
            "action": "list",
            "enabled": bool(config.agents.enabled),
            "agents": [d.to_json() for d in registry.list_descriptors()],
        }
        return _emit(args, cli, document, _list_text(document))
    if not (config.agents.enabled or args.enable):
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "agents_disabled")
    inputs = {"ruff": True} if args.ruff else {}
    try:
        plan = orchestrator.plan(
            "analisi in sola lettura del repository",
            agents=args.agent,
            target=args.target,
            inputs=inputs,
        )
    except PlanError as error:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", error.code) from None
    if args.action == "plan":
        document = {"command": "agents", "action": "plan", **plan.to_json()}
        code = cli.ExitCode.OK if not plan.blocked else cli.ExitCode.POLICY_DENIED
        _emit(args, cli, document, _plan_text(document))
        return code
    result = asyncio.run(orchestrator.run(plan))
    document = {"command": "agents", "action": "run", **result.to_json()}
    _emit(args, cli, document, _run_text(document))
    return _exit_code(result, cli)


def _exit_code(result, cli) -> int:
    reasons = {o.reason for o in result.steps}
    if result.complete:
        return cli.ExitCode.OK
    if "index_stale" in reasons:
        return cli.ExitCode.SOURCE_CHANGED
    if "index_missing" in reasons:
        return cli.ExitCode.CONFIGURATION
    if result.status == "blocked":
        return cli.ExitCode.POLICY_DENIED
    if result.status == "timed_out":
        return cli.ExitCode.TIMEOUT
    return cli.ExitCode.PARTIAL


def _emit(args, cli, document, text: str) -> int:
    if args.json:
        cli._write_json(document)
    else:
        cli._write_text(text)
    return cli.ExitCode.OK


def _list_text(doc) -> str:
    lines = [f"Agenti registrati (abilitati: {'sì' if doc['enabled'] else 'no'}):"]
    for a in doc["agents"]:
        lines.append(
            f"  {a['id']}  [{', '.join(a['capabilities'])}]  {a['description']}"
        )
    return "\n".join(lines) + "\n"


def _plan_text(doc) -> str:
    lines = [
        f"Piano {doc['plan_id'][:8]} — eseguibile: {'sì' if doc['executable'] else 'no'}"
    ]
    for step in doc["steps"]:
        deps = f" (dopo {', '.join(step['depends_on'])})" if step["depends_on"] else ""
        lines.append(f"  {step['id']}{deps}: {step['reason']}")
    for reason in doc["blocked"]:
        lines.append(f"  bloccato: {reason}")
    return "\n".join(lines) + "\n"


def _run_text(doc) -> str:
    lines = [
        f"Esecuzione: {doc['status']}, completa: {'sì' if doc['complete'] else 'no'}"
    ]
    for o in doc["steps"]:
        summary = o["result"]["summary"] if o["result"] else ""
        reason = f" [{o['reason']}]" if o["reason"] else ""
        lines.append(f"  {o['step_id']}: {o['status']}{reason} {summary}".rstrip())
    for c in doc["conflicts"]:
        pos = ", ".join(f"{p['step']}={p['verdict']}" for p in c["positions"])
        lines.append(f"  disaccordo su {c['subject']}: {pos}")
    return "\n".join(lines) + "\n"
