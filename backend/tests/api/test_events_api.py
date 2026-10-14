"""Scheduled events through turns and moves (FP-072): EVENT-5 and the call budget."""

import pytest

from app.ai.budget import Budget
from tests import scripts
from tests.api.test_turns import MakeApp, merge, play, started, state
from tests.integration.test_events import resolution

pytestmark = pytest.mark.anyio
SCHEDULE = {
    "type": "schedule_event",
    "event": "Hedda rings the harvest bell.",
    "location_id": "village-green",
    "in_minutes": 3,
}


@pytest.mark.feature("FP-072")
async def test_event5_an_action_that_crosses_a_local_event_resolves_it_in_the_same_turn(
    make_app: MakeApp,
) -> None:
    """EVENT-5, adapted: the event is told right after the action (its own visible entry)
    instead of being folded into the action's prose; see roadmap B6."""
    app, http, cid, fake = await started(
        make_app,
        scripts.turn(
            "Hedda mentions the bell.", scripts.intent(minutes=1), scripts.changes(SCHEDULE)
        ),
        scripts.turn("You stack hay for a while.", scripts.intent(minutes=5)),
        {"scheduled_event": [resolution(True, "The harvest bell clangs.", summary="Bell rung.")]},
    )
    first, _ = await play(http, cid, "I chat with Hedda.", "t1")
    assert [a["change"]["type"] for a in first["applied"]] == ["schedule_event", "time_passed"]
    (event,) = state(app, cid).scheduled_events.values()
    turn, events = await play(http, cid, "I stack hay.", "t2")
    assert turn["status"] == "completed"
    assert [(e["event_id"], e["outcome"]) for e in turn["events"]] == [(event.id, "resolved")]
    assert [c["purpose"] for c in turn["ai_calls"]] == [
        "intent",
        "narration",
        "extraction",
        "scheduled_event",
    ]
    kinds = [h.kind for h in state(app, cid).history[-4:]]
    assert kinds == ["player-input", "player-action", "scheduled-event", "scheduled-event-prose"]
    listed = (await http.get(f"/api/v1/campaigns/{cid}/scheduled-events")).json()
    assert [(e["id"], e["status"]) for e in listed] == [(event.id, "resolved")]
    fake.assert_consumed()


@pytest.mark.feature("FP-072")
@pytest.mark.feature("TI-10")
async def test_events_never_exceed_the_turn_budget(make_app: MakeApp) -> None:
    budget = Budget(max_calls_per_turn=3, background_enabled=False)
    app, http, cid, _ = await started(
        make_app,
        merge(
            scripts.turn(
                "Hedda mentions the bell.", scripts.intent(minutes=1), scripts.changes(SCHEDULE)
            ),
            scripts.turn("You wait.", scripts.intent(minutes=5)),
        ),
        budget=budget,
    )
    await play(http, cid, "I chat with Hedda.", "t1")
    turn, _ = await play(http, cid, "I wait.", "t2")
    assert turn["status"] == "completed" and len(turn["ai_calls"]) == 3
    assert [e["outcome"] for e in turn["events"]] == ["postponed"]
    (event,) = state(app, cid).scheduled_events.values()
    assert event.status == "pending"  # it waits for the next advance


@pytest.mark.feature("FP-072")
async def test_events_due_during_travel_resolve_offscreen_on_arrival(make_app: MakeApp) -> None:
    from tests.api.test_campaigns import exit_to, move

    app, http, cid, _ = await started(
        make_app,
        scripts.turn(
            "Hedda mentions the bell.", scripts.intent(minutes=1), scripts.changes(SCHEDULE)
        ),
        {"generation": [scripts.dumps(scripts.details("Mill Keeper"))]},
        {"scheduled_event": [resolution(True, "not shown", summary="Bell rung offscreen.")]},
        scripts.memories(),
    )
    await play(http, cid, "I chat with Hedda.", "t1")
    response = await move(http, cid, exit_to(app, cid, "old-mill"))
    assert response.status_code == 200, response.text
    last = state(app, cid).history[-1]
    assert (last.kind, last.content, last.location_id) == (
        "scheduled-event",
        "Bell rung offscreen.",
        "village-green",
    )
