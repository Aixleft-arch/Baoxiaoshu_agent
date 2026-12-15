from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from .models import Product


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

    return result.scalars().all()
