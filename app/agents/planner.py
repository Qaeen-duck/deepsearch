"""
Planner Agent

1 分析用户研究目标
2 创建 research plan
3 判断是否继续研究
"""

import json
from typing import Dict, List, Optional
from app.schemas import PlanStructure, SubTask
from app.state import ResearchState
from app.llm.base import BaseLLM
from app.prompts.loader import PromptLoader



class Planner:
    """
    Planner agent -

    职责：
    - 分析研究目的
    - 创建结构化查询计划
    - 将复杂任务拆分为多个子任务
    """
    def __init__(self, llm: BaseLLM):
        self.llm = llm
        self.prompt_loader = PromptLoader()

    def create_research_plan(self, state: ResearchState) -> ResearchState:
        """
        创建结构化查询计划
        """
        query = state['query']
        user_feedback = state.get('user_feedback', '')

        prompt = self.prompt_loader.load(
            'planner_create_plan',
            query=query,
            user_feedback=user_feedback if user_feedback else None
        )
        response = self.llm.generate(prompt, temperature=0.7)   # 返回json格式的字符串

        try:
            # 打印返回的response，以便调试
            print("Response from LLM:", response)

            start = response.find('{')  # 找不到返回-1
            end = response.rfind('}') + 1
            if start != -1 and end > start:
                json_str = response[start:end]
                plan = json.loads(json_str)
            else:
                plan = self._create_fallback_plan(query)

            # 打印解析后的plan，检查其格式
            print("Parsed Plan:", plan)

            # 确保sub_task存在且是一个列表
            sub_tasks = plan.get('sub_tasks', [])
            if isinstance(sub_tasks, list):
                for task in sub_tasks:
                    if isinstance(task, dict):
                        task['status'] = 'pending'
            else:
                print("Warning: 'sub_task' is not a list or is missing.")

            state['research_plan'] = plan
            state['max_iterations'] = plan.get('estimated_iterations', 5)

        except json.JSONDecodeError:
            print("JSON Decode Error: Falling back to default plan.")
            plan = self._create_fallback_plan(query)
            state['research_plan'] = plan

        return state

    def _create_fallback_plan(self, query: str) -> PlanStructure:
        """
        如果JSON解析失败，创建一个默认的查询计划
        """
        return {
            'research_goal': query,
            'sub_tasks': [
                {
                    'task_id': 1,
                    'description': f"Research: {query}",
                    'search_queries': [query],
                    'sources': ['tavily'],
                    'status': 'pending',
                    'priority': 1
                }
            ],
            'completion_criteria': 'Gather sufficient information to answer the query',
            'estimated_iterations': 2
        }

    def modify_plan(self, state: ResearchState, modifications: str) -> ResearchState:
        """
        根据用户反馈修改查询计划
        Args:
            state: 当前状态
            modifications: 用户的修改请求
        """
        current_plan = state['research_plan']

        prompt = self.prompt_loader.load(
            'planner_modify_plan',
            current_plan=json.dump(current_plan, indent=2), # 格式化json，前置缩进2空格
            modifications=modifications
        )
        response = self.llm.generate(prompt, temperature=0.7)

        try:
            start = response.find('{')  # 找不到返回-1
            end = response.rfind('}') + 1
            if start != -1 and end > start:
                json_str = response[start:end]
                modified_plan = json.loads(json_str)
                state['research_plan'] = modified_plan
        except json.JSONDecodeError:
            pass

        return state

    def evaluate_context_sufficiency(self, state: ResearchState) -> bool:
        """
        评估当前上下文是否足够
        """
        query = state['query']
        plan = state['research_plan']
        results = state['research_results']
        iteration = state['iteration_count']
        max_iterations = state['max_iterations']

        if iteration >= max_iterations:
            return True

        if not results:
            return False

        prompt = self.prompt_loader.load(
            'planner_evaluate_context',
            query=query,
            research_goal=plan.get('research_goal', query),
            completion_criteria=plan.get('completion_criteria', 'N/A'),
            results_count=len(results),
            current_iteration=iteration + 1,
            max_iterations=max_iterations
        )
        response = self.llm.generate(prompt, temperature=0.3).strip().upper()
        return response == 'YES'

    def get_next_task(self, state: ResearchState) -> Optional[SubTask]:
        """
        获取下一个任务
        返回下一个要执行的任务或者None
        """
        plan = state['research_plan']

        print("获取任务阶段的state", state)
        if not plan:
            return None

        tasks = sorted(
            plan.get('sub_tasks', []),
            key=lambda t: (t.get('priority', 99), t.get('task_id', 0))  # 按优先级和任务ID排序
        )

        for task in tasks:
            if task['status'] == 'pending':
                print("获取到任务了！")
                return task

        return None

    def format_plan_for_display(self, plan: PlanStructure) -> str:
        """
        格式化plan
        """
        output = []
        output.append(f"=Ë Research Goal: {plan.get('research_goal', 'N/A')}")
        output.append(f"\n=Ê Estimated Iterations: {plan.get('estimated_iterations', 'N/A')}")
        output.append(f"\n Completion Criteria: {plan.get('completion_criteria', 'N/A')}")
        output.append("\n\n=Ý Subtasks:")

        for task in plan.get('sub_tasks', []):
            output.append(f"\n  {task['task_id']}. {task['description']}")
            output.append(f"     Queries: {', '.join(task.get('search_queries', []))}")
            output.append(f"     Sources: {', '.join(task.get('sources', []))}")
            output.append(f"     Priority: {task.get('priority', 'N/A')}")
            output.append(f"     Status: {task.get('status', 'pending')}")

        return ''.join(output)

    def __repr__(self) -> str:
        return f"Planner(LLM={self.llm})"

