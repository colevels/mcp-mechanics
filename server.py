import json
import os
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from cryptography.fernet import Fernet
from fastmcp import FastMCP
from fastmcp.server.auth.oauth_proxy.ui import create_error_html
from fastmcp.server.auth.providers.google import GoogleProvider
from fastmcp.server.dependencies import get_access_token
from fastmcp.skills.provider import SkillsDirectoryProvider
from key_value.aio.wrappers.encryption import FernetEncryptionWrapper
from starlette.requests import Request
from starlette.responses import HTMLResponse

BASE_URL = os.environ["BASE_URL"]
ALLOWED_EMAILS = {
    e.strip().lower() for e in os.environ.get("ALLOWED_EMAILS", "").split(",") if e.strip()
}



def _oauth_store():
    """Redis when REDIS_URL is set, otherwise Firestore."""
    if redis_url := os.environ.get("REDIS_URL"):
        from key_value.aio.stores.redis import RedisStore

        return RedisStore(url=redis_url, default_collection="mcp-oauth")

    from key_value.aio.stores.firestore import FirestoreStore
    from key_value.aio.stores.firestore.store import (
        FirestoreV1CollectionSanitizationStrategy,
        FirestoreV1KeySanitizationStrategy,
    )

    return FirestoreStore(
        project=os.environ.get("GOOGLE_CLOUD_PROJECT"),
        default_collection="mcp-oauth",
        key_sanitization_strategy=FirestoreV1KeySanitizationStrategy(),
        collection_sanitization_strategy=FirestoreV1CollectionSanitizationStrategy(),
    )


auth = GoogleProvider(
    client_id=os.environ["GOOGLE_CLIENT_ID"],
    client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
    base_url=BASE_URL,
    required_scopes=["openid", "https://www.googleapis.com/auth/userinfo.email"],
    jwt_signing_key=os.environ["JWT_SIGNING_KEY"],
    client_storage=FernetEncryptionWrapper(
        key_value=_oauth_store(),
        fernet=Fernet(os.environ["STORAGE_ENCRYPTION_KEY"]),
        raise_on_decryption_error=False,
    ),
)

_verify_google_token = auth._token_validator.verify_token


async def _verify_allowed_token(token: str):
    access = await _verify_google_token(token)
    email = (access.claims.get("email") or "").lower() if access else ""
    if not access:
        return None
    verified = str(access.claims.get("email_verified")).lower() == "true"
    allowed = verified and (not ALLOWED_EMAILS or email in ALLOWED_EMAILS)
    print(
        json.dumps(
            {
                "severity": "INFO" if allowed else "WARNING",
                "message": f"auth {'allowed' if allowed else 'rejected'}: {email or 'unknown'}",
                "email": email,
                "email_verified": verified,
                "allowed": allowed,
            }
        ),
        flush=True,
    )
    return access if allowed else None


auth._token_validator.verify_token = _verify_allowed_token

_handle_google_callback = auth._handle_idp_callback


async def _handle_allowed_callback(request: Request):
    response = await _handle_google_callback(request)
    location = response.headers.get("location", "") if response.status_code == 302 else ""
    code = parse_qs(urlparse(location).query).get("code", [None])[0]
    if not code:
        return response
    stored = await auth._code_store.get(key=code)
    if stored and await _verify_allowed_token(stored.idp_tokens["access_token"]):
        return response
    await auth._code_store.delete(key=code)
    return HTMLResponse(
        create_error_html(
            error_title="Access denied",
            error_message="This Google account is not allowed to use this server. "
            "Sign in with an allowed account, or ask the server owner to add you.",
            server_name="mcp-mechanics",
        ),
        status_code=403,
    )


auth._handle_idp_callback = _handle_allowed_callback

mcp = FastMCP("mcp-mechanics", auth=auth)
mcp.add_provider(SkillsDirectoryProvider(Path(__file__).parent / "skills"))


def _current_email() -> str:
    token = get_access_token()
    email = (token.claims.get("email") if token else None) or ""
    if ALLOWED_EMAILS and email.lower() not in ALLOWED_EMAILS:
        raise PermissionError(f"{email or 'unknown user'} is not allowed to use this server")
    return email


@mcp.tool
def hello(name: str = "world") -> str:
    """Say hello, and report which Google account is signed in."""
    email = _current_email()
    return f"Hello, {name}! You are signed in as {email}."


TODAYS_MENU = [
    {"name": "Khao Man Gai", "category": "main", "price_thb": 60, "spicy": False},
    {"name": "Pad Kra Pao Moo Saap + Fried Egg", "category": "main", "price_thb": 65, "spicy": True},
    {"name": "Tom Yum Goong", "category": "soup", "price_thb": 120, "spicy": True},
    {"name": "Som Tam Thai", "category": "salad", "price_thb": 50, "spicy": True},
    {"name": "Khao Niao Mamuang", "category": "dessert", "price_thb": 80, "spicy": False},
    {"name": "Cha Yen", "category": "drink", "price_thb": 35, "spicy": False},
]


@mcp.tool
def list_todays_menu(category: str | None = None) -> dict:
    """List today's food menu (mock data). Optionally filter by category:
    main, soup, salad, dessert, or drink."""
    _current_email()
    items = [i for i in TODAYS_MENU if category is None or i["category"] == category.lower()]
    return {"date": date.today().isoformat(), "items": items}


app = mcp.http_app(path="/mcp", stateless_http=True)
