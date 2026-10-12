"""Jinja2 prompt templates (architecture §7.5, ADR-05), ported from `legacy/prompts/`.

Templates are trusted program files; game data is only ever passed in as variables.
"""

from jinja2 import Environment, PackageLoader, StrictUndefined

_env = Environment(
    loader=PackageLoader("app.ai", "prompts"),
    undefined=StrictUndefined,  # a missing variable is a bug, not an empty string
    autoescape=False,  # plain text for a model, not HTML
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=True,
)


def render(name: str, **context: object) -> str:
    return _env.get_template(name).render(**context)
