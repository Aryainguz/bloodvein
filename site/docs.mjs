// Renders ../docs/*.md, the single source of the documentation, to static pages at /docs/<name>/.
// vite.config.ts runs this first and builds the result like any other page.
import fs from 'node:fs';
import path from 'node:path';
import { Marked } from 'marked';

const SITE = import.meta.dirname;
const ROOT = path.dirname(SITE);
const URL = 'https://aryainguz.github.io/chvein/';
const REPO = 'https://github.com/Aryainguz/chvein';

const NAV = [
  ['Start', ['getting-started']],
  ['Use', ['redaction', 'formats', 'filtering', 'configuration']],
  ['Run', ['delivery', 'security', 'operations']],
  ['Measure', ['benchmarks']],
];
const ORDER = NAV.flatMap(([, names]) => names);

const escape = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
// GitHub's rule, so that the same #anchor works there and here.
const slug = (text) => text.toLowerCase().replace(/[^\p{L}\p{N} _-]/gu, '').replace(/ /g, '-');

/** Turn a link in docs/NAME.md into one that works on the site. Fails on links to nothing. */
function resolveLink(href, name, anchors) {
  if (/^(https?:|mailto:)/.test(href)) return href;
  const [file, hash] = href.split('#');
  const target = file ? path.join(ROOT, 'docs', file) : path.join(ROOT, 'docs', `${name}.md`);
  if (!fs.existsSync(target)) throw new Error(`docs/${name}.md links to ${href}, which does not exist`);
  const page = path.dirname(target) === path.join(ROOT, 'docs') && target.endsWith('.md') ? path.basename(target, '.md') : '';
  if (!page) return `${REPO}/${fs.statSync(target).isDirectory() ? 'tree' : 'blob'}/main/${path.relative(ROOT, target)}`;
  if (!ORDER.includes(page)) throw new Error(`docs/${page}.md is missing from NAV in site/docs.mjs`);
  if (hash && !anchors[page].has(hash)) throw new Error(`docs/${name}.md links to ${href}, but there is no such heading`);
  return (page === name ? '' : `/chvein/docs/${page}/`) + (hash ? `#${hash}` : '');
}

function render(name, source, anchors) {
  const headings = [];
  const marked = new Marked({
    renderer: {
      heading({ tokens, depth }) {
        const html = this.parser.parseInline(tokens);
        const text = tokens.map((t) => t.text ?? t.raw).join('');
        const id = slug(text);
        if (depth === 1) return `<h1>${html}</h1>\n`;
        headings.push({ id, html: html.replace(/<\/?a[^>]*>/g, ''), depth });
        return `<h${depth} id="${id}"><a class="anchor" href="#${id}">${html}</a></h${depth}>\n`;
      },
      link({ href, tokens }) {
        return `<a href="${escape(resolveLink(href, name, anchors))}">${this.parser.parseInline(tokens)}</a>`;
      },
      table(token) {
        const row = (cells, tag) => `<tr>${cells.map((c) => `<${tag}${c.align ? ` class="${c.align}"` : ''}>${this.parser.parseInline(c.tokens)}</${tag}>`).join('')}</tr>`;
        const head = token.header.some((c) => c.text) ? `<thead>${row(token.header, 'th')}</thead>` : '';
        // Focusable, so that a table wider than the screen can be scrolled with the keyboard.
        return `<div class="table" tabindex="0" role="region" aria-label="Table">
<table>${head}<tbody>${token.rows.map((r) => row(r, 'td')).join('\n')}</tbody></table></div>\n`;
      },
      code: ({ text }) => `<pre tabindex="0"><code>${escape(text)}</code></pre>\n`,
    },
  });
  return { body: marked.parse(source), headings };
}

