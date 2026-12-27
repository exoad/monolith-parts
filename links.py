"""Asks the servers behind the cards.
  python3 links.py pr FOLDER     the cards that the last merge in FOLDER adds or changes
  python3 links.py week STATE    all cards here; STATE counts how often each address did not answer
  python3 links.py issue STATE   writes what did not answer three times into one issue, with gh"""
import http.client, ipaddress, json, os, re, resource, signal, socket, ssl, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import card, cards, places as files, safe, spot, twice

SIZE = {"icon": 200_000, "picture": 2_000_000}
KEYS = "repo", "icon", "picture", "site"
PORT, CONTEXT, TRIES = 443, ssl.create_default_context(), 3
ENV = {"PATH": os.environ.get("PATH", ""), "HOME": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
       "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "https"}
INSIDE = [ipaddress.ip_network(x) for x in ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "168.63.129.16/32")]  # an IPv4 address in an IPv6 one; and Azure's own, where the check runs


class Bad(Exception):
    """What is wrong, as the end of a sentence that begins with the field."""


def public(ip):
    ip = ipaddress.ip_address(ip)
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return ip.is_global and not ip.is_multicast and not any(ip in net for net in INSIDE if net.version == ip.version)


def places(host):
    """The addresses of a host, IPv4 first; Bad if one of them is not on the open internet."""
    try:
        found = sorted({x[4][0] for x in socket.getaddrinfo(host, PORT, type=socket.SOCK_STREAM)}, key=lambda x: ":" in x)
    except (OSError, UnicodeError):
        raise Bad("does not answer: there is no such server. Check the address.") from None
    if not found or not all(map(public, found)):
        raise Bad("leads to a private address. Use one that everybody can reach.")
    return found


def reach(host):
    """A connection to the very address that was checked."""
    failed = OSError()
    for ip in places(host)[:3]:
        try:
            return socket.create_connection((ip, PORT), timeout=8)
        except OSError as error:
            failed = error
    raise failed


def fetch(address, most=0, seconds=20):
    """(status, final address, at most a little more than `most` bytes). Every redirect is checked like the first address."""
    until = time.monotonic() + seconds
    for _ in range(6):
        url = urlsplit(address)
        try:
            fine = url.scheme == "https" and url.hostname and url.port in (None, PORT) and url.username is None
        except ValueError:
            fine = False
        if not fine:
            raise Bad("leads to an address that is not plain https.")
        path = quote(url.path or "/", safe="/%~@:+,;=&!$'()*") + ("?" + quote(url.query, safe="/%~@:+,;=&!$'()*?") if url.query else "")
        try:
            line = http.client.HTTPSConnection(url.hostname, PORT, context=CONTEXT)
            with reach(url.hostname) as raw, CONTEXT.wrap_socket(raw, server_hostname=url.hostname) as line.sock:
                line.request("GET", path, headers={"User-Agent": "monolith-parts", "Accept": "*/*", "Connection": "close"})
                answer, data = line.getresponse(), b""
                if answer.status in (301, 302, 303, 307, 308) and answer.headers.get("Location"):
                    address = urljoin(address, answer.headers["Location"])
                    continue
                while most and len(data) <= most and (more := answer.read1(65536)):
                    data += more
                    if time.monotonic() > until:
                        raise Bad("is too slow.")
                return answer.status, address, data
        except (OSError, ValueError, http.client.HTTPException) as error:
            why = "its certificate is not valid" if isinstance(error, ssl.SSLCertVerificationError) else "no connection"
            raise Bad(f"does not answer: {why}. Check the address.") from None
    raise Bad("leads from one address to the next without an end.")


def image(address, most):
    """(the bytes, the ending) of a picture; its first bytes say what it is."""
    status, _, data = fetch(address, most)
    if status != 200:
        raise Bad(f"does not answer with a picture (status {status}). Check the address.")
    if len(data) > most:
        raise Bad(f"is too large. Make it at most {most // 1000} KB.")
    for begin, ending in ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpg"), (b"GIF87a", "gif"), (b"GIF89a", "gif")):
        if data.startswith(begin):
            return data, ending
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return data, "webp"
    raise Bad("is not a png, jpg, gif or webp picture. Link to the file itself, not to a page that shows it.")


