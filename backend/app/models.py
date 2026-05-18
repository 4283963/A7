from sqlalchemy import Column, String, Text, Integer, DateTime, ForeignKey, Float, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base
import uuid


def generate_uuid():
    return str(uuid.uuid4())


class Contract(Base):
    __tablename__ = "contracts"

    id = Column(String, primary_key=True, default=generate_uuid)
    task_id = Column(String, unique=True, index=True, nullable=False)
    file_name = Column(String, nullable=False)
    full_text = Column(Text, nullable=False)
    status = Column(String, default="pending")
    risk_stats = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    clauses = relationship("Clause", back_populates="contract", cascade="all, delete-orphan")
    risks = relationship("Risk", back_populates="contract", cascade="all, delete-orphan")


class Clause(Base):
    __tablename__ = "clauses"

    id = Column(String, primary_key=True, default=generate_uuid)
    contract_id = Column(String, ForeignKey("contracts.id"), nullable=False)
    clause_type = Column(String, nullable=False)
    original_text = Column(Text, nullable=False)
    corrected_text = Column(Text)
    is_edited = Column(Integer, default=0)
    edited_by = Column(String)
    start_index = Column(Integer)
    end_index = Column(Integer)
    segment_id = Column(String)
    confidence = Column(Float, default=1.0)
    metadata = Column(JSON, default=dict)
    vector_id = Column(String)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    contract = relationship("Contract", back_populates="clauses")
    risks = relationship("Risk", back_populates="clause", cascade="all, delete-orphan")


class Risk(Base):
    __tablename__ = "risks"

    id = Column(String, primary_key=True, default=generate_uuid)
    contract_id = Column(String, ForeignKey("contracts.id"), nullable=False)
    clause_id = Column(String, ForeignKey("clauses.id"), nullable=False)
    risk_type = Column(String, nullable=False)
    risk_level = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    suggestion = Column(Text, nullable=False)
    clause_text = Column(Text)
    matched_knowledge = Column(Text)
    similarity_score = Column(Float)
    start_index = Column(Integer)
    end_index = Column(Integer)
    is_resolved = Column(Integer, default=0)
    resolved_by = Column(String)
    resolved_at = Column(DateTime(timezone=True))
    resolution_note = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    contract = relationship("Contract", back_populates="risks")
    clause = relationship("Clause", back_populates="risks")
