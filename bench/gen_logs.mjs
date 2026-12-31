import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import fs from "node:fs";
const out = process.argv[2] || join(dirname(fileURLToPath(import.meta.url)), "logs_1m.ndjson");
const N = Number(process.argv[3] || 1000000);
const services = ["api-gateway", "auth-svc", "billing-svc", "clickstack-ingest", "search-svc", "checkout-svc", "notif-svc", "worker-pool"];
const paths = ["/api/v1/events", "/api/v1/query", "/api/v1/users/me", "/api/v1/checkout", "/api/v1/ingest/otlp", "/healthz", "/api/v1/search", "/api/v1/webhooks"];
const levels = ["info", "info", "info", "info", "info", "warn", "warn", "error"];
const statuses = [200, 200, 200, 200, 200, 201, 204, 304, 400, 401, 403, 404, 429, 500, 502, 503];

let seed = 0x12345678;
function rand() {
  seed ^= seed << 13;
  seed ^= seed >>> 17;
  seed ^= seed << 5;
  return (seed >>> 0);
}

const fd = fs.openSync(out, "w");
let buf = "";
for (let i = 0; i < N; i++) {
  const r1 = rand(), r2 = rand(), r3 = rand(), r4 = rand();
  const svc = services[r1 % services.length];
  const path = paths[r2 % paths.length];
  const status = statuses[r3 % statuses.length];
  const level = status >= 500 ? "error" : (status >= 400 ? "warn" : levels[r4 % levels.length]);
  const latency = (r1 % 100 === 0) ? (500 + (r2 % 2500)) : (5 + (r2 % 220));
  const ts = 1767150000000 + i * 3;
  const uid = (r3 % 50000);
  const trace = (r4.toString(16).padStart(8, "0")) + (r1.toString(16).padStart(8, "0"));
  buf += JSON.stringify({
    ts, level, service: svc, trace_id: trace, status, latency_ms: latency,
    user_email: `user${uid}@example-corp.io`, path,
    msg: status >= 500 ? "upstream timeout while flushing batch" : (status >= 400 ? "client request rejected" : "request completed ok"),
  }) + "\n";
  if (buf.length >= 2 * 1024 * 1024) {
    fs.writeSync(fd, buf);
    buf = "";
  }
}
if (buf.length > 0) fs.writeSync(fd, buf);
fs.closeSync(fd);
const st = fs.statSync(out);
console.log(`Generated ${N} lines (${(st.size / (1024 * 1024)).toFixed(2)} MiB) -> ${out}`);
