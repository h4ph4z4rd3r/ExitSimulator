"""Asyncio WebSocket + HTTP bridge server hosted by Python for Unity clients."""

import asyncio
from collections.abc import Callable
import json
import threading
from typing import Any
import wsproto
import wsproto.events

from exit_simulator.models.exit_plan import ContractDocument, ExitPlanDocument
from exit_simulator.models.scenario import EventTick
from exit_simulator.models.simulation import InteractionMessage
from exit_simulator.unity.protocol import BridgeEnvelope


class _ConnectedClient:
    def __init__(self, writer: asyncio.StreamWriter, ws: wsproto.WSConnection) -> None:
        self.writer = writer
        self.ws = ws
        self.ready = False


class UnityBridgeServer:
    """Hosts a local WebSocket (/ws) and HTTP (/health, /state) endpoint for Unity."""

    def __init__(
        self,
        run_id: str,
        host: str = "127.0.0.1",
        port: int = 8765,
        exit_plan: ExitPlanDocument | None = None,
        contract: ContractDocument | None = None,
        ack_timeout_seconds: float = 30.0,
    ) -> None:
        self.run_id = run_id
        self.host = host
        self._requested_port = port
        self.port: int = port
        self.exit_plan = exit_plan
        self.contract = contract
        self.ack_timeout_seconds = ack_timeout_seconds

        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._started_event = threading.Event()
        self._clients: set[_ConnectedClient] = set()
        self._server: asyncio.AbstractServer | None = None

        self._ack_waiters: dict[str, asyncio.Future[bool]] = {}
        self._human_turn_queue: asyncio.Queue[dict[str, Any]] | None = None
        self._ready_event: asyncio.Event | None = None

        self.latest_state: dict[str, Any] = {
            "run_id": run_id,
            "status": "INITIALIZED",
            "tick": 0,
            "cif_status": "NORMAL",
            "events_sent": 0,
        }
        self.event_history: list[dict[str, Any]] = []
        self._last_scene_load_json: str | None = None

    @property
    def client_count(self) -> int:
        return len(self._clients)

    @property
    def ws_url(self) -> str:
        return f"ws://{self.host}:{self.port}/ws"

    def start(self) -> None:
        """Start the WebSocket/HTTP server in a background daemon thread."""
        if self._thread and self._thread.is_alive():
            return
        self._started_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="unity-bridge", daemon=True)
        self._thread.start()
        if not self._started_event.wait(timeout=5.0):
            raise RuntimeError("Timed out starting UnityBridgeServer.")

    def stop(self) -> None:
        """Gracefully shut down the bridge server and event loop."""
        loop = self._loop
        if not loop or loop.is_closed():
            return

        async def _shutdown() -> None:
            for client in list(self._clients):
                try:
                    client.writer.close()
                except Exception:
                    pass
            self._clients.clear()
            if self._server is not None:
                self._server.close()
                await self._server.wait_closed()

        fut = asyncio.run_coroutine_threadsafe(_shutdown(), loop)
        try:
            fut.result(timeout=3.0)
        except Exception:
            pass
        loop.call_soon_threadsafe(loop.stop)
        if self._thread:
            self._thread.join(timeout=3.0)

    def _run_loop(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        self._human_turn_queue = asyncio.Queue()
        self._ready_event = asyncio.Event()

        async def _boot() -> None:
            self._server = await asyncio.start_server(
                self._handle_connection, self.host, self._requested_port
            )
            sockets = self._server.sockets
            if sockets:
                self.port = sockets[0].getsockname()[1]
            self._started_event.set()

        loop.run_until_complete(_boot())
        try:
            loop.run_forever()
        finally:
            loop.close()

    async def _handle_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            raw_head = await reader.readuntil(b"\r\n\r\n")
        except (asyncio.IncompleteReadError, ConnectionError, asyncio.LimitOverrunError):
            writer.close()
            return

        head_text = raw_head.decode("latin-1", errors="replace")
        if "upgrade: websocket" in head_text.lower():
            await self._handle_websocket(raw_head, reader, writer)
        else:
            await self._handle_http(head_text, writer)

    async def _handle_http(self, head_text: str, writer: asyncio.StreamWriter) -> None:
        first_line = head_text.splitlines()[0] if head_text else "GET / HTTP/1.1"
        parts = first_line.split()
        path = parts[1] if len(parts) > 1 else "/"

        if path == "/health":
            status = "200 OK"
            payload = {"status": "ok", "connected_clients": len(self._clients), "run_id": self.run_id}
        elif path == "/state":
            status = "200 OK"
            payload = {**self.latest_state, "connected_clients": len(self._clients)}
        else:
            status = "404 Not Found"
            payload = {"error": f"Unknown endpoint: {path}"}

        body = json.dumps(payload).encode("utf-8")
        response = (
            f"HTTP/1.1 {status}\r\n"
            "Content-Type: application/json\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n"
        ).encode("latin-1") + body
        writer.write(response)
        await writer.drain()
        writer.close()

    async def _handle_websocket(
        self,
        initial_bytes: bytes,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        ws = wsproto.WSConnection(wsproto.ConnectionType.SERVER)
        client = _ConnectedClient(writer=writer, ws=ws)
        ws.receive_data(initial_bytes)
        text_buffer: list[str] = []

        for event in ws.events():
            if isinstance(event, wsproto.events.Request):
                writer.write(ws.send(wsproto.events.AcceptConnection()))
                await writer.drain()
                self._clients.add(client)

        try:
            while True:
                data = await reader.read(65536)
                if not data:
                    break
                ws.receive_data(data)
                for event in ws.events():
                    if isinstance(event, wsproto.events.TextMessage):
                        text_buffer.append(event.data)
                        if event.message_finished:
                            full_text = "".join(text_buffer)
                            text_buffer.clear()
                            await self._on_client_message(client, full_text)
                    elif isinstance(event, wsproto.events.Ping):
                        writer.write(ws.send(event.response()))
                        await writer.drain()
                    elif isinstance(event, wsproto.events.CloseConnection):
                        writer.write(ws.send(event.response()))
                        await writer.drain()
                        return
        except ConnectionError:
            pass
        finally:
            self._clients.discard(client)
            try:
                writer.close()
            except Exception:
                pass

    async def _on_client_message(self, client: _ConnectedClient, raw_text: str) -> None:
        try:
            env = BridgeEnvelope.model_validate_json(raw_text)
        except Exception:
            return

        if env.type == "client.ready":
            client.ready = True
            if self._last_scene_load_json is not None:
                await self._send_to_client(client, self._last_scene_load_json)
            if self._ready_event is not None:
                self._ready_event.set()
        elif env.type == "avatar.presentation_done":
            msg_id = str(env.payload.get("message_id", ""))
            fut = self._ack_waiters.pop(msg_id, None)
            if fut and not fut.done():
                fut.set_result(True)
        elif env.type == "human.turn_submitted":
            if self._human_turn_queue is not None:
                await self._human_turn_queue.put(env.payload)
        elif env.type == "scene.query_document":
            await self._handle_document_query(client, env)

    async def _handle_document_query(self, client: _ConnectedClient, env: BridgeEnvelope) -> None:
        doc_type = str(env.payload.get("doc_type", "plan")).lower()
        keyword = str(env.payload.get("keyword", "")).strip()
        excerpts: list[dict[str, str]] = []

        if doc_type == "contract" and self.contract is not None:
            for c in self.contract.find_clauses(keyword)[:3]:
                excerpts.append({"heading": f"{c.clause_id} {c.title}", "text": c.text})
        elif self.exit_plan is not None:
            for heading, body in list(self.exit_plan.find_sections(keyword).items())[:3]:
                excerpts.append({"heading": heading, "text": body[:1000]})

        reply = BridgeEnvelope(
            type="document.excerpt",
            run_id=self.run_id,
            tick=env.tick,
            payload={"keyword": keyword, "doc_type": doc_type, "matches": excerpts},
        )
        await self._send_to_client(client, reply.model_dump_json())

    async def _send_to_client(self, client: _ConnectedClient, payload: str) -> None:
        try:
            out = client.ws.send(wsproto.events.TextMessage(data=payload))
            client.writer.write(out)
            await client.writer.drain()
        except Exception:
            self._clients.discard(client)

    def wait_for_client(self, timeout: float = 10.0) -> bool:
        """Block until at least one Unity client sends client.ready (or timeout)."""
        loop = self._loop
        if not loop or not self._ready_event:
            return False

        async def _wait() -> bool:
            if any(c.ready for c in self._clients):
                return True
            assert self._ready_event is not None
            try:
                await asyncio.wait_for(self._ready_event.wait(), timeout=timeout)
                return True
            except asyncio.TimeoutError:
                return False

        return asyncio.run_coroutine_threadsafe(_wait(), loop).result(timeout=timeout + 1.0)

    def emit_event(self, event_type: str, tick: int, payload: dict[str, Any]) -> None:
        """SimulationEventObserver entrypoint: broadcast event to Unity and optionally await ack."""
        env = BridgeEnvelope(type=event_type, run_id=self.run_id, tick=tick, payload=payload)
        self.latest_state["tick"] = tick
        self.latest_state["events_sent"] = int(self.latest_state["events_sent"]) + 1
        if "cif_status" in payload:
            self.latest_state["cif_status"] = payload["cif_status"]
        if event_type == "simulation.complete":
            self.latest_state["status"] = "COMPLETED"
        elif event_type == "tick.start":
            self.latest_state["status"] = "RUNNING"

        self.event_history.append(env.model_dump(mode="json"))
        if event_type == "scene.load":
            self._last_scene_load_json = env.model_dump_json()

        loop = self._loop
        if not loop or loop.is_closed() or not self._clients:
            return

        wait_ack = event_type == "avatar.speak" and bool(payload.get("wait_for_ack"))
        ack_msg_id = str(payload.get("message_id", "")) if wait_ack else ""

        async def _dispatch() -> None:
            fut: asyncio.Future[bool] | None = None
            if wait_ack and ack_msg_id:
                fut = loop.create_future()
                self._ack_waiters[ack_msg_id] = fut

            raw = env.model_dump_json()
            for client in list(self._clients):
                await self._send_to_client(client, raw)

            if fut is not None and self._clients:
                try:
                    await asyncio.wait_for(fut, timeout=self.ack_timeout_seconds)
                except asyncio.TimeoutError:
                    self._ack_waiters.pop(ack_msg_id, None)

        coro = asyncio.run_coroutine_threadsafe(_dispatch(), loop)
        coro.result(timeout=self.ack_timeout_seconds + 2.0)

    def make_human_input_callback(
        self,
        terminal_fallback: Callable[[str, EventTick, list[InteractionMessage]], str] | None = None,
        timeout_seconds: float = 300.0,
    ) -> Callable[[str, EventTick, list[InteractionMessage]], str]:
        """Return a HumanInputCallback accepting Unity human.turn_submitted with terminal fallback."""

        def _callback(role_name: str, tick: EventTick, messages: list[InteractionMessage]) -> str:
            loop = self._loop
            if loop and not loop.is_closed() and self._clients and self._human_turn_queue is not None:
                async def _await_human() -> str | None:
                    assert self._human_turn_queue is not None
                    deadline = loop.time() + timeout_seconds
                    while self._clients:
                        remaining = deadline - loop.time()
                        if remaining <= 0:
                            return None
                        try:
                            item = await asyncio.wait_for(
                                self._human_turn_queue.get(), timeout=min(1.0, remaining)
                            )
                            submitted_role = str(item.get("role_name", ""))
                            if not submitted_role or submitted_role.lower() == role_name.lower():
                                return str(item.get("text", "")).strip()
                        except asyncio.TimeoutError:
                            continue
                    return None

                unity_text = asyncio.run_coroutine_threadsafe(_await_human(), loop).result(
                    timeout=timeout_seconds + 2.0
                )
                if unity_text:
                    return unity_text

            if terminal_fallback is not None:
                return terminal_fallback(role_name, tick, messages)
            return (
                f"[{role_name} - Human] Acknowledged '{tick.label}'. "
                "Coordinating response per Exit Plan RACI."
            )

        return _callback
