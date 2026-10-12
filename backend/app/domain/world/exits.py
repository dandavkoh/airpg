"""Exits (FP-063). Source: `LocationExit.js`, `Location.getDetails` `exits`.

One record per direction, stored once. `bidirectional` means the reverse edge exists
(checked by the state invariants); legacy also had `type` ("two-way"/"one-way"), which
always mirrored `bidirectional` in the 28 saves and is dropped.
"""

from pydantic import BaseModel

from app.domain.fields import Label, Minutes, Name, Text
from app.domain.ids import Id


class Exit(BaseModel):
    id: Id
    from_location_id: Id
    to_location_id: Id
    name: Name
    description: Text = ""
    travel_minutes: Minutes = 0  # 0 = not populated yet (legacy sentinel)
    bidirectional: bool = True
    is_vehicle: bool = False
    vehicle_type: Label | None = None
    image_id: Id | None = None
