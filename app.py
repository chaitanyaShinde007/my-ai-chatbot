import asyncio
import os
import re
import edge_tts
import pandas as pd
import streamlit as st
from google import genai
from google.genai import types
from supabase import create_client, Client

# --- Top-Level Helper Functions ---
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

    with st.chat_message("user", avatar="🧑‍💻"):
        st.markdown(display_text)
        for f in files_in:
            if f.type.startswith("image/"):
                st.image(f, width=250)

    with st.chat_message("assistant", avatar="✨"):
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
st.set_page_config(page_title="Jarvis AI", page_icon="✨", layout="centered")
st.session_state.setdefault("authenticated", False)
st.session_state.setdefault("current_user", "")
st.session_state.setdefault("messages", [])

api_key = str(st.secrets.get("GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY", ""))).strip()
supa_url = str(st.secrets.get("SUPABASE_URL", os.environ.get("SUPABASE_URL", ""))).strip().replace("/rest/v1", "").rstrip("/")
supa_key = str(st.secrets.get("SUPABASE_KEY", os.environ.get("SUPABASE_KEY", ""))).strip()
app_pwd = str(st.secrets.get("APP_PASSWORD", os.environ.get("APP_PASSWORD", "1234"))).strip()

client = genai.Client(api_key=api_key)
supabase: Client = create_client(supa_url, supa_key)

# 2. Styling
st.markdown("""<style>
#MainMenu, footer {visibility: hidden;}
.stApp {background: radial-gradient(circle at top, #1E293B 0%, #0F172A 100%);}
.card {background: rgba(30,41,59,0.75); border: 1px solid rgba(255,255,255,0.1); border-radius: 20px; padding: 2rem; text-align: center; margin: 2rem 0 1rem 0;}
.card h1, .hdr h2 {background: linear-gradient(90deg, #38BDF8, #10A37F); -webkit-background-clip: text; -webkit-text-fill-color: transparent; margin: 0;}
.hdr {text-align: center; border-bottom: 1px solid rgba(255,255,255,0.1); padding-bottom: 1rem; margin-bottom: 1.5rem;}
[data-testid="stChatMessage"] {background: rgba(30,41,59,0.65); border-radius: 16px; padding: 1rem; margin-bottom: 0.8rem;}
.stButton > button {width: 100%; border-radius: 12px; background: linear-gradient(90deg, #10A37F, #059669); color: white; border: none;}
</style>""", unsafe_allow_html=True)

# 3. Multi-User Login Gate
if not st.session_state.authenticated:
    _, mid, _ = st.columns(3)
    with mid:
        st.markdown('<div class="card"><div style="font-size:2.5rem">✨</div><h1>Jarvis AI</h1><p style="color:#94A3B8">Private Multi-User Workspace</p></div>', unsafe_allow_html=True)
        u_in = st.text_input("Username", placeholder="e.g., chaitanya or joker")
        p_in = st.text_input("Password", type="password", placeholder="Workspace password...")
        if st.button("Unlock Private Chat →"):
            user_clean = u_in.strip().lower()
            if not user_clean:
                st.error("Enter a username.")
            elif p_in != app_pwd:
                try:
                    supabase.table("user_logs").insert({"username": user_clean, "action": "Failed login"}).execute()
                except Exception:
                    pass
                st.error("Incorrect password.")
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

# 4. Sidebar & Admin Panels (With IST Timezone Conversion)
user = st.session_state.current_user
VOICES = {
    "Ryan (British Male - Jarvis)": "en-GB-RyanNeural",
    "Sonia (British Female)": "en-GB-SoniaNeural",
    "Neerja (Indian Female)": "en-IN-NeerjaNeural",
    "Prabhat (Indian Male)": "en-IN-PrabhatNeural",
    "Jenny (US Female)": "en-US-JennyNeural",
    "Swara (Hindi Female)": "hi-IN-SwaraNeural",
}

with st.sidebar:
    st.markdown(f"### 👤 User: `{user}`")
    if st.button("🚪 Logout"):
        st.session_state.authenticated = False
        st.session_state.current_user = ""
        st.session_state.messages = []
        st.rerun()
    st.divider()
    personality = st.text_area("System Instructions:", value="You are Jarvis, a friendly, witty, and concise AI assistant.", height=80)
    voice_reply = st.checkbox("🔊 Speak AI Replies", value=False)
    voice = VOICES.get(st.selectbox("🗣️ Bot Voice:", list(VOICES.keys())), "en-GB-RyanNeural")
    if st.button("🗑️ Clear My Chat"):
        supabase.table("chat_history").delete().eq("session_id", user).execute()
        st.session_state.messages = []
        st.rerun()
    if user == "chaitanya":
        st.divider()
        with st.expander("📊 Admin: Login Logs (IST)"):
            logs = supabase.table("user_logs").select("username, action, logged_at").order("id", desc=True).limit(20).execute()
            st.dataframe(format_ist(logs.data, "logged_at") if logs.data else [], use_container_width=True)
        with st.expander("💬 Admin: All User Chats (IST)"):
            chats = supabase.table("chat_history").select("session_id, role, content, created_at").order("id", desc=True).limit(30).execute()
            st.dataframe(format_ist(chats.data, "created_at") if chats.data else [], use_container_width=True)

# 5. Main Chat Area
st.markdown(f'<div class="hdr"><h2>✨ Jarvis AI Assistant</h2><span style="color:#94A3B8">Private Workspace • User: <b>{user}</b></span></div>', unsafe_allow_html=True)

for m in st.session_state.messages:
    with st.chat_message(m["role"], avatar=("🧑‍💻" if m["role"] == "user" else "✨")):
        st.markdown(m["content"])

prompt = st.chat_input(
    "Message Jarvis or use 📎 / 🎙️...",
    accept_audio=True,
    accept_file=True,
    file_type=["pdf", "txt", "png", "jpg", "jpeg"],
)

if prompt:
    handle_turn(client, supabase, user, personality, voice_reply, voice, prompt)
