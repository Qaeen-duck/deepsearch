import redis
import json
import hashlib
import os
import time
from typing import List, Dict, Optional, Any


class RedisMemory:
    def __init__(self, redis_url: str):
        self.redis = redis.from_url(redis_url)
        self.default_ttl = 7 * 24 * 60 * 60  # 默认7天TTL

    def get_session_key(self, session_id: str) -> str:
        """获取会话的Redis键

        Args:
            session_id: 会话ID

        Returns:
            Redis键
        """
        return f"deepsearch:session:{session_id}"

    def get_or_create_session(self, session_id: Optional[str] = None) -> str:
        """获取或创建会话

        Args:
            session_id: 会话ID

        Returns:
            会话ID
        """
        if not session_id:
            import uuid
            session_id = str(uuid.uuid4())

        # 检查会话是否存在
        key = self.get_session_key(session_id)
        if not self.redis.exists(key):
            # 创建新会话
            self.redis.setex(
                key,
                self.default_ttl,
                json.dumps({
                    "messages": [],
                    "report_ids": [],
                    "report_summaries": []
                }, ensure_ascii=False)
            )
        else:
            # 更新TTL
            self.redis.expire(key, self.default_ttl)

        return session_id

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """获取会话数据

        Args:
            session_id: 会话ID

        Returns:
            会话数据
        """
        key = self.get_session_key(session_id)
        data = self.redis.get(key)
        if not data:
            return {
                "messages": [],
                "report_ids": [],
                "report_summaries": []
            }
        return json.loads(data)

    def update_session(self, session_id: str, updates: Dict[str, Any]) -> bool:
        """更新会话数据

        Args:
            session_id: 会话ID
            updates: 更新数据

        Returns:
            是否更新成功
        """
        try:
            key = self.get_session_key(session_id)
            current_data = self.get_session(session_id)
            current_data.update(updates)
            self.redis.setex(
                key,
                self.default_ttl,
                json.dumps(current_data, ensure_ascii=False)
            )
            return True
        except Exception as e:
            print(f"Error updating session: {e}")
            return False

    def add_message(self, session_id: str, role: str, content: str, max_messages: int = 10) -> bool:
        """添加消息到会话

        Args:
            session_id: 会话ID
            role: 角色（user/assistant/system）
            content: 消息内容
            max_messages: 保留最近对话的数量

        Returns:
            是否添加成功
        """
        try:
            session = self.get_session(session_id)

            session["messages"].append({
                "role": role,
                "content": content
            })

            # 只保留最近N条消息
            session["messages"] = session["messages"][-max_messages:]

            return self.update_session(session_id, session)
        except Exception as e:
            print(f"Error adding message: {e}")
            return False

    def get_messages(self, session_id: str) -> List[Dict[str, str]]:
        """获取会话的消息

        Args:
            session_id: 会话ID

        Returns:
            消息列表
        """
        session = self.get_session(session_id)
        if session:
            return session.get("messages", [])
        return []

    def add_report(self, session_id: str, report_id: str, report_summary: str) -> bool:
        """添加报告到会话

        Args:
            session_id: 会话ID
            report_id: 报告ID
            report_summary: 报告摘要

        Returns:
            是否添加成功
        """
        try:
            session = self.get_session(session_id)

            session["report_ids"].append(report_id)
            session["report_summaries"].append(report_summary)

            # 只保留最近5个报告
            session["report_ids"] = session["report_ids"][-5:]
            session["report_summaries"] = session["report_summaries"][-5:]

            return self.update_session(session_id, session)
        except Exception as e:
            print(f"Error adding report: {e}")
            return False

    def list_sessions(self) -> List[str]:
        """列出所有会话

        Returns:
            会话ID列表
        """
        try:
            keys = self.redis.keys("deepsearch:session:*")
            return [key.replace("deepsearch:session:", "") for key in keys]
        except Exception as e:
            print(f"Error listing sessions: {e}")
            return []

    def delete_session(self, session_id: str) -> bool:
        """删除会话

        Args:
            session_id: 会话ID

        Returns:
            是否删除成功
        """
        try:
            key = self.get_session_key(session_id)
            self.redis.delete(key)
            return True
        except Exception as e:
            print(f"Error deleting session: {e}")
            return False

    def clear_all_sessions(self) -> bool:
        """清空所有会话

        Returns:
            是否清空成功
        """
        try:
            keys = self.redis.keys("deepsearch:session:*")
            if keys:
                self.redis.delete(*keys)
            return True
        except Exception as e:
            print(f"Error clearing all sessions: {e}")
            return False

    # ==================== 精准缓存 ====================
    def _hash_query(self, query: str) -> str:
        return hashlib.md5(query.encode("utf-8")).hexdigest()

    def _build_query_key(self, query: str) -> str:
        return f"deepsearch:query_cache:{self._hash_query(query)}"

    def get_query_cache(self, query: str) -> Optional[dict]:
        """查询缓存"""
        key = self._build_query_key(query)
        data = self.redis.get(key)
        if not data:
            return None
        return json.loads(data)

    def set_query_cache(
            self,
            query: str,
            report_id: str,
            file_path: str,
    ):
        """写入缓存"""
        if not file_path:   # 只有当文件路径存在的时候写入缓存
            return False

        key = self._build_query_key(query)
        value = {
            "query": query,
            "report_id": report_id,
            "file_path": file_path,
            "created_at": int(time.time())
        }

        self.redis.set(
            key,
            json.dumps(value, ensure_ascii=False),
            ex=self.default_ttl
        )
        return True

    def __repr__(self) -> str:
        return f"RedisMemory(url={self.redis})"


def load_report(file_path: str) -> Optional[str]:
    """
    加载 Markdown 或 HTML 报告为字符串
    """

    if not file_path:
        return None

    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Report file not found: {file_path}")

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()

    except UnicodeDecodeError:
        # 兜底（极少情况）
        with open(file_path, "r", encoding="latin-1") as f:
            return f.read()

    except Exception as e:
        raise RuntimeError(f"Failed to load report: {str(e)}")