"""When no AI model answers, the backup script narrates real facts instead of filler."""
from backend.engine.planner import fact_sentences, generate_fallback_manifest, weave_facts_into_fallback

EXTRACT = (
    "Project Azorian (also called Jennifer) was a 1974 CIA project to recover the sunken Soviet "
    "submarine K-129 from the Pacific Ocean floor. The ship Hughes Glomar Explorer was built for the task. "
    "During recovery, a mechanical failure caused two-thirds of the raised section to break off. "
    "The recovered part held two nuclear-tipped torpedoes and the bodies of six crew members."
)


def test_fact_sentences_are_clean_and_short():
    s = fact_sentences(EXTRACT)
    assert s[0].startswith("Project Azorian was a 1974 CIA project")  # parenthetical dropped
    assert all(len(x.split()) <= 35 for x in s) and len(s) == 4


def test_fallback_narrates_the_facts_and_keeps_its_visuals():
    dossier = {"extract": EXTRACT, "verification_status": "VERIFIED"}
    m = generate_fallback_manifest("Project Azorian", 1, fact_dossier=dossier)
    before = [len(s["beats"]) for s in m["sentences"]]
    weave_facts_into_fallback(m, dossier)
    texts = [s["text"] for s in m["sentences"]]
    assert "Hughes Glomar Explorer" in " ".join(texts)
    assert texts[0] == generate_fallback_manifest("Project Azorian", 1, fact_dossier=dossier)["sentences"][0]["text"]  # hook kept
    assert [len(s["beats"]) for s in m["sentences"]] == before
    assert m.get("narration_source") == "wikipedia"


def test_unverified_dossier_changes_nothing():
    m = generate_fallback_manifest("Stickman", 1)
    texts = [s["text"] for s in m["sentences"]]
    weave_facts_into_fallback(m, {"verification_status": "UNVERIFIED"})
    assert [s["text"] for s in m["sentences"]] == texts


def test_abbreviations_do_not_end_sentences():
    s = fact_sentences("Project Azorian was a U.S. Central Intelligence Agency project to raise a submarine. It cost a lot of money overall.")
    assert s[0] == "Project Azorian was a U.S. Central Intelligence Agency project to raise a submarine."


def test_long_sentences_are_split_into_two():
    long = ("The flood happened in the North End of Boston on a warm January day in 1919, and a large storage tank "
            "burst and sent a wave of molasses through the streets at about thirty five miles per hour.")
    s = fact_sentences(long, max_words=25)
    assert len(s) == 2 and s[0].endswith("1919.") and s[1].startswith("A large storage tank")


def test_cut_off_and_pronoun_sentences_are_skipped():
    s = fact_sentences("They worked with scientists for many long years on it. The Soviet Union was unable to locate the boat, but the...")
    assert s == []
