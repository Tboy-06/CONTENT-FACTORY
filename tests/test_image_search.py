"""Shots search real photo sites with short concrete queries, separate from generation prompts."""
from backend.engine.image_search import (
    clean_search_query,
    derive_search_query,
    generation_prompt,
    is_specific_subject,
    pick_index,
    stamp_search_queries,
)

STYLE_ONLY = "Cinematic 35mm anamorphic archival film shot, volumetric chiaroscuro shadows, 35mm Kodak grain, slow dramatic push-in zoom, 8k UHD"


def test_clean_query_drops_camera_jargon_and_filler():
    q = clean_search_query("Cinematic 35mm photograph of the Glomar Explorer in 1974, dramatic chiaroscuro lighting, 8k UHD")
    assert q == "Glomar Explorer 1974"


def test_style_only_prompt_cleans_to_nothing():
    assert clean_search_query(STYLE_ONLY) == ""


def test_planner_query_is_used_when_given():
    beat = {"type": "treated_image", "search_query": "Glomar Explorer ship 1974", "visual_prompt": STYLE_ONLY}
    assert derive_search_query(beat, "Anything at all.", "Project Azorian") == "Glomar Explorer ship 1974"


def test_query_from_names_and_years_in_the_narration():
    beat = {"type": "treated_image", "visual_prompt": STYLE_ONLY}
    q = derive_search_query(beat, "In 1974 the CIA built a giant claw to lift a Soviet submarine.", "Project Azorian")
    assert "1974" in q and "CIA" in q and "Soviet" in q


def test_falls_back_to_the_subject_of_the_visual_prompt():
    beat = {"type": "treated_image", "visual_prompt": "Aggressive tropical seagull staring at a tourist on a sunny beach, high contrast"}
    q = derive_search_query(beat, "and then it happened.", "")
    # Lower-cased so a capital at the start of a prompt doesn't look like a name.
    assert q.split()[:3] == ["aggressive", "tropical", "seagull"]
    assert not is_specific_subject(q)


def test_falls_back_to_the_topic_last():
    beat = {"type": "treated_image", "visual_prompt": STYLE_ONLY}
    assert derive_search_query(beat, "it changed everything.", "Project Azorian") == "Project Azorian"


def test_specific_subjects_go_to_archives_first():
    assert is_specific_subject("Glomar Explorer 1974")
    assert is_specific_subject("Apollo 11")
    assert not is_specific_subject("ocean waves at night")


def test_generation_prompt_gets_a_subject_when_the_prompt_has_none():
    p = generation_prompt({"visual_prompt": STYLE_ONLY, "search_query": "Glomar Explorer 1974"})
    assert p.startswith("Glomar Explorer 1974")
    keep = "Tourist in a wool sweater on a Hawaiian beach, high contrast"
    assert generation_prompt({"visual_prompt": keep, "search_query": "tourist beach"}) == keep


def test_stamp_fills_visual_beats_and_varies_repeated_queries():
    manifest = {
        "topic": "Stickman",
        "sentences": [
            {"text": "The documented history behind Stickman reveals a timeline.",
             "beats": [{"id": "b1", "type": "hero_hook", "visual_prompt": STYLE_ONLY},
                       {"id": "b2", "type": "motion_card", "headline": "TIMELINE"}]},
            {"text": "Archival records regarding Stickman require verification.",
             "beats": [{"id": "b3", "type": "treated_image", "visual_prompt": STYLE_ONLY},
                       {"id": "b4", "type": "treated_image", "search_query": "Glomar Explorer", "search_variant": 4}]},
        ],
    }
    stamp_search_queries(manifest)
    b1, b2, b3, b4 = [b for s in manifest["sentences"] for b in s["beats"]]
    assert b1["search_query"] == "Stickman" and b3["search_query"] == "Stickman"
    assert (b1["search_variant"], b3["search_variant"]) == (0, 1)  # same subject, different picture
    assert "search_query" not in b2  # text cards need no image
    assert b4["search_query"] == "Glomar Explorer" and b4["search_variant"] == 4  # kept as set


def test_pick_index_cycles_through_results():
    assert pick_index(0, 5) == 0
    assert pick_index(7, 5) == 2
    assert pick_index(3, 0) == 0


def test_capital_after_a_question_mark_is_not_a_name():
    beat = {"type": "hero_hook", "visual_prompt": STYLE_ONLY}
    q = derive_search_query(beat, "Skipping the bikini on your Hawaiian getaway? Think again, because Maui police are brutal.", "")
    assert "Think" not in q.split() and "Hawaiian" in q and "Maui" in q


def test_money_and_units_are_not_search_terms():
    beat = {"type": "treated_image", "visual_prompt": STYLE_ONLY}
    q = derive_search_query(beat, "It cost US$800 million and reached 2,510 KM deep in the Cold War.", "")
    assert "US$800" not in q and "KM" not in q.split() and "Cold" in q
