#!/bin/bash
# 自然堂报告 HTTP 服务器
cd /home/chando/.openclaw/workspace/report-server/pages
exec python3 -m http.server 8080 --bind 0.0.0.0
