# -*- coding: utf-8 -*-
"""每人一份聊天简报：节奏/主动方/回复时延/内容主题/走向/首尾原话。输出 briefings.md + briefings.csv"""
import csv, re, collections, datetime as dt, os, hashlib, glob
import sqlcipher3

csv.field_size_limit(10 ** 9)
OUT = "out/profiles"
# 微信数据库目录自动探测（多账号时取最近使用的），可用环境变量 WX_DB 覆盖。
ROOT = os.environ.get("WX_DB") or max(glob.glob(os.path.expanduser(
    "~/Library/Containers/com.tencent.xinWeChat/Data/Documents/xwechat_files/*/db_storage")),
    key=os.path.getmtime, default="")
if not ROOT or not os.path.isdir(ROOT):
    raise SystemExit("未找到微信数据库目录（xwechat_files/*/db_storage），"
                     "可用环境变量 WX_DB 直接指定 db_storage 路径")
MASTER = "c57d0baea46847a58051828cf4593d5df528da1d85b14d7caed9c0c39ef6787a"

def open_db(p):
    pairs = {}
    for line in open("probe.log"):
        m = re.search(r"salt=([0-9a-f]{32}) rounds=(\d+) outlen=(\d+) out=([0-9a-f]+)", line)
        if m: pairs[(m.group(1), int(m.group(2)))] = (int(m.group(3)), m.group(4))
    salt = open(p, "rb").read(16); hx = salt.hex(); cands = []
    for r in (256000, 2):
        if (hx, r) in pairs: cands.append(pairs[(hx, r)][1])
    for r in (256000, 2):
        cands.append(hashlib.pbkdf2_hmac('sha512', bytes.fromhex(MASTER), salt, r, dklen=32).hex())
    for k in cands:
        try:
            c = sqlcipher3.connect(p); c.execute("PRAGMA key=\"x'%s'\"" % k)
            c.execute("SELECT 1 FROM sqlite_master LIMIT 1"); return c
        except Exception: c = None
    return None

NAME = {}; GRP = {}
cc = open_db(ROOT + "/contact/contact.db")
if cc:
    for u, rm, nk in cc.execute("SELECT username, remark, nick_name FROM contact"):
        nm = (rm or "").strip() or (nk or "").strip()
        if nm: NAME[u] = nm
    id2u = dict(cc.execute("SELECT rowid, username FROM name2id"))
cf = open_db(ROOT + "/contact/contact_fts.db")
if cc and cf:
    for mid, nm in cf.execute("SELECT member_id, a_group_remark FROM chatroom_member_fts_v3 WHERE a_group_remark != ''"):
        u = id2u.get(mid)
        if u and u not in NAME: GRP[u] = nm
def disp(u, csvname):
    if u in NAME: return NAME[u]
    if u in GRP: return GRP[u]
    n = (csvname or "").strip()
    return n if n and n != u else ""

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
def pick(cnt, k=5):
    out = []
    for g, n in cnt.most_common(300):
        if n < 3: break
        if any(g in p or p in g for p in out): continue
        out.append(g)
        if len(out) >= k: break
    return out

