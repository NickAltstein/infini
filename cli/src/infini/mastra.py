"""Local Mastra workflows. Only the Node worker depends on @mastra/core."""

from __future__ import annotations

import json
import shutil
import subprocess
from decimal import Decimal
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from tempfile import TemporaryFile
from threading import Timer

from .engine import _serialize
from .mock import mock_execute, mock_verify
from .parse import Loopfile, ParseError, parse
from .trace import (
    CheckResult,
    StepTrace,
    Trace,
    add_step,
    add_verification,
    finalize_trace,
    load_trace,
    new_trace,
    save_trace,
)
from .verifier import SyntacticVerifier

WORKER = Path(__file__).resolve().parents[3] / "adapters" / "mastra" / "workflow.mjs"


def _layers(lf: Loopfile) -> list[tuple[str, ...]]:
    ids = {s.id for s in lf.steps}
    if len(ids) != len(lf.steps):
        raise ParseError("STEPS contains duplicate IDs")
    agents = {agent.name for agent in lf.agents}
    graph = TopologicalSorter()
    for step in lf.steps:
        if step.uses not in agents:
            raise ParseError(f"{step.id}: unknown agent {step.uses}")
        missing = set(step.depends_on) - ids
        if missing:
            raise ParseError(f"{step.id}: missing dependencies {sorted(missing)}")
        graph.add(step.id, *step.depends_on)
    try:
        graph.prepare()
    except CycleError as exc:
        raise ParseError(f"STEPS dependency cycle: {exc.args[1]}") from exc
    layers = []
    while graph.is_active():
        ready = graph.get_ready()
        layers.append(ready)
        graph.done(*ready)
    return layers


