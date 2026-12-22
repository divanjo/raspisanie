"""Скачивает расписания с сайта колледжа и записывает пары группы в schedule.json."""
import datetime as dt, io, json, re, sys
from urllib.parse import quote, unquote, urljoin
import pdfplumber, requests

GROUP = "18 143-26"
PAGE = "https://www.spbkap.ru/students/schedule/uchitelskaya"
HEADERS = {"User-Agent": "Mozilla/5.0"}
TIME = re.compile(r"(\d{1,2})[.:](\d\d)\s*[-–]\s*(\d{1,2})[.:](\d\d)")
TEACHER = re.compile(r"[А-ЯЁ][а-яё-]+\s+[А-ЯЁ]\.\s?[А-ЯЁ]\.?$")

def get(url):
    r = requests.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()
    return r

def links():
    html = get(PAGE).text
    found = re.findall(r'(?:https://www\.spbkap\.ru)?/upload/schedule/uchitelskaya/files/[^"\'<>\\]+?\.pdf', html)
    return sorted({urljoin(PAGE, unquote(u)) for u in found})

def monday(url):
    m = re.search(r"с\s*(\d{1,2})\.(\d{1,2})", url.rsplit("/", 1)[-1])
    if not m:
        return None
    today = dt.date.today()
    day, month = int(m[1]), int(m[2])
    date = min((dt.date(y, month, day) for y in (today.year - 1, today.year, today.year + 1)),
               key=lambda d: abs((d - today).days))
    return date - dt.timedelta(days=date.weekday())

def parse(data):
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages:
            for table in page.find_tables():
                cells = [(c, (page.crop(c).extract_text() or "").strip()) for c in table.cells]
                head = next((c for c, t in cells if " ".join(t.split()) == GROUP), None)
                if not head:
                    continue
                left, _, right, bottom = head
                slots, day = [], -1
                for c, t in sorted(cells, key=lambda x: x[0][1]):
                    m = TIME.fullmatch(t)
                    if m and c[2] <= left:
                        if int(m[1]) == 9:
                            day += 1
                        if day >= 0:
                            slots.append((day, (c[1] + c[3]) / 2, f"{int(m[1]):02}:{m[2]}", f"{int(m[3]):02}:{m[4]}"))
                column = [(c, t) for c, t in cells if c[0] >= left - 2 and c[2] <= right + 2 and c[1] >= bottom - 2]
                split = left + (right - left) * 0.6
                days = [[] for _ in range(6)]
                for c, text in sorted(column, key=lambda x: x[0][1]):
                    if c[0] >= split or not text or text.lower() == "нет":
                        continue
                    span = [s for s in slots if c[1] < s[1] < c[3]]
                    if not span or span[0][0] > 5:
                        continue
                    room = " ".join(t for r, t in column if r[0] >= split and r[1] < c[3] - 2 and r[3] > c[1] + 2)
                    lines = text.split("\n")
                    teacher = lines.pop() if len(lines) > 1 and TEACHER.search(lines[-1]) else ""
                    days[span[0][0]].append({"start": span[0][2], "end": span[-1][3], "subject": " ".join(lines),
                                             "teacher": teacher, "room": " ".join(room.split())})
                return days
    return None

def main():
    weeks = {}
    for url in links():
        start = monday(url)
        if not start or start < dt.date.today() - dt.timedelta(days=13):
            continue
        safe = quote(url, safe=":/")
        days = parse(get(safe).content)
        if days and any(days):
            weeks[start.isoformat()] = {"pdf": safe, "days": days}
        else:
            print("Не удалось разобрать:", url)
    if not weeks:
        sys.exit("Новое расписание не получено, старое оставлено без изменений")
    with open("schedule.json", encoding="utf-8") as f:
        old = json.load(f)
    old["weeks"].update(weeks)
    old["weeks"] = dict(sorted(old["weeks"].items())[-3:])
    with open("schedule.json", "w", encoding="utf-8") as f:
        json.dump(old, f, ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
