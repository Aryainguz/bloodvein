import { useState } from 'react';
import { Benchmarks } from './components/Benchmarks';
import { BrandMark } from './components/BrandMark';
import { HEADLINE } from './data/benchmarks.generated';

const REPO = 'https://github.com/Aryainguz/chvein';
const doc = (page: string) => `/chvein/docs/${page}/`;

const QUICKSTART = {
  demo: {
    label: 'Demo',
    text: 'Starts ClickHouse with the HyperDX UI, chvein, and an app that sends OpenTelemetry logs. Needs only Docker.',
    code: `git clone ${REPO}.git && cd chvein
docker compose -f deploy/docker-compose.yml up

# then open http://localhost:8080`,
  },
  otel: {
    label: 'OpenTelemetry SDK',
    text: 'Start the gateway and point any OpenTelemetry SDK at it. Logs only, over HTTP.',
    code: `chvein serve --create-table --endpoint http://127.0.0.1:8123

# in the environment of your application
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318
export OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf`,
  },
  pipe: {
    label: 'Program output',
    text: 'JSON lines from pino, structlog, zap, logback and others need no settings. --raw-text keeps other lines too.',
    code: 'my-app 2>&1 | chvein ship - --create-table --raw-text',
  },
  files: {
    label: 'Log files',
    text: 'Follows files through rotation, and continues where it stopped after a restart.',
    code: "chvein serve --tail '/var/log/my-app/*.log' --checkpoint state.json",
  },
};

const FEATURES = [
  ['Masks secrets by default', 'Passwords, tokens, API keys and e-mail addresses are replaced before a log is queued, sent or written to disk. Add names, exempt names, or turn it off.', 'redaction', 'What is masked, and what is not'],
  ['Reads what you already have', 'OTLP/HTTP in protobuf and JSON, JSON lines from common loggers, Docker and Kubernetes container logs, plain text.', 'formats', 'Formats and field mapping'],
  ['Drops noise early', 'Filter by severity, status, latency or pattern, so that health checks cost neither network nor storage.', 'filtering', 'Filtering'],
  ['Survives an outage', 'Retries for as long as ClickHouse is down, slows senders down when its queue is full, and keeps what ClickHouse refuses in a directory you can replay.', 'delivery', 'What can still be lost'],
  ['Fits existing tables', 'Writes the same 16-column otel_logs table as the OpenTelemetry Collector. HyperDX, Grafana and your queries keep working.', 'formats', 'Table layouts'],
  ['Tells you how it is doing', 'Prometheus metrics, health endpoints, JSON logs, and a command that prints the configuration in effect.', 'operations', 'Operations'],
];

const LIMITS = [
  ['The compiler is pre-alpha', 'Blood is at version 0.0.28. chvein has unit, fuzz and live ClickHouse tests, but no known production use. Treat it as an experiment.'],
  ['The queue is in memory', 'A 200 response means accepted, not stored. A crash loses what was queued.'],
  ['No TLS', 'Put a proxy next to it. The repository has a ready one for ClickHouse Cloud.'],
  ['Logs only, over HTTP only', 'No gRPC, traces, metrics or other destinations. If you need those, use the OpenTelemetry Collector or Vector.'],
  ['Linux only', 'x86_64 and arm64. On macOS and Windows, use Docker.'],
];

function Quickstart() {
  const [tab, setTab] = useState<keyof typeof QUICKSTART>('demo');
  const { text, code } = QUICKSTART[tab];
  return (
    <>
      <div className="choice" role="group" aria-label="Way to start">
        {Object.entries(QUICKSTART).map(([key, q]) => (
          <button key={key} type="button" aria-pressed={key === tab} onClick={() => setTab(key as keyof typeof QUICKSTART)}>{q.label}</button>
        ))}
      </div>
      <p className="muted">{text}</p>
      <pre tabIndex={0}><code>{code}</code></pre>
    </>
  );
}

