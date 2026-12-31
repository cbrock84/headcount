#!/usr/bin/env python3
"""Generate the skill directory: one page per skill and per department, under docs/skills/.

The repository is easy to read for someone already inside it and invisible to someone searching
for "how do I run a variance analysis with an AI assistant". A README table row cannot be linked
to, ranked, or quoted by an answer engine. A page per skill can, so each skill gets one: what it
does, when it loads, how to add it to each tool, the outside sources it checks against, and the
skill text itself.

Everything on every page is read from the tree, the same contract as the README and the org chart:

  python3 scripts/build-site.py           regenerate
  python3 scripts/build-site.py --check   fail if any page is stale, missing, or left over (CI)

Outputs, all generated and none hand-edited:

  docs/skills/index.html                        every department and skill, with a filter box
  docs/skills/<department>/index.html           one department
  docs/skills/<department>/<skill>/index.html   one skill
  docs/assets/site.css                          the one stylesheet they share
  docs/llms.txt                                 the catalog as plain links, for language models
  docs/sitemap.xml                              every page address

SITE is the one place the public address lives. Pages link to each other relatively, so moving the
site to another domain changes only the canonical links, the sitemap and llms.txt.
"""
import glob
import html
import importlib.util
import json
import os
import re
import sys
import textwrap
import tomllib

SITE = "https://cbrock84.github.io/headcount"
REPO = "cbrock84/headcount"
BLOB = f"https://github.com/{REPO}/blob/main"
RAW = f"https://raw.githubusercontent.com/{REPO}/main"
OUT = "docs/skills"
CSS = "docs/assets/site.css"
LLMS = "docs/llms.txt"
SITEMAP = "docs/sitemap.xml"

_here = os.path.dirname(os.path.abspath(__file__))
# META lives in build-readme.py, which is not importable under that filename. Read it out rather
# than keep a second copy that can disagree, as build-org-chart.py does.
_src = open(os.path.join(_here, "build-readme.py"), encoding="utf-8").read()
META = eval(re.search(r"^META = (\{.*?^\})", _src, re.S | re.M).group(1))
REVIEWER = eval(re.search(r"^REVIEWER = (\{.*?\})", _src, re.M).group(1))


def esc(text):
    return html.escape(text, quote=True)


# ── Markdown ──────────────────────────────────────────────────────────────────
# A SKILL.md uses a small, regular subset of Markdown: headings, paragraphs, lists, block quotes,
# fenced code, the occasional table. Rendering that subset here keeps the build on the standard
# library, like every other script in this directory, so CI installs nothing to check it.

ITEM = re.compile(r"^(\s*)([-*]|\d+\.)\s+(.*)$")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
RULE = re.compile(r"^\s*(?:-{3,}|\*{3,})\s*$")
COMMENT = re.compile(r"^\s*<!--.*-->\s*$")


def inline(text):
    """Inline Markdown to HTML. Code spans are lifted out first so nothing inside one is styled."""
    spans = []

    def stash(match):
        spans.append(f"<code>{esc(match.group(1))}</code>")
        return f"\x00{len(spans) - 1}\x00"

    text = re.sub(r"`([^`]+)`", stash, text)
    text = esc(text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*(?=\S)([^*]+?)(?<=\S)\*(?![\w*])", r"<em>\1</em>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))], text)


def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _starts_block(line):
    return bool(HEADING.match(line) or RULE.match(line) or line.lstrip().startswith("```")
                or line.startswith(">") or line.startswith("|") or COMMENT.match(line)
                or re.match(r"^\s*[-*]\s+\S", line))


def _list(lines, i):
    base = _indent(lines[i])
    ordered = ITEM.match(lines[i]).group(2)[0].isdigit()
    items = []
    while i < len(lines):
        line = lines[i]
        match = ITEM.match(line)
        if match and len(match.group(1)) == base and match.group(2)[0].isdigit() == ordered:
            items.append([match.group(3)])
        elif not line.strip():
            j = i
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j == len(lines):
                break
            nxt = ITEM.match(lines[j])
            same = nxt and len(nxt.group(1)) == base and nxt.group(2)[0].isdigit() == ordered
            if not (same or _indent(lines[j]) > base):
                break
            items[-1].append("")
        elif _indent(line) > base:
            items[-1].append(line)
        elif not _starts_block(line) and not match:
            items[-1].append(" " * (base + 2) + line)  # a wrapped line written flush left
        else:
            break
        i += 1
    out = []
    for item in items:
        body = item[0] + "\n" + textwrap.dedent("\n".join(item[1:]))
        rendered = markdown(body.strip("\n"))
        if rendered.count("<p>") == 1 and rendered.startswith("<p>"):
            rendered = rendered.replace("<p>", "", 1).replace("</p>", "", 1)
        out.append(f"<li>{rendered}</li>")
    tag = "ol" if ordered else "ul"
    return f"<{tag}>\n" + "\n".join(out) + f"\n</{tag}>", i


