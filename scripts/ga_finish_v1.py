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
POEM_PATH = ROOT / "meta" / "poems" / "shatibiyyah.json"
GA = ["qaloon", "warsh_azraq", "bazzi", "qunbul", "duri_abu_amr", "susi"]

WAQF_RE = re.compile(r"[\u06d6-\u06db\u06dd\u06de\s]+")
HAMZAT_QAT = set("أإآؤئء")
BASE_AR = r"\u0621-\u063a\u0641-\u064a\u0671"
LETTER_CLUSTERS_RE = re.compile(rf"([{BASE_AR}])([^{BASE_AR}]*)")
PREFIX_WASL_FATHA_RE = re.compile(r"^([\u0641\u0648\u0628\u0644])\u064e\u0671")
KAFIRIN_SUBS = ("كافرين", "كفرين")
B321_SUBS = ("ابصار", "الدار", "لدار", "ودار", "فدار", "حمار", "كفار")


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def strip_waqf(s: str) -> str:
    return WAQF_RE.sub("", unicodedata.normalize("NFC", s or ""))


def strip_har(s: str) -> str:
    return re.sub(r"[\u064b-\u065f\u0670\u06d6-\u06ed\u0640]", "", unicodedata.normalize("NFC", s or ""))


def norm_alif(s: str) -> str:
    t = unicodedata.normalize("NFC", s or "").replace("\u0640", "").replace("\u0670", "\u0627")
    t = strip_har(t)
    t = re.sub(r"[أإآٱ]", "ا", t)
    return t


def canon(t: str) -> str:
    s = unicodedata.normalize("NFC", t or "")
    s = WAQF_RE.sub("", s)
    s = s.replace("\u0640", "").replace("\u0671", "\u0627").replace("\u0622", "\u0627\u0653")
    s = s.replace("\u06e4", "\u0653").replace("\u06e1", "\u0652")
    s = re.sub(r"\u0648\u0627\u06df$", "\u0648\u0627\u0652", s)
    s = s.replace("\u08f0", "\u064b").replace("\u08f1", "\u064c").replace("\u08f2", "\u064d")
    s = re.sub(r"(\u0650\u0651?|\u0651\u0650)\u0649(?!\u0670)", lambda m: m.group(1) + "\u064a", s)
    return unicodedata.normalize("NFC", s)


def is_ra_taraf_maksur(bt: str) -> bool:
    s = re.sub(r"[\u064b-\u064f\u0651-\u065f\u06d6-\u06ed\u0640]", "", strip_waqf(bt))
    return bool(re.search(r"[\u0627\u0670]\u0631\u0650", s))


def is_third_letter_damm(nw_c: str) -> bool:
    if not nw_c or not nw_c.startswith("\u0671"):
        return False
    clusters = LETTER_CLUSTERS_RE.findall(nw_c)
    return len(clusters) >= 3 and "\u064f" in clusters[2][1]


def is_alakhira_naql(bt_c: str, vt_c: str) -> bool:
    if "\u0654\u0627" not in bt_c and "\u0640\u0654\u0627" not in bt_c:
        return False
    norm_b = re.sub(r"\u0644[\u0652\u06e1]?\u0640?\u0654\u0627", "\u0644\u0627", bt_c)
    norm_b = canon(norm_b).replace("\u064e", "").replace("\u0650", "").replace("\u064f", "")
    norm_v = canon(vt_c).replace("\u064e", "").replace("\u0650", "").replace("\u064f", "")
    return norm_b == norm_v


def is_small_yaa_noise(bt_c: str, vt_c: str) -> bool:
    if "\u0640\u06e7" not in bt_c or "\u064a" not in vt_c:
        return False
    return canon(bt_c.replace("\u0640\u06e7", "\u064a")) == canon(vt_c)


def is_prefix_wasl_fatha_noise(bt_c: str, vt_c: str) -> bool:
    m = PREFIX_WASL_FATHA_RE.match(bt_c)
    if not m:
        return False
    pref = m.group(1) + "\u064e\u0627\u064e"
    if not vt_c.startswith(pref):
        return False
    return canon(bt_c[m.end():]) == canon(vt_c[len(pref):])


