// SPDX-License-Identifier: MIT
// One short-lived, offline Mastra workflow per Loopfile iteration.
import { readFileSync, writeSync } from "node:fs";
import { createStep, createWorkflow } from "@mastra/core/workflows";
import { z } from "zod";

const { name, layers, remaining } = JSON.parse(readFileSync(0, "utf8"));
const emit = (event) => writeSync(1, JSON.stringify(event) + "\n");
const key = (id) => "loop-" + id;
const output = z.object({ artifacts: z.array(z.string()) });
let stopped = null;

function compile(step) {
  return createStep({
    id: key(step.id),
    inputSchema: z.unknown(),
    retries: step.retries,
    outputSchema: output,
    execute: async ({ getStepResult, runId }) => {
      // A parallel group shares one ledger. Check and debit synchronously
      // before any work, so two siblings cannot spend the same allowance.
      if (stopped) return { artifacts: [] };
      const inputs = step.depends_on.flatMap((id) =>
        output.parse(getStepResult(key(id))).artifacts
      );
      for (const unit of Object.keys(remaining)) {
        if (step.cost[unit] > remaining[unit]) {
          stopped = { step: step.id, unit };
          return { artifacts: [] };
        }
      }
      for (const unit of Object.keys(remaining)) remaining[unit] -= step.cost[unit];

      // Mock agent. Store JSON receipts in memory. Loopfile text is data,
      // including action names and paths, never a shell command or write path.
      const receipt = JSON.stringify({ step: step.id, action: step.action, inputs });
      const artifacts = step.produces;
      emit({ kind: "step", id: step.id, runId, receipt, artifacts });
      return { artifacts };
    },
  });
}

const workflow = createWorkflow({
  id: "infini-" + name,
  inputSchema: z.object({}),
  outputSchema: z.unknown(),
});
for (const layer of layers) {
  const steps = layer.map(compile);
  if (steps.length === 1) workflow.then(steps[0]);
  else workflow.parallel(steps);
}
workflow.commit();

const run = await workflow.createRun();
const result = await run.start({ inputData: {} });
if (result.status !== "success") {
  throw new Error(result.error?.message ?? "Mastra workflow " + result.status);
}
emit({ kind: "end", runId: run.runId, stopped });
