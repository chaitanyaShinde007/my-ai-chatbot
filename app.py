import os
import streamlit as st
from google import genai
from supabase import create_client, Client
from helpers import CSS, format_ist, handle_turn

st.set_page_config(page_title="Jarvis AI", page_icon="⚡", layout="centered")
st.session_state.setdefault("authenticated", False)
st.session_state.setdefault("current_user", "")
st.session_state.setdefault("messages", [])

api_key = str(st.secrets.get("GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY", ""))).strip()
supa_url = str(st.secrets.get("SUPABASE_URL", os.environ.get("SUPABASE_URL", ""))).strip().replace("/rest/v1", "").rstrip("/")
supa_key = str(st.secrets.get("SUPABASE_KEY", os.environ.get("SUPABASE_KEY", ""))).strip()
app_pwd = str(st.secrets.get("APP_PASSWORD", os.environ.get("APP_PASSWORD", "1234"))).strip()

client = genai.Client(api_key=api_key)
supabase: Client = create_client(supa_url, supa_key)
st.markdown(CSS, unsafe_allow_html=True)

# Login Screen
if not st.session_state.authenticated:
    st.markdown('<div class="login-box"><div style="font-size:2.5rem">⚡</div><h1 class="grad-text" style="font-size:2rem">Jarvis AI</h1><p style="color:#94A3B8">Private Multimodal & Voice Workspace</p></div>', unsafe_allow_html=True)
    u_in = st.text_input("Username", placeholder="Enter your username (e.g., chaitanya)")
    p_in = st.text_input("Password", type="password", placeholder="Enter workspace access key")
    if st.button("Launch Workspace →"):
        user_clean = u_in.strip().lower()
        if not user_clean:
            st.error("⚠️ Please enter a username.")
        elif p_in != app_pwd:
            try:
                supabase.table("user_logs").insert({"username": user_clean, "action": "Failed login"}).execute()
            except Exception:
                pass
            st.error("❌ Invalid access key.")
        else:
            st.session_state.authenticated = True
            st.session_state.current_user = user_clean
            res = supabase.table("chat_history").select("role, content").eq("session_id", user_clean).order("id", desc=False).execute()
            st.session_state.messages = res.data if res.data else []
            try:
                supabase.table("user_logs").insert({"username": user_clean, "action": "Logged in"}).execute()
            except Exception:
                pass
            st.rerun()
    st.stop()

# Sidebar Controls
user = st.session_state.current_user
PRESETS = {
    "⚡ Jarvis (Smart & Concise)": "You are Jarvis, a friendly, witty, and concise AI assistant.",
    "📊 Data Analyst Mentor": "You are a senior Data Analyst expert in SQL, Power BI, Excel, and Python.",
    "💻 Python & Coding Helper": "You are an expert Python developer. Provide clean code examples.",
    "🗣️ Casual Friend": "You are a warm, casual, and supportive friend.",
}
VOICES = {
    "🇬🇧 Ryan (British Male)": "en-GB-RyanNeural",
    "🇬🇧 Sonia (British Female)": "en-GB-SoniaNeural",
    "🇮🇳 Neerja (Indian Female)": "en-IN-NeerjaNeural",
    "🇮🇳 Prabhat (Indian Male)": "en-IN-PrabhatNeural",
    "🇺🇸 Jenny (US Female)": "en-US-JennyNeural",
    "🇮🇳 Swara (Hindi Female)": "hi-IN-SwaraNeural",
}

st.sidebar.markdown(f'<div class="sb-card"><div style="font-size:0.7rem;color:#94A3B8">ACTIVE MEMBER</div><div style="font-size:1.1rem;font-weight:700;color:#F8FAFC">👤 {user.capitalize()} <span style="font-size:0.75rem;color:#34D399">● Online</span></div></div>', unsafe_allow_html=True)
if st.sidebar.button("🚪 Sign Out"):
    st.session_state.authenticated = False
    st.session_state.current_user = ""
    st.session_state.messages = []
    st.rerun()

st.sidebar.divider()
preset = st.sidebar.selectbox("🧠 Assistant Mode:", list(PRESETS.keys()))
personality = st.sidebar.text_area("System Instructions:", value=PRESETS[preset], height=75)
voice_reply = st.sidebar.checkbox("🔊 Speak AI Replies Aloud", value=False)
voice = VOICES.get(st.sidebar.selectbox("🗣️ Bot Voice:", list(VOICES.keys())), "en-GB-RyanNeural")

st.sidebar.divider()
if st.sidebar.button("🗑️ Clear Chat History"):
    supabase.table("chat_history").delete().eq("session_id", user).execute()
    st.session_state.messages = []
    st.rerun()

# Main Chat Area
st.markdown(f'<div class="top-nav"><div><h3 class="grad-text" style="font-size:1.3rem">⚡ Jarvis AI</h3><span style="color:#94A3B8;font-size:0.8rem">Cloud Memory • Gemini 3.5</span></div><span class="pill">👤 {user} • {len(st.session_state.messages)} msgs</span></div>', unsafe_allow_html=True)

if not st.session_state.messages:
    st.info("✨ How can I help you today? Type below, tap 📎 to attach a PDF/image, or tap 🎙️ to speak.")

for m in st.session_state.messages:
    with st.chat_message(m["role"], avatar=("👤" if m["role"] == "user" else "⚡")):
        st.markdown(m["content"])

prompt = st.chat_input("Ask Jarvis anything, attach 📎, or tap 🎙️...", accept_audio=True, accept_file=True, file_type=["pdf", "txt", "png", "jpg", "jpeg"])
if prompt:
    handle_turn(client, supabase, user, personality, voice_reply, voice, prompt)

# Admin Telemetry
if user == "chaitanya":
    st.sidebar.divider()
    with st.sidebar.expander("📊 Admin: Login Logs (IST)"):
        logs = supabase.table("user_logs").select("username, action, logged_at").order("id", desc=True).limit(20).execute()
        st.dataframe(format_ist(logs.data, "logged_at") if logs.data else [], use_container_width=True)
    with st.sidebar.expander("💬 Admin: All User Chats (IST)"):
        chats = supabase.table("chat_history").select("session_id, role, content, created_at").order("id", desc=True).limit(30).execute()
        st.dataframe(format_ist(chats.data, "created_at") if chats.data else [], use_container_width=True)
