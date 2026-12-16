#!/bin/zsh
# 一键刷新微信聊天统计：解密→聚合→出报告/CSV。微信开着也能跑。
cd "$(dirname "$0")" || exit 1
.venv/bin/python analyze.py && .venv/bin/python gen_report.py \
  && echo "REFRESH OK -> out/wx_report.md, out/wx_messages.csv 等"
