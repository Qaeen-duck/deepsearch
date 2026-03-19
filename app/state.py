from typing import TypedDict, List, Annotated, Optional
from operator import add


def merge_chat_history(old: List[dict], new: List[dict]) -> List[dict]:
    """
    合并聊天记录
    """
    combined = old + new
    return combined[-10:]   # 只保留最新10条对话


class ResearchState(TypedDict):
    """
    LangGraph 的状态
    This state is passed between all nodes in the workflow.
    """
    # ========= 用户请求 =========
    session_id: str
    query: str
    query_type: str     # greet | inappropriate | research

    # ========= 对话上下文 =========
    messages: Annotated[List[str], add]

    # ========= research workflow =========
    research_plan: Optional[dict]
    plan_approved: bool
    research_results: Annotated[list, add]  # Accumulates results
    current_task: Optional[dict]

    iteration_count: int
    max_iterations: int
    current_step: str
    needs_more_research: bool

    # ========= 用户交互 =========
    user_feedback: Optional[str]

    # ========= 输出 =========
    output_format: str      # "markdown" or "html"

    # ========= 需要存储的report summary =========
    report_id: Optional[str]
    report_summary: Optional[str]

    # ========= 长期/大容量知识（External Storage）-仅workflow内部 =========
    final_report: Optional[str]

