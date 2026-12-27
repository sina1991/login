"""Shared Login administration on a systemd-provided private Unix socket."""
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
import hashlib
import http.client
import re
import tempfile
from pathlib import Path
import secrets
import socket
from urllib.parse import parse_qs, unquote
from posixpath import normpath

from bootstrap import email_address
from gateway import hostname, catalog
from user_admin import PRIVATE, create_user, read_settings, lookup, manage, list_user_emails

PATH = "/user-management/"
TOKEN = secrets.token_urlsafe(32)


STATE = Path("/var/lib/30na-user-management")


def flag(email, role):
    return STATE / (role + "-" + hashlib.sha256(email.lower().encode()).hexdigest())


def account_email(value, allowed):
    value = value.strip().lower()
    if "@" not in value:
        value = f"{value}@{allowed}"
    email = email_address(value)
    if email.rpartition("@")[2] != allowed:
        raise ValueError("Account is outside the configured domain.")
    return email


def controls(options):
    return (f'<input type="hidden" name="csrf" value="{TOKEN}">'
            '<label>انتخاب کاربر <select name="email" required>'
            '<option value="">انتخاب کنید</option>' + options + '</select></label> ')


def projects():
    database = Path("/var/lib/30na-login/projects.sqlite3")
    if not database.is_file():
        return {}
    return {project: title for project, title, _ in catalog(database)
            if re.fullmatch(r"[a-z][a-z0-9-]{0,62}", project)}


def project_allowed(email, operator, project):
    if email.lower() == operator or flag(email, "admin").exists():
        return True
    if flag(email, "deny-" + project).exists():
        return False
    mode = flag(email, "access")
    if mode.exists():
        return (mode.read_text() == "full" or flag(email, "allow-" + project).exists())
    # Existing users retain previously available projects. Dashboard access
    # requires an explicit grant until a mode is selected.
    return project != "linux-mt5" or flag(email, "allow-linux-mt5").exists()


def project_form(options):
    choices = projects()
    if not choices:
        return ""
    project_options = "".join(f'<option value="{key}">{escape(title)}</option>' for key, title in choices.items())
    return (f'<h2>دسترسی پروژه‌ها</h2><form method="post" action="{PATH}">' + controls(options) +
            f'<select name="project">{project_options}</select>'
            '<button name="action" value="allow">اعطای دسترسی</button>'
            '<button name="action" value="deny">لغو دسترسی</button></form>')


def management_forms(options):
    return (f'<h2>مدیریت دسترسی</h2><form method="post" action="{PATH}">' + controls(options) +
            '<select name="action"><option value="disable">غیرفعال‌سازی</option>'
            '<option value="enable">فعال‌سازی</option>'
            '<option value="full">دسترسی کامل پروژه‌ها</option>'
            '<option value="limited">فقط پروژه‌های مجاز</option>'
            '<option value="admin">ارتقا به مدیر کل</option>'
            '<option value="member">تغییر به کاربر عادی</option></select>'
            '<button>اعمال تغییر</button></form>'
            f'<h2>بازنشانی رمز</h2><form method="post" action="{PATH}">' + controls(options) +
            '<input type="password" name="password" required maxlength="256" autocomplete="new-password">'
            '<button name="action" value="reset">تعیین رمز موقت</button></form>')


