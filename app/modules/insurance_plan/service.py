from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.auth.models import User
from app.modules.insurance_plan.exceptions import (
    InsurancePlanNotFoundError,
    InsurancePlanQueryError,
    InsurancePlanSaveError,
    InsurancePlanValidationError,
    PlanItemNotFoundError,
)
from app.modules.insurance_plan.models import InsurancePlan, InsurancePlanItem
from app.modules.insurance_plan.repository import InsurancePlanRepository
from app.modules.insurance_plan.schemas import (
    InsurancePlanListResponse,
    PlanPreview,
    PlanPreviewItem,
    RecommendationPlanItemInput,
    SaveRecommendationPlanInput,
    SavedInsurancePlan,
    SavedInsurancePlanItem,
)
from app.modules.policy.models import Policy
from app.modules.policy.repository import PolicyRepository
from app.modules.product.models import Product
from app.modules.product.schemas import ProductBrief

logger = get_logger(__name__)


class InsurancePlanService:
    """保险推荐方案业务逻辑层"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = InsurancePlanRepository(session)
        self.policy_repository = PolicyRepository(session)

    async def preview_recommendation_plan(
        self,
        user_id: int,
        plan: SaveRecommendationPlanInput,
    ) -> PlanPreview:
        """校验推荐方案并生成给用户确认的预览数据，不写入数据库"""

        self._validate_user_id(user_id)
        self._validate_plan_input(plan)

        try:
            products = await self._load_products(plan.items)
        except InsurancePlanValidationError:
            raise
        except SQLAlchemyError as exc:
            logger.exception("加载推荐方案产品信息失败", user_id=user_id, error=str(exc))
            raise InsurancePlanSaveError("校验推荐方案失败，请稍后重试") from exc

        return self._build_preview(plan, products)

    async def save_recommendation_plan(
        self,
        user_id: int,
        plan: SaveRecommendationPlanInput,
    ) -> SavedInsurancePlan:
        """保存推荐方案及产品项，事务失败时自动回滚"""

        self._validate_user_id(user_id)
        self._validate_plan_input(plan)

        try:
            async with self.session.begin():
                products = await self._load_products(plan.items)

                plan_entity = InsurancePlan(
                    user_id=user_id,
                    plan_name=plan.plan_name,
                    summary=plan.summary,
                    insured_profile=plan.insured_profile or {},
                    annual_premium_budget=plan.annual_premium_budget,
                    status="uninsured",
                )
                await self.repository.add(plan_entity)
                # 先 flush 获取方案主键，再写入方案产品项
                await self.session.flush()

                item_entities = [
                    InsurancePlanItem(
                        plan_id=plan_entity.id,
                        product_id=item.product_id,
                        priority=item.priority,
                        recommendation_reason=item.recommendation_reason,
                        annual_premium_budget=item.annual_premium_budget,
                        status="uninsured",
                    )
                    for item in plan.items
                ]
                await self.repository.add_items(item_entities)
                await self.session.flush()

                saved_plan = self._build_saved_result(
                    plan_entity,
                    item_entities,
                    products,
                )
        except InsurancePlanValidationError:
            raise
        except SQLAlchemyError as exc:
            logger.exception("保存推荐方案失败", user_id=user_id, error=str(exc))
            raise InsurancePlanSaveError() from exc

        logger.info(
            "推荐方案保存成功",
            user_id=user_id,
            plan_id=str(saved_plan.id),
            item_count=len(saved_plan.items),
        )
        return saved_plan

    async def list_user_plans(
        self,
        user_id: int,
    ) -> InsurancePlanListResponse:
        """查询当前用户保存的保险方案列表"""

        self._validate_user_id(user_id)

        try:
            plans = await self.repository.list_by_user(user_id)
            plan_ids = [plan.id for plan in plans]
            plan_items = await self.repository.list_items_by_plan_ids(plan_ids)

            items_by_plan: dict[str, list[InsurancePlanItem]] = {
                str(plan.id): [] for plan in plans
            }
            for item in plan_items:
                items_by_plan[str(item.plan_id)].append(item)

            product_ids = {item.product_id for item in plan_items}
            products = await self._load_products_by_ids(product_ids)
        except SQLAlchemyError as exc:
            logger.exception("查询保险方案列表失败", user_id=user_id, error=str(exc))
            raise InsurancePlanQueryError() from exc

        logger.info(
            "保险方案列表查询成功",
            user_id=user_id,
            plan_count=len(plans),
        )
        return InsurancePlanListResponse(
            items=[
                self._build_plan_result(
                    plan=plan,
                    items=items_by_plan[str(plan.id)],
                    products=products,
                )
                for plan in plans
            ]
        )

    async def get_current_plan(
        self,
        user_id: int,
    ) -> SavedInsurancePlan:
        """查询当前用户最新的保险方案"""

        self._validate_user_id(user_id)

        try:
            plan = await self.repository.get_current_by_user(user_id)
            if plan is None:
                raise InsurancePlanNotFoundError("当前保险方案不存在")

            items = await self.repository.list_items(plan.id)
            product_ids = {item.product_id for item in items}
            products = await self._load_products_by_ids(product_ids)
        except InsurancePlanNotFoundError:
            raise
        except SQLAlchemyError as exc:
            logger.exception("查询当前保险方案失败", user_id=user_id, error=str(exc))
            raise InsurancePlanQueryError() from exc

        logger.info(
            "当前保险方案查询成功",
            user_id=user_id,
            plan_id=str(plan.id),
        )
        return self._build_plan_result(
            plan=plan,
            items=items,
            products=products,
        )

    async def get_plan(
        self,
        plan_id: UUID,
        user_id: int,
    ) -> SavedInsurancePlan:
        """按 ID 查询指定用户的保险方案"""

        self._validate_user_id(user_id)

        try:
            plan = await self.repository.get_by_id(plan_id, user_id=user_id)
            if plan is None:
                raise InsurancePlanNotFoundError()

            items = await self.repository.list_items(plan.id)
            product_ids = {item.product_id for item in items}
            products = await self._load_products_by_ids(product_ids)
        except InsurancePlanNotFoundError:
            raise
        except SQLAlchemyError as exc:
            logger.exception(
                "查询保险方案失败",
                user_id=user_id,
                plan_id=str(plan_id),
                error=str(exc),
            )
            raise InsurancePlanQueryError() from exc

        logger.info(
            "保险方案查询成功",
            user_id=user_id,
            plan_id=str(plan.id),
        )
        return self._build_plan_result(
            plan=plan,
            items=items,
            products=products,
        )

    async def update_current_plan(
        self,
        user_id: int,
        plan: SaveRecommendationPlanInput,
    ) -> SavedInsurancePlan:
        """创建或更新当前用户的保险方案及方案项"""

        self._validate_user_id(user_id)
        self._validate_plan_input(plan)

        try:
            products = await self._load_products(plan.items)
            plan_entity = await self.repository.get_current_by_user(user_id)

            if plan_entity is None:
                plan_entity = InsurancePlan(
                    user_id=user_id,
                    plan_name=plan.plan_name,
                    summary=plan.summary,
                    insured_profile=plan.insured_profile or {},
                    annual_premium_budget=plan.annual_premium_budget,
                    status="uninsured",
                )
                await self.repository.add(plan_entity)
                await self.session.flush()
            else:
                plan_entity.plan_name = plan.plan_name
                plan_entity.summary = plan.summary
                plan_entity.insured_profile = plan.insured_profile or {}
                plan_entity.annual_premium_budget = plan.annual_premium_budget
                # 更新方案时整体替换方案项，避免旧产品项残留
                await self.repository.delete_items_by_plan_id(plan_entity.id)
                await self.session.flush()

            item_entities = [
                InsurancePlanItem(
                    plan_id=plan_entity.id,
                    product_id=item.product_id,
                    priority=item.priority,
                    recommendation_reason=item.recommendation_reason,
                    annual_premium_budget=item.annual_premium_budget,
                    status="uninsured",
                )
                for item in plan.items
            ]
            await self.repository.add_items(item_entities)
            await self.session.flush()

            saved_plan = self._build_saved_result(
                plan_entity,
                item_entities,
                products,
            )
            await self.session.commit()
        except InsurancePlanValidationError:
            await self.session.rollback()
            raise
        except SQLAlchemyError as exc:
            await self.session.rollback()
            logger.exception("更新当前保险方案失败", user_id=user_id, error=str(exc))
            raise InsurancePlanSaveError() from exc

        logger.info(
            "当前保险方案更新成功",
            user_id=user_id,
            plan_id=str(saved_plan.id),
            item_count=len(saved_plan.items),
        )
        return saved_plan

    async def mark_plan_item_insured(
        self,
        plan_id: UUID,
        item_id: UUID,
        user_id: int,
    ) -> SavedInsurancePlan:
        """将指定保险方案项标记为已投保，并返回更新后的方案"""

        self._validate_user_id(user_id)

        created_policy: Policy | None = None
        try:
            plan = await self.repository.get_by_id(plan_id, user_id=user_id)
            if plan is None:
                raise PlanItemNotFoundError()

            item = await self.repository.get_item_by_id(plan_id, item_id)
            if item is None:
                raise PlanItemNotFoundError()

            # 同一方案项只生成一张保单，重复标记已投保时幂等返回
            existing_policy = await self.policy_repository.get_by_plan_item_id(
                user_id=user_id,
                plan_item_id=item.id,
            )

            item.status = "insured"
            await self.session.flush()

            items = await self.repository.list_items(plan_id)
            product_ids = {plan_item.product_id for plan_item in items}
            products = await self._load_products_by_ids(product_ids)

            if existing_policy is None:
                user = await self.session.get(User, user_id)
                created_policy = await self._create_policy_for_plan_item(
                    plan=plan,
                    item=item,
                    product=products[item.product_id],
                    user=user,
                )
                await self.session.flush()

            updated_plan = self._build_plan_result(
                plan=plan,
                items=items,
                products=products,
            )
            await self.session.commit()
        except PlanItemNotFoundError:
            await self.session.rollback()
            raise
        except SQLAlchemyError as exc:
            await self.session.rollback()
            logger.exception(
                "标记保险方案项已投保失败",
                user_id=user_id,
                plan_id=str(plan_id),
                item_id=str(item_id),
                error=str(exc),
            )
            raise InsurancePlanSaveError() from exc

        logger.info(
            "保险方案项已标记为已投保",
            user_id=user_id,
            plan_id=str(plan_id),
            item_id=str(item_id),
            policy_id=str(created_policy.id) if created_policy else None,
        )
        return updated_plan

    async def _create_policy_for_plan_item(
        self,
        *,
        plan: InsurancePlan,
        item: InsurancePlanItem,
        product: Product,
        user: User | None,
    ) -> Policy:
        """根据已投保的方案项生成保单记录"""

        now = datetime.now(UTC)
        insured_name = (user.display_name or user.username) if user else None
        policy = Policy(
            id=uuid4(),
            user_id=plan.user_id,
            product_id=item.product_id,
            policy_number=f"POL-{now:%Y%m%d%H%M%S}-{uuid4().hex[:8].upper()}",
            status="active",
            effective_at=now,
            expires_at=now + timedelta(days=365),
            application_no=f"APP-{now:%Y%m%d%H%M%S}-{uuid4().hex[:8].upper()}",
            holder_name=insured_name,
            insured_name=insured_name,
            coverage_amount=None,
            premium_amount=item.annual_premium_budget,
            payment_frequency="annual" if item.annual_premium_budget is not None else None,
            beneficiary=None,
            policy_snapshot={
                "plan_id": str(plan.id),
                "plan_item_id": str(item.id),
                "plan_name": plan.plan_name,
                "product_id": product.id,
                "product_name": product.name,
                "category": product.category,
            },
            coverage_snapshot={
                "plan_item_id": str(item.id),
                "product_id": product.id,
                "product_name": product.name,
                "category": product.category,
                "annual_premium_budget": (
                    float(item.annual_premium_budget)
                    if item.annual_premium_budget is not None
                    else None
                ),
                "highlights": product.highlights or [],
            },
            paid_at=now,
            issued_at=now,
        )
        await self.policy_repository.add(policy)
        return policy

    def _validate_user_id(self, user_id: int) -> None:
        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
            raise InsurancePlanValidationError("用户身份无效，无法保存推荐方案")

    def _validate_plan_input(self, plan: SaveRecommendationPlanInput) -> None:
        if not plan.plan_name or not plan.plan_name.strip():
            raise InsurancePlanValidationError("方案名称不能为空")
        if len(plan.plan_name) > 120:
            raise InsurancePlanValidationError("方案名称不能超过 120 个字符")
        if not plan.items:
            raise InsurancePlanValidationError("推荐方案至少需要包含一个保险产品")

        product_ids = [item.product_id for item in plan.items]
        if len(product_ids) != len(set(product_ids)):
            raise InsurancePlanValidationError("推荐方案中不能包含重复的保险产品")
        if plan.annual_premium_budget is not None and plan.annual_premium_budget < 0:
            raise InsurancePlanValidationError("方案年缴预算不能为负数")

        for item in plan.items:
            if item.product_id <= 0:
                raise InsurancePlanValidationError("保险产品 ID 必须为正整数")
            if item.priority < 1:
                raise InsurancePlanValidationError("方案项优先级必须大于等于 1")
            if item.annual_premium_budget is not None and item.annual_premium_budget < 0:
                raise InsurancePlanValidationError("产品年缴预算不能为负数")

    async def _load_products(
        self,
        items: list[RecommendationPlanItemInput],
    ) -> dict[int, Product]:
        product_ids = [item.product_id for item in items]
        result = await self.session.execute(
            select(Product).where(Product.id.in_(product_ids))
        )
        products = {product.id: product for product in result.scalars().all()}

        missing_ids = [str(pid) for pid in product_ids if pid not in products]
        if missing_ids:
            raise InsurancePlanValidationError(
                f"推荐方案中包含不存在的保险产品：{', '.join(missing_ids)}"
            )

        inactive_names = [
            products[pid].name
            for pid in product_ids
            if products[pid].status != "active"
        ]
        if inactive_names:
            raise InsurancePlanValidationError(
                f"以下保险产品当前不可用：{', '.join(inactive_names)}"
            )
        return products

    def _build_preview(
        self,
        plan: SaveRecommendationPlanInput,
        products: dict[int, Product],
    ) -> PlanPreview:
        return PlanPreview(
            plan_name=plan.plan_name,
            summary=plan.summary,
            insured_profile=plan.insured_profile or {},
            annual_premium_budget=plan.annual_premium_budget,
            items=[
                PlanPreviewItem(
                    product_id=item.product_id,
                    product_name=products[item.product_id].name,
                    category=products[item.product_id].category,
                    priority=item.priority,
                    recommendation_reason=item.recommendation_reason,
                    annual_premium_budget=item.annual_premium_budget,
                )
                for item in plan.items
            ],
        )

    async def _load_products_by_ids(
        self,
        product_ids: set[int],
    ) -> dict[int, Product]:
        if not product_ids:
            return {}
        result = await self.session.execute(
            select(Product).where(Product.id.in_(product_ids))
        )
        return {product.id: product for product in result.scalars().all()}

    def _build_saved_result(
        self,
        plan: InsurancePlan,
        items: list[InsurancePlanItem],
        products: dict[int, Product],
    ) -> SavedInsurancePlan:
        return self._build_plan_result(
            plan=plan,
            items=items,
            products=products,
        )

    def _build_plan_result(
        self,
        plan: InsurancePlan,
        items: list[InsurancePlanItem],
        products: dict[int, Product],
    ) -> SavedInsurancePlan:
        return SavedInsurancePlan(
            id=plan.id,
            user_id=plan.user_id,
            plan_name=plan.plan_name,
            summary=plan.summary,
            budget_note=None,
            insured_profile=plan.insured_profile or {},
            status=plan.status,
            annual_premium_budget=plan.annual_premium_budget,
            version=1,
            items=[
                SavedInsurancePlanItem(
                    id=item.id,
                    plan_id=item.plan_id,
                    product_id=item.product_id,
                    category=products[item.product_id].category,
                    priority=item.priority,
                    recommendation_reason=item.recommendation_reason,
                    annual_premium_budget=item.annual_premium_budget,
                    status=item.status,
                    product=ProductBrief.model_validate(products[item.product_id]),
                )
                for item in items
            ],
        )
