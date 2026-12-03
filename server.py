"""Offline LAN application server for the HAL TEC Form Generator."""
from __future__ import annotations
import base64, hashlib, json, mimetypes, re, socket, sqlite3, threading, unicodedata, uuid
from datetime import datetime, timezone, timedelta
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

HOST, PORT = "0.0.0.0", 8765
ROOT = Path(__file__).resolve().parent
DATA_DIR, BACKUP_DIR = ROOT / "data", ROOT / "backups"
DOCUMENT_DIR, DB_PATH = DATA_DIR / "documents", DATA_DIR / "tec_forms.db"
DB_LOCK = threading.Lock()
ALLOWED_STATUSES = {"Draft", "Under Review", "Changes Requested", "Approved", "Issued", "Archived"}
APP_ROUTES = {"/", "/dashboard", "/forms", "/templates", "/audit", "/evaluation"}

def utc_now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
CLOUD = False

def connect():
    if CLOUD:
        from cloud_db import connect as postgres_connect
        return postgres_connect()
    db = sqlite3.connect(DB_PATH, timeout=15); db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL"); db.execute("PRAGMA foreign_keys=ON"); db.execute("PRAGMA busy_timeout=15000")
    return db
def initialise_database():
    DATA_DIR.mkdir(exist_ok=True); DOCUMENT_DIR.mkdir(exist_ok=True)
    with connect() as db: db.executescript("""
      CREATE TABLE IF NOT EXISTS evaluations(id TEXT PRIMARY KEY,tender TEXT NOT NULL,name TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 0,updated TEXT NOT NULL,payload TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS templates(id TEXT PRIMARY KEY,name TEXT NOT NULL COLLATE NOCASE UNIQUE,updated_at TEXT NOT NULL,data_json TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS forms(id TEXT PRIMARY KEY,form_number TEXT NOT NULL UNIQUE,title TEXT NOT NULL,tender TEXT NOT NULL DEFAULT '',part TEXT NOT NULL DEFAULT '',product TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'Draft',latest_version INTEGER NOT NULL DEFAULT 0,created_by TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,archived INTEGER NOT NULL DEFAULT 0);
      CREATE TABLE IF NOT EXISTS form_versions(id INTEGER PRIMARY KEY AUTOINCREMENT,form_id TEXT NOT NULL REFERENCES forms(id),version INTEGER NOT NULL,status TEXT NOT NULL,data_json TEXT NOT NULL,change_note TEXT NOT NULL DEFAULT '',pdf_path TEXT,pdf_sha256 TEXT,created_by TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(form_id,version));
      CREATE TABLE IF NOT EXISTS audit_events(id INTEGER PRIMARY KEY AUTOINCREMENT,event_type TEXT NOT NULL,entity_type TEXT NOT NULL,entity_id TEXT NOT NULL,actor TEXT NOT NULL,detail TEXT NOT NULL,created_at TEXT NOT NULL);
      CREATE INDEX IF NOT EXISTS idx_forms_updated ON forms(updated_at DESC); CREATE INDEX IF NOT EXISTS idx_forms_status ON forms(status); CREATE INDEX IF NOT EXISTS idx_versions_form ON form_versions(form_id,version DESC); CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_events(created_at DESC);
    """)
def backup_database():
    BACKUP_DIR.mkdir(exist_ok=True); destination = BACKUP_DIR / f"tec_forms_{datetime.now().strftime('%Y-%m-%d_%H%M%S')}.db"
    with connect() as source, sqlite3.connect(destination) as backup: source.backup(backup)
    return destination
def lan_address():
    try: return socket.gethostbyname(socket.gethostname())
    except OSError: return "SERVER-IP"
def record(row): return {key: row[key] for key in row.keys()}
def tender_search_text(tender):
    text=unicodedata.normalize("NFKC",tender).casefold()
    return re.sub(r"[\s./_\u2010-\u2015\u2212-]+","",text)

