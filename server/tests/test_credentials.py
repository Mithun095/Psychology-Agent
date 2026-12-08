"""Clinician applications: certificate upload, admin review (view / approve / reject),
password change, and guest sign-in being off."""
import pytest
from bson import ObjectId
from fastapi import HTTPException

from app.services import credentials as cred, admin as admin_svc, auth as auth_svc
from app.utils.security import get_password_hash

pytestmark = pytest.mark.anyio

PDF = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


async def _pro(db, verified=False):
    return str((await db["users"].insert_one({"username": f"p{ObjectId()}", "role": "professional",
                                               "is_professional": True, "is_verified": verified})).inserted_id)


def test_sniff_accepts_only_pdf_png_jpeg():
    assert cred.sniff(PDF) == "application/pdf" and cred.sniff(PNG) == "image/png"
    assert cred.sniff(b"\xff\xd8\xff\xe0rest") == "image/jpeg"
    for bad in (b"<svg onload=alert(1)>", b"<html>", b"GIF89a", b"MZ\x90\x00"):
        assert cred.sniff(bad) is None


async def test_upload_review_and_approve(db):
    pid = await _pro(db)
    mine = await cred.save(pid, "cert<script>.pdf", PDF, "M.Phil Clinical Psychology", "RCI A12345")
    assert mine["status"] == "pending" and mine["credential"]["content_type"] == "application/pdf"
    assert "<" not in mine["credential"]["filename"]  # filename sanitised
    [listed] = await admin_svc.list_professionals(False)
    assert listed["credential"]["license_number"] == "RCI A12345" and "data" not in listed["credential"]
    f = await cred.file_for_admin(pid)
    assert f["data"] == PDF
    await admin_svc.set_professional_verified(pid, True)
    assert (await cred.mine(pid))["status"] == "approved"


async def test_reject_then_resubmit(db):
    pid = await _pro(db)
    await cred.save(pid, "c.png", PNG, "MA Psychology", "RCI 777")
    await admin_svc.reject_application(pid, "Certificate is blurry, please upload a clearer scan.")
    mine = await cred.mine(pid)
    assert mine["status"] == "rejected" and "blurry" in mine["rejection_reason"]
    await cred.save(pid, "c2.pdf", PDF, "MA Psychology", "RCI 777")
    mine = await cred.mine(pid)
    assert mine["status"] == "pending" and mine["rejection_reason"] is None


async def test_bad_uploads_are_refused(db):
    pid = await _pro(db)
    for data, code in ((b"<svg/>", 415), (b"", 422), (b"%PDF-" + b"0" * (cred.MAX_BYTES + 1), 413)):
        with pytest.raises(HTTPException) as e:
            await cred.save(pid, "x", data, "MA Psychology", "RCI 1")
        assert e.value.status_code == code
    with pytest.raises(HTTPException):
        await cred.save(pid, "x.pdf", PDF, "M", "RCI 1")  # qualification too short


async def test_change_password(db):
    uid = str((await db["users"].insert_one({"username": "cp", "role": "user",
                                              "hashed_password": get_password_hash("old-sample-pass-1")})).inserted_id)
    with pytest.raises(HTTPException):
        await auth_svc.change_password(uid, "wrong-one", "a-much-better-passphrase")
    await auth_svc.change_password(uid, "old-sample-pass-1", "a-much-better-passphrase")
    from app.utils.security import verify_password
    doc = await db["users"].find_one({"_id": ObjectId(uid)})
    assert verify_password("a-much-better-passphrase", doc["hashed_password"])


async def test_password_change_signs_out_older_tokens(db):
    import time
    from jose import jwt
    from app.config import settings
    from app.api.deps import _verify_token
    uid = str((await db["users"].insert_one({"username": "cp2", "role": "user",
                                              "hashed_password": get_password_hash("old-sample-pass-1")})).inserted_id)
    old = jwt.encode({"user_id": uid, "iat": int(time.time()) - 60, "exp": int(time.time()) + 3600},
                     settings.JWT_SECRET, algorithm=settings.ALGORITHM)  # e.g. a stolen session
    assert (await _verify_token(old))["id"] == uid
    fresh = await auth_svc.change_password(uid, "old-sample-pass-1", "a-much-better-passphrase")
    with pytest.raises(HTTPException) as e:
        await _verify_token(old)
    assert e.value.status_code == 401
    assert (await _verify_token(fresh))["id"] == uid  # the device that changed it stays in
