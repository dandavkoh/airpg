# Abschlussbericht S02 – Würfel, Formeln, Proben (Phase B1, Teil 1)

> Datum: 2026-10-11 · Phase: B1 (Schritte 1–3) · Session: S02 · Status: **abgeschlossen**
> Übergabe für die nächste Sitzung: [progress.md](../progress.md). Roadmap: [backend.md B1](../roadmap/backend.md). Regeln: [rules.md](../rules.md).

## 1. Ergebnis

Die Domäne hat jetzt deterministische, I/O-freie Regeln für Zufall, Würfelnotation, konfigurierbare Formeln, Fertigkeitsproben und vergleichende Proben. Die Legacy-Fehler BUG-01, BUG-04 und BUG-05 sind korrigiert und durch Regressionstests abgesichert. Eine API oder Anbindung an den Spielzug gibt es noch nicht (B5).

## 2. Ausgangslage

Der Worktree stand auf `58dbcf5`, der S01-Commit `c9df836` (= `origin/main`) fehlte. Der Branch wurde per Fast-Forward darauf gebracht, die Eingangsvalidierung war danach grün (15 Tests).

## 3. Umgesetzt

| Datei | Inhalt |
|---|---|
| `app/domain/rules/dice.py` | `Rng` (SplitMix64, Zustand = eine Ganzzahl, JSON-serialisierbar, `randint` ohne Modulo-Verzerrung); `roll()` für `[N]dS[kh\|kl\|dh\|dl K][±M]` mit Grenzen (≤ 100 Würfel, ≤ 1000 Seiten). |
| `app/domain/rules/formulas.py` | Formelauswertung über `ast`-Whitelist, kein `eval`. Operatoren, Variablen (auch verschachtelt), `infinity`, Funktionen wie `formula-evaluator.js`. Jeder Fehler ist ein `FormulaError`. |
| `app/domain/rules/checks.py` | `CheckRules` (DC-, Margin- und Kritisch-Formeln; Validierung für Level 1–20), `resolve_check`, `resolve_opposed_check`, `classify`, `parse_difficulty`, `automatic_degree`. |
| `app/domain/errors.py` | `RuleViolation(code, message)` mit stabilen Codes (`unknown_difficulty`, `die_out_of_range`, `circumstance_out_of_range`). |
| `docs/rules.md` | §1–5: Zufall, Würfel, Formeln, Proben, vergleichende Proben, jeweils mit Abweichungen vom Legacy-Verhalten. |
| `pyproject.toml`, `uv.lock` | `pyyaml` (Laufzeit, laut Architektur), dev: `pytest-cov`, `types-pyyaml`. |

## 4. Nachweise

| Kriterium | Nachweis | Ergebnis |
|---|---|---|
| FP-003: jede Schwierigkeit, jeder Ergebnisgrad, beide Kritisch-Schwellen, Seed-RNG | `test_checks.py`: `test_default_dc_per_difficulty_and_level`, `test_outcome_degrees_and_inclusive_critical_thresholds`, `test_crafting_mode_uses_its_own_critical_thresholds`, `test_trivial_difficulty_never_fails`, `test_plausibility_shortcuts` | ✅ |
| FP-003: Legacy-Testfälle (`server.dc_formula_outcome`) | `test_location_level_feeds_dc_formula`, `test_configured_margins_use_location_level`, `test_trivial_difficulty_never_fails` | ✅ |
| FP-004: Gleichstand, Sieg, Niederlage | `test_opposed_tie_goes_to_the_actor`, `test_opposed_check_win_and_loss`, `test_opposed_check_compares_both_totals` | ✅ |
| TI-04: reproduzierbar, serialisierbarer Zustand | `test_same_seed_gives_same_sequence`, `test_state_roundtrips_through_json_and_continues_identically`, `test_rolled_check_is_reproducible_with_the_same_seed` | ✅ |
| BUG-01 (hard < medium) | `test_regression_hard_is_never_below_medium`, `test_regression_misordered_dc_config_is_rejected` | ✅ |
| BUG-04 (unbekannte Schwierigkeit = Freierfolg) | `test_regression_unknown_difficulty_is_an_error_not_a_free_success` | ✅ |
| BUG-05 (Override und Umstände unbegrenzt) | `test_regression_die_override_is_bounded`, `test_regression_circumstance_modifiers_are_bounded` | ✅ |
| Kein `eval`, Whitelist hält | `test_rejects_anything_outside_the_whitelist` (u. a. `__import__`, Dunder-Attribute, Lambda, Vergleiche) | ✅ |
| Domäne importiert kein `random`/`os`/`time` | `test_domain_does_not_import_io_or_frameworks` | ✅ |
| Abdeckung `app/domain/rules` ≥ 90 % | `pytest --cov=app/domain/rules` → 99 % | ✅ |

