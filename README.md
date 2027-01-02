# QuickAnswer

> **QuickAnswer — Answer at the speed of thought**

A lightweight personal AI assistant built with Streamlit, LangChain, LangGraph, and Groq. It streams responses in real time, retains conversation context within a session, and can search Google via the Serper API to answer up-to-date questions.

**Live Demo:** [web-search-agent-madhavr432.streamlit.app](https://web-search-agent-madhavr432.streamlit.app/)

## Features

- **Real-time streaming chat UI** using Streamlit (`st.chat_input` and `st.chat_message`) with live token updates from `AIMessageChunk`.
- **Fast LLM inference** powered by Groq (`ChatGroq`) with the `openai/gpt-oss-20b` model.
- **Live Google & Google News search tool** powered by a dedicated `@tool` (`google_search`) using `GoogleSerperAPIWrapper.results()`, supporting `search_type` (`"search"` / `"news"`) and `time_range` freshness filters (`"day"`, `"week"`, `"month"`, `"year"`, `"any"` via Serper `tbs`). Returns answer box / knowledge graph context plus up to 5 titled, dated results with clickable `[Title (domain)](url)` links (`http`/`https` only, with Markdown/`$` escaping).
- **Smart search routing & conflict handling** with today's date injected into `system_prompt`, clear static vs. live follow-up rules (re-searching changing data even if asked earlier), instructions to cite exact `[Title (domain)](url)` links, trust newer dated results over older messages, and note conflicting search results instead of silently picking one.
- **Live search step visibility** using collapsible `st.status(..., type="step")` entries above streamed answers (showing scope such as `Searched Google News (week)`) that replay cleanly across reruns.
- **Runaway-loop guardrails** enforced via `ToolCallLimitMiddleware` (max **3** `google_search` calls per turn) and `ModelCallLimitMiddleware` (max **5** model calls per turn), with clean status updates for skipped calls and a friendly fallback message if the model limit is hit.
- **Session-scoped conversation memory** via LangGraph's `MemorySaver` checkpointer stored in `st.session_state`, alongside `st.session_state.history` for rendering past messages and search steps.
- **Environment variable configuration** loaded from `.env` using `load_dotenv()`.
- **Graceful error handling** that marks in-flight search steps as failed, shows friendly alerts for rate limits (`429` / `RateLimitError` / `rate_limit`) and API failures, logs full tracebacks server-side, and keeps chat history clean.

## Project Structure

```text
.
├── .streamlit/
│   └── secrets.toml.example  # TOML template for Streamlit secrets
├── bot.py                    # Streamlit UI, agent setup, Serper tool, memory, and streaming loop
├── requirements.txt          # Python dependencies
├── .env.example              # Environment variable template for local API keys
├── .gitignore                # Ignores secrets, .env, .venv/, __pycache__/, and *.py[cod]
└── README.md                 # Project documentation
```

## Tech Stack

- **UI:** [Streamlit](https://streamlit.io/)
- **Agent & Orchestration:** [LangChain](https://www.langchain.com/) (`create_agent`, `@tool`, `ToolCallLimitMiddleware`, `ModelCallLimitMiddleware`), [LangGraph](https://langchain-ai.github.io/langgraph/) (`MemorySaver`), `langchain-community`
- **LLM Provider:** [Groq](https://groq.com/) (`langchain-groq`, model: `openai/gpt-oss-20b`)
- **Web Search:** [Serper](https://serper.dev/) (`GoogleSerperAPIWrapper`)
- **Config:** `python-dotenv` / Streamlit secrets

## Prerequisites

- Python installed (the local `.venv` in this workspace uses Python `3.15.0`)
- A **Groq API key** (`GROQ_API_KEY`)
- A **Serper API key** (`SERPER_API_KEY`)

## Setup

### 1. Create and activate a virtual environment

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure API keys

You can supply `GROQ_API_KEY` and `SERPER_API_KEY` using either `.env` or `.streamlit/secrets.toml` (both are ignored by `.gitignore`).

**Option A — `.env` file (local development):**

```powershell
Copy-Item .env.example .env
```

```bash
# macOS / Linux
cp .env.example .env
```

Edit `.env` and replace the placeholders with your actual keys:

```env
GROQ_API_KEY="your_groq_api_key_here"
SERPER_API_KEY="your_serper_api_key_here"
```

**Option B — `.streamlit/secrets.toml`:**

```powershell
Copy-Item .streamlit/secrets.toml.example .streamlit/secrets.toml
```

```bash
# macOS / Linux
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

Edit `.streamlit/secrets.toml` using valid TOML syntax:

```toml
GROQ_API_KEY = "your_groq_api_key_here"
SERPER_API_KEY = "your_serper_api_key_here"
```

## Usage

Start the Streamlit application:

```bash
streamlit run bot.py
```

Open the local URL displayed in your terminal (typically `http://localhost:8501`), type a question into the **Ask Anything ?** input box, and receive a streamed answer.

## Deployment (Streamlit Community Cloud)

The app is deployed at [web-search-agent-madhavr432.streamlit.app](https://web-search-agent-madhavr432.streamlit.app/). To deploy your own copy:

1. Push this project to a GitHub repository (make sure `.env` and `.streamlit/secrets.toml` are not committed — both are excluded by `.gitignore`).
2. Go to [share.streamlit.io](https://share.streamlit.io/) and create a new app connected to your repository.
3. Set the **Main file path** to `bot.py`.
4. Under **Advanced settings**, select a supported Python version (this project's local `.venv` uses `3.15.0`).
5. Under **Settings → Secrets**, add your keys as root-level TOML entries:

   ```toml
   GROQ_API_KEY = "your_groq_api_key_here"
   SERPER_API_KEY = "your_serper_api_key_here"
   ```

6. Deploy the app.

> **Security note:** If the deployed app is public, anyone with its URL can make requests using your `GROQ_API_KEY` and `SERPER_API_KEY`. Keep the app private or configure usage limits on Groq and Serper.

## How It Works

1. Loads `GROQ_API_KEY` and `SERPER_API_KEY` from `.env` via `load_dotenv()` (or from root-level Streamlit secrets exposed in `os.environ`).
2. Initializes `ChatGroq` (`model="openai/gpt-oss-20b"`, `streaming=True`), validates `GoogleSerperAPIWrapper`, and wraps web/news search inside the `google_search` `@tool` with `format_source_link()` for clickable `[Title (domain)](url)` links.
3. Creates a per-session `MemorySaver` checkpointer and chat `history` list inside `st.session_state`.
4. Builds the agent with `create_agent`, passing the model, `google_search` tool, checkpointer, a date-aware `system_prompt` (routing, re-search, citation, and conflict rules), and per-turn `ToolCallLimitMiddleware` (`3` searches) + `ModelCallLimitMiddleware` (`5` model calls).
5. Replays previous messages and collapsed `st.status` search steps from `st.session_state.history`, accepts input via `st.chat_input`, streams tokens and tool events using `agents.stream(..., stream_mode=["messages", "updates"])`, and appends the turn only after completion (handling errors cleanly with server-side logging).

## Notes & Limitations

- **In-memory state only:** Both `MemorySaver` and `st.session_state.history` live in memory per browser tab; refreshing or closing the tab clears the conversation.
- **Old tool outputs stay in thread memory:** `MemorySaver` currently keeps earlier Serper `ToolMessage` results in the conversation thread across turns within a session.
- **Per-turn limits only:** Search and model caps apply per turn (`run_limit`); there is no per-session `thread_limit` or global rate limit yet.
- **Single thread per session:** Agent calls currently use a fixed `thread_id` (`"1"`) within each session's checkpointer.
- **Hardcoded configuration:** The Groq model (`openai/gpt-oss-20b`), per-turn limits (`3` / `5`), and system prompt are defined directly in `bot.py`.
