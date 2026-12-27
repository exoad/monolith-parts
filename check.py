"""Checks the cards by themselves: python3 check.py. Needs Python 3.11 or newer. Reads them, runs nothing, asks no server."""
import re, sys
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("This needs Python 3.11 or newer. The check on the pull request does the same.")
import tomllib

HERE = Path(__file__).resolve().parent
MOST = {"name": 40, "does": 80, "repo": 200, "by": 40,  # needed; with the most characters
        "about": 600, "icon": 300, "picture": 300, "license": 30, "site": 300}  # optional, as tags is
NEEDED = ("name", "does", "repo", "by")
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


def card(path):
    """(the card as a dict with only the known fields, its mistakes as sentences)."""
    if path.is_symlink() or not path.is_file() or path.suffix != ".toml":
        return {}, ["Only files with the name NAME.toml belong in parts/."]
    if path.stat().st_size > 6000:
        return {}, ["The file is too long; make it shorter than 6000 bytes."]
    try:
        given = tomllib.loads(path.read_text("utf-8"))
    except Exception as error:  # also far too deep brackets
        return {}, [f"This is not valid TOML: {ascii(str(error))[1:-1][:100]}. Compare it with the example in llms.txt."]
    data = {key: given[key] for key in (*MOST, "tags") if key in given}
    wrong = [f"The line `{key} = \"...\"` is missing." for key in NEEDED if key not in data]
    for key, text in list(data.items()):
        most = MOST.get(key)
        if key == "tags":
            if not isinstance(text, list) or len(text) > 5 or not all(
                    isinstance(x, str) and re.fullmatch(r"[a-z0-9-]{1,20}", x) for x in text):
                wrong.append("tags must be a list of at most 5 words, each with only a-z, 0-9 and -, at most 20 characters.")
            else:
                data[key] = list(dict.fromkeys(text))
                continue
        elif not isinstance(text, str):
            wrong.append(f"{key} must be text in quotes.")
        elif len(text.strip()) > most:
            wrong.append(f"{key} has {len(text.strip())} characters; make it at most {most}.")
        elif not readable(text, key == "about"):
            wrong.append(f"{key} must be plain text, " + ("not empty and without control characters." if key == "about" else "on one line and not empty."))
        elif key in ("does", "by") and "|" in text:
            wrong.append(f"{key} must not have a | in it.")
        elif key == "name" and (not re.fullmatch(r"[a-z0-9-]+", text) or text != path.stem):
            wrong.append("name must be the name of the file without .toml, with only a-z, 0-9 and -.")
        elif key == "repo" and not REPO.fullmatch(text):
            wrong.append("repo must be the https address of a repository, such as https://codeberg.org/you/mono-memory.")
        elif key in ("icon", "picture", "site") and not LINK.fullmatch(text):
            wrong.append(f"{key} must be an https address.")
        elif key == "license" and not re.fullmatch(r"[A-Za-z0-9.+-]+", text):
            wrong.append("license must be one short word, such as MIT or Apache-2.0.")
        else:
            data[key] = text.strip()
            continue
        del data[key]
    if "repo" in data and any((plain(data["repo"]) + "/").startswith(line + "/") for line in blocked()):
        wrong.append("This repository is on the blocked list. Ask about it in an issue.")
    return data, wrong


def twice(other):
    return f"This repository is already on the card {safe(other)}. Each part needs a repository of its own."


def cards(folder=HERE):
    """(all good cards by name, {file: its mistakes})."""
    good, wrong, seen = [], {}, {}
    for path in sorted((Path(folder) / "parts").iterdir()):
        try:
            data, mistakes = card(path)
        except OSError:
            data, mistakes = {}, ["The file cannot be read."]
        if "repo" in data and (other := seen.setdefault(plain(data["repo"]), path.name)) != path.name:
            mistakes.append(twice(other))
        if mistakes:
            wrong[path.name] = mistakes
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
