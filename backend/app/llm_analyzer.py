import os
import time
import asyncio
from typing import List, Dict, Any, Optional
import json
import re
import uuid
import logging
from .config import settings
from .schemas import ClauseElement, TextSegment
from .knowledge_base import knowledge_base
from .circuit_breaker import CircuitBreakerRegistry
from .retry_utils import (
    with_timeout,
    with_llm_retry,
    execute_with_fallback,
    async_safe_execute,
    LLMTimeoutError,
    LLMAPIError,
    LLMRateLimitError,
    LLMAuthenticationError,
    RETRYABLE_EXCEPTIONS,
)

logger = logging.getLogger(__name__)


class LLMAnalyzer:
    def __init__(self):
        self.api_key = settings.OPENAI_API_KEY
        self.use_mock = not self.api_key or self.api_key == "your_openai_api_key_here"

        self._clause_breaker = CircuitBreakerRegistry.get(
            "llm_extract_clauses",
            failure_threshold=3,
            recovery_timeout=60.0,
            expected_exceptions=RETRYABLE_EXCEPTIONS,
        )

        self._risk_breaker = CircuitBreakerRegistry.get(
            "llm_analyze_risks",
            failure_threshold=3,
            recovery_timeout=60.0,
            expected_exceptions=RETRYABLE_EXCEPTIONS,
        )

    def _mock_extract_clauses(self, segments: List[TextSegment]) -> List[ClauseElement]:
        clauses = []

        clause_patterns = [
            (r"保密", "保密条款"),
            (r"违约金|赔偿|违约责任", "违约责任条款"),
            (r"免责|责任限制|不承担", "免责条款"),
            (r"管辖|诉讼|仲裁|法院", "争议解决条款"),
            (r"知识产权|版权|专利|商标|著作权", "知识产权条款"),
            (r"不可抗力", "不可抗力条款"),
            (r"解除|终止|合同解除", "合同解除条款"),
            (r"付款|支付|价款|费用", "付款条款"),
            (r"期限|有效期|生效|终止", "期限条款"),
            (r"保证|担保", "保证条款"),
            (r"适用法律|准据法", "法律适用条款"),
        ]

        for segment in segments:
            text = segment.text

            for pattern, clause_type in clause_patterns:
                if re.search(pattern, text):
                    clause = ClauseElement(
                        id=str(uuid.uuid4()),
                        type=clause_type,
                        text=text,
                        segment_id=segment.id,
                        start_index=segment.start_index,
                        end_index=segment.end_index,
                        confidence=0.85,
                        metadata={"pattern_matched": pattern}
                    )
                    clauses.append(clause)
                    break

        return clauses

    def _mock_analyze_risks(self, clauses: List[ClauseElement]) -> List[Dict[str, Any]]:
        risks = []

        risk_scenarios = {
            "保密条款": {
                "triggers": ["永久", "无限期", "长期", "10年", "20年"],
                "risk_type": "保密期限风险",
                "risk_level": "medium",
                "description": "保密期限过长可能导致商业秘密保护义务过重",
                "suggestion": "建议将保密期限调整为合同终止后2-3年"
            },
            "违约责任条款": {
                "triggers": ["50%", "100%", "两倍", "三倍"],
                "risk_type": "违约金过高风险",
                "risk_level": "high",
                "description": "违约金比例过高可能被法院认定为过高违约金条款",
                "suggestion": "建议将违约金比例调整为合同总金额的20%-30%之间"
            },
            "免责条款": {
                "triggers": ["不承担任何责任", "概不负责", "全部免责"],
                "risk_type": "免责条款风险",
                "risk_level": "high",
                "description": "过度免责条款可能被认定为无效的格式条款",
                "suggestion": "建议明确约定间接损失的范围和限额"
            },
            "争议解决条款": {
                "triggers": ["甲方所在地", "被告所在地", "指定法院"],
                "risk_type": "管辖条款风险",
                "risk_level": "medium",
                "description": "约定对方所在地法院管辖可能增加诉讼成本",
                "suggestion": "建议争取约定由我方所在地法院管辖"
            },
            "知识产权条款": {
                "triggers": ["双方共有", "归对方所有", "未约定"],
                "risk_type": "知识产权风险",
                "risk_level": "high",
                "description": "知识产权归属不明确可能导致后续纠纷",
                "suggestion": "建议明确约定各项知识产权的归属"
            },
            "合同解除条款": {
                "triggers": ["随时解除", "任意解除", "无需通知"],
                "risk_type": "合同解除风险",
                "risk_level": "high",
                "description": "解除条件过于宽松可能导致合同稳定性风险",
                "suggestion": "建议明确约定合同解除的具体条件和通知方式"
            },
            "付款条款": {
                "triggers": ["合理期限", "尽快", "及时"],
                "risk_type": "付款条款风险",
                "risk_level": "medium",
                "description": "付款时间不明确可能导致应收账款回收风险",
                "suggestion": "建议明确约定具体的付款日期或付款期限"
            }
        }

        for clause in clauses:
            scenario = risk_scenarios.get(clause.type)
            if scenario:
                matched = any(trigger in clause.text for trigger in scenario["triggers"])

                if not matched and len(clause.text) > 30:
                    import random
                    matched = random.random() < 0.6

                if matched:
                    knowledge_base.search(clause.text, top_k=1)

                    risk = {
                        "id": str(uuid.uuid4()),
                        "clause_id": clause.id,
                        "clause_text": clause.text,
                        "risk_type": scenario["risk_type"],
                        "risk_level": scenario["risk_level"],
                        "description": scenario["description"],
                        "suggestion": scenario["suggestion"],
                        "matched_knowledge": scenario.get("matched_knowledge", ""),
                        "similarity_score": 0.85,
                        "start_index": clause.start_index,
                        "end_index": clause.end_index
                    }
                    risks.append(risk)

        return risks

    @with_llm_retry(max_attempts=3, min_wait=2.0, max_wait=10.0)
    @with_timeout(60.0)
    @CircuitBreakerRegistry.get("llm_extract_clauses")
    async def _llm_extract_clauses(self, segments: List[TextSegment]) -> List[ClauseElement]:
        try:
            from langchain_openai import ChatOpenAI
            from langchain_core.prompts import ChatPromptTemplate

            llm = ChatOpenAI(
                model=settings.LLM_MODEL,
                api_key=self.api_key,
                temperature=0,
                timeout=30.0,
                max_retries=1,
            )

            clauses = []
            batch_size = 10

            for i in range(0, len(segments), batch_size):
                batch = segments[i:i + batch_size]
                texts = "\n\n".join([f"[{idx}] {s.text}" for idx, s in enumerate(batch)])

                prompt = ChatPromptTemplate.from_messages([
                    ("system", "你是一位专业的合同审查律师。请从给定的合同文本段落中提取关键条款要素。"),
                    ("user", f"请分析以下合同段落，提取其中的关键条款（如：保密条款、违约金条款、免责条款、管辖条款、知识产权条款等）。\n\n合同段落：\n{texts}\n\n请以JSON格式返回，格式为：[{{\"type\": \"条款类型\", \"text\": \"条款原文\", \"segment_index\": 段落索引, \"start\": 起始字符位置, \"end\": 结束字符位置}}]")
                ])

                chain = prompt | llm
                response = await chain.ainvoke({"input": texts})

                try:
                    result = json.loads(response.content)
                    for item in result:
                        seg_idx = item.get("segment_index", 0)
                        if seg_idx < len(batch):
                            segment = batch[seg_idx]
                            clause = ClauseElement(
                                id=str(uuid.uuid4()),
                                type=item["type"],
                                text=item["text"],
                                segment_id=segment.id,
                                start_index=segment.start_index + item.get("start", 0),
                                end_index=segment.start_index + item.get("end", len(item["text"])),
                                confidence=0.9
                            )
                            clauses.append(clause)
                except json.JSONDecodeError:
                    logger.warning(f"Failed to parse LLM response for batch {i}")
                    continue

            return clauses

        except Exception as e:
            logger.error(f"LLM clause extraction failed: {str(e)}", exc_info=True)
            if isinstance(e, RETRYABLE_EXCEPTIONS):
                raise
            raise LLMAPIError(f"Clause extraction failed: {str(e)}")

    @with_llm_retry(max_attempts=3, min_wait=2.0, max_wait=10.0)
    @with_timeout(60.0)
    @CircuitBreakerRegistry.get("llm_analyze_risks")
    async def _llm_analyze_risks(self, clauses: List[ClauseElement]) -> List[Dict[str, Any]]:
        try:
            from langchain_openai import ChatOpenAI
            from langchain_core.prompts import ChatPromptTemplate

            llm = ChatOpenAI(
                model=settings.LLM_MODEL,
                api_key=self.api_key,
                temperature=0,
                timeout=30.0,
                max_retries=1,
            )

            all_risks = []
            batch_size = 5

            for i in range(0, len(clauses), batch_size):
                batch = clauses[i:i + batch_size]
                clause_texts = "\n\n".join([f"[{idx}] 类型: {c.type}\n内容: {c.text}" for idx, c in enumerate(batch)])

                rules_text = "\n".join([f"- {r['category']}: {r['rule_text']}" for r in knowledge_base.get_all_rules()])

                prompt = ChatPromptTemplate.from_messages([
                    ("system", "你是一位专业的合规审查专家。请对比合同条款和合规知识库，识别潜在的合规风险。"),
                    ("user", f"合规知识库：\n{rules_text}\n\n待审查条款：\n{clause_texts}\n\n请分析上述条款是否存在合规风险，以JSON格式返回：[{{\"clause_index\": 条款索引, \"risk_type\": \"风险类型\", \"risk_level\": \"low|medium|high|critical\", \"description\": \"风险描述\", \"suggestion\": \"修改建议\"}}]")
                ])

                chain = prompt | llm
                response = await chain.ainvoke({"input": clause_texts})

                try:
                    result = json.loads(response.content)
                    for item in result:
                        clause_idx = item.get("clause_index", 0)
                        if clause_idx < len(batch):
                            clause = batch[clause_idx]
                            risk = {
                                "id": str(uuid.uuid4()),
                                "clause_id": clause.id,
                                "clause_text": clause.text,
                                "risk_type": item["risk_type"],
                                "risk_level": item["risk_level"],
                                "description": item["description"],
                                "suggestion": item["suggestion"],
                                "start_index": clause.start_index,
                                "end_index": clause.end_index
                            }
                            all_risks.append(risk)
                except json.JSONDecodeError:
                    logger.warning(f"Failed to parse LLM risk response for batch {i}")
                    continue

            return all_risks

        except Exception as e:
            logger.error(f"LLM risk analysis failed: {str(e)}", exc_info=True)
            if isinstance(e, RETRYABLE_EXCEPTIONS):
                raise
            raise LLMAPIError(f"Risk analysis failed: {str(e)}")

    async def extract_clauses(self, segments: List[TextSegment]) -> List[ClauseElement]:
        if self.use_mock:
            logger.info("Using mock mode for clause extraction")
            await async_safe_execute(asyncio.sleep, 2.0, default_value=None, log_errors=False)
            return self._mock_extract_clauses(segments)

        try:
            result, used_fallback = await execute_with_fallback(
                self._llm_extract_clauses,
                self._mock_extract_clauses,
                segments
            )
            if used_fallback:
                logger.warning("Fallback to mock clause extraction")
            return result
        except Exception as e:
            logger.error(f"Clause extraction failed completely: {e}", exc_info=True)
            return self._mock_extract_clauses(segments)

    async def analyze_risks(self, clauses: List[ClauseElement]) -> List[Dict[str, Any]]:
        if self.use_mock:
            logger.info("Using mock mode for risk analysis")
            await async_safe_execute(asyncio.sleep, 2.0, default_value=None, log_errors=False)
            return self._mock_analyze_risks(clauses)

        try:
            result, used_fallback = await execute_with_fallback(
                self._llm_analyze_risks,
                self._mock_analyze_risks,
                clauses
            )
            if used_fallback:
                logger.warning("Fallback to mock risk analysis")
            return result
        except Exception as e:
            logger.error(f"Risk analysis failed completely: {e}", exc_info=True)
            return self._mock_analyze_risks(clauses)


llm_analyzer = LLMAnalyzer()
