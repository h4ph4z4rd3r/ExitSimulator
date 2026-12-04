using System;
using System.Collections.Concurrent;
using System.Net.WebSockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;

namespace ExitSimulator.UnityBridge
{
    /// <summary>
    /// Connects Unity to the Python ExitSimulator WebSocket bridge, dispatches incoming
    /// simulation commands onto the Unity main thread, and streams user avatar inputs back.
    /// </summary>
    public class ExitSimBridgeClient : MonoBehaviour
    {
        [Header("Connection Settings")]
        [SerializeField] private string defaultBridgeUrl = "ws://127.0.0.1:8765/ws";
        [SerializeField] private bool connectOnStart = true;

        [Header("Scene References")]
        [SerializeField] private SceneDirector sceneDirector;

        private ClientWebSocket _ws;
        private CancellationTokenSource _cts;
        private readonly ConcurrentQueue<BridgeEnvelope> _mainThreadQueue = new ConcurrentQueue<BridgeEnvelope>();

        public string ActiveBridgeUrl { get; private set; }
        public bool IsConnected => _ws != null && _ws.State == WebSocketState.Open;

        private void Awake()
        {
            ActiveBridgeUrl = ResolveStartupArg("--bridge-url", defaultBridgeUrl);
        }

        private async void Start()
        {
            if (connectOnStart)
            {
                await ConnectAsync(ActiveBridgeUrl);
            }
        }

        private void Update()
        {
            while (_mainThreadQueue.TryDequeue(out var envelope))
            {
                DispatchEnvelope(envelope);
            }
        }

        private async void OnDestroy()
        {
            await DisconnectAsync();
        }

        public async Task ConnectAsync(string url)
        {
            ActiveBridgeUrl = url;
            _cts = new CancellationTokenSource();
            _ws = new ClientWebSocket();

            try
            {
                await _ws.ConnectAsync(new Uri(url), _cts.Token);
                Debug.Log($"[ExitSimBridge] Connected to {url}");
                await SendEnvelopeAsync("client.ready", 0, new JObject
                {
                    ["client"] = "Unity",
                    ["startup_scene"] = ResolveStartupArg("--scene", "WarRoom")
                });
                _ = Task.Run(() => ReceiveLoopAsync(_cts.Token));
            }
            catch (Exception ex)
            {
                Debug.LogError($"[ExitSimBridge] Connection failed: {ex.Message}");
            }
        }

        public async Task DisconnectAsync()
        {
            if (_cts != null)
            {
                _cts.Cancel();
            }
            if (_ws != null && _ws.State == WebSocketState.Open)
            {
                try
                {
                    await _ws.CloseAsync(WebSocketCloseStatus.NormalClosure, "Client closing", CancellationToken.None);
                }
                catch { /* ignore close errors on shutdown */ }
            }
            _ws?.Dispose();
            _ws = null;
        }

        public async Task SendHumanTurnAsync(string roleName, string text, string[] addressedTo = null)
        {
            var payload = new JObject
            {
                ["role_name"] = roleName,
                ["text"] = text,
                ["addressed_to"] = addressedTo != null ? JArray.FromObject(addressedTo) : new JArray("ALL")
            };
            await SendEnvelopeAsync("human.turn_submitted", 0, payload);
        }

        public async Task SendPresentationDoneAsync(string messageId, int tick)
        {
            var payload = new JObject
            {
                ["message_id"] = messageId
            };
            await SendEnvelopeAsync("avatar.presentation_done", tick, payload);
        }

        public async Task QueryDocumentAsync(string docType, string keyword, int tick = 0)
        {
            var payload = new JObject
            {
                ["doc_type"] = docType,
                ["keyword"] = keyword
            };
            await SendEnvelopeAsync("scene.query_document", tick, payload);
        }

        private async Task SendEnvelopeAsync(string type, int tick, JObject payload)
        {
            if (!IsConnected) return;
            var envelope = new BridgeEnvelope
            {
                message_id = $"unity-{Guid.NewGuid():N}".Substring(0, 14),
                type = type,
                tick = tick,
                payload = payload
            };
            string json = JsonConvert.SerializeObject(envelope);
            byte[] bytes = Encoding.UTF8.GetBytes(json);
            await _ws.SendAsync(new ArraySegment<byte>(bytes), WebSocketMessageType.Text, true, _cts.Token);
        }

        private async Task ReceiveLoopAsync(CancellationToken token)
        {
            var buffer = new byte[16384];
            var sb = new StringBuilder();

            while (!token.IsCancellationRequested && _ws != null && _ws.State == WebSocketState.Open)
            {
                WebSocketReceiveResult result;
                try
                {
                    result = await _ws.ReceiveAsync(new ArraySegment<byte>(buffer), token);
                }
                catch
                {
                    break;
                }

                if (result.MessageType == WebSocketMessageType.Close)
                {
                    break;
                }

                sb.Append(Encoding.UTF8.GetString(buffer, 0, result.Count));
                if (result.EndOfMessage)
                {
                    string rawJson = sb.ToString();
                    sb.Clear();
                    try
                    {
                        var env = JsonConvert.DeserializeObject<BridgeEnvelope>(rawJson);
                        if (env != null)
                        {
                            _mainThreadQueue.Enqueue(env);
                        }
                    }
                    catch (Exception ex)
                    {
                        Debug.LogWarning($"[ExitSimBridge] Failed to parse envelope: {ex.Message}");
                    }
                }
            }
        }

        private void DispatchEnvelope(BridgeEnvelope env)
        {
            if (sceneDirector == null)
            {
                Debug.LogWarning($"[ExitSimBridge] Received '{env.type}' but SceneDirector is not assigned.");
                return;
            }

            switch (env.type)
            {
                case "scene.load":
                    sceneDirector.HandleSceneLoad(env.payload.ToObject<SceneLoadPayload>());
                    break;
                case "tick.start":
                    sceneDirector.HandleTickStart(env.tick, env.payload.ToObject<TickStartPayload>());
                    break;
                case "scripted_action.trigger":
                    sceneDirector.HandleScriptedAction(env.payload.ToObject<ScriptedActionPayload>());
                    break;
                case "avatar.speak":
                    sceneDirector.HandleAvatarSpeak(env.tick, env.payload.ToObject<AvatarSpeakPayload>());
                    break;
                case "human.prompt_turn":
                    sceneDirector.HandleHumanPromptTurn(env.tick, env.payload.ToObject<HumanPromptTurnPayload>());
                    break;
                case "document.excerpt":
                    sceneDirector.HandleDocumentExcerpt(env.payload);
                    break;
                case "simulation.complete":
                    sceneDirector.HandleSimulationComplete(env.payload);
                    break;
                default:
                    Debug.Log($"[ExitSimBridge] Unhandled event type: {env.type}");
                    break;
            }
        }

        private static string ResolveStartupArg(string flag, string fallback)
        {
            string[] args = Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (string.Equals(args[i], flag, StringComparison.OrdinalIgnoreCase))
                {
                    return args[i + 1];
                }
            }
            return fallback;
        }
    }
}