class AppHandler(SimpleHTTPRequestHandler):
    server_version = "TECFormLAN/2.0"
    def __init__(self,*args,**kwargs): super().__init__(*args,directory=str(ROOT),**kwargs)
    def _json(self,payload,status=HTTPStatus.OK):
        body=json.dumps(payload,ensure_ascii=False).encode("utf-8"); self.send_response(status); self.send_header("Content-Type","application/json; charset=utf-8"); self.send_header("Content-Length",str(len(body))); self.send_header("Cache-Control","no-store"); self.end_headers(); self.wfile.write(body)
    def _error(self,message,status=HTTPStatus.BAD_REQUEST): self._json({"error":message},status)
    def _read_json(self,limit=15_000_000):
        try:
            length=int(self.headers.get("Content-Length","0"))
            if length<=0 or length>limit: raise ValueError
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError,UnicodeDecodeError,json.JSONDecodeError) as error: raise ValueError("Invalid JSON request") from error
    def _audit(self,db,event_type,entity_type,entity_id,detail,actor="Local user"):
        db.execute("INSERT INTO audit_events(event_type,entity_type,entity_id,actor,detail,created_at) VALUES(?,?,?,?,?,?)",(event_type,entity_type,entity_id,actor,detail,utc_now()))
    def _serve_file(self,path,content_type=None):
        path=Path(path)
        if not path.is_file(): return self._error("File not found",HTTPStatus.NOT_FOUND)
        return self._bytes(path.read_bytes(),content_type or mimetypes.guess_type(path.name)[0] or "application/octet-stream")
    def _bytes(self,body,content_type):
        self.send_response(HTTPStatus.OK); self.send_header("Content-Type",content_type); self.send_header("Content-Length",str(len(body))); self.send_header("Cache-Control","no-store"); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        parsed=urlparse(self.path); path,query=parsed.path,parse_qs(parsed.query)
        if path=="/api/health":
            with connect() as db: db.execute("SELECT 1").fetchone()
            return self._json({"ok":True,"database":"PostgreSQL" if CLOUD else DB_PATH.name,"serverTime":utc_now()})
        if path=="/api/evaluations":
            term=query.get("q",[""])[0].strip()
            with connect() as db:
                fn="strpos" if CLOUD else "instr"
                items=db.execute(f"SELECT id,tender,name,updated FROM evaluations WHERE revision>0 AND ({fn}(lower(name),lower(?))>0 OR {fn}(lower(tender),lower(?))>0) ORDER BY updated DESC",(term,term)).fetchall()
            return self._json([record(row) for row in items])
        if path.startswith("/api/evaluations/"):
            with connect() as db:
                row=db.execute("SELECT payload FROM evaluations WHERE id=? AND revision>0",(path.rsplit("/",1)[1],)).fetchone()
            return self._json(json.loads(row[0])) if row else self._error("Statement not found",HTTPStatus.NOT_FOUND)
        if path=="/api/stats":
            with connect() as db:
                total=db.execute("SELECT COUNT(*) FROM forms").fetchone()[0]; templates=db.execute("SELECT COUNT(*) FROM templates").fetchone()[0]; statuses={r[0]:r[1] for r in db.execute("SELECT status,COUNT(*) FROM forms GROUP BY status")}; recent=[record(r) for r in db.execute("SELECT * FROM forms ORDER BY updated_at DESC LIMIT 5")]
            return self._json({"totalForms":total,"templates":templates,"statuses":statuses,"recent":recent})
        if path=="/api/templates":
            with connect() as db: rows=db.execute("SELECT id,name,updated_at,data_json FROM templates ORDER BY lower(name)").fetchall()
            return self._json([{"id":r["id"],"name":r["name"],"updatedAt":r["updated_at"],"data":json.loads(r["data_json"])} for r in rows])
        if path=="/api/forms":
            tender=query.get("q",[""])[0].strip(); state=query.get("status",[""])[0].strip(); clauses=[]; params=[]
            if tender:
                clauses.append("strpos(tender_key,NULLIF(?,''))>0" if CLOUD else "instr(tender_search_text(tender),NULLIF(?,''))>0")
                params.append(tender_search_text(tender))
            if state: clauses.append("status=?"); params.append(state)
            where=" WHERE "+" AND ".join(clauses) if clauses else ""
            with connect() as db:
                if not CLOUD: db.create_function("tender_search_text",1,tender_search_text)
                rows=db.execute("SELECT * FROM forms"+where+" ORDER BY updated_at DESC LIMIT 500",params).fetchall()
            return self._json([record(r) for r in rows])
        if path=="/api/audit":
            with connect() as db: rows=db.execute("SELECT * FROM audit_events ORDER BY id DESC LIMIT 500").fetchall()
            return self._json([record(r) for r in rows])
        if path.startswith("/api/forms/"):
            parts=[unquote(p) for p in path.split("/") if p]
            if len(parts)>=3:
                form_id=parts[2]
                with connect() as db:
                    form=db.execute("SELECT * FROM forms WHERE id=?",(form_id,)).fetchone()
                    if not form: return self._error("Form not found",HTTPStatus.NOT_FOUND)
                    if len(parts)==3:
                        versions=db.execute("SELECT id,version,status,change_note,pdf_path,pdf_sha256,created_by,created_at FROM form_versions WHERE form_id=? ORDER BY version DESC",(form_id,)).fetchall(); latest=db.execute("SELECT data_json FROM form_versions WHERE form_id=? ORDER BY version DESC LIMIT 1",(form_id,)).fetchone()
                        return self._json({"form":record(form),"versions":[record(v) for v in versions],"data":json.loads(latest[0]) if latest else None})
                    if len(parts)==6 and parts[3]=="versions" and parts[5]=="pdf":
                        version=int(parts[4]); row=db.execute("SELECT pdf_path FROM form_versions WHERE form_id=? AND version=?",(form_id,version)).fetchone()
                        if not row or not row[0]: return self._error("PDF not found",HTTPStatus.NOT_FOUND)
                        if CLOUD:
                            pdf=db.execute("SELECT content FROM issued_pdfs WHERE form_id=? AND version=?",(form_id,version)).fetchone()
                            if not pdf: return self._error("PDF not found",HTTPStatus.NOT_FOUND)
                            return self._bytes(bytes(pdf[0]),"application/pdf")
                        return self._serve_file(ROOT/row[0],"application/pdf")
        if path=="/forms/new": return self._serve_file(ROOT/"index.html","text/html; charset=utf-8")
        if path in {"/forms/css/style.css","/forms/js/app.js"}: return self._serve_file(ROOT/path.split("/forms/",1)[1])
        if path in APP_ROUTES or (path.startswith("/forms/") and path!="/forms/new"): return self._serve_file(ROOT/"portal.html","text/html; charset=utf-8")
        if CLOUD:
            assets={"index.html","css/style.css","css/portal.css","js/app.js","js/portal.js","js/evaluation.js","js/cloud-upload.js"}
            if path[1:] in assets: return self._serve_file(ROOT/path[1:])
            return self._error("Not found",HTTPStatus.NOT_FOUND)
        return super().do_GET()
    def do_POST(self):
        path=urlparse(self.path).path
        try:
            if path in {"/api/evaluation/analyze","/api/evaluation/save","/api/evaluation/excel"}:
                return self._evaluation(path.rsplit("/",1)[1])
            item=self._read_json()
            if path=="/api/templates": return self._save_template(item)
            if path=="/api/forms": return self._save_form(item)
            return self._error("Not found",HTTPStatus.NOT_FOUND)
        except ValueError as error: return self._error(str(error))
    def _evaluation(self,action):
        from comparison import analyze, reviewed
        item=self._read_json(85_000_000 if action=="analyze" else 15_000_000)
        if action=="analyze":
            statement=analyze(item.get("files"))
            statement.update(id=str(uuid.uuid4()),revision=0)
            with connect() as db:
                db.execute("DELETE FROM evaluations WHERE revision=0 AND updated<?",((datetime.now(timezone.utc)-timedelta(days=7)).isoformat(),))
                db.execute("INSERT INTO evaluations(id,tender,name,updated,payload) VALUES(?,?,?,?,?)",
                           (statement["id"],statement["tender_no"],statement["tender_name"],utc_now(),json.dumps(statement)))
            return self._json(statement)
        with connect() as db:
            row=db.execute("SELECT payload FROM evaluations WHERE id=?",(item.get("id"),)).fetchone()
            if not row: raise ValueError("Preview expired. Upload the PDFs again.")
            statement=json.loads(row[0])
            revision=statement["revision"]
            if revision!=item.get("revision"): raise ValueError("This statement was updated. Reopen its saved version.")
            reviewed(statement,item.get("tender_name"),item.get("decisions",{}))
            if action=="save":
                statement["revision"]=revision+1
                changed=db.execute("UPDATE evaluations SET revision=?,name=?,updated=?,payload=? WHERE id=? AND revision=?",
                                   (revision+1,statement["tender_name"],utc_now(),json.dumps(statement),statement["id"],revision))
                if not changed.rowcount: raise ValueError("This statement was updated. Reopen its saved version.")
        if action=="save": return self._json(statement)
        from excel_generator import generate_hal_excel
        content=generate_hal_excel(statement)
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.send_header("Content-Length",str(len(content)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        self.wfile.write(content)
    def _save_template(self,item):
        template_id=str(item.get("id","")).strip()[:100]; name=str(item.get("name","")).strip()[:100]; data=item.get("data")
        if not template_id or not name or not isinstance(data,dict): raise ValueError("Template id, name and data are required")
        updated=str(item.get("updatedAt") or utc_now()); encoded=json.dumps(data,ensure_ascii=False,separators=(",",":"))
        try:
            with DB_LOCK,connect() as db:
                exists=db.execute("SELECT 1 FROM templates WHERE id=?",(template_id,)).fetchone(); db.execute("INSERT INTO templates(id,name,updated_at,data_json) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,updated_at=excluded.updated_at,data_json=excluded.data_json",(template_id,name,updated,encoded)); self._audit(db,"template.updated" if exists else "template.created","template",template_id,name)
            return self._json({"ok":True,"id":template_id})
        except sqlite3.IntegrityError: return self._error("A template with this name already exists",HTTPStatus.CONFLICT)
    def _save_form(self,item):
        data=item.get("data")
        if not isinstance(data,dict): raise ValueError("Form data is required")
        actor=str(item.get("actor") or "Local user")[:100]; state=str(item.get("status") or "Draft")
        if state not in ALLOWED_STATUSES: raise ValueError("Invalid form status")
        form_id=str(item.get("formId") or uuid.uuid4()); note=str(item.get("changeNote") or "Saved from form generator")[:500]
        fields=data.get("detailFields")
        details={str(field.get("id")):field.get("value") for field in fields if isinstance(field,dict)} if isinstance(fields,list) else data
        tender,part,product=(str(details.get(key) or "").strip() for key in ("tender","part","product"))
        if not tender: raise ValueError("Enter the tender number.")
        if state=="Issued":
            documents=data.get("requiredDocuments")
            if not isinstance(documents,list) or not documents:
                raise ValueError("Add at least one required document.")
            if any(not isinstance(entry,dict) or not isinstance(entry.get("name"),str) or not entry["name"].strip() for entry in documents):
                raise ValueError("Enter a name for every required document or delete the empty document.")
        title=(product or tender)[:180]; now=utc_now(); pdf_bytes=None
        if item.get("pdfBase64"):
            try:
                pdf_bytes=base64.b64decode(item["pdfBase64"],validate=True)
                if not pdf_bytes.startswith(b"%PDF-") or len(pdf_bytes)>10_000_000: raise ValueError
            except (ValueError,TypeError): raise ValueError("Invalid PDF document")
        if state=="Issued" and not pdf_bytes: raise ValueError("Issued status requires a generated PDF. Use Issue & store PDF in the form generator.")
        with DB_LOCK,connect() as db:
            if CLOUD: db.execute("SELECT pg_advisory_xact_lock(27183002)")
            existing=db.execute("SELECT * FROM forms WHERE id=?",(form_id,)).fetchone()
            if existing:
                if existing["status"] in {"Approved","Issued","Archived"} and state=="Draft": raise ValueError("Approved, issued or archived forms cannot be overwritten as drafts")
                version=existing["latest_version"]+1; number=existing["form_number"]; db.execute("UPDATE forms SET title=?,tender=?,part=?,product=?,status=?,latest_version=?,updated_at=?,archived=? WHERE id=?",(title,tender,part,product,state,version,now,int(state=="Archived"),form_id)); event="form.version_created"
            else:
                sequence=db.execute("SELECT COALESCE(MAX(CAST(SUBSTR(form_number,10) AS INTEGER)),0)+1 FROM forms WHERE form_number LIKE ?",(f"TEC-{datetime.now().year}-%",)).fetchone()[0]; number=f"TEC-{datetime.now().year}-{sequence:06d}"; version=1; db.execute("INSERT INTO forms(id,form_number,title,tender,part,product,status,latest_version,created_by,created_at,updated_at,archived) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(form_id,number,title,tender,part,product,state,version,actor,now,now,int(state=="Archived"))); event="form.created"
            pdf_path=pdf_hash=None
            if CLOUD:
                db.execute("UPDATE forms SET tender_key=? WHERE id=?",(tender_search_text(tender),form_id))
            if pdf_bytes and CLOUD:
                pdf_path="database"
                pdf_hash=hashlib.sha256(pdf_bytes).hexdigest()
            elif pdf_bytes:
                folder=DOCUMENT_DIR/form_id; folder.mkdir(exist_ok=True); file_path=folder/f"version_{version}.pdf"; file_path.write_bytes(pdf_bytes); pdf_path=file_path.relative_to(ROOT).as_posix(); pdf_hash=hashlib.sha256(pdf_bytes).hexdigest()
            db.execute("INSERT INTO form_versions(form_id,version,status,data_json,change_note,pdf_path,pdf_sha256,created_by,created_at) VALUES(?,?,?,?,?,?,?,?,?)",(form_id,version,state,json.dumps(data,ensure_ascii=False,separators=(",",":")),note,pdf_path,pdf_hash,actor,now)); self._audit(db,event,"form",form_id,f"{number} version {version} saved as {state}",actor)
            if CLOUD and pdf_bytes:
                db.execute("INSERT INTO issued_pdfs(form_id,version,content) VALUES(?,?,?)",(form_id,version,pdf_bytes))
        return self._json({"ok":True,"id":form_id,"formNumber":number,"version":version,"status":state})
    def do_DELETE(self):
        path=urlparse(self.path).path; prefix="/api/templates/"
        if not path.startswith(prefix): return self._error("Not found",HTTPStatus.NOT_FOUND)
        template_id=unquote(path[len(prefix):])
        with DB_LOCK,connect() as db:
            row=db.execute("SELECT name FROM templates WHERE id=?",(template_id,)).fetchone()
            if not row: return self._error("Template not found",HTTPStatus.NOT_FOUND)
            db.execute("DELETE FROM templates WHERE id=?",(template_id,)); self._audit(db,"template.deleted","template",template_id,row["name"])
        return self._json({"ok":True})
    def log_message(self,format,*args): print(f"[{self.log_date_time_string()}] {self.client_address[0]} {format%args}")

if __name__=="__main__":
    initialise_database(); backup_path=backup_database(); server=ThreadingHTTPServer((HOST,PORT),AppHandler); address=lan_address()
    print("HAL TEC Form Generator LAN server"); print(f"Local: http://localhost:{PORT}"); print(f"LAN:   http://{address}:{PORT}"); print(f"Database: {DB_PATH}"); print(f"Startup backup: {backup_path}"); print("Keep this window open. Press Ctrl+C to stop the server.")
    try: server.serve_forever()
    except KeyboardInterrupt: print("\nServer stopped.")
    finally: server.server_close()
