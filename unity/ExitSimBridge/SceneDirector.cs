using System;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using UnityEngine;
using UnityEngine.Events;
using UnityEngine.SceneManagement;

namespace ExitSimulator.UnityBridge
{
    [Serializable]
    public struct ScriptedActionBinding
    {
        public string actionId;
        public UnityEvent onTriggered;
    }

    /// <summary>
    /// Directs Unity scene loading, scripted room events, CIF status HUDs, and routes
    /// expressive dialogue turns to registered AvatarRoleController instances.
    /// </summary>
    public class SceneDirector : MonoBehaviour
    {
        [Header("Bridge & Avatars")]
        [SerializeField] private ExitSimBridgeClient bridgeClient;
        [SerializeField] private List<AvatarRoleController> avatarControllers = new List<AvatarRoleController>();

        [Header("Scripted Scene Actions")]
        [SerializeField] private List<ScriptedActionBinding> scriptedActions = new List<ScriptedActionBinding>();

        [Header("HUD / Event Hooks")]
        public UnityEvent<string> onPublicBriefingUpdated;
        public UnityEvent<string> onCifStatusChanged;
        public UnityEvent<string, string> onHumanTurnRequested; // (roleName, publicInfo)
        public UnityEvent<string> onSimulationCompleted;

        private readonly Dictionary<string, AvatarRoleController> _avatarsByRole =
            new Dictionary<string, AvatarRoleController>(StringComparer.OrdinalIgnoreCase);

        private void Awake()
        {
            foreach (var avatar in avatarControllers)
            {
                if (avatar != null && !string.IsNullOrWhiteSpace(avatar.RoleName))
                {
                    _avatarsByRole[avatar.RoleName] = avatar;
                }
            }
        }

        public void HandleSceneLoad(SceneLoadPayload payload)
        {
            if (payload == null) return;

            string activeScene = SceneManager.GetActiveScene().name;
            if (!string.IsNullOrWhiteSpace(payload.scene_name) &&
                !string.Equals(activeScene, payload.scene_name, StringComparison.OrdinalIgnoreCase))
            {
                SceneManager.LoadScene(payload.scene_name);
            }

            onCifStatusChanged?.Invoke(payload.cif_status);

            foreach (var slot in payload.roles)
            {
                if (_avatarsByRole.TryGetValue(slot.role_name, out var avatar))
                {
                    avatar.ConfigureRole(slot.controller, slot.character_profile);
                }
            }
        }

        public void HandleTickStart(int tick, TickStartPayload payload)
        {
            if (payload == null) return;
            onCifStatusChanged?.Invoke(payload.cif_status);
            onPublicBriefingUpdated?.Invoke($"[Tick {tick}: {payload.label}]\n{payload.public_info}");
        }

        public void HandleScriptedAction(ScriptedActionPayload payload)
        {
            if (payload == null) return;
            foreach (var binding in scriptedActions)
            {
                if (string.Equals(binding.actionId, payload.action_id, StringComparison.OrdinalIgnoreCase))
                {
                    binding.onTriggered?.Invoke();
                    return;
                }
            }
            Debug.Log($"[SceneDirector] Scripted action '{payload.action_id}' triggered (no local binding).");
        }

        public void HandleAvatarSpeak(int tick, AvatarSpeakPayload payload)
        {
            if (payload == null) return;

            if (_avatarsByRole.TryGetValue(payload.role_name, out var avatar))
            {
                avatar.PresentTurn(payload, onFinished: () =>
                {
                    if (payload.wait_for_ack && bridgeClient != null)
                    {
                        _ = bridgeClient.SendPresentationDoneAsync(payload.message_id, tick);
                    }
                });
            }
            else
            {
                Debug.Log($"[SceneDirector] {payload.role_name} ({payload.emotion}/{payload.gesture}): {payload.text}");
                if (payload.wait_for_ack && bridgeClient != null)
                {
                    _ = bridgeClient.SendPresentationDoneAsync(payload.message_id, tick);
                }
            }
        }

        public void HandleHumanPromptTurn(int tick, HumanPromptTurnPayload payload)
        {
            if (payload == null) return;
            onHumanTurnRequested?.Invoke(payload.role_name, payload.public_info);
        }

        public void HandleDocumentExcerpt(JObject payload)
        {
            Debug.Log($"[SceneDirector] Document excerpt received: {payload}");
        }

        public void HandleSimulationComplete(JObject payload)
        {
            string summary = payload?.ToString() ?? "Simulation complete";
            onSimulationCompleted?.Invoke(summary);
        }
    }
}
