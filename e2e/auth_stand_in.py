"""A stand-in for Supabase Auth in the end-to-end tests.

It signs the handlers in with a password of the tests' own, signs their tokens with
a key it makes at startup, and publishes the public half as Supabase does, so the
backend checks them as it checks Supabase's. It answers the browser's cross-origin
checks, since the dashboard calls it directly.
"""

import json
import sys
import time
from pathlib import Path
from uuid import uuid4

import jwt
import uvicorn
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

PASSWORD = "e2e-password"
KEY_ID = "e2e"
HANDLERS = Path(__file__).resolve().parent.parent / "data" / "handlers.json"
EMAILS = {h["email"] for h in json.loads(HANDLERS.read_text(encoding="utf-8"))}

key = ec.generate_private_key(ec.SECP256R1())
app = FastAPI(title="Supabase Auth stand-in")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


class Login(BaseModel):
    email: str
    password: str


@app.get("/auth/v1/.well-known/jwks.json")
def public_keys() -> dict:
    """The public key the tokens are signed with."""
    public = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(key.public_key()))
    return {"keys": [{**public, "kid": KEY_ID, "alg": "ES256", "use": "sig"}]}


@app.post("/auth/v1/token")
def sign_in(login: Login) -> dict:
    """Sign a handler in with the tests' password, as Supabase's password grant."""
    if login.email not in EMAILS or login.password != PASSWORD:
        raise HTTPException(400, "Invalid login credentials")
    now = int(time.time())
    user = {"id": str(uuid4()), "aud": "authenticated", "email": login.email}
    claims = {"sub": user["id"], "email": login.email, "aud": "authenticated"}
    token = jwt.encode(
        {**claims, "iat": now, "exp": now + 3600},
        key,
        algorithm="ES256",
        headers={"kid": KEY_ID},
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": 3600,
        "expires_at": now + 3600,
        "refresh_token": str(uuid4()),
        "user": user,
    }


@app.post("/auth/v1/logout")
def sign_out() -> Response:
    """Sign out, which the stand-in needs do nothing for."""
    return Response(status_code=204)


if __name__ == "__main__":
    uvicorn.run(app, port=int(sys.argv[1]))
