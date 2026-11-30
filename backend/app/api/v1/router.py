from fastapi import APIRouter

from app.api.v1 import (
    academic,
    attachments,
    auth,
    backup,
    bot,
    dates,
    deadlines,
    exam_prep,
    focus,
    folders,
    habits,
    health,
    insights,
    integrations,
    items,
    notes,
    notifications,
    onboarding,
    planner,
    preferences,
    projects,
    reviews,
    search,
    syllabus,
    workspaces,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(items.router)
api_router.include_router(dates.router)
api_router.include_router(attachments.router)
api_router.include_router(bot.router)
api_router.include_router(folders.router)
api_router.include_router(integrations.router)
api_router.include_router(deadlines.router)
api_router.include_router(focus.router)
api_router.include_router(preferences.router)
api_router.include_router(onboarding.router)
api_router.include_router(search.router)
api_router.include_router(backup.router)
api_router.include_router(notifications.router)
api_router.include_router(planner.router)
api_router.include_router(academic.router)
api_router.include_router(exam_prep.router)
api_router.include_router(syllabus.router)
api_router.include_router(habits.router)
api_router.include_router(projects.router)
api_router.include_router(reviews.router)
api_router.include_router(notes.router)
api_router.include_router(insights.router)
api_router.include_router(workspaces.router)
