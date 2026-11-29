import streamlit as st
from google import genai
from google.genai import types

# 1. Page Setup
st.set_page_config(page_title="My AI Chatbot", page_icon="🤖", layout="centered")
st.title("🤖 My Personal AI Chatbot")

# 2. Initialize Gemini Client
client = genai.Client()

# 3. Sidebar: Personality, File Uploader & Reset
with st.sidebar:
    st.header("⚙️ Bot Settings")
    personality = st.text_area(
        "System Instructions (Bot Personality):",
        value="You are Jarvis, a friendly, witty, and helpful AI assistant.",
        height=100,
    )

    st.divider()
    st.header("📎 Attach File or Image")
    uploaded_file = st.file_uploader(
        "Upload a PDF, TXT, or Image (PNG/JPG)",
        type=["pdf", "txt", "png", "jpg", "jpeg"],
    )

    st.divider()
    if st.button("🗑️ Clear Chat History"):
        st.session_state.messages = []
        st.session_state.chat = client.chats.create(
            model="gemini-3.5-flash-lite",
            config=types.GenerateContentConfig(system_instruction=personality),
        )
        st.rerun()

# 4. Initialize Chat Memory
if "messages" not in st.session_state:
    st.session_state.messages = []

if "chat" not in st.session_state:
    st.session_state.chat = client.chats.create(
        model="gemini-3.5-flash-lite",
        config=types.GenerateContentConfig(system_instruction=personality),
    )

# 5. Display Previous Chat History
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# 6. Chat Input + File Processing
if prompt := st.chat_input("Ask me anything (or ask about your uploaded file)..."):
    # Build display text and API payload
    display_text = prompt
    message_contents = []

    if uploaded_file is not None:
        file_bytes = uploaded_file.getvalue()
        mime_type = uploaded_file.type
        message_contents.append(
            types.Part.from_bytes(data=file_bytes, mime_type=mime_type)
        )
        display_text = f"📎 *[Attached: {uploaded_file.name}]*\n\n{prompt}"

    message_contents.append(prompt)

    # Show user message in UI
    st.session_state.messages.append({"role": "user", "content": display_text})
    with st.chat_message("user"):
        st.markdown(display_text)
        if uploaded_file is not None and uploaded_file.type.startswith("image/"):
            st.image(uploaded_file, width=250)

    # Stream AI response
    with st.chat_message("assistant"):
        response_placeholder = st.empty()
        full_response = ""

        for chunk in st.session_state.chat.send_message_stream(message_contents):
            full_response += chunk.text
            response_placeholder.markdown(full_response + "▌")

        response_placeholder.markdown(full_response)

    # Save AI reply
    st.session_state.messages.append({"role": "assistant", "content": full_response})

