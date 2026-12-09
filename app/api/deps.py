# The following file was generated with the assistance of VT ARC LLM: GLM-5.3-thinking-high.
# Shared FastAPI dependencies: token claim verification and current user / patient / physician lookups.

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_db
from app.core.security import verify_auth0_token
from app.models.users import Patient, Physician, RoleEnum, User


def verified_identity(token_payload: dict[str, object]) -> tuple[str, str]:
    """
    Validate the token claims and return the verified Auth0 (issuer, subject).

    The issuer must match the configured Auth0 tenant; these values are the
    only trusted source for linking a MeSquared account to an Auth0 identity.
    """
    subject = token_payload.get("sub")
    issuer = token_payload.get("iss")
    expected_issuer = f"https://{settings.auth0_domain}/"

    if (
        not isinstance(subject, str)
        or not subject
        or not isinstance(issuer, str)
        or issuer != expected_issuer
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return issuer, subject


async def get_current_user(
    token_payload: dict[str, object] = Depends(verify_auth0_token),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Resolve the verified Auth0 issuer and subject to a MeSquared user record.
    """
    issuer, subject = verified_identity(token_payload)

    statement = select(User).where(
        User.auth0_issuer == issuer,
        User.auth0_subject == subject,
    )
    result = await db.execute(statement)
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No MeSquared account is linked to this Auth0 identity.",
        )

    return user

# Todo: Verify get_current_patient works
async def get_current_patient(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Patient:
    if user.role != RoleEnum.patient:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A patient account is required.",
        )

    result = await db.execute(select(Patient).where(Patient.user_id == user.id))
    patient = result.scalar_one_or_none()
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient profile not found.",
        )
    return patient


# Todo: Verify get_current_physician works
async def get_current_physician(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Physician:
    if user.role != RoleEnum.physician:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A physician account is required.",
        )

    result = await db.execute(select(Physician).where(Physician.user_id == user.id))
    physician = result.scalar_one_or_none()
    if physician is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Physician profile not found.",
        )
    return physician
