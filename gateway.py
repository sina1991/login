"""Render Nginx ingress and the project portal for an existing OIDC issuer."""

import argparse
from contextlib import closing
from html import escape
from pathlib import Path
import re
import sqlite3

from registry import SCHEMA_VERSION


def hostname(value):
    if len(value) > 253 or "." not in value or not all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
        for label in value.split(".")
    ):
        raise argparse.ArgumentTypeError("A lowercase DNS hostname is required.")
    return value


def catalog(path):
    uri = path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
            raise ValueError("Unsupported catalog schema.")
        return db.execute("SELECT project_id, title, url FROM projects ORDER BY project_id").fetchall()


PROJECT_TITLES = {
    "hpr": "HPR - Gold/USD",
    "hpr-eurousd": "HPR - Euro/USD",
    "hprtest": "HPR Test",
    "hpr-historical-data": "HPR Historical Data",
}


def portal_projects(projects, domain):
    by_id = {project_id: (title, url) for project_id, title, url in projects}
    ordered = [project_id for project_id in PROJECT_TITLES if project_id in by_id]
    ordered.extend(project_id for project_id in by_id if project_id not in PROJECT_TITLES)
    links = []
    hprtest_url = f"https://{domain}/hprtest/"
    for project_id in ordered:
        title, url = by_id[project_id]
        links.append((PROJECT_TITLES.get(project_id, title), url))
        if project_id == "hprtest" and url == hprtest_url:
            links.append(("راهنمای کندلی HPR", hprtest_url + "research/strategy-guides"))
    return links


# Ordered to match HPR Research Pipeline stage IDs.
HPR_PIPELINE_STAGES = (
    ("historical_data", "Historical Data"),
    ("strategy_configuration", "Strategy Configuration"),
    ("backtest_quality", "Backtest Quality & Execution"),
    ("optimization", "Optimization"),
    ("scenario_selection", "Advanced Scenario Selection"),
    ("oos", "Out-of-Sample"),
    ("robustness", "Robustness"),
    ("final_validation", "Final Validation"),
    ("forward_paper", "Forward / Paper"),
    ("final_report", "Final Report"),
)


def render_portal(projects, local_issuer=False):
    def item(title, url):
        return f'<a href="{escape(url, quote=True)}">{escape(title)}</a>'

    links = []
    for title, url in projects:
        if not url.startswith("https://"):
            continue
        if title == PROJECT_TITLES["hpr-historical-data"] and url.endswith("/hpr-historical-data/"):
            pipeline = url + "research-pipeline/"
            children = "".join(
                f"<li>{item(label, pipeline + 'stages/' + stage)}</li>"
                for stage, label in HPR_PIPELINE_STAGES
            )
            links.append(
                f"<li>{item(title, url)}"
                f"<p>{item('HPR Research Pipeline', pipeline)}</p>"
                f'<ol aria-label="Research Pipeline">{children}</ol></li>'
            )
        else:
            links.append(f"<li>{item(title, url)}</li>")
    links = "".join(links)
    logout_link = PROJECTS_LOGOUT_LINK if local_issuer else ""
    return (
        '<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>پروژه‌های 30nA</title><h1>پروژه‌های 30nA</h1>'
        f'{logout_link}<ul>{links}</ul></html>\n'
    )


PROJECTS_LOGOUT_LINK = '<nav><a href="/logout/">خروج از حساب</a></nav>'
LOGIN_CLIENT_ID = "30na-gateway"
LOGOUT_REDIRECT_ATTRIBUTE = "post.logout.redirect.uris"
LOGIN_PATH = "/login/"
LOGOUT_ROUTE_WITHOUT_RETURN = """
    location = /logout/ {
        add_header Cache-Control "no-store" always;
        set $login_logout_uri "/oauth2/sign_out?rd=%2Fid%2Frealms%2F30na%2Fprotocol%2Fopenid-connect%2Flogout%3Fclient_id%3D30na-gateway";
        proxy_pass http://127.0.0.1:4180$login_logout_uri;
    }
"""
# OAuth2 Proxy decodes rd first, then Keycloak decodes its redirect parameter.
LOGOUT_ROUTE = LOGOUT_ROUTE_WITHOUT_RETURN.replace(
    f"%3D{LOGIN_CLIENT_ID}",
    f"%3D{LOGIN_CLIENT_ID}%26post_logout_redirect_uri%3Dhttps%253A%252F%252F$server_name%252Flogin%252F",
)

