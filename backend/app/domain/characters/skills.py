"""Global skill registry (FP-032). Source: `Skill.js`, `defs/default_skills.yaml`.

BUG-06: legacy registered any unknown skill name an AI produced. Here the registry only
grows through `add`, which the validated-proposal path calls explicitly.
"""

from collections.abc import Sequence

from pydantic import BaseModel

from app.domain import defs
from app.domain.errors import RuleViolation
from app.domain.ids import Id, slugify


class SkillDefinition(BaseModel):
    id: Id
    label: str
    description: str = ""
    attribute: Id | None = None


class SkillRegistry(BaseModel):
    skills: dict[str, SkillDefinition] = {}

    @classmethod
    def default(cls, names: Sequence[str] = ()) -> "SkillRegistry":
        """The world profile's skills (`default_skills`); without any, the built-in ones."""
        built_in = defs.load("default_skills")
        assert isinstance(built_in, list)
        chosen = list(names) or [str(n) for n in built_in]
        return cls(skills={slugify(n): SkillDefinition(id=slugify(n), label=n) for n in chosen})

    def find(self, name: str) -> SkillDefinition | None:
        """Case-insensitive lookup by id or label; never registers anything."""
        key = slugify(name)
        return self.skills.get(key) or next(
            (s for s in self.skills.values() if s.label.strip().lower() == name.strip().lower()),
            None,
        )

    def add(self, skill: SkillDefinition) -> None:
        if skill.id in self.skills:
            raise RuleViolation("skill_exists", f"skill {skill.id!r} already exists")
        self.skills[skill.id] = skill
