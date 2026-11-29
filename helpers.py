import asyncio
import re
import edge_tts
import pandas as pd
import streamlit as st
from google.genai import types

CSS = """<style>
@import url('https://googleapis.com');
html, body, [class*="css"] {font-family: 'Inter', sans-serif;}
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

