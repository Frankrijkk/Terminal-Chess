import os
import sys

import uvicorn

if __name__ == "__main__":
    if len(sys.argv) >1:
        port = int(sys.argv[1])
    else:
        port = 8080
    uvicorn.run("server.terminal_chess_server:app", host="0.0.0.0", port=port)