import asyncio
import queue
import random
import time

from fastapi import WebSocket, FastAPI, WebSocketDisconnect, Depends
from fastapi.security import HTTPBearer
from sqlalchemy.orm import Session

from logic.Board import Board
from logic.Controller import Controller, ForfeitException
from logic.MoveParser import MoveParser, InvalidMove
from logic.logger import Logger
from .auth import authRouter
from .rankings import rankingRouter, get_current_user
from .Database import init_db, User, get_db, SessionLocal


class Player:
    def __init__(self,username:str,elo:int,websocket):
        self.username = username
        self.elo = elo
        self.websocket = websocket
        self.waiting_since= time.time_ns()// 1_000_000


class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []
        self.player_queue: list[Player]= []
        self.inboxes: dict[WebSocket, asyncio.Queue] = {}
    async def connect(self, websocket: WebSocket,user:User):

        await websocket.accept()
        self.active_connections.append(websocket)
        self.inboxes[websocket] = asyncio.Queue()
        player = Player(user.username,user.elo,websocket)
        self.player_queue.append(player)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
        self.player_queue = [p for p in self.player_queue if p is not websocket]

    async def send_personal_message(self, message: str, websocket: WebSocket):
        await websocket.send_text(message)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            await connection.send_text(message)


def assign_points(player:Player,result:float,enemy:Player):  # result: 1 - win, 0.5 - draw, 0 - loss
    with SessionLocal() as db:
        K=32 # a factor to tweak to assign more/fewer points
        E = 1/(1+10**((enemy.elo-player.elo)/400))
        new_elo = round(player.elo+K*(result-E))
        player.elo = new_elo
        user = db.query(User).filter(User.username==player.username).first()
        user.elo = new_elo
        db.commit()

class Game:
    def __init__(self,player1:Player,player2:Player,manager:ConnectionManager):
        self.board:Board = Board()
        self.board.seed_starting_board()
        self.player1 = player1
        self.player2 = player2
        self.manager = manager
        self.winner = None

    async def play(self):
        await self.manager.send_personal_message("FOUND "+self.player2.username+ " "+str(self.player2.elo),self.player1.websocket)
        await self.manager.send_personal_message("FOUND "+self.player1.username+ " "+str(self.player1.elo),self.player2.websocket)
        move_parser = MoveParser()
        logger = Logger()

        white_controller = Controller(move_parser,self.board,"white",logger)
        black_controller = Controller(move_parser,self.board,"black",logger)
        if random.choice([True, False]):
            await self.manager.send_personal_message("WHITE",self.player1.websocket)
            await self.manager.send_personal_message("BLACK",self.player2.websocket)
            white = self.player1
            black = self.player2
        else:
            await self.manager.send_personal_message("BLACK",self.player1.websocket)
            await self.manager.send_personal_message("WHITE",self.player2.websocket)
            white = self.player2
            black = self.player1
        await self.manager.send_personal_message("START", white.websocket)
        await self.manager.send_personal_message("START", black.websocket)
        players = {"white":white,"black":black}
        controllers = {"white":white_controller,"black":black_controller}
        turn = "white"
        notturn = "black"
        while True:
            try:
                movestr= (await self.manager.inboxes[players[turn].websocket].get()).strip()
                if (movestr.startswith(":")):
                    continue
                if movestr == "disconnect" :
                    await self.manager.send_personal_message(f"ff {turn}", players[notturn].websocket)
                    return
                if controllers[turn].proccess_input(movestr):
                    if self.board.is_checkmate():
                        winner = players[self.board.get_winner()]
                        loser = self.player1 if self.player2==winner else self.player2
                        assign_points(winner,1,loser)
                        assign_points(loser,0,winner)
                        await self.manager.send_personal_message("CHECKMATE " + self.board.get_winner()+" "+ str(players[notturn].elo), players[notturn].websocket)
                        await self.manager.send_personal_message("CHECKMATE " + self.board.get_winner()+" "+str(players[turn].elo), players[turn].websocket)

                        return
                    await self.manager.send_personal_message("CORRECT", players[turn].websocket)
                    await self.manager.send_personal_message(movestr, players[notturn].websocket)
                    turn = "black" if turn == "white" else "white"
                    notturn = "black" if notturn == "white" else "white"
                else:
                    await self.manager.send_personal_message("INCORRECT", players[turn].websocket)


            except queue.Empty:
                continue
            except InvalidMove as e:
                await self.manager.send_personal_message(e.message, players[turn].websocket)
            except ForfeitException as e:
                await self.manager.send_personal_message("ff" + e.message, players[turn].websocket)
                await self.manager.send_personal_message("ff" + e.message, players[notturn].websocket)
                return
            except RuntimeError as e:
                try:
                    await self.manager.send_personal_message("ff white",  players[turn].websocket)
                except:
                    await self.manager.send_personal_message("ff black",  players[notturn].websocket)

manager = ConnectionManager()

app = FastAPI()
app.include_router(authRouter)
app.include_router(rankingRouter)

async def matchmaker():
    while True:
        if len(manager.player_queue)>=2:
            player1, player2 = random.sample(manager.player_queue,2)
            now = time.time_ns()//1000000
            elo_diff = abs(player1.elo-player2.elo)
            if elo_diff < (now-player1.waiting_since)//100 and elo_diff < (now - player2.waiting_since)//100:
                manager.player_queue.remove(player1)
                manager.player_queue.remove(player2)
                game = Game(player1,player2,manager)
                print(f"starting game for {player1.username} and {player2.username}")
                asyncio.create_task(game.play())
        await asyncio.sleep(1)







@app.on_event("startup")
async def startup_event():
    init_db()
    asyncio.create_task(matchmaker())
bearer = HTTPBearer()
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket,username:str = Depends(get_current_user),db = Depends(get_db)):
    user = db.query(User).filter(User.username==username).first()
    await manager.connect(websocket,user)

    try:
        while True:
            data = await websocket.receive_text()
            print("recieved:" + data)
            await manager.inboxes[websocket].put(data)
    except WebSocketDisconnect:
        manager.inboxes[websocket].put_nowait("disconnect")
        manager.disconnect(websocket)

@app.get("/healthcheck")
async def healthcheck():
    return {"status": "ok"}

