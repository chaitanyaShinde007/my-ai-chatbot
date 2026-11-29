import io
import os
import streamlit as st
from gtts import gTTS
from google import genai
from google.genai import types
from supabase import create_client, Client

# 1. Page Setup & Session Defaults
st.set_page_config(page_title="Jarvis AI", page_icon="✨", layout="centered")

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if "messages" not in st.session_state:
    st.session_state.messages = []

# 2. Custom CSS Styling (Login Card, Chat Bubbles & Clean UI)
st.markdown(
    """
    <style>
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {background: transparent !important;}

    .stApp {
        background: radial-gradient(circle at top, #1E293B 0%, #0F172A 100%);
    }

    .login-card {
        background: rgba(30, 41, 59, 0.75);
        backdrop-filter: blur(12px);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 20px;
        padding: 2.5rem 2rem;
        text-align: center;
        box-shadow: 0 20px 40px rgba(0, 0, 0, 0.4);
        margin-top: 3rem;
        margin-bottom: 1.5rem;
    }
    .login-card h1 {
        font-size: 2rem;
        margin-bottom: 0.4rem;
        background: linear-gradient(90deg, #38BDF8, #10A37F);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .login-card p {
        color: #94A3B8;
        font-size: 0.95rem;
        margin-bottom: 0;
    }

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
        transition: transform 0.15s ease, box-shadow 0.15s ease;
    }
    .stButton > button:hover {
        transform: translateY(-1px);
        box-shadow: 0 6px 20px rgba(16, 163, 127, 0.35);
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
    .chat-header span {
        color: #94A3B8;
        font-size: 0.85rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# 3. Styled Password Login Gate
app_password = st.secrets.get("APP_PASSWORD", os.environ.get("APP_PASSWORD", "1234"))

if not st.session_state.authenticated:
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown(
            """
            <div class="login-card">
                <div style="font-size: 3rem; margin-bottom: 0.5rem;">✨</div>
                <h1>Jarvis AI</h1>
                <p>Private Intelligent Assistant • Enter password to continue</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        pwd = st.text_input("Password", type="password", placeholder="Enter your access key...", label_visibility="collapsed")
        if st.button("Unlock Workspace →"):
            if pwd == app_password:
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("❌ Incorrect password. Please try again.")
    st.stop()

# 4. Connect to Gemini & Supabase Database
api_key = str(st.secrets.get("GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY", ""))).strip()
raw_url = str(st.secrets.get("SUPABASE_URL", os.environ.get("SUPABASE_URL", ""))).strip()
supabase_key = str(st.secrets.get("SUPABASE_KEY", os.environ.get("SUPABASE_KEY", ""))).strip()
supabase_url = raw_url.split("/rest/v1")[0].rstrip("/")

client = genai.Client(api_key=api_key)
supabase: Client = create_client(supabase_url, supabase_key)

# Database Helper Functions
def load_messages_from_db(session_id):
    try:
        response = (
            supabase.table("chat_history")
            .select("role, content")
            .eq("session_id", session_id)
            .order("id", desc=False)
            .execute()
        )
        return response.data if response.data else []
    except Exception as e:
        st.error(f"Database Connection Error: {e}")
        return []

def save_message_to_db(session_id, role, content):
    try:
        supabase.table("chat_history").insert(
            {"session_id": session_id, "role": role, "content": content}
        ).execute()
    except Exception as e:
        st.warning(f"Could not save message to DB: {e}")

def clear_db_history(session_id):
    try:
        supabase.table("chat_history").delete().eq("session_id", session_id).execute()
    except Exception as e:
        st.warning(f"Could not clear DB history: {e}")

# 5. Sidebar Controls
with st.sidebar:
    st.markdown("### ✨ Jarvis Workspace")
    session_id = st.text_input(
        "👤 Active Profile:",
        value="chaitanya_main",
        help="Switch names to keep separate saved conversations.",
    )

    st.divider()
    st.markdown("### ⚙️ AI Behavior")
    personality = st.text_area(
        "System Instructions:",
        value="You are Jarvis, a friendly, witty, and concise AI assistant.",
        height=90,
    )
    voice_reply = st.toggle("🔊 Speak AI Replies", value=False)

    st.divider()
    st.markdown("### 📎 Attachments")
    uploaded_file = st.file_uploader(
        "Upload PDF, TXT, or Image",
        type=["pdf", "txt", "png", "jpg", "jpeg"],
    )

    st.divider()
    if st.button("🗑️ Clear Conversation"):
        clear_db_history(session_id)
        st.session_state.messages = []
        st.rerun()

# 6. Top Branded Header
st.markdown(
    f"""
    <div class="chat-header">
        <h2>✨ Jarvis AI Assistant</h2>
        <span>Connected to Cloud Memory • Profile: <b>{session_id}</b></span>
    </div>
    """,
    unsafe_allow_html=True,
)

# 7. Load Messages Automatically
if st.session_state.get("active_session") != session_id:
    st.session_state.active_session = session_id
    st.session_state.messages = load_messages_from_db(session_id)