USER_MANAGEMENT_LINK = '<li><a href="/user-management/">مدیریت کاربران</a></li>'
USER_MANAGEMENT_ROUTE = """
    location = /user-management/ {
        auth_request /oauth2/auth;
        error_page 401 =302 /login/;
        auth_request_set $login_owner_email $upstream_http_x_auth_request_email;
        auth_request_set $login_user_subject $upstream_http_x_auth_request_user;
        client_max_body_size 4k;
        proxy_pass_request_headers off;
        proxy_set_header Host localhost;
        proxy_set_header Origin $http_origin;
        proxy_set_header Content-Type $content_type;
        proxy_set_header X-30NA-Owner-Email $login_owner_email;
        proxy_set_header X-30NA-User-Subject $login_user_subject;
        proxy_pass http://unix:/run/30na-user-management.sock:;
    }
"""


AUTH_PROXY = "http://unix:/run/30na-user-management.sock:/session-check"
LEGACY_AUTH_PROXY = "http://127.0.0.1:4180"
LEGACY_MT5_BINDING = "auth_request_set $mt5_subject $upstream_http_x_auth_request_user;"
MT5_BINDING = "auth_request_set $mt5_subject $upstream_http_x_30na_dashboard_binding;"


def render_nginx(domain, hpr, local_issuer=False, interactive=False):
    auth = AUTH_PROXY if local_issuer or interactive else LEGACY_AUTH_PROXY
    issuer = KEYCLOAK_ROUTES if local_issuer else ""
    return f"""# Generated by 30nA login.
server {{
    listen 443 ssl;
    server_name {domain};
    ssl_certificate /etc/letsencrypt/live/{domain}/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/{domain}/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    server_tokens off;

    # OAuth callback requests carry a short-lived authorization code.
    access_log off;

    proxy_set_header Host {domain};
    proxy_set_header X-Forwarded-Host {domain};
    proxy_set_header X-Forwarded-Proto https;
    proxy_set_header X-Forwarded-Port 443;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header Forwarded "";
    proxy_set_header X-Forwarded-Uri $request_uri;


    location = /oauth2/auth {{
        internal;
        proxy_pass {auth};
        proxy_set_header X-30NA-Route $request_uri;
        proxy_pass_request_body off;
        proxy_set_header Content-Length "";
        proxy_set_header Host {domain};
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header Authorization "";
        proxy_set_header X-HPR-User "";
        proxy_set_header X-Auth-Request-User "";
    }}

    location = /oauth2/sign_in {{ return 302 /login/; }}
    location = /oauth2/start {{ proxy_pass http://127.0.0.1:4180; }}
    location = /oauth2/callback {{ proxy_pass http://127.0.0.1:4180; }}

    location = / {{ return 302 /projects/; }}
    location = /login {{ return 308 /login/; }}
    location = /login/ {{ return 302 /oauth2/start?rd=%2Fprojects%2F; }}
    location = /projects/ {{
        auth_request /oauth2/auth;
        error_page 401 =302 /login/;
        root /var/lib/30na-login/web;
        try_files /projects.html =404;
        default_type text/html;
        add_header Cache-Control "no-store" always;
    }}
{hpr}{issuer}{(LOGOUT_ROUTE + USER_MANAGEMENT_ROUTE) if local_issuer else ''}
    location / {{ return 404; }}
}}
"""


HPR_ROUTES = """
    location = /hpr/ {
        auth_request /oauth2/auth;
        error_page 401 =302 /login/;
        root /var/lib/30na-login/web;
        try_files /hpr.html =404;
        default_type text/html;
        add_header Cache-Control "no-store" always;
    }
    location ^~ /hpr/api/v1/ {
        auth_request /oauth2/auth;
        proxy_set_header Host 127.0.0.1;
        proxy_set_header Authorization "";
        proxy_set_header Cookie "";
        proxy_set_header X-Forwarded-For "";
        proxy_set_header X-Forwarded-Proto "";
        proxy_pass http://127.0.0.1:18080/api/v1/;
        add_header Cache-Control "no-store" always;
    }
"""


RESEARCH_LOCATION = """
    location MODIFIER PATH {
        auth_request /oauth2/auth;
        LOGIN_REDIRECT
        proxy_set_header Host 127.0.0.1;
        proxy_set_header Authorization "";
        proxy_set_header Cookie "";
        auth_request_set $hpr_account $upstream_http_x_auth_request_user;
        proxy_set_header X-HPR-User $hpr_account;
        proxy_set_header X-HPR-Operator "";
        proxy_pass http://127.0.0.1:8766UPSTREAM_PATH;
        add_header Cache-Control "no-store" always;
    }
"""


