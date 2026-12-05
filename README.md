# ai_projects

A collection of local Python AI agents and tools. Each project is self-contained with its own `venv/`, `.env`, and `PRD.md`.

## Projects

| # | Project | What it does |
|---|---|---|
| 1 | [structured-output-agent](./structured-output-agent/) | Converts natural-language support messages into validated `SupportTicket` objects using Pydantic schema enforcement and LLM retry logic |
| 2 | [personal-rag-assistant](./personal-rag-assistant/) | Local RAG chatbot over personal documents (PDF, TXT, MD) with conversational memory and incremental indexing. `streamlit run streamlit_app.py` opens the same assistant in the browser |
| 3 | [sanskrit-tts](./sanskrit-tts-agent/) | Local Sanskrit text-to-speech with Indic Parler-TTS — generates Devanāgarī recitation audio as `.mp3` from a notebook or script. `streamlit run streamlit_app.py` plays the same recitation in the browser |
| 4 | [rag-agent](./rag-agent/) | FastAPI RAG service over PDF, TXT, and Markdown. Answers from retrieved chunks only, with citations, and refuses when the documents do not support the question. `streamlit run streamlit_app.py` opens the same agent in the browser |
| 5 | [evidence-only-research-agent](./evidence-only-research-agent/) | Answers a question from a local folder of PDF, Markdown, and text files. Every finding quotes a stored passage, or the agent abstains |
| 6 | [ai-answer-auditor](./ai-answer-auditor/) | Checks an AI-generated answer against the sources supplied with it. Splits the answer into claims, assigns a status to each one, and quotes the supporting or contradicting passage. `streamlit run streamlit_app.py` opens the same auditor in the browser |
| 7 | [email-to-action-agent](./email-to-action-agent/) | Turns a pasted email or thread into a validated action list with owners, deadlines, questions, and a draft reply that does not accept commitments. `streamlit run streamlit_app.py` opens the same analyzer in the browser |
| 8 | [personal-document-change-detector](./personal-document-change-detector/) | Compares two document versions (PDF, DOCX, TXT, Markdown), classifies meaningful changes, and explains review priorities. `streamlit run streamlit_app.py` opens the same comparator in the browser |
| 9 | [meeting-memory-agent](./meeting-memory-agent/) | Turns meeting transcripts and recordings into a searchable record of decisions, commitments, and unresolved questions. Answers cite the meeting, speaker, and timestamp, or abstain |
| 10 | [ai-error-explainer](./ai-error-explainer/) | Diagnoses a failing pytest test from the traceback and the source, proposes one minimal diff, and reports the exit codes from an isolated rerun |
| 11 | [csv-detective](./csv-detective/) | Profiles a CSV, explains unusual values and data-quality issues from calculated evidence, and writes a Markdown or JSON report. The default run does not call a model |

## Style

Projects 1–3 follow the flat script style in [`.agents/skills/local-python-project-style/SKILL.md`](.agents/skills/local-python-project-style/SKILL.md).

- Flat file structure — no `app/` or `src/` packages
- `PRD.md` as the living product document
- One `*_core.py` module + one or two thin entry-point scripts
- `python extract.py` / `python rag.py` — no servers
- Multi-provider LLM support via `LLM_PROVIDER` env var (Gemini, Anthropic, OpenAI, Grok)

[rag-agent](./rag-agent/) is a FastAPI service with a local Streamlit page over the same pipeline. [evidence-only-research-agent](./evidence-only-research-agent/), [ai-answer-auditor](./ai-answer-auditor/), [email-to-action-agent](./email-to-action-agent/), [personal-document-change-detector](./personal-document-change-detector/), [meeting-memory-agent](./meeting-memory-agent/), and [ai-error-explainer](./ai-error-explainer/) are `src/` packages with a `cli.py`. Each of those documents its own layout in its README.

## Quick start (projects 1–3)

```bash
cd <project>
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # add your API key
python <entry>.py --interactive
```

[rag-agent](./rag-agent/) answers from PDF, TXT, and Markdown files. The page keeps that index in memory:

```bash
cd rag-agent
py -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[web]"
py -m streamlit run streamlit_app.py
```

API setup, PostgreSQL, and evaluation numbers are in [rag-agent/README.md](./rag-agent/README.md).

[evidence-only-research-agent](./evidence-only-research-agent/) indexes a folder, then answers from that index:

```bash
cd evidence-only-research-agent
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
py -3 cli.py index ./examples/documents
py -3 cli.py ask "What evidence supports the effectiveness of Intervention X?"
py -3 -m streamlit run streamlit_app.py
```

[ai-answer-auditor](./ai-answer-auditor/) checks a generated answer against source files. The default checker runs offline:

```bash
cd ai-answer-auditor
py -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python cli.py audit --answer examples/answer.txt --sources examples/sources
streamlit run streamlit_app.py
```

[email-to-action-agent](./email-to-action-agent/) turns a pasted email or `.eml` file into tasks, owners, deadlines, and a draft reply. It runs offline:

```bash
cd email-to-action-agent
py -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python cli.py analyze --input examples/launch_thread.txt
```

[meeting-memory-agent](./meeting-memory-agent/) indexes transcripts, then answers from that record. It runs offline:

```bash
cd meeting-memory-agent
py -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python cli.py ingest examples/meetings
python cli.py ask "Who agreed to deliver the API and by when?"
```

[personal-document-change-detector](./personal-document-change-detector/) compares two document versions and explains meaningful changes. The default provider is offline:

```bash
cd personal-document-change-detector
py -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python cli.py compare --old examples/documents/employment_v1.md --new examples/documents/employment_v2.md
streamlit run streamlit_app.py
```

[ai-error-explainer](./ai-error-explainer/) explains a failing pytest test and checks a proposed patch in an isolated copy. The default checker is offline and does not run project code until you pass `--execution`:

```bash
cd ai-error-explainer
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python cli.py diagnose --project examples/discount_bug --test-command "pytest tests/test_discount.py -q" --execution workspace --auto-apply
```

[csv-detective](./csv-detective/) profiles a CSV and reports unusual values from Python calculations. The default wording does not call a model:

```bash
cd csv-detective
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python csv_detective.py analyze examples/sales/sales.csv --no-llm
```
