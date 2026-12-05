# Terminal Chess

Chess in your terminal. Play a friend on the same computer, or play online with accounts, matchmaking and Elo ratings.

## Play

Install [uv](https://docs.astral.sh/uv/), then run:

```sh
mkdir games
uv run terminal_chess_client_application.py
```

Moves use standard notation: `e4`, `Nf3`, `exd5`, `O-O`, `e8=Q`. There's no check or checkmate: you win by taking the king. Type `:help` during a game for commands such as saving (to `games/`) or offering a draw.

To play online, choose option 4 and enter a server address such as `localhost:8080`. Connections aren't encrypted yet, so don't reuse a password from anywhere else.

## Host a server

Install Docker and create a `.env` file with two long random values (letters and digits only):

```
POSTGRES_PASSWORD=...
SECRET_KEY=...
```

Then start the server on port 8080:

```sh
docker compose up -d --build
```

## Tests

```sh
uv run pytest
```
