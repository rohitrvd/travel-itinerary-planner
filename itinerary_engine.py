import os
import json
from typing import List
from pydantic import BaseModel, ValidationError
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()


class DayPlan(BaseModel):
    day_number: int
    city: str
    morning_activity: str
    morning_location: str
    morning_lat: float
    morning_lon: float
    afternoon_activity: str
    afternoon_location: str
    afternoon_lat: float
    afternoon_lon: float
    evening_activity: str
    evening_location: str
    evening_lat: float
    evening_lon: float
    morning_to_afternoon_transport: str
    afternoon_to_evening_transport: str
    persona_match_note: str


class Itinerary(BaseModel):
    days: List[DayPlan]
    trip_summary: str
    transportation_notes: str


SYSTEM_PROMPT = """You are a travel itinerary expert. Generate a detailed travel itinerary as a JSON object.

CRITICAL RULES:
- Return ONLY a valid JSON object. No markdown code fences, no prose, no explanation.
- The JSON must exactly match this schema:
  {
    "days": [
      {
        "day_number": <int>,
        "city": <string>,
        "morning_activity": <string, description of the activity>,
        "morning_location": <string, specific place name e.g. "Senso-ji Temple, Tokyo, Japan">,
        "morning_lat": <float, accurate latitude of morning_location>,
        "morning_lon": <float, accurate longitude of morning_location>,
        "afternoon_activity": <string, description of the activity>,
        "afternoon_location": <string, specific place name>,
        "afternoon_lat": <float, accurate latitude of afternoon_location>,
        "afternoon_lon": <float, accurate longitude of afternoon_location>,
        "evening_activity": <string, description of the activity>,
        "evening_location": <string, specific place name>,
        "evening_lat": <float, accurate latitude of evening_location>,
        "evening_lon": <float, accurate longitude of evening_location>,
        "morning_to_afternoon_transport": <string, one of: "walk", "drive", "bus", "taxi">,
        "afternoon_to_evening_transport": <string, one of: "walk", "drive", "bus", "taxi">,
        "persona_match_note": <string, 1 sentence explaining why this suits the group>
      }
    ],
    "trip_summary": <string>,
    "transportation_notes": <string>
  }
- morning_lat/lon, afternoon_lat/lon, evening_lat/lon MUST be the accurate real-world coordinates
  of the specific named place. Do NOT use the city centre coordinates for all three —
  each location must have its own distinct, correct coordinates.
- morning_location, afternoon_location, evening_location must be SPECIFIC named places
  (landmark, restaurant, museum, park, hotel). Include city and country in the name.
- morning_to_afternoon_transport and afternoon_to_evening_transport must reflect realistic
  local transport: prefer "walk" for <1km, "bus" for urban transit, "drive"/"taxi" for longer distances.
- The number of day objects must exactly match the requested duration.
- Tailor ALL activities to the group persona and activity vibes specified.
- Pace rules — follow these STRICTLY:
  * Relaxed: 1-2 activities for the whole day. Use morning_activity for the single main activity.
    Set afternoon_activity to "Free time — rest, swim, or explore at leisure" and
    evening_activity to "Relaxed dinner and early evening wind-down". Choose calm, unhurried experiences.
  * Moderate: 4-5 activities across the day. Pack morning_activity with 2 activities,
    afternoon_activity with 2 activities, and evening_activity with 1 activity.
    Describe each as a sequence, e.g. "Visit X, then head to Y for lunch".
  * Action-Packed: Full day of back-to-back activities — do NOT label by time of day.
    Use morning_activity, afternoon_activity, evening_activity as sequential activity blocks
    (Block 1, Block 2, Block 3). Each block contains 2-3 activities with no downtime.
    Start early (e.g. 6am) and finish late. Maximise variety and cover as much as possible.
- persona_match_note must explicitly reference the group type.
- ICONIC FULL-DAY EXPERIENCES: If a destination has a world-famous multi-stop scenic route or
  all-day experience (e.g. Road to Hana in Maui, Great Ocean Road in Australia, Route 66,
  Amalfi Coast Drive, Norwegian Fjords cruise), dedicate an ENTIRE day to it.
  Use the route's start point as morning_location, a key mid-point as afternoon_location,
  and the route's endpoint or a highlight as evening_location. Describe the full journey
  across all three slots — do NOT compress it into one slot or treat it as a half-day activity.
"""


def generate_itinerary(
    trip_type: str,
    destinations: list[str],
    duration: int,
    group_persona: str,
    activity_vibe: list[str],
    pace: str,
    city_day_map: dict[str, int],
    api_key: str = None,
) -> tuple[Itinerary, str]:
    resolved_key = api_key or os.environ.get("GOOGLE_API_KEY")
    if not resolved_key or resolved_key == "your_key_here":
        raise ValueError("No Google API key found. Set GOOGLE_API_KEY in .env or enter it in the sidebar.")

    city_table = "\n".join(f"  - {city}: {days} day(s)" for city, days in city_day_map.items())
    vibe_str = ", ".join(activity_vibe)

    user_prompt = f"""Plan a {duration}-day {trip_type.lower()} for: {group_persona}

Destinations and day allocation:
{city_table}

Activity vibes: {vibe_str}
Pace: {pace}

Generate exactly {duration} day objects (day_number 1 through {duration}).
Assign cities to days according to the allocation above.
Return only the JSON object."""

    try:
        genai.configure(api_key=resolved_key)
        model = genai.GenerativeModel(
            model_name="gemini-2.5-flash",
            system_instruction=SYSTEM_PROMPT,
        )
        response = model.generate_content(
            user_prompt,
            generation_config=genai.GenerationConfig(max_output_tokens=16000),
        )
    except Exception as e:
        err = str(e)
        if "API_KEY_INVALID" in err or ("invalid" in err.lower() and "key" in err.lower()):
            raise ValueError("Invalid Google API key. Please check your key and try again.")
        if "quota" in err.lower() or "rate" in err.lower():
            raise ValueError("Rate limit reached. Please wait a moment and try again.")
        raise ValueError(f"Gemini API error: {e}")

    raw_text = response.text.strip()

    if raw_text.startswith("```"):
        lines = raw_text.splitlines()
        raw_text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as e:
        raise ValueError(f"Gemini returned invalid JSON: {e}\n\nRaw response:\n{raw_text[:500]}")

    try:
        itinerary = Itinerary.model_validate(data)
    except ValidationError as e:
        raise ValueError(f"Response didn't match expected schema: {e}")

    if len(itinerary.days) != duration:
        raise ValueError(
            f"Gemini returned {len(itinerary.days)} days but {duration} were requested. Please try again."
        )

    return itinerary, raw_text
