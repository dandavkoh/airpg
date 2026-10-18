"""World profile, legacy "setting" (FP-076, NF-12, FP-180). Source: `SettingInfo.js`,
`setting.json`, `mods/modules` presets (`legacy/docs/mods/modules.md`).

A campaign keeps a snapshot of the profile it was started with. Prompt-tuning fields are
plain text in the campaign language; the code never parses them.
"""

from pydantic import BaseModel, Field

from app.domain.characters.spec import CharacterSpec
from app.domain.fields import Label, Language, Level, LongText, Name, Text
from app.domain.ids import Id
from app.domain.story.factions import Faction
from app.domain.world.calendar import Calendar
from app.domain.world.time import GameTime


class ModuleSlotType(BaseModel):
    """Socket vocabulary for item modules (FP-180); legacy presets Module/Crystal/Mod/Materia."""

    id: Id
    label: Name
    description: Text = ""


DEFAULT_MODULE_SLOT_TYPES = [ModuleSlotType(id="module", label="Module")]


class TonalScale(BaseModel):
    """Legacy `unifiedTonalScale` (`defs/unified_tonal_scale.yaml`): level per axis."""

    idealism: float | None = None
    grit: float | None = None
    focus: float | None = None
    seriousness: float | None = None


class WorldProfile(BaseModel):
    id: Id
    name: Name
    language: Language = "en"
    description: Text = ""
    theme: Text = ""  # the story's subject matter, for prompts
    ui_theme: Id | None = Field(
        None,
        description="Display theme id of the frontend (NF-15), e.g. `fantasy`; empty: the "
        "app default. Only the format is checked; unknown ids fall back in the frontend.",
    )
    genre: Text = ""
    tone: Text = ""
    difficulty: Label = ""
    magic_level: Text = ""
    tech_level: Text = ""
    writing_style_notes: Text = ""
    context_preamble: Text = ""
    character_instructions: LongText = ""
    starting_location_instructions: Text = ""
    starting_location_type: Label = ""
    currency_name: Label = ""
    currency_name_plural: Label = ""
    currency_notes: Text = ""
    available_classes: list[Label] = []
    available_races: list[Text] = []
    default_player_name: Label = ""
    default_player_description: Text = ""
    starting_currency: int = Field(0, ge=0)
    starting_level: Level = 1
    default_skills: list[Name] = []
    default_factions: list[Faction] = []  # copied into the campaign at start
    default_faction_count: int = Field(0, ge=0)
    custom_slop_words: list[Label] = []
    hiding_attribute: Id | None = None
    hiding_skill: Id | None = None
    perception_attribute: Id | None = None
    perception_skill: Id | None = None
    tonal_scale: TonalScale = TonalScale()
    image_prefix_character: Text = ""
    image_prefix_item: Text = ""
    image_prefix_location: Text = ""
    image_prefix_scenery: Text = ""
    module_label: Label = "Module"
    module_slot_types: list[ModuleSlotType] = Field(
        default_factory=lambda: list(DEFAULT_MODULE_SLOT_TYPES), min_length=1
    )
    implant_label: Label = "Implant"


class StartProfile(BaseModel):
    """What a new game starts from (FP-076, FP-104): a world profile with its calendar and the
    starting game time. Shipped ones live in `app/domain/content/`, user ones in DATA_DIR."""

    profile: WorldProfile
    calendar: Calendar
    start_time: GameTime = GameTime()
    character: CharacterSpec | None = None  # template for the player character
