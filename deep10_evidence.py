# -*- coding: utf-8 -*-
"""top10 双向单聊的证据包：分期/逐年主题/引语/语态结构 -> _deep10_evidence.txt"""
import csv, re, collections, datetime as dt

csv.field_size_limit(10 ** 9)
CATS = {
    "家庭亲属": ["妈妈", "爸爸", "老妈", "老爸", "儿子", "女儿", "老婆", "老公", "媳妇", "婆婆", "公公", "亲家", "咱家", "家里"],
    "工作同事": ["工作", "项目", "汇报", "会议", "开会", "单位", "同事", "领导", "老板", "甲方", "乙方", "合同", "验收", "发票", "报销", "加班"],
    "客户生意": ["报价", "下单", "订单", "发货", "物流", "合作", "推广", "带货", "优惠", "成交", "回款", "客户", "门店", "套餐"],
    "医疗就诊": ["门诊", "复查", "手术", "病历", "体检", "挂号", "科室", "主任", "医院"],
    "学校师生": ["同学", "学校", "班级", "作业", "课程", "上课", "毕业", "校友", "导师", "论文", "答辩", "学费", "老师"],
    "朋友社交": ["哈哈", "聚会", "约饭", "出来玩", "喝酒", "烧烤", "电影", "爬山", "健身", "打球"],
}
RUN = re.compile(r"[一-鿿]{2,}")
STOP = set("的了是在有和就不也还很到说与或及等被把给向对但从您我他她它们个们左右又会能要过想起出来")
STOPW = {"好的", "收到", "嗯嗯", "哈哈", "谢谢", "请问", "应该", "现在", "今天", "明天", "昨天", "可以", "没有", "不是", "一下", "一个", "我们", "你们", "他们", "这个", "那个", "什么", "怎么", "时候"}
def ngrams(t):
    c = collections.Counter()
    for run in RUN.findall(t):
        for i in range(len(run)):
            for j in (i + 2, i + 3):
                if j <= len(run):
                    g = run[i:j]
                    if g not in STOPW and not (set(g) <= STOP): c[g] += 1
    return c

# pass1: totals, pick top10 two-way single chats
tot = collections.Counter(); sf = collections.Counter()
for r in csv.DictReader(open("out/wx_messages.csv", newline="", encoding="utf-8")):
    c = r["conversation"]
    if "@" in c or c.startswith(("gh_", "brands", "notify")): continue
    tot[c] += 1
    if r["is_self"] == "1": sf[c] += 1
top10 = [c for c, n in tot.most_common() if sf[c] > 0 and tot[c] - sf[c] > 0][:10]
T = set(top10)
print("TOP10:", top10)

mon = collections.defaultdict(collections.Counter)
seq = collections.defaultdict(list)          # (ut, side)
types = collections.defaultdict(lambda: [collections.Counter(), collections.Counter()])
ng_month = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
ng_self_month = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
cat_month = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
terms = collections.defaultdict(collections.Counter)
emoji = collections.defaultdict(collections.Counter)
quotes = collections.defaultdict(lambda: {"o_first": None, "by_year": collections.defaultdict(list), "o_last": [], "m_last": []})
for r in csv.DictReader(open("out/wx_messages.csv", newline="", encoding="utf-8")):
    c = r["conversation"]
    if c not in T: continue
    ut = int(r["unix_time"])
    if ut < 946944000: continue
    tc = r["type_code"]; side = 0 if r["is_self"] == "1" else 1
    m = r["time_iso"][:7]; y = r["time_iso"][:4]
    mon[c][m] += 1
    seq[c].append((ut, side))
    types[c][side][r["type_name"]] += 1
    cont = r["content"] or ""
    if tc == "1":
        ng_month[c][m].update(ngrams(cont))
        if side == 0: ng_self_month[c][m].update(ngrams(cont))
        for cn, kws in CATS.items():
            for kw in kws:
                if kw in cont: cat_month[c][m][cn] += 1; break
        if side == 1:
            for t in ("老师", "老板", "领导", "主任", "经理", "医生", "教授", "同学", "师傅", "哥", "姐"):
                if t in cont: terms[c][t] += 1
            q = quotes[c]
            if q["o_first"] is None: q["o_first"] = (cont[:80], r["time_iso"][:10])
            if len(cont) >= 8:
                q["by_year"][y].append((cont[:80], r["time_iso"][:10]))
            q["o_last"].append((cont[:80], r["time_iso"][:10])); q["o_last"] = q["o_last"][-4:]
        else:
            q = quotes[c]
            q["m_last"].append((cont[:80], r["time_iso"][:10])); q["m_last"] = q["m_last"][-4:]
    emoji[c if side == 1 else c + "|m"].update([e for e in re.findall(r"[\U0001F300-\U0001FAFF]", cont)])

