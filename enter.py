"""Добавляет в parser.py публикацию по Enter."""
NEW = '''def publish(good):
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


'''
p = open("parser.py", encoding="utf-8").read()
if "def publish(" not in p:
    a, b = p.index("def main():"), p.index('if __name__ ==')
    p = p[:a] + NEW + p[b:]
    p = p.replace("import base64,", "import select, sys, termios\nfrom concurrent.futures import wait, FIRST_COMPLETED\nimport base64,", 1)
    open("parser.py", "w", encoding="utf-8").write(p)
print("готово")
