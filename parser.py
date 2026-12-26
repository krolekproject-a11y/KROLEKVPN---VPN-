#!/usr/bin/env python3
"""Берёт подписки wl/bl, проверяет через Xray, переименовывает и пишет sub.txt."""
from datetime import datetime, timedelta, timezone
import select, sys, termios
from concurrent.futures import wait, FIRST_COMPLETED
import base64, json, os, re, shutil, socket, subprocess, tempfile, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, parse_qs, unquote, quote

SOURCES = [  # белый первым: дубли останутся в нём
    ("https://hub.mos.ru/rkp/subs/-/raw/main/wl", "Белый список 🏳️"),
    ("https://hub.mos.ru/rkp/subs/-/raw/main/bl", "Черный список 🏴"),
    ("https://sub.vlessfo.ru/vlessforu/working_configs.txt", None),  # метка по названию
]
ANNOUNCE = ("Черный список 🏴 - обычный VPN.\n"
            "Белый список 🏳️ - обход глушилок.\n"
            "Подробнее прочитайте здесь ↗️")
ANNOUNCE_URL = ""  # ссылка для «здесь»
THREADS = 60 if os.getenv("GITHUB_ACTIONS") else 10  # на Android больше не стоит
XRAY = shutil.which("xray") or os.path.abspath("xray")
HYSTERIA = shutil.which("hysteria") or os.path.abspath("hysteria")
HY = ("hysteria2://", "hy2://")
LINK = re.compile(r"(?:vless|vmess|trojan|ss|hysteria2|hy2)://[^\r\n]+")


def now_msk():
    return datetime.now(timezone(timedelta(hours=3)))


HOLIDAY = (now_msk().month, now_msk().day) in ((12, 31), (1, 1))
if HOLIDAY:  # в праздники больше источников
    RKP = "https://raw.githubusercontent.com/RKPchannel/RKP_bypass_configs/main/"
    SOURCES += [(RKP + "whitelist.txt", "Белый список 🏳️"), (RKP + "blacklist.txt", "Черный список 🏴")]


def rename(link, name):
    if link.startswith("vmess://"):
        j = json.loads(b64(link[8:]))
        j["ps"] = name
        return "vmess://" + base64.b64encode(json.dumps(j).encode()).decode()
    return link.split("#")[0] + "#" + quote(name)


def decorate(links):  # особые названия трёх первых рабочих серверов
    names = ["📅❄️Праздничные серверы уже здесь" if HOLIDAY else "📅❄️Больше серверов будут 31.12",
             "📅🔄Обновлено: " + now_msk().strftime("%d.%m %H:%M") + " МСК",
             "⏳🔄Трафик: безлимит"]
    return [rename(l, n) for l, n in zip(links, names)] + links[3:]


def b64(s):
    s = s.strip()
    return base64.b64decode(s.replace("-", "+").replace("_", "/") + "=" * (-len(s) % 4)).decode("utf-8", "ignore")


def fetch(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "v2rayNG"})
        text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
        if "://" not in text:
            text = b64("".join(text.split()))
        found = [m.strip() for m in LINK.findall(text)]
        print(f"{len(found):5}  {url}")
        return found
    except Exception as e:
        print(f"ошибка {url}: {e}")
        return []


