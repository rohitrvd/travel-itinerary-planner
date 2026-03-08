import os
import streamlit as st
from dotenv import load_dotenv

from itinerary_engine import generate_itinerary
from routing import geocode_destinations, get_route_segment, get_day_routes
from display import render_overview_map, render_itinerary

load_dotenv()

st.set_page_config(page_title="AI Travel Itinerary Planner", page_icon="✈️", layout="wide")

st.markdown("""
<style>
/* Generate Itinerary button — green */
[data-testid="stBaseButton-primary"] {
    background-color: #16a34a !important;
    border-color: #16a34a !important;
    color: white !important;
}
[data-testid="stBaseButton-primary"]:hover {
    background-color: #15803d !important;
    border-color: #15803d !important;
}

/* Multiselect selected tags — gray */
[data-testid="stMultiSelect"] [data-baseweb="tag"] {
    background-color: #6b7280 !important;
}
</style>
""", unsafe_allow_html=True)

st.title("✈️ AI Travel Itinerary Planner")
st.caption("Generate personalised daily itineraries with driving logistics and an interactive map.")

# --- Constants ---
GROUP_PERSONAS = [
    "Solo Backpacker",
    "Couple (Romantic Getaway)",
    "Married Couple",
    "Family with Young Kids",
    "Family with Teenagers",
    "Friend Group (20s)",
    "Friend Group (30s–40s)",
    "Senior Travellers",
    "Family with Senior Citizens",
    "Business Traveller",
]

ACTIVITY_VIBES = [
    "Nature & Outdoors",
    "Museums & Culture",
    "Fine Dining & Food",
    "Adventure & Sports",
    "Relaxation & Wellness",
    "Nightlife & Entertainment",
    "Shopping & Markets",
]


def distribute_days(destinations: list[str], total_days: int) -> dict[str, int]:
    n = len(destinations)
    base = total_days // n
    remainder = total_days % n
    result = {}
    for i, dest in enumerate(destinations):
        result[dest] = base + (1 if i < remainder else 0)
    return result


# --- Sidebar ---
with st.sidebar:
    st.header("Trip Settings")

    trip_type = st.radio("Trip Type", ["Single Destination", "Multi-Stop Road Trip"])

    dest_input = st.text_input(
        "Destination(s)",
        placeholder="e.g. Paris, Lyon, Nice" if trip_type == "Multi-Stop Road Trip" else "e.g. Tokyo",
        help="Separate multiple destinations with commas.",
    )

    duration = st.number_input("Duration (days)", min_value=1, max_value=30, value=5)

    group_persona = st.selectbox("Group Persona", GROUP_PERSONAS)

    activity_vibe = st.multiselect(
        "Activity Vibe",
        ACTIVITY_VIBES,
        default=["Museums & Culture", "Nature & Outdoors"],
    )

    pace = st.selectbox("Pace", ["Relaxed", "Moderate", "Action-Packed"], index=1)

    st.divider()

    if st.button("🗑️ Clear route cache", help="Force re-fetch of activity routes"):
        st.session_state.day_routes_cache = {}
        st.rerun()

    # API key fallback
    env_key = os.environ.get("GOOGLE_API_KEY", "")
    if not env_key or env_key == "your_key_here":
        api_key_input = st.text_input(
            "Google API Key",
            type="password",
            help="Enter your Gemini API key here or add it to the .env file.",
        )
    else:
        api_key_input = ""
        st.success("API key loaded from .env")

    generate_btn = st.button("Generate Itinerary", type="primary", use_container_width=True)

# --- Session state init ---
if "result" not in st.session_state:
    st.session_state.result = None
if "day_routes_cache" not in st.session_state:
    st.session_state.day_routes_cache = {}

# --- Main content ---
if generate_btn:
    errors = []

    raw_key = api_key_input.strip() or env_key
    if not raw_key or raw_key == "your_key_here":
        errors.append("Please provide a Google API key.")
    if not dest_input.strip():
        errors.append("Please enter at least one destination.")
    if not activity_vibe:
        errors.append("Please select at least one activity vibe.")

    destinations = [d.strip() for d in dest_input.split(",") if d.strip()]
    if trip_type == "Single Destination" and len(destinations) > 1:
        st.warning("Single Destination mode selected — using only the first destination.")
        destinations = destinations[:1]

    if errors:
        for err in errors:
            st.error(err)
        st.stop()

    city_day_map = distribute_days(destinations, int(duration))

    # Step 1: Geocode cities
    with st.spinner("Geocoding destinations..."):
        destinations_with_coords = geocode_destinations(destinations)

    # Step 2: Inter-city routing (multi-stop only)
    route_segments = []
    if trip_type == "Multi-Stop Road Trip" and len(destinations) > 1:
        valid_coords = [d for d in destinations_with_coords if d["lat"] is not None]
        with st.spinner("Fetching inter-city routes..."):
            for i in range(len(valid_coords) - 1):
                c1 = (valid_coords[i]["lat"], valid_coords[i]["lon"])
                c2 = (valid_coords[i + 1]["lat"], valid_coords[i + 1]["lon"])
                route_segments.append(get_route_segment(c1, c2))

    # Step 3: Generate itinerary
    with st.spinner("Generating your itinerary with Gemini..."):
        try:
            itinerary, _ = generate_itinerary(
                trip_type=trip_type,
                destinations=destinations,
                duration=int(duration),
                group_persona=group_persona,
                activity_vibe=activity_vibe,
                pace=pace,
                city_day_map=city_day_map,
                api_key=raw_key if api_key_input.strip() else None,
            )
        except ValueError as e:
            st.error(f"❌ {e}")
            st.stop()

    # Step 4: Pre-fetch activity routes for every day
    day_routes_cache = {}
    progress = st.progress(0, text="Fetching activity routes for each day...")
    for i, day in enumerate(itinerary.days):
        progress.progress((i + 1) / len(itinerary.days),
                          text=f"Fetching routes — Day {day.day_number} ({day.city})...")
        day_routes_cache[day.day_number] = get_day_routes(day)
    progress.empty()

    st.session_state.day_routes_cache = day_routes_cache
    st.session_state.result = {
        "itinerary": itinerary,
        "destinations_with_coords": destinations_with_coords,
        "route_segments": route_segments,
        "duration": int(duration),
        "city_day_map": city_day_map,
        "pace": pace,
    }

# --- Render results ---
if st.session_state.result:
    r = st.session_state.result
    itinerary = r["itinerary"]
    destinations_with_coords = r["destinations_with_coords"]
    route_segments = r["route_segments"]

    for dest in destinations_with_coords:
        if dest["error"]:
            st.warning(f"⚠️ Could not geocode '{dest['name']}': {dest['error']}.")

    if len(r["city_day_map"]) > 1:
        dist_str = " | ".join(f"{city}: {days}d" for city, days in r["city_day_map"].items())
        st.info(f"Day distribution: {dist_str}")

    st.success(f"Itinerary generated — {r['duration']} days, {len(destinations_with_coords)} destination(s).")

    # City overview map (multi-stop trips)
    if len(destinations_with_coords) > 1:
        with st.expander("🗺️ Full Route Overview", expanded=True):
            fmap = render_overview_map(destinations_with_coords, route_segments)
            if fmap:
                st.plotly_chart(fmap, use_container_width=True)

    # Per-day itinerary with inline maps
    render_itinerary(itinerary, destinations_with_coords, route_segments,
                     st.session_state.day_routes_cache, r.get("pace", "Moderate"))

else:
    st.info("Configure your trip in the sidebar and click **Generate Itinerary** to begin.")