export function App() {
  const { chvein, otel, cpu, memory, size } = HEADLINE;
  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <header className="nav"><div className="wrap">
        <a className="brand" href="/chvein/"><BrandMark />chvein</a>
        <nav aria-label="Main"><a href="#benchmarks">Benchmarks</a><a href={doc('getting-started')}>Docs</a><a href={REPO}>GitHub</a></nav>
      </div></header>

      <main id="main">
        <section className="hero"><div className="wrap split">
          <div>
            <p className="eyebrow">What can a pre-alpha language do against the OpenTelemetry Collector?</p>
            <h1>Stupidly fast log gateway for ClickHouse, written in <em>Blood</em></h1>
            <p className="lead"><strong>{cpu} CPU and {memory} memory</strong> than the OpenTelemetry Collector on {size} logs, while masking secrets. chvein receives OpenTelemetry logs or reads log files, and is one binary of {chvein.binMib.toFixed(1)} MiB. Rerun the benchmark with one command.</p>
            <p className="actions"><a className="button" href="#quickstart">Try the demo</a><a className="button plain" href={doc('getting-started')}>Read the docs</a></p>
          </div>
          <figure className="example">
            <figcaption>What an application logs</figcaption>
            <pre tabIndex={0}><code>{`{"level":"error",
 "msg":"checkout failed for `}<del>alice@example.com</del>{`",
 "auth":"Bearer `}<del>abc123xyz</del>{`",
 "db_password":"`}<del>hunter2</del>{`",
 "status":502}`}</code></pre>
            <figcaption>What reaches ClickHouse</figcaption>
            <pre tabIndex={0}><code>{`SeverityText   ERROR
Body           checkout failed for `}<ins>[REDACTED]</ins>{`
LogAttributes  auth         Bearer `}<ins>[REDACTED]</ins>{`
               db_password  `}<ins>[REDACTED]</ins>{`
               http.response.status_code  502`}</code></pre>
          </figure>
        </div></section>

        <section id="benchmarks"><div className="wrap">
          <h2>{size} logs into ClickHouse</h2>
          <div className="headline">
            <p><strong>{cpu}</strong> CPU than the OpenTelemetry Collector<span className="muted">{chvein.cpuSec.toFixed(2)} s against {otel.cpuSec.toFixed(2)} s</span></p>
            <p><strong>{memory}</strong> memory at the peak<span className="muted">{Math.round(chvein.peakRssMib)} MiB against {Math.round(otel.peakRssMib).toLocaleString('en')} MiB</span></p>
            <p><strong>Masking on</strong> in chvein, off in the Collector<span className="muted">Every run is checked with SELECT count()</span></p>
          </div>
          <Benchmarks />
          <div className="split rerun">
            <div>
              <h3>Do not take our word for it</h3>
              <p className="muted">This compiles chvein and compares it with the Collector and Vector on your machine. It needs only Docker, and takes about a minute after the first build.</p>
            </div>
            <pre tabIndex={0}><code>docker compose -f bench/compose.yml run --rm --build quick</code></pre>
          </div>
          <p className="muted">These are synthetic logs on one machine, and "Go" and "Rust" are two small shippers written for this comparison, not a verdict on the languages. <a href={`${doc('benchmarks')}#read-this-before-you-quote-a-number`}>Read the caveats</a> before you quote a number.</p>
        </div></section>

        <section><div className="wrap">
          <h2>How it works</h2>
          <ol className="flow">
            <li><b>Receive</b>OTLP/HTTP on port 4318, files, or a pipe</li>
            <li><b>Mask</b>Secrets and e-mail addresses, before anything else sees them</li>
            <li><b>Filter</b>By severity, status, latency or pattern</li>
            <li><b>Encode</b>Straight to ClickHouse's binary row format, on every core</li>
            <li><b>Insert</b>In compressed batches, once a second or when full</li>
          </ol>
          <div className="cards">
            {FEATURES.map(([title, text, page, link]) => (
              <article key={title}><h3>{title}</h3><p>{text}</p><a href={doc(page)}>{link}</a></article>
            ))}
          </div>
        </div></section>

        <section id="quickstart"><div className="wrap">
          <h2>Quickstart</h2>
          <Quickstart />
          <p className="muted">Binaries, checksums, a container image and building from source are in <a href={doc('getting-started')}>Getting started</a>.</p>
        </div></section>

        <section id="limits"><div className="wrap">
          <h2>Know the limits</h2>
          <dl className="limits">
            {LIMITS.map(([title, text]) => <div key={title}><dt>{title}</dt><dd>{text}</dd></div>)}
          </dl>
        </div></section>
      </main>

      <footer><div className="wrap">
        <p>MIT licensed, built by Aryan Inguz. Not affiliated with ClickHouse, Inc. or HyperDX.</p>
        <nav aria-label="Footer"><a href={doc('getting-started')}>Documentation</a><a href={`${REPO}/releases`}>Releases</a><a href={`${REPO}/blob/main/CHANGELOG.md`}>Changelog</a><a href="https://blood-lang.org">Blood</a></nav>
      </div></footer>
    </>
  );
}
