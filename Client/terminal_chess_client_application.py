from websockets.sync.client import connect

from logic.Board import Board
from logic.Controller import Controller, ForfeitException, DrawException
from logic.MoveParser import MoveParser
from logic.logger import Logger
import requests

import websockets
class User:
    access_token= None
    refresh_token = None
    username = None
class TerminalChessClientApplication:
    def __init__(self):
        print()

    def handle_local_game(self):
        board = Board()
        board.seed_starting_board()
        moveparser = MoveParser()
        logger = Logger()
        whitecontroller = Controller (moveparser,board,"white",logger)
        blackcontroller = Controller (moveparser,board,"black",logger)
        self.play_local(whitecontroller,blackcontroller,board)


    def handle_bot_game(self):
        pass

    def handle_online_game(self,ip_port):
        uri = f"ws://{ip_port}/ws"
        board = Board()
        board.seed_starting_board()
        moveparser = MoveParser()
        logger = Logger()
        white_controller = Controller(moveparser,board,"white",logger)
        black_controller = Controller(moveparser,board,"black",logger)
        while True:
            try:
                with connect(uri,additional_headers={"Authorization":"Bearer "+User.access_token}) as websocket:

                    print("Searching for a game...")
                    data = websocket.recv()
                    if data.startswith("FOUND"):
                        print("Found Game!! Joining...")
                        print(f"playing against {data.split(" ")[1]}, {data.split(" ")[2]}elo")
                    data = websocket.recv()
                    if data == "WHITE":
                        print("Youre white")
                        you = white_controller
                        enemy = black_controller
                        color= "white"
                    elif data == "BLACK":
                        print("Youre black")
                        you = black_controller
                        enemy = white_controller
                        color = "black"
                    else:
                        print("Invalid color")
                        return
                    data = websocket.recv()
                    if data == "START":
                        print("Starting game")
                        if color == "black":
                            try:
                                print(board.get_board_string("black"))
                                print("WHITE's Turn...")
                                move = websocket.recv()
                                while move == "DRAW?":
                                    if input("Enemy is offering a draw (y/n)") == "y":
                                        websocket.send("DRAW")
                                        msg = websocket.recv()
                                        print("Game over\nDRAW")
                                        print("Your new elo:" + msg.split(" ")[1])
                                        return
                                    websocket.send("NODRAW")
                                    move = websocket.recv()
                                if move.startswith("ff"):
                                    print("Game forfeited")
                                    print(move.split(" ")[1] + " lost")
                                    print("You won")
                                    print("Your new elo:" + str(move.split(" ")[2]))
                                    return

                                enemy.proccess_input(move)
                            except ForfeitException as e:
                                websocket.send("ff")
                                print("Game forfeited")
                            except Exception as e:
                                print(f"Error:{e}")
                                return
                        while True:
                            try:

                                move = you.get_move()
                                print(f"sending move: {move}")
                                print(board.get_board_string(you.color))
                                websocket.send(move)

                                response = websocket.recv()
                                print(response)
                                if response.startswith("CHECKMATE"):
                                    print("Game over")
                                    print(response.split(" ")[1] + " won")
                                    return

                                enemymove = websocket.recv()
                                while enemymove == "DRAW?":
                                    if input("Enemy is offering a draw (y/n)") == "y":
                                        websocket.send("DRAW")
                                        msg = websocket.recv()
                                        print("Game over\nDRAW")
                                        print("Your new elo:" + msg.split(" ")[1])
                                        return
                                    websocket.send("NODRAW")
                                    enemymove = websocket.recv()

                                print(enemymove)
                                if enemymove.startswith("CHECKMATE"):
                                    print("Game over")
                                    print(enemymove.split(" ")[1] + " won")
                                    print("Your new elo:"+str(enemymove.split(" ")[2]))
                                    return
                                elif enemymove.startswith("ff"):
                                    print("Game forfeited")
                                    print(enemymove.split(" ")[1] + " lost")
                                    print("You won")
                                    print("Your new elo:" + str(enemymove.split(" ")[2]))
                                    return

                                elif enemymove.startswith("DRAWED"):
                                    #kochampookie
                                    print("Game over")
                                    print("DRAW")
                                    print("Your new elo:" + str(enemymove.split(" ")[1]))
                                    return

                                enemy.proccess_input(enemymove)

                            except DrawException as e:
                                websocket.send("DRAW?")
                                resp = websocket.recv()
                                if resp.startswith("DRAWED"):
                                    print("Game over")
                                    print("DRAW")
                                    print("Your new elo:" + str(resp.split(" ")[1]))
                                    return
                                else:
                                    continue
                            except ForfeitException as e:
                                print("Game forfeited")
                                websocket.send("ff")
                                return

            except websockets.exceptions.ConnectionClosed as e:
                print(f"Connection closed with  {e} ")
                return
            except websockets.exceptions.InvalidStatus as e:
                refresh = requests.post("http://" + ip_port + "/refresh",
                                        json={"username": User.username, "refresh_token": User.refresh_token})
                if refresh.status_code != 200:
                    print("Session expired, log in again")
                    return
                User.refresh_token = refresh.json()["refresh_token"]
                User.access_token = refresh.json()["access_token"]

                continue
            except Exception as e:
                print(f"An error occurred, couldn't connect")
                return


    def run(self):
        while True:
            print("Welcome to the terminal chess client application")
            inp = input("What would you like to do?\n1.start a new local game\n2.Continue a game\n3.play with a bot(To be implemented)\n4.connectto a server\n0.exit\n>")
            match inp:
                case "1":
                    self.handle_local_game()
                case "2":
                    self.load_game()
                case "3":
                    self.handle_bot_game()
                case "4":
                    self.handle_connect()
                case "0":
                    return
    def play_local(self,whitecontroller,blackcontroller,board,turn="white"):
        controllers = {"white": whitecontroller, "black": blackcontroller}
        while True:
            other = "black" if turn == "white" else "white"
            try:
                controllers[turn].get_move()
            except ForfeitException as e:
                print("Game forfeited")
                controllers[other].victory()
                return
            except DrawException as e:
                if input(f"{turn} is offering a draw (y/n) ").lower() == "y":
                    print("Game over\nDraw")
                    return
                continue
            if board.is_checkmate():
                controllers[board.get_winner()].victory()
                return
            turn = other
        board.get_winner()

    def load_game(self):
        inp = input("Enter your game's filename: ")
        try:
            with open("games/"+inp,"r") as f:
                f = f.read()
                board = Board()
                board.seed_starting_board()
                parser,logger,color = MoveParser(),Logger(),"white"
                for txt in f.split():
                    if not Controller(parser,board,color,logger).proccess_input(txt):
                        print(f"Save file broken at {txt}")
                        return
                    color = "black" if color == "white" else "white"
                    if board.is_checkmate():
                        print("Game is already over")
                        return
            whitecontroller = Controller (MoveParser(),board,"white",logger)
            blackcontroller = Controller (MoveParser(),board,"black",logger)

        except FileNotFoundError:
            print("File not found")
            return
        self.play_local(whitecontroller,blackcontroller,board,color)

    def handle_login(self,ip_port):
        username = input("enter your username: ")
        password = input("enter your password: ")
        body = {"username": username, "password": password}
        res = requests.post("http://" + ip_port + "/login", json=body)
        if not res.status_code == 200:
            print(res.json()["detail"],"try again")
            return
        access_token = res.json()["access_token"]
        refresh_token = res.json()["refresh_token"]
        User.username = username
        User.access_token = access_token
        User.refresh_token = refresh_token
        self.menu(ip_port,)


    def handle_register(self, ip_port):
        while True:
            username = input("enter your username  >")
            password = input("enter your password(maximum 70 characters)  >")
            body = {"username": username, "password": password}

            response = requests.post("http://" + ip_port + "/register", json=body)
            if response.status_code in (400,422):
                print(response.json()["detail"],"try again")
            if response.status_code == 200:
                print("Succesfully registered, log in now",200)
                break

    def menu(self,ip_port):
        while True:
            try:
                inp = input("What would you like to do?\n1. Play a game\n2. Look at rankings\n3. Disconnect\n>")
                match inp:
                    case "1":
                        self.handle_online_game(ip_port)
                    case "2":
                        self.get_rankings(ip_port)
                    case "3":
                        return
            except ConnectionError:
                print("Connection error")
                continue

    def handle_connect(self):
        ip_port = input("Enter the server's IP address and port in this format 'IP:PORT': ")
        while True:
            try:
                res = requests.get("http://" + ip_port + "/healthcheck")

                if not res.status_code == 200 and not res.json()["status"] == "OK":
                    print("server doesn't exist or doesn't respond")
                    return
                inp = input("What would you like to do?\n1. Login\n2. Register\n3. Exit\n>")
                match inp:
                    case "1":
                        self.handle_login(ip_port)
                    case "2":
                        self.handle_register(ip_port)
                    case "3":
                        return
            except requests.exceptions.ConnectionError:
                print("Connection error")
                return

    def get_rankings(self, ip_port):
        inp = input("Would you like to filter? (y/n)")
        if inp=="y":
            max = input("Enter the maximum elo of players you want to see: ")
            min = input("Enter the minimum elo of players you want to see: ")
            uri = "http://" + ip_port + "/rankings?minelo="+min+"&maxelo="+max
        else:
            uri = "http://" + ip_port + "/rankings"
        cookie = "Bearer "+User.access_token
        response = requests.get(uri,headers={"Authorization":cookie})
        if response.status_code == 401:
            refresh = requests.post("http://"+ip_port + "/refresh", json={"username": User.username, "refresh_token":User.refresh_token })
            if refresh.status_code != 200:
                print("Session expired, log in again")
                return

            User.refresh_token = refresh.json()["refresh_token"]
            User.access_token = refresh.json()["access_token"]
            cookie = "Bearer " + User.access_token
            response = requests.get(uri, headers={"Authorization":cookie})
            if not response.status_code == 200:
                print("Error, Try again")
                return
        print(response.json())




if __name__ == "__main__":
    app = TerminalChessClientApplication()
    app.run()