from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "text" / "hafs_base"
DIFFS = ROOT / "diffs"
GA = ["qaloon", "warsh_azraq", "bazzi", "qunbul", "duri_abu_amr", "susi"]

load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
strip_har = lambda s: re.sub(r"[\u064b-\u065f\u0670\u06d6-\u06ed\u0640]", "", unicodedata.normalize("NFC", s or ""))

def norm_search(s: str) -> str:
    t = strip_har(s)
    t = re.sub(r"[أإآٱ]", "ا", t)
    t = t.replace("ى", "ي").replace("ة", "ه")
    return t

def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    shat_doc = load(ROOT / "meta/poems/shatibiyyah.json")["bayts"]
    shat = {int(b["number"]): f"{b['sadr']} // {b['ajuz']}" for b in shat_doc}

    # 1. خريطة أبواب الأصول في الشاطبية (سريع)
    print("=== 1. SHATIBIYYAH BAB RANGES (1..440) ===")
    cur_bab, start = None, None
    for b in shat_doc:
        n = int(b["number"])
        bab = (b.get("bab") or "").strip()
        if bab != cur_bab:
            if cur_bab is not None and start is not None and start <= 445:
                print(f"  {start:4d}-{n-1:4d}: {cur_bab[:50]}")
            cur_bab, start = bab, n
    if cur_bab and start and start <= 445:
        print(f"  {start:4d}-{int(shat_doc[-1]['number']):4d}: {cur_bab[:50]}")

    # 2. البحث المباشر عن الأبيات الحاسمة للمجموعة A
    print("=== 2. EXACT BAYT MATCHES ===")
    queries = [
        ("idgham_kabir_116", ["المثلين", "ادغم"]),
        ("hamzatayn_2w_drop", ["اسقط", "الاولى"]),
        ("hamzatayn_2w_alt", ["اتفاقهما", "بالمثل"]),
        ("ibdal_muajjala", ["مؤجلا"]),
        ("ibdal_yuaakhidh", ["مفتوحه", "ضم"]),
        ("kafirin_taqlil", ["كافرين"]),
        ("alnas_duri", ["الناس", "مجرور"]),
        ("dunya_imalah", ["فعل"]),
        ("quran_naql", ["قران", "نقل"]),
        ("quran_alt", ["القرءان"]),
        ("awwal_sakinayn", ["الساكنين", "ضم"]),
        ("qul_uduu", ["قل", "ادعوا"]),
        ("huzua", ["هزؤا"]),
        ("huzua_alt", ["هزوا"]),
        ("ya_bunayya", ["بني", "اكسر"]),
        ("mukhlisin", ["مخلصين"]),
        ("mukhlisin_alt", ["مخلص"]),
        ("waanna_jinn", ["وانا", "الجن"]),
        ("waanna_alt", ["انه", "اكسر"]),
        ("ya_idafah_start", ["ياءات", "الاضافه"]),
        ("araayta", ["ارءيت"]),
        ("haantum", ["هانتم"]),
        ("ya_sukun_fath", ["اني", "افتح"]),
    ]
    for label, kws in queries:
        nkws = [norm_search(k) for k in kws]
        hits = []
        for n in sorted(shat):
            ns = norm_search(shat[n])
            if all(k in ns for k in nkws):
                hits.append(f"{n}:{shat[n][:65]}")
        print(f"  [{label}] ({len(hits)}): " + (" | ".join(hits[:3]) if hits else "NONE"))

    # 3. تدقيق تفصيلي للأبيات المشبوهة: 313, 320, 115
    print("=== 3. BAYT 313 / 320 / 115 TOP BASE WORDS ===")
    b313 = Counter()
    b320 = defaultdict(Counter)
    b115 = Counter()
    myst = defaultdict(list)
    sh_tadh = []
    for f in sorted((DIFFS / "shubah").glob("*.json")):
        if not f.stem.isdigit():
            continue
        for e in load(f).get("entries", []):
            if "تذك" in strip_har(e.get("base_text", "")):
                sh_tadh.append(f"{e['loc']} {e['base_text']}->{e['variants'][0]['text']} b={e['evidence'].get('bayt_number')}")
    print("  shubah tadhkirun sample:", sh_tadh[:4])

    for r in GA:
        for f in sorted((DIFFS / r).glob("*.json")):
            if not f.stem.isdigit():
                continue
            for e in load(f).get("entries", []):
                if e.get("op") != "replace":
                    continue
                bt = e.get("base_text", "")
                vt = (e.get("variants") or [{}])[0].get("text", "")
                bn = (e.get("evidence") or {}).get("bayt_number")
                sb = strip_har(bt)
                if bn == 313:
                    b313[sb] += 1
                elif bn == 320:
                    b320[r][sb] += 1
                elif bn == 115 and r == "susi":
                    b115[("adds_shaddah" if vt.count("\u0651") > bt.count("\u0651") else "drops_vowel")] += 1
                if bn is None:
                    for key, word in [
                        ("alladhi_qal", "ٱلَّذِىٓ"),
                        ("ibrahim", "إِبْرَٰهِـۧمَ"),
                        ("fattaqu", "فَٱتَّقُوا۟"),
                        ("alakhira_war", "ٱلْـَٔاخِرَةِ"),
                        ("jaa", "جَآءَ"),
                        ("qul_i", "قُلِ"),
                        ("an_i", "أَنِ"),
                    ]:
                        if bt == word and len(myst[key]) < 3:
                            myst[key].append(f"{r} {e['loc']}: {bt}->{vt}")

    print("  313 top12:", b313.most_common(12))
    for r in ("duri_abu_amr", "susi"):
        print(f"  320[{r}] top12:", b320[r].most_common(12))
    print("  115 susi:", dict(b115))
    print("=== 4. BAYT 321-329 (FOR KAFIRIN / AL-NAS) ===")
    for n in range(321, 330):
        print(f"  {n}: {shat.get(n)}")
    print("=== 5. MYSTERY NO-BAYT SAMPLES ===")
    for k, v in myst.items():
        print(f"  [{k}]: " + " | ".join(v))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
