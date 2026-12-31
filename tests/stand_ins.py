"""Local stand-ins for Postmark, Campaign Monitor and a mail server.

The test machine's hosts file points the two API addresses here, so FormHandler runs unmodified
and nothing can reach the real services. Every request is written to a log the tests read.
Usage: stand_ins.py <folder with cert.pem and key.pem>
"""
import base64, json, pathlib, socketserver, ssl, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

folder = pathlib.Path(sys.argv[1])
log, mode = folder / "requests.jsonl", folder / "mode.json"
GOOD_KEY = "test-cm-key"


def record(entry):
    with log.open("a") as handle:
        handle.write(json.dumps(entry) + "\n")


class Api(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def answer(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_request(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        body = json.loads(raw) if raw else None
        host = self.headers["Host"].split(":")[0]
        now = json.loads(mode.read_text()) if mode.exists() else {}
        entry = {"host": host, "method": self.command, "path": self.path, "body": body}
        if host == "api.postmarkapp.com":
            entry["token"] = self.headers.get("X-Postmark-Server-Token")
            record(entry)
            if now.get("postmark") == "refuse":
                return self.answer(422, {"ErrorCode": 300, "Message": "Invalid 'From' address."})
            if now.get("postmark") == "inactive":
                return self.answer(422, {"ErrorCode": 406, "Message": "You tried to send to recipient(s) that have been marked as inactive. Found inactive addresses: customer@example.test, pat.o'brien@example.test."})
            return self.answer(200, {"ErrorCode": 0, "Message": "OK", "MessageID": "1", "To": body["To"]})

        record(entry)
        if now.get("cm") == "drop":
            self.close_connection = True
            self.connection.close()
            return
        if now.get("cm") == "hang":
            time.sleep(150)
            return
        user = base64.b64decode(self.headers.get("Authorization", "Basic ")[6:]).decode().split(":")[0]
        if user != GOOD_KEY:
            return self.answer(401, {"Code": 50, "Message": "Must supply a valid HTTP Basic Authorization header"})
        path = self.path.split("?")[0]
        if "/transactional/" in path:
            if (body or {}).get("ConsentToTrack") not in ("Yes", "No", "Unchanged") and "/v3.1/" not in path:
                return self.answer(400, {"Code": 974, "Message": "Consent to track value is invalid or not provided"})
            return self.answer(202, [{"MessageID": "1", "Recipient": "x", "Status": "Accepted"}])
        if "/subscribers/" in path and self.command == "GET" and now.get("cm") in ("existing", "existing-no-fields"):
            return self.answer(200, {"EmailAddress": "customer@example.test", "Name": "Old Name", "State": "Active", "CustomFields": [
                {"Key": "Topics", "Value": "Boats"}, {"Key": "Topics", "Value": "Tides"}, {"Key": "phone", "Value": "old number"}]})
        if path.endswith("/customfields.json") and now.get("cm") == "existing-no-fields":
            return self.answer(500, {"Code": 500, "Message": "Internal Server Error"})
        if "/subscribers/" in path and self.command == "GET":
            return self.answer(400, {"Code": 203, "Message": "Subscriber not in list or has already been removed."})
        if "/subscribers/" in path:
            if body.get("ConsentToTrack") not in ("Yes", "No", "Unchanged") and "/v3.1/" not in path:
                return self.answer(400, {"Code": 214, "Message": "Please provide a consent to track value"})
            return self.answer(201, body["EmailAddress"])
        if path.endswith("/customfields.json") and self.command == "GET":
            return self.answer(200, [{"FieldName": "phone", "Key": "[phone]", "DataType": "Text", "FieldOptions": []}])
        if path.endswith("/customfields.json"):
            return self.answer(201, "[" + body["FieldName"] + "]")
        return self.answer(200, "")

    do_GET = do_POST = do_PUT = do_DELETE = handle_request


class Mail(socketserver.StreamRequestHandler):
    def handle(self):
        def say(text):
            self.wfile.write(text.encode() + b"\r\n")

        say("220 stand-in")
        recipients = []
        while True:
            line = self.rfile.readline().decode(errors="replace").strip()
            verb = line[:4].upper()
            if not line or verb == "QUIT":
                say("221 bye")
                return
            if verb == "RCPT":
                recipients.append(line)
            if verb == "DATA":
                say("354 go")
                message = b""
                while not message.endswith(b"\r\n.\r\n"):
                    message += self.rfile.readline()
                record({"host": "mail", "to": recipients, "message": message.decode(errors="replace")})
            say("250 ok")


context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(folder / "cert.pem", folder / "key.pem")
api = ThreadingHTTPServer(("127.0.0.1", 443), Api)
api.socket = context.wrap_socket(api.socket, server_side=True)
socketserver.ThreadingTCPServer.allow_reuse_address = True
mail = socketserver.ThreadingTCPServer(("127.0.0.1", 2525), Mail)
threading.Thread(target=mail.serve_forever, daemon=True).start()
print("ready", flush=True)
api.serve_forever()