def set_ev(e: dict, bn: int | None, shat_text: dict[int, str], tag: str | None = None) -> None:
    ev = e.setdefault("evidence", {})
    ev["poem"] = "shatibiyyah"
    ev["bayt_number"] = bn
    ev["bayt_text"] = shat_text.get(bn, "") if bn is not None else ""
    if tag:
        vs = e.get("variants") or []
        if vs:
            tags = list(vs[0].get("usul_tags") or [])
            if tag not in tags:
                tags.append(tag)
            vs[0]["usul_tags"] = tags


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    poem_doc = load_json(POEM_PATH)
    shat_text = {
        int(b["number"]): f"{b['sadr'].strip()} ... {b['ajuz'].strip()}"
        for b in poem_doc["bayts"]
    }

    ctx_cache: dict[str, dict[str, tuple[str, str]]] = {}

    def get_ctx(stem: str) -> dict[str, tuple[str, str]]:
        if stem not in ctx_cache:
            doc = load_json(BASE / f"{stem}.json")
            m: dict[str, tuple[str, str]] = {}
            for a in doc["ayahs"]:
                ws = a["words"]
                for i, w in enumerate(ws):
                    pw = ws[i - 1]["uthmani"] if i > 0 else "^"
                    nw = ws[i + 1]["uthmani"] if i + 1 < len(ws) else "$"
                    m[w["loc"]] = (pw, nw)
            ctx_cache[stem] = m
        return ctx_cache[stem]

    # الأبيات المؤكدة مباشرة من shatibiyyah.json في هذه الجلسة للترقية الآمنة
    SAFE_VERIFY_BAYTS: dict[int, set[str]] = {
        107: set(GA),
        110: {"bazzi", "qunbul"},
        111: {"warsh_azraq"},
        158: {"bazzi", "qunbul"},
        168: {"qaloon", "bazzi", "qunbul", "susi"},
        213: {"warsh_azraq"},
        214: {"warsh_azraq"},
        215: {"susi"},
        223: {"warsh_azraq"},
        225: {"warsh_azraq"},
        313: {"warsh_azraq"},
        315: {"duri_abu_amr", "susi"},
        321: {"warsh_azraq", "duri_abu_amr", "susi"},
        322: {"warsh_azraq", "duri_abu_amr", "susi"},
        447: {"qaloon", "duri_abu_amr", "susi"},
        456: {"qaloon", "warsh_azraq"},
        458: {"bazzi", "qunbul", "duri_abu_amr", "susi"},
        493: set(GA),
        500: {"bazzi", "qunbul"},
        519: {"qaloon", "warsh_azraq"},
        534: {"qaloon"},
        675: set(GA),
    }

    deleted_log: list[dict] = []
    actions = Counter()
    per_r: dict[str, Counter] = defaultdict(Counter)
    rem_nobayt = Counter()
    rem_nobayt_r: dict[tuple[str, str], set[str]] = defaultdict(set)
    files_changed = 0

    for r in GA:
        for f in sorted((DIFFS / r).glob("*.json")):
            if not f.stem.isdigit():
                continue
            doc = load_json(f)
            entries = doc.get("entries", [])
            ctx = get_ctx(f.stem)
            kept = []
            changed = False

            for e in entries:
                status = e.get("status", "draft")
                op = e.get("op", "?")
                if status == "verified" or op != "replace":
                    kept.append(e)
                    per_r[r][f"{status}:{op}"] += 1
                    continue

                loc = e["loc"]
                bt = e.get("base_text", "")
                vt = (e.get("variants") or [{}])[0].get("text", "")
                note = e.get("reviewer_notes", "") or ""
                is_auto = "Auto-extracted" in note
                pw, nw = ctx.get(loc, ("^", "$"))
                bt_c = strip_waqf(bt)
                vt_c = strip_waqf(vt)
                nw_c = strip_waqf(nw)
                nw0 = nw_c[0] if nw_c else "$"
                cb, cv = canon(bt), canon(vt)
                na_b = norm_alif(bt)
                sh_b = strip_har(bt)
                ev = e.get("evidence") or {}
                orig_bn = ev.get("bayt_number")
                orig_bt = ev.get("bayt_text", "")

                # 1. حذف ضوضاء التشفير المؤكدة
                del_reason = None
                if is_auto:
                    if is_small_yaa_noise(bt_c, vt_c):
                        del_reason = "small_yaa_encoding"
                    elif is_prefix_wasl_fatha_noise(bt_c, vt_c):
                        del_reason = "prefix_wasl_fatha"
                if del_reason:
                    actions[f"del:{del_reason}"] += 1
                    deleted_log.append({"riwaya": r, "loc": loc, "reason": del_reason, "base": bt, "var": vt})
                    changed = True
                    continue

                new_bn = orig_bn
                new_status = status
                tag = None

                # 2. تصحيح الأبيات الخاطئة المكتشفة
                if orig_bn == 173 and r == "warsh_azraq" and "يؤاخذ" in sh_b:
                    new_bn, tag = 214, "ibdal"
                    actions["fix:173->214_yuaakhidh"] += 1
                elif orig_bn == 313 and r == "warsh_azraq":
                    if any(k in na_b for k in KAFIRIN_SUBS):
                        new_bn, tag = 322, "taqlil"
                        actions["fix:313->322_kafirin"] += 1
                    elif any(k in na_b for k in B321_SUBS) and is_ra_taraf_maksur(bt):
                        new_bn, tag = 321, "taqlil"
                        actions["fix:313->321_ra_taraf"] += 1
                elif orig_bn == 320 and r in ("duri_abu_amr", "susi"):
                    if r == "duri_abu_amr" and "ناس" in na_b:
                        new_bn, new_status = None, "draft"
                        e["reviewer_notes"] = "إمالة (الناس) المجرور للدوري عن أبي عمرو — يُراجع رقم البيت الدقيق."
                        actions["fix:320->null_alnas"] += 1
                    elif any(k in na_b for k in KAFIRIN_SUBS):
                        new_bn, tag = 322, "imalah"
                        actions["fix:320->322_kafirin"] += 1
                    elif any(k in na_b for k in B321_SUBS) and is_ra_taraf_maksur(bt):
                        new_bn, tag = 321, "imalah"
                        actions["fix:320->321_ra_taraf"] += 1
                    elif not is_ra_taraf_maksur(bt):
                        new_bn, new_status, tag = None, "reviewed", "imalah"
                        e["reviewer_notes"] = "إمالة لأبي عمرو (ذات راء/ياء) — نُقلت من 320؛ يُراجع رقم البيت الدقيق (290–337)."
                        actions["fix:320->reviewed_non_rataraf"] += 1

                # 3. ربط الأبيات المؤكدة للمدخلات التي بلا بيت
                if new_bn is None and orig_bn is None:
                    # تذكرون (675)
                    if sh_b == "تذكرون" and "\u0630\u064e\u0651" in vt_c:
                        new_bn = 675
                        actions["link:675_tadhkirun"] += 1
                    # النقل في القرآن لابن كثير (500)
                    elif r in ("bazzi", "qunbul") and "قرءان" in sh_b and "ء" not in vt_c and "أ" not in vt_c:
                        new_bn, tag = 500, "naql"
                        actions["link:500_quran_naql"] += 1
                    # النبيء/النبوءة/أنبياء لنافع (456)
                    elif r in ("qaloon", "warsh_azraq") and ("نبي" in sh_b or "نبو" in sh_b) and any(c in vt_c for c in ("ء", "ئ", "ؤ")):
                        new_bn = 456
                        actions["link:456_nabi"] += 1
                    # هزؤا (458)
                    elif r in ("bazzi", "qunbul", "duri_abu_amr", "susi") and "هزو" in sh_b and any(c in vt_c for c in ("ؤ", "ء")):
                        new_bn = 458
                        actions["link:458_huzua"] += 1
                    # ضم أول الساكنين لثالث يضم لزوماً (493)
                    elif (
                        cb.endswith("\u0650")
                        and cv.endswith("\u064f")
                        and cb[:-1] == cv[:-1]
                        and is_third_letter_damm(nw_c)
                    ):
                        new_bn = 493
                        actions["link:493_sakinayn_damm"] += 1
                    # نقل الآخرة لورش (225)
                    elif r == "warsh_azraq" and is_alakhira_naql(bt_c, vt_c):
                        new_bn, tag = 225, "naql"
                        actions["link:225_alakhira"] += 1
                    # إسقاط الهمزة الأولى (جاء أ...) (201)
                    elif (
                        r in ("qaloon", "bazzi", "qunbul", "duri_abu_amr", "susi")
                        and sh_b == "جاء"
                        and strip_har(vt) == "جا"
                        and nw_c.startswith("\u0623")
                    ):
                        new_bn = 201
                        actions["link:201_jaa_drop"] += 1
                    # الذي/التي قبل همز قطع في قالون (قصر المنفصل 168 مع فرق شدة رسمي)
                    elif (
                        r == "qaloon"
                        and sh_b in ("ٱلذى", "ٱلتى", "الذى", "التى")
                        and "\u0653" in bt_c
                        and "\u0653" not in vt_c
                        and nw0 in HAMZAT_QAT
                    ):
                        new_bn, new_status, tag = 168, "reviewed", "madd_munfasil_qasr"
                        actions["link:168_alladhi_rev"] += 1
                    # المخلصين (776 — reviewed لحين مراجعة عجز البيت)
                    elif r in ("bazzi", "qunbul", "duri_abu_amr", "susi") and "مخلص" in sh_b and "\u0644\u0650" in vt_c and "\u0644\u064e" in bt_c:
                        new_bn, new_status = 776, "reviewed"
                        actions["link:776_mukhlisin_rev"] += 1

                # 4. الترقية إلى verified للأبيات المؤكدة نصياً فقط
                if new_bn is not None and r in SAFE_VERIFY_BAYTS.get(new_bn, set()):
                    if new_bn == 168 and sh_b in ("ٱلذى", "ٱلتى", "الذى", "التى"):
                        pass  # تُترك reviewed لفرق الشدة الرسمي
                    else:
                        new_status = "verified"
                        actions[f"ver:bayt_{new_bn}"] += 1
                elif new_bn == 115 and r == "susi":
                    if vt.count("\u0651") > bt.count("\u0651") or (
                        cb and cb[-1] in "\u064e\u064f\u0650" and (not cv or cv[-1] not in "\u064e\u064f\u0650")
                    ):
                        new_status = "verified"
                        actions["ver:bayt_115_susi"] += 1
                elif new_bn == 320 and r in ("duri_abu_amr", "susi") and is_ra_taraf_maksur(bt):
                    new_status = "verified"
                    actions["ver:bayt_320"] += 1

                expected_btxt = shat_text.get(new_bn, "") if new_bn is not None else ""
                if (
                    new_bn != orig_bn
                    or new_status != status
                    or tag is not None
                    or expected_btxt != orig_bt
                ):
                    set_ev(e, new_bn, shat_text, tag)
                    e["status"] = new_status
                    changed = True

                per_r[r][new_status] += 1
                if new_bn is None:
                    rem_nobayt[(bt, vt)] += 1
                    rem_nobayt_r[(bt, vt)].add(r)
                kept.append(e)

            if changed:
                doc["entries"] = kept
                f.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                files_changed += 1

    log_path = ROOT / "reports" / "ga_v1_deleted.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as fh:
        for row in deleted_log:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"=== GA FINISH v1 DONE | files_changed={files_changed} ===")
    print("Deleted:", {k: v for k, v in actions.items() if k.startswith("del:")})
    print("Fixed:", {k: v for k, v in actions.items() if k.startswith("fix:")})
    print("Linked:", {k: v for k, v in actions.items() if k.startswith("link:")})
    print("Verified total promoted:", sum(v for k, v in actions.items() if k.startswith("ver:")))
    print("=== CHECK NEW BAYT TEXTS ===")
    for n in (201, 214, 386, 458, 493, 494, 500, 776):
        print(f"  {n}: {shat_text.get(n)}")
    print("=== GROUP A STATUS AFTER THIS RUN ===")
    tot = Counter()
    for r in GA:
        print(f"  {r:12s}: {dict(sorted(per_r[r].items()))}")
        tot.update(per_r[r])
    print(f"  TOTAL GA    : {dict(sorted(tot.items()))}")
    print(f"=== REMAINING NO-BAYT UNIQUE={len(rem_nobayt)} TOTAL={sum(rem_nobayt.values())} ===")
    for (b, v), c in rem_nobayt.most_common(15):
        rs = ",".join(sorted(x[:3] for x in rem_nobayt_r[(b, v)]))
        print(f"  {c:4d}x [{rs}] {b} -> {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
