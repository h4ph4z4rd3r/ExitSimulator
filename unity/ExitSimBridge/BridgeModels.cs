using System;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;

namespace ExitSimulator.UnityBridge
{
    [Serializable]
    public class BridgeEnvelope
    {
        public string protocol_version = "1.0";
        public string message_id = "";
        public string type = "";
        public string run_id = "";
        public int tick = 0;
        public JObject payload = new JObject();
    }

    [Serializable]
    public class SceneRoleSlot
    {
        public string role_name = "";
        public string category = "";
        public string controller = "";
        public string character_profile = "";
    }

    [Serializable]
    public class SceneLoadPayload
    {
        public string scene_name = "WarRoom";
        public string scenario_id = "";
        public string scenario_title = "";
        public string cif_status = "NORMAL";
        public List<SceneRoleSlot> roles = new List<SceneRoleSlot>();
    }

    [Serializable]
    public class TickStartPayload
    {
        public string label = "";
        public string sim_timestamp = "";
        public string public_info = "";
        public string cif_status = "NORMAL";
        public List<string> scripted_actions = new List<string>();
    }

    [Serializable]
    public class ScriptedActionPayload
    {
        public string action_id = "";
        public string source = "orchestrator";
        public JObject parameters = new JObject();
    }

    [Serializable]
    public class AvatarSpeakPayload
    {
        public string message_id = "";
        public string role_name = "";
        public string controller = "agent";
        public string text = "";
        public string emotion = "neutral";
        public string gesture = "explain";
        public List<string> look_at = new List<string>();
        public List<string> referenced_sections = new List<string>();
        public string scripted_action = null;
        public bool wait_for_ack = true;
    }

    [Serializable]
    public class HumanPromptTurnPayload
    {
        public string role_name = "";
        public string label = "";
        public string public_info = "";
    }
}
