# AI Travel Itinerary Planner

Generate personalised daily travel itineraries for single destinations or multi-stop road trips. Each day includes tailored activities, driving directions between stops, and an interactive route map — all powered by Google Gemini.

## Features

- **Single destination or multi-stop road trip** planning
- **Group persona support** — Solo Backpacker, Family with Young Kids, Married Couple, Senior Travellers, and more
- **Activity vibes** — Nature, Museums, Fine Dining, Adventure, Relaxation, Nightlife, Shopping
- **Three pace modes:**
  - Relaxed — 1–2 activities per day with free time
  - Moderate — 4–5 activities spread across morning, afternoon, evening
  - Action-Packed — back-to-back full-day activity blocks
- **Per-day interactive route maps** (Plotly + OpenStreetMap) shown inline alongside each day's itinerary
- **Driving logistics** — distance and time between activity locations via OSRM (free, no key required)
- **Iconic full-day experiences** — Road to Hana, Great Ocean Road, etc. are automatically given a dedicated day
- **Geocoding fallback chain** — Photon → Nominatim → Overpass API → city centre

## Tech Stack

| Component | Technology |
|---|---|
| UI | Python 3.11 + Streamlit |
| AI | Google Gemini 2.5 Flash |
| Maps | Plotly + OpenStreetMap |
| Routing | OSRM public API (free) |
| Geocoding | Photon, Nominatim (geopy), Overpass API |
| Validation | Pydantic v2 |

## Setup

### 1. Clone the repository
```cmd
git clone https://github.com/<your-username>/travel-itinerary-planner.git
cd travel-itinerary-planner
```

### 2. Create and activate a virtual environment (Python 3.11)
```cmd
py -3.11 -m venv venv
venv\Scripts\activate
```

### 3. Install dependencies
```cmd
pip install -r requirements.txt
```

### 4. Add your Google API key
Create a `.env` file in the project root:
```
GOOGLE_API_KEY=your_gemini_api_key_here
```

Get a free API key at: https://aistudio.google.com/apikey

Alternatively, enter the key directly in the app sidebar at runtime — no `.env` file needed.

### 5. Run the app
```cmd
streamlit run app.py
```

Opens at http://localhost:8501

## Usage

1. Select **Trip Type** — Single Destination or Multi-Stop Road Trip
2. Enter your **destination(s)**, separated by commas for road trips (e.g. `Paris, Lyon, Nice`)
3. Set **duration**, **group persona**, **activity vibes**, and **pace**
4. Click **Generate Itinerary**
5. Each day expands to show activities on the left and a route map on the right
6. For road trips, a full **Route Overview** map is shown at the top

## Notes

- **Routing** uses the [OSRM public demo server](http://router.project-osrm.org) — free, no API key required. For high-volume or production use, consider self-hosting OSRM.
- **Gemini coordinates** — activity locations are geocoded by Gemini directly in the JSON response, eliminating reliance on external geocoders for accuracy.
- **`.env` is excluded from git** via `.gitignore` — never commit your API key.
