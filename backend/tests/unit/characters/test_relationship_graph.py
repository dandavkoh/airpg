"""The relationship graph (FP-145, legacy `relationship-graph.js` `buildElements`)."""

import pytest

from app.application.relationships import relationship_graph
from tests.factories import _actor, small_state


@pytest.mark.feature("FP-145")
def test_the_graph_shows_relationships_between_visible_characters_only() -> None:
    state = small_state()
    state.actors["ghost"] = _actor("ghost", "Ghost", hidden_from_player=True)
    state.actors["loner"] = _actor("loner", "Loner")
    state.actors["hero"].relationships = {"ghost": "haunted by", "mira": "trusts"}
    state.actors["ghost"].relationships = {"mira": "watches"}

    graph = relationship_graph(state)

    edges = {(e.source, e.target, e.label) for e in graph.edges}
    assert edges == {("hero", "mira", "trusts"), ("mira", "hero", "friendly cook")}
    nodes = {n.id: n for n in graph.nodes}
    assert set(nodes) == {"hero", "mira"}  # no hidden character, nobody without a relationship
    assert nodes["hero"].is_player and not nodes["mira"].is_player
