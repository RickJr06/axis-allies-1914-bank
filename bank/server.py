"""The web server: turns HTTP requests into calls on the store, and answers in JSON.

Phones ask "anything newer than revision N?" every couple of seconds. Usually the
answer is an empty 204. That's simpler than a permanent connection and recovers by
itself when a phone locks, loses signal, or the server restarts.
"""

import gzip
import io
import os
import re
import secrets
from pathlib import Path

import segno
from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.middleware.proxy_fix import ProxyFix

from . import board, engine
from .engine import RuleError
from .store import CODE, NoSuchGame, NotAllowed, Store

HERE = Path(__file__).parent
EVENT_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")


def signing_key(folder):
    """From the environment when hosted. On your own computer, made once and kept in data/."""
    if os.environ.get("SIGNING_KEY"):
        return os.environ["SIGNING_KEY"]
    path = Path(folder) / "signing.key"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8")


def create_app(folder=None, key=None):
    folder = folder or os.environ.get("DATA_DIR") or HERE.parent / "data"
    store = Store(folder, key or signing_key(folder))
    app = Flask(__name__, static_folder=str(HERE / "static"), static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1)  # Render ends HTTPS for us
    app.store = store

    def body():
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    def me(game):
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        player = game.player_for(token)
        if player is None:
            raise NotAllowed("You're watching this game. Join it to make entries.")
        return player

    def snapshot(game, have=0, tail=None):
        """The game, sending only the events the phone hasn't got yet."""
        if have and not (have <= len(game.events) and game.events[have - 1]["id"] == tail):
            have = 0                            # its copy went a different way: send it all
        save = game.save()
        return {**save, "events": game.events[have:], "from": have,
                "sig": store.sign(save), "state": engine.view(game.state)}

    def since():
        return request.args.get("have", 0, int), request.args.get("tail")

    # ---- pages

    @app.get("/")
    @app.get("/g/<code>")
    def page(code=None):
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/healthz")
    def healthz():
        return "ok"

    @app.get("/api/board")
    def get_board():
        return jsonify(board.as_json())

    @app.get("/api/games/<code>/qr.svg")
    def qr(code):
        if not CODE.match(code):
            raise NoSuchGame
        out = io.BytesIO()
        segno.make(f"{request.host_url}g/{code}", error="m").save(
            out, kind="svg", scale=8, border=2, dark="#16211c", light="#ffffff")
        return Response(out.getvalue(), mimetype="image/svg+xml")

    # ---- games

    @app.post("/api/games")
    def create():
        data = body()
        with store.lock:
            game = store.create(data)
            player, token = game.join(data.get("name"))
            store.keep(game)
            return jsonify(game=snapshot(game), token=token, you=player["id"])

    @app.get("/api/games/<code>")
    def poll(code):
        with store.lock:
            game = store.get(code)
            rev = request.args.get("rev", -1, int)
            if rev == game.rev:
                return "", 204
            if rev > game.rev:
                return jsonify(error="Your copy is newer than the bank's.", newer=True), 409
            return jsonify(game=snapshot(game, *since()))

    @app.post("/api/restore")
    def restore():
        data = body()
        with store.lock:
            return jsonify(game=snapshot(store.restore(data.get("save"), data.get("sig"))))

    @app.post("/api/games/<code>/join")
    def join(code):
        with store.lock:
            game = store.get(code)
            player, token = game.join(body().get("name"))
            store.keep(game)
            return jsonify(game=snapshot(game), token=token, you=player["id"])

    @app.post("/api/games/<code>/seats")
    def seats(code):
        data = body()
        with store.lock:
            game = store.get(code)
            player, target = me(game), data.get("player")
            if data.get("do") == "seat":
                game.seat(player, data.get("power"), target)
            elif data.get("do") == "banker":
                game.set_banker(player, target, data.get("on"))
            elif data.get("do") == "remove":
                game.remove(player, target)
            else:
                raise RuleError("Choose what to change.")
            store.keep(game)
            return jsonify(game=snapshot(game, *since()))

    @app.post("/api/games/<code>/entries")
    def entries(code):
        data = body()
        if not EVENT_ID.match(str(data.get("id", ""))):
            raise RuleError("That entry has no id.")
        with store.lock:
            game = store.get(code)
            lines = game.act(me(game), data["id"], data.get("type"), data)
            store.keep(game)
            return jsonify(game=snapshot(game, *since()), wrote=lines)

    # ---- errors and headers

    @app.errorhandler(RuleError)
    def rule_error(e):
        return jsonify(error=str(e)), 422

    @app.errorhandler(NotAllowed)
    def not_allowed(e):
        return jsonify(error=str(e)), 403

    @app.errorhandler(NoSuchGame)
    def no_such_game(e):
        return jsonify(error="No game with that code.", missing=True), 404

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            if (response.is_json and response.content_length > 1000
                    and "gzip" in request.headers.get("Accept-Encoding", "")):
                response.set_data(gzip.compress(response.get_data(), 5))    # about a tenth the size
                response.headers["Content-Encoding"] = "gzip"
                response.headers["Vary"] = "Accept-Encoding"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response

    return app


# Render's proxy adds a header saying the visitor came over HTTPS. Waitress throws that
# header away unless told not to, and then the QR code would say http.
WAITRESS = {"threads": 8, "clear_untrusted_proxy_headers": False}


def main():
    from waitress import serve      # same server on Windows and on Render
    port = int(os.environ.get("PORT", 1914))
    print(f"War Bank is open at http://localhost:{port}")
    serve(create_app(), host="0.0.0.0", port=port, **WAITRESS)


if __name__ == "__main__":
    main()
