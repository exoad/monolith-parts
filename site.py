"""Makes the pages from the cards: python3 site.py [WHERE TO]. Needs Python 3.11 or newer.
A card with a mistake is left out, and a picture that does not come is left out; the rest is built."""
import base64, hashlib, html, shutil, subprocess, sys
from datetime import date
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
from check import HERE, cards, safe
from links import SIZE, Bad, download, host, image, version

SITE, LIST = "https://mono.exoad.net", "https://github.com/exoad/monolith-parts"
STYLE = "\n" + (HERE / "style.css").read_text("utf-8")  # the main page has the same text
THIRD = "Community generated content. Use at your own risk."
OLD = {"gruvbox": "exoad/gruvbox", "memory": "exoad/memory"}  # addresses from before the owners
NAV = (("/docs/", "docs"), ("/parts/", "parts"), ("https://github.com/exoad/monolith-beta", "github"), ("https://discord.gg/Xgvx7bgr6V", "discord"))
SCRIPT = """
const all = s => [...document.querySelectorAll(s)], q = document.querySelector("#q")
const copy = b => {
  const line = b.form.nextElementSibling, text = line.textContent
  let timer
  b.hidden = false
  b.onclick = async () => {
    const good = await navigator.clipboard.writeText(b.previousElementSibling.value).then(() => true, () => false)
    line.innerHTML = '<span class="said"></span>'
    line.firstChild.textContent = good ? "Copied. " + text : "Not copied. The browser did not allow it."
    clearTimeout(timer)
    timer = setTimeout(() => line.textContent = text, 5000)
  }
}
all("[data-copy]").forEach(copy)
if (!q) {  // the page of a part. It may have been opened as a panel before a reload: then the way back needs the list
  const here = location.pathname
  onpopstate = () => location.pathname !== here && location.reload()
}
if (q) {
  const plain = s => s.normalize("NFKD").replace(/\\p{M}/gu, "").toLowerCase()
  const list = document.querySelector("#all"), key = q.form.querySelector("kbd"), panel = document.querySelector(".panel")
  const link = li => li.querySelector("a")
  const cards = all("#all > li").map(li => [li, plain(li.dataset.text), plain(link(li).textContent)]), count = document.querySelector("#count")
  const words = () => plain(q.value).split(/\\s+/).filter(Boolean), total = count.textContent
  let typing = 0, timer
  const show = () => {
    const w = words()
    let hits = 0
    const was = new Map(cards.filter(([li]) => !li.hidden).map(([li]) => [li, li.getBoundingClientRect()]))
    for (const [li, text] of cards) hits += !(li.hidden = !w.every(x => text.includes(x)))
    const named = cards.filter(([, , name]) => w.length && w.every(x => name.includes(x)))  // these come first
    const order = [...named, ...cards.filter(x => !named.includes(x))].map(([li]) => li)
    if (order.some((li, i) => li !== list.children[i])) list.append(...order)
    for (const [li] of cards) {
      if (li.hidden) continue
      li.getAnimations().forEach(x => x.cancel())
      const a = was.get(li), b = li.getBoundingClientRect(), x = a && a.x - b.x, y = a && a.y - b.y
      if (b.y > innerHeight || a && !x && !y) continue
      li.animate(a ? [{ transform: `translate(${x}px, ${y}px)` }, {}] : [{ opacity: 0 }, {}], { duration: 200, easing: "ease-out" })
    }
    if (window.Highlight) {
      const marks = []
      for (const [li] of cards) if (!li.hidden) for (const el of li.querySelectorAll("a, p")) {
        const nodes = [...el.childNodes].map(x => x.firstChild ?? x), whole = nodes.map(x => x.data).join(""), text = plain(whole)
        const spot = at => { for (const n of nodes) { if (at <= n.length) return [n, at]; at -= n.length } }
        if (whole.length === text.length) for (const x of w) {
          const at = text.indexOf(x)
          if (at < 0) continue
          const [a, from] = spot(at), [b, to] = spot(at + x.length)
          marks.push(new StaticRange({ startContainer: a, startOffset: from, endContainer: b, endOffset: to }))
        }
      }
      CSS.highlights.set("hit", new Highlight(...marks))
    }
    count.textContent = w.length ? hits + " of " + total : total
    document.querySelector("#none").hidden = hits > 0
    for (const a of all(".tags a")) w.includes(a.textContent) ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current")
  }
  const keep = how => {
    clearTimeout(timer)
    const to = q.value.trim() ? "?q=" + encodeURIComponent(q.value.trim()) : location.pathname
    if (to !== (location.search || location.pathname)) history[how](null, "", to)
  }
  const read = () => {
    const name = part()
    if (name) return step(name)
    if (panel.open) aside(() => panel.close())
    clearTimeout(timer)
    typing = 0
    const now = new URLSearchParams(location.search).get("q") || ""
    if (now !== q.value.trim() || !now) q.value = now
    show()
  }

  // the panel: the address is that of the part while it is open, and its contents are those of its own page
  const part = () => (location.pathname.match(/^\\/parts\\/([a-z0-9-]+\\/[a-z0-9-]+)\\/$/) || [])[1]
  const title = document.title, inside = panel.querySelector("#inside"), pages = new Map()
  let open  // the card that belongs to it
  const load = to => {
    if (!pages.has(to)) pages.set(to, fetch(to).then(got => got.ok ? got.text() : Promise.reject())
      .then(text => new DOMParser().parseFromString(text, "text/html").querySelector("article")))
    pages.get(to).catch(() => pages.delete(to))
    return pages.get(to)
  }
  const near = by => {
    const seen = [...list.children].filter(li => !li.hidden)
    return seen[seen.indexOf(open) + by]
  }
  const step = async (name, way = 0) => {
    const li = cards.map(x => x[0]).find(li => link(li).pathname === "/parts/" + name + "/")
    const to = "/parts/" + name + "/", was = open
    if (!li) return location.reload()
    open = li
    let page
    try { page = await load(to) } catch { return location.assign(to) }
    if (open !== li) return
    if (part() !== name) history[part() ? "replaceState" : "pushState"](null, "", to)
    document.title = name + " · Parts · Monolith"
    inside.replaceChildren(document.importNode(page, true))
    inside.querySelectorAll("[data-copy]").forEach(copy)
    for (const [b, by] of [["#before", -1], ["#after", 1]]) panel.querySelector(b).disabled = !near(by)
    was?.classList.remove("on")
    li.classList.add("on")
    if (!panel.open) aside(() => panel.showModal())
    li.scrollIntoView({ block: "nearest" })
    panel.scrollTop = 0
    if (way) inside.animate([{ opacity: 0, transform: `translateX(${way * 2}rem)` }, {}], { duration: 200, easing: "ease-out" })
  }
  // at the side of the panel there is room for the list: it moves over
  const aside = change => {
    const main = document.querySelector("main"), x = main.getBoundingClientRect().x
    change()
    const by = x - main.getBoundingClientRect().x
    if (by) document.body.animate([{ transform: `translateX(${by}px)` }, {}], { duration: 250, easing: "ease-out" })
  }
  const go = by => { const li = near(by); if (li) step(link(li).textContent, by) }
  panel.querySelector("#before").onclick = () => go(-1)
  panel.querySelector("#after").onclick = () => go(1)
  panel.querySelector("#close").onclick = () => aside(() => panel.close())
  panel.oncancel = event => { event.preventDefault(); aside(() => panel.close()) }
  panel.onclick = event => { if (event.target === panel && event.clientX < panel.getBoundingClientRect().left) aside(() => panel.close()) }
  panel.onkeydown = event => {
    if (event.target.matches("input") || event.ctrlKey || event.metaKey || event.altKey) return
    if (event.key === "ArrowLeft") go(-1)
    if (event.key === "ArrowRight") go(1)
  }
  panel.onclose = () => {
    document.title = title
    if (part()) history.back()
    if (open) link(open).focus({ preventScroll: true }), open.scrollIntoView({ block: "nearest" })
    open?.classList.remove("on")
    open = null
  }
  list.onpointerover = list.onfocusin = event => { const li = event.target.closest(".card"); if (li) load(link(li).pathname).catch(() => {}) }

  // the arrows go from card to card
  list.onkeydown = event => {
    if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return
    const seen = [...list.children].filter(li => !li.hidden), at = seen.indexOf(event.target.closest(".card"))
    const top = seen[0].offsetTop, wide = seen.filter(li => li.offsetTop === top).length
    const by = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -wide, ArrowDown: wide }[event.key]
    if (!by) return
    event.preventDefault()
    if (seen[at + by]) link(seen[at + by]).focus()
    else if (event.key === "ArrowUp") q.focus()
  }
  list.addEventListener("focusin", () => key.textContent = "arrows move, Enter opens")
  list.addEventListener("focusout", () => key.textContent = "/")
  q.oninput = () => {
    show()
    const top = list.getBoundingClientRect().top - q.form.offsetHeight
    if (top < 0) scrollBy(0, top - 24)
    clearTimeout(timer)
    timer = setTimeout(() => keep(typing++ ? "replaceState" : "pushState"), 300)
  }
  q.onchange = () => { if (typing) keep("replaceState") }
  const first = () => list.querySelector("li:not([hidden]) a")?.focus()
  q.form.onsubmit = event => { event.preventDefault(); first() }
  q.onkeydown = event => { if (event.key === "ArrowDown") { event.preventDefault(); first() } }
  q.form.hidden = false
  onpopstate = onpageshow = read
  onkeydown = event => {
    if (event.key !== "/" || panel.open || event.ctrlKey || event.metaKey || event.altKey || event.target.matches("input:not([readonly])")) return
    event.preventDefault()
    q.focus()
  }
  onclick = event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.button) return
    const li = event.target.closest(".card")
    if (li && list.contains(li)) {
      event.preventDefault()
      if (typing) keep("replaceState")
      return step(link(li).textContent)
    }
    const a = event.target.closest(".bar .tags a")
    if (!a) return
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
<p class="all"><small>{THIRD}</small></p>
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


def ask(sentence, then):
    """The button only works with the script, which shows it."""
    return (f'<form>\n<input readonly value="{e(sentence)}" aria-label="Sentence for your Mono">\n'
            f'<button type="button" data-copy hidden>copy</button>\n</form>\n<p role="status">{then}</p>')


def get(part):
    return f"Get {part['full']} from {SITE}/parts"


def called(part):
    """The full name, the owner quieter."""
    return f'<span class="owner">{part["by"]}/</span>{part["name"]}'


def tags(names):
    return " ".join(f'<a href="/parts/?q={name}">{name}</a>' for name in names)


def fetched(part, out):
    """Put the icon and the picture of a part beside its page, and find out its version and whether there is a zip."""
    folder, part["files"] = out / "parts" / part["full"], {}
    folder.mkdir(parents=True)
    part["zip"], part["version"] = download(part["repo"]), version(part["repo"])
    for key, most in SIZE.items():
        if key in part:
            try:
                data, ending = image(part[key], most)
                (folder / f"{key}.{ending}").write_bytes(data)
                part["files"][key] = f"/parts/{part['full']}/{key}.{ending}"
            except Exception as error:
                print(f"{part['full']}: built without its {key}, it {error if isinstance(error, Bad) else type(error).__name__}")


def added():
    """{full name of a card: when it came to main}, from git. A clone without the whole history gets it first; if that fails, the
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
                when[line.removeprefix("parts/").removesuffix(".toml")] = at  # the oldest comes last
        return when
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def shot(part, more=""):
    """The picture of a part, or its name in its place."""
    name, size = part["name"], len(part["name"])
    if "picture" in part["files"]:
        return f'<img class="shot" src="{part["files"]["picture"]}" alt=""{more}>'
    look = "big" if size < 8 else "middle" if size < 13 else ""
    return f'<div class="shot word {look}" aria-hidden="true">{icon(part, 64)}<span>{name}</span></div>'


