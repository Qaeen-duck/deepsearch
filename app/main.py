from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse, JSONResponse
from starlette.datastructures import State
from contextlib import asynccontextmanager
from dotenv import load_dotenv
from pydantic import BaseModel
from typing import Optional, Dict
from app.config import load_config_from_env
from app.llm.qwen_llm import QWenLLM
from app.agents.coordinator import Coordinator
from app.agents.planner import Planner
from app.agents.researcher import Researcher
from app.agents.rapporteur import Rapporteur
from app.workflow.graph import ResearchWorkflow
from app.workflow.graph import create_research_graph
from app.memory.redis_memory import RedisMemory, load_report
from app.memory.vector_cache import VectorCache
from loguru import logger
import sys




# 添加控制台日志处理程序
logger.add(
    sys.stderr,
    level="INFO",
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <4}</level> | <cyan>using_function:{function}</cyan> | <cyan>{file}:{line}</cyan> | <level>{message}</level>",
    colorize=True,
)


# 添加错误日志文件处理程序
logger.add(
    sink=sys.stderr,
    level="ERROR",
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <4}</level> | <cyan>using_function:{function}</cyan> | <cyan>{file}:{line}</cyan> | <level>{message}</level>",
    colorize=True,
)


load_dotenv()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 初始化
    print("🚀 应用启动中...")

    # 1. 加载配置
    config = load_config_from_env()

    # 2. 初始化 Redis
    app.state.memory = RedisMemory(config.memory.redis_url)

    # 3. 初始化 向量缓存
    app.state.vector_cache = VectorCache(embedding_model=config.embedding.embedding_model)

    # 4. （可选）初始化 LLM
    app.state.config = config
    print("✅ 初始化完成")
    yield
    print("🧹 应用关闭")

app = FastAPI(
    title="Deep Researcher",
    description="A deep learning-powered research assistant",
    version="0.1.0",
    lifespan=lifespan
)


# -------------------------
# Request / Response Models
# -------------------------
class ResearchRequest(BaseModel):
    query: str
    session_id: Optional[str] = None
    output_format: Optional[str] = "markdown"
    output_dir: Optional[str] = None   # 保存结果
    use_context: Optional[bool] = True  # 是否使用上下文


class ResearchResponse(BaseModel):
    success: bool
    session_id: Optional[str] = None  # 会话ID
    saved: Optional[str] = None     # 保存报告的路径
    report: Optional[str] = None
    message: Optional[str] = None
    source: Optional[str] = None    # 返回来源标记


@app.middleware("http")
async def catch_key_error(request: Request, call_next):
    try:
        response = await call_next(request)
        return response
    except KeyError as e:
        import traceback
        traceback.print_exc()
        return JSONResponse(status_code=500, content={"detail": f"KeyError: {e}"})


@app.get("/health")
def health_check() -> Dict[str, str]:
    return {"status": "ok"}


