from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.claim_guide.schemas import ClaimGuideResponse
from app.modules.claim_guide.service import ClaimGuideService

router = APIRouter(prefix="/api/v1/claim-guides", tags=["理赔指南"])

APPLICATION_FORM_PATH = (
    Path(__file__).resolve().parent / "assets" / "claim_application_form.pdf"
)


def get_claim_guide_service(session: AsyncSession = Depends(get_session)):
    yield ClaimGuideService(session)


@router.get("/application-form", response_class=FileResponse)
async def download_claim_application_form() -> FileResponse:
    """下载教学演示使用的理赔申请表 PDF"""
    return FileResponse(
        path=APPLICATION_FORM_PATH,
        media_type="application/pdf",
        filename="claim_application_form.pdf",
    )


@router.get("/{policy_id}", response_model=ClaimGuideResponse)
async def get_claim_guide(
    policy_id: UUID,
    service: ClaimGuideService = Depends(get_claim_guide_service),
) -> ClaimGuideResponse:
    """根据保单 ID 生成对应产品的理赔步骤、材料和注意事项"""
    return await service.get_policy_claim_guide(policy_id)
