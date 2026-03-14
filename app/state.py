from typing import TypedDict, List, Annotated, Optional
from operator import add


class ResearchState(TypedDict):
    """
    LangGraph 的状态
    This state is passed between all nodes in the workflow.
    """
    query: str
    research_plan: Optional[dict]
    plan_approved: bool
    research_results: Annotated[list, add]  # Accumulates results
    current_task: Optional[dict]
    iteration_count: int
    max_iterations: int
    final_report: Optional[str]
    current_step: str
    needs_more_research: bool
    user_feedback: Optional[str]
    output_format: str      # "markdown" or "html"