# Secrets and personal data

chvein replaces passwords, tokens, API keys and e-mail addresses with `[REDACTED]` before a log leaves the process. **This is on by default**, for every command that reads logs, and needs no configuration.

It is pattern matching. It catches the common ways credentials end up in logs, not every secret. Read [What is not covered](#what-is-not-covered) before you rely on it.

```text
in:  checkout failed for alice@example.com, Authorization: Bearer abc123xyz
out: checkout failed for [REDACTED], Authorization: Bearer [REDACTED]
```

## Where it happens

```text
receive -> parse -> MASK -> filter -> batch -> ClickHouse
                                             or dead-letter directory
```

- ClickHouse never sees the original text, and neither does the [dead-letter directory](delivery.md#dead-letter-directory): batches are encoded after masking, and malformed lines saved as `malformed-*.rejected` are masked as plain text.
- Filters see the masked text. `--include 'alice@corp.io'` matches nothing while e-mail masking is on.
- The original is not kept anywhere. Masking cannot be undone.

What is checked is the same for OTLP, files and pipes:

| Part of a record | Scanned as text | Checked by key name |
|---|---|---|
| Body | yes | |
| Path (`url.path`) | yes | |
| Resource, scope and log attribute values | yes | yes |
| Service name in JSON lines, trace and span IDs, severity, OTLP event name, attribute **names** | no | no |

"By key name" means that the attribute `db.password` is masked whatever its value looks like.

OTLP values and fields of JSON lines can be nested. Keys are checked at every depth, so in an attribute `request` with the value `{"user": {"password": "x", "id": 7}}` only the password is masked. A list or map directly under a secret name is masked as a whole. Counts stay readable: a number under a plural name, such as `input_tokens: 12`, is kept.

## Turn it off, or change it

| You want | Do this |
|---|---|
| No masking at all | `--no-redact` |
| No masking of one kind | `[redact]` with `emails = false`, `bearer_tokens = false` or `api_keys = false` |
| More names masked | `extra_keys = ["employee_id", "iban"]` |
| A name left alone | `allow_keys = ["csrf_token"]` |
| Another placeholder | `replacement = "***"` |

There are no environment variables for masking, so that a stray variable cannot turn it off. `chvein check-config` prints the settings in effect.

What masking costs is in the [benchmarks](benchmarks.md): the tables have a row for `chvein serve` with and without it.

## Settings

Under `[redact]` in the TOML file:

| Key | Default | Effect |
|---|---|---|
| `emails` | `true` | E-mail addresses anywhere in text; whole value of attributes named `email` or `*_email` |
| `bearer_tokens` | `true` | `Bearer` and `Basic` credentials, JWTs, values of `authorization` and `cookie` headers |
| `api_keys` | `true` | Values of secret-named keys (list below), known key formats, passwords in URLs |
| `replacement` | `"[REDACTED]"` | Text put in place of a secret |
| `extra_keys` | `[]` | More key names whose value is always masked |
| `allow_keys` | `[]` | Key names whose value is never masked or scanned |

`--no-redact` turns everything off, including `extra_keys`.

```toml
[redact]
extra_keys = ["employee_id", "iban"]
allow_keys = ["csrf_token"]
```

- `extra_keys` match the last words of a key: `employee_id` also matches `hr.employee-id` and `employeeId`. They work even when the three switches are off.
- `allow_keys` must name the whole key: `csrf_token` also matches `csrfToken`, but not `old_csrf_token`. Allowing `token` does not allow `access_token`. They win over every other rule.
- Case and the separators `_`, `-` and `.` never matter. Both lists apply to attributes and to `key=value`, `key: value` and JSON inside text, for NDJSON and OTLP.

## Match rules

### Secret-named keys

A key is judged by its **last words**, so `token_type`, `k8s.secret.name` and `password_policy` stay readable. A trailing number, plural `s`, or one of `value`, `hash`, `old`, `new`, `current`, `confirm`, `confirmation` is ignored first.

| Setting | Names |
|---|---|
| `api_keys` | `password`, `passwd`, `passphrase`, `passcode`, `pwd`, `cvv`, `token`, `secret`, `credential`, `api_key`, `access_key`, `secret_key`, `private_key`; also glued to a prefix, as in `PGPASSWORD` |
| `api_keys` | `ssn`, `social_security_number`, `cvc`, `jwt`, `card_number`, `credit_card`, `db_pass`, `user_pass`, `smtp_pass`, `mysql_pass`, `encryption_key`, `signing_key`, `master_key`, `account_key`, `auth_key`, `amz_signature`, `goog_signature`; as whole words |
| `bearer_tokens` | `authorization`, `cookie` |
| `emails` | `email`, `email_address` (attributes only; in text the address itself is matched) |

In text the value may be bare, quoted, or JSON that was escaped into a string. A quoted value is masked up to its closing quote, or to the end of the text if the quote never closes. A bare value ends at a space, a quote or one of `, ; & } ]`.

Left alone even under such a key:

- `true`, `false`, `null`, `none`, `nil` and empty values
- all-digit values of plural keys: `input_tokens=512`
- one lower-case word of under 20 characters after a bare `token:`, `secret:`, `credential:`, `authorization:` or `cookie:` and a space, because that is usually prose: `unexpected token: identifier`
- `pwd=/some/path`

### Known formats (`api_keys`)

These must start at a word boundary, so `risk-assessment-service` is not an `sk-` key.

| Format | Condition |
|---|---|
| `sk-...` | at least 12 characters and random-looking: 12 letters and digits in a row including a digit, or 40 characters including a digit |
| `sk_live_`, `sk_test_`, `rk_live_`, `rk_test_` | at least 5 more characters |
| `ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_`, `github_pat_`, `glpat-` | at least 12 more characters |
| `xoxb-`, `xoxp-` and other `xox?-` | at least 8 more characters |
| `AIza...` | at least 20 more characters |
| `AKIA...`, `ASIA...` | exactly 16 more upper-case letters or digits |
| `scheme://user:password@host` | the password; also the user name if it is an e-mail address |

Except for `sk-`, `AKIA` and `ASIA`, fewer than 16 more characters must include a digit.

### Authentication (`bearer_tokens`)

- `Bearer <token>` in any case, if the token has 6 or more characters with a digit, inner capital or `=` padding, or 8 or more characters and is not a word such as `authentication`.
- `Basic <base64>` in any case, if it has 8 or more characters with a digit, inner capital or padding.
- JWTs: `eyJ...` followed by `.payload` and, normally, `.signature`.

The scheme name stays: `Authorization: Bearer [REDACTED]`.

### E-mail addresses (`emails`)

`local@domain.tld` with a dotted domain and an alphabetic last label of two or more letters. Versions (`express@4.18.2`), files (`icon@2x.png`), `git@host` and logins in URLs (`ssh://deploy@host.example.com`) are left alone.

## Before and after

These rows are unit tests in `pkg/pipe/redact_tests.blood`, which has more of them.

| Input | Stored |
|---|---|
| `login password=hunter2 ok` | `login password=[REDACTED] ok` |
| `{"password":"x"}` | `{"password":"[REDACTED]"}` |
| `body={\"password\":\"x\",\"n\":1}` | `body={\"password\":\"[REDACTED]\",\"n\":1}` |
| `AWS_SECRET_ACCESS_KEY=abc/def+1` | `AWS_SECRET_ACCESS_KEY=[REDACTED]` |
| `GET /cb?access_token=abc&x=1` | `GET /cb?access_token=[REDACTED]&x=1` |
| `Authorization: Bearer abc` | `Authorization: Bearer [REDACTED]` |
| `Cookie: sid=abc; theme=dark status=200` | `Cookie: [REDACTED] status=200` |
| `id AKIAIOSFODNN7EXAMPLE.` | `id [REDACTED].` |
| `openai sk-1234567890abcdef` | `openai [REDACTED]` |
| `jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2ln end` | `jwt [REDACTED] end` |
| `dsn postgres://app:pw@db:5432/x` | `dsn postgres://app:[REDACTED]@db:5432/x` |
| `from alice@corp.io, bob@163.com.` | `from [REDACTED], [REDACTED].` |
| `input_tokens=512 output_tokens=128` | unchanged |
| `k8s.secret.name=app-tls` | unchanged |
| `risk-assessment-service` | unchanged |
| `installed express@4.18.2` | unchanged |
| `unexpected token: identifier` | unchanged |

## What is not covered

- A secret with no telling key name, prefix or format: `login with hunter2`, a bare hex string.
- Keys separated from the value by a space or markup: `--password x`, `IDENTIFIED BY 'x'`, `<password>x</password>`, `api key: x`.
- The rest of an unquoted value after a space, quote or `, ; & } ]`: `password=a,b` becomes `password=[REDACTED],b`.
- Arrays and objects under a secret key in text: `"tokens":["x"]`. Keys inside an object are checked one by one.
- The prose, count and literal exceptions listed above.
- `session.id`, `sig=`, and percent- or base64-encoded secrets.
- Card numbers, government IDs, phone numbers, names and IP addresses without a telling key. PEM private key blocks.
- The end of a URL password that contains both `@` and `/`, and the part of an e-mail address before an apostrophe (`o'brien@example.com`).
- Addresses without a dotted domain (`root@localhost`) or with non-ASCII letters next to the `@`.

Use `extra_keys` for names specific to your systems, and keep secrets out of logs at the source where you can.
