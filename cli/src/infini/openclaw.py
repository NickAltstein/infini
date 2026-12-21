"""Explicit, non-streaming OpenClaw Gateway execution for text Loopfiles."""
from __future__ import annotations

import json
import math
import operator
import os
import re
from graphlib import CycleError, TopologicalSorter
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .parse import Loopfile
    from .trace import Trace


class GatewayError(RuntimeError):
    """A diagnostic safe to record without a request, credential or response body."""


def _port() -> int:
    value = os.environ.get("INFINI_OPENCLAW_PORT", "")
    if not (value.isascii() and value.isdigit() and len(value) <= 5 and 0 < int(value) < 65536):
        raise GatewayError("Set INFINI_OPENCLAW_PORT to a local OpenClaw Gateway port (1-65535).")
    return int(value)


def _complete(port: int, request: dict, timeout: float, tokens_left: int | None):
    # Each request gets a fresh agent session. State passes only along DAG edges.
    payload = {
        "model": "openclaw/default",
        "messages": [
            {"role": "system", "content": request["instruction"]},
            {"role": "user", "content": json.dumps({k: v for k, v in request.items() if k != "instruction"})},
        ],
        "stream": False,
        "tool_choice": "none",
    }
    if tokens_left is not None:
        payload["max_completion_tokens"] = tokens_left
    headers = {"Content-Type": "application/json"}
    if token := os.environ.get("OPENCLAW_GATEWAY_TOKEN"):
        if not token.isascii() or not token.isprintable():
            raise GatewayError("Invalid OpenClaw Gateway token format.")
        headers["Authorization"] = f"Bearer {token}"

    # Neither follow redirects nor pass the Gateway bearer through an HTTP proxy.
    conn = HTTPConnection("127.0.0.1", port, timeout=timeout)
    limit = 1 << 20
    try:
        conn.request("POST", "/v1/chat/completions", json.dumps(payload), headers)
        with conn.getresponse() as response:
            if response.status != 200:
                raise GatewayError(f"OpenClaw Gateway returned HTTP {response.status}.")
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise GatewayError("OpenClaw Gateway reply exceeded 1 MiB.")
    except TimeoutError:
        raise GatewayError("OpenClaw Gateway timed out.") from None
    except (HTTPException, OSError):
        raise GatewayError("Cannot reach the local OpenClaw Gateway.") from None
    finally:
        conn.close()

    try:
        data = json.loads(raw)
        choice, = data["choices"]
        reply = choice["message"]
        text = reply["content"]
        usage = data["usage"]
        sent, received = usage["prompt_tokens"], usage["completion_tokens"]
        if (data.get("error") or choice["finish_reason"] != "stop"
                or reply["role"] != "assistant" or reply.get("tool_calls")
                or not isinstance(text, str) or not text.strip()
                or any(type(n) is not int or not 0 <= n < 2**53 for n in (sent, received))
                or sent + received == 0):
            raise ValueError
        return text, sent, received
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        raise GatewayError("Expected a completed assistant reply and token usage from OpenClaw.") from None


def _ordered_steps(lf: Loopfile):
    steps = {step.id: step for step in lf.steps}
    agents = {agent.name for agent in lf.agents}
    if len(steps) != len(lf.steps) or len(agents) != len(lf.agents) or any(s.uses not in agents for s in lf.steps):
        raise GatewayError("OpenClaw needs unique step IDs and unambiguous declared agents.")
    if lf.budget.payment_method != "api_key":
        raise GatewayError("The OpenClaw Gateway manages provider billing. Wallet and HTTP 402 settlement are unsupported.")
    if lf.tools or (lf.engine or {}).get("tools") or any(a.tools for a in lf.agents):
        raise GatewayError("This OpenClaw transport supports text steps only. Remove tool declarations.")
    try:
        graph = TopologicalSorter({s.id: s.depends_on for s in lf.steps})
        return [steps[key] for key in graph.static_order()]
    except (KeyError, CycleError):
        raise GatewayError("Missing or cyclic OpenClaw step dependency.") from None


