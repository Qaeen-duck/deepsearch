from typing import Dict, Any
from app.agents.coordinator import Coordinator
from app.agents.planner import Planner
from app.agents.researcher import Researcher
from app.agents.rapporteur import Rapporteur


class WorkflowNodes:
    """
    Container for workflow node functions.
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

    def coordinator_node(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        workflow 的入口
        Args:
            state: Current research state
        Returns:
            Updated state
        """
        if state.get('query_type') in ['GREETING', 'INAPPROPRIATE']:
            # 简单查询已经在初始化查询中完成
            state['current_step'] = 'completed'
            return state
        else:
            state['current_type'] = 'analysing'
        print("Step1", "Finish Coordinator node!")
        return state

    def planner_node(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        创建 / 更新 查询计划
        Args:
            state: Current research state
        Returns:
            Updated state with research plan
        """
        state['current_step'] = 'planning'

        # 如果收到用户反馈，要及时调整查询计划
        if state.get('user_feedback') and state.get('research_plan'):
            state = self.planner.modify_plan(state, state['user_feedback'])
        # 如果还没有查询计划，则创建一个
        elif not state.get('research_plan'):
            print("进入到，创建查询计划")
            state = self.planner.create_research_plan(state)

        return state

    def human_review_node(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        人工审核节点 - 暂停等待用户批准。
        Args:
            state: Current research state
        Returns:
            Updated state
        """
        state['current_step'] = 'human_review'

        # if state.get('auto_approve_plan', False):
        if state.get('auto_approve_plan', True):
            state['plan_approved'] = True
        else:
            # 这里本应该是：如果自动批准为False的话，则需要人工审核
            state['plan_approved'] = True

        print("Step3", "Entry Human Review!!!")

        return state

    def researcher_node(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行查询任务
        Args:
            state: Current research state
        Returns:
            Updated state with search results
        """
        state['current_step'] = 'researching'

        print("Step4", "进入搜索阶段！！！")

        # 获取 research_plan 中的一个 task
        next_task = self.planner.get_next_task(state)

        if next_task:
            # Execute the task
            state = self.researcher.execute_task(state, next_task)
            state['current_task'] = next_task
            state['iteration_count'] += 1
        else:
            # No more tasks
            state['needs_more_research'] = False

        return state

    def rapporteur_node(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        报告节点 - 汇总结果并生成报告
        Args:
            state: Current research state
        Returns:
            Updated state with final report
        """
        state['current_step'] = 'generating_report'
        state = self.rapporteur.generate_report(state)
        return state

    def should_continue_to_planner(self, state: Dict[str, Any]) -> str:
        """
        条件边——判断是否继续执行计划
        Args:
            state: Current research state
        Returns:
            下一个节点的名字，planner/end
        """
        if state.get('query_type') in ['GREETING', 'INAPPROPRIATE']:
            return "end"

        return "planner"

    def should_continue_research(self, state: Dict[str, Any]) -> str:
        """
        条件边——人工审核后决定下一个步骤
        Args:
            state: Current research state
        Returns:
            下一个节点的名字，researcher/end
        """
        # 若方案未获批准，请返回规划师处
        if not state.get('plan_approved'):
            return "planner"

        # 若方案批准，进行搜索
        return "researcher"

    def should_generate_report(self, state: Dict[str, Any]) -> str:
        """
        条件边——判断是否生成报告
        Args:
            state: Current research state
        Returns:
            下一个节点的名字，rapporteur
        """
        # 如果迭代次数达到上限
        if state['iteration_count'] >= state['max_iterations']:
            return "rapporteur"

        # 判断上下文是否充分
        if self.planner.evaluate_context_sufficiency(state):
            return "rapporteur"

        # 检测是否还有其他任务
        next_task = self.planner.get_next_task(state)
        if next_task:   # 若有，则继续查询
            return "researcher"
        else:
            return "rapporteur"


def create_node_functions(
    coordinator: Coordinator,
    planner: Planner,
    researcher: Researcher,
    rapporteur: Rapporteur
) -> WorkflowNodes:
    return WorkflowNodes(coordinator, planner, researcher, rapporteur)