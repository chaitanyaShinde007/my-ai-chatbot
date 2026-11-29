import asyncio
import os
import edge_tts
import streamlit as st
from google import genai
from google.genai import types
from supabase import create_client, Client

# --- Top-Level Helper Functions ---
import re

async def generate_voice(text, voice):
    # Strip markdown symbols (*, #, `) and limit spoken length for instant audio
    clean_text = re.sub(r"[*#`>_~]", "", text).strip()
    if len(clean_text) > 600:
        clean_text = clean_text[:600] + "... Check the screen for the full details."
    communicate = edge_tts.Communicate(clean_text, voice, rate="+20%")
    audio_bytes = b""
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_bytes += chunk["data"]
    return audio_bytes


def get_ai_reply(client, full_contents, personality, placeholder):
    full_response = ""
    stream = client.models.generate_content_stream(
        model="gemini-3.5-flash-lite",
        contents=full_contents,
        config=types.GenerateContentConfig(system_instruction=personality),
    )
    for chunk in stream:
        if chunk.text:
            full_response += chunk.text
            placeholder.markdown(full_response + "▌")
    placeholder.markdown(full_response)
    return full_response
    active_personality = personality
if voice_reply:
    active_personality += " Keep your reply concise (2 to 3 short sentences) so it sounds natural when spoken aloud."

    

# 1. Page Setup & Session Defaults
st.set_page_config(page_title="Jarvis AI", page_icon="✨", layout="centered")
st.session_state.setdefault("authenticated", False)
st.session_state.setdefault("current_user", "")
st.session_state.setdefault("messages", [])

# 2. Connect to Supabase & Gemini
api_key = str(st.secrets.get("GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY", ""))).strip()
raw_url = str(st.secrets.get("SUPABASE_URL", os.environ.get("SUPABASE_URL", ""))).strip()
supabase_key = str(st.secrets.get("SUPABASE_KEY", os.environ.get("SUPABASE_KEY", ""))).strip()
supabase_url = raw_url.replace("/rest/v1", "").rstrip("/")
app_password = str(st.secrets.get("APP_PASSWORD", os.environ.get("APP_PASSWORD", "1234"))).strip()

client = genai.Client(api_key=api_key)
supabase: Client = create_client(supabase_url, supabase_key)

def log_user_activity(username, action):
    try:
        supabase.table("user_logs").insert({"username": username, "action": action}).execute()
    except Exception:
        pass

def load_messages_from_db(session_id):
    try:
        res = supabase.table("chat_history").select("role, content").eq("session_id", session_id).order("id", desc=False).execute()
        return res.data if res.data else []
    except Exception as e:
        st.error(f"Database Connection Error: {e}")
        return []

def save_message_to_db(session_id, role, content):
    try:
        supabase.table("chat_history").insert({"session_id": session_id, "role": role, "content": content}).execute()
    except Exception as e:
        st.warning(f"Could not save message to DB: {e}")

def clear_db_history(session_id):
    try:
        supabase.table("chat_history").delete().eq("session_id", session_id).execute()
    except Exception as e:
        st.warning(f"Could not clear DB history: {e}")

# 3. Custom CSS Styling
st.markdown(
    """
    <style>
    #MainMenu, footer {visibility: hidden;}
    header {background: transparent !important;}
    .stApp {background: radial-gradient(circle at top, #1E293B 0%, #0F172A 100%);}
    .login-card {
        background: rgba(30, 41, 59, 0.75);
        backdrop-filter: blur(12px);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 20px;
        padding: 2.2rem 1.8rem;
        text-align: center;
        box-shadow: 0 20px 40px rgba(0, 0, 0, 0.4);
        margin-top: 2rem;
        margin-bottom: 1.2rem;
    }
    .login-card h1 {
        font-size: 2rem;
        margin-bottom: 0.4rem;
        background: linear-gradient(90deg, #38BDF8, #10A37F);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .login-card p {color: #94A3B8; font-size: 0.9rem; margin-bottom: 0;}
    [data-testid="stChatMessage"] {
        background-color: rgba(30, 41, 59, 0.65);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 16px;
        padding: 1rem 1.2rem;
        margin-bottom: 0.8rem;
    }
    .stButton > button {
        width: 100%;
        border-radius: 12px;
        font-weight: 600;
        padding: 0.6rem 1rem;
        border: none;
        background: linear-gradient(90deg, #10A37F, #059669);
        color: white;
    }
    .chat-header {
        text-align: center;
        padding: 0.5rem 0 1.2rem 0;
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
        margin-bottom: 1.5rem;
    }
    .chat-header h2 {
        margin: 0;
        font-size: 1.6rem;
        background: linear-gradient(90deg, #38BDF8, #10A37F);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .chat-header span {color: #94A3B8; font-size: 0.85rem;}
    </style>
    """,
    unsafe_allow_html=True,
)

