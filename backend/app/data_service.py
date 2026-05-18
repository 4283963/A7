import logging
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete
from sqlalchemy.orm import joinedload
from datetime import datetime
from .models import Contract, Clause, Risk
from .schemas import (
    AnalysisResult,
    ClauseUpdateRequest,
    RiskUpdateRequest,
    ClauseElement,
    RiskItem,
)
from .vector_store import vector_store

logger = logging.getLogger(__name__)


class DataService:
    def __init__(self):
        pass

    async def save_analysis_result(
        self,
        db: AsyncSession,
        result: AnalysisResult
    ) -> Contract:
        try:
            stmt = select(Contract).where(Contract.task_id == result.task_id)
            result_existing = await db.execute(stmt)
            existing_contract = result_existing.scalar_one_or_none()

            risk_stats = {
                "total": len(result.risks),
                "critical": sum(1 for r in result.risks if r.risk_level == "critical"),
                "high": sum(1 for r in result.risks if r.risk_level == "high"),
                "medium": sum(1 for r in result.risks if r.risk_level == "medium"),
                "low": sum(1 for r in result.risks if r.risk_level == "low"),
            }

            if existing_contract:
                existing_contract.full_text = result.full_text
                existing_contract.status = result.status.value
                existing_contract.risk_stats = risk_stats

                await db.execute(delete(Clause).where(Clause.contract_id == existing_contract.id))
                await db.execute(delete(Risk).where(Risk.contract_id == existing_contract.id))
                await db.flush()
                contract = existing_contract
            else:
                contract = Contract(
                    task_id=result.task_id,
                    file_name=result.file_name,
                    full_text=result.full_text,
                    status=result.status.value,
                    risk_stats=risk_stats
                )
                db.add(contract)
                await db.flush()

            clause_id_map = {}
            for clause_elem in result.clauses:
                clause = Clause(
                    id=clause_elem.id,
                    contract_id=contract.id,
                    clause_type=clause_elem.type,
                    original_text=clause_elem.text,
                    start_index=clause_elem.start_index,
                    end_index=clause_elem.end_index,
                    segment_id=clause_elem.segment_id,
                    confidence=clause_elem.confidence,
                    metadata=clause_elem.metadata
                )
                db.add(clause)
                clause_id_map[clause_elem.id] = clause

            await db.flush()

            for clause_elem in result.clauses:
                clause = clause_id_map.get(clause_elem.id)
                if clause:
                    vector_id = await vector_store.add_clause(
                        clause_id=clause.id,
                        text=clause.original_text,
                        metadata={
                            "contract_id": contract.id,
                            "clause_type": clause.clause_type,
                            "is_edited": 0,
                            "clause_id": clause.id
                        }
                    )
                    clause.vector_id = vector_id

            for risk_item in result.risks:
                clause = clause_id_map.get(risk_item.clause_id)
                risk = Risk(
                    id=risk_item.id,
                    contract_id=contract.id,
                    clause_id=clause.id if clause else risk_item.clause_id,
                    risk_type=risk_item.risk_type,
                    risk_level=risk_item.risk_level.value,
                    description=risk_item.description,
                    suggestion=risk_item.suggestion,
                    clause_text=risk_item.clause_text,
                    matched_knowledge=risk_item.matched_knowledge,
                    similarity_score=risk_item.similarity_score,
                    start_index=risk_item.start_index,
                    end_index=risk_item.end_index
                )
                db.add(risk)

            await db.commit()
            await db.refresh(contract)
            logger.info(f"Saved analysis result for task {result.task_id}")
            return contract

        except Exception as e:
            await db.rollback()
            logger.error(f"Error saving analysis result: {e}", exc_info=True)
            raise

    async def get_contract_by_task_id(
        self,
        db: AsyncSession,
        task_id: str
    ) -> Optional[Contract]:
        try:
            stmt = select(Contract).where(Contract.task_id == task_id).options(
                joinedload(Contract.clauses),
                joinedload(Contract.risks)
            )
            result = await db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Error getting contract {task_id}: {e}", exc_info=True)
            raise

    async def get_clause_by_id(
        self,
        db: AsyncSession,
        clause_id: str
    ) -> Optional[Clause]:
        try:
            stmt = select(Clause).where(Clause.id == clause_id)
            result = await db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Error getting clause {clause_id}: {e}", exc_info=True)
            raise

    async def update_clause(
        self,
        db: AsyncSession,
        request: ClauseUpdateRequest
    ) -> Optional[Clause]:
        try:
            clause = await self.get_clause_by_id(db, request.clause_id)
            if not clause:
                logger.warning(f"Clause {request.clause_id} not found")
                return None

            old_vector_id = clause.vector_id
            old_text = clause.corrected_text or clause.original_text
            new_text = request.corrected_text

            if request.clause_type:
                clause.clause_type = request.clause_type

            clause.corrected_text = new_text
            clause.is_edited = 1
            clause.edited_by = request.edited_by

            new_vector_id = await vector_store.update_clause(
                clause_id=clause.id,
                new_text=new_text,
                metadata={
                    "contract_id": clause.contract_id,
                    "clause_type": clause.clause_type,
                    "is_edited": 1,
                    "edited_by": request.edited_by,
                    "clause_id": clause.id
                },
                old_vector_id=old_vector_id
            )
            clause.vector_id = new_vector_id

            await db.execute(
                update(Risk)
                .where(Risk.clause_id == clause.id)
                .values(clause_text=new_text)
            )

            await db.commit()
            await db.refresh(clause)
            logger.info(
                f"Updated clause {clause.id}: "
                f"vector updated from {old_vector_id} to {new_vector_id}"
            )
            return clause

        except Exception as e:
            await db.rollback()
            logger.error(f"Error updating clause {request.clause_id}: {e}", exc_info=True)
            raise

    async def update_risk(
        self,
        db: AsyncSession,
        request: RiskUpdateRequest
    ) -> Optional[Risk]:
        try:
            stmt = select(Risk).where(Risk.id == request.risk_id)
            result = await db.execute(stmt)
            risk = result.scalar_one_or_none()

            if not risk:
                logger.warning(f"Risk {request.risk_id} not found")
                return None

            risk.is_resolved = request.is_resolved
            risk.resolution_note = request.resolution_note
            risk.resolved_by = request.resolved_by
            if request.is_resolved:
                risk.resolved_at = datetime.utcnow()

            await db.commit()
            await db.refresh(risk)
            logger.info(f"Updated risk {request.risk_id}, resolved: {request.is_resolved}")
            return risk

        except Exception as e:
            await db.rollback()
            logger.error(f"Error updating risk {request.risk_id}: {e}", exc_info=True)
            raise

    async def delete_clause(
        self,
        db: AsyncSession,
        clause_id: str
    ) -> bool:
        try:
            clause = await self.get_clause_by_id(db, clause_id)
            if not clause:
                return False

            if clause.vector_id:
                await vector_store.delete_clause(clause.vector_id)

            await db.execute(delete(Clause).where(Clause.id == clause_id))
            await db.commit()
            logger.info(f"Deleted clause {clause_id}")
            return True

        except Exception as e:
            await db.rollback()
            logger.error(f"Error deleting clause {clause_id}: {e}", exc_info=True)
            raise


data_service = DataService()
