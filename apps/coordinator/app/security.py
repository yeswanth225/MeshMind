from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import uuid4
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session
from .config import settings
from .database import get_db
from .models import User, RevokedToken

passwords = PasswordHash.recommended()
bearer = HTTPBearer(auto_error=False)

def secret() -> str:
    if len(settings.jwt_secret) < 32:
        raise RuntimeError('JWT_SECRET must contain at least 32 characters')
    return settings.jwt_secret

def issue_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({'sub': user.id, 'jti': str(uuid4()), 'iat': now, 'exp': now + timedelta(hours=1)}, secret(), algorithm='HS256')

def auth_error() -> HTTPException:
    return HTTPException(401, detail='Invalid or expired authentication token', headers={'WWW-Authenticate': 'Bearer'})

def token_claims(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)], db: Annotated[Session, Depends(get_db)]) -> dict:
    if credentials is None:
        raise auth_error()
    try:
        claims = jwt.decode(credentials.credentials, secret(), algorithms=['HS256'], options={'require': ['sub', 'jti', 'exp']})
    except jwt.PyJWTError:
        raise auth_error()
    if db.get(RevokedToken, claims['jti']):
        raise auth_error()
    return claims

def current_user(claims: Annotated[dict, Depends(token_claims)], db: Annotated[Session, Depends(get_db)]) -> User:
    user = db.get(User, claims['sub'])
    if user is None:
        raise auth_error()
    return user