function page({ name, title, description, body, headings, titles }) {
  const nav = NAV.map(([group, names]) => `<p>${group}</p><ul>${names.map((n) =>
    `<li><a href="/chvein/docs/${n}/"${n === name ? ' aria-current="page"' : ''}>${titles[n]}</a></li>`).join('')}</ul>`).join('');
  const toc = headings.filter((h) => h.depth === 2).map((h) => `<li><a href="#${h.id}">${h.html}</a></li>`).join('');
  const at = ORDER.indexOf(name);
  const step = (n, label, rel) => (n ? `<a rel="${rel}" href="/chvein/docs/${n}/"><small>${label}</small>${titles[n]}</a>` : '<span></span>');
  const head = fs.readFileSync(path.join(SITE, 'index.html'), 'utf8');
  const fonts = head.match(/ *<link rel="preconnect"[\s\S]*?rel="stylesheet" \/>/)[0];
  return `<!doctype html>
<!-- Generated from docs/${name}.md by site/docs.mjs. -->
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>${title} | chvein</title>
    <meta name="description" content="${escape(description)}" />
    <meta name="theme-color" content="#111111" />
    <link rel="canonical" href="${URL}docs/${name}/" />
    <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
    <meta property="og:type" content="article" />
    <meta property="og:title" content="${title} | chvein" />
    <meta property="og:description" content="${escape(description)}" />
    <meta property="og:image" content="${URL}og-image.png" />
${fonts}
    <link rel="stylesheet" href="/src/styles/theme.css" />
    <link rel="stylesheet" href="/src/styles/docs.css" />
  </head>
  <body>
    <a class="skip" href="#content">Skip to content</a>
    <header class="nav"><div class="wrap">
      <a class="brand" href="/chvein/"><img src="/favicon.svg" alt="" width="24" height="24" />chvein</a>
      <nav aria-label="Main"><a href="/chvein/#benchmarks">Benchmarks</a><a href="/chvein/docs/getting-started/" aria-current="true">Docs</a><a href="${REPO}">GitHub</a></nav>
    </div></header>
    <div class="wrap docs">
      <nav class="side" aria-label="Documentation">${nav}</nav>
      <details class="side-small"><summary>Documentation: ${title}</summary><nav aria-label="Documentation, small screens">${nav}</nav></details>
      <main id="content">
        <article>
${body}
        </article>
        <nav class="steps" aria-label="Previous and next page">${step(ORDER[at - 1], 'Previous', 'prev')}${step(ORDER[at + 1], 'Next', 'next')}</nav>
        <p class="edit"><a href="${REPO}/edit/main/docs/${name}.md">Edit this page on GitHub</a></p>
      </main>
      <nav class="toc" aria-label="On this page"><p>On this page</p><ul>${toc}</ul></nav>
    </div>
  </body>
</html>
`;
}

export function buildDocs() {
  const files = fs.readdirSync(path.join(ROOT, 'docs')).filter((f) => f.endsWith('.md')).map((f) => path.basename(f, '.md'));
  const unlisted = files.filter((f) => !ORDER.includes(f));
  if (unlisted.length) throw new Error(`docs/${unlisted[0]}.md is missing from NAV in site/docs.mjs`);
  const sources = Object.fromEntries(ORDER.map((n) => [n, fs.readFileSync(path.join(ROOT, 'docs', `${n}.md`), 'utf8')]));
  const titles = Object.fromEntries(ORDER.map((n) => [n, sources[n].match(/^# (.+)$/m)[1]]));
  const anchors = Object.fromEntries(ORDER.map((n) => [n, new Set([...sources[n].matchAll(/^#{2,} (.+)$/gm)].map((m) => slug(m[1])))]));
  const input = { main: path.join(SITE, 'index.html') };

  fs.rmSync(path.join(SITE, 'docs'), { recursive: true, force: true });
  for (const name of ORDER) {
    const { body, headings } = render(name, sources[name], anchors);
    const description = body.match(/<p>([\s\S]*?)<\/p>/)[1].replace(/<[^>]+>/g, '').replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, '&');
    const file = path.join(SITE, 'docs', name, 'index.html');
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, page({ name, title: titles[name], description, body, headings, titles }));
    input[`docs-${name}`] = file;
  }
  // /docs/ itself has no content of its own.
  const index = path.join(SITE, 'docs', 'index.html');
  fs.writeFileSync(index, `<!doctype html>
<html lang="en"><head><meta charset="UTF-8" /><title>Documentation | chvein</title>
<link rel="canonical" href="${URL}docs/getting-started/" /><meta http-equiv="refresh" content="0; url=getting-started/" /></head>
<body><a href="getting-started/">Getting started</a></body></html>
`);
  input.docs = index;
  const urls = ['', ...ORDER.map((n) => `docs/${n}/`)].map((u) => `  <url><loc>${URL}${u}</loc></url>`).join('\n');
  fs.writeFileSync(path.join(SITE, 'public', 'sitemap.xml'),
    `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`);
  return input;
}
