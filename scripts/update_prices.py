"""
update_prices.py — ดึงราคาปาล์มน้ำมัน (ผลปาล์มทั้งทะลาย) แล้วเขียน prices.json ให้แอป "คนตัดปาล์ม"

แหล่งข้อมูล: https://rakakaset.com/ปาล์มน้ำมัน/  (อ้างอิงสำนักงานเศรษฐกิจการเกษตร หน่วย บาท/กก.)
ตาราง: วันที่ (เช่น 27 พ.ย. 2569) | ต่ำสุด | เฉลี่ย | สูงสุด | หมายเหตุ ("ประมาณ" = ค่าประมาณการ ไม่นำมาใช้)

ถ้าอ่านไม่ได้หรือตัวเลขผิดปกติ จะไม่แก้ไฟล์ และจบด้วยรหัสผิดพลาด (แอปยังแสดงราคาเดิมพร้อมแถบเตือน)
รัน:  python scripts/update_prices.py              (ดึงจากเว็บ เขียน prices.json)
      python scripts/update_prices.py --file x.html --dry   (ทดสอบกับไฟล์)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

URL = "https://rakakaset.com/ปาล์มน้ำมัน/"
OUT = Path(__file__).resolve().parent.parent / "prices.json"
BKK = timezone(timedelta(hours=7))
TH_ABBR = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]


class _Rows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self._row, self._cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._row is not None and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row:
                self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def _num(s):
    s = s.replace(",", "").strip()
    return float(s) if re.fullmatch(r"\d+(\.\d+)?", s) else None


def parse(page: str) -> dict:
    p = _Rows()
    p.feed(page)
    rows = []
    for row in p.rows:
        if len(row) < 4:
            continue
        m = re.match(r"^(\d{1,2})\s*(\S+)\s*(25\d\d)$", row[0])
        if not m or m.group(2) not in TH_ABBR:
            continue
        lo, avg, hi = (_num(c) for c in row[1:4])
        if None in (lo, avg, hi):
            continue
        note = row[4] if len(row) > 4 else ""
        d = date(int(m.group(3)) - 543, TH_ABBR.index(m.group(2)) + 1, int(m.group(1)))
        rows.append((d, lo, avg, hi, "ประมาณ" in note))
    real = sorted([r for r in rows if not r[4]], key=lambda r: r[0], reverse=True)
    if not real:
        raise ValueError("ไม่พบแถวราคา (หน้าเว็บอาจเปลี่ยนรูปแบบ)")
    d, lo, avg, hi, _ = real[0]
    if not (1 <= lo <= avg <= hi <= 30):
        raise ValueError(f"ราคาผิดปกติ {lo}/{avg}/{hi}")
    change = round(avg - real[1][2], 2) if len(real) > 1 else 0
    return {
        "updated": d.isoformat(),
        "source": "ราคาเกษตร (rakakaset.com) อ้างอิงสำนักงานเศรษฐกิจการเกษตร",
        "source_en": "Rakakaset.com (ref. Office of Agricultural Economics)",
        "source_url": URL,
        "fetched_at": datetime.now(BKK).isoformat(timespec="minutes"),
        "auto": True,
        "items": [{"id": "ffb", "name": "ปาล์มทะลาย (15 กก. ขึ้นไป)", "name_en": "Fresh fruit bunches (15 kg+)",
                   "price": avg, "low": lo, "high": hi, "change": change}],
    }


def fetch(url=URL):
    url = urllib.parse.quote(url, safe=":/?=&%")
    req = urllib.request.Request(url, headers={"User-Agent": "KonTadPalm-price-bot/1.0 (school project; once per weekday)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    try:
        page = Path(a.file).read_text(encoding="utf-8") if a.file else fetch()
        new = parse(page)
    except Exception as e:
        print("ไม่อัปเดต:", e, file=sys.stderr)
        sys.exit(1)
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    strip = lambda d: {k: v for k, v in d.items() if k != "fetched_at"}
    if strip(old) == strip(new):
        print("ราคาไม่เปลี่ยน (ล่าสุด", new["updated"], ")")
        return
    text = json.dumps(new, ensure_ascii=False, indent=2) + "\n"
    if a.dry:
        print(text)
    else:
        OUT.write_text(text, encoding="utf-8")
        print("อัปเดตราคา วันที่", new["updated"])


if __name__ == "__main__":
    main()