def card(part):
    """One part on the main page while they move. The whole card is its link."""
    return f"""<li class="card">
{shot(part, ' loading="lazy"')}
<h3><a href="/parts/{part["full"]}/">{called(part)}</a></h3>
<p>{e(part["does"])}</p>
</li>"""


def row(part, head):
    """One part in a list. The whole row is its link."""
    text = " ".join([part["full"], part["does"], part.get("about", ""), *part.get("tags", [])])
    chip = f'\n<p class="small by"><code>{e(part["version"][0])}</code></p>' if part["version"] else ""
    small = f'\n<p class="small">{", ".join(part["tags"])}</p>' if part.get("tags") else ""
    return f"""<li class="card" data-text="{e(" ".join(text.split()))}">
{shot(part, ' loading="lazy"')}
<div>
<{head}><a href="/parts/{part["full"]}/">{called(part)}</a></{head}>
<p>{e(part["does"])}</p>{small}
</div>{chip}
</li>"""


def rows(parts, head="h3", more=""):
    return f'<ul class="list"{more}>\n' + "\n".join(row(x, head) for x in parts) + "\n</ul>"


def newest(good):
    """For the main page: three rows, or from five parts on the newest twelve on the move."""
    if len(good) < 5:
        return rows(good[:3]) + "\n"
    return ('<marquee class="run" behavior="alternate" scrollamount="1" scrolldelay="25" truespeed>\n<ul class="row">\n'
            + "\n".join(card(x) for x in good[:12]) + "\n</ul>\n</marquee>\n")


