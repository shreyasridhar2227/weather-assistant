# 🌦️ Trustworthy Weather Assistant

Ask about the weather in plain English and get real forecast data plus friendly, practical advice.

Built with LangGraph, Google Gemini and the Open-Meteo weather API.

> The core idea: the AI handles language, code handles facts.
> Every weather number comes straight from Open-Meteo and is printed by code.
> The AI only understands your question and writes advice, and a fact-check step
> rejects any AI answer that contains numbers not found in the official data.

---

## ✨ Features

- 💬 Natural-language questions: "Do I need an umbrella in Newark, New Jersey?"
- 📍 Careful location matching: checks city, state and country, ignores non-towns (airports, parks), and warns when a place name is ambiguous
- 🌡️ Current conditions + 3-day forecast: temperature, feels-like, humidity, wind, rain chance
- 🇺🇸 Local units: °F and mph for US places, °C and km/h elsewhere
- 🔍 Fact-check guardrail: AI advice is discarded if it contains invented numbers
- 🛑 Honest errors: asks for a city instead of guessing; never makes up weather when a service is down
- 💸 Free to run: Gemini API free tier + Open-Meteo free API (no key needed)

---

## 🧠 How it works

The app is a [LangGraph](https://github.com/langchain-ai/langgraph) workflow with five steps:

```mermaid
flowchart TD
    A([START]) --> B[understand<br/>AI extracts city, state, country]
    B -->|ok| C[find_place<br/>code: city → coordinates]
    B -->|error| Z([END])
    C -->|ok| D[get_forecast<br/>code: real data from Open-Meteo]
    C -->|error| Z
    D -->|ok| E[write_advice<br/>AI writes friendly advice]
    D -->|error| Z
    E --> F[fact_check<br/>code: verify every number]
    F --> Z
```

| Step | Who does it | What happens |
|---|---|---|
| `understand` | 🤖 Gemini | Pulls the city, state and country code out of your question (structured output) |
| `find_place` | 🐍 Code | Looks up coordinates with Open-Meteo's geocoding API and filters by country/state |
| `get_forecast` | 🐍 Code | Fetches current weather and a 3-day forecast |
| `write_advice` | 🤖 Gemini | Writes 2–3 sentences of advice using **only** the official facts |
| `fact_check` | 🐍 Code | Rejects the advice if it contains numbers not present in the data |

---

## 🚀 Getting started

### 1. Requirements

- Python 3.10 or newer
- A Gemini API key from [Google AI Studio](https://aistudio.google.com)

### 2. Install

```bash
git clone https://github.com/YOUR-USERNAME/weather-assistant.git
cd weather-assistant

python -m venv .venv
# macOS / Linux:
source .venv/bin/activate
# Windows:
.venv\Scripts\activate

pip install -r requirements.txt
```

### 3. Add your API key

Copy the example environment file and paste your key into it:

```bash
# macOS / Linux
cp .env.example .env
# Windows
copy .env.example .env
```

Then edit `.env`:

```
GOOGLE_API_KEY=your-key-here
```

> ⚠️ Never commit your `.env` file. It is already listed in `.gitignore`.

### 4. Run

```bash
python weather_app.py
```

---

## 💡 Example

*Illustrative output. Your numbers will reflect the live weather.*

```
Ask about the weather (or 'quit'): Do I need a jacket in Newark, New Jersey?

📍 Newark, New Jersey, United States  (local time 2026-11-30T16:15)
Now: Overcast, 45.3°F (feels like 40.1°F), humidity 60%, wind 9.4 mph
2026-11-30: Overcast, 38.0–48.2°F, rain chance 10%
...

 Yes, bring a jacket! It's 45.3°F and overcast right now, and it feels like 40.1°F...

Weather data by Open-Meteo.com (CC BY 4.0)
```

---

## ⚠️ Limitations

- **Forecasts are predictions.** Values can differ by a few degrees from other sources (e.g. airport weather stations).
- **Name a city, not a state.** Weather varies too much across a state or country for one answer.
- **Gemini free tier limits apply.** Each question uses 2 AI calls; if you hit the limit you'll need to wait.
- **Open-Meteo's free API is for non-commercial use only** (fewer than 10,000 calls per day). A commercial app needs an [Open-Meteo subscription](https://open-meteo.com/en/pricing).

---

## 🙏 Credits

- Weather and geocoding data: [Open-Meteo.com](https://open-meteo.com/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- Language model: [Google Gemini](https://ai.google.dev/)
- Workflow framework: [LangGraph](https://github.com/langchain-ai/langgraph) and [LangChain](https://github.com/langchain-ai/langchain)


