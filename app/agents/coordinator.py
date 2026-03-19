"""
Coordinator Agent
    接收用户输入
    初始化研究状态
    启动 Planner
"""

from typing import Dict, Optional, Any
from app.llm.base import BaseLLM
from app.prompts.loader import PromptLoader


class Coordinator:
    """
    Coordinator agent - 整个查询工作流的入口

    职责：
    - 接受用户的请求
    - 对问题进行分类（greeting，inappropriate，research）
    - 解决简单的问题（greeting，inappropriate）
    - 为复杂问题初始化查询工作流的State
    - 管理用户-系统的交互
    - 把控工作流生命周期
    """
    def __init__(self, llm: BaseLLM):
        self.llm = llm
        self.prompt_loader = PromptLoader()

    def classify_query(self, user_query: str, session_messages: list = None) -> str:
        """
        对用户问题进行分类

        Args:
            user_query: 用户输入问题
            session_messages: 会话历史消息列表

        Returns:
            Query type: 'GREETING', 'INAPPROPRIATE', 'RESEARCH'
        """
        # 构建历史上下文
        history_context = ""
        if session_messages and len(session_messages) > 0:
            history_lines = []
            for msg in session_messages:
                role = msg.get("role", "unknown")
                content = msg.get("content", "")[:200]  # 限制长度
                history_lines.append(f"{role}: {content}")
            history_context = "\n".join(history_lines)
            history_context = f"\n\n【对话历史】\n{history_context}\n【对话历史结束】\n"
        
        prompt = self.prompt_loader.load(
            'coordinator_classify_query',
            user_query=user_query, 
            history_context=history_context
        )

        query_type = self.llm.generate(prompt).strip().upper()

        # 验证分类结果
        if query_type not in ['GREETING', 'INAPPROPRIATE', 'RESEARCH']:
            query_type = 'RESEARCH'

        return query_type

    def handle_simple_query(self, user_query: str, query_type: str) -> str:
        """
        处理一些简单的不需要搜索的问题

        Args:
            user_query: 用户输入
            query_type: 问题类型（'GREETING', 'INAPPROPRIATE'）
        Returns:
             直接输出回答
        """
        prompt = self.prompt_loader.load(
            'coordinator_simple_response',
            user_query=user_query,
            query_type=query_type
        )
        response = self.llm.generate(prompt).strip()
        return response

    def initialize_research(
        self, 
        user_query: str, 
        session_id: str, 
        session_messages: list = None,
        auto_approve: bool = False, 
        output_format: str = 'markdown') -> Dict[str, Any]:
        """
        初始化查询工作流

        Args:
            user_query: 用户输入
            session_id: 一次对话线程
            session_messages: 会话历史消息
            auto_approve: 是否自动通过计划
            output_format: 输出格式（'markdown', 'html'）
        Returns:
            返回初始化的查询状态
        """
        # 如果没有会话消息，初始化为空列表
        if session_messages is None:
            session_messages = []

        # 首先对问题分类（带历史上下文）
        query_type = self.classify_query(user_query, session_messages)

        # 初始化状态
        state = {
            'session_id': session_id,
            'query': user_query,    # 用户问题
            'query_type': query_type,   # 添加问题类型到State中，GREETING、INAPPROPRIATE、RESEARCH
            'messages': session_messages,
            'research_plan': None,  # 查询计划，json格式，包含research_goal、sub_tasks、completion_criteria、estimated_iterations
            'plan_approved': True,  # 计划是否通过
            'research_results': [], # 搜索结果，列表，每个元素是一个字典，包含title、description、url
            'current_task': None,   # 当前的查询任务
            'iteration_count': 0,   # 记录迭代次数
            'max_iterations': 5,    # 最大迭代次数
            'current_step': 'initializing', # 当前步骤
            'needs_more_research': False,   # 是否需要进一步查询
            'user_feedback': None,  # 用户反馈
            'auto_approve_plan': auto_approve,  # Add auto_approve flag to state
            'simple_response': None,  # For storing direct responses to simple queries
            'output_format': output_format,  # 报告格式，markdown或html
            'report_id': None,   # 报告的ID
            'report_summary': None,    # 报告的摘要
            'final_report': None,  # 最终的形成的报告，markdown格式的str
        }

        if query_type in ['GREETING', 'INAPPROPRIATE']:
            state['simple_response'] = self.handle_simple_query(user_query, query_type)

            state['current_step'] = 'completed'
            state['needs_more_research'] = False

        return state

    def process_user_input(self, state: Dict[str, Any], user_input: str) -> Dict[str, Any]:
        """
        处理用户输入与反馈
        Args:
            state: 查询状态
            user_input: 用户输入
        Returns:
            更新后的查询状态
        """
        # 储存用户反馈
        state['user_feedback'] = user_input
        # 分析用户意图
        prompt = self.prompt_loader.load(
            'coordinator_analyze_intent',
            user_input=user_input,
            current_step=state['current_step']
        )

        intent = self.llm.generate(prompt).strip().upper()

        # 根据用户意图更新状态
        if intent == 'APPROVE':
            state['plan_approved'] = True
        elif intent == 'MODIFY':
            state['plan_approved'] = False
        elif intent == 'REJECT':
            state['plan_approved'] = False
            state['research_plan'] = None

        return state

    def delegate_to_planner(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        将任务委托给Planner
        Args:
            state: 查询状态
        Returns:
            更新后的查询状态
        """
        state['current_step'] = 'planning'
        return state

    def handle_completion(self, state: Dict[str, Any]) -> Dict:
        """
        处理查询完成
        Args:
            state: 查询状态
        Returns:
            更新后的查询状态
        """
        return {
            'status': 'completed',
            'query': state['query'],
            'iterations': state['iteration_count'],
            'report': state['final_report'],
            'total_results': len(state['research_results'])
        }

    def __repr__(self) -> str:
        return f"Coordinator(LLM={self.llm})"