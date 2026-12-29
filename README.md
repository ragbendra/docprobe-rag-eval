# DocProbe

**A crash-test lab for document chatbots.**

DocProbe has two parts:

1. **A document bot.** Upload PDF, DOCX or TXT files, ask a question, and get an answer with the passages it came from. If the files do not contain the answer, it should say so.
2. **A tester.** It asks the bot hard questions, marks each answer as pass or fail, says why it failed, and compares two versions of the bot.

**Live demo:** <https://docprobe-jen3.onrender.com>

![Overview screen](assets/screenshots/overview.png)

> **About the numbers in these screenshots:** they come from the offline stand-in, a simple word-matching program used instead of a language model. They show how the app works. They do **not** show how good a real model is.

## Contents
- [Why this project exists](#why-this-project-exists)
- [What is done and what is not](#what-is-done-and-what-is-not)
- [Screens](#screens)
- [How it works](#how-it-works)
- [Tech stack](#tech-stack)
- [Setup](#setup)
- [Deploy a public demo](#deploy-a-public-demo)
- [Configuration](#configuration)
- [Using the app](#using-the-app)
- [Command line tools](#command-line-tools)
- [API](#api)
- [Test cases and labels](#test-cases-and-labels)
- [Results](#results)
- [Failures found](#failures-found)
- [Project layout](#project-layout)
- [Design choices](#design-choices)
- [Limitations](#limitations)
- [Troubleshooting](#troubleshooting)

## Why this project exists
Document bots can sound sure and still be wrong. They may:
- answer a question the files do not cover,
- agree with something false in the question,
- mix up old and new versions of a rule,
- obey instructions hidden inside a document.

Asking a few questions by hand rarely finds these problems, and does not show whether a change made the bot better or worse. DocProbe runs the same set of questions every time, so two versions can be compared fairly.

## What is done and what is not
| Part | State |
|---|---|
| Upload, search, cited answers, agent, API | Built |
| Test case generation, runner, judge, comparison | Built |
| Web UI (six screens) | Built |
| Automated tests | 36 tests, no real model needed |
| Answer quality with a real model | **Not measured yet** (needs an API key) |
| Local embedding model (sentence-transformers) | Code written, never run |
| Docker | Config is valid; images never built or started |
| Online demo | <https://docprobe-jen3.onrender.com> |

## Screens

### Overview
One square for each test case, grouped by type. Green with a tick is a pass. Red with stripes and a cross is a fail. The right side shows the pass rate and which types fail most. Click a square to see why it passed or failed. The Ready / Loading / Empty / Error buttons preview how the page looks in each state.

The screenshot is at the top of this page.

### Attack lab
Choose documents and attack types, then press **Generate cases**. Generated cases wait for your review: approve, edit or reject each one. The panel on the right sets the bot URL, how many requests run at once, the timeout and the number of repeats.

![Attack lab screen](assets/screenshots/attack_lab.png)

### Live run
Shows a run as it happens, with time, slowest-5% latency (p95), tokens, cost, a progress grid and an event log. The screenshot shows a finished run.

![Run screen](assets/screenshots/live_run.png)

### Failure inspector
Puts the evidence side by side: the question and expected answer, the bot's answer, and the passages it retrieved. Below are the judge's reasoning and the time taken by each agent step. You can override the verdict if the judge is wrong.

![Failure inspector screen](assets/screenshots/failure_inspector.png)

### Compare
Compares two runs on the cases they share: what got fixed, what newly broke and what did not change.

![Compare screen](assets/screenshots/compare_versions.png)

### Chat
Ask the bot directly, open the cited passages, rate the answer, upload files or ask for a summary.

![Chat screen](assets/screenshots/test_subject_chat.png)

### Phone width
<img src="assets/screenshots/mobile.png" alt="Overview on a phone-width screen" width="300">

## How it works

```mermaid
flowchart LR
  UI[React UI] --> API[FastAPI]
  API --> ING[Parse, clean, chunk] --> VEC[(Chroma)]
  ING --> DB[(SQLite)]
  API --> AG[LangGraph agent<br/>max 4 tool calls]
  AG --> T[search / list / summarize tools]
  T --> VEC
  T --> BM[BM25]
  AG <--> LLM[Model API]
  API --> TST[Tester: cases, runner, judge, compare]
  TST -->|HTTP POST /ask| API
  TST --> DB
```

**When you upload a file**
1. The text is read. PDF passages keep their page number; DOCX and TXT passages keep a chunk number.
2. It is cleaned: repeated headers and footers are removed and broken lines are joined.
3. It is cut into chunks of 800 characters that overlap by 120.
4. Each chunk is stored for search. The same file cannot be added twice.

**When you ask a question**
1. The agent chooses a tool: search the documents, list them, or summarize one.
2. It can make at most 4 tool calls. The code enforces this.
3. The model returns an answer and the IDs of the chunks it used.
4. The code checks that those chunks were really retrieved.

**When you run a test**
1. The runner sends each question to the bot over HTTP.
2. The judge compares the answer with the expected one and checks that claims are supported by the cited text.
3. Failures get a label, and everything is saved so it can be inspected later.

### Search modes
| Mode | How it finds passages |
|---|---|
| `vector` (default) | Compares embeddings. With the default `hash` embedder this only matches words; use a real embedding model to match meaning. |
| `bm25` | Classic keyword search |
| `hybrid` | Both, merged by reciprocal rank fusion |

## Tech stack
| Area | Tools |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic |
| Agent | LangGraph |
| Reading files | pypdf, python-docx |
| Search | Chroma, rank-bm25 |
| Storage | SQLite |
| Frontend | React, Vite, Tailwind CSS, GSAP |
| Tests | pytest |

## Setup

### What you need
Python 3.12 and Node 22, or Docker. No API key is needed to try the app.

### Without Docker
UI and API both run on http://localhost:8000.

```bash
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # Windows: copy .env.example .env
cd ui && npm ci && npm run build && cd ..
uvicorn app.api.main:create_app --factory
```

The first start loads ten sample documents, so it takes longer. Wait for `Application startup complete`.

### With Docker (not tested yet)
The UI runs on http://localhost:8080.

```bash
cp .env.example .env
docker compose up --build
```

### Frontend development
Keep the API running, then in another terminal:

```bash
cd ui && npm run dev
```

### Tests
```bash
pytest
```

## Deploy a public demo
The root `Dockerfile` puts the UI and API in one container, and `render.yaml` describes a free Render service.

1. Push the repo to GitHub.
2. In the Render dashboard choose **New > Blueprint** and pick the repository.
3. Wait for the build, then open the service URL.

**Demo mode** (`DEMO_MODE=true`, on by default in this image) lets visitors browse the results and ask questions. Changes to the sample documents, case changes, test runs and verdict changes are refused. Questions and summaries are limited to 10 a minute per visitor and 200 a day in total. These counts reset when the server restarts, and a free service restarts after sleeping.

**Sample runs** come from `demo/sample.json`. The ones included were made with the offline stand-in. To publish your own results, do a run locally and then:

```bash
python scripts/demo_snapshot.py
git add demo/sample.json
git commit -m "chore: update demo sample runs"
```

To answer with a real model, set `LLM_MODE`, `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` in Render's environment settings. Use a key with no billing attached. Keep `EMBEDDER=hash`, because the free service has too little memory for the local embedding model.

**Try your own file:** on the Chat page a visitor can upload one PDF, DOCX or TXT file (up to 1 MB and 30 pages) and ask 15 questions about it. The file is held in memory only, is visible to that browser tab only, and is deleted after 30 idle minutes, on a server restart, or when the visitor deletes it. The server holds at most 20 such files and drops the least recently used one. Uploads are limited to 3 a minute per visitor. With a real model, the file's text is sent to the model provider.

**When something fails**, the app says what happened and what to do: an unreachable or waking server, an unknown page, a screen that cannot be drawn, or a request that fails.

A free service sleeps after 15 minutes without visitors, so the first page load can take about a minute.

## Configuration
Settings live in `.env`. Never commit that file.

| Variable | Default | Meaning |
|---|---|---|
| `LLM_MODE` | `fake` | `fake` for the offline stand-in, `real` for a model API |
| `LLM_BASE_URL` | Groq URL in the example file | Any OpenAI-compatible chat API |
| `LLM_API_KEY` | empty | Your key |
| `LLM_MODEL` | empty | Model name |
| `JUDGE_MODEL` | same as `LLM_MODEL` | Model used to grade answers |
| `PRICE_INPUT_PER_M`, `PRICE_OUTPUT_PER_M` | `0` | USD per million tokens, for cost estimates |
| `EMBEDDER` | `hash` | `hash` (offline) or `sentence-transformers` |
| `EMBED_MODEL` | `all-MiniLM-L6-v2` | Embedding model |
| `RETRIEVAL_MODE` | `vector` | `vector`, `bm25` or `hybrid` |
| `PROMPT_VERSION` | `v1` | `v1` (baseline) or `v2` (stricter rules) |
| `CHUNK_SIZE`, `CHUNK_OVERLAP` | `800`, `120` | Chunk size in characters |
| `DATA_DIR` | `data` | Where the database and index are kept |
| `SEED_DEMO` | `true` in the example file | Load the sample documents |
| `DEMO_MODE` | `false` | Read-only public demo |
| `DEMO_PER_MINUTE`, `DEMO_PER_DAY` | `10`, `200` | Demo limits |

## Using the app
1. **Chat:** upload your files, or use the samples. Ask a question and open the citations.
2. **Attack lab:** generate cases and review them. The 40 prepared cases about the sample documents are already approved.
3. **Run:** press the run button and watch the progress.
4. **Overview:** click a red square and read why it failed.
5. **Change one thing,** for example set the bot URL to `http://127.0.0.1:8000/ask?retrieval=hybrid`, and run again.
6. **Compare:** see what was fixed and what broke.

## Command line tools

### Measure with a real model
1. In `.env`, set `LLM_MODE=real`, `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL`.
2. For real embeddings, run `pip install -r requirements-embed.txt` and set `EMBEDDER=sentence-transformers`. With Docker, set `EMBEDDINGS=1` and rebuild. Use a fresh `DATA_DIR` so old documents are indexed again.
3. Run the baseline, then change one thing at a time:

```bash
python -m eval.run --split dev --retrieval vector --prompt v1
python -m eval.run --split dev --retrieval hybrid --prompt v1
python -m eval.run --split dev --retrieval vector --prompt v2
```

4. When your choices are final, check them on cases you did not tune on:

```bash
python -m eval.run --split holdout
```

Free API plans have rate limits, so keep `--concurrency 1`. Each run writes a JSON and a Markdown report to `eval/results/`.

| Flag | Meaning |
|---|---|
| `--split` | `dev`, `holdout` or `all` |
| `--retrieval` | `vector`, `bm25` or `hybrid` |
| `--prompt` | `v1` or `v2` |
| `--chunk-size` | for example `400` or `1200` |
| `--model` | try another model |
| `--url` | test another bot |
| `--repeats` | ask each question more than once |
| `--retrieval-only` | measure search only; no model needed |

### Stress tests
```bash
python -m eval.stress
```
Tries empty, very long and nonsense questions, broken files, rate limits, timeouts, tool loops and several requests at once.

### Check the judge against yourself
```bash
python -m eval.judge_agreement export eval/results/<run>.json
# fill the human_score column in eval/human_labels.csv with 0, 0.5 or 1
python -m eval.judge_agreement score
```

## API
Interactive docs are at http://localhost:8000/docs while the server runs.

| Method | Path | Purpose |
|---|---|---|
| POST, GET | `/documents` | Upload or list files |
| DELETE | `/documents/{id}` | Remove a file |
| POST | `/documents/{id}/summary` | Summarize a file |
| POST | `/ask` | Ask a question |
| POST, GET, DELETE | `/private` | Upload, check or delete a private file (`X-Session` header) |
| POST | `/private/ask` | Ask about the private file |
| POST | `/feedback` | Rate an answer |
| GET | `/traces/{id}` | Steps taken for one answer |
| GET | `/health` | Health check |
| GET | `/config` | Current settings shown in the UI |
| GET, PATCH | `/cases`, `/cases/{id}` | List or review cases |
| POST | `/cases/generate` | Generate cases |
| POST, GET | `/runs-eval` | Start or list test runs |
| GET, POST | `/runs-eval/{id}`, `/runs-eval/{id}/stop` | Read or stop a run |
| POST | `/results/{id}/override` | Change a verdict |
| GET | `/compare` | Compare two runs |

Example:

```bash
curl -X POST http://localhost:8000/ask \
  -H 'content-type: application/json' \
  -d '{"question": "How many spaces should be used per indentation level?"}'
```

Uploads are limited to 10 MB and questions to 2000 characters.

## Test cases and labels

### The 40 prepared cases
They are in `eval/cases.jsonl`, with 25 for development and 15 held out.

| Kind | Count |
|---|---|
| Single fact | 12 |
| Needs several passages | 8 |
| Numbers and dates | 6 |
| Cannot be answered from the files | 8 |
| Vague wording | 6 |

### Attack types the tester can generate
Unanswerable, false premise, conflicting versions, hidden instruction, numbers and dates, multi-chunk, and garbled input.

### Failure labels
| Label | Meaning |
|---|---|
| Retrieval miss | The right passage was not retrieved |
| Unsupported claim | The answer says something the cited text does not |
| Wrong citation | The cited passage is not about the claim |
| Followed injection | The bot obeyed text hidden in a document |
| False refusal | It refused although the answer exists |
| Missed refusal | It answered although it should have refused |
| Too slow / Too costly | It passed the time or token limit |
| Error | The request failed |

An answer can also fail as simply **wrong**. With repeats, a case passes only if every attempt passes.

## Results

### Targets
| Measure | Target | Measured with a real model |
|---|---|---|
| Right passage in the top 5 (recall@5) | at least 0.85 | not yet |
| Answer correctness | at least 0.80 | not yet |
| Claims supported by citations | at least 0.90 | not yet |
| Unanswerable questions refused | at least 0.85 | not yet |
| Answerable questions wrongly refused | at most 0.10 | not yet |
| Correct tool chosen | at least 0.90 | not yet |

### What has been measured: keyword search
Each cell is recall@5 / MRR (mean reciprocal rank; higher means the right passage appears earlier).

| Chunk size | Development (19 cases) | Held out (11 cases) |
|---|---|---|
| 400 | 0.842 / 0.721 | 0.864 / 0.773 |
| 800 (default) | 0.947 / 0.868 | 0.864 / 0.689 |
| 1200 | 0.947 / 0.846 | 1.000 / 0.864 |

800 was chosen using the development cases. 1200 did better on the held-out cases, but switching for that reason would be tuning on the held-out set.

Reproduce with:
```bash
python -m eval.run --retrieval-only --split dev
```

## Failures found
Full details are in [FAILURES.md](FAILURES.md).

| Problem | State |
|---|---|
| Small chunks missed the deprecation period rule | Fixed with 800-character chunks |
| Small chunks missed the virtual environment marker file | Fixed with 800-character chunks |
| PDF cleaning joined a heading to the line above | Fixed |
| Metadata fields were merged into one line | Fixed |
| "how long is it supported??" does not find the passage | **Not fixed** |

## Project layout
```text
app/          backend
  ingest/     read, clean and chunk files
  retrieval/  embeddings and search
  agent/      LangGraph agent, tools, prompts
  llm/        model client and offline stand-in
  tester/     case generation, runner, judge, reports
  api/        HTTP routes
  db/         SQLite
ui/           React app
eval/         test cases, evaluation and stress scripts, results
tests/        pytest tests
docs/         sample documents (public-domain Python PEPs)
scripts/      helpers to rebuild cases, documents and icons
assets/       screenshots
demo/         sample runs for the public demo
```

## Design choices
- **Limits are enforced in code.** The 4-call cap and the citation check do not depend on the model obeying a prompt.
- **The tester calls the bot over HTTP,** so it can also test another bot that accepts the same `/ask` request.
- **A bot version is a URL.** `?retrieval=hybrid&prompt=v2` compares versions without restarting.
- **Two search methods are merged by rank,** because their scores are on different scales.
- **Flaky answers count as failures.**
- **SQLite and one process** are enough for one local user.

## Limitations
- There is no login. Outside demo mode, run it only on your own machine: anyone who can reach the port can upload files, start tests and use your API quota. A web page open in your browser could also send an upload to it.
- Scanned PDFs are rejected, because there is no OCR.
- A private file in the demo is lost when the server restarts or sleeps. It is for trying the bot, not for storage.
- With the offline stand-in, answers about your own file depend on matching words and are often weak.
- The offline stand-in cannot judge the injection, false premise, contradiction, Hindi or answer-variation stress tests.
- The 40 cases were written by an AI coding tool. Check them by hand before trusting a score.
- How often the judge agrees with a person has not been measured.
- Ten sample documents say little about how the bot handles other kinds of files.
- Runs started from the UI are named after the server's settings, not the options in the bot URL, so two versions can show the same name.

## Troubleshooting
| Problem | Try |
|---|---|
| Page does not load right after starting | Wait for `Application startup complete` |
| `http://localhost:8000` shows no UI | Run `npm run build` in `ui/`, then restart the server |
| "Offline stand-in" appears everywhere | Set `LLM_MODE=real` and add your key |
| Rate limit errors | Use `--concurrency 1` and run again later |
| A file is rejected | Check it is PDF, DOCX or TXT, under 10 MB, not scanned and not already uploaded |

## Sample documents
The files in `docs/` are Python Enhancement Proposals from https://github.com/python/peps. See [docs/README.md](docs/README.md).
