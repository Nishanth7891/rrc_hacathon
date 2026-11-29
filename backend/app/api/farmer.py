"""
Kisan Voice — farmer profile API router.
GET  /farmer/{phone}  → fetch profile
DELETE /farmer/{phone} → delete all farmer data (GDPR)
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.services import farmer_service

router = APIRouter()


@router.get("/{phone}")
async def get_farmer(phone: str) -> dict:
    result = await farmer_service.get_profile(phone)
    if not result.ok:
        raise HTTPException(status_code=500, detail="Database error")
    if result.data is None:
        raise HTTPException(status_code=404, detail="Farmer not found")
    return result.data


@router.delete("/{phone}")
async def delete_farmer(phone: str) -> dict:
    result = await farmer_service.delete_profile(phone)
    if not result.ok:
        raise HTTPException(status_code=500, detail="Database error")
    return {"deleted": True, "phone": phone}