def change_account(domain, email, action, password, project=""):
    user = lookup(domain, email)
    if not re.fullmatch(r"[a-zA-Z0-9-]+", user["id"]):
        raise ValueError
    endpoint = "/" + user["id"]
    blocked = flag(email, "disabled")
    if action in ("full", "limited"):
        with tempfile.NamedTemporaryFile(mode="w", dir=STATE, delete=False) as pending:
            pending.write(action)
        os.replace(pending.name, flag(email, "access"))
    elif action in ("allow", "deny") and project in projects():
        # Write the denying side first so a partial operation fails closed.
        allow = flag(email, "allow-" + project)
        deny = flag(email, "deny-" + project)
        if action == "deny":
            deny.touch(mode=0o600)
            allow.unlink(missing_ok=True)
        else:
            allow.touch(mode=0o600)
            deny.unlink(missing_ok=True)
    elif action == "disable":
        blocked.touch(mode=0o600)
        manage(domain, "PUT", endpoint, {"enabled": False})
        manage(domain, "POST", endpoint + "/logout")
    elif action == "enable":
        manage(domain, "PUT", endpoint, {"enabled": True})
        blocked.unlink(missing_ok=True)
    elif action == "admin":
        if not user["enabled"] or not user["emailVerified"]:
            raise ValueError
        flag(email, "admin").touch(mode=0o600)
    elif action == "member":
        flag(email, "admin").unlink(missing_ok=True)
    elif action == "reset" and 1 <= len(password) <= 256:
        manage(domain, "PUT", endpoint + "/reset-password",
               {"type": "password", "value": password, "temporary": True})
        manage(domain, "POST", endpoint + "/logout")
    else:
        raise ValueError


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
            if self.email == self.server.operator and (STATE / "pending").exists() and subject:
                challenge = (STATE / "pending").read_text().strip()
                body += (f'<form method="post" action="{PATH}">'
                         f'<input type="hidden" name="csrf" value="{TOKEN}">'
                         f'<button name="approve" value="{escape(challenge)}">Confirm installation</button></form>')
            elif (subject and self.email == self.server.operator
                  and not (PRIVATE / "interactive").exists()
                  and not (PRIVATE.parent / "mt5-owner.env").exists()):
                body += f"<p>شناسهٔ نشست مالک برای اتصال داشبورد: <code>{escape(subject)}</code></p>"
            body += (f'<form method="post" action="{PATH}">'
                     f'<input type="hidden" name="csrf" value="{TOKEN}">'
                     f'<p><label>نام کاربری یا ایمیل <input type="text" name="email" required maxlength="254"></label> '
                     f'<small>نام کوتاه با دامنهٔ @{escape(self.server.allowed)} ثبت می‌شود.</small></p>'
                     '<p><label>رمز موقت <input type="password" name="password" autocomplete="new-password" maxlength="256" required></label></p>'
                     '<p><label><input type="checkbox" name="verified" value="yes" required> مالکیت ایمیل را تأیید کرده‌ام</label></p>'
                     '<label>نقش <select name="role"><option value="member">کاربر عادی</option>'
                     '<option value="admin">مدیر کل</option></select></label>'
                     '<button>ساخت حساب</button></form>')
            try:
                emails = list_user_emails(self.server.domain, self.server.allowed)
            except (OSError, KeyError, ValueError, http.client.HTTPException):
                body += "<p>فهرست کاربران در دسترس نیست. صفحه را دوباره بارگیری کنید.</p>"
            else:
                options = "".join(f'<option value="{escape(email)}">{escape(email)}</option>'
                                  for email in emails if email not in (self.email, self.server.operator))
                if options:
                    body += management_forms(options) + project_form(options)
                else:
                    body += "<p>حساب دیگری برای مدیریت وجود ندارد.</p>"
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
        self.email = self.headers.get("X-30NA-Owner-Email", "").lower()
        if (not self.email or flag(self.email, "disabled").exists() or
                (self.email != self.server.operator and not flag(self.email, "admin").exists())):
            self.page(403, "ورود با حساب مدیر لازم است.")
            return False
        return True

    def session_check(self):
        # Only the internal Nginx subrequest can reach this private socket.
        proxy = http.client.HTTPConnection("127.0.0.1", 4180, timeout=5)
        try:
            proxy.request("GET", "/oauth2/auth", headers={
                "Cookie": self.headers.get("Cookie", ""), "Host": self.server.domain,
                "X-Forwarded-Proto": "https"})
            result = proxy.getresponse()
            email = result.getheader("X-Auth-Request-Email")
            subject = result.getheader("X-Auth-Request-User")
            route = self.headers.get("X-30NA-Route", "").split("?", 1)[0]
            project = normpath(unquote(route)).strip("/").split("/", 1)[0]
            if result.status == 401:
                self.send_response(401)
            elif result.status != 202 or not email or not subject:
                self.send_response(503)
            elif flag(email, "disabled").exists() or (
                    (project == "linux-mt5" or project in projects())
                    and not project_allowed(email, self.server.operator, project)):
                self.send_response(403)
            else:
                binding = None
                if project == "linux-mt5":
                    # The existing private dashboard expects its configured binding.
                    # The browser identity and other projects' headers remain distinct.
                    binding = read_settings(PRIVATE.parent / "mt5-owner.env")["MT5_LOGIN_SUBJECT"]
                    if not re.fullmatch(r"[A-Za-z0-9._@:+-]+", binding):
                        raise ValueError("Invalid dashboard binding.")
                self.send_response(202)
                if binding:
                    self.send_header("X-30NA-Dashboard-Binding", binding)
                self.send_header("X-Auth-Request-Email", email)
                self.send_header("X-Auth-Request-User", subject)
            self.end_headers()
        except (OSError, ValueError, KeyError, http.client.HTTPException):
            self.send_response(503)
            self.end_headers()
        finally:
            proxy.close()

    def do_GET(self):
        if self.path == "/session-check":
            return self.session_check()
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
            fields = parse_qs(self.rfile.read(size).decode(), max_num_fields=5)
            if "csrf" not in fields or any(len(v) != 1 for v in fields.values()):
                raise ValueError
            if not secrets.compare_digest(fields["csrf"][0].encode(), TOKEN.encode()):
                self.page(403)
                return
            if set(fields) == {"csrf", "approve"}:
                subject = self.headers.get("X-30NA-User-Subject", "")
                challenge = (STATE / "pending").read_text().strip()
                if (self.email != self.server.operator or fields["approve"] != [challenge]
                        or not re.fullmatch(r"[A-Za-z0-9._@:+-]+", subject)):
                    self.page(403)
                    return
                with tempfile.NamedTemporaryFile(mode="w", dir=STATE, delete=False) as proof:
                    proof.write(challenge + " " + subject)
                os.replace(proof.name, STATE / "approval")
                self.page(200, "تأیید شد. به منوی نصب برگردید.", form=True)
                return
            email = account_email(fields["email"][0], self.server.allowed)
            if email == self.server.operator:
                raise ValueError
            if "action" in fields:
                if email == self.email:
                    raise ValueError
                change_account(self.server.domain, email, fields["action"][0], fields.get("password", [""])[0],
                               fields.get("project", [""])[0])
                self.page(200, "تغییر دسترسی ثبت شد.", form=True)
                return
            role = fields.pop("role", ["member"])[0]
            if role not in ("member", "admin") or set(fields) != {"email", "password", "verified", "csrf"}:
                raise ValueError
            password = fields["password"][0]
            if fields["verified"] != ["yes"] or not 1 <= len(password) <= 256:
                raise ValueError
        except Exception:
            self.page(400, "درخواست انجام نشد. حساب، رمز موقت و دسترسی را بررسی کنید.", form=True)
            return
        try:
            create_user(self.server.domain, read_settings(PRIVATE / "keycloak.env"), email, password)
            if role == "admin":
                flag(email, "admin").touch(mode=0o600)
        except Exception:
            self.page(409, "ساخت کاربر انجام نشد. ایمیل تکراری یا خطای Keycloak را بررسی کنید.", form=True)
            return
        label = "مدیر کل" if role == "admin" else "کاربر"
        self.page(201, f"{label} {email} ساخته شد. تغییر رمز در اولین ورود الزامی است.", form=True)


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
