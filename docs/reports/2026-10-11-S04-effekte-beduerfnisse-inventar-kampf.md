# Abschlussbericht S04 – Statuseffekte, Bedürfnisse, Tod, Inventar, Ausrüstung, Kampf (Phase B1, Teil 3)

> Datum: 2026-10-11 · Phase: B1 (Schritte 6–9) · Session: S04 · Status: **abgeschlossen, Phase B1 abgeschlossen**
> Übergabe: [progress.md](../progress.md). Roadmap: [backend.md B1](../roadmap/backend.md). Regeln: [rules.md](../rules.md) §10–14.

## 1. Ergebnis

Der Domänenkern aus B1 ist vollständig: Statuseffekte mit Ablauf, datengetriebene Bedürfnisleisten, Zeitfortschritt, Tod und Kampfunfähigkeit, atomare Inventarmengen, Ausrüstungsslots und die Kampfformeln. Alles ist rein, deterministisch und ohne I/O. API, Persistenz und Spielzug folgen in B2 bis B6.

## 2. Umgesetzt

| Datei | Inhalt |
|---|---|
| `characters/status_effects.py` | `StatusEffect`, `EffectModifier`, `NeedBarDelta`. |
| `characters/actor.py` (Erweiterung) | Felder für Effekte, Bedürfnisse, Inventar, Ausrüstung, Währung, Lebenszustand; `add/remove_status_effect`, `kill`, `incapacitate`, `revive`, `finalize_turn`, `preserve_health_ratio`; eigene Effekte fließen in effektive Werte ein. |
| `characters/needs.py` | `NeedBarSet` aus YAML, `is_active`, `init_need_bars`, `apply_need_change`, `threshold`, `tick_need_bars`. |
| `characters/ticks.py` | `advance_time`: Regeneration → Raten → Effekte → Ablauf. |
| `characters/inventory.py` | `transfer`, `split`, `merge`, `adjust_currency`. |
| `characters/gear.py` | `default_gear_slots`, `equip`, `unequip`, `equipped_items`. |
| `rules/combat.py` | `CombatRules`, `resolve_attack`, `weapon_base_damage`, `rarity_damage_multiplier`. |
| `rules/checks.py` | `bounded_circumstance` und `roll_d20` öffentlich, damit Kampf und Proben dieselben Grenzen nutzen. |

## 3. Nachweise

| Kriterium | Nachweis | Ergebnis |
|---|---|---|
| FP-037 Countdown, Party bleibt, Inventar fällt, Kampfunfähig ohne Gesundheitsänderung, Wiederbeleben (BUG-11) | `test_inventory_gear_death.py`: 4 Tests | ✅ |
| FP-038 Modifikatoren, Ablauf genau am Ende, Deltas nur aktiv, Max-Gesundheit nach Regel | `test_effects_and_needs.py`: 8 Tests | ✅ |
| FP-039 YAML-Leisten, Zielgruppe, Stufen mit Fallbacks, Schwellen, Ticks, inaktive Leisten | `test_effects_and_needs.py`: 8 Tests | ✅ (Basis) |
| FP-042 atomare Transfers, Teilen, Zusammenführen, Währung | `test_inventory_gear_death.py`: 5 Tests | ✅ (Basis) |
| FP-043 17 Slots/13 Typen, freie Slots, typisierte Fehler, kein Transfer im ausgerüsteten Zustand | `test_inventory_gear_death.py`: 6 Tests | ✅ (Basis) |
| FP-095 Treffer, Verteidigungsdeckel, Schaden, Wirksamkeit, JS-Rundung, Seltenheit | `tests/unit/rules/test_combat.py`: 9 Tests | ✅ (Basis) |
| Property: Inventarmengen bleiben erhalten | `test_property_item_quantities_are_conserved` (2000 Operationen, Atomarität geprüft) | ✅ |
| Property: Zeit läuft monoton | `test_time_never_runs_backwards`, `test_property_regeneration_is_monotonic_and_split_invariant` | ✅ |
| Regressionstest je BUG-01 bis BUG-07 | jeweils ≥ 1 Test mit Marker `feature("BUG-0x")` | ✅ |
| Jedes Feature des Umfangs hat einen Test mit seiner ID | Zählung der Marker: FP-003 … FP-095, TI-04 jeweils ≥ 3 | ✅ |
| Abdeckung `rules` + `characters` ≥ 90 % | `--cov-fail-under=90` → 99,54 % | ✅ |
| `mypy --strict` für `app/domain` | `uv run mypy --strict app/domain` → keine Fehler | ✅ |
| `docs/rules.md` beschreibt jede Formel mit Abweichungen | §1–14 | ✅ |
| `legacy/` unverändert | `git status legacy` leer | ✅ |

