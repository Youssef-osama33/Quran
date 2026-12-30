from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BASE_DIR = ROOT / "text" / "hafs_base"
DIFFS_DIR = ROOT / "diffs"
META_DIR = ROOT / "meta"

GROUP_A = ["qaloon", "warsh_azraq", "bazzi", "qunbul", "duri_abu_amr", "susi"]
GROUP_B = [
    "ibn_dhakwan", "hisham", "ibn_wardan", "ibn_jammaz",
    "ishaq", "idris", "khalaf_hamzah", "khallad",
    "duri_kisai", "abu_harith", "ruways", "rawh",
]
PAIRS = [
    ("qaloon", "warsh_azraq"),
    ("bazzi", "qunbul"),
    ("duri_abu_amr", "susi"),
    ("ibn_dhakwan", "hisham"),
    ("ibn_wardan", "ibn_jammaz"),
    ("ishaq", "idris"),
    ("khalaf_hamzah", "khallad"),
    ("duri_kisai", "abu_harith"),
    ("ruways", "rawh"),
]

WAQF_RE = re.compile(r"[\u06d6-\u06db\u06dd\u06de\s]+")
MADD_RE = re.compile(r"(4|٤|أربع|توسط|إشباع|حركت|حركات|مد\s+ال)")
RULE_KW_RE = re.compile(
    r"(إمال|امال|تقليل|إدغام|ادغام|إظهار|اظهار|إشمام|اشمام|"
    r"تسهيل|إبدال|ابدال|نقل|سكت|صلة|صلت|اختلاس|روم|رَوم|"
    r"ضم\s|كسر\s|فتح\s|تشديد|تخفيف|تاء|ياء|نون|ثاء|همز|حذف)"
)


def canon_strict(text: str) -> str:
    s = unicodedata.normalize("NFC", text or "")
    s = WAQF_RE.sub("", s)
    s = s.replace("\u0640", "").replace("\u0671", "\u0627")
    s = s.replace("\u0622", "\u0627\u0653")
    s = s.replace("\u06e4", "\u0653").replace("\u06e1", "\u0652")
    s = re.sub(r"\u0648\u0627\u06df$", "\u0648\u0627\u0652", s)
    s = s.replace("\u08f0", "\u064b").replace("\u08f1", "\u064c")
    s = s.replace("\u08f2", "\u064d")
    s = re.sub(r"(\u0650\u0651?|\u0651\u0650)\u0649(?!\u0670)", "\\1\u064a", s)
    return unicodedata.normalize("NFC", s)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def short(text: str, n: int = 120) -> str:
    return " ".join((text or "").split())[:n]


