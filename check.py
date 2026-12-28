"""Checks the cards by themselves: python3 check.py. Needs Python 3.11 or newer. Reads them, runs nothing, asks no server."""
import re, sys
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("This needs Python 3.11 or newer. The check on the pull request does the same.")
import tomllib

HERE = Path(__file__).resolve().parent
MOST = {"does": 80, "repo": 200,  # needed; with the most characters
        "about": 600, "icon": 300, "picture": 300, "license": 30, "site": 300, "path": 200}  # optional, as tags is
NEEDED = ("does", "repo")
WHERE = re.compile(r"parts/([a-z0-9-]{1,40})/([a-z0-9-]{1,40})\.toml")  # the owner and the name
FOLDER = re.compile(r"[A-Za-z0-9_@+-][A-Za-z0-9._@+-]*(/[A-Za-z0-9_@+-][A-Za-z0-9._@+-]*)*")  # no part of it begins with a dot
BADGES = ("base",)  # tags that we give, not a card
ALIKE = str.maketrans("8435", "baes", "-")  # ba5e and base- look the same as base
ACCOUNTS = re.compile(r"https://(?:github\.com|codeberg\.org|gitlab\.com)/([^/]+)/")  # here the address says who the owner is; no other host is taken
HOST = r"https://([a-z0-9-]+\.)+[a-z][a-z0-9-]+"
REPO = re.compile(HOST + r"(/[A-Za-z0-9_~@+][A-Za-z0-9._~@:+-]*)+/?")
LINK = re.compile(HOST + r"(/[A-Za-z0-9._~@:+/%?=&,-]*)?")


def plain(address):
    """An address as it is compared: small letters, without .git and / at the end."""
    return address.strip().lower().rstrip("/").removesuffix(".git")


def blocked():
    """The list beside this file, one address or start of an address in each line."""
    return [plain(line) for line in (HERE / "blocked.txt").read_text("utf-8").splitlines() if line.strip()]


def readable(text, lines=False):
    return all(c.isprintable() or c == "\u200d" or lines and c == "\n" for c in text) and bool(text.strip())


