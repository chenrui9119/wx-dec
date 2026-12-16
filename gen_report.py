#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""由 wx_stats.json 生成中文 Markdown 报告 out/wx_report.md"""
import json, os, csv
HERE = os.path.dirname(os.path.abspath(__file__))
S = json.load(open(os.path.join(HERE, "out", "wx_stats.json"), encoding="utf-8"))
OUT = os.path.join(HERE, "out", "wx_report.md")

def tbl(header, rows):
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join(["---"] * len(header)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x).replace("|", "\\|") for x in r) + " |")
    return "\n".join(out)

tr = S["time_range"]
years = sorted(S["by_year"].items())
peak_year = max(years, key=lambda x: x[1])
months_all = []
with open(os.path.join(HERE, "out", "monthly_activity_all.csv"), encoding="utf-8-sig") as f:
    rd = csv.reader(f); next(rd)
    months_all = [(r[0], int(r[1])) for r in rd if r]
peak_months = sorted(months_all, key=lambda x: -x[1])[:5]
byh = S["by_hour"]
busy_hours = sorted(byh.items(), key=lambda x: -x[1])[:3]
night = sum(v for k, v in byh.items() if int(k) >= 23 or int(k) <= 5)
top_conv_rows = [[n, f"{cnt:,}", last] for n, _id, cnt, last in S["top_conversations"][:15]]
top_sender_rows = [[n, f"{cnt:,}"] for n, _id, cnt in S["top_senders_all"][:15]]
gsender_rows = [[n, f"{cnt:,}"] for n, cnt in S["top_group_senders"][:12]]
type_rows = [[k, f"{v:,}"] for k, v in list(S["by_type"].items())[:12]]
zh_rows = [[g, f"{c:,}"] for g, c in S["top_zh_grams"][:15]]
emoji = [(k, v) for k, v in S["top_emoji"] if not k.startswith("[#") and k not in ("[0]", "[s]", "[null]")]
emoji_rows = [[k, f"{v:,}"] for k, v in emoji[:10]]
day_rows = [[d, f"{c:,}"] for d, c in S["busiest_days"][:8]]
yr_rows = [[y, f"{c:,}"] for y, c in years]
mon_rows = [[m, f"{c:,}"] for m, c in months_all if m >= "2024-01"]
bd = S["conversation_breakdown"]
tl = S["text_len"]

md = f"""# 微信聊天记录分析报告

> 生成时间：{S['generated_at']} · 数据源：微信 4.2.0 本地加密数据库（SQLCipher），共 39 个库文件中的 message/biz_message/contact/session 库。

## 一、总览

| 指标 | 数值 |
|---|---|
| 消息总数 | **{S['total_messages']:,}** 条 |
| 其中：个人聊天 | {S['by_source'].get('personal', 0):,} 条 |
| 其中：公众号文章推送 | {S['by_source'].get('biz', 0):,} 条 |
| 时间跨度 | {tr['min']} ～ {tr['max']}（约 11.3 年） |
| 会话数 | {S['conversations']:,} 个（群聊 {bd['群聊']:,} 条 / 公众号 {bd['公众号']:,} 条 / 单聊及其他 {bd['单聊及其他']:,} 条） |
| 出现过的发送者 | {S['senders']:,} 个 |
| 本人发出的消息 | {S['own_messages']:,} 条（占 {S['own_messages']*100//S['total_messages']}%） |
| 文本消息平均长度 | {tl['avg']} 字（最长 {tl['max']:,} 字，文本样本 {tl['count']:,} 条） |

## 二、时间分布

**逐年消息量**（{years[0][0]}–{years[-1][0]}）：

{tbl(["年份", "消息数"], yr_rows)}

峰值年份为 **{peak_year[0]} 年（{peak_year[1]:,} 条）**。2025 年起明显回升（{S['by_year'].get('2025',0):,} 条），2026 年至今已达 {S['by_year'].get('2026',0):,} 条。

**最活跃的月份（前 5）**：{("、".join(f"{m}（{c:,} 条）" for m, c in peak_months))}

**单日最活跃（前 8）**：

{tbl(["日期", "消息数"], day_rows)}

**24 小时分布**（高峰：{("、".join(f"{h} 时（{v:,} 条）" for h, v in busy_hours))}；23–5 点合计仅 {night:,} 条，占 {night*100//S['total_messages']}%，作息偏正常夜间停機）：

{tbl(["小时", "消息数"], [[h, f"{byh[str(h)]:,}"] for h in range(24)])}

**星期分布**：{tbl(["星期", "消息数"], [[k, f"{v:,}"] for k, v in S["by_weekday"].items()])}

## 三、消息类型构成

{tbl(["类型", "数量"], type_rows)}

（"卡片/链接/文件" 细分见 type_distribution.csv；链接类多为公众号文章与分享卡片。）

## 四、最活跃的会话（前 15）

{tbl(["会话", "消息数", "最近消息"], top_conv_rows)}

> 注：部分群聊在通讯录中无存档名称，显示为原始 ID；`3585947813@chatroom` 等历史群已退/隐藏。

## 五、发言人排行

**全部会话（前 15）**：

{tbl(["发言人", "消息数"], top_sender_rows)}

**群聊内最活跃（前 12）**：

{tbl(["群成员", "群消息数"], gsender_rows)}

## 六、语言习惯

**高频中文词（2–4 字，含引用/卡片文本，前 15）**：

{tbl(["词", "次数"], zh_rows)}

**高频表情（前 10）**：

{tbl(["表情", "次数"], emoji_rows)}

> "[强] [玫瑰] [抱拳] [蛋糕]" 等是典型的群聊致谢/祝福用语；"收到 / 好的 / 接龙 / 背诵 / 朗读" 高频出现，与学校班级群场景吻合。

## 七、月度明细（2024 年以来）

{tbl(["月份", "消息数"], mon_rows)}

## 八、数据与方法（附）

- 微信 4.x 将聊天记录存于 `~/Library/Containers/com.tencent.xinWeChat/.../db_storage/` 下 39 个 SQLCipher 加密库；消息正文为 zstd 压缩，群消息带 `发送者wxid:` 前缀。
- 解密密钥通过注入探针拦截 `CCKeyDerivationPBKDF` 获得：主口令为常量，每库 salt 取自库文件头 16 字节，经 **PBKDF2-HMAC-SHA512 × 256000 轮**派生 32 字节 raw key（`PRAGMA key = x'<hex>'`），全部 39 库均成功打开。
- 本报告统计口径：`message_0..15.db`（个人/群聊）+ `biz_message_*.db`（公众号）；时间取 `create_time`（本地时区）；类型按 `local_type` 低 32 位归类。
- 完整明细见 `wx_messages.csv`（{S['total_messages']:,} 行，含时间/会话/发送者/类型/正文摘要），聚合数据见 `wx_stats.json` 及各分项 CSV。

### 交付文件清单（wx-dec/out/）

| 文件 | 内容 |
|---|---|
| wx_report.md | 本报告 |
| wx_messages.csv | 全量消息明细（153 MB） |
| wx_stats.json | 全部聚合统计 |
| top_conversations.csv / top_senders.csv | 会话与发言人排行 |
| monthly_activity_all.csv / daily_activity.csv / hourly_activity.csv | 时间维度 |
| type_distribution.csv | 消息类型分布 |
"""
open(OUT, "w", encoding="utf-8").write(md)
print("written", OUT, len(md))