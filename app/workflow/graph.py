from typing import Optional
from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.memory import MemorySaver
from app.state import ResearchState
from app.workflow.nodes import WorkflowNodes
from app.agents.coordinator import Coordinator
from app.agents.planner import Planner
from app.agents.researcher import Researcher
from app.agents.rapporteur import Rapporteur
import uuid


def create_research_graph(
    coordinator: Coordinator,
    planner: Planner,
    researcher: Researcher,
    rapporteur: Rapporteur
):
    """
    创建深度搜索的图工作流程
    Args:
        coordinator: 协调者
        planner: 规划者
        researcher: 研究员
        rapporteur: 报告员
    Return:

    """
    # 创建节点
    nodes = WorkflowNodes(coordinator, planner, researcher, rapporteur)

    # 初始化图（用dict类型代替TypeDict，避免过多限制如新增字段、返回不完整字段等带来的报错）
    workflow = StateGraph(dict)

    # 添加节点
    workflow.add_node("coordinator", nodes.coordinator_node)
    workflow.add_node("planner", nodes.planner_node)
    workflow.add_node("human_review", nodes.human_review_node)
    workflow.add_node("researcher", nodes.researcher_node)
    workflow.add_node("rapporteur", nodes.rapporteur_node)

    # 添加边
    workflow.add_edge(START, "coordinator")
    # 添加条件边
    workflow.add_conditional_edges(
        "coordinator",  # 起始点
        nodes.should_continue_to_planner,   # 条件判断函数
        {   # 条件分支
            "planner": "planner",
            "end": END
        }
    )

    # Planner -> Human Review
    workflow.add_edge("planner", "human_review")

    # Human Review -> Conditional Edge
    workflow.add_conditional_edges(
        "human_review",
        nodes.should_continue_research,
        {
            "planner": "planner",   # 用户想调整
            "researcher": "researcher"  # 可以开始执行查询
        }
    )

    # Researcher -> Conditional Edge
    workflow.add_conditional_edges(
        "researcher",
        nodes.should_generate_report,
        {
            "researcher": "researcher", # 继续查询
            "rapporteur": "rapporteur"  # 生成报告
        }
    )

    # Rapporteur -> End
    workflow.add_edge("rapporteur", END)

    checkpointer = MemorySaver()    # 创建内存保存器（和InMemorySaver的区别？）
    return workflow.compile(
        checkpointer=checkpointer,
        # interrupt_before=["human_review"]
    )


class ResearchWorkflow:
    """
    Research workflow manager
    为执行查询工作提供接口
    """
    def __init__(
            self,
            coordinator: Coordinator,
            planner: Planner,
            researcher: Researcher,
            rapporteur: Rapporteur
    ):
        self.coordinator = coordinator
        self.planner = planner
        self.researcher = researcher
        self.rapporteur = rapporteur
        self.graph = create_research_graph(coordinator, planner, researcher, rapporteur)

    def run(
            self,
            query: str,
            max_iterations: Optional[int] = None,
            auto_approve: bool = False,
            output_perform: str = "markdown",
            session_id: Optional[str] = None,
            session_messages: Optional[list] = None
    ) -> dict:
        thread_id = session_id or str(uuid.uuid4())
        config = {
            "configurable": {
                "thread_id": thread_id
            }
        }

        initial_state = self.coordinator.initialize_research(
            query,
            session_id=thread_id,
            session_messages=session_messages,
            auto_approve=auto_approve,  # 是否自动批准查询计划
            output_format=output_perform
        )

        if max_iterations:
            initial_state['max_iterations'] = max_iterations

        final_state = self.graph.invoke(initial_state, config=config)

        return final_state

    def stream(
            self,
            query: str,
            max_iterations: Optional[int] = None,
            auto_approve: bool = False,
            output_perform: str = "markdown",
            session_id: Optional[str] = None,
            session_messages: Optional[list] = None
    ):
        thread_id = session_id or str(uuid.uuid4())
        config = {
            "configurable": {
                "thread_id": thread_id
            }
        }

        initial_state = self.coordinator.initialize_research(
            query,
            session_id=thread_id,
            session_messages=session_messages,
            auto_approve=auto_approve,  # 是否自动批准查询计划
            output_format=output_perform
        )

        if max_iterations:
            initial_state['max_iterations'] = max_iterations

        for output in self.graph.stream(initial_state, config=config):
            yield output

    def stream_interactive(
            self,
            query: str,
            max_iterations: Optional[int] = None,
            auto_approve: bool = False,
            human_approval_callback = None,
            output_perform: str = "markdown",
            session_id: Optional[str] = None,
            session_messages: Optional[list] = None
    ):
        thread_id = session_id or str(uuid.uuid4())
        config = {
            "configurable": {
                "thread_id": thread_id
            }
        }

        initial_state = self.coordinator.initialize_research(
            query,
            session_id=thread_id,
            session_messages=session_messages,
            auto_approve=auto_approve,  # 是否自动批准查询计划
            output_format=output_perform
        )

        if max_iterations:
            initial_state['max_iterations'] = max_iterations

        # 跟踪我们是否已经处理中断审批
        approval_handled = False

        # 流式输出
        for output in self.graph.stream(initial_state, config=config):
            yield output

            # 检查是否触发中断节点
            if "__interrupt__" in output and not approval_handled:
                # 获取当前状态
                current_snapshot = self.graph.get_state(config)
                current_state = current_snapshot.values

                # 检查当前状态是否需要人工审核（在planner之后打断审核，在执行research之前）
                if isinstance(current_state, dict) and current_state.get('research_plan'):
                    # 如果自动审核，则将状态标记为已批准，用户反馈设置为None
                    if auto_approve:
                        current_state['plan_approved'] = True
                        current_state['user_feedback'] = None
                        self.graph.update_state(config, current_state)
                    # 否则询问用户
                    elif human_approval_callback and not current_state.get('plan_approved', False):
                        # 设置状态为 等待用户响应
                        current_state['current_step'] = 'awaiting_approval'

                        # 调用 human_callback 函数
                        approved, feedback = human_approval_callback(current_state)

                        # Update the state
                        if approved:
                            current_state['plan_approved'] = True
                            current_state['user_feedback'] = None
                        else:
                            current_state['plan_approved'] = False
                            current_state['user_feedback'] = feedback

                        # Update graph state
                        self.graph.update_state(config, current_state)

                    approval_handled = True

                    for continue_output in self.graph.stream(None, config=config):
                        yield continue_output
                    return

    def get_workflow_schema(self) -> dict:
        return {
            "nodes": [
                "coordinator",
                "planner",
                "human_review",
                "researcher",
                "rapporteur"
            ],
            "edges": [
                ("coordinator", "planner"),
                ("planner", "human_review"),
                ("human_review", ["planner", "researcher"]),
                ("researcher", ["researcher", "rapporteur"]),
                ("rapporteur", "END")
            ],
            "entry_point": "coordinator",
            "conditional_edges": [
                {
                    "from": "human_review",
                    "function": "should_continue_research",
                    "destinations": ["planner", "researcher"]
                },
                {
                    "from": "researcher",
                    "function": "should_generate_report",
                    "destinations": ["researcher", "rapporteur"]
                }
            ]
        }

    def visualize(self, output_path: Optional[str] = None) -> str:
        try:
            # Try to get graph visualization
            from langgraph.graph import Graph

            mermaid = self.graph.get_graph().draw_mermaid()

            if output_path:
                with open(output_path, 'w') as f:
                    f.write(mermaid)
                return output_path
            else:
                return mermaid
        except Exception as e:
            return f"Visualization not available: {str(e)}"
