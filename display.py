import math
import streamlit as st
import plotly.graph_objects as go
from itinerary_engine import Itinerary, DayPlan
from routing import decode_polyline, TRANSPORT_COLOR, TRANSPORT_LABEL


def _bounds_to_zoom_center(coords: list) -> tuple[dict, int]:
    lats = [c[0] for c in coords]
    lons = [c[1] for c in coords]
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)
    center = {"lat": (min_lat + max_lat) / 2, "lon": (min_lon + max_lon) / 2}
    max_span = max(max_lat - min_lat, max_lon - min_lon)
    if max_span < 0.001:
        zoom = 15
    else:
        zoom = math.floor(math.log2(360 / max_span)) - 1
    return center, max(1, min(zoom, 16))


def render_overview_map(destinations_with_coords: list[dict], route_segments: list[dict]) -> go.Figure | None:
    """City-level overview map for multi-stop trips."""
    valid = [d for d in destinations_with_coords if d["lat"] is not None]
    if not valid:
        return None

    fig = go.Figure()

    for seg in route_segments:
        if seg.get("geometry") and not seg.get("error"):
            points = decode_polyline(seg["geometry"])
            fig.add_trace(go.Scattermap(
                lat=[p[0] for p in points],
                lon=[p[1] for p in points],
                mode="lines",
                line=dict(color="#2563EB", width=3),
                hoverinfo="skip",
                showlegend=False,
            ))

    for i, dest in enumerate(valid, start=1):
        fig.add_trace(go.Scattermap(
            lat=[dest["lat"]],
            lon=[dest["lon"]],
            mode="markers+text",
            marker=dict(size=16, color="#2563EB"),
            text=[str(i)],
            textfont=dict(color="white", size=11),
            textposition="middle center",
            hovertemplate=f"<b>{dest['name']}</b><extra></extra>",
            showlegend=False,
        ))

    center, zoom = _bounds_to_zoom_center([(d["lat"], d["lon"]) for d in valid])
    fig.update_layout(
        map=dict(style="open-street-map", center=center, zoom=zoom),
        margin=dict(l=0, r=0, t=0, b=0),
        height=350,
    )
    return fig


def render_day_map(day: DayPlan, day_routes: dict) -> go.Figure | None:
    """Activity-level route map for a single day."""
    if not day_routes:
        return None

    slots = day_routes["slots"]
    segments = day_routes["segments"]
    valid_slots = [s for s in slots if s.get("lat") is not None]
    if not valid_slots:
        return None

    fig = go.Figure()
    slot_colors = ["#dc2626", "#d97706", "#7c3aed"]

    for seg in segments:
        if seg.get("geometry") and not seg.get("error"):
            transport = seg.get("transport", "drive")
            color = TRANSPORT_COLOR.get(transport, "#2563EB")
            label = TRANSPORT_LABEL.get(transport, "🚗 Drive")
            dist = seg.get("distance_km")
            mins = seg.get("duration_mins")
            points = decode_polyline(seg["geometry"])
            hover = label + (f" — {dist} km, ~{mins} min" if dist is not None else "")
            fig.add_trace(go.Scattermap(
                lat=[p[0] for p in points],
                lon=[p[1] for p in points],
                mode="lines",
                line=dict(color=color, width=4),
                hovertemplate=hover + "<extra></extra>",
                name=label,
                showlegend=True,
            ))

    for i, slot in enumerate(slots):
        if slot.get("lat") is None:
            continue
        fig.add_trace(go.Scattermap(
            lat=[slot["lat"]],
            lon=[slot["lon"]],
            mode="markers+text",
            marker=dict(size=16, color=slot_colors[i]),
            text=[slot["emoji"]],
            textposition="middle center",
            hovertemplate=(
                f"<b>{slot['emoji']} {slot['label']}</b><br>"
                f"{slot['activity']}<br>"
                f"<i>{slot['name']}</i><extra></extra>"
            ),
            name=f"{slot['emoji']} {slot['label']}",
            showlegend=True,
        ))

    center, zoom = _bounds_to_zoom_center([(s["lat"], s["lon"]) for s in valid_slots])
    fig.update_layout(
        map=dict(style="open-street-map", center=center, zoom=zoom),
        margin=dict(l=0, r=0, t=0, b=0),
        legend=dict(
            orientation="h", yanchor="bottom", y=0.01,
            xanchor="left", x=0.01,
            bgcolor="rgba(255,255,255,0.8)",
            font=dict(size=11),
        ),
        height=380,
    )
    return fig


