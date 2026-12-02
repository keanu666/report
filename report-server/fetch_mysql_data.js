#!/usr/bin/env node
/**
 * 从 MySQL 视图 v_ai_data_analysis 拉取数据，导出为 CSV
 * 供 generate_report.py 使用
 *
 * 视图当前列名：
 * 月份,大区,片区合伙人,省份,门店编码,门店名称,会员类型,商品类型,
 * 大类,品类,系列,商品编码,商品名称,订单id,顾客id,支数,公司零售额
 */
const mysql = require('/tmp/node_modules/mysql2/promise');
const fs = require('fs');

const CSV_PATH = '/home/chando/.openclaw/workspace/report-server/data/latest.csv';

// 输出列名（包含原始 ID 列供 report 脚本去重计数）
const COLUMNS = [
  '月份', '大区', '片区合伙人', '省份', '门店编码', '门店名称',
  '会员类型', '商品类型', '大类', '品类', '系列', '商品编码',
  '商品名称', '订单id', '顾客id', '支数', '公司零售额'
];

async function main() {
  const conn = await mysql.createConnection({
    host: 'am-uf6ediihtm94sy533167330.ads.aliyuncs.com',
    user: 'superadmin',
    password: 'Adbpad@0189',
    database: 'sales_product',
    connectTimeout: 15000
  });

  console.log(`[${new Date().toISOString()}] 正在查询 v_ai_data_analysis ...`);
  const [rows] = await conn.query('SELECT * FROM v_ai_data_analysis');
  console.log(`查询到 ${rows.length} 行数据`);
  await conn.end();

  if (rows.length === 0) {
    console.log('无数据，跳过');
    process.exit(0);
  }

  // 检测实际列名
  const actualCols = Object.keys(rows[0]);
  const hasOrderId = actualCols.includes('订单id');
  const hasOldCols = actualCols.includes('购买金额');

  const esc = (v) => {
    if (v == null) return '';
    const s = String(v);
    if (s.includes(',') || s.includes('"') || s.includes('\n')) {
      return '"' + s.replace(/"/g, '""') + '"';
    }
    return s;
  };

  let csv;
  if (hasOrderId) {
    // 新格式：交易明细，直接输出原始列
    csv = COLUMNS.join(',') + '\n';
    for (const row of rows) {
      csv += COLUMNS.map(c => esc(row[c])).join(',') + '\n';
    }
  } else if (hasOldCols) {
    // 旧格式：汇总表
    const oldCols = ['月份','大区','片区合伙人','省份','门店编码','门店名称',
      '会员类型','商品类型','大类','品类','系列','商品编码','商品名称',
      '购买单数','购买客数','购买支数','购买金额'];
    csv = oldCols.join(',') + '\n';
    for (const row of rows) {
      csv += oldCols.map(c => esc(row[c])).join(',') + '\n';
    }
  } else {
    // 未知格式
    csv = actualCols.join(',') + '\n';
    for (const row of rows) {
      csv += actualCols.map(c => esc(row[c])).join(',') + '\n';
    }
  }

  fs.writeFileSync(CSV_PATH, '\uFEFF' + csv, 'utf8');
  console.log(`数据已写入: ${CSV_PATH} (${(Buffer.byteLength(csv) / 1024).toFixed(0)} KB)`);
}

main().catch(e => {
  console.error('查询失败:', e.message);
  process.exit(1);
});
