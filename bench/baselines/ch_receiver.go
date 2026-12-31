package main

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"sort"
	"sync"
	"time"
)

type Stats struct {
	Batches      int64     `json:"batches"`
	WireBytes    int64     `json:"wire_bytes"`
	LatenciesUs  []int64   `json:"latencies_us"`
	P50Ms        float64   `json:"p50_ms"`
	P99Ms        float64   `json:"p99_ms"`
}

var (
	mu          sync.Mutex
	batches     int64
	wireBytes   int64
	latenciesUs []int64
)

func main() {
	addr := "127.0.0.1:18123"
	if len(os.Args) > 1 {
		addr = os.Args[1]
	}
	mux := http.NewServeMux()
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/reset" {
			mu.Lock()
			batches = 0
			wireBytes = 0
			latenciesUs = latenciesUs[:0]
			mu.Unlock()
			w.WriteHeader(200)
			return
		}
		if r.URL.Path == "/stats" {
			mu.Lock()
			cp := make([]int64, len(latenciesUs))
			copy(cp, latenciesUs)
			b := batches
			wb := wireBytes
			mu.Unlock()
			sort.Slice(cp, func(i, j int) bool { return cp[i] < cp[j] })
			var p50, p99 float64
			if len(cp) > 0 {
				p50 = float64(cp[len(cp)/2]) / 1000.0
				idx := int(float64(len(cp)-1) * 0.99)
				p99 = float64(cp[idx]) / 1000.0
			}
			_ = json.NewEncoder(w).Encode(Stats{Batches: b, WireBytes: wb, P50Ms: p50, P99Ms: p99})
			return
		}
		t0 := time.Now()
		n, _ := io.Copy(io.Discard, r.Body)
		_ = r.Body.Close()
		us := time.Since(t0).Microseconds()
		mu.Lock()
		batches++
		wireBytes += n
		latenciesUs = append(latenciesUs, us)
		mu.Unlock()
		w.WriteHeader(200)
	})
	fmt.Fprintf(os.Stderr, "ch-receiver listening on %s\n", addr)
	if err := http.ListenAndServe(addr, mux); err != nil {
		panic(err)
	}
}
