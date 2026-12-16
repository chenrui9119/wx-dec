# -*- coding: utf-8 -*-
"""为所有聊天对象生成画像：users.csv（全量指标）+ users.md（自己的画像 + 每人卡片/表格）。"""
import csv, re, collections, datetime as dt, os, json

csv.field_size_limit(10**9)
OUT = "out/profiles"
os.makedirs(OUT, exist_ok=True)

STOP = set("的了是在有和就不也还很到说与或及等被把给向对但从您我他她它们个们左右又会能要过想起出来 going 好的嗯吧啊吗呢呀哦哈" )
STOP_WORDS = {"好的","收到","嗯嗯","哈哈","谢谢","麻烦","请问","应该","现在","今天","明天","昨天","可以","没有","不是","一下","一个","我们","你们","他们","这个","那个","什么","怎么","时候","已经","因为","所以","但是","然后","还是","如果","这么","那么","一个","字节","消息"}
CJK = re.compile(r"[一-鿿]")
RUN = re.compile(r"[一-鿿]{2,}")
EMO = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]")
URL = re.compile(r"https?://\S+|www\.\S+")
AT = re.compile(r"@[\w\-一-鿿]{1,20}")

def ngrams(text):
    text = URL.sub(" ", text); text = AT.sub(" ", text)
    cnt = collections.Counter()
    for run in RUN.findall(text):
        for i in range(len(run)):
            for j in (i+2, i+3):
                if j <= len(run):
                    g = run[i:j]
                    if g not in STOP_WORDS and not (set(g) <= STOP):
                        cnt[g] += 1
    return cnt

def pick_top(cnt, k=6):
    picked = []
    for g, c in cnt.most_common(400):
        if c < 3: break
        if any(g in p or p in g for p in picked): continue
        picked.append(g)
        if len(picked) >= k: break
    return picked

FIELDS = ["conversation","kind","name","msg_total","text_total","self_total","other_total",
          "self_share","first_ts","last_ts","days_active","months_active","top_month",
          "tier","dormant_days","top_ngrams_self","top_ngrams_other","top_emoji_other",
          "last_msg_kind","note"]

rows = []
self_msgs = []
per_conv = collections.defaultdict(lambda: {
    "name": "", "total": 0, "text": 0, "self": 0, "other": 0,
    "first": None, "last": None, "months": set(), "monthcnt": collections.Counter(),
    "nt_self": ngrams(""), "nt_other": ngrams(""), "emoji_other": collections.Counter(),
    "last_kind": "",
})
hour_self = collections.Counter()
type_self = collections.Counter()
type_all = collections.Counter()
first_seen = None; last_seen = None
self_len_tot = 0; self_len_n = 0
night_self = 0; tot_self = 0

for r in csv.DictReader(open("out/wx_messages.csv", newline="", encoding="utf-8")):
    c = r["conversation"]; ts = r["time_iso"]; ut = int(r["unix_time"]); isself = r["is_self"] == "1"
    tc = r["type_code"]; tn = r["type_name"]; content = r["content"] or ""
    if ut < 946944000: continue
    d = per_conv[c]
    if not d["name"] and r["conversation_name"]: d["name"] = r["conversation_name"]
    d["total"] += 1
    type_all[tn] += 1
    mon = ts[:7]
    d["months"].add(mon); d["monthcnt"][mon] += 1
    if first_seen is None or ut < first_seen: first_seen = ut
    if last_seen is None or ut > last_seen: last_seen = ut
    if tc == "10000":
        continue
    d["text"] += 1
    if isself:
        d["self"] += 1; type_self[tn] += 1
        hour_self[dt.datetime.fromtimestamp(ut).hour] += 1
        tot_self += 1
        h = dt.datetime.fromtimestamp(ut).hour
        if h >= 23 or h < 5: night_self += 1
        if tc == "1":
            self_len_tot += len(content); self_len_n += 1
        self_msgs.append((c, ut))
    else:
        d["other"] += 1
    if tc == "1":
        if isself: d["nt_self"].update(ngrams(content))
        else:
            d["nt_other"].update(ngrams(content))
            d["emoji_other"].update(e for e in (EMO.findall(content) or []) if e.strip() and e not in ("️",))
    d["last_kind"] = tn
    if d["first"] is None or ut < d["first"]: d["first"] = ut
    if d["last"] is None or ut > d["last"]: d["last"] = ut

