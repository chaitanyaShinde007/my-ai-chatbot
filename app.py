import io
import json
import os
import streamlit as st
from gtts import gTTS
from google import genai
from google.genai import types

# 1. Page Setup
st.set_page_config(page_title="My AI Chatbot", page_icon="🤖", layout="centered")

# 2. Password Login Gate
app_password = st.secrets.get("APP_PASSWORD", os.environ.get("APP_PASSWORD", "1234"))

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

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

# 3. Initialize Gemini Client
st.title("🤖 My Personal AI Chatbot")
api_key = st.secrets.get("GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY"))
client = genai.Client(api_key=api_key)

# Helper function to rebuild Gemini chat history
def init_chat(personality_text, history_messages=None):
    formatted_history = []
    if history_messages:
        for msg in history_messages:
            role = "user" if msg["role"] == "user" else "model"
            formatted_history.append(
                types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])])
            )
    return client.chats.create(
        model="gemini-3.5-flash-lite",
        config=types.GenerateContentConfig(system_instruction=personality_text),
        history=formatted_history,
    )

# 4. Sidebar: Personality, File Upload, Voice Toggle & History Save/Load
with st.sidebar:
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
    st.header("💾 Save / Load Chat")
    if "messages" not in st.session_state:
        st.session_state.messages = []

    if st.session_state.messages:
        chat_json = json.dumps(st.session_state.messages, indent=2)
        st.download_button(
            label="⬇️ Download Chat (.json)",
            data=chat_json,
            file_name="chat_history.json",
            mime="application/json",
        )

    saved_chat = st.file_uploader("⬆️ Restore Saved Chat (.json)", type=["json"])
    if saved_chat is not None and st.button("Load History"):
        loaded_msgs = json.load(saved_chat)
        st.session_state.messages = loaded_msgs
        st.session_state.chat = init_chat(personality, loaded_msgs)
        st.success("Chat restored!")
        st.rerun()

    st.divider()
    if st.button("🗑️ Clear Chat"):
        st.session_state.messages = []
        st.session_state.chat = init_chat(personality)
        st.rerun()

# Initialize Chat Session
if "chat" not in st.session_state:
    st.session_state.chat = init_chat(personality, st.session_state.messages)

# 5. Display Previous Messages
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# 6. Voice Input & Text Input
audio_prompt = st.audio_input("🎙️ Record a voice message (optional)")
text_prompt = st.chat_input("Type a message here...")

# Decide whether user sent text or voice
user_triggered = False
display_text = ""
message_contents = []

if text_prompt:
    user_triggered = True
    display_text = text_prompt
    if uploaded_file is not None:
        message_contents.append(
            types.Part.from_bytes(data=uploaded_file.getvalue(), mime_type=uploaded_file.type)
        )
        display_text = f"📎 *[Attached: {uploaded_file.name}]*\n\n{text_prompt}"
    message_contents.append(text_prompt)

elif audio_prompt is not None:
    # Prevent re-sending the exact same audio clip on page rerun
    audio_bytes = audio_prompt.getvalue()
    if st.session_state.get("last_audio") != audio_bytes:
        st.session_state.last_audio = audio_bytes
        user_triggered = True
        display_text = "🎙️ *[Sent a voice message]*"
        message_contents.append(
            types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav")
        )
        message_contents.append("Listen to my voice message and reply naturally.")

# 7. Process & Stream Reply
if user_triggered:
    st.session_state.messages.append({"role": "user", "content": display_text})
    with st.chat_message("user"):
        st.markdown(display_text)
        if uploaded_file is not None and uploaded_file.type.startswith("image/"):
            st.image(uploaded_file, width=250)

    with st.chat_message("assistant"):
        response_placeholder = st.empty()
        full_response = ""

        for chunk in st.session_state.chat.send_message_stream(message_contents):
            full_response += chunk.text
            response_placeholder.markdown(full_response + "▌")

        response_placeholder.markdown(full_response)

        # Generate and play audio reply if toggle is ON
        if voice_reply and full_response.strip():
            tts = gTTS(text=full_response, lang="en")
            audio_fp = io.BytesIO()
            tts.write_to_fp(audio_fp)
            st.audio(audio_fp.getvalue(), format="audio/mp3", autoplay=True)

    st.session_state.messages.append({"role": "assistant", "content": full_response})
