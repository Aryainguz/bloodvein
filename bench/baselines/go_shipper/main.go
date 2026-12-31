package main

import (
	"bufio"
	"bytes"
	"compress/gzip"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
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

func flush(client *http.Client, url string, buf *bytes.Buffer, gzBuf *bytes.Buffer) int {
	gzBuf.Reset()
	gz, _ := gzip.NewWriterLevel(gzBuf, 6)
	_, _ = gz.Write(buf.Bytes())
	_ = gz.Close()
	req, _ := http.NewRequest("POST", url, bytes.NewReader(gzBuf.Bytes()))
	req.Header.Set("Content-Type", "application/octet-stream")
	req.Header.Set("Content-Encoding", "gzip")
	resp, err := client.Do(req)
	if err != nil {
		panic(err)
	}
	_, _ = io.Copy(io.Discard, resp.Body)
	_ = resp.Body.Close()
	n := gzBuf.Len()
	buf.Reset()
	return n
}

func main() {
	path := os.Args[1]
	endpoint := os.Args[2]
	batchRows := 10000
	if len(os.Args) > 3 { if v, err := strconv.Atoi(os.Args[3]); err == nil && v > 0 { batchRows = v } }
	url := endpoint + "/?database=default&query=INSERT+INTO+otel_logs+FORMAT+JSONEachRow"

	f, err := os.Open(path)
	if err != nil {
		panic(err)
	}
	defer f.Close()

	client := &http.Client{}
	var outBuf, gzBuf bytes.Buffer
	outBuf.Grow(4 * 1024 * 1024)
	enc := json.NewEncoder(&outBuf)

	scanner := bufio.NewScanner(f)
	scanner.Buffer(make([]byte, 1024*1024), 4*1024*1024)

	var matched, batches, compBytes int64
	pending := 0
	var raw RawLog
	for scanner.Scan() {
		line := scanner.Bytes()
		if len(line) == 0 {
			continue
		}
		if err := json.Unmarshal(line, &raw); err != nil {
			continue
		}
		stxt, snum := sev(raw.Level)
		if raw.Status >= 400 || snum >= 17 || raw.LatencyMs >= 500 {
			matched++
			_ = enc.Encode(ClickStackLog{
				Timestamp: raw.Ts, SeverityText: stxt, SeverityNumber: snum,
				ServiceName: raw.Service, TraceId: raw.TraceId, SpanId: "",
				StatusCode: raw.Status, LatencyMs: raw.LatencyMs, Path: raw.Path,
				Body: raw.Msg, LogAttributes: "{\"user_email\":\"[REDACTED]\"}",
			})
			pending++
			if pending >= batchRows || outBuf.Len() >= 33554432 {
				compBytes += int64(flush(client, url, &outBuf, &gzBuf))
				batches++
				pending = 0
			}
		}
	}
	if pending > 0 {
		compBytes += int64(flush(client, url, &outBuf, &gzBuf))
		batches++
	}
	fmt.Printf("matched=%d batches=%d bytes_compressed=%d\n", matched, batches, compBytes)
}
