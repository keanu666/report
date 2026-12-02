#!/bin/bash
# 启动 localtunnel
cd /tmp/lt
# Kill existing tunnel
pkill -f "node.*localtunnel" 2>/dev/null
sleep 2
# Start new tunnel
nohup node -e "
const tunnel = require('localtunnel');
(async () => {
  const lt = await tunnel({ port: 8080 });
  console.log(new Date().toISOString() + ' TUNNEL_URL: ' + lt.url);
  lt.on('error', (err) => console.log(new Date().toISOString() + ' Error: ' + err.message));
})();
" > /home/chando/.openclaw/workspace/report-server/tunnel.log 2>&1 &
echo "Tunnel started, PID: $!"