def page(address):
    status, _, _ = fetch(address)
    if status >= 400 and status not in (401, 403, 405, 429):  # these come from a server that does not like programs
        raise Bad(f"does not answer (status {status}). Check the address.")


def git(*args, seconds=40):
    """What git prints. It gets nothing of ours: no settings, no login, no file larger than 50 MB."""
    def limit():
        resource.setrlimit(resource.RLIMIT_FSIZE, (50_000_000, 50_000_000))
    with subprocess.Popen(["git", "-c", "http.followRedirects=false", *args], env=ENV, cwd="/", text=True, errors="replace",
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          start_new_session=True, preexec_fn=limit) as run:
        try:
            out, _ = run.communicate(timeout=seconds)
        except subprocess.TimeoutExpired:
            os.killpg(run.pid, signal.SIGKILL)
            raise Bad("is too slow or too large.") from None
    if run.returncode:
        raise Bad("cannot be read with git. Check the address.")
    return out


def remote(address):
    """(what pins git to the server that we have looked at, the final address) of a repository that answers without a login."""
    ending = "/info/refs?service=git-upload-pack"
    status, final, _ = fetch(address.rstrip("/") + ending)
    if status in (401, 403, 404):
        raise Bad("is not there, or not public. Check the address and make the repository public.")
    if status != 200 or not final.endswith(ending):
        raise Bad(f"does not answer as a git repository (status {status}). Check the address.")
    final = final.removesuffix(ending)
    host = urlsplit(final).hostname
    ip = places(host)[0]
    return ("-c", f"http.curloptResolve={host}:{PORT}:" + (f"[{ip}]" if ":" in ip else ip)), final


def repository(address, path=""):
    """It must answer `git ls-remote` without a login, hold something, and have a README at the top, or in the folder path."""
    pin, final = remote(address)
    if not git(*pin, "ls-remote", "--", final).strip():
        raise Bad("is empty. Push your code first.")
    with tempfile.TemporaryDirectory() as folder:
        git(*pin, "clone", "-q", "--bare", "--depth=1", "--filter=blob:none", "--no-tags", "--", final, folder + "/x")
        try:
            names = git("-C", folder + "/x", "ls-tree", "--name-only", "HEAD").splitlines()
        except Bad:
            raise Bad("has no files on its main branch. Push your code there.") from None
        if path:
            try:
                names = git("-C", folder + "/x", "ls-tree", "--name-only", "HEAD:" + path).splitlines()
            except Bad:
                raise Bad(f"has no folder {path} on its main branch. Correct path, or push the folder.") from None
    if not any(re.match(r"readme(\.|$)", name, re.I) for name in names):
        raise Bad(f"has no README {'in ' + path if path else 'at the top'}. Add a README.md that says how an agent puts the part in.")


VERSION = re.compile(r"v?(\d{1,9}(?:\.\d{1,9})*)([-+.]?[A-Za-z][A-Za-z0-9.+-]*)?")


def order(tag):
    """Sorts tags as versions: 1.10 after 1.9, and 2.0-rc1 before 2.0."""
    numbers, more = VERSION.fullmatch(tag).groups()
    return ([int(x) for x in numbers.split(".")], not more,
            [(x.isdigit(), int(x) if x.isdigit() else 0, x) for x in re.findall(r"\d+|\D+", more or "")], tag)


def day(commit):
    return time.strftime("%Y-%m-%d", time.gmtime(int(commit)))