def article(part):
    """All about one part: for its page, and the list takes it from there for the panel."""
    mine = part.get("tags", [])
    picture = f'<a href="{part["files"]["picture"]}" aria-label="The whole picture">{shot(part)}</a>' if "picture" in part["files"] else shot(part)
    facts = [("license", e(part.get("license", "no license given")))]
    if part["version"]:
        said, day = part["version"]
        facts.append(("version", f"<code>{e(said)}</code>" + (f" {date.fromisoformat(day).day} {date.fromisoformat(day):%B %Y}" if day else "")))
    facts += [("site", link(part["site"]))] if "site" in part else []
    facts += [("tags", f'<span class="tags">{tags(mine)}</span>')] if mine else []
    about = f'<p class="about">{e(part["about"])}</p>\n' if "about" in part else ""
    zipped = f'\n<li><a href="{e(part["zip"])}" rel="nofollow ugc noopener">Download</a> the zip</li>' if part["zip"] else ""
    return f"""<article class="two part">
<div>{picture}</div>
<div>
<h1 id="name">{icon(part, 32) if "picture" in part["files"] else ""} {called(part)}</h1>
<p>{e(part["does"])}</p>
<dl class="facts">
{"".join(f"<div><dt>{key}</dt><dd>{value}</dd></div>" for key, value in facts)}
</dl>
<h2>Get it</h2>
<ul class="ways">
<li>Tell your Mono
{ask(get(part), "Paste into your Mono.")}
<p><small>No Mono yet? <a href="/">Set up Monolith</a> first, then type <code>mono</code> in a terminal.</small></p></li>
<li><a href="{e(part["repo"])}" rel="nofollow ugc noopener">Go to {e(host(part["repo"]))}</a>, where the code is</li>{zipped}
</ul>
</div>
{about}</article>"""


