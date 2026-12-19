"""Python supplies real fixtures; the small JS file handles movement and focus."""

from pathlib import Path

import streamlit as st


ROOT = Path(__file__).parent
_carousel = st.components.v2.component(
    "nfl.focus_carousel",
    html='<section class="carousel" aria-label="Weekly NFL matchups"></section>',
    css=(ROOT / "carousel.css").read_text(),
    js=(ROOT / "carousel.js").read_text(),
)


def render(games, selected, key):
    def select_game():
        value = st.session_state.get(key, {}).get("selected")
        if value in {game["id"] for game in games}:
            # Callbacks run before the page reruns, so the dropdown and forecast
            # receive the same selection as the carousel in that next render.
            st.session_state["scheduled_game"] = value

    result = _carousel(data={"games": games, "selected": selected},
                       key=key, on_selected_change=select_game)
    return result.selected
