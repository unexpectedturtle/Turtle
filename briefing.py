"""
briefing.py - "good morning": the time, your reminders, the battery and the weather.

Weather comes from Open-Meteo (free, no key). It is only asked for after you tell Turtle your
city ("my city is London", or in Settings), and the city name is all that is sent.
"""

import datetime as dt

import requests

import agenda
import config
import memory
import online
import pc
import todo

SKY = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "foggy", 48: "foggy", 51: "drizzly",
       53: "drizzly", 55: "drizzly", 61: "light rain", 63: "rainy", 65: "heavy rain", 71: "light snow",
       73: "snowy", 75: "heavy snow", 80: "showery", 81: "showery", 82: "heavy showers", 95: "stormy",
       56: "drizzly and icy", 57: "drizzly and icy", 66: "icy with rain", 67: "icy with rain", 77: "snowy", 85: "snowy", 86: "snowy", 96: "stormy", 99: "stormy"}


def weather() -> str:
    city = config.WEATHER_CITY.strip()
    if not city:
        return ""
    try:
        return online.within(config.ONLINE_SECONDS, _ask_weather, city)
    except Exception:
        return "I couldn't get the weather."


def _ask_weather(city) -> str:
    place = requests.get("https://geocoding-api.open-meteo.com/v1/search",
                         params={"name": city, "count": 1}, timeout=4).json()["results"][0]
    data = requests.get("https://api.open-meteo.com/v1/forecast", timeout=4, params={
        "latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto",
        "current": "temperature_2m,weather_code", "forecast_days": 1,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max"}).json()
    now, day = data["current"], data["daily"]
    text = (f"In {city} it's {round(now['temperature_2m'])} degrees and "
            f"{SKY.get(now['weather_code'], 'mixed')}, with a high of {round(day['temperature_2m_max'][0])} "
            f"and a low of {round(day['temperature_2m_min'][0])}.")
    rain = day["precipitation_probability_max"][0]
    return text + (f" There's a {rain} percent chance of rain." if rain and rain >= 40 else "")


def text(reminders) -> str:
    now = dt.datetime.now()
    part = "Good morning" if 5 <= now.hour < 12 else "Good afternoon" if 12 <= now.hour < 18 else "Good evening"
    name = memory.name()
    tasks = len(todo.open_tasks())
    today = [r for r in reminders.items if dt.datetime.fromtimestamp(r["due"]).date() == now.date()]
    listed = ", ".join(f"{r['text']} at {dt.datetime.fromtimestamp(r['due']):%I:%M %p}".replace(" at 0", " at ")
                       for r in today[:4]) + (f", and {len(today) - 4} more" if len(today) > 4 else "")
    parts = [f"{part}{', ' + name if name else ''}.",
             f"It's {now:%A}, {now.day} {now:%B}, {now.strftime('%I:%M %p').lstrip('0')}.",
             f"Today you have: {listed}." if today else "You have no reminders today.",
             agenda.read(now.date()) if agenda.on_day(now.date()) else "",
             f"There {'is one thing' if tasks == 1 else f'are {tasks} things'} on your to-do list." if tasks else "",
             weather(), pc.battery()]
    return " ".join(p for p in parts if p)
