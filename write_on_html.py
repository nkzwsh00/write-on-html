#!/usr/bin/env python3
"""Write comments on a local HTML page and hand them to a coding agent."""
import argparse
import fcntl
import hashlib
import json
import mimetypes
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit
from urllib.request import urlopen

VERSION = "0.1.0"
SCRIPT = Path(__file__).resolve()
OVERLAY = SCRIPT.with_suffix(".js")
DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "write-on-html"
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "write-on-html/config.json"
STORE = DATA / "comments.json"
STORE_VERSION = 1
HTML = {".html", ".htm"}
WATCHED = HTML | {".css", ".js", ".mjs", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif"}
PREFIX = "/__write-on-html/"
MAX_BODY = 1_000_000
IDLE_HOURS = 12  # a server started by `open` exits once no tab has looked at it for this long
NETWORKS = ("local", "tailscale")

# Thread status: draft (not sent) -> sent -> seen (the agent has it) -> done


def make_data_folder():
    """Comments are instructions to an agent, so no other user may read or write them."""
    DATA.mkdir(parents=True, exist_ok=True)
    DATA.chmod(0o700)


@contextmanager
def store(write=False):
    """Yield every thread. With write=True, hold the lock and save the changes."""
    make_data_folder()
    with open(STORE.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        data = json.loads(STORE.read_text("utf-8")) if STORE.exists() else {"version": STORE_VERSION, "threads": []}
        if data["version"] != STORE_VERSION:
            raise SystemExit(f"{STORE} has format {data['version']}; this version reads {STORE_VERSION}")
        yield data["threads"]
        if write:
            temp = STORE.with_suffix(".tmp")
            temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
            temp.replace(STORE)


def message(by, text):
    return {"by": by, "text": text, "at": datetime.now().astimezone().isoformat(timespec="seconds")}


def under(thread, target):
    page = Path(thread["page"])
    return page == target or target in page.parents


# ---- Browser side ----

def apply(threads, page, body):
    """Apply one action from the page."""
    action, text = body.get("action"), str(body.get("text") or "").strip()
    if action == "send":
        for t in threads:
            if t["page"] == page and t["status"] == "draft":
                t["status"] = "sent"
        return
    if action == "add":
        if not text or not isinstance(body.get("anchor"), dict):
            raise ValueError("text and anchor are required")
        used = {t["id"] for t in threads}
        while (new_id := secrets.token_hex(3)) in used:
            pass
        threads.append({"id": new_id, "page": page, "status": "draft",
                        "anchor": body["anchor"], "messages": [message("user", text)]})
        return
    thread = next((t for t in threads if t["id"] == body.get("id") and t["page"] == page), None)
    if not thread:
        raise ValueError("no such comment")
    if action == "reply" and text:
        thread["messages"].append(message("user", text))
        thread["status"] = "draft"
    elif action == "done":
        thread["status"] = "done"
    elif action == "delete":
        threads.remove(thread)
    else:
        raise ValueError("unknown action")


def tailscale_status():
    """Return (owner, ip, host names, addresses of the owner's devices), or raise ValueError."""
    program = shutil.which("tailscale") or "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
    try:
        status = json.loads(subprocess.run([program, "status", "--json"], capture_output=True,
                                           timeout=5, check=True).stdout)
        if status["BackendState"] != "Running":
            raise ValueError("Tailscale is not running")
        me = status["Self"]
        # All tagged devices share one pseudo user, so "same user" would not mean "same person".
        if me.get("Tags") or not me["UserID"]:
            raise ValueError("this device is tagged, so it has no owner to check")
        ip = next(a for a in me["TailscaleIPs"] if "." in a)
        peers = [me, *(status.get("Peer") or {}).values()]
        clients = {a for p in peers if p.get("UserID") == me["UserID"] and not p.get("Tags")
                   for a in p.get("TailscaleIPs") or []}
    except (OSError, KeyError, TypeError, StopIteration, subprocess.SubprocessError) as error:
        raise ValueError(f"cannot read the Tailscale status ({type(error).__name__})") from error
    dns = (me.get("DNSName") or "").rstrip(".").lower()
    return me["UserID"], ip, {ip, dns, dns.split(".")[0]} - {""}, clients


class Network:
    """The address to listen on and who may connect: this computer, or the owner's Tailscale devices."""

    def __init__(self, mode):
        self.owner, self.ip = None, "127.0.0.1"
        self.names, self.clients = {"127.0.0.1", "localhost"}, {"127.0.0.1"}
        self.checked = time.monotonic()
        if mode == "tailscale":
            try:
                self.owner, self.ip, self.names, self.clients = tailscale_status()
            except ValueError as error:
                raise SystemExit(f"tailscale: {error}")

    def refresh(self):
        """Read the device list again. If it cannot be confirmed, let nobody in."""
        self.checked = time.monotonic()
        try:
            owner, _, _, clients = tailscale_status()
        except ValueError:
            owner = None
        self.clients = clients if owner == self.owner else set()

    def allows(self, client, host):
        age = time.monotonic() - self.checked
        if self.owner and (age > 60 or (client not in self.clients and age > 5)):
            self.refresh()
        # Checking Host stops other websites from reaching us through DNS rebinding.
        try:
            name = (urlsplit("//" + (host or "")).hostname or "").rstrip(".")
        except ValueError:
            return False
        return client in self.clients and name in self.names


class Handler(BaseHTTPRequestHandler):
    root: Path
    served: set
    last_seen: float
    network: Network

    def log_message(self, *args):
        pass

    def head(self, status, kind, length):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        # Other websites may not embed the page or load its files.
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.end_headers()

    def reply(self, status, body=b"", kind="text/plain; charset=utf-8"):
        self.head(status, kind, len(body))
        if self.command != "HEAD":
            self.wfile.write(body)

    def resolve(self, url_path):
        """Turn a URL path into an existing file inside the served folder."""
        relative = unquote(url_path).lstrip("/")
        if "\0" in relative or any(p.startswith(".") for p in Path(relative).parts):
            return None
        path = (self.root / relative).resolve()
        if path.is_dir():
            path = (path / "index.html").resolve()
        if not path.is_file() or not path.is_relative_to(self.root):
            return None
        # A symlink must not lead to a hidden file either.
        return None if any(p.startswith(".") for p in path.relative_to(self.root).parts) else path

    def page(self, url_path):
        path = self.resolve(url_path)
        return str(path) if path and path.suffix.lower() in HTML else None

    def state(self, page):
        with store() as threads:
            mine = [t for t in threads if t["page"] == page]
        newest = 0
        for path in list(self.served):
            try:
                newest = max(newest, path.stat().st_mtime)
            except OSError:
                pass
        body = json.dumps({"file": page, "threads": mine, "newest": newest}, ensure_ascii=False).encode()
        self.reply(200, body, "application/json")

    def do_GET(self):
        if not self.network.allows(self.client_address[0], self.headers.get("Host")):
            return self.reply(403)
        type(self).last_seen = time.monotonic()
        url = urlsplit(self.path)
        if url.path == PREFIX + "overlay.js":
            return self.reply(200, OVERLAY.read_bytes(), "text/javascript; charset=utf-8")
        if url.path == PREFIX + "state":
            page = self.page(parse_qs(url.query).get("page", [""])[0])
            return self.state(page) if page else self.reply(404)
        path = self.resolve(url.path)
        if not path:
            return self.reply(404, b"Not found")
        if path.suffix.lower() in WATCHED:
            self.served.add(path)
        if path.suffix.lower() in HTML:
            loaded = time.time()
            data = path.read_bytes()
            tag = f'<script src="{PREFIX}overlay.js" data-loaded="{loaded}"></script>'.encode()
            at = data.lower().rfind(b"</body>")
            data = data + tag if at < 0 else data[:at] + tag + data[at:]
            try:
                data.decode("utf-8")
                kind = "text/html; charset=utf-8"
            except UnicodeDecodeError:
                kind = "text/html"  # leave it to the charset declared in the page
            return self.reply(200, data, kind)
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if kind.startswith("text/") or kind == "application/json":
            kind += "; charset=utf-8"
        with path.open("rb") as file:
            self.head(200, kind, os.fstat(file.fileno()).st_size)
            if self.command != "HEAD":
                shutil.copyfileobj(file, self.wfile)

    do_HEAD = do_GET

    def do_POST(self):
        # Requiring JSON makes browsers preflight, and so block, writes from other websites.
        if (not self.network.allows(self.client_address[0], self.headers.get("Host"))
                or self.headers.get_content_type() != "application/json"):
            return self.reply(403)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= MAX_BODY:
                return self.reply(413)
            body = json.loads(self.rfile.read(length))
            page = self.page(body["page"])
            if not page:
                return self.reply(404)
            with store(write=True) as threads:
                apply(threads, page, body)
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            return self.reply(400, str(error).encode())
        self.state(page)


class Server(ThreadingHTTPServer):
    def server_bind(self):
        # HTTPServer looks up its own host name here, which can take many seconds. We do not need it.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def make_server(page, port, network="local", tries=1):
    net = Network(network)
    handler = type("PageHandler", (Handler,), {"root": page.parent, "served": set(), "network": net,
                                               "last_seen": time.monotonic()})
    for candidate in range(port, port + tries):
        try:
            return Server((net.ip, candidate), handler)
        except OSError as error:
            last = error
    raise SystemExit(f"cannot open a port: {last}")


def check_page(page):
    if not page.is_file() or page.suffix.lower() not in HTML:
        raise SystemExit("give the path of an HTML file")
    if Path.home().is_relative_to(page.parent):
        raise SystemExit("this would expose your whole home folder; put the page in a folder of its own")


def choose_network(args):
    """--network, then the config file, then local."""
    try:
        choice = args.network or json.loads(CONFIG.read_text("utf-8")).get("network", "local")
    except FileNotFoundError:
        choice = "local"
    except (ValueError, AttributeError):
        raise SystemExit(f"{CONFIG} is not a valid JSON object")
    if choice not in NETWORKS:
        raise SystemExit(f"{CONFIG}: network must be one of {', '.join(NETWORKS)}")
    return choice


def serve(args):
    page = args.page
    check_page(page)
    server = make_server(page, args.port or 4700, choose_network(args), 1 if args.port else 50)
    if args.idle_exit:
        make_data_folder()
        port_file(page).parent.mkdir(exist_ok=True)
        port_file(page).write_text("{}:{}".format(*server.server_address))

        def watch():
            while time.monotonic() - server.RequestHandlerClass.last_seen < IDLE_HOURS * 3600:
                time.sleep(60)
            server.shutdown()
        threading.Thread(target=watch, daemon=True).start()
    print("http://{}:{}/{}".format(*server.server_address, quote(page.name)))
    print(f"Serving everything under {page.parent}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def port_file(page):
    return DATA / "ports" / hashlib.sha256(str(page).encode()).hexdigest()[:16]


def running(page, network):
    """The "address:port" already serving this page on this network, or None."""
    try:
        address = port_file(page).read_text()
        if address.startswith("127.") != (network == "local"):
            return None
        with urlopen(f"http://{address}{PREFIX}state?page=/{quote(page.name)}", timeout=2) as response:
            return address if json.load(response).get("file") == str(page) else None
    except (OSError, ValueError, AttributeError):
        return None


def open_page(args):
    page = args.page
    check_page(page)
    network = choose_network(args)
    address = running(page, network)
    if not address:
        Network(network)  # report Tailscale problems here; the server's own output is discarded
        command = [sys.executable, str(SCRIPT), "serve", str(page), "--network", network, "--idle-exit"]
        # Tabs left open keep working if the port is the same as before. Otherwise take a free one.
        try:
            attempts = [["--port", port_file(page).read_text().rpartition(":")[2]], []]
        except OSError:
            attempts = [[]]
        for extra in attempts:
            process = subprocess.Popen(command + extra, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL, start_new_session=True)
            deadline = time.monotonic() + 10
            while not (address := running(page, network)) and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.1)
            if address:
                break
        else:
            raise SystemExit("the server did not start")
    print(f"http://{address}/{quote(page.name)}")


# ---- Agent side ----

def show(thread):
    a = thread["anchor"]
    lines = [f"## {thread['id']}  [{thread['status']}]  {thread['page']}"]
    for label, key in (("Selected text", "quote"), ("Heading", "heading"), ("Element", "tag"),
                       ("Element text", "text"), ("URL hash", "hash"), ("Selector", "selector"),
                       ("Viewport", "viewport")):
        if a.get(key):
            # One line each, so that text from the page cannot pass for a message from the user.
            lines.append(f"{label}: {' '.join(str(a[key]).split())}")
    if not a.get("quote") and "x" in a:
        lines.append(f"Position in element: {a['x']:.0%} from left, {a['y']:.0%} from top")
    for m in thread["messages"]:
        lines.append(f"{'User' if m['by'] == 'user' else 'Agent'}: {m['text']}")
    return "\n".join(lines)


def output(threads, as_json):
    if as_json:
        print(json.dumps(threads, ensure_ascii=False, indent=1))
    else:
        print("\n\n".join(map(show, threads)) or "No open comments")


def list_threads(args):
    with store() as threads:
        found = [t for t in threads if under(t, args.target) and (args.all or t["status"] in ("sent", "seen"))]
    output(found, args.json)


def wait(args):
    ready = lambda threads: [t for t in threads if t["status"] == "sent" and under(t, args.target)]
    found = []
    while not found:
        with store() as threads:
            waiting = ready(threads)
        if not waiting:
            time.sleep(1)
            continue
        with store(write=True) as threads:
            found = ready(threads)  # another `wait` may have taken them in between
            for t in found:
                t["status"] = "seen"
    output(found, args.json)
    if not args.json:
        print('\nWhen fixed: write-on-html done ID "what you changed"'
              '\nTo ask or explain: write-on-html reply ID "message"'
              "\nThen run wait again for the next round")


def answer(args):
    with store(write=True) as threads:
        thread = next((t for t in threads if t["id"] == args.id), None)
        if not thread:
            raise SystemExit(f"no comment {args.id}")
        if args.text:
            thread["messages"].append(message("agent", args.text))
        # Keep the thread open if the user wrote more while the agent was working.
        if args.command == "done":
            if thread["status"] in ("draft", "sent"):
                print("The user has replied since, so the comment stays open; your message was added")
            else:
                thread["status"] = "done"


def main():
    parser = argparse.ArgumentParser(prog="write-on-html", description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, run, text, /, **positional):
        p = commands.add_parser(name, help=text, description=text)
        for key, options in positional.items():
            p.add_argument(key, **options)
        p.set_defaults(run=run)
        return p

    path = lambda value: Path(value).expanduser().resolve()
    page = {"type": path, "help": "an HTML file"}
    target = {"type": path, "help": "an HTML file or a folder"}

    opener = command("open", open_page, "print a URL where the page can be commented on", page=page)
    server = command("serve", serve, "run the server in the foreground", page=page)
    for p in (opener, server):
        p.add_argument("--network", choices=NETWORKS,
                       help=f"who can connect: this computer, or your own Tailscale devices (default: {CONFIG}, or local)")
    server.add_argument("--port", type=int, help="default: the first free port from 4700")
    server.add_argument("--idle-exit", action="store_true", help=argparse.SUPPRESS)

    waiter = command("wait", wait, "wait until comments are sent, print them and exit", target=target)
    lister = command("list", list_threads, "print open comments", target=target)
    lister.add_argument("--all", action="store_true", help="include unsent and finished comments")
    for p in (waiter, lister):
        p.add_argument("--json", action="store_true", help="print JSON")

    command("reply", answer, "reply to a comment", id={}, text={})
    command("done", answer, "mark a comment as done", id={}, text={"nargs": "?"})

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
