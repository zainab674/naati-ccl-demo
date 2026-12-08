"""Preview the NAATI course page without PHP:  python -I edubenchmark-site/preview.py edubenchmark-site 8091

Builds the page the way it will run on edubenchmark.com: the live /course/oet page as the shell (their header,
footer, stylesheets and inline scripts), with its content swapped for course/naati-content.php and
course/naati-head.php added to <head>. Tracking, chat and cookie-banner scripts are dropped so a local preview
doesn't report to their analytics.

- /course/naati      -> that page, with $naatiApp set to this server
- files on disk      -> served from the folder (naaticourse.css / .js)
- /api/*             -> forwarded to the local NAATI API (port 8000), so the live-price code runs
- /signup, /enrol/*  -> redirected to the local NAATI app (port 3000)
- anything else      -> redirected to https://edubenchmark.com (their CSS, images, fonts)
"""
import http.server
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(sys.argv[1])
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8091
SELF = f"http://localhost:{PORT}"
KEEP_SCRIPTS = ("jquery", "bootstrap.min.js", "mobilemenunew", "Accordian", "crstickey", "current-year", "mainnavnew")


def php(text: str) -> str:
    text = re.sub(r"<\?php.*?\?>\s*", "", text, flags=re.S)
    return re.sub(r"<\?= (?:htmlspecialchars\()?\$naatiApp\)? \?>", SELF, text)


def build_page() -> str:
    req = urllib.request.Request("https://edubenchmark.com/course/oet", headers={"User-Agent": "Mozilla/5.0"})
    shell = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
    shell = re.sub(r'\s*type="[0-9a-f]+-text/javascript"', "", shell)  # Cloudflare Rocket Loader markers

    def keep(m):
        tag = m.group(0)
        if 'application/ld+json' in tag:
            return ""
        return tag if any(k in tag for k in KEEP_SCRIPTS) else ""
    shell = re.sub(r"<script\b[^>]*>.*?</script>", keep, shell, flags=re.S)
    shell = re.sub(r"<title>.*?</title>", "", shell, flags=re.S)
    # Their floating PRICING button (ours comes with the content)
    shell = shell.replace('<div class="stacti_btn_fixed2"><a href="#pricetable" class="myButton">PRICING</a></div>', "")

    head = php((ROOT / "course" / "naati-head.php").read_text(encoding="utf-8"))
    content = php((ROOT / "course" / "naati-content.php").read_text(encoding="utf-8"))
    start = shell.index('<div class="class-traning oet-writing-correction header_title_bg blue_color_h">')
    end = shell.index("<!-- Dynmic Change-->")
    shell = shell[:start] + content + "\n</div></div></section>\n" + shell[end:]
    return shell.replace("</head>", head + "\n</head>", 1)


class H(http.server.BaseHTTPRequestHandler):
    def send(self, code, body=b"", ctype="text/html; charset=utf-8", headers=()):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/course/naati"):
            return self.send(200, build_page().encode())
        local = ROOT / path.lstrip("/")
        if local.is_file() and local.suffix in (".css", ".js"):
            return self.send(200, local.read_bytes(), "text/css" if local.suffix == ".css" else "text/javascript")
        if path.startswith("/api/"):
            with urllib.request.urlopen(f"http://127.0.0.1:8000{self.path}", timeout=10) as r:
                return self.send(r.status, r.read(), r.headers.get("Content-Type", "application/json"))
        if path.startswith(("/signup", "/enrol/")):
            return self.send(302, headers=[("Location", f"http://localhost:3000{self.path}")])
        return self.send(302, headers=[("Location", f"https://edubenchmark.com{self.path}")])

    def log_message(self, *a):
        pass


http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
