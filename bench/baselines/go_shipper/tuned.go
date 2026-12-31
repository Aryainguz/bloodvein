//go:build tuned

package main

import (
	"io"

	"github.com/goccy/go-json"
	"github.com/klauspost/compress/gzip"
)

// go build -tags tuned: the same program with a faster JSON codec and gzip.
func unmarshal(line []byte, v *RawLog) error { return json.Unmarshal(line, v) }

func newEncoder(w io.Writer) *json.Encoder { return json.NewEncoder(w) }

func newGzip(w io.Writer) io.WriteCloser {
	gz, err := gzip.NewWriterLevel(w, 6)
	if err != nil {
		die("gzip: %v", err)
	}
	return gz
}
