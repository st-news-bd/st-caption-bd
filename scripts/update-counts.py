#!/usr/bin/env python3
"""Keep the caption counts on Bangla Caption BD true, automatically.

Source of truth: the built-in caption data arrays in index.html
(var CAPTIONS and var EN_CAPTIONS) and the category lists
(var CATEGORIES and var EN_CATEGORIES).

What it rewrites (only when the numbers actually changed):
  * index.html — the hardcoded totals in the meta description,
    og:description, twitter:description, the JSON-LD WebSite
    description, the JSON-LD FAQ answer, the visible About line and
    the visible FAQ answer (including the live <span> wrappers the
    runtime JS updates: #about-total, #faq-total, #faq-cats).
  * categories/<id>.html — the per-category count in the meta
    description, og:description and the visible "<n> captions" line.

Run by .github/workflows/update-counts.yml on every push to main.
Safe to run by hand too: it only writes files whose content changes.

It never touches caption text, sections, the admin panel, or any
other part of the files — only the count numbers listed above.
"""

import os
import re
import sys
from collections import Counter

BN_DIGITS = "০১২৩৪৫৬৭৮৯"


def bn(n):
    """Arabic digits -> Bengali digits, e.g. 305 -> '৩০৫'."""
    return "".join(BN_DIGITS[int(d)] for d in str(n))


def extract_bracketed(text, start):
    """Return the [...] block starting at/after `start`, string-aware."""
    i = text.index("[", start)
    depth = 0
    j = i
    instr = False
    esc = False
    while j < len(text):
        ch = text[j]
        if instr:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                instr = False
        else:
            if ch == '"':
                instr = True
            elif ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    return text[i : j + 1]
        j += 1
    raise ValueError("unbalanced brackets")


def extract_paren_inner(text, start):
    """Return the inside of the (...) call starting at/after `start`."""
    i = text.index("(", start)
    depth = 0
    j = i
    instr = False
    esc = False
    while j < len(text):
        ch = text[j]
        if instr:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                instr = False
        else:
            if ch == '"':
                instr = True
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return text[i + 1:j]
        j += 1
    raise ValueError("unbalanced parens")


def split_top_objects(array_text):
    """Split a [...] literal into its top-level {...} objects."""
    objs = []
    depth = 0
    start = None
    instr = False
    esc = False
    for j, ch in enumerate(array_text):
        if instr:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                instr = False
            continue
        if ch == '"':
            instr = True
        elif ch == "{":
            if depth == 0:
                start = j
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start is not None:
                objs.append(array_text[start : j + 1])
                start = None
    return objs


def field(obj_text, name):
    m = re.search(r"\b" + re.escape(name) + r'\s*:\s*"([^"]*)"', obj_text)
    return m.group(1) if m else None


