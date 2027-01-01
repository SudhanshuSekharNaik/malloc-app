"""Compares small Hugging Face models with malloc() on the jobs labelled for app/accuracy.py.

  python -m app.accuracy compare                                 embeddings and the NLI check
  python -m app.accuracy compare --fit-model malloc-fit-model    also the classifier from notebooks/train_fit_model.ipynb

The models run on this computer. Nothing is sent anywhere.
"""
from pathlib import Path
from typing import Optional

from app.services.job_verdict import Dealbreaker, Requirement, _decide, calculate_score

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
NLI_MODEL = "cross-encoder/nli-deberta-v3-small"
CHUNK = 1000  # characters. The embedding model reads at most 512 tokens at once
FIT_CHARS = 3000  # of each text, the same as in the training notebook
FIT_TOKENS = 1536
FIT_LABELS = {"Good Fit": "apply", "Potential Fit": "maybe", "No Fit": "skip"}


# --- Embeddings --------------------------------------------------------------

def _chunks(text: str) -> list[str]:
    """Groups whole lines into pieces the model can read."""
    pieces = [""]
    for line in text.splitlines():
        if pieces[-1] and len(pieces[-1]) + len(line) > CHUNK:
            pieces.append("")
        pieces[-1] += line[:CHUNK] + "\n"
    return [p for p in pieces if p.strip()] or [text]


def similarities(resume: str, descriptions: list[str]) -> list[float]:
    """For each part of a job, the closest part of the resume, averaged."""
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(EMBEDDING_MODEL)
    mine = model.encode(_chunks(resume), normalize_embeddings=True)
    return [float((model.encode(_chunks(text[:8000]), normalize_embeddings=True) @ mine.T).max(axis=1).mean()) for text in descriptions]


def _by_cut_offs(value: float, low: float, high: float) -> str:
    return "apply" if value >= high else "maybe" if value >= low else "skip"


def answers_from_similarity(values: list[float], labels: list[str]) -> list[str]:
    """A similarity needs cut-offs to become an answer. For each job they are chosen on the other jobs, never on itself."""
    answers = []
    for i, value in enumerate(values):
        others = [(v, label) for j, (v, label) in enumerate(zip(values, labels)) if j != i]
        known = sorted({v for v, _ in others})
        cuts = [float("-inf"), *((a + b) / 2 for a, b in zip(known, known[1:])), float("inf")]
        pairs = ((low, high) for n, low in enumerate(cuts) for high in cuts[n:])
        low, high = max(pairs, key=lambda p: sum(_by_cut_offs(v, *p) == label for v, label in others))
        answers.append(_by_cut_offs(value, low, high))
    return answers


# --- NLI ---------------------------------------------------------------------

def entailments(pairs: list[tuple[str, str]]) -> list[str]:
    """Says for each (resume quote, claim) whether the quote proves the claim: entailment, neutral or contradiction."""
    from sentence_transformers import CrossEncoder

    model = CrossEncoder(NLI_MODEL)
    names = {int(i): name.lower() for i, name in model.model.config.id2label.items()}
    return [names[int(row.argmax())] for row in model.predict(pairs)]


def recheck_with_nli(results: list[dict], judge=entailments) -> list[str]:
    """Scores malloc()'s own evidence again, lowering each requirement whose quote does not prove it."""
    checked = [[Requirement(**r) for r in result["requirements"]] for result in results]
    quoted = [r for requirements in checked for r in requirements if r.status != "missing" and r.resume_quote]
    verdicts = judge([(r.resume_quote, f"This person has experience with {r.requirement}.") for r in quoted]) if quoted else []
    for requirement, said in zip(quoted, verdicts):
        if said == "contradiction":
            requirement.status = "missing"
        elif said == "neutral":
            requirement.status = "partial"
    return [
        _decide(calculate_score(requirements), [Dealbreaker(**d) for d in result["dealbreakers"]], result["scam_flags"])[0]
        if requirements else result["decision"]  # nothing to check again
        for requirements, result in zip(checked, results)
    ]


# --- The trained classifier --------------------------------------------------

def classify(folder: str, resume: str, descriptions: list[str]) -> list[str]:
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(folder)
    model = AutoModelForSequenceClassification.from_pretrained(folder).float().eval()
    answers = []
    for text in descriptions:
        inputs = tokenizer(text[:FIT_CHARS], resume[:FIT_CHARS], truncation=True, max_length=FIT_TOKENS, return_tensors="pt")
        with torch.no_grad():
            best = int(model(**inputs).logits[0].argmax())
        answers.append(FIT_LABELS[model.config.id2label[best]])
    return answers


# --- The table ---------------------------------------------------------------

def table(labels: list[str], methods: dict[str, list[str]]) -> str:
    from app.accuracy import likely_range

    total = len(labels)
    lines = [f"# Which method agrees with me most, on {total} jobs", "",
             "| Method | Agrees | Likely range | Said apply when I said skip |", "|:--|--:|--:|--:|"]
    for name, answers in methods.items():
        right = sum(mine == said for mine, said in zip(labels, answers))
        low, high = likely_range(right, total)
        wrong = sum(mine == "skip" and said == "apply" for mine, said in zip(labels, answers))
        lines.append(f"| {name} | {right} of {total} ({right / total:.0%}) | {low:.0%} to {high:.0%} | {wrong} |")
    lines += ["", "When two ranges overlap a lot, this many jobs cannot show which method is better."]
    return "\n".join(lines) + "\n"


def compare_models(jobs: list[dict], labels: dict, results: dict, resume: str, fit_model: Optional[Path]) -> str:
    used = [job for job in jobs if job["id"] in labels and job["id"] in results]
    mine, said = [labels[j["id"]] for j in used], [results[j["id"]] for j in used]
    texts = [j["description"] for j in used]
    methods = {f"Always \"{(common := max(sorted(set(mine)), key=mine.count))}\"": [common] * len(mine)}
    print("Comparing by meaning. The first run downloads the models...")
    methods["Embeddings only (bge-small)"] = answers_from_similarity(similarities(resume, texts), mine)
    methods["malloc()"] = [r["decision"] for r in said]
    print("Checking the quotes with NLI...")
    methods["malloc() + NLI check"] = recheck_with_nli(said)
    if fit_model:
        print("Running your classifier. This can take a few minutes without a graphics card...")
        methods["Trained classifier"] = classify(str(fit_model), resume, texts)
    return table(mine, methods)
