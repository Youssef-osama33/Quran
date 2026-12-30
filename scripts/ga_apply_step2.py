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
HUWA_HIYA_SET = {"وهو", "فهو", "لهو", "وهى", "فهى", "لهى", "وهي", "فهي", "لهي"}
BASE_AR = r"\u0621-\u063a\u0641-\u064a\u0671"
INIT_CLUSTER_RE = re.compile(rf"^([^{BASE_AR}]*[{BASE_AR}][\u064b-\u065f\u0670]*)")
FIRST_BASE_RE = re.compile(rf"[{BASE_AR}]")
TANWEEN_END_RE = re.compile(r"[\u064b\u064c\u064d\u08f0\u08f1\u08f2][\u0627\u0649\u06e2\u06ed]*$")
WAW_SAKIN_ALIF_RE = re.compile(r"\u0648[\u0652\u06e1]\u0627\u06df$")
VOWEL_CHARS = set("\u064e\u064f\u0650\u0653")
NON_CONS_END = set("اوى\u0670\u064e\u064f\u0650\u0651\u0653\u06df\u06e2\u06ed")


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def strip_waqf(s: str) -> str:
    return WAQF_RE.sub("", unicodedata.normalize("NFC", s or ""))


def strip_har(s: str) -> str:
    return re.sub(r"[\u064b-\u065f\u0670\u06d6-\u06ed\u0640]", "", unicodedata.normalize("NFC", s or ""))


def canon(t: str) -> str:
    s = unicodedata.normalize("NFC", t or "")
    s = WAQF_RE.sub("", s)
    s = s.replace("\u0640", "").replace("\u0671", "\u0627").replace("\u0622", "\u0627\u0653")
    s = s.replace("\u06e4", "\u0653").replace("\u06e1", "\u0652")
    s = re.sub(r"\u0648\u0627\u06df$", "\u0648\u0627\u0652", s)
    s = s.replace("\u08f0", "\u064b").replace("\u08f1", "\u064c").replace("\u08f2", "\u064d")
    s = re.sub(r"(\u0650\u0651?|\u0651\u0650)\u0649(?!\u0670)", lambda m: m.group(1) + "\u064a", s)
    return unicodedata.normalize("NFC", s)


def prev_allows_naql(pw: str) -> bool:
    if pw == "^":
        return False
    p = strip_waqf(pw)
    if not p:
        return False
    if TANWEEN_END_RE.search(p):
        return True
    if p.endswith(("\u0652", "\u06e1")):
        return True
    if WAW_SAKIN_ALIF_RE.search(p):
        return True
    last = p[-1]
    if last not in NON_CONS_END:
        return True
    return False


def is_initial_meem_shaddah_drop(cb: str, cv: str) -> bool:
    mb = INIT_CLUSTER_RE.match(cb)
    mv = INIT_CLUSTER_RE.match(cv)
    if not mb or not mv:
        return False
    hb, hv = mb.group(1), mv.group(1)
    if "\u0651" not in hb or "\u0651" in hv:
        return False
    if hb.replace("\u0651", "", 1) + cb[mb.end():] != cv:
        return False
    fb = FIRST_BASE_RE.search(cb)
    return bool(fb and fb.group(0) == "م")


def is_genuine_hamzatayn(bt: str) -> bool:
    sh = strip_har(bt)
    if any(x in sh for x in ("لئلا", "يؤاخذ", "ارءيت", "افرءيت", "هانت", "سيء")):
        return False
    return bool(re.match(r"^[وفلبك]?[أإآء][أإآءؤئ]", sh))


