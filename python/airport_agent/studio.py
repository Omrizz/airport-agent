"""Entry point for LangGraph Studio / `langgraph dev` (see langgraph.json). The server supplies persistence."""
from dotenv import load_dotenv

from airport_agent.agent.graph import build_graph

load_dotenv()
graph = build_graph()