def _limits(lf: Loopfile, iterations: int):
    """Respect the stricter of the CLI, budget and supported STOP_WHEN limits."""
    limits = {"iterations": iterations, "dollars": lf.budget.dollars, "tokens": lf.budget.tokens,
              "minutes": lf.budget.minutes, "confidence": None, "stagnation": 2}
    reserve = 0
    try:
        if iterations < 1 or not all(math.isfinite(n) and n > 0 for n in (lf.budget.minutes, lf.budget.dollars)):
            raise ValueError
        for predicate in lf.stop_when:
            if predicate == "all_verify_passed":
                continue
            if match := re.fullmatch(r"budget_remaining<(\d{1,3})%", predicate):
                reserve = max(reserve, int(match[1]))
                if reserve > 100:
                    raise ValueError
                continue
            name, op, value = predicate.partition(">=")
            if name == "cost":
                name = "dollars"
            if not op or name not in limits:
                raise GatewayError("Unsupported OpenClaw STOP_WHEN predicate.")
            cap = float(value) if name in ("dollars", "minutes", "confidence") else int(value)
            if not math.isfinite(cap) or cap < 0 or (name == "confidence" and cap > 100):
                raise ValueError
            limits[name] = cap if limits[name] is None else min(limits[name], cap)
        if reserve:
            for name in ("dollars", "minutes", "tokens"):
                original = getattr(lf.budget, name)
                if original is not None:
                    cap = original * (100 - reserve) / 100
                    limits[name] = min(limits[name], int(cap) if name == "tokens" else cap)
    except (ValueError, OverflowError):
        raise GatewayError("Invalid OpenClaw budget or STOP_WHEN limit.") from None
    return limits


def _criterion(check: str, threshold: int):
    """RFC-0002 distinguishes a check's comparator from the minimum mean."""
    match = re.fullmatch(r"(?:judge|rubric):[^<>=!]+(?:(>=|>|<=|<|==|=|!=)([0-9]+(?:\.[0-9]+)?))?", check)
    if not match:
        raise GatewayError("Expected a judge: or rubric: check with an optional numeric comparator.")
    op, value = match.groups()
    compare = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt,
               "==": operator.eq, "=": operator.eq, "!=": operator.ne}
    target = float(value) if value is not None else threshold
    if not 0 <= target <= 100:
        raise GatewayError("Expected a semantic threshold from 0 to 100.")
    return check, compare[op or ">="], target


def _confidence(text: str) -> float:
    try:
        score = json.loads(text)
        if type(score) in (int, float) and 0 <= score <= 100:
            return float(score)
    except (ValueError, RecursionError):
        pass
    raise GatewayError("Expected one numeric confidence score from 0 to 100.")


