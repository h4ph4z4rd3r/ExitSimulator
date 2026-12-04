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


# Unity setup outline

This is closer to a serious gaming / simulation platform for operational resilience exercises than a traditional VR training app. 
The document (exit plan) is the thing being tested, while the immersive environment is there to create pressure, context, communication overload, and realistic decision-making.

Recomended configuration: Mixed Reality first, VR second

For a DORA exit exercise, participants need to:

* Read documents
* Consult playbooks
* Open procedures
* Interact with AI agents
* Join meetings
* Take notes
* Discuss with real colleagues
All of those are difficult in full VR.

The strength of the Meta Quest 3 / 3S is actually its passthrough MR capability.

I'd build around:

MR workspace + situational immersion

## Examples:

### Management update

Participant sees:

Physical desk
Physical keyboard
Physical laptop

And in MR:

* Virtual Teams-like screen appears
* AI-generated executives appear as avatars/video
* Crisis timeline shown
* Notifications emerge

### Supplier call

MR office environment.

Virtual supplier representative enters.

Participant talks naturally.

Agentic backend controls:

* Supplier willingness
* Escalation level
* Information disclosed

### Crisis war room

Virtual table appears in the room.

Participants around table:

Human participants
AI-controlled stakeholders

Documents float as panels.

### Executive briefing

Instead of forcing avatars, place participant in:

* virtual board room
* audit committee room
* regulator meeting room
with AI personas asking questions.

This is where immersion adds value.

## Unity Template Recommendation

For Meta Quest 3 today:

Best starting point = Unity XR Interaction Toolkit

Combined with:
* OpenXR
* Meta XR All-in-One SDK

Do not start with old Oculus Integration projects.

Use:
* Unity 6 LTS
* OpenXR
* XR Interaction Toolkit
* Meta XR SDK

This is currently Meta's recommended direction.

## Project structure:

Scenario Server
    |
    | API
    v

Unity Client
    |
    +-- Briefing Module
    +-- Meeting Module
    +-- Video Call Module
    +-- Office Module
    +-- Notification Module
    +-- AI Character Module
    +-- Document Viewer
    +-- Timeline Engine


Everything scene-driven.
Not game-level driven.

## Environment Kit
Don't create a giant corporate office.

Just create reusable sets:

### Set 1 Home office

Use for:
* Teams meetings
* Crisis notifications
* Supplier calls

### Set 2 Corporate meeting room

Use for:
* Management updates
* Steering committee

### Set 3 War room

Use for:
* Incident response
* Exit execution

### Set 4 Supplier side

Use for:
* Contract discussions
* Escalation meetings

That's enough for 90% of exercises.

## Interaction model

I would not make AI NPCs continuously roaming.

Instead:

Event
    ->
Meeting
    ->
Dialogue
    ->
Decision Point
    ->
Scenario State Update


Example:

08:00  Supplier announces insolvency.

08:30  Emergency management call.

09:15  Regulator requests status update.

10:00  Supplier refuses data export.

11:00  Exit plan reviewed.

The agentic server drives these events.

Unity is mostly:
* presentation
* immersion
* communication
The intelligence remains on the server.

### Video Call Module

This is probably your highest ROI feature.
I'd create a fake Teams interface containing:
* AI participants
* real participants
* call chat
* documents
* screen sharing
Most real crises happen in Teams. Not around conference tables.
A realistic Teams-style interface would feel immediately familiar to participants.

## Best Meta Sample Projects

Look at: Meta XR All-in-One SDK Samples

Includes:
* MR setup
* avatars
* spatial UI
* shared spaces

Unity XR Interaction Toolkit Examples

Provides:
* grabbing
* UI interaction
* spatial menus
* controller support

Meta Building Blocks: These are fantastic.

Add prefabs for:
* passthrough
* anchors
* interaction
* avatars
* hand tracking
without coding everything from scratch.

## Architecture

Backend
---------------------------------
Scenario Engine
Agent Framework
LLM Orchestrator
Timeline Manager
Role Memory
Document Retrieval (RAG)
Assessment Engine

Unity Frontend
---------------------------------
MR Workspace
Teams Simulator
Meeting Rooms
NPC Personas
Document Viewer
Assessment UI

Meta Quest 3
---------------------------------
Passthrough MR
Hand Tracking
Voice Input
Voice Output


And I'd make the "Teams Simulator" the central experience, with immersive rooms appearing only at key moments. That aligns much more closely with how DORA exit and operational resilience exercises are actually run in practice, and it avoids the common trap of building an expensive VR world that participants spend little time meaningfully interacting with.

For a DORA critical-service-provider exit simulation, I think Quest 3 + Mixed Reality + Unity XR Toolkit + Meta XR SDK + a Teams-centric workflow is the strongest and most future-proof foundation.
