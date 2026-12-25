"""Refresh the site's schedule and travel info from the official info package sheet.

Reads the official Vietnamese sheet and the English version, rebuilds the
`events` and `travel` sections of the data block in index.html, and leaves
everything else (venue pins, ferries on the map, river crossings) untouched.

Only public columns are read. The sheet's internal columns (`Đã có info?`,
`NOTES`) are never copied; the unlabelled column P is only used to show the
fixed phrase "May be rescheduled".

Usage:
    python scripts/sync_sheet.py                 # download both sheets and update index.html
    python scripts/sync_sheet.py VI.xlsx EN.xlsx # use local copies instead

Exits with an error (and changes nothing) if the sheet no longer looks like
the expected layout, so a broken sheet never blanks the site.
"""
import datetime
import io
import json
import os
import re
import sys
import unicodedata
import urllib.request

import openpyxl

VI_URL = "https://docs.google.com/spreadsheets/d/1neq-x2o3h7hONuaqTAYSpPcslo3kgpGRRNBaQJLrm14/export?format=xlsx"
EN_URL = "https://docs.google.com/spreadsheets/d/16wDW4ufpfePYUSYKiT5H84Bn7VMmyI0U/export?format=xlsx"
PAGE = "index.html"
OPEN = '<script id="data" type="application/json">'

# Schedule sheet columns (1-based): B area ... L partner. M/N are internal and never read.
C_DATE, C_TIME, C_VENUE, C_TITLE, C_TAG, C_ACCESS, C_HOST, C_FLAG = 4, 6, 7, 8, 9, 10, 11, 16
# The header row (with "TÊN CHƯƠNG TRÌNH" / "PROGRAM TITLE" in column H) is looked for in these rows,
# so adding or removing rows above the table doesn't break the sync.
HEADER_ROWS = range(1, 41)

TAG = {"Triển lãm/Exhibition": "Exhibition", "Trưng bày/Display": "Display", "Hoạt động/Activity": "Activity",
       "Trò chuyện/Talk": "Talk", "Tour": "Tour", "Trình diễn/Performance": "Performance",
       "Trình chiếu/Screening": "Screening", "Workshop": "Workshop", "Kịch/Play": "Play"}
TIME = {"Sáng": "Morning", "Chiều": "Afternoon", "Tối": "Evening", "Cả ngày": "All day", "TBU": "Time TBC", "TBA": "Time TBC"}
VENUE = {"TBA": "Venue TBA", "TBU": "Venue TBC", "Tại các điểm diễn ra sự kiện": "At the event venues",
         "Trung tâm văn hoá BT": "Trung tâm Văn hoá Bến Tre", "Nhà Thiếu nhi BT": "Nhà Thiếu nhi Bến Tre"}
ACCESS = [("Mở rộng rãi dành cho thiếu nhi", "Open to all, for children"), ("Mở rộng rãi", "Open to all"),
          ("Theo đăng ký, dành cho học sinh", "Registration, for school students"), ("Theo đăng ký", "Registration"),
          ("Tối đa", "max"), ("Có phí", "fee applies"), ("Song ngữ Việt-Nhật", "Vietnamese–Japanese bilingual")]
# Bilingual access cells ("Mở rộng | Open to All") keep only the English half, tidied with this.
ACCESS_EN = {"open to all": "Open to all", "register": "Registration", "registration closed": "Registration closed",
             "tbu": "TBC", "tba": "TBC"}
# Type labels written into the title that are not in TAG.
TITLE_PREFIX = ["Trò chuyện và trình chiếu/Talk and screening"]
EN_PREFIX = ["Exhibition", "Talk", "Screening", "Performance", "Workshop", "Tour", "Activity", "Display", "Play / Theater"]
# Venue text (without accents, lower case) -> map pin id. First match wins.
PINS = [("vam don", "vamdon"), ("nha thieu nhi", "ntn"), ("trung tam van hoa bt", "ttvh"), ("mieu ba", "mieu"),
        ("vam ho", "sanchim"), ("chua ong", "ong"), ("con nhan", "connhan"), ("vinaecolife", "vina"),
        ("con oc", "conoc"), ("du yen", "duyen"), ("farmstay", "farm"), ("an quoi", "anquoi"),
        ("cho mo cay", "cho"), ("bao tang van hoa dan toc khmer", "aobaom"), ("ao ba om", "aobaom"),
        ("vila basi", "basi"), ("sadela", "sadela"), ("nha hang noi ttc", "ttc"), ("ba danh", "badanh"),
        ("mo cu do chieu", "dochieu")]
ONGOING = {"2026-12-25": "all1", "2026-12-28": "all2", "2026-12-29": "all2"}