# fix first/last properly (second pass cheap? do now)
for c, d in per_conv.items():
    pass

now = dt.datetime(2026, 12, 16).timestamp()
def kind_of(c):
    if c.startswith("gh_"): return "公众号"
    if "@chatroom" in c: return "群聊"
    if c.startswith("wxid_"): return "好友/单聊"
    if "@openim" in c or "@kefu" in c: return "客服/企业"
    if c.startswith("brandservice") or c.startswith("brandpriv") or c == "notifymessage": return "系统"
    return "单聊"

def tier(total, last, months):
    dorm = (now - last) / 86400 if last else 9999
    if total >= 200 and dorm <= 120: t = "密切"
    elif total >= 100 and dorm <= 180: t = "高频"
    elif total >= 20: t = " occasional" if False else ("偶尔" if dorm <= 365 else "沉眠")
    elif total >= 2: t = "稀疏"
    else: t = "单次"
    return t.strip()

out_rows = []
for c, d in per_conv.items():
    if d["total"] == 0: continue
    dorm = int((now - d["last"]) / 86400) if d["last"] else 99999
    tot = d["total"]
    share = round(d["self"] / d["total"], 3) if d["total"] else 0
    o = {
        "conversation": c, "kind": kind_of(c), "name": d["name"] or c,
        "msg_total": tot, "text_total": d["text"], "self_total": d["self"], "other_total": d["other"],
        "self_share": share,
        "first_ts": dt.datetime.fromtimestamp(d["first"]).strftime("%Y-%m-%d %H:%M") if d["first"] else "",
        "last_ts": dt.datetime.fromtimestamp(d["last"]).strftime("%Y-%m-%d %H:%M") if d["last"] else "",
        "days_active": len(d["months"]), "months_active": len(d["months"]),
        "top_month": d["monthcnt"].most_common(1)[0][0] if d["monthcnt"] else "",
        "tier": tier(tot, d["last"], d["months"]), "dormant_days": dorm,
        "top_ngrams_self": "|".join(pick_top(d["nt_self"], 6)),
        "top_ngrams_other": "|".join(pick_top(d["nt_other"], 8)),
        "top_emoji_other": "|".join(e for e, _ in d["emoji_other"].most_common(5)),
        "last_msg_kind": d["last_kind"],
        "note": "",
    }
    out_rows.append(o)