def research_routes():
    locations = (
        ("=", "/hpr/", "/", "error_page 401 =302 /login/;"),
        ("^~", "/research/", "", ""),
        ("=", "/watch", "", "error_page 401 =302 /login/;"),
        ("^~", "/watch/", "", ""),
    )
    return "".join(
        RESEARCH_LOCATION.replace("MODIFIER", modifier).replace("UPSTREAM_PATH", upstream)
        .replace("PATH", path).replace("LOGIN_REDIRECT", redirect)
        for modifier, path, upstream, redirect in locations
    )


HPRTEST_ROUTES = """
    location = /hprtest { return 308 /hprtest/; }
    location = /hprtest/ {
        auth_request /oauth2/auth;
        error_page 401 =302 /login/;
        proxy_set_header Host 127.0.0.1;
        proxy_set_header Authorization "";
        proxy_set_header Cookie "";
        auth_request_set $hpr_account $upstream_http_x_auth_request_user;
        proxy_set_header X-HPR-User $hpr_account;
        proxy_set_header X-HPR-Operator "";
        proxy_pass http://127.0.0.1:8767/;
        add_header Cache-Control "no-store" always;
    }
    location ^~ /hprtest/ {
        auth_request /oauth2/auth;
        proxy_set_header Host 127.0.0.1;
        proxy_set_header Authorization "";
        proxy_set_header Cookie "";
        auth_request_set $hpr_account $upstream_http_x_auth_request_user;
        proxy_set_header X-HPR-User $hpr_account;
        proxy_set_header X-HPR-Operator "";
        proxy_pass http://127.0.0.1:8767/;
        add_header Cache-Control "no-store" always;
    }
"""


KEYCLOAK_ROUTES = """
    location ^~ /id/realms/30na/ {
        proxy_pass http://127.0.0.1:4181;
    }
    location ^~ /id/resources/ {
        proxy_pass http://127.0.0.1:4181;
    }
"""


MT5_ROUTES = f"""
    location = /linux-mt5 {{ return 308 /linux-mt5/; }}
    location ^~ /linux-mt5/ {{
        auth_request /oauth2/auth;
        error_page 401 =302 /login/;
        {MT5_BINDING}
        limit_except GET {{ deny all; }}
        proxy_pass_request_headers off;
        proxy_pass_request_body off;
        proxy_set_header Content-Length "";
        proxy_set_header Host localhost;
        proxy_set_header X-MT5-Subject $mt5_subject;
        proxy_pass http://unix:/run/linux-mt5-dashboard.sock:/;
    }}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain", required=True, type=hostname)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--local-issuer", action="store_true")
    parser.add_argument("--interactive", action="store_true")
    parser.add_argument("--research", action="store_true")
    args = parser.parse_args()
    projects = catalog(args.db)
    hpr_url = f"https://{args.domain}/hpr/"
    hpr = any(project_id == "hpr" and url == hpr_url for project_id, _, url in projects)
    if args.research and not hpr:
        parser.error("--research requires a registered HPR project")
    hpr_routes = HPR_ROUTES if hpr else ""
    if args.research:
        hpr_routes = research_routes() + HPR_ROUTES[HPR_ROUTES.index("    location ^~ /hpr/api"):]

    registered = {(project_id, url) for project_id, _, url in projects}
    for project_id, port in (("hprtest", "8767"), ("hpr-eurousd", "8768"), ("hpr-historical-data", "8769"), ("hpr-eurusd-test", "8779")):
        if (project_id, f"https://{args.domain}/{project_id}/") in registered:
            routes = HPRTEST_ROUTES.replace("hprtest", project_id).replace("8767", port)
            if project_id == "hpr-historical-data":
                routes = routes.replace("        proxy_pass http://127.0.0.1:8769/;", "        client_max_body_size 16m;\n        proxy_read_timeout 600s;\n        proxy_pass http://127.0.0.1:8769/;")
            hpr_routes += routes

    if ("linux-mt5", f"https://{args.domain}/linux-mt5/") in registered:
        hpr_routes += (MT5_ROUTES if args.local_issuer or args.interactive
                       else MT5_ROUTES.replace(MT5_BINDING, LEGACY_MT5_BINDING))
    args.output.mkdir()
    portal = render_portal(portal_projects(projects, args.domain), args.local_issuer)
    if args.local_issuer:
        portal = portal.replace("<ul>", "<ul>" + USER_MANAGEMENT_LINK, 1)
    (args.output / "projects.html").write_text(portal, encoding="utf-8")
    (args.output / "nginx.conf").write_text(
        render_nginx(args.domain, hpr_routes, args.local_issuer, args.interactive), encoding="utf-8"
    )
    if hpr:
        page = Path(__file__).with_name("hpr.html")
        (args.output / "hpr.html").write_text(page.read_text(encoding="utf-8"), encoding="utf-8")


if __name__ == "__main__":
    main()
