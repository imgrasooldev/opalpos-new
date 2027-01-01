from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.api_docs import install_docs
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.input_guard import InputGuard
from app.core.logging import configure_logging
from app.core.monitoring import install_monitoring
from app.core.responses import EnvelopeResponse, install_openapi
from app.modules.addons.admin_router import router as addons_admin_router
from app.modules.addons.router import router as addons_router
from app.modules.admin.router import router as admin_router
from app.modules.auth.router import router as auth_router
from app.modules.billing.admin_router import router as billing_admin_router
from app.modules.billing.router import router as billing_router
from app.modules.business.public import router as stores_router
from app.modules.business.router import router as business_router
from app.modules.catalog.router import router as catalog_router
from app.modules.customers.public import router as signup_router
from app.modules.customers.router import router as customers_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.feedback.router import router as feedback_router
from app.modules.health.router import router as health_router
from app.modules.inventory.router import router as inventory_router
from app.modules.library.router import admin_router as library_admin_router
from app.modules.library.router import router as library_router
from app.modules.monitoring.emails import router as emails_router
from app.modules.monitoring.router import public_router as status_router
from app.modules.monitoring.router import router as monitoring_router
from app.modules.notifications.router import router as notifications_router
from app.modules.offers.router import router as offers_router
from app.modules.offline.router import router as offline_router
from app.modules.platform.router import router as platform_router
from app.modules.privacy.router import router as privacy_router
from app.modules.purchasing.router import router as purchasing_router
from app.modules.referrals.router import router as referrals_router
from app.modules.registers.router import router as registers_router
from app.modules.reports.router import router as reports_router
from app.modules.rewards.router import router as rewards_router
from app.modules.sales.router import router as sales_router
from app.modules.search.router import router as search_router
from app.modules.shop_settings.router import router as shop_settings_router
from app.modules.staff.router import router as staff_router
from app.modules.support.router import router as support_router
from app.modules.team.router import router as team_router
from app.modules.terminals.router import router as terminals_router


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(json_logs=settings.app_env in ("staging", "production"))

    if settings.sentry_dsn:
        import sentry_sdk

        sentry_sdk.init(dsn=settings.sentry_dsn, environment=settings.app_env, traces_sample_rate=0.1)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        default_response_class=EnvelopeResponse,
    )
    # Added before CORS so error responses from it still get CORS headers.
    install_monitoring(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    # Outermost: refuses oversized bodies and hidden control characters before anything else runs.
    app.add_middleware(InputGuard)

    api_v1 = APIRouter(prefix="/api/v1")
    api_v1.include_router(auth_router)
    api_v1.include_router(business_router)
    api_v1.include_router(stores_router)
    api_v1.include_router(billing_router)
    api_v1.include_router(admin_router)
    api_v1.include_router(monitoring_router)
    api_v1.include_router(status_router)
    api_v1.include_router(emails_router)
    api_v1.include_router(notifications_router)
    api_v1.include_router(support_router)
    api_v1.include_router(team_router)
    api_v1.include_router(search_router)
    api_v1.include_router(shop_settings_router)
    api_v1.include_router(catalog_router)
    api_v1.include_router(inventory_router)
    api_v1.include_router(library_router)
    api_v1.include_router(library_admin_router)
    api_v1.include_router(purchasing_router)
    api_v1.include_router(customers_router)
    api_v1.include_router(registers_router)
    api_v1.include_router(sales_router)
    api_v1.include_router(offline_router)
    api_v1.include_router(offers_router)
    api_v1.include_router(reports_router)
    api_v1.include_router(terminals_router)
    api_v1.include_router(addons_router)
    api_v1.include_router(addons_admin_router)
    api_v1.include_router(rewards_router)
    api_v1.include_router(dashboard_router)
    api_v1.include_router(signup_router)
    api_v1.include_router(platform_router)
    api_v1.include_router(billing_admin_router)
    api_v1.include_router(referrals_router)
    api_v1.include_router(feedback_router)
    api_v1.include_router(privacy_router)
    api_v1.include_router(staff_router)
    install_docs(app, live=settings.is_production)
    app.include_router(health_router)
    app.include_router(api_v1)
    install_openapi(app)
    return app


app = create_app()
