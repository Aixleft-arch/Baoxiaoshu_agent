from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.product import service
from app.modules.product.schemas import PremiumCalcTemplateResponse, ProductResponse
from app.modules.product.service import ProductService

router = APIRouter(prefix="/api/v1/products", tags=["产品管理"])

def get_product_service(session:AsyncSession = Depends(get_session)):
    service = ProductService(session)
    yield service


@router.get("",response_model=list[ProductResponse])
async def list_products(
        category: str | None = None,
        service:ProductService = Depends(get_product_service)
) -> list[ProductResponse]:

    return await service.list_products(category)


@router.get("/candidates",response_model=list[ProductResponse])
async def list_candidates(
        categories: list[str] = Query(min_length=1),
        premium_min:Decimal | None  = None,
        limit_per_category: int |None = None,
        service:ProductService = Depends(get_product_service)
) -> list[ProductResponse]:

    return await service.list_candidates(categories = categories,
                                         premium_min = premium_min,
                                         limit_per_category = limit_per_category)


@router.get("/{product_id}",response_model=ProductResponse)
async def get_product(
        product_id: int,
        service:ProductService = Depends(get_product_service)
) -> ProductResponse | None:

    return await service.get_product(product_id)

@router.get("/{product_id}/pricing-schema",response_model=PremiumCalcTemplateResponse)
async def get_active_premium_calc_template(
        product_id: int,
        service:ProductService = Depends(get_product_service)
) -> PremiumCalcTemplateResponse | None:

    return await service.get_active_premium_calc_template(product_id)