def outbound(link):
    scheme = link.split("://")[0]
    if scheme == "vmess":
        j = json.loads(b64(link[8:].split("#")[0]))
        q = {"type": j.get("net"), "security": j.get("tls"), "sni": j.get("sni") or j.get("host"),
             "host": j.get("host"), "path": j.get("path"), "serviceName": j.get("path"),
             "headerType": j.get("type"), "fp": j.get("fp"), "alpn": j.get("alpn")}
        settings = {"vnext": [{"address": j["add"], "port": int(j["port"]),
                    "users": [{"id": j["id"], "security": j.get("scy") or "auto"}]}]}
        protocol = "vmess"
    else:
        u = urlsplit(link)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if scheme == "ss":
            if u.username:
                cred = unquote(u.username)
                if ":" not in cred and u.password is None:
                    cred = b64(cred)
                elif u.password is not None:
                    cred += ":" + unquote(u.password)
                host, port = u.hostname, u.port
            else:
                cred, hp = b64(link[5:].split("#")[0].split("?")[0]).rsplit("@", 1)
                host, port = hp.rsplit(":", 1)
            method, password = cred.split(":", 1)
            return {"protocol": "shadowsocks", "settings": {"servers": [
                {"address": host, "port": int(port), "method": method, "password": password}]}}
        protocol = scheme
        if scheme == "vless":
            user = {"id": unquote(u.username), "encryption": q.get("encryption", "none")}
            if q.get("flow"):
                user["flow"] = q["flow"]
            settings = {"vnext": [{"address": u.hostname, "port": u.port, "users": [user]}]}
        else:
            q.setdefault("security", "tls")
            settings = {"servers": [{"address": u.hostname, "port": u.port,
                        "password": unquote(u.username)}]}

    net = q.get("type") or "tcp"
    sec = q.get("security") or "none"
    stream = {"network": net, "security": sec}
    path, host = q.get("path") or "/", q.get("host") or ""
    if net == "ws":
        stream["wsSettings"] = {"path": path, "host": host}
    elif net == "grpc":
        stream["grpcSettings"] = {"serviceName": q.get("serviceName") or "",
                                  "multiMode": q.get("mode") == "multi"}
    elif net == "httpupgrade":
        stream["httpupgradeSettings"] = {"path": path, "host": host}
    elif net in ("xhttp", "splithttp"):
        x = {"path": path, "host": host, "mode": q.get("mode") or "auto"}
        if q.get("extra"):
            x["extra"] = json.loads(q["extra"])
        stream["xhttpSettings"] = x
    elif net in ("tcp", "raw") and q.get("headerType") == "http":
        stream["tcpSettings"] = {"header": {"type": "http", "request": {
            "path": [path], "headers": {"Host": [host]}}}}
    if sec == "tls":
        tls = {"serverName": q.get("sni") or host, "fingerprint": q.get("fp") or "chrome"}
        if q.get("alpn"):
            tls["alpn"] = q["alpn"].split(",")
        stream["tlsSettings"] = tls
    elif sec == "reality":
        stream["realitySettings"] = {"serverName": q.get("sni", ""), "fingerprint": q.get("fp") or "chrome",
            "publicKey": q.get("pbk", ""), "shortId": q.get("sid", ""), "spiderX": q.get("spx", "")}
    return {"protocol": protocol, "settings": settings, "streamSettings": stream}


def hysteria_config(link, port):
    u = urlsplit(link)
    q = {k: v[0] for k, v in parse_qs(u.query).items()}
    auth, _, server = u.netloc.rpartition("@")
    tls = {"insecure": q.get("insecure") == "1"}
    if q.get("sni"):
        tls["sni"] = q["sni"]
    if q.get("pinSHA256"):
        tls["pinSHA256"] = q["pinSHA256"]
    cfg = {"server": server, "auth": unquote(auth), "tls": tls,
           "http": {"listen": f"127.0.0.1:{port}"}}
    if q.get("obfs") == "salamander":
        cfg["obfs"] = {"type": "salamander", "salamander": {"password": q.get("obfs-password", "")}}
    return cfg


def label_by_name(link):
    try:
        if link.startswith("vmess://"):
            name = json.loads(b64(link[8:].split("#")[0])).get("ps", "")
        else:
            name = unquote(link.partition("#")[2])
    except Exception:
        name = ""
    white = "LTE/5G" in name and "Все операторы" in name
    return "Белый список 🏳️" if white else "Черный список 🏴"


def flat(cfg):
    for o in cfg.get("outbounds", []):
        s = o["settings"]
        if "vnext" in s:
            v = s["vnext"][0]
            o["settings"] = {"address": v["address"], "port": v["port"], **v["users"][0]}
        elif "servers" in s:
            o["settings"] = s["servers"][0]
    return cfg


