from functools import lru_cache

from fastapi import Request

from app.agents.health_agent import HealthAgent
from app.core.config import get_settings
from app.llm.router import LlmRouter, build_router
from app.logistics.service import LogisticsService, build_logistics_service
from app.logistics.stream import StreamHub
from app.register.service import RegisterService
from app.repositories.district_repository import get_district_repository
from app.services.district_service import DistrictService
from app.services.forecast_service import ForecastService
from app.services.insights_service import InsightsService
from app.services.recommendation_service import RecommendationService


@lru_cache
def get_forecast_service() -> ForecastService:
    return ForecastService(get_district_repository())


@lru_cache
def get_district_service() -> DistrictService:
    return DistrictService(get_district_repository(), get_forecast_service())


@lru_cache
def _world() -> tuple[RecommendationService, LogisticsService]:
    """The recommendation and logistics services are built together (hooks link them)."""
    repo = get_district_repository()
    forecast = get_forecast_service()
    recs = RecommendationService(repo, forecast)
    return recs, build_logistics_service(repo, forecast, recs, get_settings())


@lru_cache
def _default_recommendation_service() -> RecommendationService:
    get_logistics_service()  # boots the world so the drafts and the sim clock are bound
    return _world()[0]


def get_recommendation_service(request: Request = None) -> RecommendationService:
    """A visitor's private demo replay has its own recommendations, so approvals reach its shipments."""
    if request is not None and request.query_params.get("demo_session"):
        return get_logistics_service(request).recs
    return _default_recommendation_service()


@lru_cache
def get_health_agent() -> HealthAgent:
    return HealthAgent(
        get_settings(),
        get_district_service(),
        get_forecast_service(),
        get_recommendation_service(),
    )


@lru_cache
def get_public_agent():
    from app.agents.public_agent import PublicAgent
    return PublicAgent(get_settings())


@lru_cache
def _default_logistics_service() -> LogisticsService:
    """Boots lazily on first call so module-level TestClient tests never need the lifespan."""
    service = _world()[1]
    service.boot()
    return service


def get_logistics_service(request: Request = None) -> LogisticsService:
    key = request.query_params.get("demo_session") if request is not None else None
    if key:
        from app.core.exceptions import ApiError
        from app.logistics.visits import visit_world

        try:
            return visit_world(key)[0]
        except ValueError as exc:
            raise ApiError(400, str(exc), "invalid_demo_session") from exc
    return _default_logistics_service()


@lru_cache
def get_llm_router() -> LlmRouter:
    """Shared across every voice session and the briefing service so a failed
    provider's cooldown (app.llm.router.LlmRouter) is not re-learned per session."""
    return build_router(get_settings())


@lru_cache
def get_register_service() -> RegisterService:
    """Writes to the operational world, which the Command Centre reads."""
    return RegisterService(get_forecast_service(), _default_logistics_service, get_llm_router())


@lru_cache
def get_briefing_service():
    from app.services.briefing_service import BriefingService

    return BriefingService(get_settings(), get_district_repository(), get_logistics_service(), get_llm_router())


@lru_cache
def get_insights_service() -> InsightsService:
    """Satisfies `InsightsQuery` (app.logistics.protocol)."""
    return InsightsService(
        get_district_repository(),
        get_forecast_service(),
        get_district_service(),
        get_recommendation_service(),
        get_logistics_service(),
        briefing=get_briefing_service(),
    )


@lru_cache
def get_stream_hub() -> StreamHub:
    return StreamHub(get_logistics_service())
