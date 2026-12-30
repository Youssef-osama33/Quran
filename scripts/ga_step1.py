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

WAQF_RE = re.compile(r"[\u06d6-\u06db\u06dd\u06de\s]+")
BASE_AR = r"\u0621-\u063a\u0641-\u064a\u0671"
INIT_CLUSTER_RE = re.compile(rf"^([^{BASE_AR}]*[{BASE_AR}][\u064b-\u065f\u0670]*)")
FIRST_BASE_RE = re.compile(rf"[{BASE_AR}]")
PREV_NOON_TANWEEN_RE = re.compile(
    r"(?:[\u064b\u064c\u064d\u08f0\u08f1\u08f2][\u0627\u0649\u06e2\u06ed]*|\u0646[\u0652\u06e1\u06e2\u06ed]?)$"
)
IDGHAM_LETTERS = set("يومنرل")
HAMZAT_QAT = set("أإآؤئء")


def canon(t: str) -> str:
    s = unicodedata.normalize("NFC", t or "")
    s = WAQF_RE.sub("", s)
    s = s.replace("\u0640", "").replace("\u0671", "\u0627").replace("\u0622", "\u0627\u0653")
    s = s.replace("\u06e4", "\u0653").replace("\u06e1", "\u0652")
    s = re.sub(r"\u0648\u0627\u06df$", "\u0648\u0627\u0652", s)
    s = s.replace("\u08f0", "\u064b").replace("\u08f1", "\u064c").replace("\u08f2", "\u064d")
    s = re.sub(r"(\u0650\u0651?|\u0651\u0650)\u0649(?!\u0670)", lambda m: m.group(1) + "\u064a", s)
    return unicodedata.normalize("NFC", s)


def strip_har(s: str) -> str:
    return re.sub(r"[\u064b-\u065f\u0670\u06d6-\u06ed\u0640]", "", unicodedata.normalize("NFC", s or ""))


