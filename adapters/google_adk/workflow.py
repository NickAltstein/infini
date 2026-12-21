"""Build a single Google ADK pass from explicitly bound local functions."""

from __future__ import annotations

import inspect
import json
from collections.abc import Callable, Mapping
from graphlib import TopologicalSorter
from typing import Any

from google.adk import Workflow
from google.adk.workflow import START, JoinNode, node
from infini.parse import Loopfile, Step

Handler = Callable[[dict[str, Any]], Any]


def _step_node(step: Step, handler: Handler):
    parents = tuple(step.depends_on)

    async def invoke(node_input):
        # ADK supplies the original message to roots, a single result along
        # one edge, and the predecessors' node names at a join.
        if not parents:
            inputs = {}
        elif len(parents) == 1:
            inputs = {parents[0]: node_input}
        else:
            inputs = {key: node_input[f"step_{key}"] for key in parents}
        result = handler(inputs)
        if inspect.isawaitable(result):
            result = await result
        if not isinstance(result, (dict, list)):
            raise TypeError(f"{step.id}: handlers must return a JSON object or array")
        json.dumps(result, allow_nan=False)
        return result

    return node(invoke, name=f"step_{step.id}")


def build_workflow(
    loopfile: Loopfile, handlers: Mapping[tuple[str, str], Handler]
) -> Workflow:
    """Translate dependencies to ADK edges, resolving actions before execution."""
    agents = {agent.name for agent in loopfile.agents}
    if len(agents) != len(loopfile.agents):
        raise ValueError("Duplicate agent name")
    graph = {s.id: s.depends_on for s in loopfile.steps}
    if len(graph) != len(loopfile.steps):
        raise ValueError("Duplicate step id")

    tasks = {}
    for step in loopfile.steps:
        if step.uses not in agents:
            raise ValueError(f"{step.id}: unknown agent {step.uses}")
        if step.retry is not None:
            raise ValueError(f"{step.id}: retry requires a full loop runner")
        if len(step.depends_on) != len(set(step.depends_on)):
            raise ValueError(f"{step.id}: duplicate dependency")
        for parent in step.depends_on:
            if parent not in graph:
                raise ValueError(f"{step.id}: unknown dependency {parent}")

        handler = handlers.get((step.uses, step.action))
        if handler is None:
            raise ValueError(f"{step.id}: no handler for {step.uses}/{step.action}")
        if not callable(handler):
            raise TypeError(f"{step.id}: handler must be callable")
        tasks[step.id] = _step_node(step, handler)

    # A workflow may allow cycles. A Loopfile dependency graph must not.
    TopologicalSorter(graph).prepare()
    edges = []
    for key, parents in graph.items():
        if not parents:
            edges.append((START, tasks[key]))
        elif len(parents) == 1:
            edges.append((tasks[parents[0]], tasks[key]))
        else:
            barrier = JoinNode(name=f"join_{key}")
            edges.extend((tasks[parent], barrier) for parent in parents)
            edges.append((barrier, tasks[key]))
    # ADK requires a single terminal output, even for independent steps.
    nonterminal = {parent for parents in graph.values() for parent in parents}
    leaves = [key for key in graph if key not in nonterminal]
    if len(leaves) > 1:
        join = JoinNode(name="collect_leaves")
        edges.extend((tasks[key], join) for key in leaves)

        def outputs(node_input):
            return {key: node_input[f"step_{key}"] for key in leaves}

        edges.append((join, outputs))

    return Workflow(name="loop_" + loopfile.name.replace("-", "_"), edges=edges)
