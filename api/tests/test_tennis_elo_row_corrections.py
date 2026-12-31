import csv
import re
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from app.core import tennis_elo
from app.core.tennis_elo import TennisEloContractError, TennisEloMatch, normalize_identities, parse_identity_registry
from app.ingest import tennis_elo as ingest
from tests.helpers.tennis_elo_ingest import INDEX, cached, rows  # noqa: F401

MATCH = TennisEloMatch(
    namespace="ATP", family="CHALLENGER", event_id="2025-2961", match_number=15, provider_date=date(2025, 2, 20),
    round="R16", level="C", surface="clay", winner_id="SL28", winner_name="Dinko Dinev",
    loser_id="CD00", loser_name="Maxime Chazal", tournament="Brazzaville", score="6-4 6-4", best_of=3,
)
WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"


def correction(**changes):
    return {"namespace": "ATP", "event_id": "2025-2961", "round": "R16", "player_name": "Dinko Dinev",
            "wrong_provider_id": "SL28", "canonical_provider_id": "D0HS", "status": "verified",
            "evidence": "earlier provider copy", **changes}


def registry(*corrections, identities=()):
    return parse_identity_registry(identities, [], corrections)


def test_a_correction_moves_only_the_named_player_on_either_side_of_the_match():
    fixed = normalize_identities(MATCH, registry(correction()))
    assert fixed == replace(MATCH, winner_id="D0HS")
    lost = replace(MATCH, winner_id="CD00", winner_name="Maxime Chazal", loser_id="SL28", loser_name="Dinko Dinev")
    assert normalize_identities(lost, registry(correction())) == replace(lost, loser_id="D0HS")


@pytest.mark.parametrize("change", [
    {"winner_id": "D0HS"}, {"winner_name": "Jan-Lennard Struff"}, {"event_id": "2026-2961"}, {"round": "SF"},
    {"namespace": "WTA", "family": "WTA"},
], ids=["provider-fixed-id", "provider-fixed-name", "other-event", "other-round", "other-namespace"])
def test_a_correction_never_touches_any_other_row(change):
    match = replace(MATCH, **change)
    assert normalize_identities(match, registry(correction())) is match


def test_a_correction_applies_before_aliases_and_cannot_create_a_self_match():
    alias = {"namespace": "ATP", "raw_provider_id": "D0HS", "canonical_provider_id": "D999",
             "status": "verified", "evidence": "same player"}
    assert normalize_identities(MATCH, registry(correction(), identities=[alias])).winner_id == "D999"
    with pytest.raises(TennisEloContractError, match="self-match"):
        normalize_identities(MATCH, registry(correction(canonical_provider_id="CD00")))


def test_proposed_corrections_are_counted_but_never_applied():
    proposed = registry(correction(status="proposed"))
    assert proposed.proposed == 1 and normalize_identities(MATCH, proposed) is MATCH


@pytest.mark.parametrize("corrections", [
    [correction(), correction(canonical_provider_id="X001")],
    [correction(canonical_provider_id="SL28")],
    [correction(wrong_provider_id="")],
    [correction(event_id="")],
    [correction(player_name=" ")],
    [correction(round="R17")],
    [correction(evidence="")],
    [correction(status="maybe")],
    [{k: v for k, v in correction().items() if k != "round"}],
], ids=["duplicate", "no-change", "no-wrong-id", "no-event", "no-name", "bad-round", "no-evidence",
        "bad-status", "missing-column"])
def test_malformed_or_duplicate_corrections_stop(corrections):
    with pytest.raises(TennisEloContractError):
        registry(*corrections)


def test_collect_matches_clears_the_conflict_a_misfiled_row_causes(rows, tmp_path):  # noqa: F811
    misfiled = dict(rows[0], tourney_id="2026-9", match_num="20", winner_name="Someone Else")
    index = replace(INDEX, canonical={**INDEX.canonical, ("someone else", "ATP"): 33})
    file = cached(tmp_path, [rows[0], misfiled])
    broken, _ = ingest.collect_matches([file], tmp_path, date(2026, 10, 20))
    assert ingest.map_players(broken, index).conflicts
    fix = correction(event_id="2026-9", round=rows[0]["round"], player_name="Someone Else",
                     wrong_provider_id="A001", canonical_provider_id="C003")
    fixed, _ = ingest.collect_matches([file], tmp_path, date(2026, 10, 20), registry(fix))
    result = ingest.map_players(fixed, index)
    assert result.conflicts == [] and result.linked[("ATP", "C003")] == 33


def test_tracked_corrections_and_tobon_alias_restore_the_reviewed_ids():
    tracked = ingest.load_identity_registry().registry
    assert tracked.proposed == 0 and len(tracked.row_corrections) == 17
    assert normalize_identities(MATCH, tracked).winner_id == "D0HS"
    assert tracked.canonical[("ATP", "T133")] == "T0I3"


def test_editing_a_correction_changes_the_pinned_registry_digest(tmp_path):
    for name in ingest.REGISTRY_FILES:
        (tmp_path / name).write_bytes((ingest.REGISTRY_DIR / name).read_bytes())
    before = ingest.load_identity_registry(tmp_path).sha256
    with (tmp_path / "tennis_elo_row_corrections.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=tennis_elo.CORRECTION_COLUMNS, lineterminator="\n")
        writer.writeheader()
    assert ingest.load_identity_registry(tmp_path).sha256 != before


def test_both_workflow_cache_keys_hash_every_registry_file():
    keys = [re.search(r"key: (tennis-elo-v1-.*)", (WORKFLOWS / name).read_text(encoding="utf-8")).group(1)
            for name in ("tennis-box-scores.yml", "tennis-predictions.yml")]
    assert keys[0] == keys[1]
    assert all(f"api/app/ingest/data/{name}" in keys[0]
               for name in (*ingest.REGISTRY_FILES, ingest.AMENDMENTS_FILE))
