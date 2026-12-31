use flate2::write::GzEncoder;
use flate2::Compression;
use serde::{Deserialize, Serialize};
use std::env;
use std::fs::File;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::TcpStream;

#[derive(Deserialize)]
struct RawLog<'a> {
    ts: i64, level: &'a str, service: &'a str, trace_id: &'a str,
    status: i64, latency_ms: i64, #[allow(dead_code)] user_email: &'a str,
    path: &'a str, msg: &'a str,
}

#[derive(Serialize)]
#[allow(non_snake_case)]
struct ClickStackLog<'a> {
    Timestamp: i64, SeverityText: &'a str, SeverityNumber: u8,
    ServiceName: &'a str, TraceId: &'a str, SpanId: &'a str,
    StatusCode: i64, LatencyMs: i64, Path: &'a str, Body: &'a str,
    LogAttributes: &'a str,
}

fn sev(s: &str) -> (&'static str, u8) {
    if s.eq_ignore_ascii_case("error") || s.eq_ignore_ascii_case("err") { ("ERROR", 17) }
    else if s.eq_ignore_ascii_case("warn") || s.eq_ignore_ascii_case("warning") { ("WARN", 13) }
    else if s.eq_ignore_ascii_case("fatal") { ("FATAL", 21) }
    else if s.eq_ignore_ascii_case("debug") { ("DEBUG", 5) }
    else if s.eq_ignore_ascii_case("trace") { ("TRACE", 1) }
    else { ("INFO", 9) }
}

fn flush(_stream: &mut TcpStream, host: &str, buf: &mut Vec<u8>) -> usize {
    let mut gz = GzEncoder::new(Vec::with_capacity(buf.len() / 4), Compression::new(6));
    gz.write_all(buf).unwrap();
    let comp = gz.finish().unwrap();
    let mut conn = TcpStream::connect(host).expect("connect failed");
    let header = format!(
        "POST /?database=default&query=INSERT+INTO+otel_logs+FORMAT+JSONEachRow HTTP/1.1\r\nHost: {}\r\nContent-Type: application/octet-stream\r\nContent-Encoding: gzip\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
        host, comp.len()
    );
    conn.write_all(header.as_bytes()).unwrap();
    conn.write_all(&comp).unwrap();
    let mut resp = Vec::new();
    conn.read_to_end(&mut resp).unwrap();
    assert!(resp.starts_with(b"HTTP/1.1 200"), "ClickHouse non-200");
    buf.clear();
    comp.len()
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let path = &args[1];
    let host = args[2].trim_start_matches("http://");
    let batch_rows: usize = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(10000);
    let mut stream = TcpStream::connect(host).expect("connect failed");
    let file = File::open(path).expect("open failed");
    let mut reader = BufReader::with_capacity(1024 * 1024, file);
    let mut out_buf: Vec<u8> = Vec::with_capacity(4 * 1024 * 1024);
    let mut line = String::with_capacity(512);
    let mut matched: u64 = 0;
    let mut batches: u64 = 0;
    let mut comp_bytes: usize = 0;
    let mut pending: usize = 0;

    loop {
        line.clear();
        if reader.read_line(&mut line).unwrap() == 0 { break; }
        let t = line.trim();
        if t.is_empty() { continue; }
        if let Ok(r) = serde_json::from_str::<RawLog>(t) {
            let (stxt, snum) = sev(r.level);
            if r.status >= 400 || snum >= 17 || r.latency_ms >= 500 {
                matched += 1;
                let out = ClickStackLog {
                    Timestamp: r.ts, SeverityText: stxt, SeverityNumber: snum,
                    ServiceName: r.service, TraceId: r.trace_id, SpanId: "",
                    StatusCode: r.status, LatencyMs: r.latency_ms, Path: r.path,
                    Body: r.msg, LogAttributes: r#"{"user_email":"[REDACTED]"}"#,
                };
                serde_json::to_writer(&mut out_buf, &out).unwrap();
                out_buf.push(b'\n');
                pending += 1;
                if pending >= batch_rows || out_buf.len() >= 33_554_432 {
                    comp_bytes += flush(&mut stream, host, &mut out_buf);
                    batches += 1;
                    pending = 0;
                }
            }
        }
    }
    if pending > 0 {
        comp_bytes += flush(&mut stream, host, &mut out_buf);
        batches += 1;
    }
    println!("matched={} batches={} bytes_compressed={}", matched, batches, comp_bytes);
}