def _events(payload: dict):
    """Read step checkpoints as Mastra produces them. Keep stderr off the JSON channel."""
    node = shutil.which("node")
    if not node or not WORKER.is_file() or not (WORKER.parent / "node_modules/@mastra/core").is_dir():
        raise RuntimeError(
            "Mastra needs Node >=22.13 and npm ci --prefix adapters/mastra in a source checkout"
        )
    with (
        TemporaryFile() as errors,
        subprocess.Popen(
            [node, str(WORKER)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=errors,
            text=True,
            encoding="utf-8",
        ) as proc,
    ):
        timer = Timer(60, proc.kill)
        timer.start()
        try:
            proc.stdin.write(json.dumps(payload))
            proc.stdin.close()
            for line in proc.stdout:
                yield json.loads(line)
            if proc.wait() != 0:
                errors.seek(0)
                reason = errors.read(1000).decode(errors="replace")
                raise RuntimeError(f"Mastra workflow failed: {reason or 'worker terminated'}")
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()


def _limits(lf, max_iterations):
    limits = {
        "iterations": max_iterations,
        "dollars": lf.budget.dollars,
        "minutes": lf.budget.minutes,
    }
    if lf.budget.tokens is not None:
        limits["tokens"] = lf.budget.tokens
    for predicate in lf.stop_when:
        field, operator, value = predicate.partition(">=")
        if field == "cost":
            field = "dollars"
        if operator and field in {"iterations", "tokens", "minutes", "dollars"}:
            try:
                cap = int(value) if field in {"iterations", "tokens"} else float(value)
            except ValueError as exc:
                raise ParseError(f"Invalid stop condition: {predicate}") from exc
            if not Decimal(str(cap)).is_finite() or cap < 0:
                raise ParseError(f"Invalid stop condition: {predicate}")
            limits[field] = min(cap, limits.get(field, cap))
    return limits


def _check(check, artifacts):
    path, _, predicate = check.partition(":")
    if check in {"schema:valid", "steps:all_executed"}:
        return True, "validated workflow"
    if path not in artifacts:
        return False, "no output from a completed Mastra step"
    body = artifacts[path]
    if predicate == "valid_json":
        try:
            json.loads(body)
        except ValueError:
            return False, "invalid JSON"
    elif predicate == "non_empty":
        return bool(body), "mock receipt length"
    elif predicate.startswith("contains:"):
        return predicate[9:] in body, "mock receipt content"
    elif predicate == "every_claim_has_citation":
        sources = json.loads(body)["inputs"]
        return bool(sources) and all(src in artifacts for src in sources), "mock receipt references"
    elif predicate != "exists":
        return False, "unsupported mock predicate"
    return True, "Mastra mock output"


class MastraAdapter:
    name = "mastra"

    def parse(self, source: str) -> Loopfile:
        lf = parse(source)
        _layers(lf)
        return lf

    def inspect(self, run_dir, *, expected_pubkey_hex=None) -> Trace:
        """Return a structured, signed Mastra trace using the CLI's verifier."""
        from .crypto import verify_trace_dict

        data = load_trace(Path(run_dir) / "run.json")
        if data["engine"]["type"] != self.name:
            raise ValueError("Not a Mastra trace")
        valid, detail = verify_trace_dict(data, expected_pubkey_hex)
        if not valid:
            raise ValueError(detail)
        data["steps"] = [StepTrace(**s) for s in data["steps"]]
        data["verifications"] = [CheckResult(**v) for v in data["verifications"]]
        return Trace(**data)

    def verify(self, lf, trace, artifacts, *, working_dir=None, deterministic=False):
        verifier = SyntacticVerifier(working_dir) if working_dir else None
        passed = True
        for check in lf.verify.syntactic:
            if verifier and ":exit_zero" in check:
                ok, detail = False, "command checks are disabled in Mastra mock mode"
            else:
                ok, detail = verifier.check(check) if verifier else _check(check, artifacts)
            add_verification(trace, check, ok, detail=detail)
            passed &= ok
        scores = []
        threshold = lf.verify.confidence_threshold
        for check in lf.verify.semantic:
            if check.startswith(("judge:", "rubric:")):
                ok, score = mock_verify(
                    check,
                    lf.name,
                    trace.iterations,
                    threshold,
                    deterministic=deterministic or threshold == 0,
                )
            else:
                ok, score = False, None
            add_verification(trace, check, ok, confidence=score, detail="mock judge")
            passed &= ok and score is not None
            if score is not None:
                scores.append(score)
        mean = sum(scores) / len(scores) if scores else None
        trace.extensions["mastra"]["mean_confidence"] = mean
        return passed and (mean is None or mean >= threshold)

    def run(
        self,
        loopfile: Loopfile,
        output_dir="runs/latest",
        mock=True,
        max_iterations=5,
        verbose=True,
        deterministic=False,
        working_dir=None,
    ) -> Trace:
        if not mock:
            raise RuntimeError("Mastra supports --mock only")
        lf = loopfile
        layers = _layers(lf)
        steps = {s.id: s for s in lf.steps}
        agents = {a.name: a for a in lf.agents}
        limits = _limits(lf, max_iterations)
        trace = new_trace(lf.name, _serialize(lf), engine_type=self.name)
        trace.engine["version"] = "0.1.0"
        trace.extensions["mastra"] = {
            "layers": layers,
            "mode": "mock",
            "limits": limits,
        }
        path = Path(output_dir) / "run.json"
        outcome = "unverified"
        try:
            for iteration in range(1, limits["iterations"] + 1):
                trace.iterations = iteration
                # Reuse only INFINI's seeded price estimates. The Mastra steps
                # themselves generate the artifacts and decide what ran.
                quotes = {}
                plan = {}
                for s in lf.steps:
                    agent = agents[s.uses]
                    q = mock_execute(
                        s.id,
                        s.name,
                        s.action,
                        agent.role,
                        agent.model_tier,
                        s.produces,
                        lf.name,
                        iteration,
                    )
                    quotes[s.id] = q
                    plan[s.id] = {
                        "id": s.id,
                        "action": s.action,
                        "retries": (s.retry or {}).get("max", 0),
                        "depends_on": s.depends_on,
                        "produces": s.produces,
                        "cost": {
                            "dollars": round(q.cost_dollars * 10000),
                            "minutes": round(q.cost_minutes * 100),
                            "tokens": q.tokens_in + q.tokens_out,
                        },
                    }
                # Send integer units to avoid floating-point drift between siblings.
                remaining = {
                    unit: int(
                        (Decimal(str(limits[unit])) - Decimal(str(trace.budget["spent_" + unit])))
                        * scale
                    )
                    for unit, scale in (
                        ("dollars", 10000),
                        ("minutes", 100),
                        ("tokens", 1),
                    )
                    if unit in limits
                }
                payload = {
                    "name": lf.name,
                    "remaining": remaining,
                    "layers": [[plan[key] for key in group] for group in layers],
                }
                artifacts = {}
                completed = set()
                end = None
                for event in _events(payload):
                    if event["kind"] == "end":
                        end = event
                        continue
                    s = steps[event["id"]]
                    if s.id in completed or not completed.issuperset(s.depends_on):
                        raise RuntimeError(f"Invalid Mastra execution order at {s.id}")
                    completed.add(s.id)
                    q = quotes[s.id]
                    artifacts.update(dict.fromkeys(event["artifacts"], event["receipt"]))
                    add_step(
                        trace,
                        s.id,
                        s.name,
                        s.uses,
                        s.action,
                        event["artifacts"],
                        q.cost_dollars,
                        q.cost_minutes,
                        q.tokens_in,
                        q.tokens_out,
                    )
                    trace.steps[-1].extensions["mastra"] = {
                        "run_id": event["runId"],
                        "iteration": iteration,
                        "receipt": json.loads(event["receipt"]),
                    }
                    save_trace(trace, path)
                    if verbose:
                        print(f"  mastra {iteration}: {s.id} {s.name}")
                if not end:
                    raise RuntimeError("Missing Mastra completion event")
                if end["stopped"]:
                    trace.extensions["mastra"]["stopped"] = end["stopped"]
                    outcome = "budget_exceeded"
                    break
                if len(completed) != len(steps):
                    raise RuntimeError("Incomplete Mastra workflow")
                if self.verify(
                    lf,
                    trace,
                    artifacts,
                    working_dir=working_dir,
                    deterministic=deterministic,
                ):
                    outcome = "verified"
                    break
        except Exception:
            finalize_trace(trace, "error")
            save_trace(trace, path)
            raise
        finalize_trace(trace, outcome)
        save_trace(trace, path)
        return trace