# 4. Multi-User Login Gate (Username + Access Password)
if not st.session_state.authenticated:
    col1, col2, col3 = st.columns(3)
    with col2:
        st.markdown(
            """
            <div class="login-card">
                <div style="font-size: 3rem; margin-bottom: 0.5rem;">✨</div>
                <h1>Jarvis AI</h1>
                <p>Enter your name & access password for your private workspace</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        username_input = st.text_input("Your Name / Username", placeholder="e.g., chaitanya or rahul")
        pwd_input = st.text_input("Access Password", type="password", placeholder="Enter workspace password...")

        if st.button("Unlock Private Chat →"):
            clean_user = username_input.strip().lower()
            if not clean_user:
                st.error("⚠️ Please enter your name or username.")
            elif pwd_input != app_password:
                log_user_activity(clean_user, "Failed login attempt")
                st.error("❌ Incorrect access password.")
            else:
                st.session_state.authenticated = True
                st.session_state.current_user = clean_user
                st.session_state.messages = load_messages_from_db(clean_user)
                log_user_activity(clean_user, "Logged in")
                st.rerun()
    st.stop()

# 5. Sidebar Controls (Locked to Logged-In User + Admin Log Viewer)
current_user = st.session_state.current_user

VOICES = {
    "🇬🇧 Ryan (British Male - Jarvis)": "en-GB-RyanNeural",
    "🇬🇧 Sonia (British Female)": "en-GB-SoniaNeural",
    "🇮🇳 Neerja (Indian Female)": "en-IN-NeerjaNeural",
    "🇮🇳 Prabhat (Indian Male)": "en-IN-PrabhatNeural",
    "🇺🇸 Jenny (US Female)": "en-US-JennyNeural",
    "🇺🇸 Guy (US Male)": "en-US-GuyNeural",
    "🇮🇳 Swara (Hindi Female)": "hi-IN-SwaraNeural",
    "🇮🇳 Madhur (Hindi Male)": "hi-IN-MadhurNeural",
}

with st.sidebar:
    st.markdown(f"### 👤 Logged in as: `{current_user}`")
    if st.button("🚪 Logout"):
        log_user_activity(current_user, "Logged out")
        st.session_state.authenticated = False
        st.session_state.current_user = ""
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.markdown("### ⚙️ AI Behavior")
    personality = st.text_area("System Instructions:", value="You are Jarvis, a friendly, witty, and concise AI assistant.", height=90)
    voice_reply = st.toggle("🔊 Speak AI Replies", value=False)
    selected_voice = VOICES[st.selectbox("🗣️ Choose Bot Voice:", list(VOICES.keys()))]

    st.divider()
    if st.button("🗑️ Clear My Chat History"):
        clear_db_history(current_user)
        st.session_state.messages = []
        st.rerun()

    # Admin-Only Usage Log Viewer (Only visible when you log in as 'chaitanya')
    if current_user == "chaitanya":
        st.divider()
        with st.expander("📊 Admin: Who Used Jarvis?"):
            try:
                logs_res = supabase.table("user_logs").select("username, action, logged_at").order("id", desc=True).limit(20).execute()
                if logs_res.data:
                    st.dataframe(logs_res.data, use_container_width=True)
                else:
                    st.caption("No login logs yet.")
            except Exception as e:
                st.caption(f"Log error: {e}")

# 6. Top Branded Header & Chat History
st.markdown(
    f'<div class="chat-header"><h2>✨ Jarvis AI Assistant</h2><span>Private Workspace • User: <b>{current_user}</b></span></div>',
    unsafe_allow_html=True,
)

if not st.session_state.messages:
    st.info(f"👋 Welcome **{current_user}**! Your conversation here is completely private to your account.")

for message in st.session_state.messages:
    avatar_icon = "🧑‍💻" if message["role"] == "user" else "✨"
    with st.chat_message(message["role"], avatar=avatar_icon):
        st.markdown(message["content"])

# 7. Unified Chat Bar & Reply Handler
prompt = st.chat_input(
    "Message Jarvis or click the mic to speak...",
    accept_audio=True,
    accept_file=True,
    file_type=["pdf", "txt", "png", "jpg", "jpeg"],
)

if prompt:
    try:
        # Safely read text, audio, and files across all Streamlit versions
        user_text = prompt.get("text", "") if isinstance(prompt, dict) else getattr(prompt, "text", "")
        user_audio = prompt.get("audio") if isinstance(prompt, dict) else getattr(prompt, "audio", None)
        user_files = prompt.get("files", []) if isinstance(prompt, dict) else getattr(prompt, "files", [])

        user_text = user_text or ""
        user_files = user_files or []

        display_parts = []
        current_turn_parts = []

        for f in user_files:
            current_turn_parts.append(types.Part.from_bytes(data=f.getvalue(), mime_type=f.type))
            display_parts.append(f"📎 *[Attached: {f.name}]*")

        if user_audio is not None:
            current_turn_parts.append(types.Part.from_bytes(data=user_audio.getvalue(), mime_type="audio/wav"))
            display_parts.append("🎙️ *[Voice message]*")
            if not user_text:
                current_turn_parts.append(types.Part.from_text(text="Listen to my voice message and reply naturally."))

        if user_text.strip():
            current_turn_parts.append(types.Part.from_text(text=user_text))
            display_parts.append(user_text)

        if current_turn_parts:
            display_text = "\n\n".join(display_parts)
            full_contents = [
                types.Content(
                    role=("user" if m["role"] == "user" else "model"),
                    parts=[types.Part.from_text(text=str(m["content"]))],
                )
                for m in st.session_state.messages
                if m.get("content")
            ]
            full_contents.append(types.Content(role="user", parts=current_turn_parts))

            st.session_state.messages.append({"role": "user", "content": display_text})
            save_message_to_db(current_user, "user", display_text)
            log_user_activity(current_user, "Sent a message")

            with st.chat_message("user", avatar="🧑‍💻"):
                st.markdown(display_text)
                for f in user_files:
                    if f.type.startswith("image/"):
                        st.image(f, width=250)

            with st.chat_message("assistant", avatar="✨"):
                placeholder = st.empty()
                full_response = get_ai_reply(client, full_contents, personality, placeholder)
                if voice_reply and full_response.strip():
                    audio_data = asyncio.run(generate_voice(full_response, selected_voice))
                    st.audio(audio_data, format="audio/mp3", autoplay=True)
                st.session_state.messages.append({"role": "assistant", "content": full_response})
                save_message_to_db(current_user, "assistant", full_response)

    except Exception as e:
        st.error(f"Error sending message: {e}")
