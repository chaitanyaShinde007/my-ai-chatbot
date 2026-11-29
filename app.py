import io
import os
import streamlit as st
from gtts import gTTS
from google import genai
from google.genai import types
from supabase import create_client, Client

# 1. Page Setup & Session Defaults
st.set_page_config(page_title="My AI Chatbot", page_icon="🤖", layout="centered")

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if "messages" not in st.session_state:
    st.session_state.messages = []

# 2. Password Login Gate
app_password = st.secrets.get("APP_PASSWORD", os.environ.get("APP_PASSWORD", "1234"))

if not st.session_state.authenticated:
    st.title("🔒 Login to My AI Chatbot")
    pwd = st.text_input("Enter Access Password:", type="password")
    if st.button("Unlock Bot"):
        if pwd == app_password:
            st.session_state.authenticated = True
            st.rerun()
        else:
            st.error("❌ Incorrect password. Please try again.")
    st.stop()

# 3. Connect to Gemini & Supabase Database
st.title("🤖 My Personal AI Chatbot")
api_key = str(st.secrets.get("GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY", ""))).strip()
raw_url = str(st.secrets.get("SUPABASE_URL", os.environ.get("SUPABASE_URL", ""))).strip()
supabase_key = str(st.secrets.get("SUPABASE_KEY", os.environ.get("SUPABASE_KEY", ""))).strip()

# Auto-clean SUPABASE_URL if '/rest/v1' or trailing slash was copied
supabase_url = raw_url.split("/rest/v1")[0].rstrip("/")

client = genai.Client(vertexai=api_key.startswith("AQ."), api_key=api_key)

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

# 4. Sidebar: Chat Profile, Personality, Attachments & Clear DB
with st.sidebar:
    st.header("👤 Chat Profile")
    session_id = st.text_input(
        "Profile / Thread Name:",
        value="chaitanya_main",
        help="Change this name to switch between different saved conversations!",
    )

    st.divider()
    st.header("⚙️ Bot Settings")
    personality = st.text_area(
        "System Instructions:",
        value="You are Jarvis, a friendly, witty, and concise AI assistant.",
        height=90,
    )
    voice_reply = st.toggle("🔊 Speak AI Replies Out Loud", value=False)

    st.divider()
    st.header("📎 Attach File or Image")
    uploaded_file = st.file_uploader(
        "Upload PDF, TXT, or Image",
        type=["pdf", "txt", "png", "jpg", "jpeg"],
    )

    st.divider()
    if st.button("🗑️ Delete Saved History"):
        clear_db_history(session_id)
        st.session_state.messages = []
        st.rerun()

# 5. Load Messages Automatically When Profile Opens or Changes
if st.session_state.get("active_session") != session_id:
    st.session_state.active_session = session_id
    st.session_state.messages = load_messages_from_db(session_id)

# 6. Display Saved Messages
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# 7. Voice Input & Text Input
audio_prompt = st.audio_input("🎙️ Record a voice message (optional)")
text_prompt = st.chat_input("Type a message here...")

user_triggered = False
display_text = ""
current_turn_parts = []

if text_prompt:
    user_triggered = True
    display_text = text_prompt
    if uploaded_file is not None:
        current_turn_parts.append(
            types.Part.from_bytes(data=uploaded_file.getvalue(), mime_type=uploaded_file.type)
        )
        display_text = f"📎 *[Attached: {uploaded_file.name}]*\n\n{text_prompt}"
    current_turn_parts.append(types.Part.from_text(text=text_prompt))

elif audio_prompt is not None:
    audio_bytes = audio_prompt.getvalue()
    if st.session_state.get("last_audio") != audio_bytes:
        st.session_state.last_audio = audio_bytes
        user_triggered = True
        display_text = "🎙️ *[Sent a voice message]*"
        current_turn_parts.append(
            types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav")
        )
        current_turn_parts.append(
            types.Part.from_text(text="Listen to my voice message and reply naturally.")
        )

# 8. Build Full History & Stream Reply Using Active Client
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

    with st.chat_message("user"):
        st.markdown(display_text)
        if uploaded_file is not None and uploaded_file.type.startswith("image/"):
            st.image(uploaded_file, width=250)

    with st.chat_message("assistant"):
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
