import asyncio
import os
import re
import edge_tts
import pandas as pd
import streamlit as st
from google import genai
from google.genai import types
from supabase import create_client, Client

async def generate_voice(text, voice):
    clean = re.sub(r"[*#`>_~]", "", text).strip()
    if len(clean) > 600:
        clean = clean[:600] + "... Check screen for details."
    comm = edge_tts.Communicate(clean, voice, rate="+20%")
    data = b""
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            data += chunk["data"]
    return data

def format_ist(records, col):
    df = pd.DataFrame(records)
    df[col] = pd.to_datetime(df[col]).dt.tz_convert("Asia/Kolkata").dt.strftime("%d-%b %I:%M %p IST")
    return df

def handle_turn(client, supabase, user, personality, voice_reply, voice, prompt):
    text_in = (prompt.get("text", "") if isinstance(prompt, dict) else getattr(prompt, "text", "")) or ""
    audio_in = prompt.get("audio") if isinstance(prompt, dict) else getattr(prompt, "audio", None)
    files_in = (prompt.get("files", []) if isinstance(prompt, dict) else getattr(prompt, "files", [])) or []

    parts, labels = [], []
    for f in files_in:
        parts.append(types.Part.from_bytes(data=f.getvalue(), mime_type=f.type))
        labels.append(f"📎 *[Attached: {f.name}]*")
    if audio_in is not None:
        parts.append(types.Part.from_bytes(data=audio_in.getvalue(), mime_type="audio/wav"))
        labels.append("🎙️ *[Voice message]*")
        if not text_in:
            parts.append(types.Part.from_text(text="Listen to my voice message and reply naturally."))
    if text_in.strip():
        parts.append(types.Part.from_text(text=text_in))
        labels.append(text_in)
    if not parts:
        return

    display_text = "\n\n".join(labels)
    history = [
        types.Content(role=("user" if m["role"] == "user" else "model"), parts=[types.Part.from_text(text=str(m["content"]))])
        for m in st.session_state.messages if m.get("content")
    ]
    history.append(types.Content(role="user", parts=parts))

    st.session_state.messages.append({"role": "user", "content": display_text})
    try:
        supabase.table("chat_history").insert({"session_id": user, "role": "user", "content": display_text}).execute()
        supabase.table("user_logs").insert({"username": user, "action": "Sent a message"}).execute()
    except Exception:
        pass

    with st.chat_message("user", avatar="👤"):
        st.markdown(display_text)
        for f in files_in:
            if f.type.startswith("image/"):
                st.image(f, width=260)

    with st.chat_message("assistant", avatar="⚡"):
        box = st.empty()
        full_reply = ""
        sys_msg = personality + (" Keep your reply concise (2 to 3 short sentences) for spoken audio." if voice_reply else "")
        try:
            for chunk in client.models.generate_content_stream(
                model="gemini-3.5-flash-lite",
                contents=history,
                config=types.GenerateContentConfig(system_instruction=sys_msg),
            ):
                if chunk.text:
                    full_reply += chunk.text
                    box.markdown(full_reply + "▌")
            box.markdown(full_reply)
            if voice_reply and full_reply.strip():
                st.audio(asyncio.run(generate_voice(full_reply, voice)), format="audio/mp3", autoplay=True)
            st.session_state.messages.append({"role": "assistant", "content": full_reply})
            supabase.table("chat_history").insert({"session_id": user, "role": "assistant", "content": full_reply}).execute()
        except Exception as e:
            st.error(f"AI Error: {e}")

# 1. Setup & Connections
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

# 2. Clean Obsidian & Violet Styling
CSS = """<style>
#MainMenu, footer {visibility: hidden;}
.stApp {background: radial-gradient(ellipse at top, #1E1B4B 0%, #090D16 65%, #05070D 100%);}
[data-testid="stSidebar"] {background: #0B0F19; border-right: 1px solid rgba(139, 92, 246, 0.25);}
.login-box {background: rgba(17, 24, 39, 0.85); border: 1px solid rgba(139, 92, 246, 0.4); border-radius: 22px; padding: 2rem; text-align: center; margin: 2rem 0 1.2rem 0;}
.grad-text {background: linear-gradient(90deg, #A78BFA, #38BDF8); -webkit-background-clip: text; -webkit-text-fill-color: transparent; font-weight: 700; margin: 0;}
.top-nav {display: flex; justify-content: space-between; align-items: center; background: rgba(17, 24, 39, 0.8); border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 16px; padding: 0.85rem 1.2rem; margin-bottom: 1.4rem;}
.pill {background: rgba(139, 92, 246, 0.22); border: 1px solid rgba(139, 92, 246, 0.45); color: #C4B5FD; padding: 0.25rem 0.75rem; border-radius: 999px; font-size: 0.78rem; font-weight: 600;}
[data-testid="stChatMessage"] {background: rgba(17, 24, 39, 0.78); border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 18px; padding: 1rem 1.2rem; margin-bottom: 0.85rem;}
.sb-card {background: rgba(139, 92, 246, 0.14); border: 1px solid rgba(139, 92, 246, 0.35); border-radius: 14px; padding: 0.85rem 1rem; margin-bottom: 0.8rem;}
.stButton > button {width: 100%; border-radius: 12px; background: linear-gradient(90deg, #7C3AED, #2563EB); color: white; border: none; font-weight: 600;}
</style>"""
st.markdown(CSS, unsafe_allow_html=True)

# 3. Login Screen
if not st.session_state.authenticated:
    st.markdown('<div class="login-box"><div style="font-size:2.5rem;margin-bottom:0.3rem">⚡</div><h1 class="grad-text" style="font-size:2rem">Jarvis AI</h1><p style="color:#94A3B8;font-size:0.9rem;margin-top:0.3rem">Private Multimodal & Voice Workspace</p></div>', unsafe_allow_html=True)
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

# 4. Sidebar Controls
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

if user == "chaitanya":
    st.sidebar.divider()
    with st.sidebar.expander("📊 Admin: Login Logs (IST)"):
        logs = supabase.table("user_logs").select("username, action, logged_at").order("id", desc=True).limit(20).execute()
        st.dataframe(format_ist(logs.data, "logged_at") if logs.data else [], use_container_width=True)
    with st.sidebar.expander("💬 Admin: All User Chats (IST)"):
        chats = supabase.table("chat_history").select("session_id, role, content, created_at").order("id", desc=True).limit(30).execute()

