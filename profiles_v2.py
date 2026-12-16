# -*- coding: utf-8 -*-
"""v2 画像：真名解析 + 关系分类 + 称呼挖掘；推送型不进卡片。"""
import csv, re, collections, datetime as dt, os, sys, hashlib, glob
import sqlcipher3

CSVF = "out/wx_messages.csv"
OUT = "out/profiles"
# 微信数据库目录自动探测（多账号时取最近使用的），可用环境变量 WX_DB 覆盖。
ROOT = os.environ.get("WX_DB") or max(glob.glob(os.path.expanduser(
    "~/Library/Containers/com.tencent.xinWeChat/Data/Documents/xwechat_files/*/db_storage")),
    key=os.path.getmtime, default="")
if not ROOT or not os.path.isdir(ROOT):
    raise SystemExit("未找到微信数据库目录（xwechat_files/*/db_storage），"
                     "可用环境变量 WX_DB 直接指定 db_storage 路径")
MASTER = "c57d0baea46847a58051828cf4593d5df528da1d85b14d7caed9c0c39ef6787a"

# ---- names from contact db ----
def open_db(p):
    pairs = {}
    if os.path.exists("probe.log"):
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
            c = sqlcipher3.connect("file:%s?mode=ro" % p, uri=True)
            c.execute("PRAGMA key=\"x'%s'\"" % k); c.execute("SELECT 1 FROM sqlite_master LIMIT 1"); return c
        except Exception: c = None
    return None

NAME = {}
cc = open_db(ROOT + "/contact/contact.db")
if cc:
    for u, remark, nick in cc.execute("SELECT username, remark, nick_name FROM contact"):
        nm = (remark or "").strip() or (nick or "").strip()
        if nm: NAME[u] = nm
    for u, enc in cc.execute("SELECT username, encrypt_username FROM contact"):
        if enc and u in NAME: NAME.setdefault("__enc__" + enc, NAME[u])
    ENC = {k[7:]: v for k, v in NAME.items() if k.startswith("__enc__")}
else:
    ENC = {}

# ---- group-display-name layer: chatroom_member_fts + name2id ----
GRP = {}
cf = open_db(ROOT + "/contact/contact_fts.db")
if cc and cf:
    id2u = dict(cc.execute("SELECT rowid, username FROM name2id"))
    for mid, nm in cf.execute("SELECT member_id, a_group_remark FROM chatroom_member_fts_v3 WHERE a_group_remark != ''"):
        u = id2u.get(mid)
        if u: GRP.setdefault(u, nm)

# ---- category keywords ----
CATS = {
    "家庭亲属": ["妈妈", "爸爸", "老妈", "老爸", "儿子", "女儿", "老婆", "老公", "媳妇", "女婿", "婆婆", "公公", "亲家", "奶奶", "爷爷", "姥姥", "姥爷", "咱家", "家里"],
    "工作同事": ["工作", "项目", "汇报", "会议", "开会", "单位", "同事", "领导", "老板", "甲方", "乙方", "合同", "验收", "交付", "发票", "报销", "上班", "加班", "值班", "排班"],
    "客户生意": ["报价", "下单", "订单", "发货", "物流", "合作", "推广", "带货", "优惠", "活动价", "成交", "回款", "客户", "门店", "套餐", "生意", "店"],
    "医疗就诊": ["门诊", "复查", "手术", "病历", "体检", "挂号", "科室", "主任", "诊", "药", "医院"],
    "学校师生": ["同学", "学校", "班级", "作业", "课程", "上课", "毕业", "校友", "导师", "论文", "答辩", "招生", "学费", "老师", "教授"],
    "朋友社交": ["哈哈", "聚会", "约饭", "出来玩", "喝酒", "烧烤", "电影", "爬山", "健身", "打球", "周末", "一起玩"],
}
TERMS = ["老师", "老板", "领导", "主任", "经理", "医生", "教授", "律师", "师傅", "姐姐", "哥哥", "同学"]

csv.field_size_limit(10 ** 9)
per = collections.defaultdict(lambda: {"total": 0, "text": 0, "self": 0, "other": 0,
    "first": None, "last": None, "months": set(), "cats": collections.Counter(),
    "terms": collections.Counter(), "nt_self": None, "nt_other": None, "name_csv": "",
    "emoji": collections.Counter()})
