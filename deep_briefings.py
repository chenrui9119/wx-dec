# -*- coding: utf-8 -*-
"""前100人深入简报：时间轴分期(频繁期/尾期) + 分期主题 + 分期关系性质 + 走向叙事。"""
import csv, re, collections, datetime as dt, os

csv.field_size_limit(10 ** 9)
OUT = "out/profiles"
NOW = dt.datetime(2026, 12, 16)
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
def pick(cnt, k=6):
    out = []
    for g, n in cnt.most_common(300):
        if n < 3: break
        if any(g in p or p in g for p in out): continue
        out.append(g)
        if len(out) >= k: break
    return out
def rel_of(catcounter):
    if not catcounter: return "泛社交", ""
    top = catcounter.most_common(1)[0]
    return (top[0], "、".join(k for k in CATS[top[0]][:4])) if top[1] >= 3 else (top[0] + "?", "证据弱")

# ---- pass A: monthly series, top100, boundaries ----
mon = collections.defaultdict(collections.Counter)
tot = collections.Counter(); oth = collections.Counter()
for r in csv.DictReader(open("out/wx_messages.csv", newline="", encoding="utf-8")):
    ut = int(r["unix_time"])
    if ut < 946944000 or r["type_code"] == "10000": continue
    c = r["conversation"]; m = r["time_iso"][:7]
    mon[c][m] += 1; tot[c] += 1
    if r["is_self"] != "1": oth[c] += 1
cands = [c for c in tot if not c.startswith(("gh_", "brands", "notify")) and "@" not in c and oth[c] > 0]
top100 = sorted(cands, key=lambda c: -tot[c])[:100]
bnd = {}
for c in top100:
    ms = sorted(mon[c])
    peak = max(mon[c].values())
    thresh = max(3, peak * 0.3)
    hot = [m for m in ms if mon[c][m] >= thresh]
    onset, end = (hot[0], hot[-1]) if hot else (ms[0], ms[-1])
    bnd[c] = (onset, end, peak)

def phase_of(c, m):
    onset, end, _ = bnd[c]
    return "early" if m < onset else ("freq" if m <= end else "tail")

# ---- pass B: accumulate per-phase ----
ng = collections.defaultdict(lambda: collections.defaultdict(lambda: [collections.Counter(), collections.Counter()]))
catp = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
cntp = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
snip = {}
for r in csv.DictReader(open("out/wx_messages.csv", newline="", encoding="utf-8")):
    c = r["conversation"]
    if c not in bnd or r["type_code"] == "10000": continue
    ut = int(r["unix_time"])
    if ut < 946944000: continue
    m = r["time_iso"][:7]; ph = phase_of(c, m); side = 0 if r["is_self"] == "1" else 1
    cntp[c][ph][side] += 1
    cont = r["content"] or ""
    if r["type_code"] == "1":
        ng[c][ph][side].update(ngrams(cont))
        for cname, kws in CATS.items():
            for kw in kws:
                if kw in cont: catp[c][ph][cname] += 1; break
    if side == 1 and not snip.get(c, {}).get("o_first"): snip.setdefault(c, {})["o_first"] = (cont[:60], r["time_iso"][:10])
    if side == 1: snip.setdefault(c, {})["o_last"] = (cont[:60], r["time_iso"][:10])
    if side == 0: snip.setdefault(c, {})["m_last"] = (cont[:60], r["time_iso"][:10])

# names
import sqlcipher3 as sqlite3, hashlib
# 微信数据库目录自动探测（多账号时取最近使用的），可用环境变量 WX_DB 覆盖。
import glob as _glob
ROOT = os.environ.get("WX_DB") or max(_glob.glob(os.path.expanduser(
    "~/Library/Containers/com.tencent.xinWeChat/Data/Documents/xwechat_files/*/db_storage")),
    key=os.path.getmtime, default="")
if not ROOT or not os.path.isdir(ROOT):
    raise SystemExit("未找到微信数据库目录（xwechat_files/*/db_storage），"
                     "可用环境变量 WX_DB 直接指定 db_storage 路径")
MASTER = "c57d0baea46847a58051828cf4593d5df528da1d85b14d7caed9c0c39ef6787a"
pairs = {}
for line in open("probe.log"):
    m2 = re.search(r"salt=([0-9a-f]{32}) rounds=(\d+) outlen=(\d+) out=([0-9a-f]+)", line)
    if m2: pairs[(m2.group(1), int(m2.group(2)))] = (int(m2.group(3)), m2.group(4))
