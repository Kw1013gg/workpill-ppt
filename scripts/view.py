"""在本机浏览器打开代表页、交付面板或随 skill 提供的设计参考库。"""
import argparse
import io
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import secrets
from shutil import copyfileobj
import subprocess
import sys
from urllib.parse import quote, unquote, urlsplit

from panels import file_digest, panel, read_panel_data
from catalog import ASSETS, GALLERY, ROOT, entries

WEBSITE = "https://work-pill.com/shop"


def open_website():
    if sys.platform == "win32":
        os.startfile(WEBSITE)
    else:
        opener = "/usr/bin/open" if sys.platform == "darwin" else "xdg-open"
        subprocess.run([opener, WEBSITE], check=True, timeout=8, capture_output=True)


def serve_gallery(port):
    resources = {"/": GALLERY}
    for row in entries():
        for ext in ("html", "jpg"):
            asset = ASSETS / (row["文件名"] + "." + ext)
            resources["/" + asset.as_posix()] = ROOT / asset
    for folder, extensions in ((ROOT / ASSETS / "layout-media", {".png"}),
                               (ROOT / "assets/fonts", {".css", ".ttf", ".otf"})):
        for asset in folder.rglob("*"):
            if asset.is_file() and asset.suffix.lower() in extensions:
                resources["/" + asset.relative_to(ROOT).as_posix()] = asset

    class Handler(SimpleHTTPRequestHandler):
        def send_head(self):
            route = unquote(urlsplit(self.path).path)
            target = resources.get(route)
            if target is None or not target.resolve().is_relative_to(ROOT):
                self.send_error(404)
                return None
            self.asset = target
            return super().send_head()

        def translate_path(self, path):
            return str(self.asset)

        def log_message(self, fmt, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()


def serve(path, port):
    if path.resolve() == GALLERY:
        return serve_gallery(port)
    original = path.read_text(encoding="utf-8")
    data = read_panel_data(original)
    downloads = {}
    for i, file in enumerate(data.get("files", [])):
        url = urlsplit(file["url"])
        if url.scheme or url.netloc or url.path.startswith("/"):
            raise ValueError("下载项需为本地交付件")
        target = (path.parent / unquote(url.path)).resolve(strict=True)
        if target.suffix.lower() not in (".pdf", ".pptx") or not target.is_file():
            raise ValueError(f"下载类型不支持：{target}")
        file["url"] = f"/downloads/{i}"
        if file.get("sha256") and file_digest(target) != file["sha256"]:
            raise ValueError(f"下载文件已换版，请先更新校样并重新生成面板：{target.name}")
        downloads[file["url"]] = (target, target.stat(), file.get("sha256"))
    view_key = secrets.token_urlsafe(32)
    html = panel(data, view_key=view_key)

    class Handler(BaseHTTPRequestHandler):
        @property
        def authority(self):
            return f"127.0.0.1:{self.server.server_port}"

        def do_POST(self):
            if self.path != "/open-website":
                return self.send_error(404)
            if (self.headers.get("Host") != self.authority
                    or self.headers.get("Origin") != f"http://{self.authority}"
                    or self.headers.get("X-Workpill-View") != view_key):
                return self.send_error(403)
            try:
                open_website()
            except (OSError, subprocess.SubprocessError):
                return self.send_error(503, "Default browser unavailable")
            self.send_response(204)
            self.end_headers()

        def do_GET(self):
            self.respond(True)

        def do_HEAD(self):
            self.respond(False)

        def respond(self, body):
            if self.headers.get("Host") != self.authority:
                return self.send_error(403)
            route = urlsplit(self.path).path
            if route == "/":
                stream = io.BytesIO(html)
                length = len(html)
                mime = "text/html; charset=utf-8"
                filename = None
            elif route in downloads:
                target, original_stat, digest = downloads[route]
                if not target.is_file():
                    self.send_error(404)
                    return
                stat = target.stat()
                if (stat.st_size, stat.st_mtime_ns, stat.st_ino) != (original_stat.st_size, original_stat.st_mtime_ns, original_stat.st_ino):
                    if digest and file_digest(target) != digest:
                        self.send_error(409, "Download changed; regenerate this preview")
                        return
                stream = target.open("rb")
                length = stat.st_size
                mime = "application/pdf" if target.suffix.lower() == ".pdf" else "application/vnd.openxmlformats-officedocument.presentationml.presentation"
                filename = target.name
            else:
                self.send_error(404)
                return
            with stream:
                self.send_response(200)
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                if filename is None:
                    self.send_header("Content-Security-Policy", "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(length))
                if filename:
                    self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(filename))
                self.end_headers()
                if body:
                    try:
                        copyfileobj(stream, self.wfile)
                    except (BrokenPipeError, ConnectionResetError):
                        pass

        def log_message(self, fmt, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("panel", type=Path)
    cli.add_argument("--port", type=int, default=0)
    args = cli.parse_args()
    try:
        serve(args.panel, args.port)
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError) as error:
        cli.exit(1, str(error) + "\n")