def one(part, good):
    """The page of one part."""
    name, mine = part["full"], set(part.get("tags", []))
    near = sorted((x for x in good if x is not part and mine & set(x.get("tags", []))), key=lambda x: -len(mine & set(x["tags"])))[:3]
    more = '\n<section>\n<h2>More with the same tags</h2>\n' + rows(near) + "\n</section>" if near else ""
    return page(f"parts/{name}/", f"{name} · Parts · Monolith", part["does"], f'<p><a href="/parts/">All parts</a></p>\n{article(part)}{more}')


def everything(good):
    """The page with all of them."""
    count = Counter(tag for x in good for tag in x.get("tags", []))
    often = sorted(count, key=lambda tag: (-count[tag], tag))[:12]
    return page("parts/", "Parts · Monolith", "Things other people's Monos built, for yours.", f"""<div class="head">
<h1 class="name">Parts</h1>
<p class="text"><a href="/">Monolith</a> is a self-changing agent for the terminal. Parts are what other people's Monos built. Open one, give it to yours.</p>
</div>
<form class="search" role="search" hidden>
<label class="unseen" for="q">Search parts</label>
<input id="q" type="search" placeholder="Search" autocomplete="off" autocapitalize="none" spellcheck="false" aria-keyshortcuts="/"><kbd aria-hidden="true">/</kbd>
</form>
<div class="bar">
<p id="count" role="status">{len(good)} part{"s" * (len(good) != 1)}</p>
<p class="tags">{tags(often)}</p>
</div>
<p id="none" hidden>Nobody has built that yet. Tell your Mono to, then <a href="#add">add the part</a>.</p>
{rows(good, "h2", ' id="all"')}
<p>Every piece of Mono is a part too: <code>monolith/theme</code>.</p>
<section class="two how" id="add">
<h2>Add yours</h2>
<div>
<p>Did your Mono build something good? Say this, with the name of the part:</p>
{ask(f"Share my NAME part. Follow {SITE}/parts/llms.txt", "Paste into your Mono. Nothing becomes public without your yes.")}
<p>Or by hand, <a href="{LIST}">on GitHub</a>.</p>
</div>
</section>
<dialog class="panel" aria-labelledby="name">
<div class="bar"><button type="button" id="before">previous</button><button type="button" id="after">next</button><button type="button" id="close">close</button></div>
<div id="inside"></div>
<p><small>{THIRD}</small></p>
</dialog>""")