out_rows.sort(key=lambda x: -x["msg_total"])
with open(f"{OUT}/users.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader(); w.writerows(out_rows)

# ---------------- markdown ----------------
L = []
A = L.append
A("# 微信关系画像报告\n")
A(f"生成时间：2026-12-16 ・ 数据源：wx_messages.csv（{sum(r['msg_total'] for r in out_rows):,} 条消息，{len(out_rows):,} 个会话）\n")
humans = [r for r in out_rows if r["kind"] in ("好友/单聊", "单聊") and r["msg_total"] >= 2]
groups = [r for r in out_rows if r["kind"] == "群聊"]
pubs = [r for r in out_rows if r["kind"] == "公众号"]
others = [r for r in out_rows if r["kind"] in ("客服/企业", "系统")]

A("\n## 一、你自己的沟通画像\n")
_tot = sum(r['msg_total'] for r in out_rows)
A(f"- 总消息 **{_tot:,}** 条；其中你发出 **{tot_self:,}** 条（占 {round(tot_self/max(1,_tot)*100,1)}%）")
A(f"- 时间跨度：{dt.datetime.fromtimestamp(first_seen):%Y-%m-%d} ～ {dt.datetime.fromtimestamp(last_seen):%Y-%m-%d}")
A(f"- 你发出消息的高峰小时：" + "、".join(f"{h}时×{n}" for h, n in hour_self.most_common(5)))
night_pct = round(night_self / max(1, tot_self) * 100, 1)
A(f"- 深夜（23–5 点）发言占你全部发言的 **{night_pct}%**")
avg_len = round(self_len_tot / max(1, self_len_n), 1)
A(f"- 你发的文本平均长度 **{avg_len} 字**")
A(f"- 你发出的消息类型 TOP：" + "、".join(f"{k}×{v:,}" for k, v in type_self.most_common(6)))
top_talk = [r for r in humans + groups][:10]
A(f"- 你发消息最多的对象：" + "、".join(f"{r['name']}（{r['msg_total']:,}）" for r in sorted(humans+groups, key=lambda x: -x['msg_total'])[:6]))
A(f"- 关系档位分布（单聊人）：" + "、".join(f"{k}×{sum(1 for r in humans if r['tier']==k)}" for k in ["密切","高频","偶尔","稀疏","单次"] if any(r['tier']==k for r in humans)))

A("\n## 二、人物卡片（按消息量排序，前 60 位）\n")
for r in humans[:60]:
    A(f"### {r['name']}  `{r['conversation']}`")
    A(f"- 关系档位：**{r['tier']}**（最后一次联系 {r['last_ts']}，距今 {r['dormant_days']} 天）")
    A(f"- 消息量：共 {r['msg_total']:,} 条（你 {r['self_total']:,} / 对方 {r['other_total']:,}，你占 {round(r['self_share']*100)}%）" + ("  ⚠ 订阅推送型：你从未回复" if r["self_total"]==0 else ""))
    A(f"- 活跃：{r['first_ts']} ～ {r['last_ts']}，覆盖 {r['months_active']} 个月")
    if r["top_ngrams_other"]:
        A(f"- 对方高频词：{r['top_ngrams_other']}")
    if r["top_ngrams_self"]:
        A(f"- 你对 TA 的高频词：{r['top_ngrams_self']}")
    if r["top_emoji_other"]:
        A(f"- 对方常用表情：{r['top_emoji_other']}")
    A("")

rest = humans[60:]
A(f"\n## 三、其余单聊（{len(rest)} 位）速览\n")
A("| 名称 | 消息 | 你/对方 | 最后联系 | 档位 |")
A("|---|---|---|---|---|")
for r in rest:
    A(f"| {r['name']} | {r['msg_total']} | {r['self_total']}/{r['other_total']} | {r['last_ts'][:10]} | {r['tier']} |")

A(f"\n## 四、群聊（{len(groups)} 个，前 40 按消息量）\n")
for r in groups[:40]:
    A(f"- **{r['name']}**（{r['msg_total']:,} 条，你发 {r['self_total']:,}；最后 {r['last_ts'][:10]}；档位 {r['tier']}）高频词：{r['top_ngrams_other'] or r['top_ngrams_self'] or '—'}")
A(f"\n其余群聊 {len(groups)-40} 个见 users.csv。")

A(f"\n## 五、公众号 / 服务号（{len(pubs)} 个）\n")
top_p = sorted(pubs, key=lambda x: -x["msg_total"])[:15]
A("| 名称 | 消息 | 最后 |")
A("|---|---|---|")
for r in top_p:
    A(f"| {r['name']} | {r['msg_total']:,} | {r['last_ts'][:10]} |")

A(f"\n## 六、客服 / 系统类（{len(others)} 个）\n")
for r in sorted(others, key=lambda x: -x["msg_total"])[:10]:
    A(f"- {r['name']}：{r['msg_total']:,} 条，最后 {r['last_ts'][:10]}")

with open(f"{OUT}/users.md", "w", encoding="utf-8") as f:
    f.write("\n".join(L))
print("users.csv rows:", len(out_rows), "| users.md lines:", len(L))
print("humans:", len(humans), "groups:", len(groups), "pubs:", len(pubs))