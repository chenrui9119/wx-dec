#!/usr/bin/env python3
"""引语归属审计：核对报告 md 里的引号片段是否真出自语料、出自谁。

对每个引号片段（"" 或 「」，长度≥4）在 wx_messages.csv 中查找：
  SELF   本会话内、用户本人发过
  OTHER  本会话内、对方发过
  WRONG-CONV  语料里有、但不在本节会话（串会话或张冠李戴）
  NOT-FOUND   逐字匹配不到（转述、删节、概念引用——需人工判断）
匹配规则：先逐字全等；全等失败再在该会话消息内做子串包含（报告常截引长消息）。

用法：
  python3 audit_quotes.py                 # 审计 out/profiles/ 下 deep50/deep10/briefings
  python3 audit_quotes.py path/to/x.md   # 指定文件
  python3 audit_quotes.py --verbose      # 打印全部 SELF/OTHER 明细
"""
import csv, os, re, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "out", "wx_messages.csv")
DEFAULT_MDS = [os.path.join(HERE, "out", "profiles", n)
               for n in ("deep50.md", "deep10.md", "briefings.md")]
QUOTE_RE = re.compile(r'"([^"\n]{4,})"|「([^」\n]{4,})」')
HEAD_RE = re.compile(r"^## \d+\..*?（([^）]+)）")


def load_corpus():
    exact = collections.defaultdict(list)      # content -> [(conv, is_self)]
    per_conv = collections.defaultdict(list)   # conv -> [content]
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            c = (r["content"] or "").strip()
            if not c:
                continue
            exact[c].append((r["conversation"], r["is_self"]))
            per_conv[r["conversation"]].append(c)
    return exact, per_conv


def audit(md_path, exact, per_conv, verbose):
    lines = open(md_path, encoding="utf-8").read().split("\n")
    conv = None
    stats = collections.Counter()
    problems = []
    details = []
    for ln, line in enumerate(lines, 1):
        m = HEAD_RE.match(line)
        if m:
            conv = m.group(1)
            continue
        for qm in QUOTE_RE.finditer(line):
            span = (qm.group(1) or qm.group(2)).strip()
            if not span or conv is None:
                continue
            hits = exact.get(span)
            if hits:
                in_conv = [s for c, s in hits if c == conv]
                if in_conv:
                    side = "SELF" if "1" in in_conv else "OTHER"
                    stats[side] += 1
                    details.append((ln, side, span))
                else:
                    stats["WRONG-CONV"] += 1
                    problems.append((ln, "WRONG-CONV", span,
                                     sorted({c for c, _ in hits})))
                continue
            # 子串回退：仅在本会话消息内找
            sub = [c for c in per_conv.get(conv, []) if span in c]
            if sub:
                stats["SUBSTR"] += 1
                details.append((ln, "SUBSTR", span))
            else:
                stats["NOT-FOUND"] += 1
                problems.append((ln, "NOT-FOUND", span, ""))
    print(f"== {os.path.basename(md_path)}: {dict(stats)}")
    for ln, kind, span, extra in problems:
        print(f"   L{ln} {kind} {span[:48]!r} {extra if extra else ''}")
    if verbose:
        for ln, side, span in details:
            print(f"   L{ln} {side} {span[:48]!r}")
    return stats


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    verbose = "--verbose" in sys.argv
    mds = args or DEFAULT_MDS
    exact, per_conv = load_corpus()
    tot = collections.Counter()
    for p in mds:
        tot.update(audit(p, exact, per_conv, verbose))
    print(f"== TOTAL: {dict(tot)}")


if __name__ == "__main__":
    main()