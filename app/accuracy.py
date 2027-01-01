"""Measures how often malloc() agrees with a person about real jobs.

  python -m app.accuracy collect "C:/path/to/resume.pdf"   finds about 40 current jobs
  python -m app.accuracy label                             opens a page where you label them
  python -m app.accuracy run                               lets malloc() judge the same jobs
  python -m app.accuracy report                            compares the two
  python -m app.accuracy compare                           compares Hugging Face models too (app/model_compare.py)

Label before you run, so malloc()'s answer cannot influence yours. Everything stays in the evaluation folder, which
git ignores, because it holds your resume.
"""
import argparse
import json
import random
import threading
import time
import webbrowser
from collections import Counter
from math import sqrt
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel

from app.services.evidence import normalise
from app.services.job_boards import Opening, search_openings, starter_boards
from app.services.job_verdict import Verdict, judge_job
from app.services.liveness import Liveness, check_liveness
from app.services.resume_parser import extract_resume_text
from app.services.scraper import only_the_job

APP = Path(__file__).parent
CHOICES = ("apply", "maybe", "skip")
PLACES = ["India", "Bengaluru", "Bangalore", "Hyderabad", "Pune", "Mumbai", "Delhi", "Gurugram", "Gurgaon", "Noida", "Chennai", "Remote"]
YOUR_FIELD = ["AI engineer", "ML engineer", "machine learning", "AI/ML", "data scientist", "computer vision", "generative AI", "NLP", "LLM"]
OTHER_FIELDS = ["backend", "software engineer", "data engineer", "data analyst", "frontend", "DevOps", "QA", "product manager", "sales", "marketing"]
# A list of only good matches would prove little, so senior jobs and other fields are included on purpose.
GROUPS = [(YOUR_FIELD, "fresher", 18), (YOUR_FIELD, "any", 10), (OTHER_FIELDS, "fresher", 12)]
MIN_DESCRIPTION = 400
MIN_RESUME = 300
PORT = 8010
RETRY_WAITS = (30, 60)  # seconds to wait when the free AI limit per minute is reached


class Label(BaseModel):
    id: str
    label: Literal["apply", "maybe", "skip"]


def _load(path: Path, default):
    return json.loads(path.read_text("utf-8")) if path.exists() else default


def _save(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")


def _jobs(folder: Path) -> list[dict]:
    jobs = _load(folder / "jobs.json", [])
    if not jobs:
        raise SystemExit("There are no jobs yet. Run the collect step first.")
    return [{**job, "description": only_the_job(job["url"], job["description"])} for job in jobs]


# --- Collect -----------------------------------------------------------------

def _readable(openings: list[Opening], wanted: int, seen: set[str]) -> list[dict]:
    """Keeps the first openings whose full description can be read."""
    jobs = []
    for opening in openings:
        if len(jobs) == wanted:
            break
        name = normalise(f"{opening.company} {opening.title}")
        if opening.url in seen or name in seen:
            continue
        seen.update((opening.url, name))
        found = check_liveness(opening.url)
        if found.status == "closed" or len(found.description) < MIN_DESCRIPTION:
            continue
        jobs.append({"url": opening.url, "company": opening.company, "title": opening.title, "location": opening.location,
                     "description": found.description, "liveness": found.model_dump(mode="json", exclude={"description"})})
        print(f"  {opening.title}, {opening.company}")
    return jobs


def collect(folder: Path, resume: Path) -> None:
    if (folder / "jobs.json").exists():
        raise SystemExit(f"Jobs were already collected. To start again, delete the {folder} folder or add --folder another-name.")
    if not resume.is_file():
        raise SystemExit(f"No file at {resume}")
    text = extract_resume_text(resume.read_bytes(), resume.name) if resume.suffix.lower() in (".pdf", ".txt", ".md") else ""
    if len(text.strip()) < MIN_RESUME:
        raise SystemExit("No text could be read from that resume. Use a PDF with selectable text, or a .txt file.")

    jobs, seen = [], set()
    for keywords, level, wanted in GROUPS:
        print(f"Looking for {wanted} jobs...")
        found = search_openings(starter_boards(), keywords, PLACES, [], level=level, limit=wanted * 4)
        jobs += _readable(found.openings, wanted, seen)
    if not jobs:
        raise SystemExit("No job site could be read. Check your internet connection and try again.")
    random.Random(7).shuffle(jobs)  # so the order says nothing about the group
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "resume.txt").write_text(text, "utf-8")
    _save(folder / "jobs.json", [{"id": str(i), **job} for i, job in enumerate(jobs, 1)])
    print(f"\nSaved {len(jobs)} jobs. Next: python -m app.accuracy label")


