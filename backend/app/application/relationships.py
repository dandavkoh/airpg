"""The relationship graph (FP-145, legacy `relationship-graph.js` `buildElements`): who relates
to whom, in prose, among the characters the player may see. Hidden characters and their edges
stay out; only characters with an edge are nodes. Targets always exist (state invariant)."""

from pydantic import BaseModel

from app.domain.ids import Id
from app.domain.state import GameState


class RelationNode(BaseModel):
    id: Id
    name: str
    image_id: Id | None
    is_player: bool


class Relation(BaseModel):
    source: Id
    target: Id
    label: str


class RelationshipGraph(BaseModel):
    nodes: list[RelationNode]
    edges: list[Relation]


def relationship_graph(state: GameState) -> RelationshipGraph:
    visible = {i: a for i, a in state.actors.items() if not a.hidden_from_player}
    edges = [
        Relation(source=i, target=target, label=label)
        for i, actor in visible.items()
        for target, label in actor.relationships.items()
        if target in visible
    ]
    linked = {e.source for e in edges} | {e.target for e in edges}
    nodes = [
        RelationNode(id=i, name=a.name, image_id=a.image_id, is_player=i == state.player_id)
        for i, a in visible.items()
        if i in linked
    ]
    return RelationshipGraph(nodes=nodes, edges=edges)
