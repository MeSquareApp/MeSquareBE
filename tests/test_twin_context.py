# The following file was generated with the assistance of VT ARC LLM: GLM-5.3-thinking-high.
# Tests for the digital twin context builder's biomarker abbreviation matching.

"""Tests for build_digital_twin_context abbreviation matching."""

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.models.health import RawBiomarkerLog
from app.models.users import Patient
from app.services.twin_context import build_digital_twin_context


def test_twin_context_matches_uppercase_biomarker_abbreviations(auth):
    client = auth()
    resp = client.post(
        "/users/me/create-m2-account",
        json={
            "first_name": "Alex",
            "last_name": "Rivera",
            "role": "patient",
            "sex": "Male",
            "dob": "1999-05-01",
        },
    )
    assert resp.status_code == 201, resp.text
    user_id = resp.json()["id"]

    async def seed_and_build():
        now = datetime.now(timezone.utc)
        test_engine = create_async_engine(settings.database_url)
        session_factory = async_sessionmaker(test_engine, expire_on_commit=False)
        try:
            async with session_factory() as db:
                patient = (
                    await db.execute(select(Patient).where(Patient.user_id == user_id))
                ).scalar_one()
                db.add_all(
                    [
                        RawBiomarkerLog(
                            patient_id=patient.user_id,
                            biomarker_abbr="HDL",
                            value=58.0,
                            unit="mg/dL",
                            measurement_method="lab",
                            measured_at=now,
                        ),
                        RawBiomarkerLog(
                            patient_id=patient.user_id,
                            biomarker_abbr="GLU",
                            value=92.0,
                            unit="mg/dL",
                            measurement_method="lab",
                            measured_at=now,
                        ),
                        RawBiomarkerLog(
                            patient_id=patient.user_id,
                            biomarker_abbr="RHR",
                            value=61.0,
                            unit="bpm",
                            measurement_method="wearable",
                            measured_at=now,
                        ),
                    ]
                )
                await db.commit()
                return await build_digital_twin_context(db, patient)
        finally:
            await test_engine.dispose()

    ctx = asyncio.run(seed_and_build())
    assert ctx.lab_anchors is not None
    assert ctx.lab_anchors.hdl == 58.0
    assert ctx.lab_anchors.fasting_glucose == 92.0
    assert ctx.wearables_summary is not None
    assert ctx.wearables_summary.resting_heart_rate_avg_14d == 61.0
