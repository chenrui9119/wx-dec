# wx-dec：微信个人聊天语料的结构化分析

对 macOS 微信本地数据库导出并解析出的 **918,374 条消息**做的人物关系与 communication-pattern 分析。仓库只含分析方法与聚合时间线；含真名与逐字引语的报告、原始语料均不入库。

## 目录

- 成品报告（**不在仓库内**，因含真名与引语，保留于本机 `out/profiles/`）
  - `deep10.md` / `deep50.md`：消息量前 10 / 前 50 的双向单聊深度档案（时间线、原文引语、互动结构、判断与建议）
  - `briefings.md`：全通讯录分期简报（月消息量 ≥ 峰值 30% 判频繁期）
  - `users.md` / `users.csv`：会话级统计的人读版与结构化版
- 分析管线（仓库根目录）
  - `wxkey.c` / `wxprobe.c`：微信库密钥提取与只读探针（C）
  - `analyze.py` → `profiles_v2.py` / `briefings.py` / `deep_briefings.py`：导出、聚合、分期统计
  - `deep10_evidence.py` / `deep50_evidence.py`：生成深度档案的证据切片（分期、词频、引语、发起比、回复中位等）
  - `gen_report.py`：简报汇总
- `data/` 聚合数据（无原文）：`briefings_timeline.csv` 分期时间线（含会话名列，无消息原文）

## 方法口径

- **分期**＝月消息量 ≥ 峰值 30% 的区间；
- **发起**＝间隔 >12 小时的会话段首发送方；
- **回复中位**＝同会话段内相邻往返的时间差中位数；
- 引语均摘自原始消息文本，未改字。

## 隐私处理

- 含真名与逐字引语的报告与会话统计（deep10 / deep50 / briefings / users 四份 md 与 users.csv）**不入库**，仅存本机 `out/profiles/`；
- 原始消息表（`out/wx_messages.csv`，91.8 万行）与逐条引语证据切片同样**不入库**；
- 入库文件（代码与 `briefings_timeline.csv`）不含手机号、身份证号、邮箱与消息原文；时间线仅保留会话名与统计值。
- 代码不硬编码个人标识：微信数据库目录自动探测（`xwechat_files/*/db_storage`，环境变量 `WX_DB` 可覆盖），本人 wxid 从账号目录名推导（`WX_SELF_WXID` 可覆盖）。

## 第三方依赖与致谢

- `sqlcipher3`（pip wheel `sqlcipher3_wheels`，zlib/libpng 许可；内含 SQLCipher 数据库引擎）：用于读取微信加密主库（`profiles_v2.py`、`briefings.py`、`deep_briefings.py`）；
- `lldb` 的 Python 模块（LLVM 项目，Apache-2.0 with LLVM Exceptions）：`cap.py` 挂微信进程抓参数时使用；
- macOS/BSD 系统头文件与系统库（`dlfcn.h`、`mach/mach.h`、`crt_externs.h` 等）：苹果平台 API，无需单独署名；
- 其余 Python 导入均为标准库；C 探针代码未夹带外部源码片段；
- 数据面：91.8 万条消息均为本人自有对话（第一方数据）；微信库的表结构与加密方式是面向腾讯产品形态的逆向结果，仓库内不含腾讯的源码或文档摘录；
- 分析口径（分期阈值、发起判定、回复中位等）为本仓库自定义，无外部方法引用。

许可：代码以 GPL-3.0 发布（见 `LICENSE`，Copyright (c) 2026 Chen Rui）；含引语的报告与原始语料不入库。

## 复现

```bash
python3 analyze.py          # 从微信库导出原始语料（本机）
python3 profiles_v2.py      # 生成 users.csv / briefings
python3 deep50_evidence.py  # 生成前 50 人证据切片
```

## 声明

本项目为独立的开源项目，仅供技术研究与学习使用，与腾讯及其关联公司不存在附属、关联、合资或背书关系。「微信」「WeChat」为腾讯的注册商标，本项目对其的使用仅为指示性使用（指代被分析的产品与数据来源），不表示腾讯对本项目或其成果的认可、赞助或推荐。文中提及的其他商标归各自权利人所有。