p = ROOT + "/contact/contact.db"; salt = open(p, "rb").read(16); hx = salt.hex(); cands = []
for rr in (256000, 2):
    if (hx, rr) in pairs: cands.append(pairs[(hx, rr)][1])
for rr in (256000, 2): cands.append(hashlib.pbkdf2_hmac('sha512', bytes.fromhex(MASTER), salt, rr, dklen=32).hex())
NAME = {}
for k in cands:
    try:
        cc = sqlite3.connect(p); cc.execute("PRAGMA key=\"x'%s'\"" % k)
        for u, rm, nk in cc.execute("SELECT username, remark, nick_name FROM contact"):
            nm = (rm or "").strip() or (nk or "").strip()
            if nm: NAME[u] = nm
        break
    except Exception: cc = None

L = ["# 前100人深入简报：聊什么 / 何时频繁 / 何时淡出\n",
     "分期口径：频繁期=月消息量≥峰值30%的区间；早于频繁期记为\"铺垫期\"，晚于记为\"尾期\"。\n"]
csvrows = []
for c in top100:
    onset, end, peak = bnd[c]
    nm = NAME.get(c, c)
    allm = sorted(mon[c])
    first, last = allm[0], allm[-1]
    last_ts = max(dt.datetime.strptime(m, "%Y-%m") for m in allm)
    dorm = (NOW - last_ts).days
    tails = [m for m in allm if m > end]
    tail_n = sum(mon[c][m] for m in tails)
    freq_n = sum(mon[c][m] for m in allm if onset <= m <= end)
    pre_n = sum(mon[c][m] for m in allm if m < onset)
    rel_all, ev = rel_of(catp[c]["freq"] or catp[c]["early"] or catp[c]["tail"])
    L.append(f"\n## {nm}　`{c}`")
    L.append(f"- 总 {tot[c]} 条 ｜ 铺垫期 {pre_n} → **频繁期 {onset}～{end}（{freq_n} 条，峰值月 {peak} 条）** → 尾期 {tail_n} 条（{len(tails)} 个月）｜ 最后活跃月 {last}（约 {dorm} 天前）")
    for ph, label in (("early", "铺垫期"), ("freq", "频繁期"), ("tail", "尾期")):
        n_self, n_oth = cntp[c][ph]
        if n_self + n_oth < 5: continue
        rl, _ = rel_of(catp[c][ph])
        ks = "|".join(pick(ng[c][ph][1], 5)) or "|".join(pick(ng[c][ph][0], 5))
        share = f"你占 {round(n_self/(n_self+n_oth)*100)}%" if n_self + n_oth else ""
        L.append(f"- **{label}**：{n_self+n_oth} 条（{share}）｜性质：{rl}｜主题词：{ks or '—'}")
    # narrative
    if tail_n >= 5:
        narr = f"{rel_all}关系：{first} 开始，{onset} 起频繁（话题围绕：{('|'.join(pick(ng[c]['freq'][1],3) or pick(ng[c]['freq'][0],3))) or '日常'}），{end} 后转入尾期（{tail_n} 条），最近 {last}。"
    else:
        narr = f"{rel_all}关系：{first}～{last} 集中在频繁期内结束（{tot[c]} 条），之后无尾期消息。"
    L.append(f"- 一句话：{narr}")
    s = snip.get(c, {})
    if s.get("o_first"): L.append(f"- TA 开口：「{s['o_first'][0]}」（{s['o_first'][1]}）")
    if s.get("o_last"): L.append(f"- TA 末言：「{s['o_last'][0]}」（{s['o_last'][1]}）")
    csvrows.append({"conv": c, "name": nm, "onset": onset, "freq_end": end, "peak_month_msg": peak,
                    "pre_msgs": pre_n, "freq_msgs": freq_n, "tail_msgs": tail_n, "last_month": last,
                    "dorm_days": dorm, "rel": rel_all})
csv.DictWriter(open(f"{OUT}/briefings_timeline.csv", "w", newline="", encoding="utf-8-sig"),
               fieldnames=["conv", "name", "onset", "freq_end", "peak_month_msg", "pre_msgs", "freq_msgs", "tail_msgs", "last_month", "dorm_days", "rel"]
               ).writerows(csvrows)
open(f"{OUT}/briefings.md", "w", encoding="utf-8").write("\n".join(L))
print("deep briefings:", len(top100), "md lines:", len(L))