# --- Label -------------------------------------------------------------------

def label_app(folder: Path):
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    jobs, path = _jobs(folder), folder / "labels.json"
    app = FastAPI()
    app.mount("/static", StaticFiles(directory=APP / "static"))

    @app.get("/")
    def page():
        return FileResponse(APP / "data" / "label.html")

    @app.get("/jobs")
    def listed():
        shown = ("id", "url", "company", "title", "location", "description")
        return {"jobs": [{k: job[k] for k in shown} for job in jobs], "labels": _load(path, {})}

    @app.post("/labels")
    async def save(choice: Label):  # async, so quick clicks are saved one after the other
        if choice.id not in {job["id"] for job in jobs}:
            raise HTTPException(404)
        _save(path, {**_load(path, {}), choice.id: choice.label})
        return {"ok": True}

    return app


def label(folder: Path) -> None:
    import uvicorn

    app, address = label_app(folder), f"http://127.0.0.1:{PORT}"
    print(f"Label the jobs at {address}. Every click is saved. Press Ctrl+C here when you are done.")
    threading.Timer(1, webbrowser.open, [address]).start()
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


# --- Run ---------------------------------------------------------------------

def _no_answer(verdict: Verdict) -> bool:
    """The AI gave nothing usable. That differs from an honest "too little information to score"."""
    return verdict.headline.startswith("The AI could not score")


def _start_over(folder: Path) -> None:
    """Forgets malloc()'s answers, and reads again the pages that used to give the wrong text."""
    jobs = _jobs(folder)
    for job in jobs:
        if "gh_jid=" in job["url"]:
            found = check_liveness(job["url"])
            if found.description:
                job.update(description=found.description, liveness=found.model_dump(mode="json", exclude={"description"}))
                print(f"Read again: {job['title']}, {job['company']}")
    _save(folder / "jobs.json", jobs)
    (folder / "results.json").unlink(missing_ok=True)


def run(folder: Path, again: bool = False) -> None:
    if again:
        _start_over(folder)
    labels, path = _load(folder / "labels.json", {}), folder / "results.json"
    results = _load(path, {})
    waiting = [job for job in _jobs(folder) if job["id"] in labels and job["id"] not in results]
    if not labels:
        raise SystemExit("Label the jobs first: python -m app.accuracy label")
    resume = (folder / "resume.txt").read_text("utf-8")
    failed = []
    for done, job in enumerate(waiting, 1):
        for wait in (*RETRY_WAITS, None):
            verdict = judge_job(job["description"], resume, [], Liveness(**job["liveness"]), job["url"])
            if not _no_answer(verdict) or wait is None:
                break
            print(f"  The AI is busy. Waiting {wait} seconds...")
            time.sleep(wait)
        if _no_answer(verdict):
            failed.append(job)
            print(f"{done} of {len(waiting)}: no answer for {job['title']}, {job['company']}")
            if len(failed) == 2:
                raise SystemExit("The AI did not answer for two jobs in a row, probably because today's free limit is used up. "
                                 "Finished jobs are saved. Run this again later to continue.")
            continue
        failed = []
        results[job["id"]] = verdict.model_dump(mode="json", exclude={"liveness"})
        _save(path, results)
        print(f"{done} of {len(waiting)}: {job['title']}, {job['company']}")
    print("\nDone. Next: python -m app.accuracy report")


# --- Report ------------------------------------------------------------------

def likely_range(right: int, total: int) -> tuple[float, float]:
    """The Wilson 95% interval: where the true share probably lies, given how few jobs were tested."""
    z, share = 1.96, right / total
    middle = share + z * z / (2 * total)
    spread = z * sqrt(share * (1 - share) / total + z * z / (4 * total * total))
    return (middle - spread) / (1 + z * z / total), (middle + spread) / (1 + z * z / total)