def build(out):
    good, wrong = cards()
    when = added()
    good.sort(key=lambda x: (-when.get(x["full"], 0), x["full"]))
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
        (out / "parts" / part["full"] / "index.html").write_text(one(part, good), "utf-8")
    (out / "parts/index.html").write_text(everything(good), "utf-8")
    (out / "404.html").write_text(page("parts/", "404 · Parts · Monolith", "Not here.", '<h1 class="name">404</h1>\n<p><a href="/parts/">All parts</a></p>'), "utf-8")
    (out / "parts/new.html").write_text(newest(good), "utf-8")  # the main page shows it
    for file in ("llms.txt", "font/parts.woff2", "font/OFL.txt"):
        shutil.copyfile(HERE / file, out / "parts" / Path(file).name)
    (out / "parts.txt").write_text(f"# owner/name | what it does | repository | tags | license | version. How to get or share one: {SITE}/parts/llms.txt\n" + "".join(
        " | ".join([x["full"], x["does"], x["repo"], ", ".join(x.get("tags", [])) or "no tags", x.get("license", "no license given"), " ".join(x["version"] or ["no version"]).strip()]) + "\n"
        for x in good), "utf-8")
    there = {x["full"] for x in good}
    (out / "_redirects").write_text("".join(f"/parts/{old}{end} /parts/{new}/ 301\n" for old, new in OLD.items() if new in there for end in ("", "/")), "utf-8")
    (out / "_headers").write_text(f"""/*
  Content-Security-Policy: default-src 'none'; script-src {sha(SCRIPT)}; style-src {sha(STYLE)}; img-src 'self'; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'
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