def _table(rows):
    cells = [[c.strip() for c in row.strip().strip("|").split("|")] for row in rows]
    head, body = cells[0], cells[1:]
    if body and all(re.fullmatch(r":?-+:?", c) for c in body[0]):
        body = body[1:]
    out = ["<table>", "<thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr></thead>",
           "<tbody>"]
    out += ["<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>" for row in body]
    return "\n".join(out + ["</tbody>", "</table>"])


def markdown(text, shift=0):
    """Block Markdown to HTML. `shift` demotes headings so a document's `##` can sit under a page's
    own `<h1>` and `<h2>` without skipping or repeating a level."""
    lines = text.split("\n")
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or COMMENT.match(line):
            i += 1
        elif line.lstrip().startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].lstrip().startswith("```"):
                j += 1
            out.append("<pre><code>" + esc("\n".join(lines[i + 1:j])) + "</code></pre>")
            i = j + 1
        elif HEADING.match(line):
            marks, title = HEADING.match(line).groups()
            level = min(6, len(marks) + shift)
            out.append(f"<h{level}>{inline(title)}</h{level}>")
            i += 1
        elif RULE.match(line):
            out.append("<hr>")
            i += 1
        elif line.startswith(">"):
            j = i
            while j < len(lines) and lines[j].startswith(">"):
                j += 1
            inner = "\n".join(re.sub(r"^> ?", "", quoted) for quoted in lines[i:j])
            out.append("<blockquote>\n" + markdown(inner, shift) + "\n</blockquote>")
            i = j
        elif line.startswith("|"):
            j = i
            while j < len(lines) and lines[j].startswith("|"):
                j += 1
            out.append(_table(lines[i:j]))
            i = j
        elif ITEM.match(line):
            rendered, i = _list(lines, i)
            out.append(rendered)
        else:
            j = i + 1
            while j < len(lines) and lines[j].strip() and not _starts_block(lines[j]):
                j += 1
            out.append("<p>" + inline(" ".join(part.strip() for part in lines[i:j])) + "</p>")
            i = j
    return "\n".join(out)


# ── The tree ──────────────────────────────────────────────────────────────────

def first_sentence(desc, limit=180):
    """The description's opening claim, before the 'Use this to ...' trigger list."""
    cut = re.split(r"(?:\.\s+)(?:Also )?[Uu]se (?:this|it)\b", desc)[0].rstrip(" .,—-")
    if len(cut) < 40:
        cut = desc.rstrip(" .")
    return cut[: limit - 1].rstrip() + "…" if len(cut) > limit else cut


def _sources():
    """Catalog entries by the `department:skill` they serve, in catalog order."""
    by_skill = {}
    for path in sorted(glob.glob("sources/*.toml")):
        with open(path, "rb") as handle:
            for entry in tomllib.load(handle).get("source", []):
                for ref in entry.get("skills", []):
                    by_skill.setdefault(ref, []).append(entry)
    return by_skill


def _listings():
    with open("listings/chatgpt.toml", "rb") as handle:
        return tomllib.load(handle).get("listing", {})