def card(folder, place):
    """(the card as a dict with only the known fields, its mistakes as sentences). place: parts/OWNER/NAME.toml, which says the
    owner and the name; "full" is OWNER/NAME."""
    path = Path(folder, place)
    if path.is_symlink() or path.parent.is_symlink() or not path.is_file() or path.suffix != ".toml" or place.count("/") > 2:
        return {}, ["Only cards belong in parts/, as parts/OWNER/NAME.toml."]
    if place.count("/") == 1:
        return {}, [f"Cards have a folder for each owner now. Move this one to parts/OWNER/{safe(path.name)}, with your account as OWNER, "
                    "and take the lines name and by out."]
    if not (found := WHERE.fullmatch(place)):
        return {}, ["The folder is your account and the file is the name of the part, both with only a-z, 0-9 and -, at most 40 characters."]
    owner, name = found.groups()
    if owner == "monolith":
        return {}, ["The owner monolith is reserved for the pieces of Mono. Use your own account."]
    if path.stat().st_size > 6000:
        return {}, ["The file is too long; make it shorter than 6000 bytes."]
    try:
        given = tomllib.loads(path.read_text("utf-8"))
    except Exception as error:  # also far too deep brackets
        return {}, [f"This is not valid TOML: {ascii(str(error))[1:-1][:100]}. Compare it with the example in llms.txt."]
    data = {key: given[key] for key in (*MOST, "tags") if key in given}
    wrong = [f"{key} is {ascii(given[key])[:60]}, but the path of the card says {said}. Take the line {key} out." for key, said in
             (("name", name), ("by", owner)) if key in given and given[key] != said]
    wrong += [f"The line `{key} = \"...\"` is missing." for key in NEEDED if key not in data]
    for key, text in list(data.items()):
        most = MOST.get(key)
        if key == "tags" and isinstance(text, list):  # "#theme", as the pages show it, is theme
            text = [x.removeprefix("#") if isinstance(x, str) else x for x in text]
        if key == "tags":
            if not isinstance(text, list) or len(text) > 5 or not all(
                    isinstance(x, str) and re.fullmatch(r"[a-z0-9-]{1,20}", x) for x in text):
                wrong.append("tags must be a list of at most 5 words, each with only a-z, 0-9 and -, at most 20 characters.")
            elif taken := [x for x in text if x.translate(ALIKE) in BADGES]:
                wrong.append(f"The tag #{taken[0]} is reserved for the pieces of Mono. Take it out.")
            else:
                data[key] = list(dict.fromkeys(text))
                continue
        elif not isinstance(text, str):
            wrong.append(f"{key} must be text in quotes.")
        elif len(text.strip()) > most:
            wrong.append(f"{key} has {len(text.strip())} characters; make it at most {most}.")
        elif not readable(text, key == "about"):
            wrong.append(f"{key} must be plain text, " + ("not empty and without control characters." if key == "about" else "on one line and not empty."))
        elif key == "does" and "|" in text:
            wrong.append(f"{key} must not have a | in it.")
        elif key == "repo" and not REPO.fullmatch(text):
            wrong.append("repo must be the https address of a repository, such as https://codeberg.org/you/mono-memory.")
        elif key == "repo" and not ACCOUNTS.match(text):
            wrong.append("repo must be on github.com, codeberg.org or gitlab.com. There the address says whose part it is.")
        elif key in ("icon", "picture", "site") and not LINK.fullmatch(text):
            wrong.append(f"{key} must be an https address.")
        elif key == "path" and not FOLDER.fullmatch(text):
            wrong.append("path must be a folder in the repository, such as parts/rain, without / at the beginning or the end and without a name that begins with a dot.")
        elif key == "license" and not re.fullmatch(r"[A-Za-z0-9.+-]+", text):
            wrong.append("license must be one short word, such as MIT or Apache-2.0.")
        else:
            data[key] = text.strip()
            continue
        del data[key]
    if "repo" in data and any((plain(data["repo"]) + "/").startswith(line + "/") for line in blocked()):
        wrong.append("This repository is on the blocked list. Ask about it in an issue.")
    account = ACCOUNTS.match(data.get("repo", "") + "/")
    if account and (right := re.sub("[^a-z0-9-]", "-", account[1].lower())) != owner:
        wrong.append(f"The repository belongs to {safe(account[1])}, but the card is in parts/{owner}/. Move the card to parts/{right}/.")
    return {**data, "by": owner, "name": name, "full": f"{owner}/{name}"}, wrong


def places(folder):
    """Everything in parts/, as parts/OWNER/NAME.toml or whatever is there. A link to a folder is not followed."""
    top = Path(folder) / "parts"
    inside = [y for x in (top.iterdir() if top.is_dir() else ()) for y in (x.iterdir() if x.is_dir() and not x.is_symlink() else [x])]
    return sorted(str(x.relative_to(folder)) for x in inside)


def spot(data):
    """Where the code is, as it is compared: the repository and the folder in it. "" when the card has no good address."""
    return plain(data["repo"]) + "//" + data.get("path", "") if "repo" in data else ""


def twice(other):
    return f"This repository is already on the card {safe(other)}. Each part needs a repository of its own, or a folder of its own with path."


def cards(folder=HERE):
    """(all good cards by their full name, {file: its mistakes})."""
    good, wrong, seen = [], {}, {}
    for place in places(folder):
        try:
            data, mistakes = card(folder, place)
        except OSError:
            data, mistakes = {}, ["The file cannot be read."]
        if spot(data) and (other := seen.setdefault(spot(data), place)) != place:
            mistakes.append(twice(other))
        if mistakes:
            wrong[place] = mistakes
        else:
            good.append(data)
    return good, wrong


def safe(name):
    """A file name from a stranger, for a log or a page."""
    return re.sub(r"[^\w./-]", "?", name, flags=re.A)[:100]


if __name__ == "__main__":
    good, wrong = cards()
    for name, mistakes in wrong.items():
        print(*(f"{safe(name)}: {text}" for text in mistakes), sep="\n")
    print(f"{len(good)} good, {len(wrong)} with mistakes")
    sys.exit(bool(wrong))
