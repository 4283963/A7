from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
import os
import shutil
import logging
from datetime import datetime
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from .config import settings
from .schemas import (
    TaskStatus,
    AnalysisResult,
    TaskStatusResponse,
    ClauseUpdateRequest,
    RiskUpdateRequest,
    ClauseResponse,
    RiskResponse,
    ContractDetailResponse,
)
from .redis_client import redis_client
from .agent_orchestrator import agent_orchestrator
from .knowledge_base import knowledge_base
from .circuit_breaker import CircuitBreakerRegistry, CircuitBreakerOpenError
from .retry_utils import RETRYABLE_EXCEPTIONS
from .database import init_db, get_db
from .data_service import data_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="AI 合同合规审查平台 API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(settings.UPLOAD_DIR, exist_ok=True)


@app.on_event("startup")
async def startup_event():
    logger.info("Initializing database...")
    await init_db()
    logger.info("Database initialized successfully")


@app.exception_handler(CircuitBreakerOpenError)
async def circuit_breaker_open_handler(request: Request, exc: CircuitBreakerOpenError):
    logger.warning(f"Circuit breaker open: {exc}")
    return JSONResponse(
        status_code=200,
        content={
            "success": False,
            "code": "CIRCUIT_BREAKER_OPEN",
            "message": str(exc),
            "data": None,
            "retry_after": exc.retry_after,
            "timestamp": datetime.utcnow().isoformat()
        }
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    logger.warning(f"HTTP exception: {exc.status_code} - {exc.detail}")
    return JSONResponse(
        status_code=200,
        content={
            "success": False,
            "code": f"HTTP_{exc.status_code}",
            "message": str(exc.detail),
            "data": None,
            "timestamp": datetime.utcnow().isoformat()
        }
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.warning(f"Validation error: {exc}")
    return JSONResponse(
        status_code=200,
        content={
            "success": False,
            "code": "VALIDATION_ERROR",
            "message": "请求参数验证失败",
            "data": {"errors": exc.errors()},
            "timestamp": datetime.utcnow().isoformat()
        }
    )


@app.exception_handler(RETRYABLE_EXCEPTIONS)
async def retryable_exception_handler(request: Request, exc: Exception):
    logger.error(f"Retryable exception: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=200,
        content={
            "success": False,
            "code": "SERVICE_TEMPORARILY_UNAVAILABLE",
            "message": "服务暂时不可用，请稍后重试",
            "data": None,
            "retry_after": 30,
            "timestamp": datetime.utcnow().isoformat()
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=200,
        content={
            "success": False,
            "code": "INTERNAL_SERVER_ERROR",
            "message": "服务器内部错误，请稍后重试",
            "data": None,
            "timestamp": datetime.utcnow().isoformat()
        }
    )


@app.get("/")
async def root():
    return {
        "success": True,
        "code": "OK",
        "message": "AI 合同合规审查平台 API",
        "data": {
            "name": "AI 合同合规审查平台 API",
            "version": "1.0.0",
            "status": "running",
            "mock_mode": not settings.OPENAI_API_KEY or settings.OPENAI_API_KEY == "your_openai_api_key_here"
        },
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/api/health")
async def health_check():
    try:
        redis_client.client.ping()
        redis_status = "connected"
    except Exception:
        redis_status = "disconnected"

    return {
        "success": True,
        "code": "OK",
        "message": "Service healthy",
        "data": {
            "status": "healthy",
            "redis": redis_status,
            "circuit_breakers": CircuitBreakerRegistry.get_status()
        },
        "timestamp": datetime.utcnow().isoformat()
    }


@app.post("/api/upload")
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
):
    if not file.filename:
        return JSONResponse(
            status_code=200,
            content={
                "success": False,
                "code": "NO_FILENAME",
                "message": "未提供文件名",
                "data": None,
                "timestamp": datetime.utcnow().isoformat()
            }
        )

    allowed_extensions = {'.pdf', '.docx', '.doc', '.txt'}
    _, ext = os.path.splitext(file.filename.lower())
    if ext not in allowed_extensions:
        return JSONResponse(
            status_code=200,
            content={
                "success": False,
                "code": "UNSUPPORTED_FORMAT",
                "message": f"不支持的文件格式，支持的格式: {', '.join(allowed_extensions)}",
                "data": None,
                "timestamp": datetime.utcnow().isoformat()
            }
        )

    try:
        task_id = agent_orchestrator.create_task(file.filename)
        file_path = os.path.join(settings.UPLOAD_DIR, f"{task_id}{ext}")

        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        background_tasks.add_task(
            agent_orchestrator.process_file,
            task_id,
            file_path,
            file.filename
        )

        return {
            "success": True,
            "code": "OK",
            "message": "文件上传成功，开始分析",
            "data": {
                "task_id": task_id,
                "file_name": file.filename,
                "status": TaskStatus.PENDING.value
            },
            "timestamp": datetime.utcnow().isoformat()
        }

    except Exception as e:
        logger.error(f"File upload failed: {e}", exc_info=True)
        return JSONResponse(
            status_code=200,
            content={
                "success": False,
                "code": "UPLOAD_FAILED",
                "message": f"文件上传失败: {str(e)}",
                "data": None,
                "timestamp": datetime.utcnow().isoformat()
            }
        )


@app.get("/api/tasks/{task_id}/status")
async def get_task_status(task_id: str):
    status_data = redis_client.get_full_status(task_id)
    if not status_data.get("status"):
        return JSONResponse(
            status_code=200,
            content={
                "success": False,
                "code": "TASK_NOT_FOUND",
                "message": "任务不存在",
                "data": None,
                "timestamp": datetime.utcnow().isoformat()
            }
        )

    return {
        "success": True,
        "code": "OK",
        "message": "获取任务状态成功",
        "data": {
            "task_id": task_id,
            "status": status_data["status"],
            "progress": status_data["progress"],
            "message": status_data["message"],
            "created_at": status_data["created_at"]
        },
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/api/tasks/{task_id}/result")
async def get_task_result(task_id: str):
    result = redis_client.get_result(task_id)
    if not result:
        return JSONResponse(
            status_code=200,
            content={
                "success": False,
                "code": "TASK_NOT_FOUND",
                "message": "任务不存在或结果已过期",
                "data": None,
                "timestamp": datetime.utcnow().isoformat()
            }
        )

    return {
        "success": True,
        "code": "OK",
        "message": "获取任务结果成功",
        "data": result.model_dump(mode="json"),
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/api/tasks/{task_id}/risks")
async def get_task_risks(task_id: str):
    result = redis_client.get_result(task_id)
    if not result:
        return JSONResponse(
            status_code=200,
            content={
                "success": False,
                "code": "TASK_NOT_FOUND",
                "message": "任务不存在",
                "data": None,
                "timestamp": datetime.utcnow().isoformat()
            }
        )

    risk_stats = {
        "total": len(result.risks),
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0
    }

    for risk in result.risks:
        key = risk.risk_level.value
        if key in risk_stats:
            risk_stats[key] += 1

    return {
        "success": True,
        "code": "OK",
        "message": "获取风险项成功",
        "data": {
            "task_id": task_id,
            "status": result.status.value,
            "risk_stats": risk_stats,
            "risks": [r.model_dump(mode="json") for r in result.risks]
        },
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/api/knowledge/rules")
async def get_knowledge_rules():
    return {
        "success": True,
        "code": "OK",
        "message": "获取合规规则成功",
        "data": {
            "rules": knowledge_base.get_all_rules()
        },
        "timestamp": datetime.utcnow().isoformat()
    }


@app.post("/api/knowledge/search")
async def search_knowledge(query: str, top_k: int = 5):
    try:
        results = knowledge_base.search(query, top_k=top_k)
        return {
            "success": True,
            "code": "OK",
            "message": "搜索成功",
            "data": {
                "query": query,
                "results": results
            },
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.error(f"Knowledge search failed: {e}", exc_info=True)
        return JSONResponse(
            status_code=200,
            content={
                "success": False,
                "code": "SEARCH_FAILED",
                "message": f"搜索失败: {str(e)}",
                "data": None,
                "timestamp": datetime.utcnow().isoformat()
            }
        )


@app.get("/api/demo/sample-contract")
async def get_sample_contract():
    sample = """
合同编号：HT-2024-001

甲方：XX科技有限公司
乙方：YY网络科技有限公司

鉴于甲方需要乙方提供软件开发服务，双方经友好协商，达成以下协议：

第一条 服务内容
1.1 乙方应按照甲方需求，为甲方开发企业管理系统。
1.2 项目总价款为人民币100万元整。

第二条 付款方式
2.1 甲方应在合同签订后尽快支付首付款30万元。
2.2 项目验收合格后，甲方应在合理期限内支付剩余款项。

第三条 保密条款
3.1 乙方应对在项目过程中知悉的甲方商业秘密承担保密义务。
3.2 保密期限为永久，不因本合同终止而终止。

第四条 知识产权
4.1 本项目开发过程中产生的所有知识产权归双方共有。

第五条 违约责任
5.1 如甲方逾期付款，应按日支付合同总金额5%的违约金。
5.2 如乙方逾期交付，应承担由此造成的全部损失。

第六条 免责条款
6.1 因不可抗力导致的延迟，乙方不承担任何责任。
6.2 乙方概不负责因软件使用造成的间接损失。

第七条 争议解决
7.1 凡因本合同引起的争议，双方应协商解决。
7.2 协商不成的，任何一方应向甲方所在地人民法院提起诉讼。

第八条 合同解除
8.1 甲方可随时解除本合同，无需任何理由。
8.2 合同解除后，乙方应立即停止所有工作。

第九条 其他
9.1 本合同自双方签字盖章之日起生效。
9.2 本合同一式两份，双方各执一份。

甲方（盖章）：                乙方（盖章）：
日期：2024年1月1日            日期：2024年1月1日
"""
    return {
        "success": True,
        "code": "OK",
        "message": "获取示例合同成功",
        "data": {"content": sample},
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/api/contracts/{task_id}")
async def get_contract_detail(task_id: str, db: AsyncSession = Depends(get_db)):
    try:
        contract = await data_service.get_contract_by_task_id(db, task_id)
        if not contract:
            return JSONResponse(
                status_code=200,
                content={
                    "success": False,
                    "code": "CONTRACT_NOT_FOUND",
                    "message": "合同不存在或尚未持久化",
                    "data": None,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

        return {
            "success": True,
            "code": "OK",
            "message": "获取合同详情成功",
            "data": ContractDetailResponse.model_validate(contract).model_dump(mode="json"),
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.error(f"Get contract detail failed: {e}", exc_info=True)
        return JSONResponse(
            status_code=200,
            content={
                "success": False,
                "code": "GET_CONTRACT_FAILED",
                "message": f"获取合同详情失败: {str(e)}",
                "data": None,
                "timestamp": datetime.utcnow().isoformat()
            }
        )


@app.get("/api/contracts/{task_id}/clauses")
async def get_contract_clauses(task_id: str, db: AsyncSession = Depends(get_db)):
    try:
        contract = await data_service.get_contract_by_task_id(db, task_id)
        if not contract:
            return JSONResponse(
                status_code=200,
                content={
                    "success": False,
                    "code": "CONTRACT_NOT_FOUND",
                    "message": "合同不存在",
                    "data": None,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

        clauses = [ClauseResponse.model_validate(c).model_dump(mode="json") for c in contract.clauses]
        return {
            "success": True,
            "code": "OK",
            "message": "获取条款列表成功",
            "data": {"clauses": clauses},
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.error(f"Get contract clauses failed: {e}", exc_info=True)
        return JSONResponse(
            status_code=200,
            content={
                "success": False,
                "code": "GET_CLAUSES_FAILED",
                "message": f"获取条款列表失败: {str(e)}",
                "data": None,
                "timestamp": datetime.utcnow().isoformat()
            }
        )


@app.patch("/api/contract/clause")
async def update_contract_clause(
    request: ClauseUpdateRequest,
    db: AsyncSession = Depends(get_db)
):
    try:
        logger.info(
            f"Updating clause {request.clause_id} by {request.edited_by}"
        )

        updated_clause = await data_service.update_clause(db, request)
        if not updated_clause:
            return JSONResponse(
                status_code=200,
                content={
                    "success": False,
                    "code": "CLAUSE_NOT_FOUND",
                    "message": "条款不存在",
                    "data": None,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

        return {
            "success": True,
            "code": "OK",
            "message": "条款更新成功，向量数据库已同步",
            "data": {
                "clause": ClauseResponse.model_validate(updated_clause).model_dump(mode="json")
            },
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.error(f"Update clause failed: {e}", exc_info=True)
        return JSONResponse(
            status_code=200,
            content={
                "success": False,
                "code": "UPDATE_CLAUSE_FAILED",
                "message": f"条款更新失败: {str(e)}",
                "data": None,
                "timestamp": datetime.utcnow().isoformat()
            }
        )


@app.patch("/api/contract/risk")
async def update_contract_risk(
    request: RiskUpdateRequest,
    db: AsyncSession = Depends(get_db)
):
    try:
        logger.info(
            f"Updating risk {request.risk_id} by {request.resolved_by}, "
            f"resolved: {request.is_resolved}"
        )

        updated_risk = await data_service.update_risk(db, request)
        if not updated_risk:
            return JSONResponse(
                status_code=200,
                content={
                    "success": False,
                    "code": "RISK_NOT_FOUND",
                    "message": "风险项不存在",
                    "data": None,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

        return {
            "success": True,
            "code": "OK",
            "message": "风险状态更新成功",
            "data": {
                "risk": RiskResponse.model_validate(updated_risk).model_dump(mode="json")
            },
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.error(f"Update risk failed: {e}", exc_info=True)
        return JSONResponse(
            status_code=200,
            content={
                "success": False,
                "code": "UPDATE_RISK_FAILED",
                "message": f"风险更新失败: {str(e)}",
                "data": None,
                "timestamp": datetime.utcnow().isoformat()
            }
        )


@app.get("/api/clauses/{clause_id}")
async def get_clause_detail(clause_id: str, db: AsyncSession = Depends(get_db)):
    try:
        clause = await data_service.get_clause_by_id(db, clause_id)
        if not clause:
            return JSONResponse(
                status_code=200,
                content={
                    "success": False,
                    "code": "CLAUSE_NOT_FOUND",
                    "message": "条款不存在",
                    "data": None,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )

        return {
            "success": True,
            "code": "OK",
            "message": "获取条款详情成功",
            "data": ClauseResponse.model_validate(clause).model_dump(mode="json"),
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.error(f"Get clause detail failed: {e}", exc_info=True)
        return JSONResponse(
            status_code=200,
            content={
                "success": False,
                "code": "GET_CLAUSE_FAILED",
                "message": f"获取条款详情失败: {str(e)}",
                "data": None,
                "timestamp": datetime.utcnow().isoformat()
            }
        )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
