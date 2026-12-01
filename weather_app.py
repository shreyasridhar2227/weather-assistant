"""
Trustworthy weather assistant: LangGraph + Open-Meteo (free weather data) + Gemini API free tier.
"""
import re
from typing import Optional, TypedDict

import requests
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langchain.chat_models import init_chat_model
from langgraph.graph import StateGraph, START, END

load_dotenv()

model = init_chat_model("google_genai:gemini-3.5-flash-lite")

# WMO weather codes used by Open-Meteo, translated into plain words
WEATHER_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Freezing fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle",
    56: "Freezing drizzle", 57: "Heavy freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain",
    66: "Freezing rain", 67: "Heavy freezing rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Light rain showers", 81: "Rain showers", 82: "Violent rain showers",
    85: "Snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Severe thunderstorm with hail",
}


def describe(code: int) -> str:
    return WEATHER_CODES.get(code, f"Weather code {code}")



class WeatherState(TypedDict, total=False):
    question: str
    city: str
    region: Optional[str]
    country_code: Optional[str]
    place: dict
    note: str
    facts: str
    answer: str
    error: str


class PlaceRequest(BaseModel):
    city: Optional[str] = Field(
        description="ONLY a city, town or village name, e.g. 'Newark' or 'Paris'. "
                    "null if the user named only a state, province, region or country, "
                    "or no place at all. A US state like 'New Jersey' is NOT a city."
    )
    region: Optional[str] = Field(
        description="Full name of the state, province or region if mentioned, "
                    "e.g. 'New Jersey' (not 'NJ'), 'Texas', 'Ontario'. null otherwise."
    )
    country_code: Optional[str] = Field(
        description="Two-letter ISO country code if the country is mentioned or certain "
                    "from the region, e.g. 'US' for New Jersey, 'FR' for Paris, France. null if unsure."
    )


place_extractor = model.with_structured_output(PlaceRequest)


def understand(state: WeatherState) -> dict:
    """AI job #1: read the question and pull out city / state / country. Nothing else."""
    result = place_extractor.invoke(
        "Extract the location from this weather question.\n\n"
        f"Question: {state['question']}"
    )
    city = (result.city or "").strip()
    region = (result.region or "").strip() or None

    # Guard: the AI put a state name in the city box ("New Jersey" → city)
    if city and region and city.lower() == region.lower():
        city = ""

    if not city:
        if region:
            return {"error": f"{region} is a large area, and the weather varies a lot across it. "
                             f"Which city or town in {region}? (e.g. ask 'weather in <city>, {region}')"}
        return {"error": "Which city do you mean? Please include a city name."}

    return {"city": city, "region": region,
            "country_code": (result.country_code or "").strip().upper() or None}


def find_place(state: WeatherState) -> dict:
    """Plain code: turn the city name into map coordinates, checking country and state."""
    city, region, cc = state["city"], state.get("region"), state.get("country_code")
    params = {"name": city, "count": 20, "language": "en", "format": "json"}
    if cc:
        params["countryCode"] = cc          # ask the geocoder to search only this country
    try:
        r = requests.get("https://geocoding-api.open-meteo.com/v1/search", params=params, timeout=10)
        r.raise_for_status()
        results = r.json().get("results") or []
    except requests.RequestException:
        return {"error": "The weather service can't be reached right now. Please try again shortly."}

    
    results = [p for p in results if str(p.get("feature_code", "")).startswith("PPL")]
    
    if cc:
        results = [p for p in results if str(p.get("country_code", "")).upper() == cc]
    
    if region:
        results = [p for p in results if region.lower() in str(p.get("admin1", "")).lower()]

    where = ", ".join(x for x in [city, region, cc] if x)
    if not results:
        return {"error": f"I couldn't find a town or city matching '{where}'. "
                         "Check the spelling, or add the state and country."}

    
    results.sort(key=lambda p: p.get("population") or 0, reverse=True)
    best = results[0]

    
    note = ""
    others = {f"{p['name']}, {p.get('admin1', '')}, {p.get('country', '')}".replace(", ,", ",")
              for p in results[1:4]
              if (p.get("admin1"), p.get("country_code")) != (best.get("admin1"), best.get("country_code"))}
    if others and not region:
        note = ("ℹ️ Other places share this name: " + "; ".join(sorted(others)) +
                ". Add the state or country to choose a different one.")

    return {"note": note, "place": {
        "name": best["name"],
        "admin1": best.get("admin1", ""),
        "country": best.get("country", ""),
        "country_code": str(best.get("country_code", "")).upper(),
        "lat": best["latitude"],
        "lon": best["longitude"],
    }}


