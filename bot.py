import logging
from datetime import date
from typing import Literal
from urllib.parse import urlparse
from dotenv import load_dotenv
load_dotenv()
from groq import RateLimitError
from langchain_groq import ChatGroq
from langchain_community.utilities import GoogleSerperAPIWrapper
from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, ToolCallLimitMiddleware
from langchain_core.tools import tool
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import AIMessage, AIMessageChunk, ToolMessage
import streamlit as st

MAX_SEARCHES_PER_TURN = 3
MAX_MODEL_CALLS_PER_TURN = 5
TBS_MAP = {"day": "qdr:d", "week": "qdr:w", "month": "qdr:m", "year": "qdr:y"}

llm = ChatGroq(model="openai/gpt-oss-20b", streaming=True)
search = GoogleSerperAPIWrapper()


def format_source_link(title: str, link: str) -> str:
    parsed = urlparse(link)
    if parsed.scheme not in ("http", "https"):
        return f"**{title}**" if title else "Result"
    domain = parsed.netloc.removeprefix("www.") or link
    label = f"{title} ({domain})" if title else domain
    safe_label = label.replace("[", "(").replace("]", ")")
    safe_link = link.replace(" ", "%20").replace("(", "%28").replace(")", "%29")
    return f"[{safe_label}]({safe_link})"


def render_sources(sources: list[dict]) -> None:
    if not sources:
        return

    def _fmt(src: dict) -> str:
        md = src["markdown"].replace("$", r"\$")
        date_str = src.get("date", "").replace("$", r"\$")
        return f"- {md} ({date_str})" if date_str else f"- {md}"

    visible = sources[:5]
    extra = sources[5:]
    st.markdown("**Sources**\n" + "\n".join(_fmt(src) for src in visible))
    if extra:
        with st.expander(f"More sources ({len(extra)})", expanded=False):
            st.markdown("\n".join(_fmt(src) for src in extra))


@tool(response_format="content_and_artifact")
def google_search(
    query: str,
    search_type: Literal["search", "news"] = "search",
    time_range: Literal["any", "day", "week", "month", "year"] = "any",
) -> tuple[str, list[dict]]:
    """Search Google for current, real-world, or time-sensitive information.

    Use this tool only when the answer requires up-to-date facts, recent events,
    live prices/stats, current software versions, specific URLs, or details you
    are not confident about. Do NOT use it for math, timeless concepts, basic
    coding help, writing/editing tasks, or follow-ups about static info already
    answered in the conversation (DO re-search if the user asks again for live
    or changing data such as prices, weather, scores, or breaking news).

    Args:
        query: Concise keyword query. Do NOT hardcode past years unless asked
            about historical events, and do NOT invent future dates or ranges.
        search_type: Use "news" for recent news/developments; "search" otherwise.
        time_range: Freshness filter ("day", "week", "month", "year", or "any").
            Use "week" for "this week", "day" for "today", etc.
    """
    wrapper = GoogleSerperAPIWrapper(
        serper_api_key=search.serper_api_key,
        type=search_type,
        tbs=TBS_MAP.get(time_range),
        k=5,
    )
    data = wrapper.results(query)
    lines = []
    sources: list[dict] = []

    answer_box = data.get("answerBox") or {}
    if answer_box.get("answer") or answer_box.get("snippet"):
        lines.append(f"Answer: {answer_box.get('answer') or answer_box.get('snippet')}")

    kg = data.get("knowledgeGraph") or {}
    if kg.get("description"):
        title = kg.get("title", "").strip()
        lines.append(f"{title}: {kg['description']}" if title else kg["description"])

    items = (data.get("news" if search_type == "news" else "organic") or [])[:5]
    for item in items:
        title = str(item.get("title", "")).strip()
        date_str = str(item.get("date", "")).strip()
        snippet = str(item.get("snippet", "")).strip()
        link = str(item.get("link", "")).strip()
        meta = f" ({date_str})" if date_str else ""
        head = format_source_link(title, link) if link else (f"**{title}**" if title else "Result")
        entry = f"- {head}{meta}"
        if snippet:
            entry = f"{entry} — {snippet}"
        lines.append(entry)
        if link and urlparse(link).scheme in ("http", "https"):
            sources.append(
                {
                    "url": link,
                    "markdown": head,
                    "date": date_str,
                }
            )

    return ("\n".join(lines) if lines else "No results found."), sources


