import redis
import json
from datetime import datetime
from typing import Optional, Dict, Any
from .config import settings
from .schemas import TaskStatus, AnalysisResult


class RedisClient:
    _instance: Optional["RedisClient"] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init()
        return cls._instance

    def _init(self):
        self.client = redis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            decode_responses=True
        )
        self.status_prefix = "task:status:"
        self.result_prefix = "task:result:"
        self.progress_prefix = "task:progress:"

    def _key(self, prefix: str, task_id: str) -> str:
        return f"{prefix}{task_id}"

    def set_status(self, task_id: str, status: TaskStatus, message: str = ""):
        data = {
            "task_id": task_id,
            "status": status.value,
            "message": message,
            "updated_at": datetime.utcnow().isoformat()
        }
        self.client.set(self._key(self.status_prefix, task_id), json.dumps(data))
        self.client.expire(self._key(self.status_prefix, task_id), 3600 * 24)

    def get_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        data = self.client.get(self._key(self.status_prefix, task_id))
        if data:
            return json.loads(data)
        return None

    def set_progress(self, task_id: str, progress: int, message: str = ""):
        data = {
            "progress": progress,
            "message": message,
            "updated_at": datetime.utcnow().isoformat()
        }
        self.client.set(self._key(self.progress_prefix, task_id), json.dumps(data))

    def get_progress(self, task_id: str) -> Optional[Dict[str, Any]]:
        data = self.client.get(self._key(self.progress_prefix, task_id))
        if data:
            return json.loads(data)
        return None

    def set_result(self, task_id: str, result: AnalysisResult):
        self.client.set(
            self._key(self.result_prefix, task_id),
            result.model_dump_json()
        )
        self.client.expire(self._key(self.result_prefix, task_id), 3600 * 24)

    def get_result(self, task_id: str) -> Optional[AnalysisResult]:
        data = self.client.get(self._key(self.result_prefix, task_id))
        if data:
            return AnalysisResult.model_validate_json(data)
        return None

    def get_full_status(self, task_id: str) -> Dict[str, Any]:
        status_data = self.get_status(task_id) or {}
        progress_data = self.get_progress(task_id) or {}
        return {
            "task_id": task_id,
            "status": status_data.get("status", TaskStatus.PENDING.value),
            "progress": progress_data.get("progress", 0),
            "message": progress_data.get("message", status_data.get("message", "")),
            "created_at": status_data.get("updated_at", datetime.utcnow().isoformat())
        }


redis_client = RedisClient()
