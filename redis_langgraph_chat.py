from typing import TypedDict, List, Annotated
from langchain_core.messages import BaseMessage
from langchain_openai import ChatOpenAI
from langchain_community.chat_models import ChatTongyi
from langgraph.graph import StateGraph, START, END
import redis
from langgraph.checkpoint.redis import RedisSaver
from langchain_core.messages import HumanMessage
from langgraph.graph.message import add_messages


class State(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]    # 每当有新的消息时，会自动添加到 messages 中

llm = ChatTongyi(
    model="qwen-plus",
    api_key="sk-35dac72c7f424a9b86a34ca76748c0af",
    temperature=0,
)

def chatbot(state: State):
    response = llm.invoke(state["messages"])
    # 返回新消息，add_messages 会自动将其与历史记录合并
    return {
        "messages": [response]
    }

builder = StateGraph(State)
builder.add_node("chatbot", chatbot)
builder.add_edge(START, "chatbot")
builder.add_edge("chatbot", END)

redis_client = redis.Redis.from_url("redis://default:123456@127.0.0.1:6379")
checkpointer = RedisSaver(
    redis_client=redis_client,
)
# # 手动初始索引
checkpointer.setup()
config = {
    "configurable": {
        "thread_id": "user_1"
    }
}

graph = builder.compile(
    checkpointer=checkpointer,
)

while True:
    user_input = input("User: ")
    result = graph.invoke(
        {
            "messages": [HumanMessage(content=user_input)]
        },
        config=config
    )
    print("AI:", result["messages"][-1].content)