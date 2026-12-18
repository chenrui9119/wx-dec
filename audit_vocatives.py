#!/usr/bin/env python3
"""称呼呼语审计：统计"对方消息里真正冲着你说的称呼"，区别于"提及他人"。

背景：朴素子串计数会把"韵如姐/小姐姐/师姐/庄哥/小马哥"以及转发群通知里的
"各位老师"都算成对方对你的称呼。本脚本按呼语规则重算：
  - 教师系（陈老师/陈老/陈sir 任意位置；"老师"须在句首或标点后；谢谢/麻烦/请等
    动词+老师）；
  - 其余称谓（领导/姐/哥/老板/经理/主任/教授/医生/同学/师傅/秘书长/师兄/师姐…）
    须在句首或标点后起呼；
  - 白名单：睿哥、帅哥 任意位置计（名+哥/帅 式称呼前字符仍是汉字）。

用法：
  python3 audit_vocatives.py                  # 审计 _deep50_list.json 里前 50 会话
  python3 audit_vocatives.py tang1995tang    # 只审计指定会话（可多个）
  python3 audit_vocatives.py --samples 5 tang1995tang   # 附哥/姐呼语句样例
"""
import csv, json, os, re, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "out", "wx_messages.csv")
LIST_PATH = os.path.join(HERE, "out", "profiles", "_deep50_list.json")

PUNCT = set("，,。.！!？?～~、：:；;（(「『“”‘’\"'】 \t　")
VERB_TEACHER = re.compile(r"(谢谢|麻烦|请|辛苦|打扰|请问|劳动)[^，。！？\s]{0,4}老师")
TERMS = ["老师", "领导", "姐", "哥", "老板", "经理", "主任", "教授",
         "医生", "同学", "师傅", "秘书长", "师兄", "师姐", "师哥"]
# 名+哥 / 帅 式称呼前字符仍是汉字，须任意位置计；不在 TERMS 里以免重复计数
WHITELIST_ANYWHERE = ["睿哥", "帅哥"]


def teacher_hit(cont):
    if "陈老师" in cont or "陈老" in cont or "陈sir" in cont:
        return True
    if VERB_TEACHER.search(cont):
        return True
    m = re.search(r"(^|[，。！!？?～~、：:；;（(「『“”‘’\s])老师", cont)
    return bool(m)


def vocative_counts(cont):
    out = collections.Counter()
    for t in TERMS:
        for m in re.finditer(re.escape(t), cont):
            if m.start() == 0 or cont[m.start() - 1] in PUNCT:
                out[t] += 1
    for t in WHITELIST_ANYWHERE:
        out[t] += cont.count(t)
    return out


def main():
    args = sys.argv[1:]
    samples = 0
    if "--samples" in args:
        i = args.index("--samples")
        samples = int(args[i + 1])
        args = args[:i] + args[i + 2:]
    convs = args or None
    if convs is None:
        with open(LIST_PATH, encoding="utf-8") as f:
            lst = json.load(f)
        convs = [e["conversation"] if isinstance(e, dict) else e for e in lst]
        convs = [c for c in convs if c][:50]
    convset = set(convs)
    teach = collections.Counter()
    voc = collections.defaultdict(collections.Counter)
    ex = collections.defaultdict(list)
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            c = r["conversation"]
            if c not in convset or r["is_self"] != "0" or r["type_code"] != "1":
                continue
            cont = r["content"] or ""
            if teacher_hit(cont):
                teach[c] += 1
            v = vocative_counts(cont)
            voc[c].update(v)
            if samples and c in convset and (v.get("哥") or v.get("姐")):
                if len(ex[c]) < samples:
                    ex[c].append((r["time_iso"], cont[:60]))
    print("== 教师系称呼消息数 / 各称谓呼语次数 ==")
    for c in convs:
        v = {k: n for k, n in voc[c].items() if n}
        print(f"{c}\tteach={teach[c]}\t{v}")
    for c in convs:
        if ex[c]:
            print(f"-- 样例 {c}")
            for t, s in ex[c]:
                print(f"   {t} {s}")


if __name__ == "__main__":
    main()