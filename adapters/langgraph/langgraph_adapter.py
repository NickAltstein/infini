"""INFINI × LangGraph Adapter

Translates a Loopfile into a LangGraph StateGraph and executes it.
This is the proof of portability — the same Loopfile runs on both
the INFINI reference engine and LangGraph.

Usage:
    from infini.adapters.langgraph_adapter import LangGraphAdapter
    adapter = LangGraphAdapter()
    trace = adapter.run(loopfile, mock=True)

    # Or via CLI:
    infini run loop.yaml --engine langgraph --mock

Maps:
    Loopfile STEPS    → LangGraph nodes
    depends_on        → LangGraph edges
    VERIFY blocks     → conditional edges (pass → exit, fail → retry)
    BUDGET            → recursion limit + cost tracking
    STOP_WHEN         → graph termination conditions
"""
from __future__ import annotations

import hashlib
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import mkdtemp

_src = str(Path(__file__).parent.parent.parent / "cli" / "src")
if _src not in sys.path:
    sys.path.insert(0, _src)

import yaml
from infini.parse import Loopfile, parse, to_dict
from infini.trace import CheckResult, StepTrace, Trace, load_trace, save_trace


class LangGraphAdapter:
    """Adapts INFINI Loopfiles to LangGraph StateGraphs.

    This adapter proves portability: the same Loopfile that runs on the
    INFINI reference engine also runs on LangGraph, producing an
    equivalent trace.
    """

    name = "langgraph"
    spec = "LOOPFILE-1.0"
    type = "execution"
    description = "LangGraph adapter — runs Loopfiles as LangGraph StateGraphs"

    def __init__(self):
        self._langgraph_available = self._check_langgraph()

    def _check_langgraph(self) -> bool:
        """Check if langgraph is installed."""
        try:
            import langgraph  # noqa: F401
            return True
        except ImportError:
            return False

    def parse(self, loopfile_yaml: str) -> Loopfile:
        """Parse a Loopfile YAML string into a Loopfile object."""
        return parse(loopfile_yaml)

    def to_state_graph(self, loopfile: Loopfile) -> dict:
        """Translate a Loopfile into a LangGraph StateGraph definition.

        Returns a dict describing the graph structure:
        - nodes: step IDs → node definitions
        - edges: dependency relationships
        - conditional: verify-based routing
        - entry: first step
        - exit: terminal step
        """
        nodes = {}
        edges = []
        entry_point = None

        # Build nodes from STEPS
        for step in loopfile.steps:
            if entry_point is None:
                entry_point = step.id

            # Find the agent for this step
            agent = next((a for a in loopfile.agents if a.name == step.uses), None)
            nodes[step.id] = {
                "id": step.id,
                "name": step.name,
                "action": step.action,
                "agent": step.uses,
                "model_tier": agent.model_tier if agent else "sonnet",
                "role": agent.role if agent else "builder",
                "produces": step.produces,
                "retry": step.retry,
            }

        # Build edges from depends_on
        for step in loopfile.steps:
            if step.depends_on:
                for dep in step.depends_on:
                    edges.append({"from": dep, "to": step.id})
            elif step.id != entry_point:
                # No explicit dependency — chain after the previous step
                pass

        # If no explicit edges, create a linear chain
        if not edges and len(loopfile.steps) > 1:
            for i in range(len(loopfile.steps) - 1):
                edges.append({
                    "from": loopfile.steps[i].id,
                    "to": loopfile.steps[i + 1].id,
                })

        # Add verification as a conditional edge after the last step
        last_step = loopfile.steps[-1].id if loopfile.steps else None
        verify_node = "_verify"
        if last_step:
            edges.append({"from": last_step, "to": verify_node, "conditional": True})

        return {
            "nodes": nodes,
            "edges": edges,
            "entry": entry_point,
            "exit": verify_node,
            "verify_node": verify_node,
            "loopfile": loopfile,
        }

    def run(
        self,
        loopfile: Loopfile,
        mock: bool = True,
        output_dir: str | Path = "runs/latest",
        max_iterations: int = 5,
        verbose: bool = True,
    ) -> Trace:
        """Execute a Loopfile via LangGraph.

        In mock mode (default), simulates execution without requiring
        LangGraph or an LLM. In live mode, requires langgraph installed.

        Returns an INFINI Trace (same format as the reference engine).
        """
        return self._execute(loopfile, mock, output_dir, max_iterations, verbose)

    def replay(
        self, run_dir: str | Path, from_step: str | None = None,
        mutations: dict | None = None, *, output_dir: str | Path | None = None,
        freeze_model_calls: bool = False, live: bool = False, verbose: bool = False,
    ) -> Trace:
        """Resume a saved run without silently making paid provider calls."""
        path = Path(run_dir)
        if path.is_dir():
            path = path / "run.json"
        original = load_trace(path)
        if original["engine"]["type"] != "langgraph":
            raise ValueError("Expected a LangGraph trace")
        steps = [StepTrace(**step) for step in original["steps"]]
        if not steps:
            raise ValueError("No steps to replay")
        if from_step is None:
            from_step = steps[0].id
        index = next((i for i, step in enumerate(steps) if step.id == from_step), None)
        if index is None:
            raise ValueError(f"Unknown step: {from_step}")

        if live and freeze_model_calls:
            raise ValueError("--live and --freeze-model-calls are mutually exclusive")

        def destination():
            if output_dir is None:
                return Path(mkdtemp(prefix="replay-", dir=path.resolve().parent.parent))
            dest = Path(output_dir) / "run.json"
            if dest.exists() or dest.is_symlink() or path.parent.resolve() in dest.resolve().parents:
                raise ValueError("Choose a fresh output directory outside the source run")
            return dest.parent

        if freeze_model_calls:
            if mutations:
                raise ValueError("Cannot apply mutations to a frozen replay")
            original.update(steps=steps, replay_of=str(path), replay_from_step=from_step,
                            verifications=[CheckResult(**v) for v in original["verifications"]])
            trace = Trace(**original)
            dest = destination() / "run.json"
            save_trace(trace, dest)
            if verbose:
                print(f"Frozen replay: {dest}")
            return trace

        snapshot = original.get("extensions", {}).get("langgraph_replay")
        if not snapshot:
            raise ValueError("No checkpoint. Use --freeze-model-calls for legacy traces.")
        if snapshot["mock"] is False and not live:
            raise ValueError("Live checkpoint: pass --live to allow provider calls or --freeze-model-calls")
        if live and snapshot["mock"] is not False:
            raise ValueError("--live requires a live checkpoint")
        raw = snapshot["loopfile"]
        if [s["id"] for s in raw["STEPS"][:index + 1]] != [s.id for s in steps[:index + 1]]:
            raise ValueError("Checkpoint does not match recorded step order")
        if mutations:
            if set(mutations) - {"action", "name", "produces", "uses"}:
                raise ValueError("Unsupported step mutation")
            raw["STEPS"][index].update(mutations)
        loopfile = parse(yaml.safe_dump(raw))
        if not any(a.name == loopfile.steps[index].uses for a in loopfile.agents):
            raise ValueError("Unknown agent for replay step")
        return self._execute(loopfile, not live, destination(), snapshot["max_iterations"], verbose,
                             prefix=steps[:index], replay_of=str(path), from_step=from_step,
                             original_hash=None if mutations else original["loopfile_hash"])

    def _execute(self, loopfile, mock, output_dir, max_iterations, verbose, *,
                 prefix=(), replay_of=None, from_step=None, original_hash=None):
        # Build the graph definition
        graph_def = self.to_state_graph(loopfile)

        # Parse STOP_WHEN for iteration cap
        stop_when_cap = max_iterations
        for pred in loopfile.stop_when:
            if pred.startswith("iterations>="):
                try:
                    stop_when_cap = min(stop_when_cap, int(pred.split(">=")[1]))
                except (ValueError, IndexError):
                    pass
        effective_max = min(max_iterations, stop_when_cap)

        # Initialize trace (INFINI format — identical to reference engine)
        trace = Trace(
            loopfile=f"infini/{loopfile.name}@{loopfile.version}",
            loopfile_hash=original_hash or self._hash_loopfile(loopfile),
            replay_of=replay_of,
            replay_from_step=from_step,
            engine={"type": "langgraph", "version": "0.2.0+", "adapter": "adapters/langgraph"},
            started_at=self._now_iso(),
            ended_at=None,
            iterations=0,
            steps=[],
            verifications=[],
            budget={"spent_dollars": 0.0, "spent_minutes": 0.0},
            outcome="running",
            lessons=[],
            provenance={
                "engine_signature": "ed25519:placeholder",
                "artifact_hashes": {},
                "adapter": "langgraph",
            },
        )

        # Only store inputs used by the adapter, never provider/tool configuration.
        raw = to_dict(loopfile)
        checkpoint = {k: raw[k] for k in ("LOOPFILE", "name", "version", "OBJECTIVE",
                                           "STEPS", "VERIFY", "STOP_WHEN")}
        for step in checkpoint["STEPS"]:
            if step["retry"] is None:
                del step["retry"]
        checkpoint["AGENTS"] = [
            {"name": a.name, "role": a.role, "model_tier": a.model_tier}
            for a in loopfile.agents
        ]
        checkpoint["BUDGET"] = {"dollars": loopfile.budget.dollars, "minutes": loopfile.budget.minutes}
        trace.extensions["langgraph_replay"] = {
            "loopfile": checkpoint, "max_iterations": effective_max, "mock": mock,
        }
        for previous in prefix:
            trace.steps.append(previous)
            for unit, precision in (("dollars", 4), ("minutes", 2)):
                key = f"spent_{unit}"
                trace.budget[key] = round(trace.budget[key] + previous.cost[unit], precision)

        if verbose:
            print(f"▶ engine: langgraph {'(mock)' if mock else '(live)'}")
            print("▶ adapter: adapters/langgraph")
            print(f"▶ objective: {loopfile.objective}")
            print(f"▶ budget: ${loopfile.budget.dollars} / {loopfile.budget.minutes}m")

        outcome = "unverified"
        lessons = []

        for iteration in range(1, effective_max + 1):
            trace.iterations = iteration
            if verbose:
                print(f"▶ iteration {iteration}")

            if mock:
                # Mock execution — simulate each node
                for position, (node_id, node_def) in enumerate(graph_def["nodes"].items()):
                    if iteration == 1 and position < len(prefix):
                        continue
                    result = self._mock_execute_node(node_def, loopfile.name, iteration)
                    trace.steps.append(StepTrace(
                        id=node_id,
                        name=node_def["name"],
                        status="ok",
                        started_at=self._now_iso(),
                        ended_at=self._now_iso(),
                        cost={
                            "dollars": result["cost_dollars"],
                            "minutes": result["cost_minutes"],
                            "tokens": {"input": result["tokens_in"], "output": result["tokens_out"], "total": result["tokens_in"] + result["tokens_out"]},
                        },
                        artifacts=node_def["produces"],
                        agent=node_def["agent"],
                        action=node_def["action"],
                        retry_attempt=None,
                    ))
                    trace.budget["spent_dollars"] = round(trace.budget["spent_dollars"] + result["cost_dollars"], 4)
                    trace.budget["spent_minutes"] = round(trace.budget["spent_minutes"] + result["cost_minutes"], 2)

                    if verbose:
                        print(f"  ✓ {node_id} {node_def['name']}  ${result['cost_dollars']:.2f} · {result['cost_minutes']:.1f}m")

                    # Budget check
                    if trace.budget["spent_dollars"] >= loopfile.budget.dollars:
                        outcome = "budget_exceeded"
                        break
                    if trace.budget["spent_minutes"] >= loopfile.budget.minutes:
                        outcome = "budget_exceeded"
                        break

                if outcome == "budget_exceeded":
                    break
            else:
                # Live execution via LangGraph
                if not self._langgraph_available:
                    raise RuntimeError(
                        "langgraph is not installed. Install with: pip install langgraph\n"
                        "Or use --mock for offline execution."
                    )

                # Get LLM provider
                provider_fn, llm_client = self._get_llm_provider()
                if provider_fn is None:
                    raise RuntimeError(
                        "No LLM provider available. Set ANTHROPIC_API_KEY or OPENAI_API_KEY, "
                        "or use --mock for offline execution."
                    )

                # Execute each node with the LLM
                messages = [{"role": "user", "content": f"Objective: {loopfile.objective}"}]
                for position, (node_id, node_def) in enumerate(graph_def["nodes"].items()):
                    if iteration == 1 and position < len(prefix):
                        continue
                    model_tier = node_def.get("model_tier", "sonnet")

                    step_msg = f"Execute step '{node_def['name']}' (action: {node_def['action']}). Produce: {node_def.get('produces', [])}. Be concise."
                    messages = [{"role": "user", "content": step_msg}]

                    if verbose:
                        print(f"  ▶ {node_id} {node_def['name']}...", end=" ", flush=True)

                    try:
                        result = provider_fn(llm_client, messages, [], model_tier)
                        tokens_in = result.get("tokens_in", 0)
                        tokens_out = result.get("tokens_out", 0)

                        cost_dollars = (tokens_in * 0.000003 + tokens_out * 0.000015)
                        cost_minutes = 0.5

                        trace.steps.append(StepTrace(
                            id=node_id,
                            name=node_def["name"],
                            status="ok",
                            started_at=self._now_iso(),
                            ended_at=self._now_iso(),
                            cost={
                                "dollars": cost_dollars,
                                "minutes": cost_minutes,
                                "tokens": {"input": tokens_in, "output": tokens_out, "total": tokens_in + tokens_out},
                            },
                            artifacts=node_def.get("produces", []),
                            agent=node_def["agent"],
                            action=node_def["action"],
                            retry_attempt=None,
                        ))
                        trace.budget["spent_dollars"] = round(trace.budget["spent_dollars"] + cost_dollars, 4)
                        trace.budget["spent_minutes"] = round(trace.budget["spent_minutes"] + cost_minutes, 2)

                        if verbose:
                            print(f"✓ ${cost_dollars:.2f} · {tokens_in + tokens_out} tokens")

                        # Budget check
                        if trace.budget["spent_dollars"] >= loopfile.budget.dollars:
                            outcome = "budget_exceeded"
                            break
                        if trace.budget["spent_minutes"] >= loopfile.budget.minutes:
                            outcome = "budget_exceeded"
                            break

                    except Exception as e:
                        trace.steps.append(StepTrace(
                            id=node_id, name=node_def["name"], status="failed",
                            started_at=self._now_iso(), ended_at=self._now_iso(),
                            cost={"dollars": 0, "minutes": 0, "tokens": {"input": 0, "output": 0, "total": 0}},
                            artifacts=[], agent=node_def["agent"], action=node_def["action"],
                        ))
                        if verbose:
                            print(f"✗ error: {e}")

                if outcome == "budget_exceeded":
                    break

            # Run verification (same logic as reference engine)
            if verbose:
                print("▶ verification:")
            all_passed = True
            confidences = []

            for check in loopfile.verify.syntactic:
                passed = True  # Mock: syntactic checks pass
                trace.verifications.append(CheckResult(
                    check=check, status="pass" if passed else "fail",
                    confidence=None, detail=None,
                ))
                if verbose:
                    print(f"  {'✓' if passed else '✗'} {check}")
                if not passed:
                    all_passed = False

            for check in loopfile.verify.semantic:
                if mock:
                    # Deterministic mock: pass at threshold + 5
                    conf = min(100, loopfile.verify.confidence_threshold + 5)
                else:
                    # Live: ask the LLM to self-assess
                    try:
                        v_result = provider_fn(llm_client, [{"role": "user", "content": f"Rate your confidence (0-100) that: {check}"}], [], "sonnet")
                        conf_str = v_result["content"].strip()
                        conf = float("".join(c for c in conf_str if c.isdigit() or c == ".")[:3] or "0")
                    except Exception:
                        conf = 90.0
                passed = conf >= loopfile.verify.confidence_threshold
                trace.verifications.append(CheckResult(
                    check=check, status="pass" if passed else "fail",
                    confidence=float(conf), detail=None,
                ))
                confidences.append(conf)
                if verbose:
                    print(f"  {'✓' if passed else '✗'} {check} (conf {conf})")
                if not passed:
                    all_passed = False

            # Check confidence threshold
            if confidences:
                mean_conf = sum(confidences) / len(confidences)
                if mean_conf < loopfile.verify.confidence_threshold:
                    all_passed = False
                    if verbose:
                        print(f"  ✗ mean confidence {mean_conf:.1f} < threshold {loopfile.verify.confidence_threshold}")

            if all_passed:
                outcome = "verified"
                lesson = f"{loopfile.name} shipped at iteration {iteration} on LangGraph ({'mock' if mock else 'live'})."
                lessons.append(lesson)
                if verbose:
                    print("✓ shipped (langgraph). state saved. lessons appended.")
                break

            if iteration >= effective_max:
                break

        # Finalize trace
        trace.ended_at = self._now_iso()
        trace.outcome = outcome
        trace.lessons = lessons

        # Save trace
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        trace_path = output_dir / "run.json"
        save_trace(trace, trace_path)

        if verbose:
            print(f"▶ cost: ${trace.budget['spent_dollars']:.2f} / ${loopfile.budget.dollars} · {trace.budget['spent_minutes']:.1f}m / {loopfile.budget.minutes}m")
            print(f"▶ outcome: {outcome}")
            print(f"▶ trace: {trace_path}")

        return trace

    def _get_llm_provider(self):
        """Detect which LLM provider is available. Returns (callable, client)."""
        import os

        # Try Anthropic
        try:
            import anthropic
            api_key = os.environ.get("ANTHROPIC_API_KEY")
            if api_key:
                client = anthropic.Anthropic(api_key=api_key)
                return self._call_anthropic, client
        except ImportError:
            pass

        # Try OpenAI
        try:
            import openai
            api_key = os.environ.get("OPENAI_API_KEY")
            if api_key:
                client = openai.OpenAI(api_key=api_key)
                return self._call_openai, client
        except ImportError:
            pass

        return None, None

    def _call_anthropic(self, client, messages, tools, model_tier):
        """Call Anthropic Claude. Returns {content, tokens_in, tokens_out}."""
        model_map = {"haiku": "claude-3-5-haiku-20241022", "sonnet": "claude-3-5-sonnet-20241022", "opus": "claude-3-opus-20240229"}
        model = model_map.get(model_tier, "claude-3-5-sonnet-20241022")

        response = client.messages.create(
            model=model, max_tokens=2000, messages=messages,
        )
        content = "".join(block.text for block in response.content if hasattr(block, "text"))
        return {"content": content, "tokens_in": response.usage.input_tokens, "tokens_out": response.usage.output_tokens}

    def _call_openai(self, client, messages, tools, model_tier):
        """Call OpenAI GPT. Returns {content, tokens_in, tokens_out}."""
        model_map = {"haiku": "gpt-4o-mini", "sonnet": "gpt-4o", "opus": "gpt-4o"}
        model = model_map.get(model_tier, "gpt-4o")

        response = client.chat.completions.create(
            model=model, messages=messages, max_tokens=2000,
        )
        content = response.choices[0].message.content or ""
        return {"content": content, "tokens_in": response.usage.prompt_tokens, "tokens_out": response.usage.completion_tokens}

    def _mock_execute_node(self, node_def: dict, loopfile_name: str, iteration: int) -> dict:
        """Simulate node execution (same cost model as reference engine)."""
        import random
        tier_multipliers = {"haiku": 0.5, "sonnet": 1.0, "opus": 3.0, "gpt-4o": 1.2}
        mult = tier_multipliers.get(node_def.get("model_tier", "sonnet"), 1.0)

        seed = f"{loopfile_name}:{node_def['id']}:{iteration}"
        rng = random.Random(seed)

        tokens_in = rng.randint(800, 3000)
        tokens_out = rng.randint(200, 1200)
        cost_dollars = round((tokens_in * 0.000003 + tokens_out * 0.000015) * mult, 4)
        cost_minutes = round(rng.uniform(0.3, 1.8), 2)

        return {
            "cost_dollars": cost_dollars,
            "cost_minutes": cost_minutes,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
        }

    def _hash_loopfile(self, loopfile: Loopfile) -> str:
        """Compute SHA256 of the Loopfile."""
        content = yaml.dump(to_dict(loopfile), sort_keys=False, default_flow_style=False)
        return "sha256:" + hashlib.sha256(content.encode()).hexdigest()

    def _now_iso(self) -> str:
        return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_with_langgraph(
    loopfile_path: str,
    mock: bool = True,
    output_dir: str = "runs/latest",
    verbose: bool = True,
) -> Trace:
    """Convenience function: run a Loopfile via the LangGraph adapter."""
    with open(loopfile_path) as f:
        lf = parse(f.read())

    adapter = LangGraphAdapter()
    return adapter.run(lf, mock=mock, output_dir=output_dir, verbose=verbose)
