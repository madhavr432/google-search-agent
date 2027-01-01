import logging
from dotenv import load_dotenv
load_dotenv()
from groq import RateLimitError
from langchain_groq import ChatGroq
from langchain_community.utilities import GoogleSerperAPIWrapper
from langchain.agents import create_agent
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import AIMessageChunk
import streamlit as st
llm = ChatGroq(model="openai/gpt-oss-20b", streaming=True)
search = GoogleSerperAPIWrapper()
tools = [search.run]
if "memory" not in st.session_state:
    st.session_state.memory= MemorySaver()
    st.session_state.history = []
agents = create_agent(
    model = llm,
    tools=tools,
    checkpointer=st.session_state.memory,
    system_prompt="you are a personal ai assistant and can search on google as well"
)
st.subheader("QuickAnswer - Answer at the speed of thought")
for message in st.session_state.history:
    role = message["role"]
    content = message["content"]
    st.chat_message(role).markdown(content)
query = st.chat_input("Ask Anything ?")
if query:
    st.chat_message("user").markdown(query)
    with st.chat_message("ai"):
        space = st.empty()
        message = ""
        try:
            response = agents.stream(
                {"messages": [{"role": "user", "content": query}]},
                {"configurable": {"thread_id": "1"}},
                stream_mode="messages",
            )
            for chunk, metadata in response:
                if isinstance(chunk, AIMessageChunk) and isinstance(chunk.content, str):
                    message = message + chunk.content
                    space.markdown(message)
            st.session_state.history.append({"role": "user", "content": query})
            st.session_state.history.append({"role": "ai", "content": message})
        except Exception as e:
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