def get_forecast(state: WeatherState) -> dict:
    """Plain code: fetch REAL weather numbers. The AI never touches these."""
    p = state["place"]
    us = p["country_code"] == "US"         
    t, w = ("°F", "mph") if us else ("°C", "km/h")
    params = {
        "latitude": p["lat"],
        "longitude": p["lon"],
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "temperature_unit": "fahrenheit" if us else "celsius",
        "wind_speed_unit": "mph" if us else "kmh",
        "timezone": "auto",
        "forecast_days": 3,
    }
    try:
        r = requests.get("https://api.open-meteo.com/v1/forecast", params=params, timeout=10)
        r.raise_for_status()
        data = r.json()
    except requests.RequestException:
        return {"error": "The weather service can't be reached right now. Please try again shortly."}

    c, d = data["current"], data["daily"]
    place_name = ", ".join(x for x in [p["name"], p["admin1"], p["country"]] if x)
    lines = [
        f"📍 {place_name}  (local time {c['time']})",
        f"Now: {describe(c['weather_code'])}, {c['temperature_2m']}{t} "
        f"(feels like {c['apparent_temperature']}{t}), humidity {c['relative_humidity_2m']}%, "
        f"wind {c['wind_speed_10m']} {w}",
    ]
    for i, day in enumerate(d["time"]):
        rain = d["precipitation_probability_max"][i]
        rain_txt = f"{rain}%" if rain is not None else "n/a"
        lines.append(
            f"{day}: {describe(d['weather_code'][i])}, "
            f"{d['temperature_2m_min'][i]}–{d['temperature_2m_max'][i]}{t}, rain chance {rain_txt}"
        )
    return {"facts": "\n".join(lines)}


def write_advice(state: WeatherState) -> dict:
    """AI job #2: turn the official facts into friendly advice."""
    prompt = (
        "You are a weather assistant. Below are OFFICIAL weather facts.\n"
        "Answer the user's question in 2-3 friendly sentences and give practical advice "
        "(clothing, umbrella, outdoor plans).\n"
        "RULES: use ONLY the facts below. Copy any number exactly as written. "
        "Never invent or change numbers. If the facts don't answer the question, say so.\n\n"
        f"FACTS:\n{state['facts']}\n\nQUESTION: {state['question']}"
    )
    
    return {"answer": model.invoke(prompt).text.strip()}


NUMBER = re.compile(r"\d+(-?:\.\d+)?")


def fact_check(state: WeatherState) -> dict:
    """Plain code: every number the AI wrote must exist in the official facts."""
    allowed = set(NUMBER.findall(state["facts"]))
    used = set(NUMBER.findall(state["answer"]))
    invented = used - allowed
    if invented:
        return {"answer": "(The AI summary didn't pass the fact check, so only the official data is shown above.)"}
    return {}


def ok_or_error(state: WeatherState) -> str:
    return "error" if state.get("error") else "ok"


builder = StateGraph(WeatherState)
builder.add_node("understand", understand)
builder.add_node("find_place", find_place)
builder.add_node("get_forecast", get_forecast)
builder.add_node("write_advice", write_advice)
builder.add_node("fact_check", fact_check)

builder.add_edge(START, "understand")
builder.add_conditional_edges("understand", ok_or_error, {"ok": "find_place", "error": END})
builder.add_conditional_edges("find_place", ok_or_error, {"ok": "get_forecast", "error": END})
builder.add_conditional_edges("get_forecast", ok_or_error, {"ok": "write_advice", "error": END})
builder.add_edge("write_advice", "fact_check")
builder.add_edge("fact_check", END)

app = builder.compile()



def ask(question: str) -> None:
    state = app.invoke({"question": question})
    if state.get("error"):
        print("!", state["error"])
        return
    print("\n" + state["facts"])               
    if state.get("note"):
        print(state["note"])                  
    print("\n",state["answer"])             
    print("\nWeather data by Open-Meteo.com (CC BY 4.0)")


if __name__ == "__main__":
    while True:
        q = input("\nAsk about the weather (or 'quit'): ").strip()
        if q.lower() in ("quit", "exit", ""):
            break
        ask(q)