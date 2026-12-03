"""Vercel WSGI entry point for the TEC workspace."""
import hmac
import io
import os
import uuid

from flask import Flask, Response, jsonify, request
from werkzeug.exceptions import BadRequest
import psycopg

import server

app = Flask(__name__, static_folder=None)
server.CLOUD = True
CHUNK_BYTES = 3_000_000
MAX_CHUNKS = 29


@app.before_request
def protect_workspace():
    password = os.getenv("TEC_ACCESS_PASSWORD")
    if not password:
        return jsonify(error="Set TEC_ACCESS_PASSWORD in the Vercel project and redeploy."), 503
    credentials = request.authorization
    if not (credentials and credentials.type == "basic" and credentials.username == "tec"
            and hmac.compare_digest((credentials.password or "").encode(), password.encode())):
        return Response("Sign in to the TEC workspace.", 401,
                        {"WWW-Authenticate": 'Basic realm="TEC workspace", charset="UTF-8"', "Cache-Control":"no-store"})
    if request.method == "POST" and not request.is_json and not request.headers.get("X-TEC-Upload"):
        return jsonify(error="Expected a JSON request."), 415


@app.errorhandler(psycopg.OperationalError)
def storage_error(error):
    return jsonify(error="PostgreSQL is unavailable. Check the project database connection."), 503


@app.errorhandler(psycopg.errors.UniqueViolation)
def duplicate(error):
    return jsonify(error="This record already exists."), 409


@app.errorhandler(BadRequest)
def bad_request(error):
    return jsonify(error=error.description), 400


@app.route("/api/uploads/<uuid:upload_id>/<int:part>", methods=["PUT"])
def upload_chunk(upload_id, part):
    if part >= MAX_CHUNKS or not 0 < (request.content_length or 0) <= CHUNK_BYTES:
        return jsonify(error="Invalid upload part."), 400
    with server.connect() as db:
        db.execute("DELETE FROM upload_chunks WHERE created < now() - interval '1 day'")
        db.execute("INSERT INTO upload_chunks(upload_id,part,content) VALUES(?,?,?) "
                   "ON CONFLICT(upload_id,part) DO UPDATE SET content=excluded.content",
                   (upload_id,part,request.get_data()))
    return "", 204


class CloudRequest(server.AppHandler):
    """Run the shared LAN routes against a WSGI request and response."""
    def __init__(self):
        self.path = request.full_path
        self.headers = request.headers
        self.rfile = request.stream
        self.wfile = io.BytesIO()
        self.status = 200
        self.response_headers = {}

    def send_response(self, code):
        self.status = int(code)

    def send_header(self, name, value):
        self.response_headers[name] = value

    def end_headers(self):
        pass

    def _read_json(self, limit=15_000_000):
        if request.headers.get("X-TEC-Upload"):
            import json
            upload_id = uuid.UUID(request.headers["X-TEC-Upload"])
            count = int(request.headers.get("X-TEC-Parts",0))
            if not 1 <= count <= MAX_CHUNKS:
                raise ValueError("Invalid upload part count.")
            with server.connect() as db:
                parts = db.execute("SELECT part,content FROM upload_chunks WHERE upload_id=? ORDER BY part FOR UPDATE",
                                   (upload_id,)).fetchall()
                if [p["part"] for p in parts] != list(range(count)):
                    raise ValueError("Upload incomplete. Select the files again.")
                if sum(len(p["content"]) for p in parts) > limit:
                    raise ValueError("Upload exceeds the allowed size.")
                value = json.loads(b"".join(p["content"] for p in parts))
                db.execute("DELETE FROM upload_chunks WHERE upload_id=?",(upload_id,))
            return value
        return super()._read_json(limit)

    def _serve_file(self, path, content_type=None):
        if path.name in {"portal.html","index.html"}:
            html = path.read_text(encoding="utf-8").replace("</head>",'<script src="/js/cloud-upload.js"></script></head>')
            return self._bytes(html.encode(),"text/html; charset=utf-8")
        return super()._serve_file(path,content_type)

    def response(self):
        self.wfile.seek(0)
        if self.wfile.getbuffer().nbytes > CHUNK_BYTES:
            self.response_headers.pop("Content-Length",None)
            data = iter(lambda:self.wfile.read(65536), b"")
        else:
            data = self.wfile.read()
        return Response(data,status=self.status,headers=self.response_headers)


@app.route("/", defaults={"path":""}, methods=["GET","POST","DELETE"])
@app.route("/<path:path>", methods=["GET","POST","DELETE"])
def workspace(path):
    if path.startswith("api/") and not (os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")):
        return jsonify(error="Connect Neon Postgres and redeploy with DATABASE_URL."),503
    handler = CloudRequest()
    if request.method in {"GET","HEAD"}:
        handler.do_GET()
    elif request.method == "POST":
        handler.do_POST()
    else:
        handler.do_DELETE()
    return handler.response()

