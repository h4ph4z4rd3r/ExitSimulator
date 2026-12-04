using System;
using System.Collections;
using UnityEngine;
using UnityEngine.Events;

namespace ExitSimulator.UnityBridge
{
    /// <summary>
    /// Attached to each role avatar prefab in Unity. Translates Python agent outputs
    /// (dialogue text, emotion, gesture, look-at) into Animator triggers and UI/TTS presentation.
    /// </summary>
    public class AvatarRoleController : MonoBehaviour
    {
        [Header("Role Identity")]
        [SerializeField] private string roleName = "Exit Manager";
        [SerializeField] private Animator animator;
        [SerializeField] private float defaultSpeakDurationSeconds = 2.5f;

        [Header("Presentation Events (Bind to World-Space UI / TTS)")]
        public UnityEvent<string> onDialogueTextUpdated;
        public UnityEvent<string> onEmotionChanged;
        public UnityEvent onSpeakingStarted;
        public UnityEvent onSpeakingFinished;

        public string RoleName => roleName;
        public string ControllerType { get; private set; } = "agent";
        public string CharacterProfile { get; private set; } = "";

        public void ConfigureRole(string controllerType, string characterProfile)
        {
            ControllerType = controllerType;
            CharacterProfile = characterProfile;
        }

        public void PresentTurn(AvatarSpeakPayload payload, Action onFinished)
        {
            StopAllCoroutines();
            StartCoroutine(PresentRoutine(payload, onFinished));
        }

        private IEnumerator PresentRoutine(AvatarSpeakPayload payload, Action onFinished)
        {
            onSpeakingStarted?.Invoke();
            onEmotionChanged?.Invoke(payload.emotion);
            onDialogueTextUpdated?.Invoke(payload.text);

            if (animator != null)
            {
                animator.SetInteger("EmotionCode", MapEmotionCode(payload.emotion));
                if (!string.IsNullOrWhiteSpace(payload.gesture) && payload.gesture != "none")
                {
                    animator.SetTrigger(payload.gesture);
                }
            }

            // Estimate speech duration from word count (replace with AudioSource/TTS clip length if using voice)
            int wordCount = string.IsNullOrWhiteSpace(payload.text)
                ? 1
                : payload.text.Split(' ', StringSplitOptions.RemoveEmptyEntries).Length;
            float duration = Mathf.Clamp(wordCount * 0.22f, defaultSpeakDurationSeconds, 8.0f);
            yield return new WaitForSeconds(duration);

            onSpeakingFinished?.Invoke();
            onFinished?.Invoke();
        }

        private static int MapEmotionCode(string emotion)
        {
            return (emotion ?? "neutral").ToLowerInvariant() switch
            {
                "calm" => 1,
                "concerned" => 2,
                "urgent" => 3,
                "assertive" => 4,
                "skeptical" => 5,
                "reassuring" => 6,
                _ => 0,
            };
        }
    }
}
