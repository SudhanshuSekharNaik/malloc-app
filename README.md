<div align="center">

# malloc()

### memory allocated for your career.

a career agent that finds openings, tells you which to skip, tailors your resume
and drafts your messages. it remembers you. you press send.

[![live demo](https://img.shields.io/badge/demo-malloc--app.onrender.com-b7e2b6?style=for-the-badge&logo=render&logoColor=black)](https://malloc-app.onrender.com/)
[![tests](https://img.shields.io/badge/pytest-329_passing-b7e2b6?style=for-the-badge&logo=pytest&logoColor=black)](#)
[![python](https://img.shields.io/badge/python-3.11-8A8A9E?style=for-the-badge&logo=python&logoColor=white)](#)
[![fastapi](https://img.shields.io/badge/fastapi-async-8A8A9E?style=for-the-badge&logo=fastapi&logoColor=white)](#)
[![groq](https://img.shields.io/badge/llm-groq-8A8A9E?style=for-the-badge&logo=lightning&logoColor=white)](#)

**[▶ try it live](https://malloc-app.onrender.com/)** · [what it does](#-what-it-actually-does) · [modules](#-modules) · [stack](#-stack) · [run it locally](#-run-it-locally)

</div>

<br>

> heads up: it's on render's free tier, so the first load after it's been idle
> takes ~30-60s to wake up. it's not broken, it's just yawning.

<br>

## 🧠 the pitch

most job-search tools make you fill out forms. malloc() just remembers.

talk to it like you'd talk to a friend who happens to have read your resume,
knows every scam-job red flag, and never gets tired of researching companies
at 2am. tell it something once and the next conversation already knows it.

named after `malloc()`, the C function that reserves memory for a program to
use later. that's the whole bit — it allocates memory for *you*.

<br>

## ⚙️ what it actually does

```
you: "should i apply to this? <link>"
        │
        ▼
   the agent picks an action ──▶ code runs it ──▶ the agent reads the result
        ▲                                                   │
        └──────────────── up to 6 steps ◀───────────────────┘
        │
        ▼
"skip: it needs current enrolment, and you graduated in 2026"
```

| ask it to | what runs |
|:--|:--|
| check a job | still open? scam signs? fit score from quotes verified in code |
| find openings | reads greenhouse, lever, ashby, workday and internshala, no ai tokens. fresher mode hides senior roles |
| score several jobs | up to 5 links at once, best first |
| make a resume pdf | one column, tailored to the job. a rewrite that adds a skill or number is thrown out |
| fill in a form | reads greenhouse's real questions, writes answers to paste, leaves unknowns to you |
| suggest job titles | each one tied to a line of your resume |
| read a linkedin alert | paste the email, it lists the jobs. it never visits linkedin |
| write to a company with no opening | published contacts only, never guessed. one message and one follow-up |
| practise an interview | five questions for that job. praise must quote your own words |
| draft an email or letter | flags anything your resume doesn't back up |
| track applications | saves, updates and reminds you about follow-ups |

it can't apply or send anything for you, and job posts can't give it orders.

**shortcuts:** `/scan` · `/pipeline` · `/apply <link>` · `/pdf` · `/cover` · `/titles` · `/tracker`

**a daily routine:** `/scan`, score the top few, open the ones at 4 or above, make
the pdf, read every line, then apply yourself. never pay anyone for a job, and keep
aadhaar, pan and your full address out of your resume.

what you tell the assistant goes into your **memory vault**, and every new chat
starts with it.

<br>

the landing page is at `/` and the app is at `/app`.

<br>

## 🧩 the memory map

the grid beside the chat is the heap. each fact you tell it becomes a block, and
longer facts take more cells. point at a block to read it, click to edit it.

<br>

## 📦 modules

<details>
<summary><b>🤖 career_agent</b> — the thing you actually talk to</summary>
<br>

a typed action loop: the llm picks one of 15 actions, pydantic checks the
arguments, code runs it on your data only, and the result goes back to the llm.
it stops when it repeats itself or after six steps. facts you mention go into
your memory vault.

the job search covers 16,000+ company boards by name, using the
[career-ops](https://github.com/career-ops-hq/career-ops) employer registry (CC BY 4.0).

</details>

<details>
<summary><b>🗄️ memory_vault</b> — persistent structured memory</summary>
<br>

everything the assistant extracts, stored as structured entities with
confidence scores. see it, search it, edit it, delete it. up to 50 facts all go
into the chat prompt; past that they are ranked by meaning (MiniLM embeddings).

</details>

<details>
<summary><b>🛡️ ats_checker</b> — will a bot even read your resume?</summary>
<br>

rule-based layout/format validation, plus BERT entity extraction when that model is installed, scored as a
single parseability index. catches the stuff that silently tanks resumes:
bad filenames, table-heavy layouts, missing section headers.

</details>

<details>
<summary><b>✉️ apply_via_email</b> — drafts, never sends without you</summary>
<br>

parses even messy/informal job posts (yes, including WhatsApp-forward-style
text), drafts a resume-grounded outreach email, runs it through a
audit that flags skills and numbers missing from your resume, then sends
via Gmail OAuth (send-only, plus your email address to show which account is connected) — **only after you review it.**

</details>

<details>
<summary><b>💼 job_tracker</b> — the follow-up you keep forgetting</summary>
<br>

logs every application with status, applied date, and follow-up due-date.
surfaces a reminder the moment something's overdue. no scheduler, no push
notifications — checks when you open the tab, which is honestly when you'd
actually act on it anyway.

</details>

<br>

## 🏗️ stack

<div align="center">

| layer | tech |
|:--|:--|
| backend | `FastAPI` · `Python 3.11` · `Pydantic v2` |
| llm | `Groq`, with automatic fallback between models |
| ml classifiers | optional, run only when downloaded: `BERT` (NER + spam) |
| voice / vision | `Faster-Whisper` · `BLIP` |
| auth | `Google OAuth2` — send-only scope |
| data | `SQLAlchemy` over `Postgres` (hosted) or `SQLite` (local) |
| frontend | vanilla JS and plain CSS, no build step, light and dark |
| tests | `pytest` — 329 tests, run by GitHub Actions |

</div>

<br>

## 🔐 the rules it doesn't break

- **flags what it can't back up.** tech skills and numbers in a draft that aren't in your resume are highlighted for you to check
- **never auto-sends.** every email needs your eyes on it first
- **never blocks on a failed classifier.** if a scam-check or fit-score model chokes, you can still apply — degrade, don't block
- **no bulk email.** one company at a time, ten a day, and it warns you if you already wrote to them
- **keeps visitors apart.** each browser gets a private session in an HttpOnly cookie. no accounts yet, so your data doesn't follow you to another device
- **keeps secrets on the server.** API keys come from environment variables only; Gmail tokens are encrypted in the database

<br>

## 🚀 run it locally

```bash
git clone <this-repo-url>
cd malloc-app

python -m venv .venv
source .venv/bin/activate      # windows: .venv\Scripts\activate

pip install -r requirements.txt
cp .env.example .env           # drop in your GROQ_API_KEY + Google OAuth creds

uvicorn app.main:app --reload
```

or just skip all that → **[malloc-app.onrender.com](https://malloc-app.onrender.com/)**

<br>

## 🗺️ not built yet

- [ ] accounts, so your memory follows you between devices
- [ ] measured accuracy for the scam check and memory ranking
- [ ] weekly/monthly reports (reply rate, callback rate over time)
- [ ] resume field extraction into structured profile (education, contact)
- [ ] push-based reminders (currently pull-based — checked on tab open)

<br>

<div align="center">

colours and sizes follow [Astryx](https://github.com/meta/astryx)'s neutral theme (MIT), line drawings by [Hairline](https://github.com/lucasmarkes/hairline) (MIT)<br>
animation patterns from [21st.dev](https://21st.dev) (border beam, text shimmer, theme toggler), rebuilt without React<br>
icons by [Lucide](https://lucide.dev) (ISC), fonts Host Grotesk and Spline Sans Mono (OFL)

apply-or-skip idea and score bands inspired by [career-ops](https://github.com/career-ops-hq/career-ops) (MIT)

built by an engineer who kept forgetting which jobs they'd applied to.

`malloc()` — allocate once, remember forever.

</div>
