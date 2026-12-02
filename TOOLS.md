# TOOLS.md - Local Notes

Skills define _how_ tools work. This file is for _your_ specifics — the stuff that's unique to your setup.

## What Goes Here

Things like:

- Camera names and locations
- SSH hosts and aliases
- Preferred voices for TTS
- Speaker/room names
- Device nicknames
- Anything environment-specific

## Examples

```markdown
### Cameras

- living-room → Main area, 180° wide angle
- front-door → Entrance, motion-triggered

### SSH

- home-server → 192.168.1.100, user: admin

### TTS

- Preferred voice: "Nova" (warm, slightly British)
- Default speaker: Kitchen HomePod
```

## Why Separate?

Skills are shared. Your setup is yours. Keeping them apart means you can update skills without losing your notes, and share skills without leaking your infrastructure.

---

## 搜索

- **WebSearch**：使用 mcporter 调用阿里云 WebSearch MCP（内置 web_search 工具经常失败）
  - 配置：`/home/chando/config/mcporter.json`
  - 命令示例：`mcporter call WebSearch.bailian_web_search query="关键词" count:3 --config /home/chando/config/mcporter.json`

## MySQL 数据库 - 销售数据分析

- **连接地址**: `am-uf6ediihtm94sy533167330.ads.aliyuncs.com`
- **库名**: `sales_product`（注意有下划线）
- **用户名**: `superadmin`
- **密码**: `Adbpad@0189`
- **固定查询视图**: `v_ai_data_analysis`
- **视图说明**: 门店销售分析，17列，约17.8万行
- **连接方式**: 本机无 mysql 客户端，使用 node + mysql2（已安装在 /tmp/node_modules/mysql2）

### 查询模板

```js
const mysql = require('/tmp/node_modules/mysql2/promise');
const conn = await mysql.createConnection({
  host: 'am-uf6ediihtm94sy533167330.ads.aliyuncs.com',
  user: 'superadmin',
  password: 'Adbpad@0189',
  database: 'sales_product',
  connectTimeout: 15000
});
const [rows] = await conn.query("SELECT * FROM v_ai_data_analysis WHERE ...");
await conn.end();
```

---

Add whatever helps you do your job. This is your cheat sheet.
