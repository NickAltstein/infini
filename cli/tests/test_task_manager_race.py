"""Concurrency test for atomic task claiming in task_manager.ack_task."""
from __future__ import annotations

import threading

from infini import task_manager


def test_ack_task_concurrent_claim_only_one_wins(tmp_path, monkeypatch):
    """Two workers racing to claim the same pending task must result in exactly one winner."""
    db_file = tmp_path / "race.db"
    monkeypatch.setenv("INFINI_DB_PATH", str(db_file))

    task = task_manager.create_task("Race task", body="claim me")
    task_id = task["id"]

    barrier = threading.Barrier(2)
    results: dict[str, dict | None] = {}

    def claim(worker_name: str) -> None:
        barrier.wait()
        results[worker_name] = task_manager.ack_task(task_id, worker=worker_name)

    t1 = threading.Thread(target=claim, args=("worker-a",))
    t2 = threading.Thread(target=claim, args=("worker-b",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    winners = [w for w, res in results.items() if res is not None]
    losers = [w for w, res in results.items() if res is None]
    assert len(winners) == 1
    assert len(losers) == 1

    final_task = task_manager.get_task(task_id)
    assert final_task is not None
    assert final_task["status"] == "acked"
    assert final_task["assigned_to"] == winners[0]
