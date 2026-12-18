"""Tests for each agent on its own, with fakes (no network, no API key)."""

from app.agents.critic import find_citations, rule_check, run_critic
from app.agents.planner import run_planner
from app.agents.researcher import run_researcher
from app.agents.writer import run_writer
from app.prompts import CRITIC_SYSTEM, PLANNER_SYSTEM, format_passages
from app.state import initial_state
from tests.fakes import (APPROVE, GOOD_DRAFT, REJECT, FakeLLM, failing_fetch, fake_fetch,
                         fake_search)

# ---------------------------------------------------------------- Planner


def test_planner_parses_good_json():
    llm = FakeLLM(plans=[{"sub_questions": [" Q1 ", "Q2", "", "Q3"]}])
    update = run_planner(initial_state("topic"), llm)
    assert update["sub_questions"] == ["Q1", "Q2", "Q3"]
    assert update["events"][0]["agent"] == "planner"


def test_planner_retries_once_after_broken_json():
    llm = FakeLLM(plans=[ValueError("broken JSON"), {"sub_questions": ["Q1", "Q2", "Q3"]}])
    assert run_planner(initial_state("topic"), llm)["sub_questions"] == ["Q1", "Q2", "Q3"]
    assert llm.count(PLANNER_SYSTEM) == 2


def test_planner_falls_back_to_topic():
    llm = FakeLLM(plans=[ValueError("broken"), {"wrong_key": []}])
    assert run_planner(initial_state("EVs in India"), llm)["sub_questions"] == ["EVs in India"]


def test_planner_keeps_at_most_five():
    llm = FakeLLM(plans=[{"sub_questions": [f"Q{i}" for i in range(8)]}])
    assert len(run_planner(initial_state("t"), llm)["sub_questions"]) == 5


# ---------------------------------------------------------------- Researcher


def researcher_state(questions):
    return {**initial_state("solar"), "sub_questions": questions}


def test_researcher_dedupes_urls_and_gives_stable_ids():
    fetched = []

    def counting_fetch(url):
        fetched.append(url)
        return fake_fetch(url)

    update = run_researcher(researcher_state(["solar power growth", "solar power India"]),
                            fake_search, counting_fetch, max_pages=10)
    # both sub-questions find the same 2 sites: each is fetched once and gets one id
    assert len(fetched) == 2
    assert [s["id"] for s in update["sources"]] == [1, 2]
    assert len(update["notes"]) == 2
    for note in update["notes"]:
        assert 1 <= len(note["passages"]) <= 3
        assert all(p["source_id"] in (1, 2) for p in note["passages"])


def test_researcher_respects_page_budget():
    fetched = []

    def counting_fetch(url):
        fetched.append(url)
        return fake_fetch(url)

    run_researcher(researcher_state(["solar power"]), fake_search, counting_fetch, max_pages=1)
    assert len(fetched) == 1


def test_researcher_keeps_a_second_source_when_one_page_dominates():
    long_page = " ".join(["Solar power growth in India is fast."] * 120)  # many strongly matching chunks
    short_page = "Solar power growth also depends on grid upgrades and storage."

    def fetch(url):
        return long_page if "solar" in url else short_page

    update = run_researcher(researcher_state(["solar power growth"]), fake_search, fetch, max_pages=10)
    used = {p["source_id"] for p in update["notes"][0]["passages"]}
    assert used == {1, 2}


def test_researcher_falls_back_to_snippets():
    update = run_researcher(researcher_state(["solar power"]), fake_search, failing_fetch, max_pages=10)
    texts = [p["text"] for p in update["notes"][0]["passages"]]
    assert "Solar power snippet one." in texts
    assert update["sources"]  # snippets still get source ids, so they can be cited


# ---------------------------------------------------------------- Writer


def test_writer_first_draft_then_revision():
    state = {**initial_state("solar"), "sub_questions": ["Q1"],
             "notes": [{"sub_question": "Q1", "passages": [{"source_id": 1, "text": "Solar grew."}]}]}
    llm = FakeLLM(drafts=["```markdown\n" + GOOD_DRAFT + "\n```"])

    first = run_writer(state, llm)
    assert first["draft"] == GOOD_DRAFT  # code fences removed
    assert first["revision_count"] == 0

    state.update(draft=first["draft"], critique=REJECT)
    second = run_writer(state, llm)
    assert second["revision_count"] == 1
    assert REJECT["issues"][0] in llm.calls[-1][1]  # the Critic's issue reached the prompt


# ---------------------------------------------------------------- Critic


