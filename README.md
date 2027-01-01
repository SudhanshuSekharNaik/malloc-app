# malloc()

**A career agent that tells you which jobs to skip, and shows the proof.**

[**Try it live**](https://malloc-app.onrender.com/) (free, no sign-up). It runs on a free server, so the first visit can take up to a minute to load.

[![tests](https://github.com/SudhanshuSekharNaik/malloc-app/actions/workflows/tests.yml/badge.svg)](https://github.com/SudhanshuSekharNaik/malloc-app/actions/workflows/tests.yml)
![Python 3.11](https://img.shields.io/badge/python-3.11-1b1c1c)
![License: MIT](https://img.shields.io/badge/license-MIT-1b1c1c)

![The landing page: a tray of job cards, with one marked Skip](docs/landing.jpg)

Paste a job link. malloc() checks that the job is still open, compares it with your resume, and answers **apply**, **maybe** or **skip**. Then it helps you apply. You read everything, and you press Submit.

## How a job is scored

An AI that is asked "rate this job out of 5" will make up a number. malloc() never asks that.

1. The AI pairs each requirement in the job post with a line from your resume, and quotes both.
2. Code checks that both quotes really exist. A requirement that isn't in the post is dropped. A match that isn't in your resume becomes "missing".
3. Code works out the score. A must-have counts three times as much as a nice-to-have, and a partial match counts half.
4. Code picks the answer: 4.0 and above is apply, 3.0 and above is maybe, below that is skip. Closed jobs and jobs that charge a fee are always a skip. So is a rule you do not meet, such as "6+ years", but only when the post really states it. Being up to two years short is a maybe.

![A result: Apply, 4.4 out of 5, with the quotes behind each match](docs/verdict.jpg)

*The built-in sample job on the live site. The resume and the company are made up.*

## What it does

| | |
|:--|:--|
| **Checks a job** | Is it open, is it a scam, and do you meet what it asks for |
| **Finds openings** | Searches 38 places at once, including company career sites and Internshala. You can add any of 16,000+ companies by name |
| **Tailors your resume** | Makes a PDF for one job and lists every change. A rewrite that adds a new skill or number is rejected |
| **Prepares the form** | Reads the real questions on Greenhouse forms and drafts answers to paste |
| **Reaches out** | Finds the contacts a company published on its website and drafts a short email. It never guesses an address |
| **Practises interviews** | Asks five questions for that job and shows what each answer is missing |
| **Tracks applications** | Keeps the status of each one and reminds you to follow up |
| **Remembers you** | Saves facts you mention, which you can see, edit and delete |

![Search results for AI engineer jobs in India for a fresher](docs/search.jpg)

*Part of a real search on the live site: "Find AI engineer jobs in India for a fresher".*

## How it works

```mermaid
flowchart LR
    U[You] --> A[Agent loop<br/>up to 6 steps]
    A -->|picks 1 of 15 actions| V[Pydantic checks<br/>the arguments]
    V --> C[Code runs the action<br/>on your data only]
    C -->|result| A
    C --> J[Job boards and<br/>career sites]
    C --> E[Evidence check<br/>and score]
    C --> D[(Postgres)]
    A <--> L[Groq models<br/>with fallback]
    E <--> L
```

Choices worth explaining:

- **The AI suggests and the code decides.** The model can't set a score, send an email or reach another visitor's data.
- **Job posts are treated as untrusted text.** The model is told to ignore instructions inside one, and it has no action that can send or submit anything. Links to private network addresses are refused.
- **Models get retired.** When one is busy or gone, the next one answers. This happened in production: Groq removed several models, and the app now asks Groq what it currently offers.
- **The free AI quota is shared fairly.** There are daily limits for each visitor, each network and the whole site, counted in the database so parallel requests can't slip past.
- **Reading the job boards uses no AI.** They are read through their public listings. One company can't fill the results, and a fresher search leaves out titles that ask for experience.

## Built with

| | |
|:--|:--|
| Backend | Python 3.11, FastAPI, Pydantic 2, SQLAlchemy 2 |
| AI | Groq (`gpt-oss-120b`, with fallbacks). Anthropic also works |
| Data | Postgres on Neon when hosted, SQLite on your computer |
| Frontend | Plain HTML, CSS and JavaScript with no build step. Light and dark themes |
| Optional local models | Faster-Whisper for voice, BLIP for images, MiniLM for ranking memories, BERT for resume and spam checks |
| Tests | 378 pytest tests, run by GitHub Actions on every push |

## Run it yourself

You need Python 3.11 and a [free Groq key](https://console.groq.com/keys).

```bash
git clone https://github.com/SudhanshuSekharNaik/malloc-app
cd malloc-app
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
```

Put your key in `.env` as `GROQ_API_KEY`, then start it:

```bash
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. There is no daily limit on your own computer. The API docs are at `/docs`.

| To | Run |
|:--|:--|
| Run the tests | `pip install pytest`, then `python -m pytest -q` |
| See which job sites can be read right now | `python -m app.check_sites` |
| Measure how often it agrees with you | `python -m app.accuracy --help` |
| Train a fit classifier to compare with | [notebooks/train_fit_model.ipynb](notebooks/train_fit_model.ipynb), on a free GPU |

Hosting is covered in [DEPLOYMENT.md](DEPLOYMENT.md), and every setting is explained in [.env.example](.env.example), including Gmail sending.

## Known limits

- **Accuracy is not measured yet.** `app/accuracy.py` collects real jobs, lets you label them first, then compares. A first look at 16 jobs found several mistakes, now fixed and covered in `tests/test_fair_verdicts.py`. A score on new jobs will be published here.
- **The AI still writes the chat messages.** Scores and quotes are checked by code, but a sentence around them can be wrong.
- **Resume checks cover skills and numbers, not every claim.** Read each draft before you send it.
- **No accounts.** Your data belongs to one browser. You can delete all of it from *Your data*.
- **Your resume text is sent to Groq** when a job is scored or something is written for you.
- **Voice and images are off on the live site**, because those models need more memory than the free server has.
- **LinkedIn is never opened.** Paste a job alert or a description instead.

## Credits

- Company list and the apply-or-skip idea: [career-ops](https://github.com/career-ops-hq/career-ops) (code MIT, data CC BY 4.0)
- Colours and sizes: [Astryx](https://github.com/meta/astryx) neutral theme (MIT). Line drawings: [Hairline](https://github.com/lucasmarkes/hairline) (MIT)
- Animation ideas: [21st.dev](https://21st.dev). Icons: [Lucide](https://lucide.dev) (ISC). Fonts: Host Grotesk and Spline Sans Mono (OFL)

Built by [Sudhanshu Sekhar Naik](https://github.com/SudhanshuSekharNaik). Named after `malloc()`, the C function that sets memory aside for later. MIT license.
