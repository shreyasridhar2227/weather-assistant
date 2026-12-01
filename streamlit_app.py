"""
Weather Assistant: web version.

A calm, minimal chat interface built with Streamlit. It reuses the LangGraph app
from weather_app.py (unchanged), so all the trust features still apply:
real data from Open-Meteo, AI only for language, and the fact-check step.

Run locally:      streamlit run streamlit_app.py
Deploy for free:  Streamlit Community Cloud (share.streamlit.io)
"""
import html
import os
import re
from datetime import datetime

import streamlit as st

st.set_page_config(page_title="Weather Assistant", page_icon="🌤️", layout="centered")


# ── 1. API key ──────────────────────────────────────────────────────────────
# On Streamlit Cloud the key lives in the app's Secrets. Copy it into the
# environment so weather_app.py finds it. Locally, weather_app.py reads .env.
try:
    if "GOOGLE_API_KEY" in st.secrets:
        os.environ.setdefault("GOOGLE_API_KEY", st.secrets["GOOGLE_API_KEY"])
except Exception:
    pass  # no secrets file on this computer: that's fine, .env is used instead


# ── 2. Load the weather graph from weather_app.py ───────────────────────────
try:
    from weather_app import WEATHER_CODES
    from weather_app import app as weather_graph
except Exception as exc:
    st.error(
        "The app couldn't start. Check that **GOOGLE_API_KEY** is set: "
        "in your `.env` file when running on your computer, or in **Secrets** on Streamlit Cloud."
    )
    st.caption(f"Technical detail: {type(exc).__name__}")
    st.stop()


# ── 3. Settings ─────────────────────────────────────────────────────────────
MAX_QUESTIONS_PER_VISIT = 30          # protects your free Gemini quota on a public link
ASSISTANT_AVATAR = "🌤️"
SUGGESTIONS = [
    ("☔  Umbrella in London?", "Do I need an umbrella in London today?"),
    ("🧥  Jacket in Newark, NJ?", "Do I need a jacket in Newark, New Jersey?"),
    ("🌸  Weather in Tokyo", "What's the weather like in Tokyo?"),
]
BUSY_MESSAGE = "The AI service is busy or unavailable right now. Please try again in a minute."


# ── 4. Look and feel ────────────────────────────────────────────────────────
STYLES = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Instrument+Serif:ital@0;1&display=swap');

.stApp { font-family: 'Inter', system-ui, sans-serif; }
#MainMenu, footer { visibility: hidden; }
.block-container { max-width: 720px; padding-top: 3.5rem; padding-bottom: 6rem; }

