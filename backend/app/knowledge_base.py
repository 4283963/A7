from typing import List, Dict, Any, Optional
import json
import os
from .config import settings

COMPLIANCE_RULES = [
    {
        "id": "rule_001",
        "category": "保密条款",
        "rule_text": "保密期限不得超过合同终止后5年",
        "risk_type": "保密期限风险",
        "risk_level": "medium",
        "description": "保密期限过长可能导致商业秘密保护义务过重",
        "suggestion": "建议将保密期限调整为合同终止后2-3年"
    },
    {
        "id": "rule_002",
        "category": "违约金条款",
        "rule_text": "违约金不得超过合同总金额的30%",
        "risk_type": "违约金过高风险",
        "risk_level": "high",
        "description": "违约金过高可能被法院认定为过高违约金条款而予以调整",
        "suggestion": "建议将违约金比例调整为合同总金额的20%-30%之间"
    },
    {
        "id": "rule_003",
        "category": "免责条款",
        "rule_text": "不得约定一方不承担间接损失赔偿责任",
        "risk_type": "免责条款风险",
        "description": "过度免责条款可能被认定为无效的格式条款",
        "suggestion": "建议明确约定间接损失的范围和限额",
        "risk_level": "high"
    },
    {
        "id": "rule_004",
        "category": "管辖条款",
        "rule_text": "应当约定由原告住所地法院管辖",
        "risk_type": "管辖条款风险",
        "risk_level": "medium",
        "description": "约定对方所在地法院管辖可能增加诉讼成本和风险",
        "suggestion": "建议争取约定由我方所在地法院管辖"
    },
    {
        "id": "rule_005",
        "rule_text": "知识产权归属应当明确约定",
        "category": "知识产权条款",
        "risk_type": "知识产权风险",
        "risk_level": "high",
        "description": "知识产权归属不明确可能导致后续知识产权纠纷",
        "suggestion": "建议明确约定各项知识产权的归属"
    },
    {
        "id": "rule_006",
        "category": "不可抗力条款",
        "rule_text": "不可抗力应当包括不可抗力的范围和免责条件",
        "risk_type": "不可抗力风险",
        "risk_level": "medium",
        "description": "不可抗力条款不明确可能导致违约责任争议",
        "suggestion": "建议明确约定不可抗力的具体情形和责任承担方式"
    },
    {
        "rule_007",
        "category": "合同解除条款",
        "rule_text": "合同解除应当明确约定解除条件和程序",
        "risk_type": "合同解除风险",
        "risk_level": "medium",
        "risk_level": "high",
        "description": "解除条件不明确可能导致合同解除争议",
        "suggestion": "建议明确约定合同解除的具体条件和通知方式"
    },
    {
        "id": "rule_008",
        "category": "付款条款",
        "rule_text": "付款时间应当明确具体，不得使用\"合理期限\"等模糊表述",
        "risk_type": "付款条款风险",
        "risk_level": "medium",
        "description": "付款时间不明确可能导致应收账款回收风险",
        "suggestion": "建议明确约定具体的付款日期或付款期限"
    }
]


class KnowledgeBase:
    def __init__(self):
        self.rules = COMPLIANCE_RULES

    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        keywords = {
            "保密": [r for r in self.rules if "保密" in r["category"] or "保密" in r["rule_text"]],
            "违约金": [r for r in self.rules if "违约金" in r["category"] or "违约金" in r["rule_text"]],
            "免责": [r for r in self.rules if "免责" in r["category"] or "免责" in r["rule_text"]],
            "管辖": [r for r in self.rules if "管辖" in r["category"] or "管辖" in r["rule_text"]],
            "知识产权": [r for r in self.rules if "知识产权" in r["category"] or "知识产权" in r["rule_text"]],
            "不可抗力": [r for r in self.rules if "不可抗力" in r["category"] or "不可抗力" in r["rule_text"]],
            "解除": [r for r in self.rules if "解除" in r["category"] or "解除" in r["rule_text"]],
            "付款": [r for r in self.rules if "付款" in r["category"] or "付款" in r["rule_text"]],
        }

        matched = set()
        for kw, rules in keywords.items():
            if kw in query:
                matched.update(r["id"] for r in rules)

        if not matched:
            return self.rules[:top_k]

        result = [r for r in self.rules if r["id"] in matched][:top_k]

        for r in result:
            r["similarity_score"] = 0.85

        return result

    def get_all_rules(self) -> List[Dict[str, Any]]:
        return self.rules


knowledge_base = KnowledgeBase()
