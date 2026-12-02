from fastapi import Depends, APIRouter, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy.orm import Session
from .middleware import check_token
from .Database  import User, get_db

bearer = HTTPBearer()
rankingRouter = APIRouter()

class RankingEntry(BaseModel):
    model_config = {"from_attributes": True}
    username: str
    elo: int

def get_current_user(creds:HTTPAuthorizationCredentials = Depends(bearer))-> str:
    username = check_token(creds.credentials)
    if username is None:
        raise HTTPException(status_code=401,detail="Incorrect username or password")
    return username



@rankingRouter.get("/rankings",response_model=list[RankingEntry])
async def rankings(minelo:int | None=None,maxelo:int | None=None ,db:Session = Depends(get_db),username:str = Depends(get_current_user)):
    if minelo is None and maxelo is None:
        my_elo = db.query(User.elo).filter(User.username == username).scalar()
        if my_elo is None:
            raise HTTPException(status_code=404, detail="User not found")
        minelo, maxelo = my_elo - 400, my_elo + 400

    query = db.query(User.username, User.elo)
    if minelo is not None:
        query = query.filter(User.elo >= minelo)
    if maxelo is not None:
        query = query.filter(User.elo <= maxelo)
    return query.order_by(User.elo.desc()).all()



