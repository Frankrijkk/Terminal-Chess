import secrets
from datetime import datetime,timedelta,timezone
import jwt
import os
from dotenv import load_dotenv
from .Database import RefreshToken,get_db,User
from bcrypt import hashpw, gensalt,checkpw
from sqlalchemy.orm import Session
import base64
load_dotenv()
SECRET_KEY:str = os.getenv("SECRET_KEY")
ALGORITHM:str = os.getenv("ALGORITHM")
ACCESS_TOKEN_EXPIRE_MINUTES:int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES"))

def create_access_token(user_id:int,username:str):
    to_encode:dict = {"sub":username,"user":user_id}
    iat= datetime.now(timezone.utc)
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"iat":iat,"exp":expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def create_refresh_token(user_id:int,db:Session):
    refresh_token_bytes:bytes = secrets.token_urlsafe(32).encode()
    hashed:bytes = hashpw(refresh_token_bytes,gensalt())
    refresh_token:RefreshToken|None = db.query(RefreshToken).filter(RefreshToken.user_id == user_id).first()
    if refresh_token:
        refresh_token.token_hash=hashed.decode()
    else:
        refresh_token=RefreshToken(user_id=user_id,token_hash=hashed.decode())
        db.add(refresh_token)
    try:
        db.commit()
        db.refresh(refresh_token)
        print(f"succesfully added refresh token({refresh_token_bytes.decode()}) for user {user_id}")
    except Exception as e:
        print(e)
        db.rollback()
        raise Exception("couldn't refresh token")

    return refresh_token_bytes.decode()

def check_token(access_token:str):
    try:
        decoded = jwt.decode(access_token,SECRET_KEY,algorithms=[ALGORITHM])
        username:str=decoded["sub"]
        return username
    except Exception as e:
        print(e)
        return None