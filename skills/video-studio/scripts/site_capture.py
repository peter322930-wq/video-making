"""Read-only public page walkthrough in a fresh, signed-out Chromium context."""

import ipaddress
import re
import shutil
import socket
from functools import lru_cache
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit
from urllib.request import getproxies

from timeline import check

# Only consider ordinary information links. Never fill a form or invoke a generic button.
DENY = re.compile(
    r"login|log[-_ ]?(in|out)|sign[-_ ]?(in|up|out)|register|oauth|account|session|"
    r"password|passkey|credential|token|secret|unsubscribe|subscribe|invite|verify|"
    r"delete|remove|logout|admin|checkout|cart|order|purchase|download|billing|"
    r"payment|confirm|cancel|submit|upload|authorize|activate|reset|/api/|"
    r"登入|登錄|登录|登出|註冊|注册|訂閱|退訂|付款|結帳|結算|購買|購物|送出|提交|刪除|下載|預約|驗證",
    re.I,
)
INFO = re.compile(
    r"探索|了解|查看|認識|介紹|指南|功能|教學|入門|操作說明|行程|路線|準備|服務|特色|詳情|"
    r"learn|about|overview|guide|features|explore|how it works|docs|documentation|examples|tutorial|more",
    re.I,
)
SECRET = re.compile(
    r"token|auth|password|secret|signature|session|access.key|api.key|code=|email=|@", re.I
)


def origin(url):
    p = urlsplit(url)
    return (p.scheme, p.hostname, p.port or (443 if p.scheme == "https" else 80))


@lru_cache(maxsize=256)
def public_host(host):
    try:
        addresses = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        ips = [ipaddress.ip_address(a[4][0]) for a in addresses]
        return bool(ips) and all(
            ip.is_global and not ip.is_multicast and not ip.is_reserved for ip in ips
        )
    except (OSError, ValueError):
        return False


def allowed(url, local=None, document=True):
    try:
        p = urlsplit(url)
        if (
            p.scheme not in ("https", "http")
            or not p.hostname
            or p.username is not None
            or "\\" in url
            or any(ord(ch) <= 32 for ch in url)
        ):
            return False
        if document and (
            DENY.search(unquote(p.path))
            or SECRET.search(unquote(p.query + p.fragment))
            or "@" in unquote(p.path)
        ):
            return False
        if local:
            return origin(url) == local and p.hostname == "127.0.0.1"
        return p.port in (None, 80, 443) and public_host(p.hostname)
    except ValueError:
        return False


def clean_url(url):
    p = urlsplit(url)
    parts = [
        ("…" if re.search(r"@|[0-9]{7}|[a-zA-Z0-9_-]{30}", unquote(part)) else part)
        for part in p.path.split("/")
    ]
    return urlunsplit((p.scheme, p.netloc, "/".join(parts), "", ""))


def redirect_ok(source, dest, locked):
    if locked:
        return origin(dest) == locked
    scheme, host, port = origin(source)
    target, name, new_port = origin(dest)
    if (scheme == "https" and target != "https") or host.removeprefix("www.") != name.removeprefix(
        "www."
    ):
        return False
    return (scheme, port) == (target, new_port) or (scheme, port, target, new_port) == (
        "http",
        80,
        "https",
        443,
    )