def _claude_listings():
    """The Claude plugin directory listing for each department, and the skills it leaves out."""
    spec = importlib.util.spec_from_file_location(
        "build_claude_directory", os.path.join(_here, "build-claude-directory.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    by_dept = {dept: (bundle["title"], module.LISTING_URL.format(bundle["directory_id"]))
               for bundle in module.BUNDLES.values() for dept in bundle["departments"]}
    return by_dept, module.EXCLUDED_SKILLS


def collect():
    sources, listings = _sources(), _listings()
    claude, claude_excluded = _claude_listings()
    found = sorted((os.path.basename(os.path.dirname(os.path.dirname(m)))
                    for m in glob.glob("plugins/*/.claude-plugin/plugin.json")),
                   key=lambda d: META[d][0])
    depts = []
    for slug in found:
        manifest = json.load(open(f"plugins/{slug}/.claude-plugin/plugin.json", encoding="utf-8"))
        skills = []
        for path in sorted(glob.glob(f"plugins/{slug}/skills/*/SKILL.md")):
            text = open(path, encoding="utf-8").read()
            front, body = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S).groups()
            desc = re.search(r"^description:\s*(.*)$", front, re.M).group(1).strip()
            name = os.path.basename(os.path.dirname(path))
            title = re.search(r"^#\s+(.*)$", body, re.M)
            skills.append({
                "name": name,
                "title": title.group(1).strip() if title else name.replace("-", " ").capitalize(),
                "desc": desc,
                "summary": first_sentence(desc),
                # The page prints the title itself, so the document's own `# Title` line is dropped.
                "body": re.sub(r"^#\s+.*\n", "", body.lstrip("\n"), count=1) if title else body,
                "path": path,
                "dir": os.path.dirname(path),
                "sources": sources.get(f"{slug}:{name}", []),
                "in_claude": name not in claude_excluded,
            })
        listing = listings.get(slug, {})
        depts.append({
            "slug": slug, "title": META[slug][1], "exec": META[slug][2],
            "reviewer": slug in REVIEWER, "about": manifest["description"],
            "version": manifest["version"], "skills": skills,
            "claude_name": claude[slug][0], "claude_url": claude[slug][1],
            "chatgpt_name": listing.get("display_name"),
            "chatgpt_url": listing.get("directory_url"),
        })
    return depts


# ── Pages ─────────────────────────────────────────────────────────────────────