def compare(jobs: list[dict], labels: dict[str, str], results: dict[str, dict]) -> Optional[str]:
    """Returns the report in Markdown, or None when nothing was both labelled and judged."""
    both = [(job, labels[job["id"]], results[job["id"]]) for job in jobs if job["id"] in labels and job["id"] in results]
    if not both:
        return None
    total = len(both)
    pairs = Counter((mine, result["decision"]) for _, mine, result in both)
    right = sum(pairs[c, c] for c in CHOICES)
    low, high = likely_range(right, total)
    common, count = Counter(mine for _, mine, _ in both).most_common(1)[0]
    said_apply = sum(pairs[c, "apply"] for c in CHOICES)
    should_apply = sum(n for (mine, _), n in pairs.items() if mine == "apply")
    answers = [*CHOICES, *(["unknown"] if any(said == "unknown" for _, said in pairs) else [])]

    lines = [
        "# How often malloc() agrees with me", "",
        f"**{right} of {total} jobs ({right / total:.0%}).** With this few jobs, the true figure is probably between {low:.0%} and {high:.0%}.", "",
        f"- Always answering \"{common}\" would score {count / total:.0%}, so malloc() has to beat that.",
        f"- It said apply {said_apply} times. I had labelled {pairs['skip', 'apply']} of those skip.",
        f"- I labelled {should_apply} jobs apply. It said skip for {pairs['apply', 'skip']} of them.", "",
        "| My label | " + " | ".join(f"It said {a}" for a in answers) + " |", "|:--|" + "--:|" * len(answers),
        *(f"| {mine} | " + " | ".join(str(pairs[mine, a]) for a in answers) + " |" for mine in CHOICES), "",
        "Not covered: closed jobs and scams, because job sites list neither. One person wrote the labels.",
    ]
    wrong = [(job, mine, result) for job, mine, result in both if mine != result["decision"]]
    if wrong:
        lines += ["", "## Where we disagreed"]
    for job, mine, result in sorted(wrong, key=lambda w: {w[1], w[2]["decision"]} != {"apply", "skip"}):  # the worst first
        score = f", {result['score']}" if result["score"] else ""
        lines += ["", f"**{job['title']}, {job['company']}**: I said {mine}, it said {result['decision']}{score}", f"- {job['url']}",
                  f"- {result['headline']}"]
        lines += [f"- Dealbreaker: {d['reason']}" for d in result["dealbreakers"]]
        lines += [f"- {r['status'].capitalize()}, {r['importance']}: {r['requirement']}" for r in result["requirements"]]
    return "\n".join(lines) + "\n"


def report(folder: Path) -> None:
    text = compare(_jobs(folder), _load(folder / "labels.json", {}), _load(folder / "results.json", {}))
    if text is None:
        raise SystemExit("Nothing to compare yet. Label the jobs, then use the run step.")
    (folder / "report.md").write_text(text, "utf-8")
    print(text.split("\n## ")[0])
    print(f"Saved with every disagreement in {folder / 'report.md'}")


def compare_models(folder: Path, fit_model: Optional[Path]) -> None:
    from app.model_compare import compare_models as compared

    if fit_model and not (fit_model / "config.json").exists():
        raise SystemExit(f"No trained model in {fit_model}. Give the unzipped folder that holds config.json.")
    jobs, labels, results = _jobs(folder), _load(folder / "labels.json", {}), _load(folder / "results.json", {})
    if not labels.keys() & results.keys():
        raise SystemExit("Nothing to compare yet. Label the jobs, then use the run step.")
    text = compared(jobs, labels, results, (folder / "resume.txt").read_text("utf-8"), fit_model)
    (folder / "models.md").write_text(text, "utf-8")
    print(f"\n{text}\nSaved in {folder / 'models.md'}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.accuracy", description="Measures how often malloc() agrees with you.")
    parser.add_argument("step", choices=["collect", "label", "run", "report", "compare"])
    parser.add_argument("resume", nargs="?", type=Path, help="your resume, only for collect")
    parser.add_argument("--folder", type=Path, default=Path("evaluation"))
    parser.add_argument("--again", action="store_true", help="with run: judge every labelled job again, after the app has changed")
    parser.add_argument("--fit-model", type=Path, help="folder of your trained classifier, only for compare")
    args = parser.parse_args()
    if args.step == "collect":
        if not args.resume:
            parser.error('collect needs your resume: python -m app.accuracy collect "C:/path/to/resume.pdf"')
        collect(args.folder, args.resume)
    elif args.step == "compare":
        compare_models(args.folder, args.fit_model)
    else:
        {"label": label, "run": lambda f: run(f, args.again), "report": report}[args.step](args.folder)


if __name__ == "__main__":
    main()
