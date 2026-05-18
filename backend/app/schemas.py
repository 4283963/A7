from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from enum import Enum
from datetime import datetime


class TaskStatus(str, Enum):
    PENDING = "pending"
    EXTRACTING = "extracting"
    EXTRACTED = "extracted"
    ANALYZING = "analyzing"
    ANALYZED = "analyzed"
    COMPARING = "comparing"
    FINISHED = "finished"
    FAILED = "failed"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TextSegment(BaseModel):
    id: str
    text: str
    start_index: int
    end_index: int
    page: Optional[int] = None


class ClauseElement(BaseModel):
    id: str
    type: str
    text: str
    segment_id: str
    start_index: int
    end_index: int
    confidence: float = 1.0
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RiskItem(BaseModel):
    id: str
    clause_id: str
    clause_text: str
    risk_type: str
    risk_level: RiskLevel
    description: str
    suggestion: str
    matched_knowledge: Optional[str] = None
    similarity_score: Optional[float] = None
    start_index: Optional[int] = None
    end_index: Optional[int] = None


class AnalysisResult(BaseModel):
    task_id: str
    file_name: str
    status: TaskStatus
    segments: List[TextSegment] = Field(default_factory=list)
    clauses: List[ClauseElement] = Field(default_factory=list)
    risks: List[RiskItem] = Field(default_factory=list)
    full_text: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    error: Optional[str] = None


class TaskStatusResponse(BaseModel):
    task_id: str
    status: TaskStatus
    progress: int
    message: str
    created_at: datetime
    completed_at: Optional[datetime] = None


class ClauseUpdateRequest(BaseModel):
    clause_id: str
    corrected_text: str
    clause_type: Optional[str] = None
    edited_by: Optional[str] = "legal_editor"


class ClauseResponse(BaseModel):
    id: str
    contract_id: str
    clause_type: str
    original_text: str
    corrected_text: Optional[str] = None
    is_edited: int = 0
    edited_by: Optional[str] = None
    start_index: Optional[int] = None
    end_index: Optional[int] = None
    segment_id: Optional[str] = None
    confidence: float = 1.0
    vector_id: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class RiskUpdateRequest(BaseModel):
    risk_id: str
    is_resolved: int
    resolution_note: Optional[str] = None
    resolved_by: Optional[str] = "legal_editor"


class RiskResponse(BaseModel):
    id: str
    contract_id: str
    clause_id: str
    risk_type: str
    risk_level: str
    description: str
    suggestion: str
    clause_text: Optional[str] = None
    matched_knowledge: Optional[str] = None
    similarity_score: Optional[float] = None
    is_resolved: int = 0
    resolved_by: Optional[str] = None
    resolution_note: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ContractDetailResponse(BaseModel):
    id: str
    task_id: str
    file_name: str
    full_text: str
    status: str
    clauses: List[ClauseResponse] = Field(default_factory=list)
    risks: List[RiskResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
