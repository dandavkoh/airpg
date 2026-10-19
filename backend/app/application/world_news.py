"""What the player knows of the living world (NF-14, FP-028, S42): comings and goings seen where
the player was, the `while-away` reports on returning to a place, and the offscreen events
those reports tell of. An offscreen event nobody told the player of stays unknown. Whereabouts
are the last sightings (`Actor.last_seen`), not where characters really are."""

from pydantic import BaseModel, Field

from app.domain.ids import Id
from app.domain.state import GameState
from app.domain.story.history import HistoryEntry
from app.domain.world.living import WhileAway
from app.domain.world.time import GameTime

WITNESSED = {"npc-arrived", "npc-departed", "while-away"}
DEFAULT_LIMIT = 50


class NewsItem(BaseModel):
    entry: HistoryEntry
    heard: bool = Field(description="Told by a while-away report, not seen by the player.")


class Whereabout(BaseModel):
    actor_id: Id
    name: str
    location_id: Id
    location_name: str
    time: GameTime = Field(description="When the player last saw the character there.")
    here: bool = Field(description="At the player's place now.")


class WorldNews(BaseModel):
    items: list[NewsItem] = Field(description="Newest first.")
    whereabouts: list[Whereabout]
    names: dict[Id, str] = Field(
        description="Names of the characters and places the items refer to by id."
    )


def _reports(state: GameState) -> list[WhileAway]:
    return [
        WhileAway.model_validate_json(h.content) for h in state.history if h.kind == "while-away"
    ]


def world_news(state: GameState, limit: int = DEFAULT_LIMIT) -> WorldNews:
    told = {i for report in _reports(state) for i in report.entry_ids}
    known = [
        NewsItem(entry=h, heard=h.id in told)
        for h in state.history
        if h.kind in WITNESSED or h.id in told
    ]
    known.sort(key=lambda item: item.entry.time.total_minutes if item.entry.time else -1)
    items = list(reversed(known))[:limit]
    player = state.actors[state.player_id]
    whereabouts = sorted(
        (
            Whereabout(
                actor_id=a.id,
                name=a.name,
                location_id=a.last_seen.location_id,
                location_name=state.locations[a.last_seen.location_id].name,
                time=a.last_seen.time,
                here=a.location_id == player.location_id,
            )
            for a in state.actors.values()
            if a.is_npc
            and not a.hidden_from_player
            and a.last_seen is not None
            and a.last_seen.location_id in state.locations
        ),
        key=lambda w: w.name.lower(),
    )
    ids = {i for report in _reports(state) for i in (*report.left, *report.arrived)}
    places = {item.entry.location_id for item in items if item.entry.location_id}
    names = {i: state.actors[i].name for i in ids if i in state.actors}
    names |= {i: state.locations[i].name for i in places if i in state.locations}
    return WorldNews(items=items, whereabouts=whereabouts, names=names)
