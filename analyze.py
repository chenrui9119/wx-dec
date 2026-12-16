#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""微信 4.x 聊天记录全量分析管线。
输入: ~/Library/Containers/com.tencent.xinWeChat/.../db_storage/{message,bizmessage,contact,session}
密钥: 由 wxprobe 捕获的 PBKDF2 派生 key（probe.log → salt→key 映射）。
输出: out/wx_messages.csv, out/wx_stats.json, out/wx_report.md 及若干 CSV。
"""
import sqlcipher3, re, os, sys, json, csv, hashlib, time, glob
from collections import Counter, defaultdict
import zstandard as zs

# 微信数据库目录：自动探测（多账号时取最近使用的），可用环境变量 WX_DB 覆盖，
# 不在库里硬编码个人微信号。
_db_cands = glob.glob(os.path.expanduser(
    "~/Library/Containers/com.tencent.xinWeChat/Data/Documents/xwechat_files/*/db_storage"))
BASE = os.environ.get("WX_DB") or (max(_db_cands, key=os.path.getmtime) if _db_cands else "")
if not BASE or not os.path.isdir(BASE):
    sys.exit("未找到微信数据库目录（xwechat_files/*/db_storage），"
             "可用环境变量 WX_DB 直接指定 db_storage 路径")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
os.makedirs(OUT, exist_ok=True)
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "analyze.log")
logf = open(LOG, "w")

def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True); logf.write(s + "\n"); logf.flush()

# ---------- keys ----------
pairs = {}
for line in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe.log")):
    m = re.search(r"salt=([0-9a-f]{32}) rounds=(\d+) outlen=(\d+) out=([0-9a-f]+)", line)
    if m:
        pairs[(m.group(1), int(m.group(2)))] = m.group(4)

MASTER = "c57d0baea46847a58051828cf4593d5df528da1d85b14d7caed9c0c39ef6787a"

def keyfor(p):
    salt = open(p, "rb").read(16)
    k = pairs.get((salt.hex(), 256000))
    if k is not None:
        return k
    # 新库文件兜底：同一主密钥 + 文件头盐 直接派生（与探针捕获值 118/118 一致）
    return hashlib.pbkdf2_hmac("sha512", bytes.fromhex(MASTER), salt, 256000, dklen=32).hex()

def _candidate_keys(p):
    salt = open(p, "rb").read(16)
    out = []
    k = keyfor(p)
    out.append(k)
    for r in (256000, 2):
        kk = hashlib.pbkdf2_hmac("sha512", bytes.fromhex(MASTER), salt, r, dklen=32).hex()
        if kk not in out:
            out.append(kk)
    return out

def open_db(p):
    c = sqlcipher3.connect(p)
    last = None
    for key in _candidate_keys(p):
        try:
            c.execute("PRAGMA key=\"x'%s'\"" % key)
            c.execute("SELECT count(*) FROM sqlite_master")
            return c
        except Exception as e:
            last = e
    raise RuntimeError("no working key for %s: %s" % (p, last))

Z = zs.ZstdDecompressor()
def decompress(b):
    if b is None:
        return None
    if isinstance(b, memoryview):
        b = b.tobytes()
    if not isinstance(b, bytes):
        return str(b)
    if b[:4] == b"\x28\xb5\x2f\xfd":
        try:
            b = Z.decompress(b)
        except Exception:
            return None
    return b.decode("utf-8", "replace")

TYPE_NAMES = {1: "文本", 3: "图片", 34: "语音", 42: "视频", 43: "视频通话",
              47: "表情", 48: "位置", 49: "卡片/链接/文件", 10000: "系统消息",
              50: "语音通话", 16: "@提醒", 2000: "转账", 16800: "引用回复",
              19: "合并转发"}
INNER49 = {5: "链接", 6: "文件", 8: "文件", 19: "合并转发", 33: "音乐", 36: "小程序",
           51: "卡片(新版)", 5744: "多链接", 2000: "转账", 5748: "腾讯文档",
           63: "视频号", 6: "文件"}

RE_PREFIX = re.compile(r"^([A-Za-z0-9_\-\.]{1,64}):\r?\n")
RE_TITLE = re.compile(r"<title>(.*?)</title>", re.S)
RE_DES = re.compile(r"<des>(.*?)</des>", re.S)

def clean_content(ltype, text):
    """返回 (展示文本, 子类型中文名)"""
    base = ltype & 0xFFFFFFFF
    if text is None:
        return "", TYPE_NAMES.get(base, "类型%d" % base)
    t = text.strip()
    if base == 1:
        return t, "文本"
    if base == 49:
        inner = re.search(r"<type>(\d+)</type>", t)
        it = int(inner.group(1)) if inner else 0
        title = RE_TITLE.search(t)
        title = (title.group(1).strip() if title else "")
        des = RE_DES.search(t)
        des = (des.group(1).strip() if des else "")
        label = INNER49.get(it, "卡片%d" % it)
        return (title + (" — " + des if des else ""))[:300], label
    if base == 3:
        return "[图片]", "图片"
    if base == 34 or base == 50:
        return "[语音]", "语音"
    if base == 42 or base == 43:
        return "[视频]", "视频"
    if base == 47:
        return "[表情]", "表情"
    if base == 48:
        return "[位置]", "位置"
    if base == 10000:
        return t[:200], "系统消息"
    lab = TYPE_NAMES.get(base, "类型%d" % base)
    return (t[:120] if t else ""), lab

# ---------- contacts ----------
contact_name = {}
try:
    cc = open_db(f"{BASE}/contact/contact.db")
    for uname, nick, remark in cc.execute(
            "SELECT username, IFNULL(nick_name,''), IFNULL(remark,'') FROM contact"):
        nm = remark.strip() or nick.strip()
        contact_name[uname] = nm or uname
    log("contacts:", len(contact_name))
except Exception as e:
    log("contact db error:", e)

def conv_name(uname):
    if not uname:
        return "(未知)"
    if uname in contact_name:
        return contact_name[uname]
    return uname

# ---------- sessions (recent + summary) ----------
session_last = {}
try:
    sc = open_db(f"{BASE}/session/session.db")
    for uname, ts in sc.execute("SELECT username, IFNULL(last_timestamp,0) FROM SessionTable"):
        session_last[uname] = ts
except Exception as e:
    log("session db error:", e)

# ---------- per-message-db processing ----------
# 本人 wxid 从账号目录名推导（目录名首个下划线前的部分），
# 可用环境变量 WX_SELF_WXID 覆盖。
_acct_dir = os.path.basename(os.path.dirname(BASE))
SELF_WXIDS = {os.environ.get("WX_SELF_WXID") or _acct_dir.split("_")[0]}
for u, n in contact_name.items():
    if "richar" in n.lower() or "🉐" in n:
        SELF_WXIDS.add(u)
log("self wxids:", SELF_WXIDS)

msg_files = sorted(glob.glob(f"{BASE}/message/message_*.db")) + \
            sorted(glob.glob(f"{BASE}/message/biz_message*.db"))
log("msg files:", len(msg_files))

csv_path = os.path.join(OUT, "wx_messages.csv")
cw = open(csv_path, "w", newline="", encoding="utf-8")
csvw = csv.writer(cw)
csvw.writerow(["time_iso", "unix_time", "conversation", "conversation_name",
               "sender", "is_self", "type_code", "type_name", "content"])

total = 0
by_type = Counter()
by_conv = Counter()
by_conv_last = {}
by_sender = Counter()
by_year = Counter()
by_month = Counter()
by_hour = Counter()
by_weekday = Counter()
by_day = Counter()
sent_len = []
chatroom_sender = Counter()
own_msgs = 0
t_min, t_max = None, None
self_wx_seen = Counter()

zh_grams = Counter()
en_words = Counter()
emoji_tags = Counter()
RE_EMOJI = re.compile(r"\[([^\[\]]{1,12})\]")
by_source = Counter()

for path in msg_files:
    tag = os.path.basename(path)
    is_biz = tag.startswith("biz")
    try:
        db = open_db(path)
    except Exception as e:
        log("OPEN FAIL", tag, e); continue
    # name2id
    n2i = {}
    try:
        for rid, uname in db.execute("SELECT rowid, user_name FROM Name2Id"):
            n2i[rid] = uname
    except Exception:
        pass
    md5map = {}
    for uname in n2i.values():
        if uname:
            md5map.setdefault(hashlib.md5(uname.encode()).hexdigest(), uname)
    tabs = [r[0] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'Msg\\_%' ESCAPE '\\'")
        if len(r[0]) == 36]
    log(tag, "shards:", len(tabs))
    for t in tabs:
        conv = md5map.get(t[4:], None)
        try:
            cur = db.execute(
                f"SELECT local_id, local_type, real_sender_id, create_time, status, "
                f"message_content, compress_content FROM {t} ORDER BY create_time")
        except Exception as e:
            log("shard err", tag, t, e); continue
        for row in cur:
            lid, ltype, sender_id, ctime, status, mc, cc2 = row
            content = decompress(mc)
            if content is None and cc2 is not None:
                content = decompress(cc2)
            sender = n2i.get(sender_id, "") or ""
            base = ltype & 0xFFFFFFFF
            # group messages: "senderwxid:\n<body>"
            if conv and conv.endswith("@chatroom") and content:
                m = RE_PREFIX.match(content)
                if m:
                    sender = m.group(1)
                    content = content[m.end():]
            disp, lab = clean_content(base, content)
            iso = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ctime)) if ctime else ""
            is_self = 1 if (sender in SELF_WXIDS or
                            (sender_id and n2i.get(sender_id, "") in SELF_WXIDS)) else 0
            csvw.writerow([iso, ctime, conv or "", conv_name(conv), sender, is_self,
                           ltype, lab, disp[:1000]])
            total += 1
            by_source["biz" if is_biz else "personal"] += 1
            by_type[lab] += 1
            by_conv[conv or "?"] += 1
            if ctime and (conv not in by_conv_last or ctime > by_conv_last[conv]):
                by_conv_last[conv or "?"] = ctime
            if sender:
                by_sender[sender] += 1
                if conv and conv.endswith("@chatroom"):
                    chatroom_sender[sender] += 1
            if ctime:
                by_year[time.strftime("%Y", time.localtime(ctime))] += 1
                by_month[time.strftime("%Y-%m", time.localtime(ctime))] += 1
                by_hour[time.localtime(ctime).tm_hour] += 1
                by_weekday[time.localtime(ctime).tm_wday] += 1
                by_day[time.strftime("%Y-%m-%d", time.localtime(ctime))] += 1
                t_min = ctime if t_min is None or ctime < t_min else t_min
                t_max = ctime if t_max is None or ctime > t_max else t_max
            if base == 1 and content:
                sent_len.append(len(content))
                for g in re.findall(r"[\u4e00-\u9fff]{2,4}", content):
                    zh_grams[g] += 1
                for w in re.findall(r"[A-Za-z]{2,}", content):
                    en_words[w.lower()] += 1
            for e in RE_EMOJI.findall(content or ""):
                emoji_tags["[" + e + "]"] += 1
            if is_self:
                own_msgs += 1
    db.close()
    log(tag, "cumulative:", total)

cw.close()
log("csv done", total)

def span(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) if t else ""

stats = {
    "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    "total_messages": total,
    "by_source": dict(by_source),
    "own_messages": own_msgs,
    "time_range": {"min": span(t_min), "max": span(t_max),
                   "min_unix": t_min, "max_unix": t_max},
    "conversations": len(by_conv),
    "conversation_breakdown": {
        "群聊": sum(n for c, n in by_conv.items() if c.endswith("@chatroom")),
        "公众号": sum(n for c, n in by_conv.items() if c.startswith("gh_")),
        "单聊及其他": sum(n for c, n in by_conv.items()
                        if not c.endswith("@chatroom") and not c.startswith("gh_")),
    },
    "senders": len(by_sender),
    "by_type": dict(by_type.most_common()),
    "by_year": dict(sorted(by_year.items())),
    "by_month_top": dict(by_month.most_common(24)),
    "by_hour": {str(h): by_hour.get(h, 0) for h in range(24)},
    "by_weekday": {["周一","周二","周三","周四","周五","周六","周日"][d]: by_weekday.get(d, 0) for d in range(7)},
    "top_conversations": [[conv_name(c), c, n, span(by_conv_last.get(c, 0))]
                          for c, n in by_conv.most_common(30)],
    "top_senders_all": [[conv_name(s) if not s.endswith("@chatroom") else s, s, n]
                        for s, n in by_sender.most_common(30)],
    "top_group_senders": [[s, n] for s, n in chatroom_sender.most_common(30)],
    "busiest_days": by_day.most_common(15),
    "text_len": {"count": len(sent_len),
                 "avg": round(sum(sent_len)/max(1,len(sent_len)), 1),
                 "max": max(sent_len) if sent_len else 0},
    "top_zh_grams": zh_grams.most_common(60),
    "top_en_words": en_words.most_common(40),
    "top_emoji": emoji_tags.most_common(40),
}
with open(os.path.join(OUT, "wx_stats.json"), "w", encoding="utf-8") as f:
    json.dump(stats, f, ensure_ascii=False, indent=1)

def dump_csv(name, header, rows):
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)

dump_csv("top_conversations.csv", ["会话", "会话ID", "消息数", "最后消息时间"],
         stats["top_conversations"])
dump_csv("daily_activity.csv", ["月份", "消息数"], sorted(stats["by_month_top"].items()))
dump_csv("monthly_activity_all.csv", ["月份", "消息数"],
         [[m, by_month[m]] for m in sorted(by_month)])
dump_csv("hourly_activity.csv", ["小时", "消息数"],
         [[h, stats["by_hour"][str(h)]] for h in range(24)])
dump_csv("type_distribution.csv", ["类型", "数量"], list(stats["by_type"].items()))
dump_csv("top_senders.csv", ["发送者", "ID", "消息数"], stats["top_senders_all"])

log("ALL DONE", total)
logf.close()
