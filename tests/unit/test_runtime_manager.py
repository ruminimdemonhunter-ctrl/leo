from __future__ import annotations

import unittest

from core.runtime import RuntimeManager, RuntimeStatus, SubsystemStatus


class RuntimeManagerTests(unittest.IsolatedAsyncioTestCase):
    async def test_runtime_manager_startup_shutdown(self) -> None:
        calls: list[str] = []
        manager = RuntimeManager()

        async def startup() -> None:
            calls.append("startup")

        async def shutdown() -> None:
            calls.append("shutdown")

        manager.register_subsystem("test_subsystem", startup=startup, shutdown=shutdown)

        await manager.async_start()

        self.assertEqual(manager.state.status, RuntimeStatus.RUNNING)
        self.assertEqual(manager.state.subsystem("test_subsystem").status, SubsystemStatus.RUNNING)

        await manager.async_shutdown()

        self.assertEqual(manager.state.status, RuntimeStatus.STOPPED)
        self.assertEqual(manager.state.subsystem("test_subsystem").status, SubsystemStatus.STOPPED)
        self.assertEqual(calls, ["startup", "shutdown"])

    async def test_runtime_state_records_startup_error(self) -> None:
        manager = RuntimeManager()

        async def startup() -> None:
            raise RuntimeError("boom")

        manager.register_subsystem("bad_subsystem", startup=startup)

        with self.assertRaises(RuntimeError):
            await manager.async_start()

        self.assertEqual(manager.state.status, RuntimeStatus.ERROR)
        self.assertEqual(manager.state.subsystem("bad_subsystem").status, SubsystemStatus.ERROR)
        self.assertEqual(manager.state.error, "boom")
