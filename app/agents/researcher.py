"""
Researcher Agent
职责：
    执行搜索任务
    支持：Tavily; arXiv;MCP
"""


from typing import Dict, List, Optional
from app.schemas import SearchResult, SubTask
from app.state import ResearchState
from app.llm.base import BaseLLM
from app.prompts.loader import PromptLoader
from app.services.arxiv_search import ArxivSearch
from app.services.tavily_search import TavilySearch
from app.services.mcp_client import MCPClient


class Researcher:
    """
    Researcher Agent
    职责：
    - 执行信息检索任务
    - 从多个数据源进行搜索
    - 筛选并整理搜索结果
    - 整合不同来源的结果
    - 提取相关信息
    """
    def __init__(
            self,
            llm: BaseLLM,
            tavily_api_key: Optional[str] = None,
            mcp_server_url: Optional[str] = None,
            mcp_api_key: Optional[str] = None
    ):
        self.llm = llm
        self.tavily = TavilySearch(tavily_api_key) if tavily_api_key else None
        self.arxiv = ArxivSearch()
        self.mcp = MCPClient(mcp_server_url, mcp_api_key) if mcp_server_url else None
        self.prompt_loader = PromptLoader()

    def execute_task(self, state: ResearchState, task: SubTask) -> ResearchState:
        """
        执行单个任务
        Args:
            state: 搜索状态
            task: 要执行的任务
        Returns:
            更新后的搜索状态
        """
        results = []

        for query in task.get('search_queries', []):
            for source in task.get('sources', []):
                result = self._search(query, source)
                if result:
                    result['task_id'] = task['task_id']
                    results.append(result)

        # Add results to state
        if 'research_results' not in state:
            state['research_results'] = []

        state['research_results'].extend(results)

        if state.get('research_plan'):
            for t in state['research_plan'].get('sub_tasks', []):
                if t.get('task_id') == task['task_id']:
                    t['status'] = 'completed'
                    break

        return state

    def _search(self, query: str, source: str) -> Optional[SearchResult]:
        try:
            if source == 'tavily' and self.tavily:
                return self.tavily.search(query)
            elif source == 'arxiv':
                return self.arxiv.search(query)
            elif source == 'mcp' and self.mcp:
                import asyncio
                return asyncio.run(self.mcp.search(query))
            else:
                return self.tavily.search(query)
        except Exception as e:
            return {
                'query': query,
                'source': source,
                'results': [],
                'error': str(e)
            }

    def aggregate_results(self, results: List[SearchResult]) -> Dict:
        """
        整合搜索结果
        Args:
            results: 搜索结果列表
        Returns:
            整合后的结果
        """
        by_source = {}
        for result in results:
            source = result.get('source', 'unknown')
            if source not in by_source:
                by_source[source] = []
            by_source[source].append(result)

        # Calculate statistics
        total_results = sum(len(r.get('results', [])) for r in results)

        return {
            'total_searches': len(results),
            'total_results': total_results,
            'by_source': {
                source: {
                    'count': len(source_results),
                    'total_items': sum(len(r.get('results', [])) for r in source_results)
                }
                for source, source_results in by_source.items()
            }
        }

    def extract_relevant_info(self, state: ResearchState) -> str:
        """
        从搜索结果中提取相关信息
        Args:
            state: 搜索状态
        Returns:
            提取的信息
        """
        results = state.get('research_results', [])

        all_items = []
        for result in results:
            for item in result.get('results', []):
                all_items.append({
                    'source': result.get('source'),
                    'query': result.get('query'),
                    'title': item.get('title'),
                    'snippet': item.get('snippet'),
                    'url': item.get('url')
                })

        prompt = self.prompt_loader.load(
            'researcher_extract_info',
            query=state['query'],
            search_results=self._format_results_for_prompt(all_items[:20])  # Limit to top 20 results
        )

        summary = self.llm.generate(prompt, temperature=0.5)
        return summary

    def _format_results_for_prompt(self, items: List[Dict]) -> str:
        """
        将搜索结果格式化为提示中的可读形式
        Args:
            items: 搜索结果列表
        Returns:
            格式化后的结果
        """
        formatted = []
        for i, item in enumerate(items, 1):
            formatted.append(f"\n{i}. [{item.get('source')}] {item.get('title', 'No title')}")
            formatted.append(f"   URL: {item.get('url', 'N/A')}")
            formatted.append(f"   {item.get('snippet', 'No snippet')[:200]}...")

        return '\n'.join(formatted)

    def __repr__(self) -> str:
        """String representation."""
        sources = []
        if self.tavily:
            sources.append('tavily')
        if self.arxiv:
            sources.append('arxiv')
        if self.mcp:
            sources.append('mcp')
        return f"Researcher(sources={sources})"