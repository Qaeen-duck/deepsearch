from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse, JSONResponse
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
from loguru import logger
import sys
from IPython.display import Image, display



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


# @asynccontextmanager
# async def lifespan(app: FastAPI):
#     # 初始化
#     print("🚀 初始化Deep Research系统")
#     load_config_from_env()  # 加载配置
#     logger.info(
#
#     )
#     yield

app = FastAPI(
    title="Deep Researcher",
    description="A deep learning-powered research assistant",
    version="0.1.0",
    # docs_url="/docs",
    # redoc_url="/redoc"
    # lifespan=lifespan
)


# -------------------------
# Request / Response Models
# -------------------------
class ResearchRequest(BaseModel):
    query: str
    provider: Optional[str] = "aliyun"
    model: Optional[str] = "qwen-plus"
    max_iterations: Optional[int] = 5
    auto_approve: Optional[bool] = True
    output_format: Optional[str] = "markdown"


class ResearchResponse(BaseModel):
    success: bool
    report: Optional[str] = None
    message: Optional[str] = None


@app.middleware("http")
async def catch_key_error(request: ResearchRequest, call_next):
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
async def run_research(request: ResearchRequest) -> ResearchResponse:
    if not request.query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    try:
        config = load_config_from_env()
        config.llm.provider = request.provider
        config.llm.model = request.model
        config.workflow.max_iterations = request.max_iterations
        config.workflow.auto_approval_plan = request.auto_approve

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

        # Run Workflow
        final_state = None

        final_state = workflow.run(
            query=request.query,
            max_iterations=request.max_iterations,
            auto_approve=request.auto_approve,
            output_perform=request.output_format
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
            return ResearchResponse(
                success=True,
                report=final_state.get("final_report")
            )

        if final_state and final_state.get("simple_response"):
            return ResearchResponse(
                success=True,
                report=final_state.get("simple_response")
            )

        print("final state:", final_state)

        return ResearchResponse(
            success=False,
            message="Research did not complete successfully"
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))




