package main

import (
	"bufio"
	"bytes"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"strconv"
	"strings"
)

type RawLog struct {
	Ts        int64  `json:"ts"`
	Level     string `json:"level"`
	Service   string `json:"service"`
	TraceId   string `json:"trace_id"`
	Status    int64  `json:"status"`
	LatencyMs int64  `json:"latency_ms"`
	UserEmail string `json:"user_email"`
	Path      string `json:"path"`
	Msg       string `json:"msg"`
}

type ClickStackLog struct {
	Timestamp      int64  `json:"Timestamp"`
	SeverityText   string `json:"SeverityText"`
	SeverityNumber uint8  `json:"SeverityNumber"`
	ServiceName    string `json:"ServiceName"`
	TraceId        string `json:"TraceId"`
	SpanId         string `json:"SpanId"`
	StatusCode     int64  `json:"StatusCode"`
	LatencyMs      int64  `json:"LatencyMs"`
	Path           string `json:"Path"`
	Body           string `json:"Body"`
	LogAttributes  string `json:"LogAttributes"`
}

func sev(raw string) (string, uint8) {
	switch strings.ToLower(raw) {
	case "trace", "trc":
		return "TRACE", 1
	case "debug", "dbg":
		return "DEBUG", 5
	case "warn", "warning":
		return "WARN", 13
	case "error", "err":
		return "ERROR", 17
	case "fatal", "crit", "critical":
		return "FATAL", 21
	default:
		return "INFO", 9
	}
}

func die(format string, args ...any) {
	fmt.Fprintf(os.Stderr, "go_shipper: "+format+"\n", args...)
	os.Exit(1)
}

func flush(client *http.Client, url string, buf, gzBuf *bytes.Buffer) int {
	gzBuf.Reset()
	gz := newGzip(gzBuf)
	if _, err := gz.Write(buf.Bytes()); err != nil {
		die("gzip: %v", err)
	}
	if err := gz.Close(); err != nil {
		die("gzip: %v", err)
	}
	req, err := http.NewRequest("POST", url, bytes.NewReader(gzBuf.Bytes()))
	if err != nil {
		die("%v", err)
	}
	req.Header.Set("Content-Type", "application/octet-stream")
	req.Header.Set("Content-Encoding", "gzip")
	resp, err := client.Do(req)
	if err != nil {
		die("%v", err)
	}
	body, err := io.ReadAll(resp.Body)
	_ = resp.Body.Close()
	if err != nil || resp.StatusCode != http.StatusOK {
		die("ClickHouse HTTP %d: %.300s %v", resp.StatusCode, body, err)
	}
	buf.Reset()
	return gzBuf.Len()
}

// Usage: go_shipper FILE ENDPOINT DATABASE [BATCH_ROWS]
func main() {
	if len(os.Args) < 4 {
		die("usage: go_shipper FILE ENDPOINT DATABASE [BATCH_ROWS]")
	}
	batchRows := 10000
	if len(os.Args) > 4 {
		v, err := strconv.Atoi(os.Args[4])
		if err != nil || v <= 0 {
			die("invalid batch size %q", os.Args[4])
		}
		batchRows = v
	}
	target := os.Args[2] + "/?database=" + url.QueryEscape(os.Args[3]) + "&query=INSERT+INTO+otel_logs+FORMAT+JSONEachRow"

	f, err := os.Open(os.Args[1])
	if err != nil {
		die("%v", err)
	}
	defer f.Close()

	client := &http.Client{}
	var outBuf, gzBuf bytes.Buffer
	outBuf.Grow(4 * 1024 * 1024)
	enc := newEncoder(&outBuf)

	scanner := bufio.NewScanner(f)
	scanner.Buffer(make([]byte, 1024*1024), 4*1024*1024)

	var matched, batches, malformed, compBytes int64
	pending := 0
	send := func() {
		compBytes += int64(flush(client, target, &outBuf, &gzBuf))
		batches++
		pending = 0
	}
	for scanner.Scan() {
		line := scanner.Bytes()
		if len(line) == 0 {
			continue
		}
		var raw RawLog
		if err := unmarshal(line, &raw); err != nil {
			malformed++
			continue
		}
		stxt, snum := sev(raw.Level)
		if raw.Status >= 400 || snum >= 17 || raw.LatencyMs >= 500 {
			matched++
			if err := enc.Encode(ClickStackLog{
				Timestamp: raw.Ts, SeverityText: stxt, SeverityNumber: snum,
				ServiceName: raw.Service, TraceId: raw.TraceId, SpanId: "",
				StatusCode: raw.Status, LatencyMs: raw.LatencyMs, Path: raw.Path,
				Body: raw.Msg, LogAttributes: "{\"user_email\":\"[REDACTED]\"}",
			}); err != nil {
				die("encode: %v", err)
			}
			pending++
			if pending >= batchRows || outBuf.Len() >= 33554432 {
				send()
			}
		}
	}
	if err := scanner.Err(); err != nil {
		die("read: %v", err)
	}
	if pending > 0 {
		send()
	}
	fmt.Printf("matched=%d batches=%d malformed=%d bytes_compressed=%d\n", matched, batches, malformed, compBytes)
}