tools = [google_search]
if "memory" not in st.session_state:
    st.session_state.memory = MemorySaver()
    st.session_state.history = []

today = date.today().strftime("%B %d, %Y")
current_year = date.today().year
system_prompt = (
    f"You are QuickAnswer, a helpful personal AI assistant. Today's date is {today}.\n\n"
    "You have access to a `google_search` tool. Decide carefully whether to search:\n"
    "- Search when the question involves current or recent events, live data (prices, "
    "weather, scores, stock quotes), latest software/library versions, specific facts "
    "you are uncertain about, or anything that may have changed recently.\n"
    "- Do NOT search for math, general programming help, timeless concepts, creative "
    "writing, or follow-ups about static info already answered in the conversation.\n"
    "- DO re-search if the user asks again for live or changing data (prices, weather, "
    "scores, news, versions), even if it was answered earlier in the chat. When a "
    "newer search result conflicts with an earlier message, always trust the newer "
    "dated result.\n"
    "- For recent news (e.g. 'today', 'this week', 'latest'), set `search_type='news'` "
    "and use `time_range` ('day', 'week', 'month') with a short topic query instead of "
    "stuffing exact calendar ranges into the query.\n"
    f"- Never hardcode a past year in search queries unless the user explicitly asks "
    f"about historical events; omit the year or use {current_year}. Never invent "
    "future dates or future date ranges.\n"
    "- Make at most 2 searches per question. Summarize the best results you already "
    "received even if coverage is partial, and mention publication dates when relevant. "
    "Never tell the user to run a Google search you already attempted; if results are "
    "partial or inconclusive, state what the returned sources say and their dates. If "
    "the best source for a live/changing topic (such as pricing, free tiers, or "
    "leadership) is older than a year, warn that details may have changed.\n"
    "- When referencing search results inline, include clickable Markdown links showing "
    "both the title and domain (e.g. `[Title (example.com)](url)`), using only exact URLs "
    "returned by `google_search`. Do not add a separate 'Sources' list at the end, since "
    "the UI renders the verified source links automatically.\n"
    "- If search results disagree with each other, briefly note the conflict and mention "
    "both sources/dates instead of quietly picking one.\n"
    "- When you search, always trust the returned search results over your own prior "
    "knowledge for current or changing facts, and do not fill in missing recent details "
    "from memory. If a dated search result contradicts what you previously knew, follow "
    "the source and cite it (briefly noting it may reflect a newer update)."
)

agents = create_agent(
    model=llm,
    tools=tools,
    checkpointer=st.session_state.memory,
    system_prompt=system_prompt,
    middleware=[
        ToolCallLimitMiddleware(
            tool_name="google_search",
            run_limit=MAX_SEARCHES_PER_TURN,
            exit_behavior="continue",
        ),
        ModelCallLimitMiddleware(
            run_limit=MAX_MODEL_CALLS_PER_TURN,
            exit_behavior="end",
        ),
    ],
)

st.subheader("QuickAnswer - Answer at the speed of thought")
for message in st.session_state.history:
    role = message["role"]
    content = message["content"]
    with st.chat_message(role):
        for step in message.get("steps", []):
            status = st.status(step["label"], type="step", state=step["state"])
            status.markdown(step["detail"])
        st.markdown(content)
        render_sources(message.get("sources", []))


def format_search_label(verb: str, query_text: str, args: dict) -> str:
    kind = "Google News" if args.get("search_type") == "news" else "Google"
    time_range = args.get("time_range", "any")
    scope = f" ({time_range})" if time_range and time_range != "any" else ""
    base = f"{verb} {kind}{scope}"
    return f'{base}: "{query_text}"' if query_text else base