rooms_of = collections.defaultdict(list)
RUN = re.compile(r"[一-鿿]{2,}")
STOP = set("的了是在有和就不也还很到说与或及等被把给向对但从您我他她它们个们左右又会能要过想起出来")
STOPW = {"好的", "收到", "嗯嗯", "哈哈", "谢谢", "麻烦", "请问", "应该", "现在", "今天", "明天", "昨天", "可以", "没有", "不是", "一下", "一个", "我们", "你们", "他们", "这个", "那个", "什么", "怎么", "时候", "已经", "因为", "所以", "但是", "然后", "还是", "如果"}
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
    for g, n in cnt.most_common(400):
        if n < 3: break
        if any(g in p or p in g for p in out): continue
        out.append(g)
        if len(out) >= k: break
    return out

tot_self = 0; type_self = collections.Counter(); hours = collections.Counter()
tot_all = 0
first_seen = last_seen = None
for r in csv.DictReader(open(CSVF, newline="", encoding="utf-8")):
    c = r["conversation"]; ut = int(r["unix_time"]); tc = r["type_code"]; cont = r["content"] or ""
    isself = r["is_self"] == "1"
    d = per[c]; d["total"] += 1; tot_all += 1
    if r["conversation_name"].strip(): d["name_csv"] = r["conversation_name"].strip()
    if "@chatroom" in c and not isself and r["sender"]:
        rooms_of[r["sender"]].append(r["conversation_name"].strip() or c)
    if first_seen is None or ut < first_seen: first_seen = ut
    if last_seen is None or ut > last_seen: last_seen = ut
    if tc == "10000": continue
    d["text"] += 1; d["months"].add(r["time_iso"][:7])
    if isself:
        d["self"] += 1; tot_self += 1; type_self[tc] += 1
        hours[dt.datetime.fromtimestamp(ut).hour] += 1
        if d["nt_self"] is None: d["nt_self"] = collections.Counter()
        d["nt_self"].update(ngrams(cont))
    else:
        d["other"] += 1
        if d["nt_other"] is None: d["nt_other"] = collections.Counter()
        d["nt_other"].update(ngrams(cont))
        d["emoji"].update([e for e in re.findall(r"[\U0001F300-\U0001FAFF]", cont)])
    if tc == "1":
        for cname, kws in CATS.items():
            for kw in kws:
                if kw in cont: d["cats"][cname] += 1; break
        if not isself:
            for t in TERMS:
                if t in cont: d["terms"][t] += 1
    if d["first"] is None or ut < d["first"]: d["first"] = ut
    if d["last"] is None or ut > d["last"]: d["last"] = ut

def display_name(u, d):
    if u in NAME: return NAME[u]
    if u in ENC: return ENC[u]
    if u in GRP: return GRP[u]
    nm = (d["name_csv"] or "").strip()
    if nm and nm != u: return nm
    return ""

def classify(catcnt, total):
    if not catcnt: return "未归类/泛社交", ""
    best, _, ev = None, 0, ""
    top = catcnt.most_common(2)
    cname = top[0][0]
    if top[0][1] >= 3: return cname, "、".join(k for k in CATS[cname][:6])
    if top[0][1] >= 1: return cname + "?", "证据弱"
    return "未归类/泛社交", ""

now = dt.datetime(2026, 12, 16).timestamp()
rows = []
for u, d in per.items():
    if d["total"] == 0 or d["last"] is None: continue
    kind = "公众号" if u.startswith("gh_") else ("群聊" if "@chatroom" in u else ("客服/企业" if ("@openim" in u or "@kefu" in u) else ("单聊" if u.startswith("wxid_") or "@" not in u else "单聊")))
    rel, ev = classify(d["cats"], d["total"])
    addr = d["terms"].most_common(1)[0][0] if d["terms"] else ""
    dorm = int((now - d["last"]) / 86400)
    push = (d["self"] == 0 and d["total"] >= 50 and kind == "单聊") or kind == "公众号"
    tier = ("密切" if d["total"] >= 200 and dorm <= 120 else "高频" if d["total"] >= 100 and dorm <= 180 else
            "偶尔" if d["total"] >= 20 and dorm > 365 else "沉眠" if d["total"] >= 20 else "稀疏" if d["total"] >= 2 else "单次")
    if d["total"] >= 20 and dorm <= 365: tier = tier if tier in ("密切", "高频") else "偶尔"
    rows.append({"conversation": u, "name": display_name(u, d), "kind": kind, "rel": rel, "ev": ev, "addr": addr,
        "total": d["total"], "self": d["self"], "other": d["other"],
        "self_share": round(d["self"] / d["total"], 2),
        "first": dt.datetime.fromtimestamp(d["first"]).strftime("%Y-%m-%d %H:%M"),
        "last": dt.datetime.fromtimestamp(d["last"]).strftime("%Y-%m-%d %H:%M"),
        "months": len(d["months"]), "tier": tier, "dorm": dorm, "push": push,
        "nt_self": "|".join(pick(d["nt_self"] or collections.Counter())),
        "nt_other": "|".join(pick(d["nt_other"] or collections.Counter())),
        "emoji": "|".join(e for e, _ in d["emoji"].most_common(5)),
        "shared_groups": "|".join(list(dict.fromkeys(rooms_of.get(u, [])))[:3]),
        "current_contact": bool(u in NAME or u in ENC)})