class Reader:
    """Recheck every redirect before fetching it. Serve the final response to Chromium."""

    def __init__(self, url, local):
        self.expected = url
        self.local = local
        self.count = 0
        self.locked = None

    def route(self, route):
        req = route.request
        doc = req.resource_type == "document"
        self.count += 1
        if (
            self.count > 450
            or req.method != "GET"
            or req.resource_type
            not in ("document", "stylesheet", "font", "image", "script", "xhr", "fetch")
        ):
            return route.abort()
        if doc and (
            not self.permit
            or req.frame != self.frame
            or req.url.split("#")[0] != self.expected.split("#")[0]
        ):
            return route.abort()
        if doc:
            self.permit = False
        url = req.url
        for _ in range(6):
            if not allowed(url, self.local, doc):
                break
            if doc and self.locked and origin(url) != self.locked:
                break
            if (
                not doc
                and req.resource_type in ("fetch", "xhr")
                and origin(url) != origin(self.expected)
            ):
                break
            try:
                response = route.fetch(url=url, max_redirects=0, timeout=11000)
            except self.error:
                break
            try:
                if 300 <= response.status < 400:
                    location = response.headers.get("location")
                    if not location:
                        break
                    target = urljoin(url, location)
                    if not allowed(target, self.local, doc):
                        break
                    if doc:
                        if not redirect_ok(url, target, self.locked):
                            break
                        self.redirect = target
                        break
                    if origin(target) != origin(url):
                        break
                    url = target
                    continue
                if doc and (
                    not response.ok
                    or "html" not in response.headers.get("content-type", "").lower()
                    or "refresh" in response.headers
                    or "attachment" in response.headers.get("content-disposition", "").lower()
                ):
                    self.status = response.status
                    break
                return route.fulfill(response=response)
            except ValueError:
                break
            finally:
                response.dispose()
        route.abort()

    def navigate(self, page, url, click=None):
        for _ in range(6):
            self.frame = page.main_frame
            self.permit = True
            if not self.locked:
                url = page.evaluate("(u) => new URL(u).href", url)
            self.expected, self.redirect, self.status = url, None, None
            try:
                if click:
                    click.click(timeout=4000)
                else:
                    page.goto(url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_load_state("domcontentloaded", timeout=10000)
                page.wait_for_timeout(550)
            except self.error as exc:
                if not self.redirect:
                    raise ValueError(
                        f"Page could not be opened (HTTP {self.status or 'unavailable'})."
                    ) from exc
            self.permit = False
            if not self.redirect:
                check(page.url.split("#")[0] == url.split("#")[0], "Unexpected page change")
                check(allowed(page.url, self.local), "Unexpected destination")
                if self.locked:
                    check(origin(page.url) == self.locked, "Unexpected site change")
                self.locked = origin(page.url)
                return
            url, click = self.redirect, None
        raise ValueError("Too many redirects")


# Read only visible text, and target only controls that are actually on screen.
INSPECT = """() => {
 const visible = el => {
   const r = el.getBoundingClientRect(), s = getComputedStyle(el);
   return r.width>1 && r.height>1 && r.top<innerHeight && r.bottom>0 &&
      r.left<innerWidth && r.right>0 && s.visibility==='visible' && +s.opacity>0;
 };
 const text = el => (el.innerText||'').replace(/\\s+/g,' ').trim();
 const first = (q,n=1) => Array.from(document.querySelectorAll(q))
    .find(el => visible(el) && text(el).length>=n);
 const heading = first('h1') || first('main h2, article h2, [role=heading], h2, h3');
 const summary = first('main p,article p,[role=main] p',8) || first('p',8);
 const links = [];
 document.querySelectorAll('a[href],details:not([open])>summary').forEach((el,id) => {
    if(links.length>=50 || !visible(el) || el.closest('form,footer,[contenteditable]') ||
       el.hasAttribute('download') || el.hasAttribute('onclick') ||
       (el.target && el.target !== '_self') || el.getAttribute('role')==='button') return;
    const r=el.getBoundingClientRect(), cx=r.left+r.width/2, cy=r.top+r.height/2;
    if(r.top<0||r.bottom>innerHeight||r.left<0||r.right>innerWidth||
       !el.contains(document.elementFromPoint(cx,cy))) return;
    const label=(el.getAttribute("aria-label") || text(el)).trim();
    if(!label || label.length>50 || r.height>410) return;
    links.push({id,label,href:el.href||'',detail:el.tagName==='SUMMARY',
      main:!!el.closest('main,article,[role=main]'),nav:!!el.closest('nav,header'),
      box:[Math.floor(r.left),Math.floor(r.top),Math.ceil(r.right),Math.ceil(r.bottom)]});
 });
 const blocked=Array.from(document.querySelectorAll('input[type=password],iframe[src*="captcha" i]')).some(visible) ||
   /just a moment|access denied|verify you are human|請完成驗證/i.test(document.title);
 const body=document.body?.innerText.trim()||'';
 return {title:document.title.slice(0,100),heading:heading?text(heading).slice(0,100):'',
   summary:summary?text(summary).slice(0,230):'',links,blocked,empty:!body};
}"""


def choose(links, url, seen, local):
    best, score = None, 0
    for item in links:
        label, dest = item["label"], item["href"]
        if re.fullmatch(
            r"English|Español|Deutsch|Français|日本語|中文|简体中文|繁體中文|首页|首頁|Home|Back|Menu|Next|Previous|[A-Za-z]{2}",
            label,
            re.I,
        ):
            continue
        if DENY.search(label) or "@" in label:
            continue
        if item["detail"]:
            rank = 5
        else:
            if not dest.startswith(("https://", "http://")):
                continue
            if (
                dest in seen
                or urlsplit(dest).hostname != urlsplit(url).hostname
                or not allowed(dest, local)
                or origin(dest) != origin(url)
            ):
                continue
            path = urlsplit(dest)
            if path.query or re.search(r"\.(?!html?$|aspx?$|php$)[a-z0-9]{1,6}$", path.path, re.I):
                continue
            if path.fragment and not path.fragment.strip("#/"):
                continue
            info = bool(INFO.search(label))
            if not info and not item["main"]:
                continue
            rank = 5 * info + 3 * item["main"] - 2 * item["nav"]
        if rank > score:
            best, score = item, rank
    return best


def inspect_page(page):
    page.wait_for_timeout(180)
    data = page.evaluate(INSPECT)
    check(not data["blocked"] and not data["empty"], "Empty page or sign-in / verification wall")
    return data


def walk(page, reader, url, folder, steps):
    scenes, seen = [], set()

    def snap(kind, data, label="", box=None):
        check(not page.evaluate(INSPECT)["blocked"], "Sign-in / verification wall")
        record = {k: data[k] for k in ("title", "heading", "summary")}
        name = f"{len(scenes) + 1:02}.png"
        page.screenshot(path=folder / name, animations="disabled", timeout=10000)
        scenes.append(
            dict(record, file=name, kind=kind, url=clean_url(page.url), label=label, box=box)
        )

    reader.navigate(page, url)
    data = inspect_page(page)
    snap("start", data)
    for _ in range(steps):
        seen.add(page.url)
        links = [x for x in data["links"] if not reader.javascript or not x["detail"]]
        item = choose(links, page.url, seen, reader.local)
        if not item:
            before = page.evaluate("scrollY")
            page.mouse.wheel(0, 455)
            page.wait_for_timeout(370)
            if page.evaluate("scrollY") < before + 80:
                break
            data = inspect_page(page)
            snap("scroll", data)
            continue
        link = page.locator("a[href],details:not([open])>summary").nth(item["id"])
        try:
            if not reader.javascript:
                link.hover(timeout=2500)
            current = inspect_page(page)
            found = next(
                (
                    v
                    for v in current["links"]
                    if all(v[key] == item[key] for key in ("id", "href", "label", "detail"))
                ),
                None,
            )
            if not found:
                break
            x, y, r, b = found["box"]
            x, y = max(0, x - 8), max(0, y - 8)
            snap("link", data, item["label"], [x, y, min(r + 8, 1280) - x, min(b + 8, 600) - y])
            if item["detail"]:
                link.click(timeout=3000)
                data = inspect_page(page)
                content = page.evaluate(
                    """id => {
                    const d = [...document.querySelectorAll('details[open]')].find(
                      n => n.querySelector('summary')?.innerText.trim()===id);
                    return d?.innerText.trim().slice(id.length).trim().slice(0,230)
                }""",
                    item["label"],
                )
                check(content, "Disclosure did not open")
                data.update(heading=item["label"], summary=content)
            else:
                prev = page.url
                reader.navigate(page, item["href"], None if reader.javascript else link)
                data = inspect_page(page)
                check(page.url != prev and page.url not in seen, "Link did not advance")
            snap("detail" if item["detail"] else "page", data, item["label"])
        except (reader.error, ValueError):
            # Never narrate an action if we could not verify a result.
            if scenes[-1]["kind"] == "link":
                (folder / scenes.pop()["file"]).unlink()
            break
    return scenes


def capture(url, folder, steps=3, demo=False, browser=None, javascript=False):
    """Only the explicit loopback demo can access a local fixture."""
    local = origin(url) if demo else None
    check(
        allowed(url, local),
        "Expected a public HTTP(S) page without credentials or private addresses",
    )
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError as exc:
        raise ValueError("Install requirements-site.txt and Playwright Chromium") from exc

    folder.mkdir()
    reader = Reader(url, local)
    reader.error = Error
    reader.javascript = javascript
    try:
        return _run(sync_playwright, reader, browser, demo, javascript, url, folder, steps)
    except Error as exc:
        raise ValueError(
            "Chromium could not capture this page. Check the browser installation, network and site accessibility."
        ) from exc


def _run(sync_playwright, reader, browser, demo, javascript, url, folder, steps):
    with sync_playwright() as api:
        executable = browser or shutil.which("chromium") or shutil.which("google-chrome")
        proxy = None if demo else getproxies().get("https")
        instance = api.chromium.launch(
            headless=True,
            executable_path=executable,
            proxy={"server": proxy} if proxy else None,
        )
        try:
            context = instance.new_context(
                viewport={"width": 1280, "height": 600},
                locale="zh-TW",
                java_script_enabled=javascript,
                reduced_motion="reduce",
                accept_downloads=False,
                service_workers="block",
            )
            context.route("**/*", reader.route)
            context.route_web_socket("**/*", lambda ws: ws.close())
            page = context.new_page()
            page.on("popup", lambda p: p.close())
            page.on("dialog", lambda d: d.dismiss())
            page.set_default_timeout(10000)
            return walk(page, reader, url, folder, steps)
        finally:
            instance.close()