query = st.chat_input("Ask Anything ?")
if query:
    st.chat_message("user").markdown(query)
    with st.chat_message("ai"):
        steps_container = st.container()
        space = st.empty()
        message = ""
        steps = []
        sources = []
        seen_urls = set()
        pending_statuses = {}
        pending_meta = {}
        try:
            response = agents.stream(
                {"messages": [{"role": "user", "content": query}]},
                {"configurable": {"thread_id": "1"}},
                stream_mode=["messages", "updates"],
            )
            for mode, payload in response:
                if mode == "messages":
                    chunk, metadata = payload
                    if (
                        metadata.get("langgraph_node") == "model"
                        and isinstance(chunk, AIMessageChunk)
                        and isinstance(chunk.content, str)
                        and chunk.content
                    ):
                        message = message + chunk.content
                        space.markdown(message)
                elif mode == "updates":
                    for node_name, update in payload.items():
                        if not isinstance(update, dict):
                            continue
                        for msg in update.get("messages", []) or []:
                            if node_name == "model":
                                for tc in getattr(msg, "tool_calls", []) or []:
                                    call_id = tc.get("id")
                                    args = tc.get("args") or {}
                                    search_query = str(args.get("query", "")).replace("\n", " ").strip()
                                    label = format_search_label("Searching", search_query, args)
                                    pending_meta[call_id] = (search_query, args)
                                    pending_statuses[call_id] = steps_container.status(
                                        label, type="step", state="running"
                                    )
                            elif isinstance(msg, ToolMessage):
                                call_id = msg.tool_call_id
                                search_query, args = pending_meta.pop(call_id, ("", {}))
                                status_obj = pending_statuses.pop(call_id, None)
                                raw_content = str(msg.content)
                                if "Tool call limit exceeded" in raw_content:
                                    final_state = "complete"
                                    final_label = (
                                        f'Skipped (search limit reached): "{search_query}"'
                                        if search_query
                                        else "Skipped (search limit reached)"
                                    )
                                elif msg.status == "error":
                                    final_state = "error"
                                    final_label = format_search_label("Search failed on", search_query, args)
                                else:
                                    final_state = "complete"
                                    final_label = format_search_label("Searched", search_query, args)
                                detail = raw_content.replace("$", r"\$")
                                if status_obj is None:
                                    status_obj = steps_container.status(
                                        final_label, type="step", state=final_state
                                    )
                                    status_obj.markdown(detail)
                                else:
                                    status_obj.markdown(detail)
                                    status_obj.update(
                                        label=final_label, state=final_state, expanded=False
                                    )
                                steps.append(
                                    {
                                        "label": final_label,
                                        "detail": detail,
                                        "state": final_state,
                                    }
                                )
                                if isinstance(msg.artifact, list):
                                    for src in msg.artifact:
                                        url = src.get("url")
                                        if url and url not in seen_urls:
                                            seen_urls.add(url)
                                            sources.append(src)
                            elif (
                                node_name.startswith("ModelCallLimitMiddleware")
                                and isinstance(msg, AIMessage)
                                and not message
                            ):
                                message = (
                                    "I hit the search limit before finishing this answer. "
                                    "Please try a slightly more specific question."
                                )
                                space.markdown(message)
            render_sources(sources)
            st.session_state.history.append({"role": "user", "content": query})
            st.session_state.history.append(
                {
                    "role": "ai",
                    "content": message,
                    "steps": steps,
                    "sources": sources,
                }
            )
        except Exception as e:
            for call_id, status_obj in pending_statuses.items():
                search_query, args = pending_meta.get(call_id, ("", {}))
                fail_label = format_search_label("Search failed on", search_query, args)
                status_obj.update(label=fail_label, state="error", expanded=False)
            logging.exception("Error while generating AI response")
            error_msg = str(e).lower()
            if (
                isinstance(e, RateLimitError)
                or "429" in error_msg
                or "rate limit" in error_msg
                or "rate_limit" in error_msg
            ):
                st.warning("We are currently experiencing high traffic. Please try again later.")
            else:
                st.error("AI service is temporarily unavailable. Please try again later.")