def fold(s):
    s = unicodedata.normalize("NFD", str(s or "")).replace("đ", "d").replace("Đ", "D")
    return " ".join("".join(c for c in s if unicodedata.category(c) != "Mn").lower().split())


def clean(s):
    return " ".join(str(s).split()) if s is not None else ""


def lines(s):
    return [l.strip() for l in str(s or "").split("\n") if l.strip()]


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ncb-site-sync"})
    data = urllib.request.urlopen(req, timeout=60).read()
    if not data.startswith(b"PK"):
        raise SystemExit(f"Not a spreadsheet (is the sheet still shared by link?): {url}")
    return openpyxl.load_workbook(io.BytesIO(data))


def merged_values(ws, rows, cols):
    val = {(r, c): ws.cell(r, c).value for r in rows for c in cols}
    for mr in ws.merged_cells.ranges:
        v = ws.cell(mr.min_row, mr.min_col).value
        for r in range(mr.min_row, mr.max_row + 1):
            for c in range(mr.min_col, mr.max_col + 1):
                if (r, c) in val:
                    val[(r, c)] = v
    return val


def as_date(v):
    if isinstance(v, datetime.datetime):
        return v.date()
    m = re.search(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", str(v or ""))
    if not m:
        return None
    y = int(m.group(3) or 2026)
    return datetime.date(y + 2000 if y < 100 else y, int(m.group(2)), int(m.group(1)))


def as_time(v):
    if isinstance(v, datetime.time):
        return v.strftime("%H:%M")
    if isinstance(v, datetime.datetime):
        return v.strftime("%H:%M")
    t = clean(v)
    return TIME.get(t, t)


def header_row(ws):
    for r in HEADER_ROWS:
        h = str(ws.cell(r, C_TITLE).value or "").upper()
        if "CHƯƠNG TRÌNH" in h or "PROGRAM" in h:
            return r
    raise SystemExit(f"Schedule header not found in column H of '{ws.title}' (rows "
                     f"{HEADER_ROWS.start}-{HEADER_ROWS.stop - 1}): the sheet layout changed.")


def schedule_rows(ws):
    last = ws.max_row
    first = header_row(ws) + 1
    val = merged_values(ws, range(first, last + 1), range(2, 17))
    out, day_cell = [], None
    for r in range(first, last + 1):
        g = lambda c: val.get((r, c))
        if g(C_DATE) is not None:
            day_cell = g(C_DATE)
        if not g(C_TITLE):
            continue
        # pos: place under the header, used to pair a row with the same row of the English sheet.
        out.append(dict(row=r, pos=r - first, date=day_cell, time=g(C_TIME), venue=g(C_VENUE), title=g(C_TITLE), tag=g(C_TAG),
                        access=g(C_ACCESS), host=g(C_HOST), flag=g(C_FLAG)))
    return out


def day_of(row):
    d, t = row["date"], row["time"]
    text = str(d or "")
    ongoing = "xuyên suốt" in text.lower() or "ongoing" in text.lower()
    start = as_date(d)
    if start is None:
        raise SystemExit(f"Row {row['row']}: no date found above this event.")
    if ongoing and (t is None or "xuyên suốt" in str(t).lower() or "ongoing" in str(t).lower()):
        code = ONGOING.get(start.isoformat())
        if not code:
            raise SystemExit(f"Row {row['row']}: ongoing period starting {start} is not one the page knows.")
        return code, "Daily"
    return start.isoformat(), as_time(t)


def is_english(s):
    return "đ" not in s.lower() and not any(unicodedata.category(c) == "Mn" for c in unicodedata.normalize("NFD", s))


def words(s):
    return {w for w in re.findall(r"\w+", fold(s)) if len(w) >= 4}


def key(title):
    """Title without accents or punctuation, to recognise an event whose title was only re-punctuated."""
    return " ".join(re.findall(r"\w+", fold(title)))


def same_place(vi, en):
    """True if the first part of both venue names (before any comma) shares a word other than a province name."""
    common = {"ben", "tre", "tra", "vinh", "long"}
    w = lambda s: {x for x in re.findall(r"\w+", fold(s.split(",")[0])) if len(x) >= 2} - common
    return bool(w(vi) & w(en))


def access_text(a):
    s = clean(a)
    if " | " in s:
        s = s.rsplit(" | ", 1)[1].strip()
    s = ACCESS_EN.get(s.lower(), s)
    for x, y in ACCESS:
        s = s.replace(x, y)
    return s.replace(" pax", " people").replace(". ", " · ").rstrip(".")


def pin_for(venue):
    v = fold(venue)
    if "->" in str(venue) or "→" in str(venue) or (len(lines(venue)) > 2 and "vam don" not in v):
        return ""
    for key, pid in PINS:
        if key in v:
            return pid
    return ""


def load_english():
    """Approved English wording (scripts/english.json), keyed like key(): accents and punctuation ignored."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "english.json")
    if not os.path.exists(path):
        return dict(titles={}, venues={})
    data = json.load(open(path, encoding="utf-8"))
    return dict(titles={key(k): v for k, v in data.get("titles", {}).items()},
                venues={key(k): v for k, v in data.get("venues", {}).items()})


def build_events(vi_ws, en_ws, old_events):
    vi_rows, en_rows = schedule_rows(vi_ws), schedule_rows(en_ws)
    en_by_pos = {x["pos"]: x for x in en_rows}
    old_en = {key(e["title"][0]): (e.get("en"), e.get("venue_en")) for e in old_events}
    english = load_english()
    events = []
    for x in vi_rows:
        day, time = day_of(x)
        tag = clean(x["tag"])
        title = str(x["title"]).strip()
        for p in TITLE_PREFIX + [tag] + list(TAG):
            if p and title.startswith(p + " "):
                title = title[len(p) + 1:]
                break
        parts = [p.strip(" |") for l in lines(title) for p in l.split(" | ") if p.strip(" |")]
        # A tag can carry a note in brackets, e.g. "Tour (tự túc phương tiện di chuyển)".
        tag_note = re.search(r"\s*\((.*)\)\s*$", tag)
        base_tag = tag[:tag_note.start()] if tag_note else tag
        typ = TAG.get(base_tag, base_tag)
        if not typ:
            t0 = fold(parts[0])
            typ = "Opening" if "khai mac" in t0 else "Closing" if "be mac" in t0 else ""
        venue = ", ".join(lines(x["venue"])) if x["venue"] else "Venue not listed"
        venue = VENUE.get(venue, venue)
        flag = fold(x["flag"])
        note = "May be rescheduled" if ("doi" in flag or "reschedul" in flag) else ("May be cancelled" if ("huy" in flag or "cancel" in flag) else "")
        e = dict(day=day, time=time, title=parts, type=typ, venue=venue, v=pin_for(x["venue"]),
                 access=access_text(x["access"]), host=", ".join(lines(x["host"])).replace(":, ", ": "), note=note)
        if tag_note and "tu tuc phuong tien" in fold(tag_note.group(1)):
            e["access"] = " · ".join(x for x in (e["access"], "Bring your own transport") if x)
        # English: first the approved wording in scripts/english.json; else the same row in the English
        # sheet, only if the rows still line up (same time cell, same tag and, when the Vietnamese title
        # carries its own English part, a word in common with it); else the title's own English part;
        # else the last English the page had for this title.
        own_en = parts[1] if len(parts) > 1 and is_english(parts[1]) else None
        en = en_by_pos.get(x["pos"])
        en_title = en_venue = None
        lines_up = en and clean(as_time(en["time"])) == clean(as_time(x["time"])) and \
            (not clean(en["tag"]) or not typ or fold(en["tag"]) == fold(typ)) and \
            (not own_en or words(own_en) & words(en["title"]))
        fixed = english["titles"].get(key(parts[0]))
        if fixed:
            en_title = fixed["en"]
            parts = fixed.get("title") or [parts[0]] + [p for p in parts[1:] if not is_english(p)]
            e["title"] = parts
        elif lines_up:
            en_title = clean(en["title"]).replace("\\&", "&")
            for p in EN_PREFIX:
                if en_title.startswith(p + ": "):
                    en_title = en_title[len(p) + 2:]
                    break
            ev = ", ".join(lines(en["venue"])) if en["venue"] else ""
            en_venue = ev if ev and ev not in ("TBA", "TBU") else None
        elif own_en:
            en_title = own_en
        elif key(parts[0]) in old_en:
            en_title, en_venue = old_en[key(parts[0])]
        if en_title:
            e["en"] = en_title
            if len(parts) > 1:
                e["title"] = [parts[0]] + [p for p in parts[1:] if p.lower() not in en_title.lower()]
        # The English sheet can lag behind and name a venue the Vietnamese sheet has since changed,
        # so show the Vietnamese venue alone unless both name the same place.
        if en_venue and not same_place(venue, en_venue):
            en_venue = None
        en_venue = next((v for k, v in english["venues"].items() if key(venue).startswith(k)), en_venue)
        if en_venue and en_venue.lower() != venue.lower():
            e["venue_en"] = en_venue
        events.append(e)
    return events


def build_travel(vi, en, old):
    def sheet(wb, *names):
        for n in names:
            if n in wb.sheetnames:
                return wb[n]
        raise SystemExit(f"Sheet tab not found: {names[0]}")

    tv, te = sheet(vi, "Lưu ý"), sheet(en, "Travel Tips & Packing")

    def tip(ws, r):
        a = str(ws.cell(r, 1).value or "").strip()
        title, _, rest = a.partition(":")
        pts = [p.strip(" -") for p in re.split(r"\n\s*-\s*", rest) if p.strip(" -")]
        bring = lines(ws.cell(r, 2).value)
        return dict(title=title.strip(), text=pts, bring=bring)

    tips = []
    for r in range(2, tv.max_row + 1):
        if not tv.cell(r, 1).value:
            continue
        t_vi = tip(tv, r)
        t_en = tip(te, r) if te.cell(r, 1).value else t_vi
        tips.append(dict(vi=t_vi, en=t_en))

    mv_ws, me_ws = sheet(vi, "Di chuyển"), sheet(en, "Transportation")
    mv = merged_values(mv_ws, range(2, mv_ws.max_row + 1), range(1, 5))
    me = merged_values(me_ws, range(2, me_ws.max_row + 1), range(1, 5))
    groups = []
    for r in range(2, mv_ws.max_row + 1):
        if not mv[(r, 3)]:
            continue
        pair = lambda c: dict(vi=clean(mv[(r, c)]), en=clean(me.get((r, c))) or clean(mv[(r, c)]))
        seg, typ, note = pair(1), pair(2), pair(4)
        split = lambda s: re.match(r"^(.*?)[\s\-–]*((?:\d[\d ]{6,}\d))$", s)
        op_vi, op_en = clean(mv[(r, 3)]), clean(me.get((r, 3))) or clean(mv[(r, 3)])
        mvi, men = split(op_vi), split(op_en)
        link = mv_ws.cell(r, 3).hyperlink.target if mv_ws.cell(r, 3).hyperlink else ""
        o = dict(name=dict(vi=mvi.group(1).strip() if mvi else op_vi, en=men.group(1).strip() if men else op_en),
                 phone=(men or mvi).group(2) if (men or mvi) else "", url=link)
        if groups and groups[-1]["seg"] == seg and groups[-1]["type"] == typ:
            groups[-1]["ops"].append(o)
        else:
            groups.append(dict(seg=seg, type=typ, note=note, ops=[o]))

    fv, fe = sheet(vi, "Di chuyển đường thuỷ (Bến Tre)"), sheet(en, "Waterway Transport (Ben Tre)")
    map_ferries = old["ferries"]
    ferries = []
    for r in range(2, fv.max_row + 1):
        name = clean(fv.cell(r, 4).value)
        if not name:
            continue
        last = fold(name).split()[-1]
        hits = [i for i, f in enumerate(map_ferries) if fold(f["name"]).split()[-1] == last]
        if not hits:
            raise SystemExit(f"Ferry '{name}' has no pin on the map; add it to 'ferries' in index.html first.")
        p = lambda c: dict(vi=clean(fv.cell(r, c).value), en=clean(fe.cell(r, c).value) or clean(fv.cell(r, c).value))
        ferries.append(dict(name=p(4), seg=p(3), type=p(5), hours=p(6), note=p(8),
                            url=fv.cell(r, 7).hyperlink.target if fv.cell(r, 7).hyperlink else "", f=hits[0]))
    return dict(tips=tips, transport=groups, ferries=ferries)


def main():
    vi = openpyxl.load_workbook(sys.argv[1]) if len(sys.argv) > 2 else fetch(VI_URL)
    en = openpyxl.load_workbook(sys.argv[2]) if len(sys.argv) > 2 else fetch(EN_URL)
    page = open(PAGE, encoding="utf-8").read()
    a = page.index(OPEN) + len(OPEN)
    b = page.index("</script>", a)
    data = json.loads(page[a:b].replace("<\\/", "</"))

    events = build_events(vi.worksheets[0], en.worksheets[0], data["events"])
    travel = build_travel(vi, en, data)
    if len(events) < 20 or not travel["tips"] or not travel["transport"]:
        raise SystemExit(f"Only {len(events)} events / {len(travel['tips'])} tips parsed: refusing to update.")

    new = dict(data, events=events, travel=travel)
    if new == data:
        print(f"No changes ({len(events)} events).")
        return
    block = "\n" + json.dumps(new, ensure_ascii=False, indent=1).replace("</", "<\\/") + "\n"
    open(PAGE, "w", encoding="utf-8", newline="\n").write(page[:a] + block + page[b:])
    print(f"Updated: {len(events)} events (was {len(data['events'])}), "
          f"{sum(len(g['ops']) for g in travel['transport'])} transport contacts, {len(travel['ferries'])} ferries.")


if __name__ == "__main__":
    main()