/* Header */
.app-head { margin-bottom: 1.75rem; }
.app-title {
  font-family: 'Instrument Serif', Georgia, serif;
  font-size: 2.6rem; line-height: 1.1; color: #1F2328; letter-spacing: -0.01em;
}
.app-title em { color: #3B5B7A; }
.app-sub { color: #6B7280; font-size: 0.95rem; margin-top: 0.4rem; }

/* Welcome */
.welcome { color: #4B5563; font-size: 0.95rem; margin: 0.5rem 0 1rem; }

/* Suggestion chips */
.stButton > button {
  border-radius: 999px; border: 1px solid #E4E1DA; background: #FFFFFF;
  color: #3B5B7A; font-size: 0.85rem; font-weight: 500; padding: 0.35rem 0.9rem;
  transition: all 0.15s ease;
}
.stButton > button:hover { border-color: #3B5B7A; background: #F4F6F8; color: #2C4560; }

/* Chat messages */
[data-testid="stChatMessage"] { background: transparent; padding: 0.35rem 0; }

/* Weather card */
.wx-card {
  background: #FFFFFF; border: 1px solid #ECEAE4; border-radius: 16px;
  padding: 1.25rem 1.35rem 0.6rem; margin: 0.25rem 0 0.9rem;
  box-shadow: 0 1px 2px rgba(31, 35, 40, 0.04);
}
.wx-place { font-weight: 600; color: #1F2328; font-size: 1rem; }
.wx-time  { color: #9CA3AF; font-size: 0.8rem; margin-top: 0.1rem; }
.wx-now   { display: flex; align-items: center; gap: 0.9rem; margin: 1rem 0 0.5rem; }
.wx-icon  { font-size: 2.4rem; line-height: 1; }
.wx-temp  {
  font-family: 'Instrument Serif', Georgia, serif;
  font-size: 2.6rem; line-height: 1; color: #1F2328;
}
.wx-desc  { color: #6B7280; font-size: 0.88rem; margin-top: 0.25rem; }
.wx-meta  { display: flex; gap: 1.25rem; color: #6B7280; font-size: 0.82rem; margin-bottom: 0.9rem; }
.wx-days  { border-top: 1px solid #F1EFEA; }
.wx-day   {
  display: grid; grid-template-columns: 6.5rem 1.8rem 1fr auto 7.5rem;
  align-items: center; gap: 0.5rem; padding: 0.6rem 0;
  border-bottom: 1px solid #F1EFEA; font-size: 0.86rem; color: #374151;
}
.wx-day:last-child { border-bottom: none; }
.d-name { font-weight: 500; }
.d-icon { font-size: 1.1rem; }
.d-desc { color: #6B7280; }
.d-rain { color: #3B5B7A; font-size: 0.8rem; text-align: right; }
.d-temp { text-align: right; font-variant-numeric: tabular-nums; }
.d-sep  { color: #D1D5DB; margin: 0 0.15rem; }

@media (max-width: 520px) {
  .wx-day { grid-template-columns: 5.5rem 1.6rem 1fr 6.5rem; }
  .d-desc { display: none; }
}
</style>
"""


# ── 5. Turning the facts text into a weather card ───────────────────────────
def emoji_for(code: int) -> str:
    if code == 0: return "☀️"
    if code == 1: return "🌤️"
    if code == 2: return "⛅"
    if code == 3: return "☁️"
    if code in (45, 48): return "🌫️"
    if 51 <= code <= 57: return "🌦️"
    if 61 <= code <= 67: return "🌧️"
    if 71 <= code <= 77: return "❄️"
    if 80 <= code <= 82: return "🌦️"
    if code in (85, 86): return "🌨️"
    if code >= 95: return "⛈️"
    return "🌡️"


# weather_app.py writes descriptions as words, so map words → emoji
EMOJI_BY_DESCRIPTION = {desc: emoji_for(code) for code, desc in WEATHER_CODES.items()}

# These patterns match the exact lines that get_forecast() in weather_app.py builds
PLACE_RE = re.compile(r"^📍 (.+?)\s+\(local time ([^)]+)\)$")
NOW_RE = re.compile(
    r"^Now: (.+?), (-?[\d.]+)(°[CF]) \(feels like (-?[\d.]+)°[CF]\), "
    r"humidity (\d+)%, wind ([\d.]+) (.+)$"
)
DAY_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}): (.+?), (-?[\d.]+)–(-?[\d.]+)°[CF], rain chance (.+)$")


def nice_time(iso: str) -> str:
    """'2026-11-30T17:00' → '5:00 PM · Mon 30 Nov'."""
    try:
        dt = datetime.fromisoformat(iso)
        return f"{dt.strftime('%I:%M %p').lstrip('0')} · {dt.strftime('%a')} {dt.day} {dt.strftime('%b')}"
    except ValueError:
        return iso


def day_label(iso_date: str, index: int) -> str:
    if index == 0:
        return "Today"
    if index == 1:
        return "Tomorrow"
    try:
        return datetime.fromisoformat(iso_date).strftime("%A")
    except ValueError:
        return iso_date


def build_card(facts: str) -> str | None:
    """Build the weather card HTML. Returns None if the text isn't in the expected format."""
    e = html.escape   # place names come from an outside service: never trust them as HTML
    lines = facts.splitlines()
    if len(lines) < 2:
        return None
    place, now = PLACE_RE.match(lines[0]), NOW_RE.match(lines[1])
    if not place or not now:
        return None

    place_name, local_time = place.groups()
    desc, temp, unit, feels, humidity, wind, wind_unit = now.groups()

    days = []
    for i, line in enumerate(lines[2:]):
        m = DAY_RE.match(line)
        if not m:
            continue
        date, d_desc, low, high, rain = m.groups()
        days.append(
            '<div class="wx-day">'
            f'<span class="d-name">{e(day_label(date, i))}</span>'
            f'<span class="d-icon">{EMOJI_BY_DESCRIPTION.get(d_desc, "🌡️")}</span>'
            f'<span class="d-desc">{e(d_desc)}</span>'
            f'<span class="d-rain">💧 {e(rain)}</span>'
            f'<span class="d-temp">{e(low)}°<span class="d-sep">/</span>{e(high)}°</span>'
            "</div>"
        )

    # Built without indentation: Markdown treats indented lines as code blocks
    return "".join([
        '<div class="wx-card">',
        f'<div class="wx-place">{e(place_name)}</div>',
        f'<div class="wx-time">Local time {e(nice_time(local_time))}</div>',
        '<div class="wx-now">',
        f'<div class="wx-icon">{EMOJI_BY_DESCRIPTION.get(desc, "🌡️")}</div>',
        f'<div><div class="wx-temp">{e(temp)}{e(unit)}</div>',
        f'<div class="wx-desc">{e(desc)} · feels like {e(feels)}{e(unit)}</div></div>',
        "</div>",
        f'<div class="wx-meta"><span>Humidity {e(humidity)}%</span><span>Wind {e(wind)} {e(wind_unit)}</span></div>',
        f'<div class="wx-days">{"".join(days)}</div>',
        "</div>",
    ])


# ── 6. Asking the graph ─────────────────────────────────────────────────────
class FriendlyMessage(Exception):
    """A message from the graph meant for the user (e.g. 'Which city do you mean?')."""


@st.cache_data(ttl=600, show_spinner=False)
def run_graph(question: str) -> dict:
    """Run the LangGraph app. Identical questions within 10 minutes reuse the answer,
    which saves your free API quota. Errors raise instead, so they are never cached."""
    state = weather_graph.invoke({"question": question})
    if state.get("error"):
        raise FriendlyMessage(state["error"])
    return {key: state.get(key, "") for key in ("facts", "answer", "note")}


def get_reply(question: str) -> dict:
    if st.session_state.question_count >= MAX_QUESTIONS_PER_VISIT:
        return {"role": "assistant", "kind": "text",
                "content": "You've reached the question limit for this visit. Refresh the page to start again."}
    st.session_state.question_count += 1
    try:
        result = run_graph(question)
    except FriendlyMessage as msg:
        return {"role": "assistant", "kind": "text", "content": str(msg)}
    except Exception:
        return {"role": "assistant", "kind": "text", "content": BUSY_MESSAGE}
    return {"role": "assistant", "kind": "weather", "card": build_card(result["facts"]), **result}


# ── 7. Drawing messages ─────────────────────────────────────────────────────
def show_assistant_body(msg: dict) -> None:
    if msg["kind"] == "text":
        st.markdown(msg["content"])
        return
    if msg["card"]:
        st.markdown(msg["card"], unsafe_allow_html=True)
    else:
        st.text(msg["facts"])                     # fallback: plain official data
    if msg["note"]:
        st.caption(msg["note"])
    if msg["answer"].startswith("(The AI summary"):
        st.caption(msg["answer"])                 # fact check rejected the AI text
    elif msg["answer"]:
        st.markdown(msg["answer"])
    st.caption("Forecast data: Open-Meteo.com (CC BY 4.0) · Advice written by Gemini")


def show_message(msg: dict) -> None:
    if msg["role"] == "user":
        with st.chat_message("user"):
            st.markdown(msg["content"])
    else:
        with st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
            show_assistant_body(msg)


# ── 8. The page ─────────────────────────────────────────────────────────────
st.markdown(STYLES, unsafe_allow_html=True)

if "messages" not in st.session_state:
    st.session_state.messages = []
if "question_count" not in st.session_state:
    st.session_state.question_count = 0

prompt = st.chat_input("Ask about the weather in any city…", max_chars=300)
if not prompt:
    prompt = st.session_state.pop("pending", None)   # a suggestion chip was clicked

st.markdown(
    '<div class="app-head">'
    '<div class="app-title">Weather, <em>plainly.</em></div>'
    '<div class="app-sub">Real forecast data for any city, with a little friendly advice.</div>'
    "</div>",
    unsafe_allow_html=True,
)

if st.session_state.messages:
    if st.button("New conversation"):
        st.session_state.messages = []
        st.rerun()
elif not prompt:
    st.markdown(
        '<div class="welcome">Try one of these, or type your own question below.</div>',
        unsafe_allow_html=True,
    )
    for column, (label, question) in zip(st.columns(len(SUGGESTIONS)), SUGGESTIONS):
        with column:
            if st.button(label, key=label):
                st.session_state.pending = question
                st.rerun()

for message in st.session_state.messages:
    show_message(message)

if prompt:
    question = prompt.strip()
    user_msg = {"role": "user", "content": question}
    show_message(user_msg)
    st.session_state.messages.append(user_msg)

    with st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
        with st.spinner("Checking the forecast…"):
            reply = get_reply(question)
        show_assistant_body(reply)
    st.session_state.messages.append(reply)
