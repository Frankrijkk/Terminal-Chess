from bcrypt import hashpw, gensalt
from fastapi import Depends
from sqlalchemy import Column, Integer, String, create_engine, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, Session
import os
from dotenv import load_dotenv
load_dotenv()

DATABASE_URL=os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL not found in environment")
engine = create_engine(DATABASE_URL)
print(f"Connecting to database: {DATABASE_URL.split('@')[1]}")

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()
class User(Base):
    __tablename__ = "users"
    id= Column(Integer,primary_key=True,index=True)
    username = Column(String,nullable=False,unique=True)
    password_hash = Column(String,nullable=False)
    elo = Column(Integer,nullable=False)

class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    id= Column(Integer,primary_key=True,index=True)
    user_id = Column(Integer,ForeignKey("users.id"),nullable=False)
    token_hash = Column(String,nullable=False,unique=True)

def init_db():
    Base.metadata.create_all(bind=engine)
    print("Database initialized")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()