"""Owner-only user creation on a systemd-provided private Unix socket."""
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
import secrets
import socket
from urllib.parse import parse_qs

from bootstrap import email_address
from gateway import hostname
from user_admin import PRIVATE, create_user, read_settings

PATH = "/user-management/"
TOKEN = secrets.token_urlsafe(32)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def page(self, code, message="", form=False):
        body = '<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8"><title>مدیریت کاربران</title>'
        body += '<h1>مدیریت کاربران</h1><a href="/projects/">پروژه‌ها</a>'
        if message:
            body += f"<p>{escape(message)}</p>"
        if form:
            subject = self.headers.get("X-30NA-User-Subject", "")
            if subject:
                body += f"<p>شناسهٔ نشست مالک برای اتصال داشبورد: <code>{escape(subject)}</code></p>"
            body += (f'<form method="post" action="{PATH}">'
                     f'<input type="hidden" name="csrf" value="{TOKEN}">'
                     '<p><label>ایمیل <input type="email" name="email" required></label></p>'
                     '<p><label>رمز موقت <input type="password" name="password" autocomplete="new-password" maxlength="256" required></label></p>'
                     '<p><label><input type="checkbox" name="verified" value="yes" required> مالکیت ایمیل را تأیید کرده‌ام</label></p>'
                     '<button>ساخت کاربر</button></form>')
        data = (body + "</html>").encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def authorized(self):
        if self.path != PATH:
            self.page(404)
            return False
        if self.headers.get("X-30NA-Owner-Email", "").lower() != self.server.operator:
            self.page(403, "دسترسی فقط برای مالک Login مجاز است.")
            return False
        return True

    def do_GET(self):
        if self.authorized():
            self.page(200, form=True)

    def do_POST(self):
        if not self.authorized():
            return
        if self.headers.get("Origin") != f"https://{self.server.domain}":
            self.page(403)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if not 0 < size <= 4096 or self.headers.get_content_type() != "application/x-www-form-urlencoded":
            self.page(400)
            return
        try:
            fields = parse_qs(self.rfile.read(size).decode(), max_num_fields=4)
            if set(fields) != {"csrf", "email", "password", "verified"} or any(len(v) != 1 for v in fields.values()):
                raise ValueError
            if not secrets.compare_digest(fields["csrf"][0].encode(), TOKEN.encode()):
                self.page(403)
                return
            email = email_address(fields["email"][0])
            password = fields["password"][0]
            if (fields["verified"] != ["yes"] or not 1 <= len(password) <= 256
                    or email.rsplit("@", 1)[1].lower() != self.server.allowed):
                raise ValueError
        except Exception:
            self.page(400, "ایمیل یا رمز موقت نامعتبر است.", form=True)
            return
        try:
            create_user(self.server.domain, read_settings(PRIVATE / "keycloak.env"), email, password)
        except Exception:
            self.page(409, "ساخت کاربر انجام نشد. ایمیل تکراری یا خطای Keycloak را بررسی کنید.", form=True)
            return
        self.page(201, f"کاربر {email} ساخته شد. تغییر رمز در اولین ورود الزامی است.", form=True)


def main():
    if int(os.environ.get("LISTEN_PID", "0")) != os.getpid() or os.environ.get("LISTEN_FDS") != "1":
        raise RuntimeError("Run via the private systemd socket.")
    installation = read_settings(PRIVATE / "installation")
    with HTTPServer(("localhost", 0), Handler, bind_and_activate=False) as server:
        server.socket.close()
        server.socket = socket.socket(fileno=3)
        server.domain = hostname(installation["domain"])
        server.operator = email_address(installation["operator"]).lower()
        server.allowed = read_settings(PRIVATE / "proxy.env")["OAUTH2_PROXY_EMAIL_DOMAINS"].lower()
        server.serve_forever()


if __name__ == "__main__":
    main()