rows.sort(key=lambda x: -x["total"])

with open(f"{OUT}/users.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

humans = [r for r in rows if r["kind"] == "单聊" and not r["push"] and r["total"] >= 2]
groups = [r for r in rows if r["kind"] == "群聊"]
pubs = [r for r in rows if r["kind"] == "公众号"]
pushes = [r for r in rows if r["push"]]

L = []; A = L.append
A("# 微信关系画像报告 v2\n")
A(f"生成：2026-12-16 ・ {tot_all:,} 条消息 ・ {len(rows):,} 会话 ・ 你发出 {tot_self:,} 条（{round(tot_self/tot_all*100,1)}%）\n")
A("> v2 变化：真名解析（备注>昵称>加密映射）、关系/群类型判定、称呼挖掘；纯推送型（你从未回复）移入附录不计卡片。\n")
A("## 一、关系结构总览\n")
relc = collections.Counter(r["rel"] for r in humans)
A("- 单聊关系判定：" + "、".join(f"{k}×{v}" for k, v in relc.most_common()))
grp = collections.Counter(r["rel"] for r in groups)
A("- 群类型判定：" + "、".join(f"{k}×{v}" for k, v in grp.most_common()))
named = sum(1 for r in humans if r["name"])
A(f"- 单聊对象中 **{named}/{len(humans)}** 已解析出真实姓名或备注（含 wxid→昵称映射）。\n")
A("## 二、人物卡片（按消息量，前 60）\n")
for r in humans[:60]:
    nm = r["name"] or f"（未命名联系人 `{r['conversation']}`）"
    A(f"### {nm}")
    A(f"- 关系判定：**{r['rel']}**（证据词：{r['ev'] or '—'}）" + (f"；TA 常称呼你：**{r['addr']}**" if r["addr"] else ""))
    A(f"- 互动：共 {r['total']:,} 条（你 {r['self']:,} / TA {r['other']:,}）；档位 {r['tier']}；{r['first']} ～ {r['last']}（{r['months']} 个月）")
    A(f"- TA 高频词：{r['nt_other'] or '—'}" + (f"；你的高频词：{r['nt_self']}" if r["nt_self"] else ""))
    A("")
rest = humans[60:]
A(f"## 三、其余单聊（{len(rest)}）\n")
A("| 姓名/ID | 关系 | 消息 | 最后 | 档位 |")
A("|---|---|---|---|---|")
for r in rest:
    A(f"| {r['name'] or r['conversation']} | {r['rel']} | {r['total']} | {r['last'][:10]} | {r['tier']} |")
A(f"\n## 四、群（前 40）\n")
for r in groups[:40]:
    A(f"- **{r['name'] or r['conversation']}**：{r['rel']}（{r['total']:,} 条，你 {r['self']:,}；最后 {r['last'][:10]}）")
A(f"\n## 五、公众号（{len(pubs)}，前 20）\n")
for r in pubs[:20]:
    A(f"- {r['name'] or r['conversation']}：{r['total']:,} 条，最后 {r['last'][:10]}")
A(f"\n## 附录：纯推送/订阅会话（{len(pushes)}，你从未回复，不计画像）\n")
A("、".join((r["name"] or r["conversation"]) for r in pushes[:40]))
A(f"\n## 七、非现联系人（本地无名字存档）线索表\n")
A("这些 ID 在通讯录表里连行都没有（被删/删人/仅群识），名字只存在于微信服务器；下列线索可辅助认人：\n")
un = [r for r in rows if r["kind"] == "单聊" and not r["name"] and not r["push"]]
A("| ID | 消息 | 最后 | 关系判定 | TA 称呼你 | 同群 |")
A("|---|---|---|---|---|---|")
for r in un[:60]:
    A(f"| {r['conversation']} | {r['total']} | {r['last'][:10]} | {r['rel']} | {r['addr'] or '—'} | {r['shared_groups'].replace('|', '、') or '—'} |")
A(f"\n（共 {len(un)} 人；完整线索见 users.csv 的 shared_groups / current_contact 列。）")
open(f"{OUT}/users.md", "w", encoding="utf-8").write("\n".join(L))
print("v2 done. humans:", len(humans), "groups:", len(groups), "pubs:", len(pubs), "push:", len(pushes))