@app.post("/research", response_model=ResearchResponse)
async def run_research(request: ResearchRequest, request_obj: Request):
    if not request.query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    try:
        # 从app.state中获取配置
        memory = request_obj.app.state.memory   # 初始化Redis
        vector_cache = request_obj.app.state.vector_cache   # 初始化向量缓存
        config = request_obj.app.state.config

        # 获取或创建会话ID
        session_id = memory.get_or_create_session(request.session_id)

        # ============== 缓存命中 ==================
        # 1. 精准缓存（MD5精确匹配）
        cache = memory.get_query_cache(request.query)
        if cache:
            report = load_report(cache["file_path"])
            print("缓存命中，报告路径：", cache["file_path"])
            return ResearchResponse(success=True, session_id=session_id, report=report, source="精确缓存")
        # 2. 语义缓存（基于向量相似度）
        semantic_result = vector_cache.search(query=request.query)
        if semantic_result:
            try:
                meta = semantic_result["metadata"]
                score = semantic_result["score"]
                report = load_report(meta["file_path"])
                print(f"语义缓存命中，相似度：{score}，报告路径：{meta['file_path']}")

                # 回填Redis
                memory.set_query_cache(
                    query=request.query,
                    report_id=meta["report_id"],
                    file_path=meta['file_path'],
                )

                return ResearchResponse(success=True, session_id=session_id, report=report, source="语义缓存")
            except Exception as e:
                print("语义缓存命中但文件读取失败：", e)
                # fallback 到正常流程
                pass

        # 3. 添加上下文信息（如果使用上下文）
        enriched_query = request.query
        if request.use_context:
            session_data = memory.get_session(session_id)
            if session_data and session_data.get("report_summaries"):
                summaries = session_data.get("report_summaries", [])
                if summaries:
                    context = "基于之前的研究：" + " ".join(summaries[-2:])  # 只使用最近两个摘要
                    enriched_query = f"{context} {request.query}"

        # Create LLM
        llm = QWenLLM(api_key=config.llm.api_key, model=config.llm.model)

        # Initialize Agents
        coordinator = Coordinator(llm)
        planner = Planner(llm)
        researcher = Researcher(
            llm=llm,
            tavily_api_key=config.search.tavily_api_key,
            mcp_server_url=config.search.mcp_server_url,
            mcp_api_key=config.search.mcp_api_key)
        rapporteur = Rapporteur(llm)

        # Create Workflow
        workflow = ResearchWorkflow(
            coordinator=coordinator,
            planner=planner,
            researcher=researcher,
            rapporteur=rapporteur
        )

        # 4. 添加用户消息到对话历史
        memory.add_message(session_id, "user", request.query)

        # Run Workflow
        final_state = None

        # 获取会话历史消息
        session_messages = memory.get_messages(session_id)

        final_state = workflow.run(
            query=enriched_query,
            max_iterations=config.workflow.max_iterations,
            auto_approve=config.workflow.auto_approval_plan,
            output_perform=request.output_format,
            session_id=session_id,
            session_messages=session_messages
        )

        # stream = workflow.stream_interactive(
        #     query=request.query,
        #     max_iterations=request.max_iterations,
        #     auto_approve=request.auto_approve,
        #     human_approval_callback=None,
        #     output_perform=request.output_format
        # )
        #
        # for state_update in stream:
        #     for node_name, state in state_update.items():
        #         if isinstance(state, tuple):
        #             if len(state) >= 1 and isinstance(state[0], dict):
        #                 final_state = state[0]
        #         elif isinstance(state, dict):
        #             final_state = state

        if final_state and final_state.get("final_report"):
            saved_path = None
            if request.output_dir:
                import os
                import re

                # 处理路径：支持相对路径和绝对路径
                output_dir = request.output_dir
                if not os.path.isabs(output_dir):
                    # 如果是相对路径，基于项目根目录
                    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                    output_dir = os.path.join(project_root, output_dir)
                
                # 确保目录存在
                os.makedirs(output_dir, exist_ok=True)

                # 生成安全的文件名
                safe_filename = re.sub(r'[^\w\-_\. ]', '_', request.query)
                # 根据输出格式确定文件扩展名
                output_format = final_state.get('output_format', 'markdown')
                extension = '.html' if output_format == 'html' else '.md'

                # 构建完整的文件路径
                saved_path = os.path.join(output_dir, f"{safe_filename}{extension}")

                # 保存报告
                save_success = rapporteur.save_report(final_state.get("final_report"), saved_path)
                if not save_success:
                    saved_path = None

            # 从state中获取报告摘要
            report_summary = final_state.get("report_summary", "")
            
            # 添加助手回复到对话历史
            memory.add_message(session_id, "assistant", report_summary)

            # 添加报告信息到会话
            if report_summary:
                import uuid
                report_id = str(uuid.uuid4())
                memory.add_report(session_id, report_id, report_summary)

                # 写入query缓存（此时，只有生成了report的search类型的问题才会有query缓存）
                memory.set_query_cache(
                    query=request.query,
                    report_id=report_id,
                    file_path=saved_path,
                )

                # 写入semantic缓存
                vector_cache.add(
                    query=request.query,
                    report_id=report_id,
                    summary=report_summary,
                    file_path=saved_path,
                )
            
            return ResearchResponse(
                success=True,
                session_id=session_id,
                saved=saved_path,
                report=final_state.get("final_report")
            )

        if final_state and final_state.get("simple_response"):
            # 添加助手回复到对话历史
            memory.add_message(session_id, "assistant", final_state.get("simple_response"))

            return ResearchResponse(
                success=True,
                session_id=session_id,
                report=final_state.get("simple_response")
            )

        print("final state:", final_state)

        return ResearchResponse(
            success=False,
            message="Research did not complete successfully"
        )

    except Exception as e:
        # raise HTTPException(status_code=500, detail=str(e))
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))




