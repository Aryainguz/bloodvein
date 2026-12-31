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

fn die(msg: impl std::fmt::Display) -> ! {
    eprintln!("rust_shipper: {msg}");
    std::process::exit(1);
}

/// Read one HTTP/1.1 response and leave the connection at the start of the next one.
fn read_response(conn: &mut BufReader<TcpStream>) -> std::io::Result<(String, Vec<u8>)> {
    let mut status = String::new();
    conn.read_line(&mut status)?;
    let (mut length, mut chunked) = (0usize, false);
    loop {
        let mut h = String::new();
        conn.read_line(&mut h)?;
        let h = h.trim().to_ascii_lowercase();
        if h.is_empty() { break; }
        if let Some(v) = h.strip_prefix("content-length:") { length = v.trim().parse().unwrap_or(0); }
        chunked |= h == "transfer-encoding: chunked";
    }
    let mut body = vec![0; length];
    conn.read_exact(&mut body)?;
    while chunked {
        let mut size = String::new();
        conn.read_line(&mut size)?;
        let n = usize::from_str_radix(size.trim(), 16).map_err(std::io::Error::other)?;
        let mut chunk = vec![0; n + 2];
        conn.read_exact(&mut chunk)?;
        body.extend_from_slice(&chunk[..n]);
        if n == 0 { break; }
    }
    Ok((status, body))
}

struct Target { host: String, database: String, conn: Option<BufReader<TcpStream>> }

fn flush(t: &mut Target, buf: &mut Vec<u8>) -> std::io::Result<usize> {
    let mut gz = GzEncoder::new(Vec::with_capacity(buf.len() / 4), Compression::new(6));
    gz.write_all(buf)?;
    let comp = gz.finish()?;
    // The simple build opens a connection per batch; the tuned one keeps the first open.
    let mut conn = match t.conn.take() {
        Some(c) => c,
        None => BufReader::new(TcpStream::connect(&t.host)?),
    };
    let header = format!(
        "POST /?database={}&query=INSERT+INTO+otel_logs+FORMAT+JSONEachRow HTTP/1.1\r\nHost: {}\r\nContent-Type: application/octet-stream\r\nContent-Encoding: gzip\r\nContent-Length: {}\r\n\r\n",
        t.database, t.host, comp.len()
    );
    conn.get_mut().write_all(header.as_bytes())?;
    conn.get_mut().write_all(&comp)?;
    let (status, body) = read_response(&mut conn)?;
    if !status.starts_with("HTTP/1.1 200") {
        die(format!("ClickHouse {}: {}", status.trim(), String::from_utf8_lossy(&body)));
    }
    if cfg!(feature = "tuned") { t.conn = Some(conn); }
    buf.clear();
    Ok(comp.len())
}

/// Usage: rust_shipper FILE ENDPOINT DATABASE [BATCH_ROWS]
fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 4 { die("usage: rust_shipper FILE ENDPOINT DATABASE [BATCH_ROWS]"); }
    let path = &args[1];
    let mut target = Target { host: args[2].trim_start_matches("http://").to_string(), database: args[3].clone(), conn: None };
    let batch_rows: usize = args.get(4).map_or(10000, |s| s.parse().unwrap_or_else(|_| die("invalid batch size")));
    let file = File::open(path).expect("open failed");
    let mut reader = BufReader::with_capacity(1024 * 1024, file);
    let mut out_buf: Vec<u8> = Vec::with_capacity(4 * 1024 * 1024);
    let mut line = String::with_capacity(512);
    let mut matched: u64 = 0;
    let mut batches: u64 = 0;
    let mut malformed: u64 = 0;
    let mut comp_bytes: usize = 0;
    let mut pending: usize = 0;

    loop {
        line.clear();
        if reader.read_line(&mut line).unwrap() == 0 { break; }
        let t = line.trim();
        if t.is_empty() { continue; }
        let Ok(r) = serde_json::from_str::<RawLog>(t) else { malformed += 1; continue; };
        {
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
                    comp_bytes += flush(&mut target, &mut out_buf).unwrap_or_else(|e| die(e));
                    batches += 1;
                    pending = 0;
                }
            }
        }
    }
    if pending > 0 {
        comp_bytes += flush(&mut target, &mut out_buf).unwrap_or_else(|e| die(e));
        batches += 1;
    }
    println!("matched={matched} batches={batches} malformed={malformed} bytes_compressed={comp_bytes}");
}