# pass 1: collect ordered events per conversation
ev = collections.defaultdict(list)          # conv -> [(ut, isself, typecode)]
snip = collections.defaultdict(dict)       # conv -> {"o_first":..,"o_last":..,"m_last":..,"o_len":..}
nt = collections.defaultdict(lambda: [collections.Counter(), collections.Counter()])
cats = collections.defaultdict(collections.Counter)
terms = collections.defaultdict(collections.Counter)
emoji = collections.defaultdict(collections.Counter)
names = {}
media = collections.defaultdict(lambda: [collections.Counter(), collections.Counter()])  # side -> type counts
qcnt = collections.defaultdict(lambda: [0, 0])   # question msgs per side
lens = collections.defaultdict(lambda: [0, 0])   # text len sums
for r in csv.DictReader(open("out/wx_messages.csv", newline="", encoding="utf-8")):
    c = r["conversation"]; ut = int(r["unix_time"]); tc = r["type_code"]; cont = r["content"] or ""
    if ut < 946944000: continue
    self_ = r["is_self"] == "1"; side = 0 if self_ else 1
    names.setdefault(c, "")
    if r["conversation_name"].strip() and not names[c]: names[c] = r["conversation_name"].strip()
    if tc == "10000": continue
    ev[c].append((ut, side, tc))
    media[side if False else c][side][tc] += 1
    if tc == "1":
        lens[c][side] += len(cont)
        n = lens[c][side]
        if cont.rstrip().endswith(("？", "?", "吗", "呢", "么")): qcnt[c][side] += 1
        if self_:
            nt[c][0].update(ngrams(cont))
            if not snip[c].get("m_first"): snip[c]["m_first"] = (cont[:60], r["time_iso"][:10])
            snip[c]["m_last"] = (cont[:60], r["time_iso"][:10])
        else:
            nt[c][1].update(ngrams(cont))
            if not snip[c].get("o_first"): snip[c]["o_first"] = (cont[:60], r["time_iso"][:10])
            snip[c]["o_last"] = (cont[:60], r["time_iso"][:10])
            for t in ("老师", "老板", "领导", "主任", "经理", "医生", "教授", "同学", "师傅"):
                if t in cont: terms[c][t] += 1
        for cname, kws in CATS.items():
            for kw in kws:
                if kw in cont: cats[c][cname] += 1; break
    else:
        emoji[c if not self_ else c].update([e for e in re.findall(r"[\U0001F300-\U0001FAFF]", cont) if side == 1])

def rel_of(c):
    if not cats[c]: return "未归类/泛社交", ""
    top = cats[c].most_common(1)[0]
    if top[1] >= 3: return top[0], "、".join(k for k in CATS[top[0]][:5])
    return top[0] + "?", "证据弱"

def trend(years):
    if not years: return ""
    tot = sum(years.values()); top = max(years.items(), key=lambda kv: kv[1])
    span = max(years) - min(years) + 1
    if top[1] >= tot * 0.6 and span <= 2: return f"爆发型（{tot} 条里 {top[1]} 条集中在 {top[0]} 年前后）"
    recent = sum(v for y, v in years.items() if y >= 2025)
    if recent <= tot * 0.05 and tot >= 100: return f"退潮型（巅峰约 {top[0]} 年，近两年近乎沉默）"
    if recent >= tot * 0.3: return f"持续型（至今活跃，峰值 {top[0]} 年）"
    return f"长篇型（{min(years)}–{max(years)} 年断续联系，峰值 {top[0]} 年）"