def sub_count(text, pattern, repl, label, expect):
    """Replace `pattern` with `repl`; fail unless it matched `expect` times."""
    new_text, n = re.subn(pattern, repl, text)
    if n != expect:
        raise SystemExit(
            "ERROR: %s: expected %d match(es), found %d" % (label, expect, n)
        )
    return new_text


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    index_path = os.path.join(root, "index.html")
    html = open(index_path, encoding="utf-8").read()

    # ---- count the real captions from the data arrays ----
    def var_array(name):
        m = re.search(r"var\s+" + name + r"\s*=\s*", html)
        if not m:
            raise SystemExit("ERROR: var %s not found in index.html" % name)
        base = extract_bracketed(html, m.end())
        # The data also grows through NAME.push(...) calls after the
        # literal (10 more per category, 20 for mother) — include
        # them, or the counts come out 305 instead of the real 525.
        parts = [base[1:-1]]
        for pm in re.finditer(r"(?<![A-Z_])" + name + r"\.push\(", html):
            parts.append(extract_paren_inner(html, pm.end() - 1))
        return "[" + ",".join(p for p in parts if p.strip()) + "]"

    cap_objs = split_top_objects(var_array("CAPTIONS"))
    en_objs = split_top_objects(var_array("EN_CAPTIONS"))
    if not cap_objs or not en_objs:
        raise SystemExit("ERROR: caption arrays parsed empty — refusing to run")

    cat_ids = set()
    for name in ("CATEGORIES", "EN_CATEGORIES"):
        for obj in split_top_objects(var_array(name)):
            cid = field(obj, "id")
            if cid:
                cat_ids.add(cid)
    bn_cats = len(split_top_objects(var_array("CATEGORIES")))
    en_cats = len(split_top_objects(var_array("EN_CATEGORIES")))

    per_cat = Counter()
    for obj in cap_objs + en_objs:
        cid = field(obj, "c")
        if not cid:
            raise SystemExit("ERROR: a caption entry has no 'c' (category) field")
        if cid not in cat_ids:
            raise SystemExit(
                "ERROR: caption in unknown category %r — check the data" % cid
            )
        per_cat[cid] += 1

    # Live total = built-in captions + approved visitor captions.
    # REMOTE_APPROVED is the approved visitor count from the admin
    # panel (44 on 1 Dec 2026, live total 569). Update it when more
    # visitor captions are approved so the static totals stay true.
    REMOTE_APPROVED = 44
    total = len(cap_objs) + len(en_objs) + REMOTE_APPROVED
    total_cats = bn_cats + en_cats
    print(
        "counts: total=%d (bn=%d, en=%d), categories=%d (bn=%d, en=%d)"
        % (total, len(cap_objs), len(en_objs), total_cats, bn_cats, en_cats)
    )
    print("per-category:", dict(sorted(per_cat.items())))

    t, b, e, c = bn(total), bn(bn_cats), bn(en_cats), bn(total_cats)

    # ---- index.html: rewrite the hardcoded numbers ----
    new_html = html
    # Meta description / og:description / twitter:description (same sentence x3)
    new_html = sub_count(
        new_html,
        r"Bangla Caption BD — [০-৯]+টি ফ্রি বাংলা",
        "Bangla Caption BD — %sটি ফ্রি বাংলা" % t,
        "meta total",
        3,
    )
    new_html = sub_count(
        new_html,
        r"সহ [০-৯]+টি বাংলা ও [০-৯]+টি English ক্যাটাগরি",
        "সহ %sটি বাংলা ও %sটি English ক্যাটাগরি" % (b, e),
        "meta category split",
        3,
    )
    # JSON-LD WebSite description: "…২১টি ক্যাটাগরিতে ৫২৫টি ক্যাপশন"
    new_html = sub_count(
        new_html,
        r"সহ [০-৯]+টি ক্যাটাগরিতে [০-৯]+টি ক্যাপশন",
        "সহ %sটি ক্যাটাগরিতে %sটি ক্যাপশন" % (c, t),
        "JSON-LD website description",
        1,
    )
    # FAQ sentence total — span form (visible FAQ) and plain form (JSON-LD)
    new_html = sub_count(
        new_html,
        r'(<span id="faq-total">)[০-৯]+টি(</span>)',
        r"\g<1>%sটি\g<2>" % t,
        "FAQ total (span)",
        1,
    )
    new_html = sub_count(
        new_html,
        r"Bangla Caption BD-তে [০-৯]+টি বাংলা ও English ক্যাপশন এক জায়গায় পাবেন",
        "Bangla Caption BD-তে %sটি বাংলা ও English ক্যাপশন এক জায়গায় পাবেন" % t,
        "FAQ total (plain)",
        1,
    )
    # FAQ sentence category split — span form (visible) and plain (JSON-LD)
    new_html = sub_count(
        new_html,
        r'(<span id="faq-cats">)[০-৯]+টি বাংলা ও [০-৯]+টি English(</span>)',
        r"\g<1>%sটি বাংলা ও %sটি English\g<2>" % (b, e),
        "FAQ category split (span)",
        1,
    )
    new_html = sub_count(
        new_html,
        r"— [০-৯]+টি বাংলা ও [০-৯]+টি English ক্যাটাগরিতে সাজানো",
        "— %sটি বাংলা ও %sটি English ক্যাটাগরিতে সাজানো" % (b, e),
        "FAQ category split (plain)",
        1,
    )
    # About line: "<b>[<span id="about-total">]৫২৫টি[</span>] ক্যাপশন:</b>"
    new_html = sub_count(
        new_html,
        r'<b>(<span id="about-total">)?[০-৯]+টি(</span>)? ক্যাপশন:</b>',
        '<b><span id="about-total">%sটি</span> ক্যাপশন:</b>' % t,
        "About total",
        1,
    )

    changed = []
    if new_html != html:
        open(index_path, "w", encoding="utf-8").write(new_html)
        changed.append("index.html")

    # ---- category pages: rewrite the per-category counts ----
    cat_dir = os.path.join(root, "categories")
    for fname in sorted(os.listdir(cat_dir)):
        if not fname.endswith(".html"):
            continue
        cid = fname[:-5]
        if cid not in per_cat:
            print("skip %s: no built-in captions for this category" % fname)
            continue
        n = per_cat[cid]
        path = os.path.join(cat_dir, fname)
        text = open(path, encoding="utf-8").read()
        new_text = text
        if cid.startswith("en-"):
            new_text = sub_count(
                new_text,
                r"— [0-9]+ captions in one place",
                "— %d captions in one place" % n,
                "%s meta count" % fname,
                2,
            )
            new_text = sub_count(
                new_text,
                r'<p class="sub">[0-9]+ captions</p>',
                '<p class="sub">%d captions</p>' % n,
                "%s visible count" % fname,
                1,
            )
        else:
            new_text = sub_count(
                new_text,
                r"— [০-৯]+টি ক্যাপশন এক জায়গায়",
                "— %sটি ক্যাপশন এক জায়গায়" % bn(n),
                "%s meta count" % fname,
                2,
            )
            new_text = sub_count(
                new_text,
                r'<p class="sub">[০-৯]+টি ক্যাপশন</p>',
                '<p class="sub">%sটি ক্যাপশন</p>' % bn(n),
                "%s visible count" % fname,
                1,
            )
        # sanity: baked-in caption list length should match the count
        m = re.search(r'<ul class="cap-list">(.*?)</ul>', new_text, re.S)
        if m:
            listed = m.group(1).count("<li")
            if listed != n:
                print(
                    "WARNING: %s lists %d captions but data has %d"
                    % (fname, listed, n)
                )
        if new_text != text:
            open(path, "w", encoding="utf-8").write(new_text)
            changed.append("categories/" + fname)

    if changed:
        print("updated:", ", ".join(changed))
    else:
        print("no changes needed — all counts already correct")
    return 0


if __name__ == "__main__":
    sys.exit(main())
