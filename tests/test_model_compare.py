"""Comparing Hugging Face models with malloc(). The models themselves are replaced, so nothing is downloaded."""
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from app import accuracy, model_compare as mc


def result(*statuses, decision="apply", dealbreakers=()):
    return {"decision": decision, "headline": "x", "score": 4.5, "scam_flags": [], "dealbreakers": list(dealbreakers), "requirements": [
        {"requirement": f"Skill {i}", "importance": "must", "job_quote": "q", "status": s, "resume_quote": None if s == "missing" else "quote"}
        for i, s in enumerate(statuses)]}


def test_long_texts_are_split_into_pieces_the_model_can_read():
    pieces = mc._chunks("\n".join(["word " * 50] * 20))
    assert len(pieces) > 1 and all(len(p) <= mc.CHUNK + 1 for p in pieces)
    assert mc._chunks("short") == ["short\n"]


def test_cut_offs_are_learned_from_the_other_jobs():
    values = [.1, .15, .2, .5, .52, .55, .8, .85, .9]
    labels = ["skip"] * 3 + ["maybe"] * 3 + ["apply"] * 3
    assert mc.answers_from_similarity(values, labels) == labels
    # The only "apply" cannot be learned from the other jobs, so it must not be answered correctly.
    assert mc.answers_from_similarity([.1, .2, .9], ["skip", "skip", "apply"])[2] == "skip"


def test_nli_lowers_requirements_that_the_quote_does_not_prove():
    asked = []

    def judge(pairs):
        asked.extend(pairs)
        return ["entailment"] * 3 + ["neutral"] * 3 + ["contradiction"] * 3
    answers = mc.recheck_with_nli([result("met", "met", "met"), result("met", "met", "met"), result("met", "met", "met")], judge)
    assert answers == ["apply", "maybe", "skip"]
    assert asked[0] == ("quote", "This person has experience with Skill 0.")


def test_nli_keeps_dealbreakers_and_answers_without_evidence():
    blocked = result("met", "met", "met", dealbreakers=[{"reason": "Needs 5 years", "job_quote": "5 years"}])
    answers = mc.recheck_with_nli([blocked, result(decision="skip")], lambda pairs: ["entailment"] * len(pairs))
    assert answers == ["skip", "skip"]


def test_the_compare_step_writes_one_row_per_method(tmp_path, capsys):
    jobs = [{"id": str(i), "url": f"https://x.com/{i}", "description": "Python"} for i in (1, 2, 3)]
    for name, data in {"jobs": jobs, "labels": {"1": "apply", "2": "skip"}, "results": {"1": result("met"), "2": result("met")}}.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(data))
    (tmp_path / "resume.txt").write_text("resume")
    (tmp_path / "config.json").write_text("{}")
    with patch.object(mc, "similarities", return_value=[.9, .1]), patch.object(mc, "recheck_with_nli", return_value=["apply", "skip"]), \
         patch.object(mc, "classify", return_value=["apply", "apply"]):
        accuracy.compare_models(tmp_path, tmp_path)
    text = (tmp_path / "models.md").read_text("utf-8")
    assert "| malloc() | 1 of 2 (50%) |" in text and "| malloc() + NLI check | 2 of 2 (100%) |" in text
    assert text.count("| Trained classifier | 1 of 2") == 1 and "Job" not in text


def test_a_folder_without_a_model_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="config.json"):
        accuracy.compare_models(tmp_path, tmp_path)


def test_the_notebook_and_the_app_cut_texts_the_same_way():
    notebook = (Path(__file__).parent.parent / "notebooks" / "train_fit_model.ipynb").read_text("utf-8")
    assert f"CHARS, TOKENS = {mc.FIT_CHARS}, {mc.FIT_TOKENS} " in notebook
    assert all(label in notebook for label in mc.FIT_LABELS)