### Nachprüfung vor dem Commit

Drei Fehler im eigenen Code gefunden und mit Regressionstest behoben:

| Fehler | Fix | Test |
|---|---|---|
| `Rng.randint` lief bei Spannen > 2⁶⁴ endlos | Spanne auf 1..2⁶⁴ begrenzt, sonst `ValueError` | `test_randint_rejects_ranges_wider_than_64_bits_instead_of_hanging` |
| `evaluate` warf bei NaN (z. B. `floor(inf - inf)`) einen nackten `ValueError` statt `FormulaError` | Rechenfehler werden einheitlich zu `FormulaError` | `test_nan_inside_a_function_is_a_formula_error` |
| Zahlen in der Config (`success: 16` wie in Legacy-YAML) wurden abgelehnt | `coerce_numbers_to_str` in den Regelmodellen | `test_numeric_config_values_are_accepted_like_legacy_yaml` |

## 5. Validierung

```bash
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app && uv run pytest -q
```

| Suite | Ergebnis |
|---|---|
| ruff check | grün |
| ruff format --check | grün (26 Dateien) |
| mypy (strict) | grün (19 Dateien) |
| pytest | **123 bestanden**, 0 übersprungen |
| Frontend | noch nicht vorhanden (F0) |

## 6. Paritätsstatus

- FP-003, FP-004 → `MIGRATED`.
- BUG-01, BUG-04, BUG-05 als behoben markiert, mit Regressionstests.
- TI-04: Basis vermerkt, bleibt `PLANNED` (Wurfprotokoll im Zug folgt in B5).

## 7. Abweichungen von der Planung

Dokumentiert in `roadmap/backend.md` (B1), Architektur §4 und `docs/rules.md`.

1. **RNG in `domain/rules/dice.py` statt `core/rng.py`:** Die Domäne darf `random` nicht importieren. SplitMix64 kommt ohne aus, deshalb braucht es keine Schnittstelle zwischen Core und Domäne.
2. **DC wird aufgerundet:** Bei ganzzahligen Gesamtwerten und Schwellen ist das exakt gleichwertig zum Legacy-Vergleich mit dem rohen Formelwert.
3. **Würfelnotation ohne Reroll, explodierende Würfel und `adv`/`dis`:** Kein Kernpfad nutzt sie.
4. **Property-Tests ohne `hypothesis`**, mit dem eigenen Seed-RNG.
5. **Randfall `-2^2`:** ergibt −4 statt 4 wie in Legacy; keine Default-Formel ist betroffen.

## 8. Offene Punkte und Überträge

| Phase | Punkt |
|---|---|
| B5 | Jeden Wurf im Zugprotokoll speichern (TI-04). |
| B5 | Bei vergleichenden Proben prüfen, dass Handelnder und Gegner verschieden sind (Akteursauflösung). |
| B5 | Würfel-Override `<N>` nur im GM-/Debug-Modus (FP-005). |
| S03 | BUG-02: eine einzige Attributbonus-Formel. Vorgesehen ist der Default `floor((value - 10) / 2)`; bei Attribut 10 gibt das +0 statt +5 in Proben, Proben werden also schwerer. Die Formel ist konfigurierbar. |

## 9. Nächste Session

**S03** – B1 (Schritte 4–5): Akteur, Attribute, Skills, Punktepools, Gesundheit, XP und Level (FP-030–033, FP-035, FP-036, BUG-02/03/06/07).
