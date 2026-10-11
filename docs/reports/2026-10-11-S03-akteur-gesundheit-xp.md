# Abschlussbericht S03 – Akteur, Attribute, Skills, Punktepools, Gesundheit, XP (Phase B1, Teil 2)

> Datum: 2026-10-11 · Phase: B1 (Schritte 4–5) · Session: S03 · Status: **abgeschlossen**
> Übergabe: [progress.md](../progress.md). Roadmap: [backend.md B1](../roadmap/backend.md). Regeln: [rules.md](../rules.md) §6–9.

## 1. Ergebnis

Die Domäne kennt jetzt Akteure mit Attributen, Skills, Punktepools, Gesundheit und Erfahrung. `check_side` verbindet einen Akteur mit den Proben aus S02. Die Legacy-Fehler BUG-02, BUG-03, BUG-06 und BUG-07 sind korrigiert. Die Bonusformel (BUG-02) hat der Nutzer bestätigt.

## 2. Umgesetzt

| Datei | Inhalt |
|---|---|
| `app/domain/defs/*.yaml`, `defs/__init__.py` | Alle 15 Legacy-Definitionsdateien kopiert (Herkunftszeile, Inhalt unverändert), Loader mit Cache. |
| `app/domain/ids.py` | `Id`-Typ und `slugify`. |
| `app/domain/characters/attributes.py` | Attributdefinitionen, `Modifier` (Ausrüstung, Statuseffekt, Ort, Equipper-Effekt). |
| `app/domain/characters/skills.py` | `SkillRegistry`: 21 Default-Skills, Suche über ID oder Label, `add` nur explizit. |
| `app/domain/characters/actor.py` | `CharacterRules`, `Actor`, effektive Werte, `attribute_modifier`, `check_side`, Gesundheit, Punktepools, `set_attribute`/`set_skill`/`increase_skill`. |
| `app/domain/rules/progression.py` | `award_experience`, `scale_xp`. |

## 3. Nachweise

| Kriterium | Nachweis | Ergebnis |
|---|---|---|
| FP-030 Kernmodell, Validierung, JSON-Roundtrip | `test_new_actor_has_default_attributes_all_skills_and_full_health`, `test_actor_roundtrips_through_json`, `test_actor_validates_fields` | ✅ (Basis) |
| FP-031 jede Modifikatorquelle | `test_every_modifier_source_adds_to_the_effective_attribute` (4 Quellen), `test_modifier_sources_stack_and_skill_modifiers_apply_to_skills` | ✅ |
| FP-032 Registry | `test_default_registry_has_21_skills_with_slug_ids`, `test_skill_lookup_is_case_insensitive_by_id_or_label`, `test_new_skills_only_through_explicit_add` | ✅ (Basis) |
| FP-033 Pools auf allen Schreibwegen | `test_point_pools_at_level_one`, `test_spending_points_and_lowering_attributes`, `test_skill_points_are_checked_on_every_write_path`, `test_pools_grow_with_level` | ✅ |
| FP-035 XP, Level, Party (Legacy `player.experience_scaling`) | `tests/unit/rules/test_progression.py` (9 Tests) | ✅ |
| FP-036 Formel, Regeneration, Zeitsprünge (Legacy `player.float_health`, `player.status_effect_health_scaling`) | `test_max_health_formula`, `test_regeneration_over_a_day_matches_legacy`, `test_set_level_keeps_the_health_ratio`, `test_max_health_gain_adds_and_loss_only_clamps` | ✅ |
| Property: Zeit läuft monoton | `test_property_regeneration_is_monotonic_and_split_invariant`, `test_regeneration_is_capped_and_time_cannot_run_backwards` | ✅ |
| BUG-02 eine Bonusformel | `test_regression_one_attribute_bonus_formula`, `test_regression_checks_use_the_same_formula_and_it_is_configurable` | ✅ |
| BUG-03 einfache Skalierung, Deckel | `test_regression_xp_is_scaled_exactly_once`, `test_regression_gameplay_xp_is_capped` | ✅ |
| BUG-06 keine Auto-Registrierung | `test_regression_unknown_skill_is_not_registered_and_counts_as_missing` | ✅ |
| BUG-07 einheitliche Grenzen | `test_regression_uniform_attribute_skill_and_level_bounds`, `test_regression_xp_never_levels_beyond_the_level_cap` | ✅ |
| Abdeckung `rules` + `characters` ≥ 90 % | `pytest --cov=app/domain/rules --cov=app/domain/characters` → 99 % | ✅ |
| `legacy/` unverändert | `git status legacy` leer | ✅ |

## 4. Validierung

| Suite | Ergebnis |
|---|---|
| ruff check / format | grün (35 Dateien) |
| mypy (strict) | grün (26 Dateien) |
| pytest | **177 bestanden**, 0 übersprungen |
| Frontend | noch nicht vorhanden (F0) |

Ein Test war zunächst rot: Der Property-Test erzeugte Startwerte über der maximalen Gesundheit. Der Testgenerator wurde korrigiert; die Regel selbst war richtig.

## 5. Paritätsstatus

- FP-031, FP-033, FP-035, FP-036 → `MIGRATED`.
- FP-030, FP-032 → Basis vermerkt, bleiben `PLANNED` (vollständiges Modell und Fixture-Roundtrip in B2; KI-Vorschlag für neue Skills in B4/B5).
- BUG-02, BUG-03, BUG-06, BUG-07 behoben.

## 6. Abweichungen und Entscheidungen

1. **Bonusformel** `floor((value - 10) / 2)` überall (Nutzerentscheidung, README E-04a). Proben werden schwerer als in Legacy.
2. **Party-XP:** Originalbetrag pro Empfänger, skaliert mit dessen Level (Legacy-Testtitel); der Legacy-Code multiplizierte zusätzlich mit Quell-/Ziellevel.
3. **Ortslevel-Faktor aus `Events.js` entfällt** (Teil der Doppelskalierung, BUG-03).
4. **Max-Gesundheit bei Buffs:** Anstieg addiert, Abfall kürzt nur, wie es die roten Legacy-Tests verlangen.
5. **`Actor` nur mit Regelfeldern**, externe Modifikatoren als Liste, `Id` in `domain/ids.py` (Architektur §5).

## 7. Offene Punkte und Überträge

| Phase | Punkt |
|---|---|
| B2 | Vollständiges `Actor`-Modell (§A.1) mit Roundtrip gegen Legacy-Fixtures; Modifikatoren aus Gegenständen und Orten aus dem `GameState` ableiten. |
| B4/B5 | Neue Skills nur über validierten KI-Vorschlag; Defeat-XP (`Events.js`) ohne Doppelskalierung neu ableiten. |
| FP-047 | Charaktererstellung nutzt die Pools und Grenzen aus S03. |

## 8. Nächste Session

**S04** – B1 (Schritte 6–9): Statuseffekte, Bedürfnisse, Tod und Kampfunfähigkeit, Inventar und Ausrüstung, Kampfformeln.
