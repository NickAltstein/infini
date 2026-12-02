# Trace Schema (`run.json`)

INFINI run traces are written as JSON files (`run.json`, e.g. `runs/latest/run.json`). SQLite (`~/.infini/infini.db`) is **only** used for the local task/message/lesson coordination bus (`infini task`, `infini skill`, and `--plan`), never for storing run traces.

## Top-Level Fields

| Key | Type | Description |
| :--- | :--- | :--- |
| `loopfile` | `string` | Name of the Loopfile (`LOOPFILE` / `name`). |
| `loopfile_hash` | `string` | `sha256:...` digest of the Loopfile inputs. |
| `engine` | `object` | `{"type": string, "version": string}` identifying the engine that ran the loop. |
| `started_at` | `string` | ISO-8601 UTC timestamp (`...Z`) when the run started. |
| `ended_at` | `string` | ISO-8601 UTC timestamp (`...Z`) when the run finished. |
| `iterations` | `integer` | Number of loop iterations executed. |
| `steps` | `array<object>` | Executed step records (`id`, `name`, `status`, `started_at`, `ended_at`, `cost`, `artifacts`, `agent`, `action`, `retry_attempt`, `extensions`). |
| `verifications` | `array<object>` | Verification check records (`check`, `status`, `confidence`, `detail`). |
| `budget` | `object` | Totals (`spent_dollars`, `spent_minutes`, `spent_tokens`). |
| `outcome` | `string` | Terminal outcome (`"verified"`, `"budget_exceeded"`, `"stagnation_halted"`, etc.). Note: `"verified"` is INFINI's internal label, not an independent check. |
| `lessons` | `array<string>` | Summary lessons emitted by the run. |
| `provenance` | `object` | Signature/hash metadata (`engine_signature`, `artifact_hashes`, `public_key`, `canonical_hash`; populated when `--sign` is passed). |
| `extensions` | `object` | Extension metadata including `loop_brakes` (`max_runs`, `max_dollars`, `max_tokens`, `stagnation_limit`, `state_persisted_per_step`, `stagnant_consecutive_rounds`, `tripped`). |
| `replay_of` | `string \| null` | Source trace path/ID when created by `infini replay`. |
| `replay_from_step` | `string \| null` | Step ID passed to `infini replay --step`. |
| `settlement` | `object \| null` | Mock/internal settlement metadata (`status`, `settled_amount_usd`, `payment_method`, `wallet_address`, `settlement_rule`, `receipt_hash`, `tx_hash`, `holds_settled`). |

## Real Example (`examples/quickstart.yaml`, `--mock --sign`)

```json
{
  "loopfile": "quickstart",
  "loopfile_hash": "sha256:63899e1dda6151f926b3ec7725053de61c2d39d35a4cd412f12dd2fffae780ab",
  "engine": {
    "type": "infini-reference",
    "version": "1.0.0"
  },
  "started_at": "2026-12-02T02:08:09Z",
  "ended_at": "2026-12-02T02:08:09Z",
  "iterations": 2,
  "steps": [
    {
      "id": "s1",
      "name": "analyze",
      "status": "ok",
      "started_at": "2026-12-02T02:08:09Z",
      "ended_at": "2026-12-02T02:08:09Z",
      "cost": {
        "dollars": 0.0109,
        "minutes": 0.58,
        "tokens": { "input": 1730, "output": 1105, "total": 2835 }
      },
      "artifacts": ["report.md"],
      "agent": "researcher",
      "action": "summarize_project",
      "retry_attempt": null,
      "extensions": {}
    }
  ],
  "verifications": [
    { "check": "report.md:exists", "status": "pass", "confidence": null, "detail": null },
    { "check": "judge:summary_quality>=80", "status": "fail", "confidence": 78.0, "detail": null }
  ],
  "budget": {
    "spent_dollars": 0.0222,
    "spent_minutes": 1.23,
    "spent_tokens": 6062
  },
  "outcome": "verified",
  "lessons": [
    "quickstart shipped at iteration 2 with mean confidence 82.0."
  ],
  "provenance": {
    "engine_signature": "ed25519:...",
    "artifact_hashes": {},
    "public_key": "ed25519:...",
    "canonical_hash": "sha256:..."
  },
  "extensions": {
    "loop_brakes": {
      "max_runs": 5,
      "max_dollars": 1,
      "max_tokens": null,
      "stagnation_limit": 2,
      "state_persisted_per_step": true,
      "stagnant_consecutive_rounds": 0,
      "tripped": null
    }
  },
  "replay_of": null,
  "replay_from_step": null,
  "settlement": {
    "status": "settled",
    "settled_amount_usd": 0.0222,
    "payment_method": "api_key",
    "wallet_address": "0x402_agent_wallet_ec20",
    "settlement_rule": "hold_until_verified",
    "receipt_hash": "sha256:...",
    "tx_hash": "0x402_tx_...",
    "holds_settled": 2
  }
}
```