def version(address, path="", name=""):
    """(the newest tag that is a version, else the short commit; its day as 2026-12-27 or ""), or None if nobody answers.
    With path, of that folder: the newest tag NAME-1.2 or NAME/1.2, else its last commit, else that of the repository."""
    try:
        pin, final = remote(address)
        rows = [row.split("\t") for row in git(*pin, "ls-remote", "--", final, "HEAD", "refs/tags/*", seconds=20).splitlines()]
        tags = {name.removeprefix("refs/tags/") for _, name in rows if name.startswith("refs/tags/")}
        mine = {x[len(name) + 1:]: x for x in tags if path and x.startswith((name + "-", name + "/"))}
        said = max((x for x in mine if len(x) <= 20 and VERSION.fullmatch(x)), key=order, default=None)
        if path and not said and (last := touched(pin, final, path)):
            return last
        tag = mine[said] if said else max((x for x in tags if len(x) <= 20 and VERSION.fullmatch(x)), key=order, default=None)
        said = said or tag or next(commit for commit, name in rows if name == "HEAD")[:7]
        if not tag and not re.fullmatch("[0-9a-f]{7}", said):
            return None
    except (Bad, OSError, ValueError, StopIteration):
        return None
    try:  # only the commit itself is fetched
        with tempfile.TemporaryDirectory() as folder:
            git(*pin, "clone", "-q", "--bare", "--depth=1", "--filter=tree:0", "--no-tags", *(["--branch=" + tag] if tag else []), "--", final, folder + "/x", seconds=20)
            commit = git("-C", folder + "/x", "cat-file", "commit", "HEAD")
        return said, day(re.search(r"^committer .* (\d{9,10}) [+-]\d{4}$", commit, re.M)[1])
    except (Bad, OSError, TypeError):
        return said, ""


def touched(pin, final, path):
    """(the short commit that last changed a folder, its day), or None if that takes too long. No file is fetched, only their names."""
    try:
        with tempfile.TemporaryDirectory() as folder:
            git(*pin, "clone", "-q", "--bare", "--filter=blob:none", "--no-tags", "--single-branch", "--", final, folder + "/x", seconds=20)
            found = re.fullmatch(r"([0-9a-f]{7})[0-9a-f]* (\d{9,10})", git("-C", folder + "/x", "log", "-1", "--format=%H %ct", "HEAD", "--", path).strip())
        return (found[1], day(found[2])) if found else None
    except (Bad, OSError):
        return None


BASE, INSIDE_BASE = "https://github.com/exoad/monolith-beta", "monolith/pieces"  # Mono as shipped


def base():
    """{name: source} of every piece of Mono, from its main branch. Only read, never run."""
    pin, final = remote(BASE)
    with tempfile.TemporaryDirectory() as folder:
        git(*pin, "clone", "-q", "--depth=1", "--no-tags", "--", final, folder + "/x")
        files = sorted(Path(folder, "x", INSIDE_BASE).glob("*.py"))
        return {x.stem: x.read_text("utf-8") for x in files if re.fullmatch("[a-z0-9_]{1,40}", x.stem) and x.is_file() and not x.is_symlink()}


HOSTS = {"github.com": ("GitHub", "/archive/HEAD.zip", "/tree/HEAD/"), "codeberg.org": ("Codeberg", "/archive/HEAD.zip", "/src/HEAD/"),
         "gitlab.com": ("GitLab", "/-/archive/HEAD/{name}-HEAD.zip", "/-/tree/HEAD/")}  # a repository as one file, and a folder in it


def host(address):
    """The name of the place where a repository is."""
    name = urlsplit(address).hostname
    return HOSTS.get(name, (name,))[0]


def inside(address, path):
    """The page of a folder in a repository, or that of the repository where we do not know how."""
    place = urlsplit(address).hostname
    return address.rstrip("/").removesuffix(".git") + HOSTS[place][2] + path if path and place in HOSTS else address


def download(address):
    """The address of the whole repository as a zip, or None if there is none for certain."""
    address, place = address.rstrip("/").removesuffix(".git"), urlsplit(address).hostname
    if place not in HOSTS:
        return None
    file = address + HOSTS[place][1].format(name=address.rpartition("/")[2])
    try:
        status, _, data = fetch(file, 4)
    except Bad:
        return None
    return file if status == 200 and data.startswith(b"PK") else None


