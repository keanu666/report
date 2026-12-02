#!/bin/bash
# 每日报告更新脚本
# 1. 从 MySQL 视图拉取最新数据
# 2. 生成 HTML 报告
# 3. 推送到 GitHub Pages 仓库

FETCH_SCRIPT="/home/chando/.openclaw/workspace/report-server/fetch_mysql_data.js"
GENERATOR="/home/chando/.openclaw/workspace/report-server/generate_report.py"
DATA_FILE="/home/chando/.openclaw/workspace/report-server/data/latest.csv"
LAST_UPDATE_FILE="/home/chando/.openclaw/workspace/report-server/.last_update"

# GitHub Pages 仓库
GITHUB_REPO="https://github.com/keanu666/report.git"
GITHUB_PAGES_DIR="/home/chando/.openclaw/workspace/report"
REPORT_HTML="/home/chando/.openclaw/workspace/report-server/pages/ai_sales_analysis.html"

log() {
    echo "$(date '+%Y-%m-%d %H:%M:%S'): $1" | tee -a /home/chando/.openclaw/workspace/report-server/update.log
}

# Step 1: 从 MySQL 拉取数据
log "开始从 MySQL 拉取数据..."
node "$FETCH_SCRIPT" >> /home/chando/.openclaw/workspace/report-server/update.log 2>&1
if [ $? -ne 0 ]; then
    log "MySQL 数据拉取失败"
    exit 1
fi

if [ ! -f "$DATA_FILE" ]; then
    log "数据文件不存在"
    exit 1
fi

# Step 2: 生成报告
log "开始生成报告..."
python3 "$GENERATOR" "$DATA_FILE" >> /home/chando/.openclaw/workspace/report-server/update.log 2>&1
if [ $? -ne 0 ]; then
    log "报告生成失败"
    exit 1
fi

# Step 3: 推送到 GitHub Pages
log "开始推送到 GitHub Pages..."
if [ ! -d "$GITHUB_PAGES_DIR/.git" ]; then
    log "克隆 GitHub Pages 仓库..."
    git clone --depth 1 "$GITHUB_REPO" "$GITHUB_PAGES_DIR" >> /home/chando/.openclaw/workspace/report-server/update.log 2>&1
    if [ $? -ne 0 ]; then
        log "Git clone 失败，请检查网络或凭证配置"
        exit 1
    fi
fi

# 更新报告文件
cp "$REPORT_HTML" "$GITHUB_PAGES_DIR/ai_sales_analysis.html"

cd "$GITHUB_PAGES_DIR"
git config user.name "openclaw-bot"
git config user.email "openclaw@local"
git add ai_sales_analysis.html

# 检查是否有变更
if git diff --staged --quiet; then
    log "报告无变更，跳过 push"
else
    git commit -m "每日报告更新 $(date '+%Y-%m-%d %H:%M')" >> /home/chando/.openclaw/workspace/report-server/update.log 2>&1
    git push >> /home/chando/.openclaw/workspace/report-server/update.log 2>&1
    if [ $? -ne 0 ]; then
        log "Git push 失败，请检查网络或凭证配置"
        exit 1
    fi
    log "GitHub Pages 推送完成 ✅"
fi

# 记录更新时间
date +%s > "$LAST_UPDATE_FILE"
log "报告更新完成 ✅"
