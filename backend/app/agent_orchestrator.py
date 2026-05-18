import asyncio
import uuid
import os
import logging
from datetime import datetime
from typing import Optional
from .config import settings
from .schemas import TaskStatus, AnalysisResult, RiskItem
from .redis_client import redis_client
from .text_extractor import TextExtractor
from .llm_analyzer import llm_analyzer
from .knowledge_base import knowledge_base
from .retry_utils import async_safe_execute
from .circuit_breaker import CircuitBreakerOpenError

logger = logging.getLogger(__name__)


class AgentOrchestrator:
    def __init__(self):
        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
        os.makedirs(settings.VECTOR_DB_PATH, exist_ok=True)

    async def _extract_text_safe(
        self, task_id: str, file_path: str, file_name: str, result: AnalysisResult
    ) -> bool:
        try:
            redis_client.set_status(task_id, TaskStatus.EXTRACTING, "正在提取文本...")
            redis_client.set_progress(task_id, 10, "正在提取文本内容")
            await asyncio.sleep(0.5)

            full_text, segments = TextExtractor.extract(file_path)
            result.full_text = full_text
            result.segments = segments

            redis_client.set_status(task_id, TaskStatus.EXTRACTED, "文本提取完成")
            redis_client.set_progress(task_id, 30, "文本提取完成")
            return True

        except Exception as e:
            error_msg = f"文本提取失败: {str(e)}"
            logger.error(f"Task {task_id}: {error_msg}", exc_info=True)
            redis_client.set_status(task_id, TaskStatus.FAILED, error_msg)
            redis_client.set_progress(task_id, 0, error_msg)
            result.error = error_msg
            return False

    async def _extract_clauses_safe(
        self, task_id: str, result: AnalysisResult
    ) -> bool:
        try:
            redis_client.set_status(task_id, TaskStatus.ANALYZING, "正在分析条款...")
            redis_client.set_progress(task_id, 40, "正在提取合同条款要素")

            clauses = await llm_analyzer.extract_clauses(result.segments)
            result.clauses = clauses

            redis_client.set_status(task_id, TaskStatus.ANALYZED, "条款分析完成")
            redis_client.set_progress(task_id, 60, "条款要素提取完成")
            return True

        except CircuitBreakerOpenError as e:
            error_msg = f"条款提取服务暂时不可用，请稍后重试 ({e.retry_after:.0f}s)"
            logger.warning(f"Task {task_id}: {error_msg}")
            redis_client.set_status(task_id, TaskStatus.FAILED, error_msg)
            redis_client.set_progress(task_id, 0, error_msg)
            result.error = error_msg
            return False

        except Exception as e:
            error_msg = f"条款提取失败: {str(e)}"
            logger.error(f"Task {task_id}: {error_msg}", exc_info=True)
            redis_client.set_status(task_id, TaskStatus.FAILED, error_msg)
            redis_client.set_progress(task_id, 0, error_msg)
            result.error = error_msg
            return False

    async def _analyze_risks_safe(
        self, task_id: str, result: AnalysisResult
    ) -> bool:
        try:
            redis_client.set_status(task_id, TaskStatus.COMPARING, "正在对比合规知识库...")
            redis_client.set_progress(task_id, 75, "正在识别合规风险")

            risks_data = await llm_analyzer.analyze_risks(result.clauses)
            result.risks = [RiskItem(**r) for r in risks_data]

            for risk in result.risks:
                matched = await async_safe_execute(
                    knowledge_base.search,
                    risk.clause_text,
                    top_k=1,
                    default_value=[],
                    log_errors=False
                )
                if matched:
                    risk.matched_knowledge = matched[0].get("rule_text", "")
                    risk.similarity_score = matched[0].get("similarity_score", 0.8)

            return True

        except CircuitBreakerOpenError as e:
            error_msg = f"风险分析服务暂时不可用，请稍后重试 ({e.retry_after:.0f}s)"
            logger.warning(f"Task {task_id}: {error_msg}")
            redis_client.set_status(task_id, TaskStatus.FAILED, error_msg)
            redis_client.set_progress(task_id, 0, error_msg)
            result.error = error_msg
            return False

        except Exception as e:
            error_msg = f"风险分析失败: {str(e)}"
            logger.error(f"Task {task_id}: {error_msg}", exc_info=True)
            redis_client.set_status(task_id, TaskStatus.FAILED, error_msg)
            redis_client.set_progress(task_id, 0, error_msg)
            result.error = error_msg
            return False

    async def process_file(self, task_id: str, file_path: str, file_name: str):
        logger.info(f"Starting processing for task {task_id}, file: {file_name}")

        result = AnalysisResult(
            task_id=task_id,
            file_name=file_name,
            status=TaskStatus.PENDING,
        )

        try:
            success = await self._extract_text_safe(task_id, file_path, file_name, result)
            if not success:
                result.status = TaskStatus.FAILED
                return

            success = await self._extract_clauses_safe(task_id, result)
            if not success:
                result.status = TaskStatus.FAILED
                return

            success = await self._analyze_risks_safe(task_id, result)
            if not success:
                result.status = TaskStatus.FAILED
                return

            result.status = TaskStatus.FINISHED
            result.completed_at = datetime.utcnow()

            try:
                from .database import AsyncSessionLocal
                from .data_service import data_service
                async with AsyncSessionLocal() as db:
                    await data_service.save_analysis_result(db, result)
                logger.info(f"Task {task_id} result persisted to database")
            except Exception as e:
                logger.warning(f"Failed to persist task {task_id} result: {e}")

            redis_client.set_status(task_id, TaskStatus.FINISHED, "分析完成")
            redis_client.set_progress(task_id, 100, "分析完成")
            logger.info(f"Task {task_id} completed successfully")

        except Exception as e:
            error_msg = f"分析失败: {str(e)}"
            logger.error(f"Task {task_id}: {error_msg}", exc_info=True)
            result.status = TaskStatus.FAILED
            result.error = error_msg
            redis_client.set_status(task_id, TaskStatus.FAILED, error_msg)
            redis_client.set_progress(task_id, 0, error_msg)

        finally:
            try:
                result.created_at = result.created_at or datetime.utcnow()
                if not result.completed_at and result.status == TaskStatus.FAILED:
                    result.completed_at = datetime.utcnow()
                redis_client.set_result(task_id, result)
            except Exception as e:
                logger.error(f"Failed to save result for task {task_id}: {e}", exc_info=True)

            if os.path.exists(file_path):
                try:
                    os.remove(file_path)
                    logger.debug(f"Removed temporary file: {file_path}")
                except Exception as e:
                    logger.warning(f"Failed to remove file {file_path}: {e}")

    def create_task(self, file_name: str) -> str:
        task_id = str(uuid.uuid4())
        redis_client.set_status(task_id, TaskStatus.PENDING, "任务已创建，等待处理")
        redis_client.set_progress(task_id, 0, "任务已创建，等待处理")
        logger.info(f"Created task {task_id} for file {file_name}")
        return task_id


agent_orchestrator = AgentOrchestrator()