def test_find_citations():
    assert find_citations("a [1] b [2, 3] c [12]") == [1, 2, 3, 12]


def test_rule_check_passes_good_draft():
    assert rule_check(GOOD_DRAFT, [1, 2]) == []


def test_rule_check_catches_fake_citation():
    issues = rule_check(GOOD_DRAFT.replace("[2].", "[9]."), [1, 2])
    assert any("[9]" in issue for issue in issues)


def test_rule_check_catches_uncited_number():
    draft = GOOD_DRAFT.replace("in 2024 [1][2].", "in 2024.")
    issues = rule_check(draft, [1, 2])
    assert any("no citation" in issue and "2024" in issue for issue in issues)


def test_rule_check_ignores_names_with_digits_and_statements_about_sources():
    draft = GOOD_DRAFT.replace(
        "## Conclusion",
        "V2G pilots are expanding.\nThe sources do not give a forecast for 2030.\n\n## Conclusion",
    )
    assert rule_check(draft, [1, 2]) == []


def test_rule_check_catches_missing_sections():
    issues = rule_check("Solar is big [1].", [1])
    assert any("Summary" in i for i in issues) and any("Conclusion" in i for i in issues)


def critic_state(draft):
    return {**initial_state("solar"), "draft": draft,
            "sources": [{"id": 1}, {"id": 2}],
            "notes": [{"sub_question": "Q", "passages": [{"source_id": 1, "text": "Solar grew."}]}]}


def test_critic_approves_when_both_layers_pass():
    update = run_critic(critic_state(GOOD_DRAFT), FakeLLM(verdicts=[APPROVE]), max_revisions=2)
    assert update["critique"] == {"approved": True, "issues": []}


def test_critic_rejects_on_llm_issues():
    update = run_critic(critic_state(GOOD_DRAFT), FakeLLM(verdicts=[REJECT]), max_revisions=2)
    assert update["critique"]["approved"] is False
    assert update["critique"]["issues"] == REJECT["issues"]


def test_critic_rejects_on_rule_issues_even_if_llm_approves():
    update = run_critic(critic_state(GOOD_DRAFT.replace("[2].", "[9].")), FakeLLM(verdicts=[APPROVE]), 2)
    assert update["critique"]["approved"] is False


def test_critic_asks_for_more_reasoning():
    llm = FakeLLM(verdicts=[APPROVE])
    run_critic(critic_state(GOOD_DRAFT), llm, max_revisions=2)
    assert llm.efforts[CRITIC_SYSTEM] == "medium"


def test_repeated_passage_is_shown_once():
    shared = {"source_id": 1, "text": "Solar capacity doubled."}
    notes = [{"sub_question": "Q1", "passages": [shared]},
             {"sub_question": "Q2", "passages": [shared, {"source_id": 2, "text": "Wind grew."}]}]
    text = format_passages(notes)
    assert text.count("Solar capacity doubled.") == 1
    assert "[1] (same passage as shown above)" in text
    assert "[2] Wind grew." in text


def test_critic_survives_broken_llm_json():
    update = run_critic(critic_state(GOOD_DRAFT), FakeLLM(verdicts=[ValueError("bad")]), 2)
    assert update["critique"]["approved"] is True  # rules passed, LLM layer skipped
    assert update["events"][0]["data"]["llm_checked"] is False


def test_writer_normalizes_fullwidth_citations():
    from app.agents.writer import _normalize_citations
    text = "Demand grows\u30101\u3011. Grid is weak\u30103\u2020L1-L4\u3011\u30105\u3011. Both\u30101, 2\u3011."
    assert _normalize_citations(text) == "Demand grows[1]. Grid is weak[3][5]. Both[1, 2]."


def test_critic_approves_when_only_minor_issues():
    minor_only = {"issues": [{"severity": "minor", "problem": "Rounds 23.4% to 23%."}]}
    update = run_critic(critic_state(GOOD_DRAFT), FakeLLM(verdicts=[minor_only]), max_revisions=2)
    assert update["critique"] == {"approved": True, "issues": []}
    assert update["events"][0]["data"]["minor_issues"] == ["Rounds 23.4% to 23%."]


def test_critic_rejects_on_major_issue_and_keeps_minor_separate():
    mixed = {"issues": [{"severity": "major", "problem": "Invented 40% figure."},
                        {"severity": "minor", "problem": "Loose wording."}]}
    update = run_critic(critic_state(GOOD_DRAFT), FakeLLM(verdicts=[mixed]), max_revisions=2)
    assert update["critique"] == {"approved": False, "issues": ["Invented 40% figure."]}