if not st.session_state.messages:
    st.info("👋 Welcome! Ask a question below, upload a PDF/image in the sidebar, or record a voice note.")

# 8. Display Saved Messages with Custom Avatars
for message in st.session_state.messages:
    avatar_icon = "🧑‍💻" if message["role"] == "user" else "✨"
    with st.chat_message(message["role"], avatar=avatar_icon):
        st.markdown(message["content"])

# 9. Unified Chat Bar with Built-in Voice Button & File Attachment
prompt = st.chat_input(
    "Message Jarvis or click the mic to speak...",
    accept_audio=True,
    accept_file=True,
    file_type=["pdf", "txt", "png", "jpg", "jpeg"],
)

# 10. Process & Stream Reply
if prompt:
    user_text = prompt.text or ""
    user_audio = prompt.audio
    user_files = prompt.files or []

    display_parts = []
    current_turn_parts = []

    # Handle attached files from the chat bar (or sidebar)
    active_files = user_files if user_files else ([uploaded_file] if uploaded_file else [])
    for f in active_files:
        current_turn_parts.append(
            types.Part.from_bytes(data=f.getvalue(), mime_type=f.type)
        )
        display_parts.append(f"📎 *[Attached: {f.name}]*")

    # Handle voice recording from the chat bar microphone
    if user_audio is not None:
        current_turn_parts.append(
            types.Part.from_bytes(data=user_audio.getvalue(), mime_type="audio/wav")
        )
        display_parts.append("🎙️ *[Voice message]*")
        if not user_text:
            current_turn_parts.append(
                types.Part.from_text(text="Listen to my voice message and reply naturally.")
            )

    # Handle typed text
    if user_text:
        current_turn_parts.append(types.Part.from_text(text=user_text))
        display_parts.append(user_text)

    display_text = "\n\n".join(display_parts)

    if current_turn_parts:
        full_contents = []
        for msg in st.session_state.messages:
            role = "user" if msg["role"] == "user" else "model"
            full_contents.append(
                types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])])
            )
        full_contents.append(types.Content(role="user", parts=current_turn_parts))

        st.session_state.messages.append({"role": "user", "content": display_text})
        save_message_to_db(session_id, "user", display_text)

        with st.chat_message("user", avatar="🧑‍💻"):
            st.markdown(display_text)
            for f in active_files:
                if f.type.startswith("image/"):
                    st.image(f, width=250)

        with st.chat_message("assistant", avatar="✨"):
            response_placeholder = st.empty()
            full_response = ""

            try:
                response_stream = client.models.generate_content_stream(
                    model="gemini-3.5-flash-lite",
                    contents=full_contents,
                    config=types.GenerateContentConfig(system_instruction=personality),
                )

                for chunk in response_stream:
                    if chunk.text:
                        full_response += chunk.text
                        response_placeholder.markdown(full_response + "▌")

                response_placeholder.markdown(full_response)

                if voice_reply and full_response.strip():
                    tts = gTTS(text=full_response, lang="en")
                    audio_fp = io.BytesIO()
                    tts.write_to_fp(audio_fp)
                    st.audio(audio_fp.getvalue(), format="audio/mp3", autoplay=True)

                st.session_state.messages.append({"role": "assistant", "content": full_response})
                save_message_to_db(session_id, "assistant", full_response)

            except Exception as e:
                st.error(f"Gemini API Error: {e}")


# 10. Process & Stream Reply
if user_triggered:
    full_contents = []
    for msg in st.session_state.messages:
        role = "user" if msg["role"] == "user" else "model"
        full_contents.append(
            types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])])
        )
    full_contents.append(types.Content(role="user", parts=current_turn_parts))

    st.session_state.messages.append({"role": "user", "content": display_text})
    save_message_to_db(session_id, "user", display_text)

    with st.chat_message("user", avatar="🧑‍💻"):
        st.markdown(display_text)
        if uploaded_file is not None and uploaded_file.type.startswith("image/"):
            st.image(uploaded_file, width=250)

    with st.chat_message("assistant", avatar="✨"):
        response_placeholder = st.empty()
        full_response = ""

        try:
            response_stream = client.models.generate_content_stream(
                model="gemini-3.5-flash-lite",
                contents=full_contents,
                config=types.GenerateContentConfig(system_instruction=personality),
            )

            for chunk in response_stream:
                if chunk.text:
                    full_response += chunk.text
                    response_placeholder.markdown(full_response + "▌")

            response_placeholder.markdown(full_response)

            if voice_reply and full_response.strip():
                tts = gTTS(text=full_response, lang="en")
                audio_fp = io.BytesIO()
                tts.write_to_fp(audio_fp)
                st.audio(audio_fp.getvalue(), format="audio/mp3", autoplay=True)

            st.session_state.messages.append({"role": "assistant", "content": full_response})
            save_message_to_db(session_id, "assistant", full_response)

        except Exception as e:
            st.error(f"Gemini API Error: {e}")
