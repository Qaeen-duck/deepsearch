"""
Rapporteur Agent
本模块实现了报告员代理，负责生成最终研究报告
"""


from typing import Dict, List
from datetime import datetime
from app.state import ResearchState
from app.llm.base import BaseLLM
from app.prompts.loader import PromptLoader


class Rapporteur:
    """
    Rapporteur Agent
    职责：
    - 总结研究发现
    - 整理收集的信息
    - 生成结构化报告（Markdown或HTML格式）
    - 规范引用和参考文献格式
    - 确保报告连贯性与可读性
    """
    def __init__(self, llm: BaseLLM):
        self.llm = llm
        self.prompt_loader = PromptLoader()

    def generate_report(self, state: ResearchState) -> ResearchState:
        """
        生成一份全面的报告
        Args:
            state: Current research state with all research results
        Returns:
            Updated state with final report
        """
        query = state['query']
        plan = state.get('research_plan', {})
        results = state.get('research_results', [])
        output_format = state.get('output_format', 'markdown')

        # 生成摘要
        summary = self._summarize_findings(query, results)

        # 保存报告摘要到state(供Redis缓存)
        state['report_summary'] = summary

        # # 随机生成报告ID
        # report_id = str(uuid.uuid4())[:8]
        # state['report_id'] = report_id 

        organized_info = self._organize_information(summary, results)

        if output_format == 'html':
            report = self._generate_html_report(
                query=query,
                plan=plan,
                summary=summary,
                organized_info=organized_info,
                results=results
            )
        else:
            report = self._generate_markdown_report(
                query=query,
                plan=plan,
                summary=summary,
                organized_info=organized_info,
                results=results
            )

        # Update state
        state['final_report'] = report
        state['current_step'] = 'completed'

        return state

    def _summarize_findings(self, query: str, results: List[Dict]) -> str:
        """
        总结 findings
        Args:
            query: The original research query
            results: List of research results
        Returns:
            A summary of the findings
        """
        all_content = []
        for result in results:
            for item in result.get('results', []):
                all_content.append(f"- {item.get('title', 'No title')}: {item.get('snippet', '')[:200]}")

        content_text = '\n'.join(all_content[:30])  # Limit to 30 items

        # 用LLM总结
        prompt = self.prompt_loader.load(
            'rapporteur_summarize',
            query=query,
            research_findings=content_text
        )

        summary = self.llm.generate(prompt, temperature=0.5, max_tokens=2000)
        return summary

    def _organize_information(self, summary: str, results: List[Dict]) -> Dict:
        """
        整理信息
        Args:
            summary: Summary of the findings
            results: List of research results
        Returns:
            整理信息结构
        """
        # 用LLM提取主题关键词
        prompt = self.prompt_loader.load(
            'rapporteur_organize_info',
            summary=summary
        )

        response = self.llm.generate(prompt, temperature=0.5)

        import json
        try:
            start = response.find('{')
            end = response.rfind('}') + 1
            if start != -1 and end > start:
                json_str = response[start:end]
                organized = json.loads(json_str)
                return organized
        except json.JSONDecodeError:
            pass

        # Fallback structure
        return {
            'themes': [
                {
                    'name': '核心发现',
                    'key_points': [summary[:500]]
                }
            ]
        }

    def _generate_markdown_report(
        self,
        query: str,
        plan: Dict,
        summary: str,
        organized_info: Dict,
        results: List[Dict]
    ) -> str:
        """
        生成Markdown报告
        Args:
            query: The original research query
            plan: The research plan
            summary: Summary of the findings
            organized_info: Organized information structure
            results: List of research results
        Returns:
            Markdown report
        """
        sections = []

        # Title
        sections.append(f"# 研究报告：{query}\n")

        # Metadata
        sections.append(f"**生成时间：** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        sections.append(f"**研究目标：** {plan.get('research_goal', query)}\n")
        sections.append(f"**信息来源数量：** {len(results)}\n")

        # Executive Summary
        sections.append("\n## 执行摘要\n")
        sections.append(summary)

        # Key Findings (organized by themes)
        sections.append("\n## 核心发现\n")
        for theme in organized_info.get('themes', []):
            sections.append(f"\n### {theme['name']}\n")
            for point in theme.get('key_points', []):
                sections.append(f"- {point}\n")

        # Synthesized Analysis (NEW: generate integrated analysis instead of simple listing)
        sections.append("\n## 深度分析\n")
        sections.append(self._generate_synthesized_analysis(query, summary, organized_info, results))

        # References
        sections.append("\n## 参考资料\n")
        sections.append(self._format_citations(results))

        # Conclusion
        sections.append("\n## 结论\n")
        sections.append(self._generate_conclusion(query, summary))

        return '\n'.join(sections)

    def _format_detailed_results(self, results: List[Dict]) -> str:
        """
        格式化详细结果
        Args:
            results: List of research results
        Returns:
            Formatted detailed results
        """
        formatted = []
        result_num = 1

        for result in results:
            source = result.get('source', 'Unknown')
            query = result.get('query', 'N/A')

            formatted.append(f"\n### Source: {source.capitalize()}")
            formatted.append(f"**Query:** {query}\n")

            for item in result.get('results', [])[:5]:  # Top 5 per source
                title = item.get('title', 'No title')
                snippet = item.get('snippet', 'No description')
                url = item.get('url', '')

                formatted.append(f"{result_num}. **{title}**")
                if url:
                    formatted.append(f"   - URL: {url}")
                formatted.append(f"   - {snippet[:300]}...\n")
                result_num += 1

        return '\n'.join(formatted)

    def _format_citations(self, results):
        """
        格式化参考文献
        Args:
            results: List of research results
        Returns:
            Formatted citations
        """
        citations = []
        citation_num = 1

        for result in results:
            for item in result.get('results', []):
                title = item.get('title', 'Untitled')
                url = item.get('url', '')
                source = result.get('source', 'Unknown')

                if url:
                    citations.append(f"{citation_num}. {title} - {source.capitalize()} - [{url}]({url})")
                else:
                    citations.append(f"{citation_num}. {title} - {source.capitalize()}")

                citation_num += 1

        return '\n'.join(citations[:50])  # Limit to 50 citations

    def _generate_synthesized_analysis(
            self,
            query: str,
            summary: str,
            organized_info: Dict,
            results: List[Dict]
    ):
        """
        生成综合分析
        Args:
            query: The original research query
            summary: Summary of the findings
            organized_info: Organized information structure
            results: List of research results
        Returns:
            Generated synthesized analysis
        """
        key_content = []
        for result in results[:10]:  # Limit to first 10 results
            for item in result.get('results', [])[:3]:  # Top 3 per result
                key_content.append(f"- {item.get('snippet', '')[:300]}")

        content_text = '\n'.join(key_content)

        prompt = self.prompt_loader.load(
            'rapporteur_synthesized_analysis',
            query=query,
            summary=summary[:1500],
            key_content=content_text
        )

        analysis = self.llm.generate(prompt, temperature=0.6, max_tokens=2000)
        return analysis

    def _generate_conclusion(self, query: str, summary: str) -> str:
        """
        生成结论
        Args:
            query: The original research query
            summary: Summary of the findings
        Returns:
            Generated conclusion
        """
        prompt = self.prompt_loader.load(
            'rapporteur_conclusion',
            query=query,
            summary=summary[:1000]
        )

        conclusion = self.llm.generate(prompt, temperature=0.5, max_tokens=800)
        return conclusion

    def _generate_html_report(
        self,
        query: str,
        plan: Dict,
        summary: str,
        organized_info: Dict,
        results: List[Dict]
    ) -> str:
        """
        生成 HTML 报告
        Args:
            query: The original research query
            plan: The research plan
            summary: Summary of the findings
            organized_info: Organized information structure
            results: List of research results
        Returns:
            Generated HTML report
        """
        # Generate analysis and conclusion
        analysis = self._generate_synthesized_analysis(query, summary, organized_info, results)
        conclusion = self._generate_conclusion(query, summary)

        # Format themes as HTML-friendly text
        themes_text = ""
        for theme in organized_info.get('themes', []):
            themes_text += f"<h3>{theme['name']}</h3>\n<ul>\n"
            for point in theme.get('key_points', []):
                themes_text += f"<li>{point}</li>\n"
            themes_text += "</ul>\n"

        # Format citations
        citations = self._format_citations(results)

        # Generate HTML using LLM
        prompt = self.prompt_loader.load(
            'rapporteur_generate_html',
            query=query,
            research_goal=plan.get('research_goal', query),
            summary=summary,
            themes=themes_text,
            analysis=analysis,
            citations=citations,
            conclusion=conclusion
        )

        html_report = self.llm.generate(prompt, temperature=0.3, max_tokens=4000)

        # Clean up the HTML (remove markdown code blocks if LLM added them)
        if '```html' in html_report:
            html_report = html_report.split('```html')[1].split('```')[0].strip()
        elif '```' in html_report:
            html_report = html_report.split('```')[1].split('```')[0].strip()

        return html_report

    def save_report(self, report: str, filepath: str) -> str:

        """
                保存报告并返回文件路径
                Args:
                    report: The report to save
                    filepath: The path to save the report to
                Returns:
                    文件路径（如果保存成功）或None（如果保存失败）
                """
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(report)
            return filepath
        except Exception as e:
            print(f"Error saving report: {e}")
            return None

    def __repr__(self) -> str:
        return f"Rapporteur(llm={self.llm})"