def check(item):
    link, label = item
    proc = path = None
    try:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        if link.startswith(HY):
            cfg, cmd = hysteria_config(link, port), [HYSTERIA, "client", "-c"]
        else:
            cfg = {"log": {"loglevel": "none"},
                   "inbounds": [{"listen": "127.0.0.1", "port": port, "protocol": "http"}],
                   "outbounds": [outbound(link)]}
            cmd = [XRAY, "run", "-c"]
            out = cfg["outbounds"][0]
            if out.get("streamSettings", {}).get("network") not in ("kcp", "quic"):
                srv = (out["settings"].get("vnext") or out["settings"]["servers"])[0]
                socket.create_connection((srv["address"], srv["port"]), 3).close()  # мёртвые отсеиваем сразу
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(flat(cfg), f)
            path = f.name
        proc = subprocess.Popen(cmd + [path],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(80):
            try:
                socket.create_connection(("127.0.0.1", port), 0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        proxy = f"http://127.0.0.1:{port}"
        web = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
        start = time.time()
        web.open("https://www.gstatic.com/generate_204", timeout=6).read()
        ms = time.time() - start
        try:
            web.open("https://api.telegram.org", timeout=6).read(1)
            tg = True
        except Exception:
            tg = False
        try:  # страна по IP, с которого сервер выходит в интернет
            geo = json.load(web.open("http://ip-api.com/json/?lang=ru&fields=country,countryCode", timeout=6))
            country = geo["country"]
            flag = "".join(chr(0x1F1E6 + ord(c) - 65) for c in geo["countryCode"])
        except Exception:
            country, flag = "Неизвестно", "🌐"
        name = f"[KrolekVPN] {country} {flag} | {label}"
        if link.startswith("vmess://"):
            j = json.loads(b64(link[8:].split("#")[0]))
            j["ps"] = name
            return ms, tg, "vmess://" + base64.b64encode(json.dumps(j).encode()).decode()
        return ms, tg, link.split("#")[0] + "#" + quote(name)
    except Exception:
        return None
    finally:
        if proc:
            proc.kill()
            proc.wait()
        if path:
            os.remove(path)


def encode(text):
    return "base64:" + base64.b64encode(text.encode()).decode()


def save(path, title, announce, links, url=""):
    if path == "sub.txt":
        links = decorate(links)
    head = ["#profile-title: " + encode(title),
            "#profile-update-interval: 1",   # Happ обновляет каждый час
            "#announce: " + encode(announce)]
    if url:
        head.append("#announce-url: " + url)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(head + links) + "\n")


def publish(good):
    if not good:
        print("Рабочих пока нет.")
        return
    best = sorted(good)
    save("sub.txt", "KrolekVPN", ANNOUNCE, [r[2] for r in best], ANNOUNCE_URL)
    telegram = [r[2] for r in best if r[1]][:3]
    if telegram:
        save("tg.txt", "🐇ТОЛЬКО TELEGRAM",
             "Подписка предназначена только для того, чтобы зайти в Telegram!", telegram)
    print(f"В подписке: {len(good)}. Отправляю...")
    if os.path.isdir(".git"):
        subprocess.run("git add *.txt && git commit -qm update; git pull -q --rebase && git push -q", shell=True)


def main():
    if not os.path.isfile(XRAY):
        raise SystemExit("Не найден xray: положите его рядом со скриптом.")
    items = {}
    for url, label in SOURCES:
        for link in fetch(url):
            key = link if link.startswith("vmess://") else link.split("#")[0]
            mark = label or label_by_name(link)
            if key not in items or mark.startswith("Белый"):
                items[key] = (link, mark)
    print(f"Уникальных: {len(items)}. Проверяю... Enter: добавить найденное в подписку")
    keys = sys.stdin.isatty()
    if keys:
        termios.tcflush(sys.stdin, termios.TCIFLUSH)  # старые нажатия не считаются
    good, count = [], 0
    with ThreadPoolExecutor(THREADS) as pool:
        pending = {pool.submit(check, item) for item in items.values()}
        while pending:
            done, pending = wait(pending, timeout=0.5, return_when=FIRST_COMPLETED)
            for f in done:
                count += 1
                if f.result():
                    good.append(f.result())
                if count % 50 == 0:
                    print(f"{count}/{len(items)}, рабочих: {len(good)}")
            if keys and select.select([sys.stdin], [], [], 0)[0]:
                sys.stdin.readline()
                publish(good)
    publish(good)
    print("Готово")


if __name__ == "__main__":
    main()