def pick(cnt, k=6, mn=4):
    out = []
    for g, n in cnt.most_common(400):
        if n < mn: break
        if any(g in p or p in g for p in out): continue
        out.append(g)
        if len(out) >= k: break
    return out

L = []
for c in top10:
    ms = sorted(mon[c]); peak = max(mon[c].values()); th = max(3, peak * 0.3)
    hot = [m for m in ms if mon[c][m] >= th]
    onset, end = (hot[0], hot[-1]) if hot else (ms[0], ms[-1])
    seq[c].sort()
    sess = 1; i_self = 0; i_oth = 0
    prev = seq[c][0]
    for e in seq[c][1:]:
        if e[0] - prev[0] > 43200:
            sess += 1
            if e[1] == 0: i_self += 1
            else: i_oth += 1
        prev = e
    if seq[c][0][1] == 0: i_self += 1
    else: i_oth += 1
    lat = []
    for a, b in zip(seq[c], seq[c][1:]):
        if a[1] == 1 and b[1] == 0 and b[0] - a[0] < 86400: lat.append(b[0] - a[0])
    lat.sort(); med = lat[len(lat) // 2] if lat else None
    L.append(f"\n================ {c} ================")
    L.append(f"total={sum(mon[c].values())} self={sf[c]} other={sum(mon[c].values())-sf[c]} first={ms[0]} last={ms[-1]} peak={peak}@{max(mon[c], key=mon[c].get)} onset={onset} end={end}")
    L.append(f"monthly: " + " ".join(f"{m}:{mon[c][m]}" for m in ms))
    L.append(f"initiator: self {i_self}/{sess} other {i_oth}/{sess}; reply-median-sec={med}")
    L.append(f"types self: {types[c][0].most_common(8)}")
    L.append(f"types other: {types[c][1].most_common(8)}")
    for ph, rng in (("early", [m for m in ms if m < onset]), ("freq", [m for m in ms if onset <= m <= end]), ("tail", [m for m in ms if m > end])):
        ng = collections.Counter(); ngm = collections.Counter(); cat = collections.Counter()
        for m in rng:
            ng.update(ng_month[c][m].most_common(10**6) if False else ng_month[c][m])
            ngm.update(ng_self_month[c][m])
            cat.update(cat_month[c][m])
        L.append(f"--{ph} {rng[0] if rng else '-'}~{rng[-1] if rng else '-'} n={len(rng)}")
        L.append(f"   other-words: {pick(ng, 8)}")
        L.append(f"   self-words: {pick(ngm, 6)}")
        L.append(f"   cats: {cat.most_common(3)}")
    L.append(f"terms calls-you: {terms[c].most_common(4)}")
    L.append(f"emoji other: {emoji[c].most_common(6)}  emoji self: {emoji[c+'|m'].most_common(6)}")
    q = quotes[c]
    L.append(f"o_first: {q['o_first']}")
    for y in sorted(q["by_year"]):
        L.append(f"  {y} quotes: " + " || ".join(t[0] for t in q["by_year"][y][:3]))
    L.append(f"o_last4: " + " || ".join(t[0] + f"({t[1]})" for t in q["o_last"]))
    L.append(f"m_last4: " + " || ".join(t[0] + f"({t[1]})" for t in q["m_last"]))
open("out/profiles/_deep10_evidence.txt", "w", encoding="utf-8").write("\n".join(L))
print("evidence lines:", len(L))