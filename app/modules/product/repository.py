from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from .models import Product, PremiumCalcTemplate


class ProductRepository:

  def __init__(self,session:AsyncSession):
    self.session = session

  #动态sql查询
  async def query_by_category(
      self,
      category:str | None = None) -> list[Product]:
    """根据分类查询保险产品"""

    conditions = [Product.status=='active']

    if category:
      conditions.append(Product.category==category)

    result =  await self.session.execute(
      select(Product)
      .where(*conditions)
      .order_by(Product.id.asc())
      )
    
    return list(result.scalars().all())


  async def query_limited_by_category(
          self,
          category:str,
          premium_min:Decimal |None = None,
          limit:int | None = 5
  ) -> list[Product]:
    """按险种和保费条件查询可用于推荐的候选保险产品。"""
    conditions = [
      Product.status=='active',
      Product.category==category
    ]

    if premium_min:
      conditions.append(Product.min_premium < premium_min)

    result = await self.session.execute(
      select(Product)
      .where(*conditions)
      .order_by(Product.id.asc())
      .limit(limit)
    )

    return list(result.scalars().all())


  async def query_by_id(
    self,
    product_id:int
  ) -> Product | None:
    """根据产品ID查询保险产品"""
    result = await self.session.execute(
      select(Product)
      .where(Product.id==product_id)
      .order_by(Product.id.asc())
    )
    return result.scalar()


  async def query_active_premium_calc_template_by_product(
    self,
    product_id:int
  ) -> PremiumCalcTemplate | None:
    """查询指定产品当前生效的保费试算字段和规则模板。"""
    result = await self.session.execute(
      select(PremiumCalcTemplate)
      .where(PremiumCalcTemplate.product_id==product_id)
      .order_by(PremiumCalcTemplate.id.asc())
    )
    return result.scalar()