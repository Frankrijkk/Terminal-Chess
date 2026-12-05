from fastapi import Depends,HTTPException,APIRouter
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from bcrypt import hashpw,gensalt,checkpw

from .middleware import create_access_token, create_refresh_token
from .Database  import get_db,User,RefreshToken
import base64
from pydantic import BaseModel, Field, field_validator
from dotenv import load_dotenv
import os
authRouter = APIRouter()

load_dotenv()
ACCESS_TOKEN_EXPIRE_MINUTES = os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES")

class LoginRequest(BaseModel):
    username:str
    password:str = Field(min_length=1,max_length=70)

    @field_validator("password")
    @classmethod
    def fits_bcrypt(cls, value):
        if len(value.encode()) > 72:
            raise ValueError("Password is too long")
        return value

class AuthResponse(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int
class RefreshRequest(BaseModel):
    username:str
    refresh_token:str


@authRouter.post("/register")
async def register(login_data:LoginRequest,db:Session = Depends(get_db)):
    hashed_password = hashpw(login_data.password.encode(),gensalt())
    new_user = User(username=login_data.username,password_hash=hashed_password.decode(),elo=800)
    db.add(new_user)
    try:
        db.commit()
        db.refresh(new_user)
    except Exception as e:
        db.rollback()
        print(f"Error: {e}")
        raise HTTPException(status_code=400,detail="User_already_exists")
    return None
@authRouter.post("/login",response_model=AuthResponse)
async def login(login_data:LoginRequest,db:Session = Depends(get_db)):
    user:User|None = db.query(User).filter(User.username==login_data.username).first()
    if user is None or not checkpw(login_data.password.encode(),user.password_hash.encode()):
        raise HTTPException(status_code=401,detail="Incorrect username or password")

    access_token = create_access_token(user_id=user.id,username=user.username)
    try:
        refresh_token=create_refresh_token(user_id=int(user.id),db=db)
    except Exception as e:
        print(e)
        raise HTTPException(status_code=400,detail="Couldnt create refresh token")
    return AuthResponse(access_token=access_token,refresh_token=refresh_token,expires_in=int(ACCESS_TOKEN_EXPIRE_MINUTES))
@authRouter.post("/logout")
async def logout(refresh_request:RefreshRequest,db:Session=Depends(get_db)):
    username = refresh_request.username
    refresh_token = refresh_request.refresh_token
    try:
        user:User|None = db.query(User).filter(User.username==username).first()
        if user is None:
            print(f"User {username} not found in db")
            raise HTTPException(status_code=401,detail="Incorrect username")
        uid=user.id
        token_from_db:RefreshToken|None = db.query(RefreshToken).filter(RefreshToken.user_id==uid).first()
        if token_from_db is None:
            print(f"username {user.username} doesn't have a refresh token")
            raise HTTPException(status_code=401,detail="Refresh token not found")
        if checkpw(refresh_token.strip().encode(),token_from_db.token_hash.strip().encode()):
            #print(f"succesfully deleted refresh token {refresh_token} for user {username}")
            db.delete(token_from_db)
            db.commit()
        else:
            #print(f"incorrect refresh token({refresh_token}.) for user {user.username}")
            raise HTTPException(status_code=401, detail="Refresh token not found")
    except HTTPException as e:
        raise e
    except Exception as e:
        print(e)
        raise HTTPException(status_code=400,detail="Couldnt create refresh token")

@authRouter.post("/refresh",response_model=AuthResponse)
async def refresh(refresh_request:RefreshRequest,db:Session=Depends(get_db)):
    username = refresh_request.username
    refresh_token = refresh_request.refresh_token
    try:
        user:User|None = db.query(User).filter(User.username==username).first()
        if user is None:
            print(f"User {username} not found in db")
            raise HTTPException(status_code=401,detail="Incorrect username")
        uid=user.id
        token_from_db:RefreshToken|None = db.query(RefreshToken).filter(RefreshToken.user_id==uid).first()
        if token_from_db is None:
            print(f"username {user.username} doesn't have a refresh token")
            raise HTTPException(status_code=401,detail="Refresh token not found")
        if checkpw(refresh_token.encode(),token_from_db.token_hash.encode()):
            access_token:str=create_access_token(user_id=user.id,username=user.username)
            refresh_token=create_refresh_token(user_id=int(user.id),db=db)
            db.commit()
            return AuthResponse(access_token=access_token,refresh_token=refresh_token,expires_in=int(ACCESS_TOKEN_EXPIRE_MINUTES))
        else:
            print("incorrect refresh token")
            raise HTTPException(status_code=401,detail="Refresh token not found")
    except HTTPException as e:
        raise e
    except Exception as e:
        print(e)
        raise HTTPException(status_code=400,detail="Couldnt create refresh token")