def render_itinerary(
    itinerary: Itinerary,
    destinations_with_coords: list[dict],
    route_segments: list[dict],
    day_routes_cache: dict,
    pace: str = "Moderate",
) -> None:
    city_to_idx = {d["name"].strip().lower(): i for i, d in enumerate(destinations_with_coords)}
    prev_city = None

    for day in itinerary.days:
        day_city_lower = day.city.strip().lower()
        current_idx = city_to_idx.get(day_city_lower)

        # Inter-city drive info between city transitions
        if prev_city is not None and day_city_lower != prev_city:
            prev_idx = city_to_idx.get(prev_city)
            if prev_idx is not None and current_idx is not None:
                for ri in range(len(route_segments)):
                    if ri == prev_idx:
                        seg = route_segments[ri]
                        if not seg.get("error") and seg.get("distance_km") is not None:
                            st.info(
                                f"🚗 Drive: {seg['distance_km']} km, approx {seg['duration_mins']} mins "
                                f"({destinations_with_coords[prev_idx]['name']} → {day.city})"
                            )
                        break

        with st.expander(f"Day {day.day_number} — {day.city}", expanded=(day.day_number == 1)):
            text_col, map_col = st.columns([1, 1])

            with text_col:
                transport_ma = getattr(day, "morning_to_afternoon_transport", "drive")
                transport_ae = getattr(day, "afternoon_to_evening_transport", "drive")

                if pace == "Relaxed":
                    # Only the main activity; afternoon/evening are rest
                    st.markdown(f"🌿 **Activity** — {day.morning_activity}")
                    st.caption(f"📍 {day.morning_location}")
                    st.markdown(f"💤 **Afternoon** — {day.afternoon_activity}")
                    st.markdown(f"🍽️ **Evening** — {day.evening_activity}")
                    st.caption(f"📍 {day.evening_location}")

                elif pace == "Action-Packed":
                    # Three sequential blocks, no time-of-day framing
                    st.markdown(f"⚡ **Block 1** — {day.morning_activity}")
                    st.caption(f"📍 {day.morning_location}")
                    st.markdown(
                        f"<span style='color:#6b7280;font-size:0.85em'>"
                        f"{TRANSPORT_LABEL.get(transport_ma, '🚗 Drive')}</span>",
                        unsafe_allow_html=True,
                    )
                    st.markdown(f"⚡ **Block 2** — {day.afternoon_activity}")
                    st.caption(f"📍 {day.afternoon_location}")
                    st.markdown(
                        f"<span style='color:#6b7280;font-size:0.85em'>"
                        f"{TRANSPORT_LABEL.get(transport_ae, '🚗 Drive')}</span>",
                        unsafe_allow_html=True,
                    )
                    st.markdown(f"⚡ **Block 3** — {day.evening_activity}")
                    st.caption(f"📍 {day.evening_location}")

                else:  # Moderate
                    st.markdown(f"🌅 **Morning** — {day.morning_activity}")
                    st.caption(f"📍 {day.morning_location}")
                    st.markdown(
                        f"<span style='color:#6b7280;font-size:0.85em'>"
                        f"{TRANSPORT_LABEL.get(transport_ma, '🚗 Drive')} to afternoon</span>",
                        unsafe_allow_html=True,
                    )
                    st.markdown(f"☀️ **Afternoon** — {day.afternoon_activity}")
                    st.caption(f"📍 {day.afternoon_location}")
                    st.markdown(
                        f"<span style='color:#6b7280;font-size:0.85em'>"
                        f"{TRANSPORT_LABEL.get(transport_ae, '🚗 Drive')} to evening</span>",
                        unsafe_allow_html=True,
                    )
                    st.markdown(f"🌙 **Evening** — {day.evening_activity}")
                    st.caption(f"📍 {day.evening_location}")

                st.caption(f"*{day.persona_match_note}*")

            with map_col:
                day_routes = day_routes_cache.get(day.day_number)
                fig = render_day_map(day, day_routes)
                if fig:
                    st.plotly_chart(fig, use_container_width=True, key=f"day_map_{day.day_number}")
                else:
                    st.info("Map unavailable for this day.")

        prev_city = day_city_lower

    st.markdown("---")
    st.markdown("### Trip Summary")
    st.write(itinerary.trip_summary)
    st.markdown("### Transportation Notes")
    st.write(itinerary.transportation_notes)