## 4. Validierung

```bash
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app && uv run pytest -q --cov=app/domain/rules --cov=app/domain/characters --cov-fail-under=90
```

| Suite | Ergebnis |
|---|---|
| ruff check / format | grün (44 Dateien) |
| mypy (strict) | grün (32 Dateien) |
| pytest | **236 bestanden**, 0 übersprungen |
| Frontend | noch nicht vorhanden (F0) |

Alle neuen Tests waren im ersten Lauf grün, bis auf eine Test-Fixture ohne Pflichtfeld `name`.

## 5. Paritätsstatus

- FP-037, FP-038 → `MIGRATED`.
- FP-039, FP-042, FP-043, FP-095 → Basis nachgewiesen, bleiben `PLANNED`: Ihre Akzeptanzkriterien verlangen außerdem Szenarien (NEED, COMBAT), KI-Pfade oder Gegenstandsmodelle aus späteren Phasen.
- BUG-11 auf Domänenebene behoben; TI-08: BUG-01 bis BUG-07 erledigt.

## 6. Abweichungen und Entscheidungen

1. **Tod und Kampfunfähigkeit als Flags** statt als Statuseffekte mit englischem Text (F-04).
2. **Statuseffektdauer in ganzen Minuten**, kein Parsen von Freitextdauern.
3. **Inventar als ID → Stapelgröße**; Gegenstandsmodelle in B2.
4. **Währung:** Überziehen wird abgelehnt (Legacy: auf 0 gekappt).
5. **Kampf:** unbekannte Wirksamkeit ist ein Fehler (Legacy: Faktor 1); Flächenangriffe = Formel je Ziel.
6. **Ausrüstungswechsel** behält das Gesundheitsverhältnis (Legacy), Statuseffekte nutzen die Regel aus §8.
7. `relative_to_level` bei Bedürfnisleisten nicht umgesetzt (in allen Defaults `false`).

## 7. Offene Punkte und Überträge

| Phase | Punkt |
|---|---|
| B2 | Gegenstandsmodelle (`Thing`) für Inventar und Ausrüstung; Modifikatoren aus Ausrüstung und Orten aus dem `GameState`; vollständiges `Actor`-Modell. |
| B4 | Prompt-Sätze der Bedürfnisleisten in die Prompts. |
| B5/B6 | Szenarien NEED-1–8 und COMBAT-1–3, Flächenangriffe, Auto-Ausrüstung der NPCs, Leichenentfernung im Zug. |

## 8. Phase B1 – Abschluss

| Akzeptanzkriterium (Roadmap B1) | Nachweis |
|---|---|
| Jedes Feature des Umfangs hat mindestens einen Test mit seiner FP-ID | Markerzählung, §3 |
| Abdeckung `app/domain/rules` und `app/domain/characters` ≥ 90 % | 99,54 % |
| `mypy --strict` fehlerfrei | grün |
| DoD: `docs/rules.md` beschreibt alle Formeln | §1–14 |

**Nächste Session:** S05 – B2: Weltmodell und `GameState`.
