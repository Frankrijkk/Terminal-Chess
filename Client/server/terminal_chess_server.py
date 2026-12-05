import asyncio
import queue
import random
import time
from copy import deepcopy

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
        self.player_queue = [p for p in self.player_queue if p .websocket is not websocket]

    async def send_personal_message(self, message: str, websocket: WebSocket):
        try:
            await websocket.send_text(message)
        except (RuntimeError, WebSocketDisconnect):
            pass
    async def broadcast(self, message: str):
        for connection in self.active_connections:
            await connection.send_text(message)


def assign_points(player:Player,result:float,enemyelo):  # result: 1 - win, 0.5 - draw, 0 - loss
    with SessionLocal() as db:
        K=32 # a factor to tweak to assign more/fewer points
        E = 1/(1+10**((enemyelo-player.elo)/400))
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
                    cp = players[notturn].elo
                    assign_points(players[notturn],1,players[turn].elo)
                    assign_points(players[turn],0,cp)
                    await self.manager.send_personal_message(f"ff {turn} {players[notturn].elo}", players[notturn].websocket)
                    return
                if movestr == "DRAW?":
                    await self.manager.send_personal_message("DRAW?", players[notturn].websocket)
                    resp = await self.manager.inboxes[players[notturn].websocket].get()
                    if resp =="DRAW":
                        cp = self.player1.elo
                        assign_points(self.player1,0.5,self.player2.elo)
                        assign_points(self.player2,0.5,cp)
                        await self.manager.send_personal_message("DRAWED " + str(self.player1.elo), self.player1.websocket)
                        await self.manager.send_personal_message("DRAWED " + str(self.player2.elo), self.player2.websocket)
                        return
                    else:
                        if resp=="disconnect":
                            self.manager.inboxes[players[notturn].websocket].put_nowait(resp)
                        await self.manager.send_personal_message("NODRAW", players[turn].websocket)

                        continue
                if controllers[turn].proccess_input(movestr):
                    if self.board.is_checkmate():
                        winner = players[self.board.get_winner()]
                        loser = self.player1 if self.player2==winner else self.player2
                        cp = winner.elo
                        assign_points(winner,1,loser.elo)
                        assign_points(loser,0,cp)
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
                loser = players[e.message]
                winner = self.player1 if self.player2==loser else self.player2
                cp = winner.elo
                assign_points(winner,1,loser.elo)
                assign_points(loser,0,cp)
                await self.manager.send_personal_message("ff" + e.message+" " + str(winner.elo), winner.websocket)
                await self.manager.send_personal_message("ff" + e.message + " " + str(loser.elo), loser.websocket)
                return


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
            if player1.username != player2.username and elo_diff < (now-player1.waiting_since)//100 and elo_diff < (now - player2.waiting_since)//100:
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
async def websocket_endpoint(websocket: WebSocket,username:str = Depends(get_current_user),db:Session = Depends(get_db)):
    user = db.query(User).filter(User.username==username).first()
    db.close()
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

