p = open("parser.py", encoding="utf-8").read()
if "def decorate(" not in p:
    p = p.replace("def b64(s):", '''def now_msk():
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


def b64(s):''', 1)
    p = p.replace("    head = [", '    if path == "sub.txt":\n        links = decorate(links)\n    head = [', 1)
    p = p.replace("import base64,", "from datetime import datetime, timedelta, timezone\nimport base64,", 1)
    open("parser.py", "w", encoding="utf-8").write(p)
print("готово" if "links = decorate(links)" in p else "НЕ ПОЛУЧИЛОСЬ")