def set_ev(e: dict, bayt_no: int | None, shat_text: dict[int, str], tag: str | None = None) -> None:
    ev = e.setdefault("evidence", {})
    ev["poem"] = "shatibiyyah"
    ev["bayt_number"] = bayt_no
    ev["bayt_text"] = shat_text.get(bayt_no, "") if bayt_no is not None else ""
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

    # تحقق من وجود أبيات خاصة من النص الحقيقي للشاطبية
    has_173_yua = "يؤاخذ" in strip_har(shat_text.get(173, ""))
    has_223_liala = "لئلا" in strip_har(shat_text.get(223, ""))
    has_456_nabi = "النبي" in strip_har(shat_text.get(456, ""))

    # فحص البيت المستخدم في شعبة لكلمة تذكرون
    shubah_tadh = Counter()
    for f in sorted((DIFFS / "shubah").glob("*.json")):
        if not f.stem.isdigit():
            continue
        for e in load_json(f).get("entries", []):
            if "تَذَكَّرُونَ" in e.get("base_text", "") or "تذك" in strip_har(e.get("base_text", "")):
                bn = (e.get("evidence") or {}).get("bayt_number")
                shubah_tadh[bn] += 1

    ctx_cache: dict[str, dict[str, tuple[str, str, str]]] = {}

    def get_ctx(stem: str) -> dict[str, tuple[str, str, str]]:
        if stem not in ctx_cache:
            doc = load_json(BASE / f"{stem}.json")
            ayahs = doc["ayahs"]
            m: dict[str, tuple[str, str, str]] = {}
            for ai, a in enumerate(ayahs):
                ws = a["words"]
                nxt_ayah_first = (
                    ayahs[ai + 1]["words"][0]["uthmani"]
                    if ai + 1 < len(ayahs) and ayahs[ai + 1].get("words")
                    else "$"
                )
                for i, w in enumerate(ws):
                    pw = ws[i - 1]["uthmani"] if i > 0 else "^"
                    nw = ws[i + 1]["uthmani"] if i + 1 < len(ws) else "$"
                    m[w["loc"]] = (pw, nw, nxt_ayah_first)
            ctx_cache[stem] = m
        return ctx_cache[stem]

    deleted_log: list[dict] = []
    stats = Counter()
    fixed_moves = Counter()
    linked_new = Counter()
    ejected_182 = Counter()
    ejected_290 = Counter()
    audit_samples: dict[int, list[str]] = defaultdict(list)
    rem_nobayt = Counter()
    rem_nobayt_r: dict[tuple[str, str], set[str]] = defaultdict(set)
    per_r: dict[str, Counter] = defaultdict(Counter)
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
                if e.get("status") == "verified" or e.get("op") != "replace":
                    kept.append(e)
                    per_r[r][f"{e.get('status')}:{e.get('op')}"] += 1
                    continue

                loc = e["loc"]
                bt = e.get("base_text", "")
                vt = (e.get("variants") or [{}])[0].get("text", "")
                note = e.get("reviewer_notes", "") or ""
                is_auto = "Auto-extracted" in note
                pw, nw, nxt_a0 = ctx.get(loc, ("^", "$", "$"))
                pw_c = strip_waqf(pw)
                nw_c = strip_waqf(nw)
                nxt_a0_c = strip_waqf(nxt_a0)
                bt_c = strip_waqf(bt)
                vt_c = strip_waqf(vt)
                cb, cv = canon(bt), canon(vt)
                nw0 = nw_c[0] if nw_c else "$"
                na0 = nxt_a0_c[0] if nxt_a0_c else "$"
                ev = e.get("evidence") or {}
                orig_bn = ev.get("bayt_number")
                orig_status = e.get("status", "draft")
                orig_bt = ev.get("bayt_text", "")

                # 1. حذف ضوضاء التشفير/الرسم المؤكدة رياضياً
                del_reason = None
                if is_auto:
                    if bt_c == "\u0625\u0650\u0633\u0652\u0631\u064e\u0670\u0653\u0621\u0650\u064a\u0644\u064e" and vt_c == "\u0625\u0650\u0633\u0652\u0631\u064e\u0622\u0621\u0650\u064a\u0644\u064e":
                        del_reason = "israil_rasm"
                    elif bt_c.startswith("\u0648\u064e\u0671") and vt_c.startswith("\u0648\u064e\u0627\u064e"):
                        bnorm = unicodedata.normalize("NFC", bt_c).replace("\u0671", "\u0627").replace("\u06df", "\u0652")
                        vnorm = unicodedata.normalize("NFC", vt_c).replace("\u06e1", "\u0652")
                        if bnorm == "\u0648\u064e\u0627" + vnorm[4:]:
                            del_reason = "wasl_stray_fatha"

                if del_reason:
                    stats[f"del:{del_reason}"] += 1
                    stats["del:TOTAL"] += 1
                    deleted_log.append({
                        "riwaya": r, "loc": loc, "reason": del_reason,
                        "base": bt, "var": vt,
                    })
                    changed = True
                    continue

                new_bn = orig_bn
                new_status = orig_status
                tag = None

                # 2. تصحيح الأبيات الخاطئة المكتشفة في الفحص السابق
                if orig_bn == 110 and r == "warsh_azraq":
                    if nw0 in HAMZAT_QAT:
                        new_bn = 111
                        tag = "meem_jam_silah"
                        new_status = "reviewed"
                        fixed_moves["warsh_110->111"] += 1
                    else:
                        new_bn = None
                        new_status = "draft"
                        fixed_moves["warsh_110->null"] += 1
                elif orig_bn == 110 and r in ("bazzi", "qunbul"):
                    new_status = "reviewed"
                    tag = "meem_jam_silah"
                elif orig_bn == 158 and r in ("bazzi", "qunbul"):
                    new_status = "reviewed"
                    tag = "ha_kinayah_silah"
                elif orig_bn == 168 and r in ("qaloon", "bazzi", "qunbul", "susi"):
                    new_status = "reviewed"
                    tag = "madd_munfasil_qasr"
                elif orig_bn == 107:
                    new_status = "reviewed"
                elif orig_bn == 170 and r == "warsh_azraq" and "أنا" in strip_har(bt):
                    if nw0 in HAMZAT_QAT:
                        new_bn = 519
                        new_status = "reviewed"
                        fixed_moves["warsh_170->519"] += 1
                    else:
                        new_bn = None
                        new_status = "draft"
                        fixed_moves["warsh_170->null"] += 1
                elif orig_bn == 182:
                    sh_bt = strip_har(bt)
                    if r == "warsh_azraq" and "لئلا" in sh_bt and has_223_liala:
                        new_bn = 223
                        new_status = "reviewed"
                        fixed_moves["182->223_liala"] += 1
                    elif r == "warsh_azraq" and "يؤاخذ" in sh_bt and has_173_yua:
                        new_bn = 173
                        new_status = "draft"
                        fixed_moves["182->173_yua"] += 1
                    elif not is_genuine_hamzatayn(bt):
                        new_bn = None
                        new_status = "draft"
                        ejected_182[(r, bt, vt)] += 1
                        fixed_moves["182->null_non_hamzatayn"] += 1
                elif orig_bn == 290:
                    sh_bt = strip_har(bt)
                    if r == "qaloon" and "نعما" in sh_bt:
                        new_bn = 534
                        new_status = "reviewed"
                        fixed_moves["290->534_nima"] += 1
                    elif is_genuine_hamzatayn(bt):
                        new_bn = 182
                        new_status = "draft"
                        fixed_moves["290->182_hamzatayn"] += 1
                    else:
                        new_bn = None
                        new_status = "draft"
                        ejected_290[(r, bt, vt)] += 1
                        fixed_moves["290->null"] += 1

                # 3. ربط الأصول المؤكدة للمدخلات التي بلا بيت
                if new_bn is None:
                    sh_bt = strip_har(bt)
                    # أ) قصر المنفصل (168) بما فيه أول هٰؤُلَاءِ والمفصول بين آيتين
                    if (
                        r in ("qaloon", "bazzi", "qunbul", "susi")
                        and cb.replace("\u0653", "") == cv.replace("\u0653", "")
                        and cb.count("\u0653") > cv.count("\u0653")
                    ):
                        if nw0 in HAMZAT_QAT:
                            new_bn, tag, new_status = 168, "madd_munfasil_qasr", "reviewed"
                            linked_new["168_before_qat"] += 1
                        elif "هؤل" in sh_bt and ("هَـٰٓؤُل" in bt or "هَٰٓؤُل" in bt):
                            new_bn, tag, new_status = 168, "madd_munfasil_qasr", "reviewed"
                            linked_new["168_haulai"] += 1
                        elif nw == "$" and na0 in HAMZAT_QAT:
                            new_bn, tag, new_status = 168, "madd_munfasil_qasr", "reviewed"
                            linked_new["168_cross_ayah"] += 1

                    # ب) نقل ورش (225) — حالة إسقاط الهمزة الأولى أو نقل حركتها للساكن قبلها
                    elif r == "warsh_azraq":
                        bt_first = bt_c[0] if bt_c else ""
                        if (
                            bt_first in ("إ", "أ", "آ")
                            and prev_allows_naql(pw)
                            and re.sub(r"^[إأآ][\u064e\u064f\u0650]?", "\u0627", cb)
                            == re.sub(r"^[إأآ\u0671][\u064e\u064f\u0650]?", "\u0627", cv)
                            and cb != cv
                        ):
                            new_bn, tag, new_status = 225, "naql", "reviewed"
                            linked_new["225_naql_drop_hamzah"] += 1
                        elif (
                            nw0 in HAMZAT_QAT
                            and not cb.endswith(("\u064e", "\u064f", "\u0650"))
                            and cv.endswith(("\u064e", "\u064f", "\u0650"))
                            and re.sub(r"\u0652$", "", cb) == re.sub(r"[\u064e\u064f\u0650]$", "", cv)
                        ):
                            new_bn, tag, new_status = 225, "naql", "reviewed"
                            linked_new["225_naql_move_vowel"] += 1

                    # ج) إسكان هاء هو/هي بعد و/ف/ل (447) لقالون والدوري والسوسي
                    if (
                        new_bn is None
                        and r in ("qaloon", "duri_abu_amr", "susi")
                        and sh_bt in HUWA_HIYA_SET
                        and ("\u0647\u0652" in vt or "\u0647\u06e1" in vt)
                    ):
                        new_bn, new_status = 447, "reviewed"
                        linked_new["447_huwa_hiya"] += 1

                    # د) أثر صلة ميم الجمع في البزي وقنبل (سقوط شدة الميم الأولى بعد ميم الجمع)
                    if (
                        new_bn is None
                        and r in ("bazzi", "qunbul")
                        and is_initial_meem_shaddah_drop(cb, cv)
                        and strip_har(pw).endswith(("هم", "كم", "تم"))
                    ):
                        new_bn, tag, new_status = 110, "meem_jam_silah", "reviewed"
                        linked_new["110_after_meem_jam"] += 1

                    # هـ) مد أنا وصلاً قبل همز قطع (519) لنافع
                    if (
                        new_bn is None
                        and r in ("qaloon", "warsh_azraq")
                        and sh_bt in ("انا", "وانا")
                        and "\u0622" in vt or (sh_bt in ("انا", "وانا") and "\u0653" in vt)
                    ):
                        if r in ("qaloon", "warsh_azraq") and sh_bt in ("انا", "وانا") and nw0 in HAMZAT_QAT:
                            new_bn, new_status = 519, "reviewed"
                            linked_new["519_ana"] += 1

                    # و) النبيء/النبوءة لنافع (456) — تُترك draft لحين مراجعة النص الكامل
                    if (
                        new_bn is None
                        and has_456_nabi
                        and r in ("qaloon", "warsh_azraq")
                        and ("نبي" in sh_bt or "نبو" in sh_bt)
                        and any(c in vt for c in ("ء", "ئ", "ؤ"))
                    ):
                        new_bn, new_status = 456, "draft"
                        linked_new["456_nabi_draft"] += 1

                # تعبئة bayt_text أو تحديثه إن تغير البيت أو كان فارغاً
                expected_btxt = shat_text.get(new_bn, "") if new_bn is not None else ""
                if (
                    new_bn != orig_bn
                    or new_status != orig_status
                    or tag is not None
                    or expected_btxt != orig_bt
                ):
                    set_ev(e, new_bn, shat_text, tag)
                    e["status"] = new_status
                    changed = True

                if new_bn in (115, 173, 182, 213, 215, 313, 315, 320, 456, 519, 534) and len(audit_samples[new_bn]) < 3:
                    audit_samples[new_bn].append(f"{r} {loc}: [{pw}] {bt}->{vt} [{nw}]")

                if new_bn is None:
                    rem_nobayt[(bt, vt)] += 1
                    rem_nobayt_r[(bt, vt)].add(r)
                    per_r[r]["draft_nobayt"] += 1
                else:
                    per_r[r][f"{new_status}_withbayt"] += 1
                kept.append(e)

            if changed:
                doc["entries"] = kept
                f.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                files_changed += 1

    log_path = ROOT / "reports" / "ga_step2_deleted.jsonl"
    with log_path.open("w", encoding="utf-8") as fh:
        for row in deleted_log:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"=== GA STEP 2 DONE | files_changed={files_changed} ===")
    print("Deleted:", dict(stats))
    print("Fixed moves:", dict(fixed_moves))
    print("Newly linked:", dict(linked_new))
    print("Ejected from 182:", ejected_182.most_common(12))
    print("Ejected from 290:", ejected_290.most_common(10))
    print("=== CHECK SHUBAH تذكرون & KEY BAYTS ===")
    print("  shubah tadhkirun bayts:", dict(shubah_tadh))
    for n in (173, 223, 314, 316, 456, 675, 679):
        print(f"  {n}: {shat_text.get(n)}")
    print("=== PER RIWAYA STATUS ===")
    for r in GA:
        print(f"  {r:12s}: {dict(sorted(per_r[r].items()))}")
    print("=== SAMPLES OF DRAFT-WITH-BAYT GROUPS ===")
    for bn in sorted(audit_samples):
        print(f"  [{bn}]: " + " | ".join(audit_samples[bn]))
    print(f"=== REMAINING NO-BAYT UNIQUE={len(rem_nobayt)} TOTAL={sum(rem_nobayt.values())} ===")
    for (b, v), c in rem_nobayt.most_common(25):
        rs = ",".join(sorted(x[:3] for x in rem_nobayt_r[(b, v)]))
        print(f"  {c:4d}x [{rs}] {b} -> {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
