"""Headless WebSocket + HTTP integration tests for the Unity bridge server."""

import json
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
import urllib.request
import wsproto
import wsproto.events

from exit_simulator.config import SimulatorConfig
from exit_simulator.ingestion.loader import load_contract, load_exit_plan, load_scenario
from exit_simulator.llm.mock import MockLLMProvider
from exit_simulator.orchestration.engine import SimulationEngine
from exit_simulator.unity.bridge_server import UnityBridgeServer
from exit_simulator.unity.protocol import BridgeEnvelope

REPO_ROOT = Path(__file__).resolve().parent.parent


class _HeadlessUnityClient:
    """Minimal synchronous wsproto client simulating Unity connecting to Python."""

    def __init__(self, host: str, port: int) -> None:
        self.sock = socket.create_connection((host, port), timeout=5.0)
        self.ws = wsproto.WSConnection(wsproto.ConnectionType.CLIENT)
        self.received: list[BridgeEnvelope] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

        req = self.ws.send(wsproto.events.Request(host=f"{host}:{port}", target="/ws"))
        self.sock.sendall(req)

        # Complete WebSocket handshake
        while True:
            data = self.sock.recv(4096)
            self.ws.receive_data(data)
            accepted = False
            for event in self.ws.events():
                if isinstance(event, wsproto.events.AcceptConnection):
                    accepted = True
            if accepted:
                break

    def start_loop(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def send_envelope(self, msg_type: str, tick: int, payload: dict) -> None:
        env = BridgeEnvelope(type=msg_type, tick=tick, payload=payload)
        frame = self.ws.send(wsproto.events.TextMessage(data=env.model_dump_json()))
        self.sock.sendall(frame)

    def _run(self) -> None:
        buf: list[str] = []
        self.sock.settimeout(0.2)
        while not self._stop.is_set():
            try:
                data = self.sock.recv(16384)
            except TimeoutError:
                continue
            except OSError:
                break
            if not data:
                break
            self.ws.receive_data(data)
            for event in self.ws.events():
                if isinstance(event, wsproto.events.TextMessage):
                    buf.append(event.data)
                    if event.message_finished:
                        env = BridgeEnvelope.model_validate_json("".join(buf))
                        buf.clear()
                        self.received.append(env)
                        self._auto_respond(env)

    def _auto_respond(self, env: BridgeEnvelope) -> None:
        if env.type == "human.prompt_turn":
            role = env.payload["role_name"]
            self.send_envelope(
                "human.turn_submitted",
                env.tick,
                {"role_name": role, "text": f"[Unity Avatar] {role} triggers BCM fallback."},
            )
        elif env.type == "avatar.speak" and env.payload.get("wait_for_ack"):
            self.send_envelope(
                "avatar.presentation_done",
                env.tick,
                {"message_id": env.payload["message_id"]},
            )

    def close(self) -> None:
        self._stop.set()
        try:
            self.sock.sendall(self.ws.send(wsproto.events.CloseConnection(code=1000)))
        except OSError:
            pass
        self.sock.close()
        if self._thread:
            self._thread.join(timeout=2.0)


class TestUnityBridge(unittest.TestCase):
    def test_unity_websocket_and_http_bridge_end_to_end(self) -> None:
        scenario = load_scenario(REPO_ROOT / "scenarios" / "payment_platform_failure.yaml")
        # Add a scripted action to tick 1 in memory to verify scenario scripted_action emission
        tick1 = scenario.event_timeline[0].model_copy(
            update={"scripted_actions": ["alarm_cif_degraded"]}
        )
        scenario = scenario.model_copy(
            update={
                "unity_scene": "WarRoom",
                "event_timeline": [tick1],
            }
        )
        exit_plan = load_exit_plan(REPO_ROOT / "docs_examples" / "fictive exit plan 2.txt")
        contract = load_contract(REPO_ROOT / "docs_examples" / "fictive contract.txt")

        with tempfile.TemporaryDirectory() as tmpdir:
            bridge = UnityBridgeServer(
                run_id="unity-test",
                host="127.0.0.1",
                port=0,
                exit_plan=exit_plan,
                contract=contract,
                ack_timeout_seconds=5.0,
            )
            bridge.start()
            client = _HeadlessUnityClient("127.0.0.1", bridge.port)
            try:
                client.start_loop()
                client.send_envelope("client.ready", 0, {"client": "HeadlessTest"})
                self.assertTrue(bridge.wait_for_client(timeout=3.0))

                # Check HTTP /health endpoint
                with urllib.request.urlopen(f"http://127.0.0.1:{bridge.port}/health") as resp:
                    health = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(health["status"], "ok")
                self.assertEqual(health["connected_clients"], 1)

                # Test document query over WebSocket
                client.send_envelope(
                    "scene.query_document", 0, {"doc_type": "contract", "keyword": "Step-In"}
                )

                engine = SimulationEngine(
                    scenario=scenario,
                    exit_plan=exit_plan,
                    contract=contract,
                    human_roles=["Exit Manager"],
                    llm_provider=MockLLMProvider(),
                    config=SimulatorConfig(runs_dir=Path(tmpdir)),
                    run_id="unity-test",
                    event_observer=bridge.emit_event,
                )
                state = engine.run_all_ticks(
                    human_callback=bridge.make_human_input_callback(timeout_seconds=5.0)
                )
                self.assertEqual(state.status, "COMPLETED")

                # Allow background client reader thread to receive final non-acked frame
                deadline = time.monotonic() + 2.0
                while time.monotonic() < deadline and not any(
                    e.type == "simulation.complete" for e in client.received
                ):
                    time.sleep(0.02)

                # Verify Unity human turn was recorded in simulation interactions
                human_msgs = [
                    m for m in engine.logger.interactions if m.sender == "Exit Manager"
                ]
                self.assertEqual(len(human_msgs), 1)
                self.assertIn("[Unity Avatar]", human_msgs[0].content)

                # Verify protocol event sequence received by Unity client
                event_types = [e.type for e in client.received]
                self.assertIn("scene.load", event_types)
                self.assertIn("tick.start", event_types)
                self.assertIn("scripted_action.trigger", event_types)
                self.assertIn("human.prompt_turn", event_types)
                self.assertIn("avatar.speak", event_types)
                self.assertIn("document.excerpt", event_types)
                self.assertIn("simulation.complete", event_types)

                # Verify expressive emotion & gesture metadata reached Unity
                agent_speaks = [
                    e for e in client.received
                    if e.type == "avatar.speak" and e.payload.get("controller") == "agent"
                ]
                self.assertGreater(len(agent_speaks), 0)
                self.assertTrue(any(e.payload.get("emotion") != "neutral" for e in agent_speaks))
                self.assertTrue(any(e.payload.get("gesture") != "none" for e in agent_speaks))

                # Check HTTP /state endpoint after completion
                with urllib.request.urlopen(f"http://127.0.0.1:{bridge.port}/state") as resp:
                    http_state = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(http_state["status"], "COMPLETED")
            finally:
                client.close()
                bridge.stop()


if __name__ == "__main__":
    unittest.main()
