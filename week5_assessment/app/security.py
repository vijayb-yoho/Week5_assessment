import hashlib
import secrets
from fastapi import Header, HTTPException, Depends
from app.config import Settings, get_settings

def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()

async def verify_api_key(x_api_key: str | None = Header(default=None, alias="x-api-key"),
                         settings: Settings = Depends(get_settings)) -> str:
    if not x_api_key:
        raise HTTPException(status_code=401, detail="API key is required.")
    valid_keys = [x.strip() for x in settings.api_keys.split(",") if x.strip()]
    if not any(secrets.compare_digest(x_api_key, candidate) for candidate in valid_keys):
        raise HTTPException(status_code=403, detail="Invalid API key.")
    return hash_key(x_api_key)