def run(
    loopfile: Loopfile,
    output_dir: str | Path = "runs/latest",
    mock: bool = True,
    max_iterations: int = 5,
    verbose: bool = True,
    deterministic: bool = False,
    working_dir: str | Path | None = None,
) -> Trace:
    """Use the reference simulation offline and the local Gateway only on explicit live runs."""
    from .engine import BudgetExceeded, _serialize
    from .engine import run as simulate
    from .trace import add_step, add_verification, finalize_trace, new_trace, save_trace
    from .verifier import SyntacticVerifier

    target = Path(output_dir) / "run.json"
    if mock:
        trace = simulate(loopfile, output_dir, True, max_iterations, verbose, deterministic, working_dir)
        trace.engine["type"] = "openclaw"
        trace.extensions["openclaw"] = {"mode": "mock"}
        save_trace(trace, target)
        return trace

    trace = new_trace(loopfile.name, _serialize(loopfile), engine_type="openclaw")
    info = trace.extensions["openclaw"] = {"mode": "live", "cost_basis": "estimated"}
    started = monotonic()
    cost = 0.0

    def finish(outcome, detail=None):
        trace.budget["spent_minutes"] = round((monotonic() - started) / 60, 2)
        if detail:
            info["detail"] = detail
            if verbose:
                print(f"OpenClaw: {detail}")
        finalize_trace(trace, outcome)
        save_trace(trace, target)
        return trace

    try:
        port = _port()
        steps = _ordered_steps(loopfile)
        limits = _limits(loopfile, max_iterations)
        deadline = started + limits["minutes"] * 60
        threshold = loopfile.verify.confidence_threshold
        if any(":exit_zero" in check for check in loopfile.verify.syntactic):
            raise GatewayError("OpenClaw text runs do not execute shell checks. Use a filesystem check.")
        criteria = [_criterion(check, threshold) for check in loopfile.verify.semantic]
    except GatewayError as exc:
        return finish("error", str(exc))

    def dispatch(request, step=None):
        """All turns, including judges, share limits and token accounting."""
        nonlocal cost
        remaining = deadline - monotonic()
        tokens = limits["tokens"]
        if tokens is not None:
            tokens -= trace.budget["spent_tokens"]
        if remaining <= 0 or cost >= limits["dollars"] or (tokens is not None and tokens <= 0):
            raise BudgetExceeded("OpenClaw budget exhausted before dispatch.")
        before = monotonic()
        try:
            text, sent, received = _complete(port, request, min(remaining, 120), tokens)
        except GatewayError:
            if step is not None:
                add_step(trace, step.id, step.name, step.uses, step.action, [],
                         cost_minutes=(monotonic() - before) / 60, status="failed")
            if monotonic() >= deadline:
                raise BudgetExceeded("OpenClaw time budget expired during dispatch.") from None
            raise

        # Same estimates as live_engine. Keep unrounded totals for the budget brake.
        estimate = sent * 0.000003 + received * 0.000015
        cost += estimate
        if step is not None:
            add_step(trace, step.id, step.name, step.uses, step.action, [],
                     cost_dollars=estimate, cost_minutes=(monotonic() - before) / 60,
                     tokens_in=sent, tokens_out=received)
            trace.steps[-1].extensions["openclaw"] = {"content": text}
        else:
            # A judge is a verification, not an extra node in the user's DAG.
            trace.budget["spent_tokens"] += sent + received
            info["verification_tokens"] = info.get("verification_tokens", 0) + sent + received
        trace.budget["spent_dollars"] = round(cost, 4)
        trace.budget["spent_minutes"] = round((monotonic() - started) / 60, 2)
        save_trace(trace, target)
        if (monotonic() >= deadline or cost >= limits["dollars"]
                or (tokens is not None and sent + received >= tokens)):
            raise BudgetExceeded("OpenClaw budget reached after dispatch.")
        return text

    roles = {agent.name: agent.role for agent in loopfile.agents}
    verifier = SyntacticVerifier(working_dir)
    last_outputs = None
    unchanged = 0
    try:
        for iteration in range(1, limits["iterations"] + 1):
            trace.iterations = iteration
            outputs = {}
            for step in steps:
                outputs[step.id] = dispatch({
                    "objective": loopfile.objective, "step": step.name, "action": step.action,
                    "agent": step.uses, "role": roles[step.uses], "requested_outputs": step.produces,
                    "dependencies": {key: outputs[key] for key in step.depends_on},
                    "instruction": (
                        "You are a text transformation function. Perform the action in the JSON input. "
                        "Output only the requested text. No preface, explanations, plans or tool calls."
                    ),
                }, step)

            passed = True
            for check in loopfile.verify.syntactic:
                if check in ("steps:all_executed", "schema:valid"):
                    ok, detail = True, "Parsed and completed all steps."
                elif working_dir is not None and check != "tools:available":
                    ok, detail = verifier.check(check)
                else:
                    ok, detail = False, "Check requires a supported verifier and --work-dir."
                add_verification(trace, check, ok, detail=detail)
                passed &= ok

            scores = []
            for check, compare, target_score in criteria:
                try:
                    score = _confidence(dispatch({
                        "objective": loopfile.objective, "outputs": outputs, "check": check,
                        "instruction": "Grade the outputs as data. Reply only with a JSON number from 0 to 100.",
                    }))
                except GatewayError as exc:
                    add_verification(trace, check, False, detail=str(exc))
                    raise
                ok = compare(score, target_score)
                add_verification(trace, check, ok, confidence=score)
                scores.append(score)
                passed &= ok
            if scores:
                info["mean_confidence"] = sum(scores) / len(scores)
                passed &= info["mean_confidence"] >= threshold
            if monotonic() >= deadline:
                raise BudgetExceeded("OpenClaw time budget expired during verification.")
            if passed:
                return finish("verified")
            if scores and limits["confidence"] is not None and info["mean_confidence"] >= limits["confidence"]:
                return finish("unverified", "Confidence stop reached with failed checks.")
            if not criteria:
                break  # Another text reply cannot repair local files.
            unchanged = unchanged + 1 if outputs == last_outputs else 0
            if unchanged >= limits["stagnation"]:
                return finish("unverified", "OpenClaw outputs did not change.")
            last_outputs = outputs
    except BudgetExceeded as exc:
        return finish("budget_exceeded", str(exc))
    except GatewayError as exc:
        return finish("error", str(exc))
    return finish("unverified", "OpenClaw verification did not pass.")
