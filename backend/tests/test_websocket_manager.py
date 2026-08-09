import asyncio
import platform
import sys
import threading
import warnings
from unittest.mock import AsyncMock

from core.realtime.websocket_manager import AuditWebSocketManager
from starlette.websockets import WebSocketState


def _new_worker_loop():
    if platform.system() == "Windows" and sys.version_info >= (3, 8):
        policy = asyncio.WindowsProactorEventLoopPolicy()
        return policy.new_event_loop()
    return asyncio.new_event_loop()


def test_broadcast_on_main_loop_sends_to_connected_clients():
    async def run():
        manager = AuditWebSocketManager()
        manager.register_main_loop(asyncio.get_running_loop())

        socket = AsyncMock()
        manager.active_connections["audit_1"] = [socket]

        await manager.broadcast("audit_1", {"type": "audit_status_update", "payload": {"message": "hi"}})

        socket.send_json.assert_awaited_once()

    asyncio.run(run())


def test_broadcast_from_worker_loop_uses_main_loop():
    main_ready = threading.Event()
    main_loop_holder = []
    worker_error = []
    done = threading.Event()

    def run_main():
        loop = _new_worker_loop()
        asyncio.set_event_loop(loop)
        main_loop_holder.append(loop)

        async def main_coro():
            manager = AuditWebSocketManager()
            manager.register_main_loop(asyncio.get_running_loop())

            socket = AsyncMock()
            manager.active_connections["audit_2"] = [socket]
            message = {"type": "audit_status_update", "payload": {"message": "from worker"}}
            main_ready.set()

            def run_worker():
                worker_loop = _new_worker_loop()
                asyncio.set_event_loop(worker_loop)
                try:
                    worker_loop.run_until_complete(manager.broadcast("audit_2", message))
                except Exception as exc:
                    worker_error.append(exc)
                finally:
                    worker_loop.close()
                    done.set()

            thread = threading.Thread(target=run_worker)
            thread.start()
            assert done.wait(timeout=5)
            thread.join(timeout=5)

            await asyncio.sleep(0.05)
            socket.send_json.assert_awaited_once_with(message)

        loop.run_until_complete(main_coro())
        loop.close()

    main_thread = threading.Thread(target=run_main)
    main_thread.start()
    assert main_ready.wait(timeout=5)
    main_thread.join(timeout=10)

    assert not worker_error


def test_notify_broadcast_from_worker_thread_schedules_on_main_loop():
    done = threading.Event()
    worker_error = []

    def run_main():
        loop = _new_worker_loop()
        asyncio.set_event_loop(loop)

        async def main_coro():
            manager = AuditWebSocketManager()
            manager.register_main_loop(asyncio.get_running_loop())

            socket = AsyncMock()
            manager.active_connections["audit_3"] = [socket]
            message = {"type": "scenario_update", "payload": {"scenario_id": "s1"}}

            def run_worker():
                try:
                    manager.notify_broadcast("audit_3", message)
                except Exception as exc:
                    worker_error.append(exc)
                finally:
                    done.set()

            thread = threading.Thread(target=run_worker)
            thread.start()
            assert done.wait(timeout=5)
            thread.join(timeout=5)

            await asyncio.sleep(0.05)
            socket.send_json.assert_awaited_once_with(message)

        loop.run_until_complete(main_coro())
        loop.close()

    run_main()
    assert not worker_error


def test_broadcast_removes_disconnected_sockets():
    async def run():
        manager = AuditWebSocketManager()
        manager.register_main_loop(asyncio.get_running_loop())

        good_socket = AsyncMock()
        bad_socket = AsyncMock()
        bad_socket.send_json.side_effect = RuntimeError("connection closed")
        manager.active_connections["audit_4"] = [good_socket, bad_socket]

        await manager.broadcast("audit_4", {"type": "audit_status_update", "payload": {}})

        assert manager.active_connections["audit_4"] == [good_socket]
        good_socket.send_json.assert_awaited_once()

    asyncio.run(run())


def test_broadcast_skips_sockets_not_in_connected_state():
    async def run():
        manager = AuditWebSocketManager()
        manager.register_main_loop(asyncio.get_running_loop())

        good_socket = AsyncMock()
        bad_socket = AsyncMock()
        bad_socket.client_state = WebSocketState.DISCONNECTED
        manager.active_connections["audit_5"] = [good_socket, bad_socket]

        await manager.broadcast("audit_5", {"type": "audit_status_update", "payload": {}})

        assert manager.active_connections["audit_5"] == [good_socket]
        good_socket.send_json.assert_awaited_once()
        bad_socket.send_json.assert_not_awaited()

    asyncio.run(run())


def test_broadcast_noop_when_session_has_no_connections():
    async def run():
        manager = AuditWebSocketManager()
        manager.register_main_loop(asyncio.get_running_loop())

        await manager.broadcast("missing_session", {"type": "audit_status_update", "payload": {}})

    asyncio.run(run())


def test_broadcast_noop_without_main_loop_does_not_warn():
    """Celery/workers have no API WebSocket loop; skip without leaking a coroutine."""
    async def run():
        manager = AuditWebSocketManager()
        socket = AsyncMock()
        manager.active_connections["audit_celery"] = [socket]

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            await manager.broadcast(
                "audit_celery",
                {"type": "audit_status_update", "payload": {"message": "skip"}},
            )

        assert not any(issubclass(w.category, RuntimeWarning) for w in caught)
        socket.send_json.assert_not_awaited()

    asyncio.run(run())
