# AI Travel Itinerary Planner

Generate custom daily itineraries for single destinations or multi-stop road trips, tailored to your group and activity preferences. Includes driving logistics and an interactive map.

## Features
- Single destination or multi-stop road trip planning
- Personalised activities based on group persona and vibes
- Three pace settings: Relaxed, Moderate, Action-Packed
- Interactive Folium map with numbered markers and route polylines
- Driving distance and time between stops (via OSRM)
- Powered by Claude claude-sonnet-4-5 (Anthropic)

## Setup

### 1. Clone / download the project

### 2. Create and activate a virtual environment (Python 3.11)
```cmd
cd C:\Users\rohit\Documents\travel-planner\travel-itinerary-planner
py -3.11 -m venv venv
venv\Scripts\activate
```

### 3. Install dependencies
```cmd
pip install -r requirements.txt
```

### 4. Add your Anthropic API key
Edit `.env`:
```
ANTHROPIC_API_KEY=sk-ant-...your-key-here...
```

Get a key at: https://console.anthropic.com/

Alternatively, enter the key directly in the app sidebar at runtime.

### 5. Run the app
```cmd
streamlit run app.py
```

Opens at http://localhost:8501

## Routing
Driving routes use the [OSRM public demo server](http://router.project-osrm.org) — free, no API key required. For production use, consider self-hosting OSRM or switching to a paid routing provider.

## Security
- Never commit your `.env` file. Add it to `.gitignore`:
  ```
  .env
  venv/
  __pycache__/
  ```