STYLE = """/* Generated by scripts/build-site.py. Do not edit: change the script and regenerate.
   The palette is the org chart's, so the directory and the chart read as one site. */
:root {
  --ground:#0B0E14; --surface:#141A22; --surface-2:#1B222C;
  --line:#252E3A; --line-strong:#3A4553;
  --ink:#E6EDF3; --ink-2:#9FB0C3; --ink-3:#71818F;
  --accent:#D97757; --accent-soft:rgba(217,119,87,.13);
}
@media (prefers-color-scheme: light) {
  :root {
    --ground:#F6F7F9; --surface:#FFFFFF; --surface-2:#EEF1F4;
    --line:#D8DEE6; --line-strong:#B9C3CE;
    --ink:#141A21; --ink-2:#4A5866; --ink-3:#66768A;
    --accent:#B4582F; --accent-soft:rgba(194,102,63,.10);
  }
}
* { box-sizing:border-box; }
body {
  margin:0; background:var(--ground); color:var(--ink);
  font-family:"IBM Plex Sans","Helvetica Neue",Arial,sans-serif;
  font-size:16px; line-height:1.6; -webkit-font-smoothing:antialiased;
}
a { color:var(--accent); text-decoration:none; }
a:hover { text-decoration:underline; }
a:focus-visible, input:focus-visible, summary:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
code, pre, .mono { font-family:"IBM Plex Mono",ui-monospace,Menlo,monospace; }
.wrap { max-width:1080px; margin:0 auto; padding:28px 16px 72px; }
@media (min-width:720px) { .wrap { padding:40px 28px 88px; } }

.top { display:flex; flex-wrap:wrap; gap:6px 18px; align-items:baseline; font-size:14px; }
.top .brand { font-family:Archivo,"Helvetica Neue",sans-serif; font-weight:700; font-size:17px; color:var(--ink); letter-spacing:-.01em; }
.top nav { display:flex; flex-wrap:wrap; gap:4px 16px; margin-left:auto; }
.crumbs { margin:26px 0 0; font-size:13px; color:var(--ink-3); }
.crumbs a { color:var(--ink-2); }
.eyebrow { margin:26px 0 0; font-size:12px; letter-spacing:.14em; text-transform:uppercase; color:var(--ink-3); }
h1 { font-family:Archivo,"Helvetica Neue",sans-serif; font-weight:700; font-size:clamp(30px,5vw,44px); letter-spacing:-.025em; line-height:1.1; margin:10px 0 0; text-wrap:balance; }
.lede { color:var(--ink-2); font-size:18px; margin:14px 0 0; max-width:68ch; }
.facts { display:flex; flex-wrap:wrap; gap:6px 10px; margin:18px 0 0; padding:0; list-style:none; font-size:13px; color:var(--ink-2); }
.facts li { border:1px solid var(--line); border-radius:999px; padding:3px 11px; }
.facts .rev { border-color:var(--accent); color:var(--accent); }

h2 { font-family:Archivo,"Helvetica Neue",sans-serif; font-weight:700; font-size:22px; letter-spacing:-.015em; line-height:1.25; margin:44px 0 0; }
h3 { font-size:17px; font-weight:600; margin:30px 0 0; }
h4, h5, h6 { font-size:15px; font-weight:600; margin:22px 0 0; }
p { margin:12px 0 0; }
.note { color:var(--ink-3); font-size:14px; }

.panel { margin:16px 0 0; background:var(--surface); border:1px solid var(--line); border-radius:10px; padding:4px 18px 18px; }
.panel h3 { font-size:15px; margin-top:16px; }
.panel p { color:var(--ink-2); font-size:15px; }
pre { margin:10px 0 0; padding:12px 14px; background:var(--surface-2); border:1px solid var(--line); border-radius:8px; overflow-x:auto; font-size:13.5px; line-height:1.5; }
code { font-size:.9em; background:var(--surface-2); border-radius:4px; padding:1px 5px; overflow-wrap:anywhere; }
pre code { background:none; padding:0; font-size:inherit; overflow-wrap:normal; }

.prose { max-width:74ch; }
.prose h3 { font-family:Archivo,"Helvetica Neue",sans-serif; font-size:19px; font-weight:700; letter-spacing:-.01em; margin-top:34px; }
.prose ul, .prose ol { margin:10px 0 0; padding-left:22px; }
.prose li { margin-top:6px; }
.prose li > ul, .prose li > ol { margin-top:4px; }
.prose blockquote { margin:14px 0 0; padding:2px 16px 12px; border-left:3px solid var(--accent); background:var(--accent-soft); border-radius:0 8px 8px 0; }
.trigger { margin:14px 0 0; padding:0 0 0 16px; border-left:3px solid var(--line-strong); color:var(--ink-2); }
.trigger p { margin:0; }
.prose hr { border:0; border-top:1px solid var(--line); margin:30px 0 0; }
.scroll { overflow-x:auto; }
table { border-collapse:collapse; margin:14px 0 0; font-size:14.5px; }
th, td { text-align:left; vertical-align:top; padding:7px 12px; border:1px solid var(--line); }
th { background:var(--surface-2); }

.sources { margin:12px 0 0; padding:0; list-style:none; }
.sources li { padding:12px 0; border-top:1px solid var(--line); }
.sources li:first-child { border-top:0; }
.sources .by { color:var(--ink-3); font-size:13px; }
.sources p { margin:4px 0 0; color:var(--ink-2); font-size:14.5px; max-width:74ch; }

.grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(250px,1fr)); gap:12px; margin:16px 0 0; padding:0; list-style:none; }
.card { background:var(--surface); border:1px solid var(--line); border-radius:10px; padding:14px 16px; }
.card:hover { border-color:var(--line-strong); }
.card a { font-weight:600; }
.card p { margin:6px 0 0; color:var(--ink-2); font-size:14px; line-height:1.45; }
.card .meta { margin:8px 0 0; color:var(--ink-3); font-size:12px; }

.dept-head { display:flex; flex-wrap:wrap; gap:4px 12px; align-items:baseline; }
.dept-head .count { color:var(--ink-3); font-size:13px; }
#q { width:100%; max-width:520px; margin:22px 0 0; padding:11px 14px; font:inherit; color:var(--ink); background:var(--surface); border:1px solid var(--line-strong); border-radius:8px; }
#q::placeholder { color:var(--ink-3); }
#found { margin:8px 0 0; }
[hidden] { display:none !important; }
footer { margin:64px 0 0; padding:18px 0 0; border-top:1px solid var(--line); color:var(--ink-3); font-size:13px; }
"""

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wght@700'
         '&family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap">')

FILTER = """<script>
(function () {
  var box = document.getElementById('q'), found = document.getElementById('found');
  var total = document.querySelectorAll('.card').length;
  box.addEventListener('input', function () {
    var words = box.value.toLowerCase().split(/\\s+/).filter(Boolean), shown = 0;
    document.querySelectorAll('section.dept').forEach(function (dept) {
      var any = false;
      dept.querySelectorAll('.card').forEach(function (card) {
        var text = card.getAttribute('data-text');
        var hit = words.every(function (w) { return text.indexOf(w) !== -1; });
        card.hidden = !hit;
        if (hit) { any = true; shown += 1; }
      });
      dept.hidden = !any;
    });
    found.textContent = words.length ? shown + ' of ' + total + ' skills match' : '';
  });
})();
</script>"""


def page(title, description, canonical, root, crumbs, main, data):
    """One whole document. `root` is the relative path back to docs/, so the site works at any
    address; only the canonical link names the public one."""
    trail = " / ".join(f'<a href="{href}">{esc(label)}</a>' if href else esc(label)
                       for label, href in crumbs)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{canonical}">
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{SITE}/assets/social-preview.png">
<meta name="twitter:card" content="summary_large_image">
{FONTS}
<link rel="stylesheet" href="{root}assets/site.css">
<script type="application/ld+json">
{json.dumps(data, indent=1, ensure_ascii=False).replace("</", "<\\/")}
</script>
</head>
<body>
<div class="wrap">
<header class="top">
<a class="brand" href="{root}skills/">Headcount</a>
<nav>
<a href="{root}skills/">All skills</a>
<a href="{root}org-chart.html">Org chart</a>
<a href="https://github.com/{REPO}">GitHub</a>
</nav>
</header>
<p class="crumbs">{trail}</p>
<main>
{main}
</main>
<footer>
Headcount is open source under the MIT license. This page is generated from
<a href="https://github.com/{REPO}">{REPO}</a> and checked on every change, so it matches the skill
that installs.
</footer>
</div>
</body>
</html>
"""


def breadcrumbs(pairs):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": n, "name": name, "item": url}
        for n, (name, url) in enumerate(pairs, 1)]}


def install(dept, skill=None):
    """How to add this department to each tool. A department is the unit every tool installs, so a
    skill page shows its department's steps and says so."""
    slug = dept["slug"]
    parts = ['<div class="panel">']
    parts.append('<h3><a href="https://claude.ai">Claude</a></h3>')
    if skill and not skill["in_claude"]:
        parts.append("<p>This skill sets up a coding agent, so the Claude directory plugin leaves it "
                     "out. Use the Claude Code steps below.</p>")
    else:
        left_out = [s["name"] for s in dept["skills"] if not s["in_claude"]]
        without = f", except <code>{'</code>, <code>'.join(left_out)}</code>" if left_out else ""
        parts.append(f'<p><a href="{esc(dept["claude_url"])}">Add {esc(dept["claude_name"])} to '
                     f'Claude</a> from the Claude plugin directory. It includes the '
                     f'{esc(dept["title"])} department{without}.</p>')
    parts.append('<h3><a href="https://claude.com/claude-code">Claude Code</a></h3>')
    parts.append("<p>From your terminal, on version 2.1.292 or later:</p>")
    parts.append(f"<pre><code>claude plugin install {slug} --marketplace {REPO}</code></pre>")
    parts.append("<p>On an earlier version, from inside a session:</p>")
    parts.append(f"<pre><code>/plugin marketplace add {REPO}\n/plugin install {slug}@headcount</code></pre>")
    parts.append("<h3>ChatGPT and Codex</h3>")
    if dept["chatgpt_url"]:
        parts.append(f'<p><a href="{esc(dept["chatgpt_url"])}">Add {esc(dept["chatgpt_name"])} to '
                     "ChatGPT</a> from the ChatGPT plugin directory.</p>")
    else:
        parts.append("<p>This department is packaged for the ChatGPT plugin directory and not listed "
                     "there yet. Until it is, add this repository as a plugin marketplace, or copy "
                     f"<code>plugins/{slug}/skills/</code> into <code>.agents/skills/</code> in your "
                     "own project.</p>")
    parts.append('<h3><a href="https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-'
                 'copilot/plugins-finding-installing">GitHub Copilot CLI</a></h3>')
    parts.append(f"<pre><code>copilot plugin marketplace add {REPO}\ncopilot plugin install {slug}@headcount</code></pre>")
    parts.append('<h3><a href="https://cursor.com/docs/plugins">Cursor</a></h3>')
    parts.append("<p>The repository is a Cursor plugin marketplace. On a Teams or Enterprise plan, "
                 "import it under Dashboard, Plugins &amp; MCPs, New marketplace, Import from a "
                 f"repository. To try this department on one machine, copy <code>plugins/{slug}</code> "
                 "into <code>~/.cursor/plugins/local/</code> and reload the window.</p>")
    parts.append('<h3><a href="https://geminicli.com/docs/cli/skills/">Gemini CLI</a></h3>')
    if skill:
        parts.append("<p>Gemini CLI installs one skill at a time:</p>")
        parts.append(f"<pre><code>gemini skills install https://github.com/{REPO}.git --path {skill['dir']}</code></pre>")
    else:
        parts.append("<p>Gemini CLI installs one skill at a time. Each skill page below has its "
                     "command.</p>")
    if skill:
        parts.append('<h3><a href="https://github.com/vercel-labs/skills">Skills CLI</a></h3>')
        parts.append("<p>This skill on its own:</p>")
        parts.append(f"<pre><code>npx skills add {REPO} --skill {skill['name']}</code></pre>")
    parts.append('<p class="note">The department skills are identical in every tool. The Claude '
                 "directory plugins carry light wording changes and leave out the calculator scripts. "
                 "The Copilot, Cursor and Gemini "
                 "steps follow each tool's published format and have not been run end to end here.</p>")
    parts.append("</div>")
    return "\n".join(parts)


def sentence(text):
    return text if text.endswith("…") else text + "."


def card(dept, skill, href, filterable=False):
    """One skill as a tile. Only the directory page filters, so only its tiles carry the text."""
    text = esc(f"{skill['name']} {skill['title']} {skill['desc']} {dept['title']}".lower())
    attr = f' data-text="{text}"' if filterable else ""
    return (f'<li class="card"{attr}><a href="{href}">{esc(skill["title"])}</a>'
            f'<p>{esc(sentence(skill["summary"]))}</p></li>')


def skill_page(dept, skill):
    url = f"{SITE}/skills/{dept['slug']}/{skill['name']}/"
    title = f"{skill['title']}: AI skill for {dept['title']} | Headcount"
    files = sorted(os.path.relpath(os.path.join(root, f), skill["dir"])
                   for sub in ("scripts", "assets", "references")
                   for root, dirs, names in os.walk(os.path.join(skill["dir"], sub))
                   for f in names if not f.endswith(".pyc"))
    facts = [f'<li><a href="../">{esc(dept["title"])}</a></li>',
             f'<li class="mono">{esc(skill["name"])}</li>',
             f'<li>version {esc(dept["version"])}</li>', "<li>MIT license</li>"]
    if skill["sources"]:
        n = len(skill["sources"])
        facts.append(f'<li>{n} outside source{"s" if n != 1 else ""}</li>')
    main = [f'<p class="eyebrow">Skill</p>', f"<h1>{esc(skill['title'])}</h1>",
            f'<p class="lede">{esc(sentence(skill["summary"]))}</p>',
            '<ul class="facts">' + "".join(facts) + "</ul>",
            "<h2>When it loads</h2>",
            '<p class="prose">Your assistant reads this description and loads the skill when a '
            "request matches it. Nothing else is in context until then.</p>",
            f'<blockquote class="trigger prose"><p>{esc(skill["desc"])}</p></blockquote>',
            "<h2>Add it to your assistant</h2>",
            f'<p class="prose">This skill ships in the {esc(dept["title"])} department, with '
            f'{len(dept["skills"]) - 1} others.</p>',
            install(dept, skill),
            "<h2>What the skill tells the assistant</h2>",
            f'<p class="note">The full text, as it installs. <a href="{BLOB}/{skill["path"]}">View the '
            "source on GitHub</a>.</p>",
            '<div class="prose">',
            re.sub(r"(<table>.*?</table>)", r'<div class="scroll">\1</div>',
                   markdown(skill["body"], shift=1), flags=re.S),
            "</div>"]
    if files:
        main += ["<h2>Files it ships with</h2>",
                 '<p class="prose note">Loaded only when the skill calls for them.</p>',
                 '<ul class="prose">'
                 + "".join(f'<li><a class="mono" href="{BLOB}/{skill["dir"]}/{f}">{esc(f)}</a></li>'
                           for f in files) + "</ul>"]
    if skill["sources"]:
        main += ["<h2>Sources it checks against</h2>",
                 '<p class="prose note">Where a question has an outside authority, the skill points '
                 "the assistant at it instead of answering from memory.</p>", '<ul class="sources">']
        for source in skill["sources"]:
            main.append(f'<li><a href="{esc(source["url"])}">{esc(source["title"])}</a> '
                        f'<span class="by">{esc(source["publisher"])}</span>'
                        f'<p>{esc(source["authoritative_for"])}</p></li>')
        main.append("</ul>")
    others = [s for s in dept["skills"] if s is not skill]
    main += [f"<h2>More in {esc(dept['title'])}</h2>", '<ul class="grid">']
    main += [card(dept, other, f"../{other['name']}/") for other in others]
    main.append("</ul>")
    data = {"@context": "https://schema.org", "@graph": [
        {"@type": "TechArticle", "@id": url, "url": url, "headline": skill["title"],
         "name": skill["title"], "description": skill["desc"],
         "articleSection": dept["title"], "inLanguage": "en-US",
         "license": "https://opensource.org/license/mit",
         "isAccessibleForFree": True,
         "author": {"@type": "Person", "name": "Chris Brock"},
         "isPartOf": {"@type": "CollectionPage", "@id": f"{SITE}/skills/{dept['slug']}/"},
         "sameAs": f"{BLOB}/{skill['path']}"},
        breadcrumbs([("Skills", f"{SITE}/skills/"),
                     (dept["title"], f"{SITE}/skills/{dept['slug']}/"), (skill["title"], url)])]}
    crumbs = [("Skills", "../../"), (dept["title"], "../"), (skill["title"], None)]
    return page(title, sentence(skill["summary"]), url, "../../../", crumbs, "\n".join(main), data)


def dept_page(dept):
    url = f"{SITE}/skills/{dept['slug']}/"
    count = len(dept["skills"])
    title = f"{dept['title']}: {count} AI skills | Headcount"
    facts = [f"<li>{count} skills</li>", f"<li>reports to {esc(dept['exec'])}</li>",
             f'<li class="mono">{esc(dept["slug"])}</li>', f"<li>version {esc(dept['version'])}</li>"]
    if dept["reviewer"]:
        facts.append('<li class="rev">reviews other departments</li>')
    main = ['<p class="eyebrow">Department</p>', f"<h1>{esc(dept['title'])}</h1>",
            f'<p class="lede">{esc(dept["about"])}</p>',
            '<ul class="facts">' + "".join(facts) + "</ul>",
            "<h2>Skills</h2>", '<ul class="grid">']
    main += [card(dept, skill, f"{skill['name']}/") for skill in dept["skills"]]
    main += ["</ul>", "<h2>Add this department to your assistant</h2>", install(dept)]
    data = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "@id": url, "url": url, "name": f"{dept['title']} skills",
         "description": dept["about"], "inLanguage": "en-US",
         "isPartOf": {"@type": "CollectionPage", "@id": f"{SITE}/skills/"},
         "mainEntity": {"@type": "ItemList", "numberOfItems": count, "itemListElement": [
             {"@type": "ListItem", "position": n, "name": skill["title"],
              "url": f"{url}{skill['name']}/"} for n, skill in enumerate(dept["skills"], 1)]}},
        breadcrumbs([("Skills", f"{SITE}/skills/"), (dept["title"], url)])]}
    crumbs = [("Skills", "../"), (dept["title"], None)]
    return page(title, dept["about"], url, "../../", crumbs, "\n".join(main), data)


def index_page(depts):
    url = f"{SITE}/skills/"
    total = sum(len(d["skills"]) for d in depts)
    lede = (f"{total} skills in {len(depts)} departments, for Claude, Claude Code, ChatGPT, Codex, GitHub "
            "Copilot CLI, Cursor and Gemini CLI. Free and open source. Each one loads only when a "
            "request calls for it.")
    main = ['<p class="eyebrow">Skill directory</p>',
            "<h1>Every Headcount skill, by department</h1>", f'<p class="lede">{lede}</p>',
            '<input id="q" type="search" placeholder="Filter skills, for example: forecast, '
            'onboarding, incident" aria-label="Filter skills" autocomplete="off">',
            '<p id="found" class="note" aria-live="polite"></p>']
    for dept in depts:
        main += [f'<section class="dept" id="{dept["slug"]}">', '<div class="dept-head">',
                 f'<h2><a href="{dept["slug"]}/">{esc(dept["title"])}</a></h2>',
                 f'<span class="count">{len(dept["skills"])} skills · {esc(dept["exec"])}</span>',
                 "</div>", '<ul class="grid">']
        main += [card(dept, skill, f"{dept['slug']}/{skill['name']}/", filterable=True) for skill in dept["skills"]]
        main += ["</ul>", "</section>"]
    main.append(FILTER)
    data = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "@id": url, "url": url, "name": "Headcount skill directory",
         "description": lede, "inLanguage": "en-US",
         "license": "https://opensource.org/license/mit",
         "mainEntity": {"@type": "ItemList", "numberOfItems": len(depts), "itemListElement": [
             {"@type": "ListItem", "position": n, "name": dept["title"],
              "url": f"{url}{dept['slug']}/"} for n, dept in enumerate(depts, 1)]}},
        {"@type": "SoftwareSourceCode", "name": "Headcount",
         "codeRepository": f"https://github.com/{REPO}",
         "license": "https://opensource.org/license/mit",
         "author": {"@type": "Person", "name": "Chris Brock"}, "description": lede}]}
    return page("Headcount skill directory: AI skills for every department", lede, url, "../",
                [("Skills", None)], "\n".join(main), data)


def llms(depts):
    """The catalog in the llms.txt layout: a title, a one-paragraph summary, then link lists. Links
    go to the raw Markdown, which is the form a language model reads best."""
    total = sum(len(d["skills"]) for d in depts)
    lines = ["# Headcount", "",
             f"> {total} open-source skills in {len(depts)} departments that give an AI assistant "
             "the working method of each function in a company, from finance to security. They "
             "install as plugins in Claude, Claude Code, ChatGPT, Codex, GitHub Copilot CLI, Cursor and "
             "Gemini CLI. MIT licensed.", "",
             f"Each skill is one Markdown file. Browse them at {SITE}/skills/ or install from "
             f"https://github.com/{REPO}.", ""]
    for dept in depts:
        lines += [f"## {dept['title']}", ""]
        lines += [f"- [{skill['title']}]({RAW}/{skill['path']}): {sentence(skill['summary'])}"
                  for skill in dept["skills"]]
        lines.append("")
    lines += ["## Optional", "",
              f"- [Install steps for each tool]({RAW}/docs/GETTING-STARTED.md)",
              f"- [How the skills are tested and what they scored]({RAW}/docs/EVALS.md)",
              f"- [The outside sources the skills check against]({RAW}/docs/SOURCES.md)", ""]
    return "\n".join(lines)


def sitemap(depts):
    urls = [f"{SITE}/skills/", f"{SITE}/org-chart.html"]
    for dept in depts:
        urls.append(f"{SITE}/skills/{dept['slug']}/")
        urls += [f"{SITE}/skills/{dept['slug']}/{skill['name']}/" for skill in dept["skills"]]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"  <url><loc>{url}</loc></url>\n" for url in urls) + "</urlset>\n")


def render():
    depts = collect()
    files = {CSS: STYLE, LLMS: llms(depts), SITEMAP: sitemap(depts),
             f"{OUT}/index.html": index_page(depts)}
    for dept in depts:
        files[f"{OUT}/{dept['slug']}/index.html"] = dept_page(dept)
        for skill in dept["skills"]:
            files[f"{OUT}/{dept['slug']}/{skill['name']}/index.html"] = skill_page(dept, skill)
    return files, depts


def main():
    files, depts = render()
    on_disk = {os.path.join(root, f).replace(os.sep, "/")
               for root, _, names in os.walk(OUT) for f in names}
    leftover = sorted(on_disk - set(files))
    total = sum(len(d["skills"]) for d in depts)
    if "--check" in sys.argv:
        problems = [f"{path} is stale or missing" for path, text in sorted(files.items())
                    if not os.path.exists(path) or open(path, encoding="utf-8").read() != text]
        problems += [f"{path} is not a page the tree produces" for path in leftover]
        for problem in problems[:20]:
            print(" ", problem)
        if len(problems) > 20:
            print(f"  and {len(problems) - 20} more")
        if problems:
            print("  run: python3 scripts/build-site.py")
        print(f"skill directory: {len(files)} files expected, {len(problems)} problems")
        return 1 if problems else 0
    for path in leftover:
        os.remove(path)
    for root, dirs, names in os.walk(OUT, topdown=False):
        if not dirs and not names:
            os.rmdir(root)
    for path, text in files.items():
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    print(f"skill directory regenerated: {len(depts)} departments, {total} skills, {len(files)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
