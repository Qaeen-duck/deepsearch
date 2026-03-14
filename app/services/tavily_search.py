"""
Tacily Search Tool
提供网页搜索
"""


from typing import List, Dict, Optional
from tavily import TavilyClient
from datetime import datetime


class TavilySearch:
    """
    Tavily search tool for web information retrieval.
    """
    def __init__(self, api_key: str):
        self.client = TavilyClient(api_key=api_key)

    def search(
            self,
            query: str,
            max_results: int = 5,
            search_depth: str="advanced",
            include_domains: Optional[List[str]] = None,
            exclude_domains: Optional[List[str]] = None
    ) -> Dict:
        """
        用 Tavily 进行网页搜索
        Args:
            query: 查询的问题
            max_results: 返回的最大结果数量
            search_depth: basic or advanced
            include_domains: 包含的域名
            exclude_domains: 排除的域名
        Return:
            Dictionary containing search results
        """
        try:
            response = self.client.search(
                query=query,
                max_results=max_results,
                search_depth=search_depth,
                include_domains=include_domains,
                exclude_domains=exclude_domains
            )

            results = []
            for item in response.get('results', []):
                results.append({
                    'title': item.get('title', ''),
                    'url': item.get('url', ''),
                    'snippet': item.get('content', ''), # 片段
                    'relevance_score': item.get('score', 0.0),
                    'metadata': {
                        'published_date': item.get('published_date'),
                        'raw_content': item.get('raw_content')
                    }
                })

            return {
                'query': query,
                'source': 'tavily',
                'results': results,
                'timestamp': datetime.now().isoformat(),
                'total_results': len(results)
            }

        except Exception as e:
            return {
                'query': query,
                'source': 'tavily',
                'results': [],
                'timestamp': datetime.now().isoformat(),
                'error': str(e)
            }

    def get_search_context(
            self,
            query: str,
            max_results: int = 5
    ) -> str:
        """
        获取格式化搜索上下文
        Args:
            query: 搜索问题
            max_results: 最大结果数量
        Return:
            搜索上下文
        """
        try:
            context = self.client.get_search_context(   # 返回整理好的文本（灵活性低）
                query=query,
                max_results=max_results
            )
            return context
        except Exception as e:
            return f"Error retrieving search context: {str(e)}"