def run_audit(out_path: Path) -> None:
    base_cache: dict[str, dict[str, str]] = {}

    def get_base(stem: str) -> dict[str, str]:
        if stem not in base_cache:
            bp = BASE_DIR / f"{stem}.json"
            if not bp.exists():
                base_cache[stem] = {}
            else:
                doc = load_json(bp)
                base_cache[stem] = {
                    w["loc"]: w.get("uthmani", w.get("text", ""))
                    for a in doc.get("ayahs", [])
                    for w in a.get("words", [])
                }
        return base_cache[stem]

    riwayat = sorted(d.name for d in DIFFS_DIR.iterdir() if d.is_dir())
    sigs: dict[str, set[tuple[str, str, tuple[str, ...]]]] = {}
    grp_a_pairs: Counter[tuple[str, str]] = Counter()
    grp_b_pairs: Counter[tuple[str, str]] = Counter()
    grp_a_fo_cats: Counter[str] = Counter()
    grp_b_fo_cats: Counter[str] = Counter()
    grp_b_fo_samples: dict[str, list[str]] = {}
    special_entries: list[str] = []
    rows: list[str] = []
    totals = Counter()

    for name in riwayat:
        rdir = DIFFS_DIR / name
        st = Counter()
        s_set: set[tuple[str, str, tuple[str, ...]]] = set()
        for f in sorted(rdir.glob("*.json")):
            if not f.stem.isdigit():
                continue
            doc = load_json(f)
            if not isinstance(doc, dict):
                continue
            base_map = get_base(f.stem)
            seen_locs: Counter[str] = Counter()
            for e in doc.get("entries", []):
                if not isinstance(e, dict):
                    continue
                loc = e.get("loc", "")
                op = e.get("op", "?")
                status = e.get("status", "?")
                base_t = e.get("base_text", "")
                vs = e.get("variants") or []
                v_texts = tuple(v.get("text", "") for v in vs)
                v0 = v_texts[0] if v_texts else ""
                note = e.get("reviewer_notes", "") or ""
                ev = e.get("evidence") or {}
                has_bayt = ev.get("bayt_number") is not None

                seen_locs[loc] += 1
                s_set.add((loc, op, v_texts))
                st["total"] += 1
                totals["total"] += 1

                if status == "verified":
                    st["ver"] += 1
                    totals["ver"] += 1
                else:
                    st["unver"] += 1
                    totals["unver"] += 1
                    if op == "feature_only":
                        st["d_fo"] += 1
                        totals["d_fo"] += 1
                    elif op == "replace":
                        st["d_rep"] += 1
                        totals["d_rep"] += 1
                        if name in GROUP_A:
                            grp_a_pairs[(base_t, v0)] += 1
                        elif name in GROUP_B:
                            grp_b_pairs[(base_t, v0)] += 1
                    else:
                        st["d_oth"] += 1
                        totals["d_oth"] += 1

                if status == "reviewed" or op in ("delete", "insert"):
                    special_entries.append(
                        f"{name} | {loc} | {status}:{op} | "
                        f"{base_t} -> {v0} | {short(note, 55)}"
                    )

                if loc not in base_map:
                    st["no_loc"] += 1
                elif canon_strict(base_t) != canon_strict(base_map[loc]):
                    st["bad_base"] += 1

                if status != "verified":
                    if not has_bayt:
                        st["no_bayt"] += 1
                    if op == "replace" and canon_strict(base_t) == canon_strict(v0):
                        st["id_rep"] += 1
                    if op == "feature_only":
                        target = grp_a_fo_cats if name in GROUP_A else grp_b_fo_cats
                        if len(vs) > 1:
                            cat_fo = "multi_var"
                        elif canon_strict(base_t) != canon_strict(v0):
                            cat_fo = "text_diff"
                        elif has_bayt:
                            cat_fo = "has_bayt"
                        elif MADD_RE.search(note) and not RULE_KW_RE.search(note):
                            cat_fo = "madd_only"
                        elif RULE_KW_RE.search(note):
                            cat_fo = "rule_kw"
                        else:
                            cat_fo = "other_note"
                        target[cat_fo] += 1
                        if name in GROUP_B:
                            lst = grp_b_fo_samples.setdefault(cat_fo, [])
                            if len(lst) < 3:
                                lst.append(
                                    f"{name} {loc} | {base_t} | {short(note, 55)}"
                                )

            st["dups"] += sum(c - 1 for c in seen_locs.values() if c > 1)

        sigs[name] = s_set
        rows.append(
            f"{name:14s} ver={st['ver']:4d} dRep={st['d_rep']:5d} "
            f"dFO={st['d_fo']:4d} dOth={st['d_oth']} noBayt={st['no_bayt']:5d} "
            f"dup={st['dups']} badB={st['bad_base']} idR={st['id_rep']}"
        )

    lines = [
        "=== TOTALS ===",
        (
            f"riwayat={len(riwayat)} total={totals['total']} "
            f"verified={totals['ver']} unver={totals['unver']} "
            f"dRep={totals['d_rep']} dFO={totals['d_fo']} dOth={totals['d_oth']}"
        ),
        "=== PER RIWAYA ===",
        *rows,
        "=== PAIR OVERLAPS ===",
    ]
    for a, b in PAIRS:
        if a in sigs and b in sigs:
            inter = len(sigs[a] & sigs[b])
            pct = inter * 100 // max(1, min(len(sigs[a]), len(sigs[b])))
            lines.append(
                f"{a}({len(sigs[a])}) vs {b}({len(sigs[b])}) "
                f"-> shared={inter} ({pct}%)"
            )

    lines.append(f"=== SPECIAL ({len(special_entries)}) ===")
    lines.extend(special_entries[:20])

    lines.append(
        f"=== GROUP A UNIQUE (base->var): {len(grp_a_pairs)} "
        f"(FO={dict(grp_a_fo_cats)}) ==="
    )
    for (b, v), c in grp_a_pairs.most_common(15):
        lines.append(f"  {c:4d}x | {b} -> {v}")

    lines.append(
        f"=== GROUP B UNIQUE (base->var): {len(grp_b_pairs)} "
        f"(FO={dict(grp_b_fo_cats)}) ==="
    )
    for (b, v), c in grp_b_pairs.most_common(15):
        lines.append(f"  {c:4d}x | {b} -> {v}")

    lines.append("=== GROUP B FO SAMPLES ===")
    for k, lst in grp_b_fo_samples.items():
        lines.append(f"[{k}]")
        lines.extend(f"  {s}" for s in lst)

    lines.append("=== META SCHEMAS ===")
    umap = load_json(META_DIR / "usul_evidence_map.json")
    for k, v in umap.items():
        sz = len(v) if isinstance(v, (dict, list)) else v
        lines.append(f"usul.{k}: {type(v).__name__} len={sz}")
        if isinstance(v, dict) and v:
            ks = list(v.keys())[:10]
            lines.append(f"  keys={ks}")
            lines.append(f"  sample={short(json.dumps(v[ks[0]], ensure_ascii=False), 140)}")
        elif isinstance(v, list) and v:
            lines.append(f"  sample={short(json.dumps(v[0], ensure_ascii=False), 140)}")

    for p_name in ("shatibiyyah", "durrah"):
        pd = load_json(META_DIR / "poems" / f"{p_name}.json")
        info = [
            f"{k}:{type(v).__name__}({len(v) if isinstance(v, (dict, list)) else v})"
            for k, v in pd.items()
        ]
        lines.append(f"{p_name}: " + ", ".join(info))
        for k, v in pd.items():
            if isinstance(v, list) and v:
                lines.append(
                    f"  {k}[0]={short(json.dumps(v[0], ensure_ascii=False), 140)}"
                )
                break
            if isinstance(v, dict) and len(v) > 20:
                fk = next(iter(v))
                lines.append(
                    f"  {k}[{fk}]={short(json.dumps(v[fk], ensure_ascii=False), 140)}"
                )
                break

    out_path.parent.mkdir(parents=True, exist_ok=True)
    full_text = "\n".join(lines) + "\n"
    out_path.write_text(full_text, encoding="utf-8")
    print(full_text)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["audit"])
    ap.add_argument("--out", type=Path, default=ROOT / "reports" / "master_audit.md")
    args = ap.parse_args()
    if args.cmd == "audit":
        run_audit(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
