import asyncio
import queue
import random


from fastapi import WebSocket, FastAPI, WebSocketDisconnect
from logic.Board import Board
from logic.Controller import Controller, ForfeitException
from logic.MoveParser import MoveParser, InvalidMove
from logic.logger import Logger
from .auth import authRouter
from .rankings import rankingRouter
from .Database import init_db


class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []
        self.player_queue: asyncio.Queue = asyncio.Queue()
        self.inboxes: dict[WebSocket, asyncio.Queue] = {}
    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        self.inboxes[websocket] = asyncio.Queue()
        await self.player_queue.put(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def send_personal_message(self, message: str, websocket: WebSocket):
        await websocket.send_text(message)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            await connection.send_text(message)

class Game:
    def __init__(self,player1,player2,manager:ConnectionManager):
        self.board:Board = Board()
        self.board.seed_starting_board()
        self.player1 = player1
        self.player2 = player2
        self.manager = manager
        self.winner = None

    async def play(self):
        await self.manager.send_personal_message("FOUND",self.player1)
        await self.manager.send_personal_message("FOUND",self.player2)
        move_parser = MoveParser()
        logger = Logger()

        white_controller = Controller(move_parser,self.board,"white",logger)
        black_controller = Controller(move_parser,self.board,"black",logger)
        if random.choice([True, False]):
            await self.manager.send_personal_message("WHITE",self.player1)
            await self.manager.send_personal_message("BLACK",self.player2)
            white = self.player1
            black = self.player2
        else:
            await self.manager.send_personal_message("BLACK",self.player1)
            await self.manager.send_personal_message("WHITE",self.player2)
            white = self.player2
            black = self.player1
        await self.manager.send_personal_message("START", white)
        await self.manager.send_personal_message("START", black)
        players = {"white":white,"black":black}
        controllers = {"white":white_controller,"black":black_controller}
        turn = "white"
        notturn = "black"
        while True:
            try:
                movestr= (await self.manager.inboxes[players[turn]].get()).strip()
                if (movestr.startswith(":")):
                    continue
                if movestr == "disconnect":
                    await self.manager.send_personal_message(f"ff {turn}", players[notturn])
                    return
                if controllers[turn].proccess_input(movestr):
                    if self.board.is_checkmate():
                        await self.manager.send_personal_message("CHECKMATE " + self.board.get_winner(), players[notturn])
                        await self.manager.send_personal_message("CHECKMATE " + self.board.get_winner(), players[turn])
                        return
                    await self.manager.send_personal_message("CORRECT", players[turn])
                    await self.manager.send_personal_message(movestr, players[notturn])
                    turn = "black" if turn == "white" else "white"
                    notturn = "black" if notturn == "white" else "white"
                else:
                    await self.manager.send_personal_message("INCORRECT", players[turn])


            except queue.Empty:
                continue
            except InvalidMove as e:
                await self.manager.send_personal_message(e.message, white)
            except ForfeitException as e:
                await self.manager.send_personal_message("ff" + e.message, white)
                await self.manager.send_personal_message("ff" + e.message, black)
                return
            except RuntimeError as e:
                try:
                    await self.manager.send_personal_message("ff white", white)
                except:
                    await self.manager.send_personal_message("ff black", black)

manager = ConnectionManager()

app = FastAPI()
app.include_router(authRouter)
app.include_router(rankingRouter)

async def matchmaker():
    while True:
        player1 = await manager.player_queue.get()
        player2 = await manager.player_queue.get()

        game = Game(player1, player2, manager)
        print(f"starting game for {player1} and {player2}")
        asyncio.create_task(game.play())


@app.on_event("startup")
async def startup_event():
    init_db()
    asyncio.create_task(matchmaker())


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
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

