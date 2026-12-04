# Unity Integration Scripts (`ExitSimBridge`)

Copy the `unity/ExitSimBridge/` folder into your Unity project's `Assets/Scripts/` directory.

## Requirements
- **Unity 2022.3 LTS** or **Unity 6** (.NET Standard 2.1)
- **Newtonsoft Json** package (`com.unity.nuget.newtonsoft-json` via Unity Package Manager — included by default in modern Unity templates)

## Scene Setup
1. Create an empty GameObject `ExitSimBridge` and attach both `ExitSimBridgeClient` and `SceneDirector`.
2. Link `SceneDirector` into `ExitSimBridgeClient.sceneDirector`, and link `ExitSimBridgeClient` into `SceneDirector.bridgeClient`.
3. Add an `AvatarRoleController` component to each role character prefab in your War Room scene, set `Role Name` to match your scenario (`Contract Owner`, `Process Owner`, `Exit Manager`, `CIO`, `Security Lead`, `Legal Counsel`, `BCM Manager`), and register them in `SceneDirector.avatarControllers`.
4. Bind `Scripted Action` IDs (e.g., `highlight_security_dashboard`, `alarm_cif_degraded`, `regulator_call_incoming`) in `SceneDirector.scriptedActions` to lighting, audio, or screen `UnityEvent`s.
5. Wire your in-scene human player input box/microphone to call `ExitSimBridgeClient.SendHumanTurnAsync(roleName, text)`.

## Running Python + Unity Together
Start Python with `--unity-bridge` (and optionally `--unity-exec` to auto-launch your built Unity Player):

```bash
PYTHONPATH=src python3 -m exit_simulator.cli simulate \
  --scenario scenarios/payment_platform_failure.yaml \
  --exit-plan "docs_examples/fictive exit plan 2.txt" \
  --contract "docs_examples/fictive contract.txt" \
  --provider openai \
  --unity-bridge \
  --unity-scene WarRoom \
  --interactive
```

The Unity client connects to `ws://127.0.0.1:8765/ws` (or receives `--bridge-url` and `--scene` via startup CLI arguments if launched with `--unity-exec`).
