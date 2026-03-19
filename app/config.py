import os
from typing import Optional, Dict, Any
from dotenv import load_dotenv
from pydantic import BaseModel, Field


class LLMConfig(BaseModel):
    """LLM的配置"""
    provider: str = Field(default="qwen-plus", description="LLM模型")
    model: Optional[str] = Field(default=None, description="LLM模型名称")
    api_key: str = Field(..., description="LLM模型API密钥")     # 必填字段
    temperature: float = Field(default=0.7, description="LLM模型输出的稳定性")
    max_tokens: Optional[int] = Field(default=None, description="LLM模型输入输出的token数")


class SearchConfig(BaseModel):
    """提供查询服务的API配置"""
    tavily_api_key: Optional[str] = Field(default=None, description="Tavily API密钥")
    mcp_server_url: Optional[str] = Field(default=None, description="MCP server URL")
    mcp_api_key: Optional[str] = Field(default=None, description="MCP API key")


class WorkflowConfig(BaseModel):
    """整个图工作流的配置"""
    max_iterations: int = Field(default=5, description="最大迭代次数")
    auto_approval_plan: bool = Field(default=False, description="自动批准查询计划")
    output_dir: str = Field(default="output", description="输出目录")


class RedisConfig(BaseModel):
    """Redis的配置"""
    redis_url: str = Field(default="redis://default:123456@127.0.0.1:6379", description="Redis URL")


class EmbeddingConfig(BaseModel):
    """嵌入的配置"""
    embedding_model: str = Field(default="BAAI/bge-small-zh-v1.5", description="嵌入模型")


class Config(BaseModel):
    """总配置"""
    llm: LLMConfig
    search: SearchConfig
    workflow: WorkflowConfig
    memory: RedisConfig
    embedding: EmbeddingConfig


def load_config_from_env() -> Config:
    """从环境变量中加载配置"""
    # 加载.env文件
    load_dotenv()

    # 获取LLM
    llm_provider = os.getenv("LLM_PROVIDER", "aliyun").lower()

    llm_model = os.getenv("LLM_MODEL_NAME", "QWEN_API_KEY")

    llm_api_key = os.getenv("LLM_API_KEY")

    if not llm_api_key:
        raise ValueError(f"API key not found for {llm_provider}. Please set {llm_model} in .env file")

    # 创建LLM配置
    llm_config = LLMConfig(
        provider=llm_provider,
        model=llm_model,
        api_key=llm_api_key,
        temperature=float(os.getenv("LLM_TEMPERATURE", 0.7)),
        max_tokens=int(os.getenv("LLM_MAX_TOKENS")) if os.getenv("LLM_MAX_TOKENS") else None
    )

    # 创建搜索配置
    search_config = SearchConfig(
        tavily_api_key=os.getenv("TAVILY_API_KEY"),
        mcp_server_url=os.getenv("MCP_SERVER_URL"),
        mcp_api_key=os.getenv("MCP_API_KEY")
    )

    # 创建工作流配置
    workflow_config = WorkflowConfig(
        max_iterations=int(os.getenv("MAX_ITERATIONS", 5)),
        auto_approval_plan=os.getenv("AUTO_APPROVAL_PLAN", "false").lower() == "true",
        output_dir=os.getenv("OUTPUT_DIR", "output")
    )

    # 创建Redis配置
    redis_config = RedisConfig(
        redis_url=os.getenv("REDIS_URL", "redis://default:123456@127.0.0.1:6379")
    )

    embedding_config = EmbeddingConfig(
        embedding_model=os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5")
    )

    return Config(
        llm=llm_config,
        search=search_config,
        workflow=workflow_config,
        memory=redis_config,
        embedding=embedding_config
    )


def save_config_to_file(config: Config, file_path: str) -> bool:
    """保存配置到文件"""
    try:
        with open(file_path, 'w') as f:
            f.write(config.model_dump_json(indent=2))
        return True
    except Exception as e:
        print(f"Error saving config: {e}")
        return False


def load_config_from_file(file_path: str) -> Config:
    """从文件中加载配置"""
    import json

    with open(file_path, 'r') as f:
        config_dict = json.load(f)

    return Config(**config_dict)


def get_default_config() -> Dict[str, Any]:
    """获取默认配置"""
    return {
        "llm": {
            "provider": "qwen-plus",
            "model": "qwen-plus",
            "temperature": 0.7,
            "max_tokens": None
        },
        "search": {
            "tavily_api_key": None,
            "mcp_server_url": None,
            "mcp_api_key": None
        },
        "workflow": {
            "max_iterations": 5,
            "auto_approve_plan": False,
            "output_dir": "./outputs"
        }
    }

