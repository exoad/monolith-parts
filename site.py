"""Makes the pages from the cards: python3 site.py [WHERE TO]. Needs Python 3.11 or newer.
A card with a mistake is left out, and a picture that does not come is left out; the rest is built."""
import base64, hashlib, html, shutil, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
from check import HERE, cards, safe
from links import SIZE, Bad, image

SITE, LIST = "https://mono.exoad.net", "https://github.com/exoad/monolith-parts"
STYLE = """
body { max-width: 60rem; margin: 1rem auto; padding: 0 1rem }
form { display: flex; gap: .5rem }
button { width: 8rem }
input { flex: 1; min-width: 0 }
table { width: 100% }
td, th { text-align: left }
.table { overflow-x: auto }
.icon { object-fit: contain; vertical-align: middle }
.picture { max-width: 100%; height: auto }
.about { white-space: pre-line; overflow-wrap: anywhere }
"""
SCRIPT = ('for (const b of document.querySelectorAll("button")) b.onclick = () => '
          'navigator.clipboard.writeText(b.previousElementSibling.value).then(() => b.textContent = "copied")')
e = html.escape


def sha(text):
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"


def page(path, title, about, body):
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
{body}
<script>{SCRIPT}</script>
</body>
</html>
"""


def link(address):
    return f'<a href="{e(address)}" rel="nofollow ugc noopener">{e(address.removeprefix("https://"))}</a>'


def icon(part, size):
    return f'<img class="icon" src="{part["files"]["icon"]}" width="{size}" height="{size}" alt="">' if "icon" in part["files"] else ""


def ask(sentence):
    return f'<form>\n<input readonly value="{e(sentence)}" aria-label="Sentence for your mono">\n<button type="button">copy</button>\n</form>'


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


def one(part):
    """The page of one part."""
    name, tags = part["name"], ", ".join(part.get("tags", []))
    rows = [("by", e(part["by"])), ("license", e(part.get("license", "no license given"))), ("repository", link(part["repo"]))]
    rows += [("site", link(part["site"]))] if "site" in part else []
    rows += [("tags", e(tags))] if tags else []
    picture = f'<p><img class="picture" src="{part["files"]["picture"]}" alt="Picture of {name}"></p>\n' if "picture" in part["files"] else ""
    about = f'<p class="about">{e(part["about"])}</p>\n' if "about" in part else ""
    table = "\n".join(f'<tr><th scope="row">{key}</th><td>{value}</td></tr>' for key, value in rows)
    return page(f"parts/{name}/", f"{name} · Parts · Monolith", part["does"], f"""<p><a href="/">Monolith</a> · <a href="/parts/">Parts</a></p>
<h1>{icon(part, 64)} {name}</h1>
<p>{e(part["does"])}</p>
<p>Tell your mono:</p>
{ask(f"Get the {name} part from {SITE}/parts")}
{picture}{about}<div class="table">
<table border="1">
{table}
</table>
</div>
<p><small>Nobody checks it. What you install is on you.</small></p>""")


def everything(good):
    """The page with the list."""
    rows = "\n".join(f'<tr><td>{icon(x, 32)}</td><th scope="row"><a href="/parts/{x["name"]}/">{x["name"]}</a></th><td>{e(x["does"])}</td>'
                     f'<td>{e(x["by"])}</td><td>{e(", ".join(x.get("tags", [])))}</td></tr>' for x in good)
    return page("parts/", "Parts · Monolith", "Parts that people made for their Monolith.", f"""<p><a href="/">Monolith</a></p>
<h1>Parts</h1>
<p>Made by people for their Monolith. Nobody checks them. What you install is on you.</p>
<div class="table">
<table border="1">
<tr><td></td><th scope="col">name</th><th scope="col">does</th><th scope="col">by</th><th scope="col">tags</th></tr>
{rows}
</table>
</div>
<p>Add yours, tell your mono:</p>
{ask(f"Share my NAME part. Follow {SITE}/parts/llms.txt")}
<p><small>Agents: <a href="/parts/llms.txt">{SITE}/parts/llms.txt</a> has the steps,
<a href="/parts.txt">{SITE}/parts.txt</a> the list. <a href="{LIST}">GitHub</a></small></p>""")


def build(out):
    good, wrong = cards()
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
        (out / "parts" / part["name"] / "index.html").write_text(one(part), "utf-8")
    (out / "parts/index.html").write_text(everything(good), "utf-8")
    (out / "404.html").write_text(page("parts/", "404 · Parts · Monolith", "Not here.", '<h1>404</h1>\n<p><a href="/parts/">Parts</a></p>'), "utf-8")
    shutil.copyfile(HERE / "llms.txt", out / "parts/llms.txt")
    (out / "parts.txt").write_text(f"# name | what it does | by | repository | tags | license. How to get or share one: {SITE}/parts/llms.txt\n" + "".join(
        " | ".join([x["name"], x["does"], x["by"], x["repo"], ", ".join(x.get("tags", [])) or "no tags", x.get("license", "no license given")]) + "\n"
        for x in good), "utf-8")
    (out / "_headers").write_text(f"""/*
  Content-Security-Policy: default-src 'none'; script-src {sha(SCRIPT)}; style-src {sha(STYLE)}; img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'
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
