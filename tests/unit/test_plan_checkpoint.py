from __future__ import annotations

import unittest

from intelligence.planning.plan_checkpoint import PlanCheckpoint


class PlanCheckpointTests(unittest.TestCase):
    def test_checkpoint_serialization_round_trip(self) -> None:
        checkpoint = PlanCheckpoint.create(
            plan_id="plan-1",
            execution_snapshot={"plan_id": "plan-1", "steps": []},
            verification_snapshot={"step-1": "verified"},
            recovery_metadata={"stage": "test"},
        )

        restored = PlanCheckpoint.from_dict(checkpoint.to_dict())

        self.assertEqual(restored.checkpoint_id, checkpoint.checkpoint_id)
        self.assertEqual(restored.plan_id, "plan-1")
        self.assertEqual(restored.verification_snapshot["step-1"], "verified")
