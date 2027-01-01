from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.modules.academics.router import router as academics_router
from app.modules.auth.router import router as auth_router
from app.modules.catering.router import router as catering_router
from app.modules.cocurricular.router import router as cocurricular_router
from app.modules.communications.router import router as communications_router
from app.modules.finance.router import router as finance_router
from app.modules.grading.router import router as grading_router
from app.modules.learning.router import router as learning_router
from app.modules.notifications.router import router as notifications_router
from app.modules.platform.router import router as platform_router
from app.modules.public_site.router import router as public_site_router
from app.modules.reports.router import router as reports_router
from app.modules.schools.router import router as schools_router
from app.modules.staff.router import router as staff_router
from app.modules.students.router import router as students_router
from app.modules.timetables.router import router as timetables_router
from app.modules.transport.router import router as transport_router


def create_app() -> FastAPI:
    settings = get_settings()
    settings.validate_production_settings()

    application = FastAPI(
        title=f"{settings.app_name} API",
        version="0.1.0",
        description="SmartSkuli Multi-School SaaS Management & Learning Platform API",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=settings.cors_origin_regex or None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/api/v1/health", tags=["System"])
    async def health_check() -> dict[str, str]:
        return {
            "status": "ok",
            "app": settings.app_name,
            "environment": settings.environment,
        }

    application.include_router(auth_router, prefix="/api/v1")
    application.include_router(platform_router, prefix="/api/v1")
    application.include_router(schools_router, prefix="/api/v1")
    application.include_router(staff_router, prefix="/api/v1")
    application.include_router(academics_router, prefix="/api/v1")
    application.include_router(students_router, prefix="/api/v1")
    application.include_router(timetables_router, prefix="/api/v1")
    application.include_router(learning_router, prefix="/api/v1")
    application.include_router(grading_router, prefix="/api/v1")
    application.include_router(finance_router, prefix="/api/v1")
    application.include_router(transport_router, prefix="/api/v1")
    application.include_router(catering_router, prefix="/api/v1")
    application.include_router(cocurricular_router, prefix="/api/v1")
    application.include_router(communications_router, prefix="/api/v1")
    application.include_router(reports_router, prefix="/api/v1")
    application.include_router(public_site_router, prefix="/api/v1")
    application.include_router(notifications_router, prefix="/api/v1")

    return application


app = create_app()
