"""Compare timing-only cue lists. No transcripts, network calls or model keys."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def label(value):
    return isinstance(value, str) and bool(value.strip())


def index_cues(rows):
    """Reject ambiguous joins. Timing overlap alone does not make a join ambiguous."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected a nonempty list of cues")
    cues = {}
    for row in rows:
        if not isinstance(row, list) or len(row) != 3:
            raise ValueError("expected [id, start_ms, end_ms]")
        key, start, end = row
        if not label(key) or key in cues:
            raise ValueError("empty or duplicate cue ID")
        if type(start) is not int or type(end) is not int or not 0 <= start < end:
            raise ValueError("invalid time range")
        cues[key] = (start, end)
    return cues


def compare(master, track, limit):
    try:
        cues = index_cues(track)
    except ValueError as exc:
        return [{"reason": "invalid_track", "detail": str(exc)}]
    issues = []
    for key in master:
        if key not in cues:
            issues.append({"reason": "missing_cue", "id": key})
    if [k for k in master if k in cues] != [k for k in cues if k in master]:
        issues.append({"reason": "changed_order"})
    for key, (start, end) in cues.items():
        if key not in master:
            issues.append({"reason": "unexpected_cue", "id": key})
            continue
        a, b = master[key]
        if max(abs(start - a), abs(end - b)) > limit:
            issues.append({"reason": "drift", "id": key,
                           "start_delta_ms": start - a, "end_delta_ms": end - b})
    latest_end, owner = -1, None
    for key, (start, end) in sorted(cues.items(), key=lambda item: item[1]):
        if start < latest_end:
            issues.append({"reason": "overlap", "id": key, "with": owner,
                           "overlap_ms": min(end, latest_end) - start})
        if end > latest_end:
            latest_end, owner = end, key
    return issues


def assess(batch):
    if not isinstance(batch, dict) or not label(batch.get("cut")):
        raise ValueError("missing cut identifier")
    required, tracks = batch.get("required"), batch.get("tracks")
    limit = batch.get("tolerance_ms")
    if not (isinstance(required, list) and required and all(map(label, required))
            and len(required) == len(set(required))):
        raise ValueError("expected distinct required track identifiers")
    if not isinstance(tracks, dict) or not all(map(label, tracks)):
        raise ValueError("invalid track inventory")
    if type(limit) is not int or limit < 0:
        raise ValueError("expected a nonnegative integer tolerance")
    master = index_cues(batch.get("master"))
    ends = [end for _, end in master.values()]
    starts = [start for start, _ in master.values()]
    if any(start < end for end, start in zip(ends, starts[1:])):
        raise ValueError("master must be ordered and non-overlapping")
    extra = sorted(set(tracks) - set(required))
    inventory = {"cut": batch["cut"], "tolerance_ms": limit, "required": required,
                 "missing": [k for k in required if k not in tracks], "unexpected": extra}
    exceptions = {}
    status = {}
    for name in required:
        issues = (compare(master, tracks[name], limit) if name in tracks
                  else [{"reason": "missing_track"}])
        status[name] = "hold" if issues else "clear"
        if issues:
            exceptions[name] = issues
    for name in extra:
        exceptions[name] = [{"reason": "unexpected_track"}]
    decision = {"cut": batch["cut"], "tracks": status,
                "batch": "hold" if exceptions else "clear"}
    return {"inventory": inventory, "exceptions": exceptions, "decision": decision}


def unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path, help="New directory for this run")
    args = parser.parse_args()
    try:
        raw = args.manifest.read_text(encoding="utf-8-sig")
        result = assess(json.loads(raw, object_pairs_hook=unique_keys))
        args.output.mkdir(parents=True, exist_ok=False)
        for name, data in result.items():
            (args.output / f"{name}.json").write_text(
                json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps(result["decision"]))
    return 1 if result["decision"]["batch"] == "hold" else 0


if __name__ == "__main__":
    raise SystemExit(main())
