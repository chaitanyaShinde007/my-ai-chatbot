import asyncio
import os
import re
import edge_tts
import streamlit as st
from google import genai
from google.genai import types
from supabase import create_client, Client

# --- Top-Level Helper Functions ---
async def generate_voice(text, voice):
    clean_text = re.sub(r"[*#`>_~]", "", text).strip()
    if len(clean_text) > 600:
        clean_text = clean_text[:600] + "... Check the screen for the full details."
    communicate = edge_tts.Communicate(clean_text, voice, rate="+20%")
    audio_bytes = b""
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_bytes += chunk["data"]
    return audio_bytes

def get_ai_reply(client, full_contents, system_prompt, placeholder):
    full_response = ""
    stream = client.models.generate_content_stream(
        model="gemini-3.5-flash-lite",
        contents=full_contents,
        config=types.GenerateContentConfig(system_instruction=system_prompt),
    )
    for chunk in stream:
        if chunk.text:
            full_response += chunk.text
            placeholder.markdown(full_response + "▌")
    placeholder.markdown(full_response)
    return full_response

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

# 4. Multi-User Login Gate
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

# 5. Sidebar Controls & Admin Log Viewers
current_user = st.session_state.current_user

VOICES = {
    "Ryan (British Male - Jarvis)": "en-GB-RyanNeural",
    "Sonia (British Female)": "en-GB-SoniaNeural",
    "Neerja (Indian Female)": "en-IN-NeerjaNeural",
    "Prabhat (Indian Male)": "en-IN-PrabhatNeural",
    "Jenny (US Female)": "en-US-JennyNeural",
    "Guy (US Male)": "en-US-GuyNeural",
    "Swara (Hindi Female)": "hi-IN-SwaraNeural",
    "Madhur (Hindi Male)": "hi-IN-MadhurNeural",
}

with st.sidebar:
    st.markdown(f"### 👤 User: `{current_user}`")
    if st.button("🚪 Logout"):
        log_user_activity(current_user, "Logged out")
        st.session_state.authenticated = False
        st.session_state.current_user = ""
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.markdown("### ⚙️ AI Behavior")
    personality = st.text_area("System Instructions:", value="You are Jarvis, a friendly, witty, and concise AI assistant.", height=80)
    voice_reply = st.checkbox("🔊 Speak AI Replies", value=False)
    voice_choice = st.selectbox("🗣️ Bot Voice:", list(VOICES.keys()))
    selected_voice = VOICES.get(voice_choice, "en-GB-RyanNeural")

    st.divider()
    st.markdown("### 📎 Attach File")
    uploaded_file = st.file_uploader("PDF, TXT, or Image", type=["pdf", "txt", "png", "jpg", "jpeg"])

    st.divider()
    if st.button("🗑️ Clear My Chat History"):
        clear_db_history(current_user)
        st.session_state.messages = []
        st.rerun()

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

        with st.expander("💬 Admin: View All User Chats"):
            try:
                all_chats = supabase.table("chat_history").select("session_id, role, content, created_at").order("id", desc=True).limit(30).execute()
                if all_chats.data:
                    st.dataframe(all_chats.data, use_container_width=True)
                else:
                    st.caption("No chat history found.")
            except Exception as e:
                st.caption(f"Chat log error: {e}")

# 6. Top Branded Header & Saved Messages
st.markdown(
    f'<div class="chat-header"><h2>✨ Jarvis AI Assistant</h2><span>Private Workspace • User: <b>{current_user}</b></span></div>',
    unsafe_allow_html=True,
)

if not st.session_state.messages:
    st.info(f"👋 Welcome **{current_user}**! Type your message below or record a voice note.")

for message in st.session_state.messages:
    avatar_icon = "🧑‍💻" if message["role"] == "user" else "✨"
    with st.chat_message(message["role"], avatar=avatar_icon):
        st.markdown(message["content"])

# 7. Chat Input & Voice Recorder
audio_prompt = st.audio_input("🎙️ Record voice message (optional)")
text_prompt = st.chat_input("Message Jarvis...")

user_triggered = False
display_text = ""
current_turn_parts = []

if text_prompt:
    user_triggered = True
    display_text = text_prompt
    if uploaded_file is not None:
        current_turn_parts.append(types.Part.from_bytes(data=uploaded_file.getvalue(), mime_type=uploaded_file.type))
        display_text = f"📎 *[Attached: {uploaded_file.name}]*\n\n{text_prompt}"
    current_turn_parts.append(types.Part.from_text(text=text_prompt))

elif audio_prompt is not None:
