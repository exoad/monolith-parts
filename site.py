"""Makes the pages from the cards: python3 site.py [WHERE TO]. Needs Python 3.11 or newer.
A card with a mistake is left out, and a picture that does not come is left out; the rest is built."""
import base64, hashlib, html, shutil, subprocess, sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
from check import HERE, cards, safe
from links import SIZE, Bad, image

SITE, LIST = "https://mono.exoad.net", "https://github.com/exoad/monolith-parts"
STYLE = "\n" + (HERE / "style.css").read_text("utf-8")  # the main page has the same text
NAV = (("/parts/", "Parts"), ("https://github.com/exoad/monolith-beta", "GitHub"), ("https://discord.gg/Xgvx7bgr6V", "Discord"))
SCRIPT = """
const all = s => [...document.querySelectorAll(s)], q = document.querySelector("#q")
for (const b of all("button[data-copy]")) {
  b.hidden = false
  b.onclick = async () => {
    b.textContent = await navigator.clipboard.writeText(b.dataset.copy).then(() => "copied", () => "not copied")
    setTimeout(() => b.textContent = "copy prompt", 2000)
  }
}
if (q) {
  const plain = s => s.normalize("NFKD").replace(/\\p{M}/gu, "").toLowerCase()
  const cards = all("#all > li").map(li => [li, plain(li.dataset.text)]), count = document.querySelector("#count")
  const words = () => plain(q.value).split(/\\s+/).filter(Boolean), total = count.textContent
  let typing = 0, timer
  const show = () => {
    const w = words()
    let hits = 0
    for (const [li, text] of cards) hits += !(li.hidden = !w.every(x => text.includes(x)))
    count.textContent = w.length ? hits + " of " + total : total
    document.querySelector("#none").hidden = hits > 0
    for (const a of all(".tags a")) w.includes(a.textContent) ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current")
  }
  const keep = how => {
    clearTimeout(timer)
    const to = q.value.trim() ? "?q=" + encodeURIComponent(q.value.trim()) : location.pathname
    if (to !== (location.search || location.pathname)) history[how](null, "", to)
  }
  const read = () => { clearTimeout(timer); typing = 0; q.value = new URLSearchParams(location.search).get("q") || ""; show() }
  q.oninput = () => {
    show()
    clearTimeout(timer)
    timer = setTimeout(() => keep(typing++ ? "replaceState" : "pushState"), 300)
  }
  q.onchange = () => { if (typing) keep("replaceState") }
  q.form.onsubmit = event => event.preventDefault()
  q.form.hidden = false
  onpopstate = onpageshow = read
  onkeydown = event => {
    if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey || event.target.matches("input:not([readonly])")) return
    event.preventDefault()
    q.focus()
  }
  onclick = event => {
    const a = event.target.closest(".tags a")
    if (!a || event.ctrlKey || event.metaKey || event.shiftKey || event.button) return
    event.preventDefault()
    const w = words(), t = a.textContent
    q.value = (w.includes(t) ? w.filter(x => x !== t) : [...w, t]).join(" ")
    typing = 0
    show()
    keep("pushState")
    q.scrollIntoView({ block: "nearest" })
  }
  read()
}
"""
e = html.escape


def sha(text):
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"


def page(path, title, about, body):
    links = "".join(f'<a href="{to}"{" aria-current=true" * (to == "/parts/")}>{word}</a>' for to, word in NAV)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(about)}">
<link rel="canonical" href="{SITE}/{path}">
<link rel="alternate" type="text/plain" href="/parts/llms.txt">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<style>{STYLE}</style>
</head>
<body>
<header>
<a href="/">Monolith</a>
<nav aria-label="Pages">{links}</nav>
</header>
<main>
{body}
</main>
<footer>
<p class="all">Nobody checks the parts. What you install is on you.</p>
<p>For agents: <a href="/parts/llms.txt">the steps</a>, <a href="/parts.txt">the list</a></p>
<p><i>site made with zero bullshit</i></p>
</footer>
<script>{SCRIPT}</script>
</body>
</html>
"""


def link(address):
    return f'<a href="{e(address)}" rel="nofollow ugc noopener">{e(address.removeprefix("https://"))}</a>'


def icon(part, size):
    return f'<img class="icon" src="{part["files"]["icon"]}" width="{size}" height="{size}" alt="">' if "icon" in part["files"] else ""


def button(sentence, more=""):
    """It only works with the script, which shows it."""
    return f'<button type="button" data-copy="{e(sentence)}"{more} hidden>copy prompt</button>'


def ask(sentence):
    return f'<form>\n<input readonly value="{e(sentence)}" aria-label="Prompt for your mono">\n{button(sentence)}\n</form>'


def get(name):
    return f"Get the {name} part from {SITE}/parts"


def tags(names):
    return " ".join(f'<a href="/parts/?q={name}">{name}</a>' for name in names)


def fetched(part, out):
    """Put the icon and the picture of a part beside its page."""
    folder, part["files"] = out / "parts" / part["name"], {}
    folder.mkdir(parents=True)
    for key, most in SIZE.items():
        if key in part:
            try:
                data, ending = image(part[key], most)
                (folder / f"{key}.{ending}").write_bytes(data)
                part["files"][key] = f"/parts/{part['name']}/{key}.{ending}"
            except Exception as error:
                print(f"{part['name']}: built without its {key}, it {error if isinstance(error, Bad) else type(error).__name__}")


def added():
    """{name of a card: when it came to main}, from git. A clone without the whole history gets it first; if that fails, the
    oldest commit there is counts for all cards before it, and those are in the order of their names."""
    def git(*args):
        return subprocess.run(["git", "-C", str(HERE), *args], capture_output=True, text=True, timeout=60, check=True).stdout
    try:
        if git("rev-parse", "--is-shallow-repository").strip() == "true":
            subprocess.run(["git", "-C", str(HERE), "fetch", "-q", "--unshallow", "--filter=blob:none", LIST, "HEAD"], capture_output=True, timeout=60)
        when, at = {}, 0
        for line in git("log", "--first-parent", "-m", "--no-renames", "--diff-filter=A", "--format=@%ct", "--name-only", "--", "parts/").splitlines():
            if line.startswith("@"):
                at = int(line[1:])
            elif line.endswith(".toml"):
                when[Path(line).stem] = at  # the oldest comes last
        return when
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def card(part, head="h2"):
    """One part in a list."""
    name, size = part["name"], len(part["name"])
    look = "big" if size < 8 else "middle" if size < 13 else ""
    shot = (f'<img class="shot" src="{part["files"]["picture"]}" loading="lazy" alt="">' if "picture" in part["files"]
            else f'<div class="shot word {look}" aria-hidden="true">{name}</div>')
    text = " ".join([name, part["does"], part.get("about", ""), part["by"], *part.get("tags", [])])
    return f"""<li class="card" data-text="{e(" ".join(text.split()))}">
{shot}
<div>
<{head} id="part-{name}">{icon(part, 32)}<a href="/parts/{name}/">{name}</a></{head}>
<p>{e(part["does"])}</p>
<p class="tags">by {e(part["by"])}<br>{tags(part.get("tags", []))}</p>
{button(get(name), f' aria-describedby="part-{name}"')}
</div>
</li>"""


def grid(parts, head="h3", more=""):
    return f'<ul class="grid{" few" * (len(parts) < 3)}"{more}>\n' + "\n".join(card(x, head) for x in parts) + "\n</ul>"


def one(part, good):
    """The page of one part."""
    name, mine = part["name"], set(part.get("tags", []))
    facts = [("by", e(part["by"])), ("license", e(part.get("license", "no license given"))), ("repository", link(part["repo"]))]
    facts += [("site", link(part["site"]))] if "site" in part else []
    facts += [("tags", f'<span class="tags">{tags(part["tags"])}</span>')] if mine else []
    picture = f'<p><a href="{part["files"]["picture"]}"><img class="picture" src="{part["files"]["picture"]}" alt="Picture of {name}, full size"></a></p>\n' if "picture" in part["files"] else ""
    about = f'<p class="about">{e(part["about"])}</p>\n' if "about" in part else ""
    near = sorted((x for x in good if x is not part and mine & set(x.get("tags", []))), key=lambda x: -len(mine & set(x["tags"])))[:3]
    more = '<section>\n<h2>More with the same tags</h2>\n' + grid(near).replace(" few", "") + "\n</section>\n" if near else ""
    return page(f"parts/{name}/", f"{name} · Parts · Monolith", part["does"], f"""<p><a href="/parts/">All parts</a></p>
<div class="two part">
<div>
<h1>{icon(part, 64)} {name}</h1>
<p>{e(part["does"])}</p>
<p>Tell your mono:</p>
{ask(get(name))}
{picture}{about}</div>
<dl>
{"".join(f"<dt>{key}</dt><dd>{value}</dd>" for key, value in facts)}
</dl>
</div>
{more}""")


def everything(good):
    """The page with all of them."""
    count = Counter(tag for x in good for tag in x.get("tags", []))
    often = sorted(count, key=lambda tag: (-count[tag], tag))[:12]
    return page("parts/", "Parts · Monolith", "Things that people's Monoliths built, for yours.", f"""<h1 class="name">Parts</h1>
<p class="text">A part is something that somebody's Monolith built, like a memory or a theme: copy its prompt, and yours gets it too.</p>
<form class="search" role="search" hidden>
<label class="unseen" for="q">Search parts</label>
<input id="q" type="search" placeholder="Search" autocomplete="off" autocapitalize="none" spellcheck="false" aria-keyshortcuts="/"><kbd aria-hidden="true">/</kbd>
</form>
<div class="bar">
<p id="count" role="status">{len(good)} part{"s" * (len(good) != 1)}</p>
<p class="tags">{tags(often)}</p>
</div>
<p id="none" hidden>Nobody has built that yet. Tell your mono to, then <a href="#add">add it</a>.</p>
{grid(good, "h2", ' id="all"')}
<section class="two how">
<h2>Get one</h2>
<div>
<p>Tell your mono, with the name of the part:</p>
{ask(get("NAME"))}
</div>
</section>
<section class="two how" id="add">
<h2>Add one</h2>
<div>
<p>Tell your mono, with the name of what it built:</p>
{ask(f"Share my NAME part. Follow {SITE}/parts/llms.txt")}
<p>Or by hand, on <a href="{LIST}">GitHub</a>.</p>
</div>
</section>""")


def build(out):
    good, wrong = cards()
    when = added()
    good.sort(key=lambda x: (-when.get(x["name"], 0), x["name"]))
    for name, mistakes in wrong.items():
        print(*(f"left out {safe(name)}: {text}" for text in mistakes), sep="\n")
    if out.exists():
        if not (out / "parts.txt").exists() and any(out.iterdir()):
            sys.exit(f"{out} holds other files; give a folder of its own")
        shutil.rmtree(out)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda part: fetched(part, out), good))
    (out / "parts").mkdir(parents=True, exist_ok=True)
    for part in good:
        (out / "parts" / part["name"] / "index.html").write_text(one(part, good), "utf-8")
    (out / "parts/index.html").write_text(everything(good), "utf-8")
    (out / "404.html").write_text(page("parts/", "404 · Parts · Monolith", "Not here.", '<h1 class="name">404</h1>\n<p><a href="/parts/">All parts</a></p>'), "utf-8")
    (out / "parts/new.html").write_text(grid(good[:3]) + "\n", "utf-8")  # the main page shows it
    for file in ("llms.txt", "font/parts.woff2", "font/OFL.txt"):
        shutil.copyfile(HERE / file, out / "parts" / Path(file).name)
    (out / "parts.txt").write_text(f"# name | what it does | by | repository | tags | license. How to get or share one: {SITE}/parts/llms.txt\n" + "".join(
        " | ".join([x["name"], x["does"], x["by"], x["repo"], ", ".join(x.get("tags", [])) or "no tags", x.get("license", "no license given")]) + "\n"
        for x in good), "utf-8")
    (out / "_headers").write_text(f"""/*
  Content-Security-Policy: default-src 'none'; script-src {sha(SCRIPT)}; style-src {sha(STYLE)}; img-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer

/parts.txt
  Content-Type: text/plain; charset=utf-8

/parts/llms.txt
  Content-Type: text/plain; charset=utf-8
""", "utf-8")
    print(f"{len(good)} parts")


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else HERE / "out").resolve())
