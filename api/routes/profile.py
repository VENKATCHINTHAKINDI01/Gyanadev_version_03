"""
api/routes/profile.py — Student profile and learning progress.

GET  /api/v1/student/profile          — Full student profile
GET  /api/v1/student/progress         — Learning scores and streak
GET  /api/v1/student/pronunciation    — Pronunciation error history
PATCH /api/v1/student/preferences     — Update language/voice preferences
"""
from __future__ import annotations
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from auth.routes import get_current_student
from db.mongo_store import AsyncMongoStore
from multilingual.sarvam import DEFAULT_VOICES

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/student", tags=["student"])


def get_mongo(request: Request) -> AsyncMongoStore:
    """The single Motor client created in api/main.py::lifespan — see
    PROGRESS.md Phase 1 (Mongo client consolidation)."""
    return request.app.state.mongo


class PreferencesUpdate(BaseModel):
    # Optional[str], not `str | None` — with `from __future__ import
    # annotations`, pydantic evaluates this Pydantic model's annotations
    # eagerly at import time, and `X | None` isn't valid at runtime on
    # Python 3.9 (only 3.10+); same fix already applied in guru.py/
    # quiz.py/auth/routes.py for FastAPI body models, for the same reason.
    preferred_language: Optional[str] = None
    preferred_voice: Optional[str] = None


@router.get("/profile")
async def get_profile(
    current_student: dict = Depends(get_current_student),
) -> dict:
    """Full student profile including scores, streak, and last topic."""
    return {
        "student_id": current_student["student_id"],
        "name": current_student["name"],
        "age": current_student.get("age"),
        "preferred_language": current_student.get("preferred_language", "en"),
        "preferred_voice": current_student.get("preferred_voice")
            or DEFAULT_VOICES.get(current_student.get("preferred_language", "en"), DEFAULT_VOICES["en"]),
        "last_book": current_student.get("last_book"),
        "last_topic": current_student.get("last_topic"),
        "last_character": current_student.get("last_character"),
        "scores": current_student.get("scores", {}),
        "streak": current_student.get("streak", 0),
    }


@router.get("/progress")
async def get_progress(
    current_student: dict = Depends(get_current_student),
    mongo: AsyncMongoStore = Depends(get_mongo),
) -> dict:
    """Learning progress — scores, streak, and session count."""
    scores = current_student.get("scores", {})
    return {
        "knowledge_score": round(scores.get("knowledge", 0), 1),
        "enthusiasm_score": round(scores.get("enthusiasm", 50), 1),
        "pronunciation_score": round(scores.get("pronunciation", 50), 1),
        "total_interactions": scores.get("total_interactions", 0),
        "streak_days": current_student.get("streak", 0),
        "teaching_level": _get_level(scores.get("knowledge", 0)),
    }


@router.get("/pronunciation")
async def get_pronunciation_history(
    current_student: dict = Depends(get_current_student),
    mongo: AsyncMongoStore = Depends(get_mongo),
) -> dict:
    """Common pronunciation errors for this student."""
    errors = await mongo.get_common_errors(current_student["student_id"], limit=10)
    return {
        "common_errors": [
            {"word": e["_id"], "correct": e["correct"], "count": e["count"]}
            for e in errors
        ],
        "total_corrections": sum(e["count"] for e in errors),
    }


def _iso(dt) -> str | None:
    return dt.isoformat() if dt else None


BADGE_DEFINITIONS = [
    ("first_question", "First Steps", "Asked your first question to the Guru", "🌱"),
    ("streak_7", "Week Warrior", "Studied for 7 days in a row", "🔥"),
    ("streak_30", "Monthly Master", "Studied for 30 days in a row", "🏆"),
    ("knowledge_25", "Curious Mind", "Reached a knowledge score of 25", "📘"),
    ("knowledge_50", "Wise Learner", "Reached a knowledge score of 50", "📗"),
    ("knowledge_75", "Epic Scholar", "Reached a knowledge score of 75", "📙"),
    ("first_quiz", "Quiz Explorer", "Completed your first quiz", "📝"),
    ("perfect_quiz", "Perfect Score", "Got a perfect score on a quiz", "⭐"),
    ("quiz_5", "Quiz Champion", "Completed 5 quizzes", "🎯"),
]


@router.get("/badges")
async def get_badges(
    current_student: dict = Depends(get_current_student),
    mongo: AsyncMongoStore = Depends(get_mongo),
) -> dict:
    """Fixed badge set with unlocked/locked status computed from data that
    already exists (scores, streak, quiz_attempts) — no separate 'badges'
    collection.

    `unlocked_at` is only ever populated for the three quiz-derived badges,
    since quiz_attempts records when each attempt happened; streak/
    knowledge/first-question badges are derived from the student doc's
    *current* value with no history of when the threshold was crossed, so
    their `unlocked_at` is always null even when unlocked — a known
    limitation, documented rather than worked around with a new collection.
    """
    scores = current_student.get("scores", {})
    knowledge = scores.get("knowledge", 0)
    total_interactions = scores.get("total_interactions", 0)
    streak = current_student.get("streak", 0)
    quiz_stats = await mongo.get_quiz_stats(current_student["student_id"])

    unlocked_map = {
        "first_question": (total_interactions >= 1, None),
        "streak_7": (streak >= 7, None),
        "streak_30": (streak >= 30, None),
        "knowledge_25": (knowledge >= 25, None),
        "knowledge_50": (knowledge >= 50, None),
        "knowledge_75": (knowledge >= 75, None),
        "first_quiz": (quiz_stats["total_quizzes"] >= 1, _iso(quiz_stats["first_attempt_at"])),
        "perfect_quiz": (quiz_stats["perfect_count"] >= 1, _iso(quiz_stats["first_perfect_at"])),
        "quiz_5": (quiz_stats["total_quizzes"] >= 5, _iso(quiz_stats["fifth_attempt_at"])),
    }

    badges = [
        {
            "id": badge_id,
            "name": name,
            "description": description,
            "icon": icon,
            "unlocked": unlocked_map[badge_id][0],
            "unlocked_at": unlocked_map[badge_id][1] if unlocked_map[badge_id][0] else None,
        }
        for badge_id, name, description, icon in BADGE_DEFINITIONS
    ]
    return {"badges": badges}


@router.get("/summary")
async def get_summary(
    current_student: dict = Depends(get_current_student),
    mongo: AsyncMongoStore = Depends(get_mongo),
) -> dict:
    """Read-only bundle of profile + progress + badges for a parent-facing
    summary view. Thin aggregation only — no new business logic, each field
    comes straight from the corresponding endpoint's own function."""
    profile = await get_profile(current_student)
    progress = await get_progress(current_student, mongo)
    badges = await get_badges(current_student, mongo)
    return {
        "profile": profile,
        "progress": progress,
        "badges": badges["badges"],
    }


@router.patch("/preferences")
async def update_preferences(
    updates: PreferencesUpdate,
    current_student: dict = Depends(get_current_student),
    mongo: AsyncMongoStore = Depends(get_mongo),
) -> dict:
    """Update student language or voice preferences."""
    to_update = {k: v for k, v in updates.model_dump().items() if v is not None}
    if not to_update:
        raise HTTPException(400, "No updates provided")
    await mongo.update_student(current_student["student_id"], to_update)
    return {"message": "Preferences updated", "updates": to_update}


def _get_level(knowledge: float) -> str:
    if knowledge < 30:
        return "beginner"
    elif knowledge < 70:
        return "intermediate"
    return "advanced"