def strip_first_shaddah(s: str) -> tuple[str, int]:
    m = INIT_CLUSTER_RE.match(s)
    if not m:
        return s, 0
    head = m.group(1)
    cnt = head.count("\u0651")
    if cnt == 0:
        return s, 0
    return head.replace("\u0651", "", 1) + s[m.end():], 1


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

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

    deleted_log: list[dict] = []
    del_stats = Counter()
    kept_sh_ex: list[str] = []
    bayt_by_r: dict[int, Counter] = defaultdict(Counter)
    bayt_ex: dict[tuple[int, str], list[str]] = defaultdict(list)
    madd_check = Counter()
    madd_non_hamzah_ex: list[str] = []
    other_pairs = Counter()
    other_ex_r: dict[tuple[str, str], set[str]] = defaultdict(set)
    ham_non_warsh = Counter()
    files_changed = 0
    rem_total = 0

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
                    continue
                loc = e["loc"]
                bt = e.get("base_text", "")
                vt = (e.get("variants") or [{}])[0].get("text", "")
                note = e.get("reviewer_notes", "") or ""
                is_auto = "Auto-extracted" in note
                cb, cv = canon(bt), canon(vt)
                pw, nw = ctx.get(loc, ("^", "$"))
                pw_c = WAQF_RE.sub("", unicodedata.normalize("NFC", pw))
                nw_c = WAQF_RE.sub("", unicodedata.normalize("NFC", nw))

                reason = None
                if is_auto and cb == cv:
                    reason = "identical_canon"
                elif is_auto and cb != cv:
                    sb, nb = strip_first_shaddah(cb)
                    sv, nv = strip_first_shaddah(cv)
                    if sb == sv and nb != nv:
                        m1 = FIRST_BASE_RE.search(cb)
                        if m1 and m1.group(0) in IDGHAM_LETTERS and pw != "^" and PREV_NOON_TANWEEN_RE.search(pw_c):
                            reason = "dabt_idgham_shaddah"
                        elif len(kept_sh_ex) < 12:
                            kept_sh_ex.append(f"{r} {loc}: [{pw}] {bt}->{vt}")

                if reason:
                    del_stats[(r, reason)] += 1
                    del_stats[("ALL", reason)] += 1
                    deleted_log.append({
                        "riwaya": r, "loc": loc, "reason": reason,
                        "prev": pw, "base": bt, "var": vt,
                    })
                    changed = True
                    continue

                kept.append(e)
                rem_total += 1
                ev = e.get("evidence") or {}
                bn = ev.get("bayt_number")
                if bn is not None:
                    bayt_by_r[bn][r] += 1
                    if len(bayt_ex[(bn, r)]) < 2:
                        bayt_ex[(bn, r)].append(f"{loc} [{pw}] {bt}->{vt} [{nw}]")
                else:
                    if cb.replace("\u0653", "") == cv.replace("\u0653", "") and "\u0653" in cb and "\u0653" not in cv:
                        first_n = nw_c[0] if nw_c else "$"
                        kind = "before_hamzat_qat" if first_n in HAMZAT_QAT else f"before_{first_n}"
                        madd_check[(r, "qat" if first_n in HAMZAT_QAT else "OTHER")] += 1
                        if first_n not in HAMZAT_QAT and len(madd_non_hamzah_ex) < 10:
                            madd_non_hamzah_ex.append(f"{r} {loc}: {bt}->{vt} [{nw}] ({kind})")
                    elif r != "warsh_azraq" and re.sub(r"^[إأآ][\u064e\u064f\u0650]?", "ا", cb) == re.sub(r"^[إأآ][\u064e\u064f\u0650]?", "ا", cv):
                        ham_non_warsh[(r, bt, vt)] += 1
                    else:
                        other_pairs[(bt, vt)] += 1
                        other_ex_r[(bt, vt)].add(r)

            if changed:
                doc["entries"] = kept
                f.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                files_changed += 1

    log_path = ROOT / "reports" / "ga_safe_deleted.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as fh:
        for row in deleted_log:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"=== SAFE DELETE DONE: total_deleted={len(deleted_log)} files_changed={files_changed} rem_ga_replace={rem_total} ===")
    for k in ("identical_canon", "dabt_idgham_shaddah"):
        per = {r: del_stats[(r, k)] for r in GA}
        print(f"  {k}: {del_stats[('ALL', k)]} {per}")
    print("  Kept init-shaddah samples (safety check):", " | ".join(kept_sh_ex[:8]))

    print("=== CURRENT ASSIGNED BAYTS BY RIWAYA ===")
    for bn in sorted(bayt_by_r):
        print(f"  bayt {bn}: {dict(bayt_by_r[bn])}")
        for r in sorted(bayt_by_r[bn]):
            if bn in (110, 115, 158, 170, 182, 290) or (bn == 168 and r != "qaloon"):
                print(f"    ex[{r}]: " + " ; ".join(bayt_ex[(bn, r)]))

    print("=== MADDAH_DROP NEXT-WORD CHECK ===")
    print(" ", dict(madd_check))
    for x in madd_non_hamzah_ex:
        print("  NON-QAT:", x)

    print("=== NON-WARSH LEAD HAMZAH TOP 10 ===")
    for (r, b, v), c in ham_non_warsh.most_common(10):
        print(f"  {c:3d}x {r:12s} {b} -> {v}")

    print("=== TOP 35 REMAINING GA MISSING-BAYT PAIRS ===")
    for (b, v), c in other_pairs.most_common(35):
        rs = ",".join(sorted(x[:3] for x in other_ex_r[(b, v)]))
        print(f"  {c:4d}x [{rs}] {b} -> {v}")

    shat = {b["number"]: f"{b['sadr']} // {b['ajuz']}" for b in load_json(ROOT / "meta/poems/shatibiyyah.json")["bayts"]}
    print("=== SHATIBIYYAH EXACT BAYTS ===")
    for rng in [(108, 114), (182, 187)]:
        for n in range(rng[0], rng[1] + 1):
            print(f"  {n}: {shat.get(n)}")
    for label, pat in [("huwa", "وها هو"), ("nima", "نعم"), ("ana_mad", "أنا"), ("meem_sakin", "قبل ساكن")]:
        hits = [f"{n}:{shat[n][:65]}" for n in sorted(shat) if pat in strip_har(shat[n])]
        print(f"  [{label}] ({len(hits)}):", hits[:5])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