def ask(key, address, path=""):
    """None, or what is wrong with this address."""
    try:
        repository(address, path) if key == "repo" else page(address) if key == "site" else image(address, SIZE[key])
    except Bad as error:
        return str(error)
    except Exception as error:
        return f"could not be checked ({type(error).__name__}). Ask in the pull request."


def pr(folder):
    """The mistakes in what a pull request changes, as {file: sentences}. FOLDER holds its merge; the first parent is main."""
    out = subprocess.run(["git", "-C", folder, "diff", "--no-ext-diff", "--no-renames", "--name-status", "-z", "HEAD^1", "HEAD"],
                         check=True, capture_output=True).stdout.decode("utf-8", "replace").split("\0")
    changed, wrong = list(zip(out[::2], out[1::2])), {}
    mine = [name for how, name in changed if how != "D" and name.startswith("parts/")]
    other = [name for _, name in changed if not name.startswith("parts/")]
    if other:
        wrong["pull-request"] = ["This pull request also changes " + ", ".join(map(safe, other[:5])) + " and more" * (len(other) > 5)
                                + ". Leave only your card, parts/OWNER/NAME.toml, in it."]
    if len(mine) > 10:
        return wrong | {"pull-request": ["These are more than 10 cards. Send them in smaller pull requests."]}
    everyone = {}
    for place in files(folder):
        if where := spot(card(folder, place)[0]):
            everyone.setdefault(where, []).append(place)
    for name in mine:
        data, mistakes = card(folder, name)
        same = [x for x in everyone.get(spot(data), []) if x != name]
        mistakes += [twice(same[0])] if same else []
        if not any("blocked list" in x for x in mistakes):
            mistakes += [f"{key} {said}" for key in KEYS if key in data and (said := ask(key, data[key], data.get("path", "")))]
        if mistakes:
            wrong[name] = mistakes
    return wrong


def week(state):
    """Count again: an address that answers is forgotten."""
    before, now = json.loads(state.read_text()) if state.exists() else {}, {}
    for data in cards()[0]:
        for key in KEYS:
            if key in data and (said := ask(key, data[key], data.get("path", ""))):
                at = f"{data['full']} {key} {data[key]}"
                now[at] = [before.get(at, [0])[0] + 1, said]
                print(at, *now[at])
    state.write_text(json.dumps(now))


def issue(state):
    """One issue, always the same one. It is closed when all answer."""
    title = "These links are dead"
    dead = [(*at.split(" "), said) for at, (count, said) in json.loads(state.read_text()).items() if count >= TRIES]
    body = "\n".join([f"Asked at least {TRIES} times, on different days. Nothing is removed by itself.", "",
                      *(f"- parts/{name}.toml: `{address}`: {key} {said}" for name, key, address, said in dead)] if dead
                     else ["All links answer."])

    def gh(*args):
        return subprocess.run(["gh", "issue", *args], check=True, stdout=subprocess.PIPE, text=True).stdout
    there = [x for x in json.loads(gh("list", "--state=all", "--author=app/github-actions", "--limit=100", "--json=number,state,title,body"))
             if x["title"] == title]
    if not there:
        return print(gh("create", "--title=" + title, "--body=" + body) if dead else "nothing is dead")
    number, opened = str(there[0]["number"]), there[0]["state"] == "OPEN"
    if there[0]["body"].strip() != body:
        gh("edit", number, "--body=" + body)
    if opened != bool(dead):
        gh("reopen" if dead else "close", number)
    print(f"issue {number}: {len(dead)} dead")


if __name__ == "__main__":
    what, where = sys.argv[1:3]
    if what != "pr":
        sys.exit({"week": week, "issue": issue}[what](Path(where)))
    wrong = pr(where)
    text = "\n".join(f"{safe(name)}: {said}" for name, those in wrong.items() for said in those) or "All good."
    print(text)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a") as file:
            file.write("\n".join("- " + line for line in text.split("\n")) + "\n")
    sys.exit(bool(wrong))