rows = []
for c, events in ev.items():
    if not events: continue
    kind = "公众号" if c.startswith("gh_") else ("群聊" if "@chatroom" in c else "单聊")
    if kind != "单聊": continue
    events.sort()
    tot = len(events)
    push = sum(1 for e in events if e[1] == 1) == 0 and tot >= 50
    if push: continue
    # sessions (gap > 12h)
    sess = 1; init_self = 0; init_other = 0
    prev = events[0]
    gaps = []
    for e in events[1:]:
        if e[0] - prev[0] > 43200:
            sess += 1
            if e[1] == 0: init_self += 1
            else: init_other += 1
        prev = e
    if events[0][1] == 0: init_self += 1
    else: init_other += 1
    # reply latency: other -> self within 24h
    lat = []
    for a, b in zip(events, events[1:]):
        if a[1] == 1 and b[1] == 0 and 0 < b[0] - a[0] < 86400: lat.append(b[0] - a[0])
    lat.sort()
    med = lat[len(lat) // 2] if lat else None
    years = collections.Counter(dt.datetime.fromtimestamp(e[0]).year for e in events)
    months = collections.Counter(dt.datetime.fromtimestamp(e[0]).strftime("%Y-%m") for e in events)
    first = dt.datetime.fromtimestamp(events[0][0]); last = dt.datetime.fromtimestamp(events[-1][0])
    gaps_days = []
    mx = 0
    for a, b in zip(events, events[1:]):
        g = (b[0] - a[0]) / 86400
        if g > mx: mx = g
    rel, evd = rel_of(c)
    nm = disp(c, names.get(c, ""))
    s = snip.get(c, {})
    rows.append({"c": c, "name": nm, "tot": tot,
        "self": sum(1 for e in events if e[1] == 0), "other": tot - sum(1 for e in events if e[1] == 0),
        "sess": sess, "init_self": init_self, "init_other": init_other,
        "med_lat": med, "first": first.strftime("%Y-%m"), "last": last.strftime("%Y-%m-%d"),
        "years": dict(years), "trend": trend(years), "maxgap": int(mx), "months": len(months),
        "rel": rel, "evd": evd, "addr": terms[c].most_common(1)[0][0] if terms[c] else "",
        "nt_o": "|".join(pick(nt[c][1])), "nt_s": "|".join(pick(nt[c][0])),
        "emoji": "|".join(e for e, _ in emoji[c].most_common(4)),
        "qlen_o": round(qcnt[c][1] / max(1, tot - sum(1 for e in events if e[1] == 0)), 2),
        "len_o": round(lens[c][1] / max(1, tot), 1), "len_s": round(lens[c][0] / max(1, tot), 1),
        "o_first": s.get("o_first", ("", "")), "o_last": s.get("o_last", ("", "")), "m_last": s.get("m_last", ("", "")),
        })
rows.sort(key=lambda r: -r["tot"])
rows = rows[:100]          # 只要聊天量前 100

with open(f"{OUT}/briefings.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=[k for k in rows[0].keys()]); w.writeheader()
    for r in rows:
        rr = dict(r); rr["years"] = ";".join(f"{y}:{n}" for y, n in sorted(r["years"].items())); w.writerow(rr)

L = ["# 每人聊天简报（%d 人，按消息量排序）\n" % len(rows),
     "口径：会话段＝间隔>12小时；主动＝段首发送方；回复中位＝对方先说→你回的最快中位耗时。\n"]
for r in rows[:150]:
    L.append(f"\n## {r['name'] or r['c']}　`{r['c']}`")
    L.append(f"- 关系：**{r['rel']}**（{r['evd'] or '—'}）" + (f"；TA 常称你：{r['addr']}" if r["addr"] else ""))
    L.append(f"- 节奏：{r['first']} 起至 {r['last']}，{r['months']} 个月活跃；{r['trend']}；最长沉默 {r['maxgap']} 天")
    ini = f"你发起 {r['init_self']}/{r['sess']} 段" if r["init_self"] >= r["init_other"] else f"TA 发起 {r['init_other']}/{r['sess']} 段"
    lat = "-"
    if r["med_lat"] is not None:
        h = r["med_lat"] / 3600
        lat = f"回复中位 {h:.1f} 小时" if h >= 1 else f"回复中位 {r['med_lat']//60} 分钟"
    L.append(f"- 互动：共 {r['tot']} 条（你 {r['self']} / TA {r['other']}）；{ini}；{lat}")
    L.append(f"- 文风：你均 {r['len_s']} 字/条，TA 均 {r['len_o']} 字/条，TA 提问率 {r['qlen_o']*100:.0f}%" + (f"；TA 表情 {r['emoji']}" if r["emoji"] else ""))
    L.append(f"- 主题：TA 高频 {r['nt_o'] or '—'}；你高频 {r['nt_s'] or '—'}")
    if r["o_first"]: L.append(f"- TA 开口：「{r['o_first'][0]}」（{r['o_first'][1]}）")
    if r["o_last"]: L.append(f"- TA 末言：「{r['o_last'][0]}」（{r['o_last'][1]}）")
    if r["m_last"]: L.append(f"- 你末言：「{r['m_last'][0]}」（{r['m_last'][1]}）")
open(f"{OUT}/briefings.md", "w", encoding="utf-8").write("\n".join(L))
print("briefings:", len(rows), "| md lines:", len(L))
