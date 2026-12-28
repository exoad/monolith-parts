"""Makes the pages from the cards: python3 site.py [WHERE TO]. Needs Python 3.11 or newer.
A card with a mistake is left out, and a picture that does not come is left out; the rest is built."""
import ast, base64, hashlib, html, json, keyword, re, shutil, subprocess, sys, time
from datetime import date
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
from check import BADGES, HERE, cards, safe
from links import BASE, INSIDE_BASE, SIZE, Bad, base, download, fetch, host, image, inside, version

SITE, LIST = "https://mono.exoad.net", "https://github.com/exoad/monolith-parts"
STYLE = "\n" + (HERE / "style.css").read_text("utf-8")  # the main page has the same text
THIRD = "Community generated content. Use at your own risk."
OLD = {"gruvbox": "exoad/gruvbox", "memory": "exoad/memory"}  # addresses from before the owners
PAGE, MOST = 20, 5  # rows on a page, and how many pages may stand below each other
SMALL = 200_000  # a larger picture is not in the lists: they show the name. The page of the part has it
SECONDS, AT_ONCE = 60, 32  # so long the repositories are asked, and so many at the same time
NAV = (("/docs/", "docs"), ("/parts/", "parts"), ("https://github.com/exoad/monolith-beta", "github"), ("https://discord.gg/Xgvx7bgr6V", "discord"))
SCRIPT = """
const all = s => [...document.querySelectorAll(s)], q = document.querySelector("#q")
const copy = b => {  // a line in a field, or the code of a piece
  b.hidden = false
  b.onclick = async () => {
    b.textContent = await navigator.clipboard.writeText(b.form ? b.previousElementSibling.value : b.parentElement.querySelector("code").textContent).then(() => "copied", () => "not copied")
    setTimeout(() => b.textContent = "copy", 2000)
  }
}
const wake = place => {  // what works better with the script: the copy buttons, and a tag as a search
  place.querySelectorAll("[data-copy]").forEach(copy)
  for (const a of place.querySelectorAll(".tags a")) a.href = "/parts/?q=%23" + a.pathname.split("/")[3]
}
wake(document)
const tagged = location.pathname.match(/^\\/parts\\/tag\\/([a-z0-9-]+)(?:\\/(\\d+))?$/)
if (tagged) location.replace("/parts/?q=%23" + tagged[1] + (tagged[2] ? "&page=" + tagged[2] : ""))
else if (!q) {  // the page of a part. It may have been opened as a panel before a reload: then the way back needs the list
  const here = location.pathname
  onpopstate = () => location.pathname !== here && location.reload()
  if (/^\\/parts\\/page\\/\\d+$/.test(here)) fetch("/parts/").then(got => got.text()).then(text => {  // more pages than there are
    const last = +new DOMParser().parseFromString(text, "text/html").querySelector("#all").dataset.last
    location.replace(last > 1 ? "/parts/page/" + last : "/parts/")
  })
} else {
  const plain = s => s.normalize("NFKD").replace(/\\p{M}/gu, "").toLowerCase(), size = SIZE_OF_PAGE
  const flat = s => plain(s).replace(/[-_]/g, "")
  const list = document.querySelector("#all"), key = q.form.querySelector("kbd"), panel = document.querySelector(".panel")
  const count = document.querySelector("#count"), end = document.querySelector("#end")
  const link = li => li.querySelector("a"), full = li => link(li).textContent
  const made = new Map([...list.children].map(li => [full(li), li]))  // every row there is, by its full name
  const words = () => plain(q.value).split(/\\s+/).filter(Boolean), asked = () => new URLSearchParams(location.search).get("q")?.trim() || ""
  const asks = () => Math.max(1, Math.trunc(new URLSearchParams(location.search).get("page") || (location.pathname.match(/page\\/(\\d+)$/) || [])[1])) || 1  // which page of it

  // all parts, for the search: one file, fetched when somebody wants to search
  const known = new Map()  // each tag, the most frequent first, and how many parts have it
  let index, coming, found  // found: what the list shows now, from the index; without it the rows come from the pages
  const everything = () => coming ??= fetch("/parts/index.json").then(got => got.ok ? got.json() : Promise.reject()).then(rows => {
    index = rows.map(row => {
      const [by, name, does, tags] = row
      return { row, full: by + "/" + name, base: by === "monolith", owner: flat(by), name: flat(name), path: flat(by + "/" + name),
        tags: tags.split(" ").filter(Boolean), tagged: flat(tags), does: plain(does) }
    })
    const count = {}
    for (const part of index) for (const tag of part.tags) count[tag] = (count[tag] || 0) + 1
    for (const [tag, n] of Object.entries(count).sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1))) known.set(tag, n)
  }).catch(() => { coming = null; return Promise.reject() })
  const el = (tag, name, ...inside) => {
    const it = document.createElement(tag)
    if (name) it.className = name
    it.append(...inside)
    return it
  }
  // the same row as row() in site.py makes
  const make = part => {
    const [by, name, does, tags, version, tile] = part.row, to = "/parts/" + part.full + "/", picture = String(tile).startsWith("picture")
    const img = (kind, wide) => {
      const it = el("img", kind)
      it.loading = "lazy"
      it.alt = ""
      if (wide) it.width = it.height = wide
      it.src = to + tile
      return it
    }
    const shot = picture ? img("shot") : typeof tile === "string" ? el("div", "shot word", img("icon", 64))
      : el("div", "shot word s" + tile, el("span", "", ...name.split(/(?<=[-_])/).flatMap((x, i) => i ? [el("wbr"), x] : [x])))
    if (!picture) shot.setAttribute("aria-hidden", "true")
    const a = el("a", "", el("span", "owner", by + "/"), name)
    a.href = to
    const chip = el("code", "", version), small = el("p", "small", tags.replace(/\\S+/g, "#$&"))
    return el("li", "card", shot, el("div", "what", el("h2", "", a), el("p", "", does)), el("div", "by", ...version ? [chip] : [], ...tags ? [small] : []))
  }
  const rows = parts => parts.map(part => made.get(part.full) || made.set(part.full, make(part)).get(part.full))
  // how well a word fits: the name, its beginning, somewhere in it or the owner, a tag, the description. "base" is only the pieces of Mono
  const rank = (part, x, y) => x === "base" ? part.base ? 3 : Infinity
    : y && (part.name === y || part.path === y) ? 0 : y && (part.name.startsWith(y) || y.includes("/") && part.path.startsWith(y)) ? 1
    : y && part.path.includes(y) ? 2 : y && part.tagged.includes(y) ? 3 : part.does.includes(x) ? 4 : undefined
  // one letter wrong, missing, too many or two swapped, from 4 letters on; from 8 on twice
  const slip = (a, b) => {
    const most = a.length > 7 ? 2 : a.length > 3 ? 1 : 0
    if (!most || Math.abs(a.length - b.length) > most) return false
    let old, last = Array.from({ length: b.length + 1 }, (_, j) => j)
    for (let i = 1; i <= a.length; i++) {
      const now = [i]
      for (let j = 1; j <= b.length; j++) {
        now[j] = Math.min(last[j] + 1, now[j - 1] + 1, last[j - 1] + (a[i - 1] !== b[j - 1]))
        if (old && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) now[j] = Math.min(now[j], old[j - 2] + 1)
      }
      if (Math.min(...now) > most) return false
      old = last
      last = now
    }
    return last[b.length] <= most
  }
  const like = (part, y) => [part.name, part.path, part.owner, ...part.row[1].split(/[-_]/), ...part.tags].some(b => slip(y, b))
  const search = w => {
    const tags = w.filter(x => x[0] === "#").map(x => x.slice(1)), free = w.filter(x => x[0] !== "#").map(x => [x, flat(x)])
    const some = index.filter(part => tags.every(t => !t || (known.has(t) ? part.tags.includes(t) : part.tags.some(x => x.startsWith(t)))))
    if (!free.length) return some
    const whole = free.map(x => x[1]).join("")
    const fits = loose => some.map(part => {
      let sum = 0
      for (const [x, y] of free) sum += rank(part, x, y) ?? (loose && like(part, y) ? 5 : Infinity)
      if (loose && free.length > 1 && like(part, whole)) sum = Math.min(sum, 5)
      return [part, part.name === whole && sum < Infinity ? 0 : sum]
    }).filter(x => x[1] < Infinity).sort((a, b) => a[1] - b[1]).map(x => x[0])
    const good = fits()
    return good.length ? good : fits(true)
  }

  // a tag that is being typed: those that begin so stand in the row of tags
  const row = document.querySelector(".bar .tags"), often = [...row.childNodes], tag = a => new URLSearchParams(a.search).get("q")
  const begun = w => w.at(-1)?.[0] === "#" && !known.has(w.at(-1).slice(1)) && !/\\s$/.test(q.value)
  const offers = w => begun(w) ? [...known].filter(([t]) => t.startsWith(w.at(-1).slice(1)) && !w.includes("#" + t)) : []
  const take = t => {  // put a tag into the field, or take it out
    const w = words()
    if (begun(w)) w.pop()
    q.value = (w.includes(t) ? w.filter(x => x !== t) : [...w.filter(x => "#" + x !== t), t]).join(" ")
    typing = 0
    show()
    keep("pushState")
  }
  const mark = () => {
    if (!window.Highlight) return
    const marks = [], w = words().filter(x => x !== "#")
    if (w.length) for (const el of list.querySelectorAll("a, p")) {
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
  // the list shows the pages from `at` to `upto` of what the field asks for; without a search their rows come from the pages themselves
  const own = +list.dataset.page, plainly = { at: own, upto: own, rows: [...list.children] }
  let at = own, upto = own, turn = 0
  const last = () => found ? Math.ceil(found.length / size) : +list.dataset.last
  const address = n => found ? "/parts/?q=" + encodeURIComponent(q.value.trim()) + (n > 1 ? "&page=" + n : "") : n > 1 ? "/parts/page/" + n : "/parts/"
  // draws page n of what the field asks for; then goes to `to`, a row and its height in the window
  const show = (n = 1, to) => {
    const w = words(), mine = ++turn
    const offered = offers(w)
    row.replaceChildren(...begun(w) && index ? offered.slice(0, 50).flatMap(([t, n]) => {
      const a = el("a", "", `#${t}\\u00a0${n}`)
      a.href = "/parts/?q=%23" + t
      return [a, " "]
    }) : often)
    for (const a of row.querySelectorAll("a")) w.includes(tag(a)) ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current")
    if (w.length && !index) {
      count.textContent = "searching"
      return everything().then(() => mine === turn && show(n, to), () => {
        if (mine === turn) count.textContent = "Not loaded. Type again."
      })
    }
    found = w.length ? search(w) : null
    if (found) at = upto = Math.max(1, Math.min(n, last()))
    else ({ at, upto } = plainly)
    const was = new Map([...list.children].map(li => [li, li.getBoundingClientRect()]))
    const order = found ? rows(found.slice((at - 1) * size, at * size)) : plainly.rows
    if (order.length !== list.children.length || order.some((li, i) => li !== list.children[i])) list.replaceChildren(...order)
    const now = order.map(li => li.getBoundingClientRect())
    if (!to) order.forEach((li, i) => {
      li.getAnimations().forEach(x => x.cancel())
      const a = was.get(li), b = now[i], by = a && a.y - b.y
      if (b.y > innerHeight || a && !by) return
      li.animate(a ? [{ transform: `translateY(${by}px)` }, {}] : [{ opacity: 0 }, {}], { duration: 200, easing: "ease-out" })
    })
    mark()
    count.textContent = (begun(w) ? offered.length + (offered.length === 1 ? " tag, " : " tags, ") : "") + (found ? found.length + (found.length === 1 ? " part" : " parts") : count.dataset.all)
    document.querySelector("#none").hidden = !found || found.length > 0
    if (to && made.get(to.row)?.isConnected) scrollBy(0, made.get(to.row).getBoundingClientRect().top - to.top)
    turned()
    look()
    if (n !== at && found) save()  // there are not so many pages
  }

  // the numbers above and below the list, as pager() in site.py makes them, and the page that is seen as a field. Both are drawn from `now`
  let now = own, drawn = ""
  const loaded = () => upto >= last() || upto - at >= MOST - 1  // scrolling brings no more rows
  // the last row that begins above a line. The line is the middle of the window, and moves to its edge at both ends of the page: there the
  // first and the last page count, however short they are
  const seen = () => {
    const half = innerHeight / 2, left = document.documentElement.scrollHeight - innerHeight - scrollY
    const line = scrollY < half ? scrollY : loaded() && left < half ? innerHeight - left : half
    return [...list.children].findLast(li => li.getBoundingClientRect().top < line) || list.firstElementChild
  }
  const here = () => Math.min(upto, at + Math.max(0, Math.floor([...list.children].indexOf(seen()) / size)))
  const within = text => {  // the page that somebody means, or nothing
    const n = Math.trunc(text.trim() ? +text : NaN)
    return Number.isNaN(n) ? null : Math.max(1, Math.min(n, last()))
  }
  const visit = n => {  // without a search a page is an address like any other
    if (!words().length) return location.assign(address(n))
    show(n)
    keep("pushState")
    top()
    up()
  }
  const fields = all(".pages").map(place => {
    const field = el("input")
    field.inputMode = "numeric"
    field.autocomplete = "off"
    const back = () => { field.value = now }
    field.onfocus = () => requestAnimationFrame(() => field.select())
    field.onblur = () => { back(); drawn = ""; turned() }
    field.onkeydown = event => {
      const by = { ArrowUp: 1, ArrowDown: -1 }[event.key], n = within(field.value)
      if (event.key === "Escape") back(), field.select()
      else if (by) field.value = within(String((n ?? now) + by)), field.select()
      else if (event.key === "Enter") {
        back()
        field.blur()
        if (n && n !== now) visit(n)
      } else return
      event.preventDefault()
    }
    return [place, field]
  })
  const turned = () => {
    if (fields.some(x => x[1] === document.activeElement)) return  // somebody types a number
    now = here()
    const end = last(), numbers = []
    for (const n of [...new Set([1, now - 1, now, now + 1, end])].filter(n => n > 0 && n <= end)) {
      const gap = n - (numbers.at(-1) ?? 0) - 1
      if (gap) numbers.push(gap === 1 ? n - 1 : "…")
      numbers.push(n)
    }
    if (drawn === (drawn = [address(0), now, ...numbers].join(" "))) return
    const to = (n, text = n) => {
      const a = el("a", "", text)
      a.href = address(n)
      return a
    }
    for (const [place, field] of fields) {
      const on = place.contains(document.activeElement) && document.activeElement.textContent
      field.value = now
      field.style.width = `calc(${String(end).length}ch + 1rem)`
      field.setAttribute("aria-label", "page, of " + end)
      place.hidden = end < 2
      place.replaceChildren(...now > 1 ? [to(now - 1, "previous")] : [], ...numbers.map(n => n === now ? field : el("span", "", n === "…" ? n : to(n))), ...now < end ? [to(now + 1, "next")] : [])
      if (on) ([...place.querySelectorAll("a")].find(a => a.textContent === on) || place.querySelector("a")).focus({ preventScroll: true })
    }
  }

  // more rows when the end comes near: up to MOST pages stand below each other, then the numbers lead on
  let busy
  const more = () => busy ??= (async () => {
    if (upto >= last()) return
    const was = found, n = upto + 1
    if (found) list.append(...rows(found.slice(upto * size, n * size)))
    else {
      const got = await fetch(address(n))
      if (!got.ok) throw 0
      const page = new DOMParser().parseFromString(await got.text(), "text/html")
      if (found !== was) return  // a search was faster
      for (const li of page.querySelectorAll("#all > li")) if (!made.get(full(li))?.isConnected) made.set(full(li), li), list.append(document.adoptNode(li))
      Object.assign(plainly, { upto: n, rows: [...list.children] })
    }
    upto = n
    mark()
  })().finally(() => busy = null)
  const eye = new IntersectionObserver(seen => {
    if (seen.at(-1).isIntersecting && !loaded() && !halt) more().then(look, () => {})  // it did not come: the numbers are still there
  }, { rootMargin: "0px 0px 800px" })
  let halt = !!location.hash, was = scrollY  // somebody went to "Add yours", below the list: no more rows before they scroll up
  onhashchange = () => { halt = !!location.hash; was = scrollY }
  const look = () => { eye.unobserve(end); eye.observe(end) }

  // the address follows the page that is seen, and keeps the row that is seen and its height in the window
  let resting
  const save = () => {
    clearTimeout(resting)
    if (part() || asked() !== q.value.trim() || words().length && !found) return
    turned()
    const li = seen(), to = address(now)
    history.replaceState(li && scrollY ? { row: full(li), top: li.getBoundingClientRect().top } : {}, "", to + location.hash)
  }
  history.scrollRestoration = "manual"
  onscroll = () => {
    if (halt && scrollY < was) halt = false, look()
    was = scrollY
    turned()
    clearTimeout(resting)
    resting = setTimeout(save, 200)
  }
  onpagehide = save

  let typing = 0, timer
  const keep = how => {
    clearTimeout(timer)
    const to = q.value.trim() ? "/parts/?q=" + encodeURIComponent(q.value.trim()) + (at > 1 && found ? "&page=" + at : "") : address(at)
    if (to !== location.pathname + location.search) history[how](null, "", to)
    save()
  }
  const settle = () => { if (asked() !== q.value.trim() && !part()) keep(typing++ ? "replaceState" : "pushState") }
  let first = true, stay = false
  const read = () => {
    const name = part()
    if (name) return step(name)
    const still = stay || panel.open, state = history.state, to = state?.row && state, n = asks()
    stay = false
    if (panel.open) aside(() => panel.close())
    clearTimeout(timer)
    typing = 0
    if (!asked() && (n < plainly.at || n > plainly.upto)) return location.replace(address(Math.min(n, +list.dataset.last)))  // rows that are not here
    if (first || asked() !== q.value.trim() || n < at || n > upto) {
      q.value = asked()
      show(n, to)
    } else if (still) save()
    else if (to && made.get(to.row)?.isConnected) scrollBy(0, made.get(to.row).getBoundingClientRect().top - to.top)
    else scrollTo(0, 0)
    first = false
  }

  // the panel: the address is that of the part while it is open, and its contents are those of its own page
  const part = () => (location.pathname.match(/^\\/parts\\/([a-z0-9-]+\\/[a-z0-9_-]+)\\/$/) || [])[1]
  const title = document.title, inside = panel.querySelector("#inside"), articles = new Map()
  let open  // the row that belongs to it
  const load = to => {
    if (!articles.has(to)) articles.set(to, fetch(to).then(got => got.ok ? got.text() : Promise.reject())
      .then(text => new DOMParser().parseFromString(text, "text/html").querySelector("article")))
    articles.get(to).catch(() => articles.delete(to))
    return articles.get(to)
  }
  const near = by => list.children[[...list.children].indexOf(open) + by]
  const step = async (name, way = 0) => {
    const li = made.get(name), to = "/parts/" + name + "/", was = open
    if (!li?.isConnected) return location.reload()
    open = li
    let page
    try { page = await load(to) } catch { return location.assign(to) }
    if (open !== li) return
    if (part() !== name) {
      save()
      history[part() ? "replaceState" : "pushState"](null, "", to)
    }
    document.title = name + " · Parts · Monolith"
    inside.replaceChildren(document.importNode(page, true))
    wake(inside)
    panel.querySelector("#third").hidden = name.startsWith("monolith/")
    was?.classList.remove("on")
    li.classList.add("on")
    if (!panel.open) aside(() => panel.showModal())
    li.scrollIntoView({ block: "nearest" })
    panel.querySelector("#before").disabled = !near(-1)
    panel.querySelector("#after").disabled = !near(1) && upto >= last()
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
  const go = async by => {
    if (by > 0 && !near(by)) await more().catch(() => {})
    if (open && near(by)) step(full(near(by)), by)
  }
  panel.querySelector("#before").onclick = () => go(-1)
  panel.querySelector("#after").onclick = () => go(1)
  panel.querySelector("#close").onclick = () => aside(() => panel.close())
  panel.oncancel = event => { event.preventDefault(); aside(() => panel.close()) }
  panel.onclick = event => { if (event.target === panel && event.clientX < panel.getBoundingClientRect().left) aside(() => panel.close()) }
  panel.onkeydown = event => {
    if (event.target.matches("input, .lines") || event.ctrlKey || event.metaKey || event.altKey) return
    if (event.key === "ArrowLeft") go(-1)
    if (event.key === "ArrowRight") go(1)
  }
  panel.onclose = () => {
    document.title = title
    if (part()) stay = true, history.back()
    if (open) link(open).focus({ preventScroll: true }), open.scrollIntoView({ block: "nearest" })
    open?.classList.remove("on")
    open = null
  }
  let soon  // the pointer rests on a row: get its page now
  list.onpointerover = list.onfocusin = event => {
    const li = event.target.closest(".card")
    clearTimeout(soon)
    if (li) soon = setTimeout(() => load(link(li).pathname).catch(() => {}), 80)
  }

  // the arrows go from row to row
  list.onkeydown = async event => {
    if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return
    const by = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -1, ArrowDown: 1 }[event.key], li = event.target.closest(".card")
    if (!by) return
    event.preventDefault()
    if (by > 0 && !li.nextElementSibling) await more().catch(() => {})
    const to = by > 0 ? li.nextElementSibling : li.previousElementSibling
    if (to) link(to).focus()
    else if (event.key === "ArrowUp") q.focus()
  }
  list.addEventListener("focusin", () => key.textContent = "arrows, Enter")
  list.addEventListener("focusout", () => key.textContent = "/")
  q.onfocus = () => { everything().catch(() => {}) }
  const up = () => {  // to the first row, below the field
    const by = list.getBoundingClientRect().top - q.form.offsetHeight
    if (by < 0) scrollBy(0, by - 24)
  }
  q.oninput = () => {
    show()
    up()
    clearTimeout(timer)
    timer = setTimeout(settle, 300)
  }
  q.onchange = settle
  const top = () => (begun(words()) && row.querySelector("a") || list.querySelector("a"))?.focus()
  const complete = () => {
    const [one] = offers(words())
    if (one) take("#" + one[0]), q.value += " "
    return one
  }
  q.form.onsubmit = event => { event.preventDefault(); complete() || top() }
  q.onkeydown = event => {
    if (event.key === "ArrowDown") event.preventDefault(), top()
    if (event.key === "Tab" && !event.shiftKey && complete()) event.preventDefault()
  }
  q.form.hidden = false
  onpopstate = read
  onpageshow = event => { if (event.persisted) read() }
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
      settle()
      return step(full(li))
    }
    const number = event.target.closest(".pages a")
    if (number && words().length) {  // without a search it is a link like any other
      event.preventDefault()
      return visit(+new URL(number.href).searchParams.get("page") || 1)
    }
    const a = event.target.closest(".bar .tags a")
    if (!a) return
    event.preventDefault()
    if (begun(words())) q.focus()  // the row changes under it
    take(tag(a))
    q.scrollIntoView({ block: "nearest" })
  }
  read()
  look()
}
""".replace("SIZE_OF_PAGE", str(PAGE)).replace("MOST", str(MOST))
e = html.escape


def sha(text):
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"


# what gets a color in the code of a piece; the names are classes in style.css
COLORS = re.compile(r"""(?P<str>\b[rbfuRBFU]{1,2}(?=["'])(?:QUOTED)|(?:QUOTED))|(?P<note>\#[^\n]*)|(?P<key>\b(?:WORDS)\b)|(?P<num>\b(?:\d[\w.]*|True|False|None)\b)|(?P<call>\b\w+(?=\())"""
                    .replace("QUOTED", r'''"{3}(?:[^\\]|\\[\s\S])*?"{3}|\'{3}(?:[^\\]|\\[\s\S])*?\'{3}|"(?:[^"\\\n]|\\[\s\S])*"|\'(?:[^\'\\\n]|\\[\s\S])*\'''')
                    .replace("WORDS", "|".join(x for x in keyword.kwlist if x.islower())))


def colored(code):
    """Python as HTML. Only spans are added, so that what is copied stays the plain text."""
    out, at = [], 0
    for found in COLORS.finditer(code):
        out += [e(code[at:found.start()], False), f'<span class="{found.lastgroup}">{e(found[0], False)}</span>']
        at = found.end()
    return "".join(out) + e(code[at:], False)


def says(source):
    """What a piece does, from the beginning of its docstring: its first sentence, at most 80 characters, cut where a clause ends."""
    text = " ".join((ast.get_docstring(ast.parse(source)) or "").split("\n\n")[0].split())
    text = re.split(r"(?<=[.!?]) ", text)[0].rstrip(".")
    if len(text) <= 80:
        return text
    ends = [text[:x.start()] for x in re.finditer(r"[:;,] ", text[:82])]
    whole = [x for x in ends if len(x) >= 20 and x.count("(") == x.count(")") and x.count("`") % 2 == 0]
    colon = [x for x in whole if text[len(x)] in ":;"]
    return (colon or whole or [text[:79].rsplit(" ", 1)[0] + "…"])[-1]


def pieces():
    """The pieces of Mono as parts of the owner monolith. None when their repository does not answer: the rest is built."""
    try:
        sources, now = base(), version(BASE)
    except (Bad, OSError, UnicodeError) as error:
        print(f"built without the pieces of Mono: the repository {error}")
        return []
    out = []
    for name, source in sources.items():
        try:
            does = says(source).replace("|", "/") or "A piece of Mono"
        except (SyntaxError, ValueError, RecursionError) as error:
            print(f"left out monolith/{name}: {type(error).__name__}")
            continue
        out.append({"by": "monolith", "name": name, "full": f"monolith/{name}", "does": does, "repo": BASE, "path": f"{INSIDE_BASE}/{name}.py",
                    "license": "Apache-2.0", "tags": ["base"], "version": now, "source": source, "files": {}, "zip": None})
    return out


def mark(text):
    return hashlib.sha256(text.encode()).hexdigest()[:8]


def page(path, title, about, body, third=True, whole=False, here=False):
    """here: a page of the list, so the word for the list is no way back. whole: with the style and the script in it, for the page that people see first. The others share two files."""
    style = f"<style>{STYLE}</style>" if whole else f'<link rel="stylesheet" href="/parts/style.css?{mark(STYLE)}">'
    script = f"<script>{SCRIPT}</script>" if whole else f'<script src="/parts/script.js?{mark(SCRIPT)}"></script>'
    links = "".join(f'<a href="{to}"{" aria-current=true" * (here and to == "/parts/")}>{word}</a>' for to, word in NAV)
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
{style}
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
{f'<p class="all"><small>{THIRD}</small></p>' if third else ""}
<p>For agents: <a href="/parts/llms.txt">steps</a>, <a href="/parts.txt">list</a></p>
<p><i>site made with zero bullshit</i></p>
</footer>
{script}
</body>
</html>
"""


def link(address):
    return f'<a href="{e(address)}" rel="nofollow ugc noopener">{e(address.removeprefix("https://"))}</a>'


def icon(part, size):
    return f'<img class="icon" src="/parts/{part["full"]}/{part["files"]["icon"]}" width="{size}" height="{size}" alt="" loading="lazy">' if "icon" in part["files"] else ""


def ask(sentence):
    """The button only works with the script, which shows it."""
    return (f'<p>Tell your Mono</p>\n<form>\n<input readonly value="{e(sentence)}" aria-label="Prompt">\n'
            f'<button type="button" data-copy hidden>copy</button>\n</form>')


def get(part):
    return f"Get {part['full']} from {SITE}/parts"


def called(part):
    """The full name, the owner quieter."""
    return f'<span class="owner">{part["by"]}/</span>{part["name"]}'


def tags(names):
    return " ".join(f'<a href="/parts/tag/{name}">#{name}</a>' for name in names)


def fetched(part, out):
    """Put the icon and the picture of a part beside its page, and find out its version and whether there is a zip."""
    part["zip"], part["version"], part["asked"] = download(part["repo"]), version(part["repo"], part.get("path", ""), part["name"]), int(time.time())
    copied(part, out, {key: part[key] for key in SIZE if key in part})


def copied(part, out, pictures):
    folder, part["files"] = out / "parts" / part["full"], {}
    for key, address in pictures.items():
        try:
            data, ending = image(address, SIZE[key])
            (folder / f"{key}.{ending}").write_bytes(data)
            part["files"][key] = f"{key}.{ending}"
            if key == "picture":
                part["large"] = len(data) > SMALL
        except Exception as error:
            print(f"{part['full']}: built without its {key}, it {error if isinstance(error, Bad) else type(error).__name__}")


KEEP = "zip", "version", "asked", "files"


def card_mark(part):
    return mark("\n".join(part.get(key, "") for key in ("repo", "path", "icon", "picture")))


def last():
    """What the build before this one found out, from the site: {full name: a dict with KEEP and the mark of the card}."""
    try:
        status, _, data = fetch(f"{SITE}/parts/build.json", 20_000_000)
        return {name: was for name, was in json.loads(data).items() if set(KEEP) < set(was)} if status == 200 else {}
    except (Bad, ValueError, AttributeError, TypeError):
        return {}


def ask_all(parts, out):
    """Ask the repositories, new and changed cards first, then those that were asked longest ago. When the time is over, the rest
    stays as the last build had it, so that the build takes about as long with thousands of parts."""
    before, until = last(), time.monotonic() + SECONDS
    known = {x["full"]: was for x in parts if (was := before.get(x["full"])) and was["mark"] == card_mark(x)}

    def one(part):
        was = known.get(part["full"])
        (out / "parts" / part["full"]).mkdir(parents=True)
        if time.monotonic() < until:
            return fetched(part, out)
        part.update({key: was[key] for key in KEEP} if was else {"zip": None, "version": None, "asked": 0})
        copied(part, out, {key: f"{SITE}/parts/{part['full']}/{file}" for key, file in was["files"].items() if key in SIZE} if was else {})
        return True
    with ThreadPoolExecutor(AT_ONCE) as pool:
        later = sum(map(bool, pool.map(one, sorted(parts, key=lambda x: known.get(x["full"], {"asked": 0})["asked"]))))
    if later:
        print(f"{later} parts are as in the last build, there was no time to ask")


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


# how wide the letters of parts.woff2 are, in hundredths of their height, and the sizes that style.css has for .s1 to .s6
WIDE = {**dict.fromkeys("abcdefghijklmnopqrstuvwxyz0123456789-_", 43), **dict.fromkeys("mw", 64), **dict.fromkeys("ijlt1", 24), **dict.fromkeys("fr-_", 38)}
SIZES = 26, 22, 18, 15, 12, 10


def step(name):
    """The largest size, from 1, at which a name fits into its tile of 100 by 62; it may break after - and _."""
    words = [sum(WIDE[c] for c in word) / 100 for word in re.findall("[^-_]*[-_]?", name) if word]
    for number, size in enumerate(SIZES, 1):
        lines, at = 1, 0
        for word in words:
            lines, at = (lines, at + word) if at + word <= 88 / size else (lines + 1, word)
        if max(words) <= 88 / size and lines * size <= 52:
            return number
    return len(SIZES)  # here a word may break anywhere


def tile(part):
    """What stands for a part in a list: the file of its picture, or of its icon, or the size of its name."""
    files = part["files"]
    return files["picture"] if "picture" in files and not part["large"] else files.get("icon") or step(part["name"])


def shot(part, small=False):
    """The picture of a part, or its name in its place. small: for a list, without large pictures."""
    if "picture" in part["files"] and not (small and part["large"]):
        return f'<img class="shot" src="/parts/{part["full"]}/{part["files"]["picture"]}" alt=""{" loading=lazy" * small}>'
    name = re.sub("([-_])(?=.)", r"\1<wbr>", part["name"])
    return f'<div class="shot word s{step(part["name"])}" aria-hidden="true">{icon(part, 64)}<span>{name}</span></div>'


def card(part):
    """One part on the main page while they move. The whole card is its link."""
    return f"""<li class="card">
{shot(part, True)}
<h3><a href="/parts/{part["full"]}/">{called(part)}</a></h3>
<p>{e(part["does"])}</p>
</li>"""


def row(part, head):
    """One part in a list. The whole row is its link. The script makes the same from a line of index.json."""
    sign, names = tile(part), part.get("tags", [])
    small = f'<div class="shot word" aria-hidden="true">{icon(part, 64)}</div>' if str(sign).startswith("icon") else shot(part, True)
    said = f'<code>{e(part["version"][0])}</code>' if part["version"] else ""
    said += f'<p class="small">{" ".join("#" + x for x in names)}</p>' if names else ""
    return (f'<li class="card">{small}<div class="what"><{head}><a href="/parts/{part["full"]}/">{called(part)}</a></{head}>'
            f'<p>{e(part["does"])}</p></div><div class="by">{said}</div></li>')


def index(good):
    """All parts for the search, one line each."""
    return "[\n" + ",\n".join(json.dumps([x["by"], x["name"], x["does"], " ".join(x.get("tags", [])), (x["version"] or [""])[0], tile(x)],
                                           ensure_ascii=False, separators=(",", ":")) for x in good) + "\n]\n"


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
    names, own = part.get("tags", []), "source" in part
    picture = f'<a href="/parts/{part["full"]}/{part["files"]["picture"]}" aria-label="Picture">{shot(part)}</a>' if "picture" in part["files"] else shot(part)
    facts = [("license", e(part.get("license", "none given")))]
    if part["version"]:
        said, day = part["version"]
        facts.append(("version", f"<code>{e(said)}</code>" + (f" {date.fromisoformat(day).day} {date.fromisoformat(day):%B %Y}" if day else "")))
    facts += [("site", link(part["site"]))] if "site" in part else []
    facts += [("tags", f'<span class="tags">{tags(names)}</span>')] if names else []
    about = f'<p class="about">{e(part["about"])}</p>\n' if "about" in part else ""
    zipped = f'\n<span><a href="{e(part["zip"])}" rel="nofollow ugc noopener">zip</a>{" whole repository" * ("path" in part)}</span>' if part["zip"] else ""
    where = inside(part["repo"], part.get("path", ""))
    place, folder = host(part["repo"]), f' <code>{e(part["path"])}</code>' if "path" in part and not own else ""
    if own:
        lines = part["source"].rstrip("\n").split("\n")
        about = (f'<div class="code"><button type="button" data-copy hidden>copy</button><div class="lines" tabindex="0" role="region" aria-label="Code">\n'
                 f'<pre aria-hidden="true">{chr(10).join(map(str, range(1, len(lines) + 1)))}</pre><pre><code>{colored(chr(10).join(lines))}</code></pre>\n</div></div>\n')
    return f"""<article{"" if own else ' class="two part"'}>
{"" if own else f"<div>{picture}</div>"}
<div>
<h1 id="name">{icon(part, 32) if "picture" in part["files"] else ""} {called(part)}</h1>
<p>{e(part["does"])}</p>
<dl class="facts">
{"".join(f"<div><dt>{key}</dt><dd>{value}</dd></div>" for key, value in facts)}
</dl>
<div class="ways">
{ask(get(part))}
<p><span><a href="{e(where)}" rel="nofollow ugc noopener">{"github" if place == "GitHub" else e(place)}</a>{folder}</span>{zipped}</p>
</div>
</div>
{about}</article>"""


def one(part, good, tagged):
    """The page of one part."""
    name = part["full"]
    same = Counter(x for tag in set(part.get("tags", [])) - set(BADGES) for x in tagged[tag] if good[x] is not part)
    near = [good[x] for x in sorted(same, key=lambda x: (-same[x], x))[:3]]
    more = '\n<section>\n<h2>Same tags</h2>\n' + rows(near) + "\n</section>" if near else ""
    return page(f"parts/{name}/", f"{name} · Parts · Monolith", part["does"], f"{article(part)}{more}", "source" not in part)


def address(number, tag=None):
    return (f"/parts/tag/{tag}" + f"/{number}" * (number > 1)) if tag else f"/parts/page/{number}" if number > 1 else "/parts/"


def pager(number, last, tag=None):
    """The numbers above and below the list. The script draws the same."""
    if last < 2:
        return '<nav class="pages" aria-label="Pages of the list" hidden></nav>'
    some, out = sorted({1, number - 1, number, number + 1, last} & set(range(1, last + 1))), []
    for before, n in zip([0, *some], some):
        out += [n - 1] if n - before == 2 else ["…"] if n - before > 2 else []
        out.append(n)
    links = [f'<span>{n if n == "…" else f"""<b aria-current="page">{n}</b>""" if n == number else f"""<a href="{address(n, tag)}">{n}</a>"""}</span>' for n in out]
    links = [f'<a href="{address(number - 1, tag)}">previous</a>'] * (number > 1) + links + [f'<a href="{address(number + 1, tag)}">next</a>'] * (number < last)
    return f'<nav class="pages" aria-label="Pages of the list">{" ".join(links)}</nav>'


def everything(good, often, number, last, tag=None):
    """A page of the list, or of the parts with one tag. The script adds the rows of the next ones to it; for a tag it goes to the search."""
    first, start = number == 1 and not tag, PAGE * (number - 1)
    said = f"{len(good)} part{'s' * (len(good) != 1)}"
    title = f"#{tag}" * bool(tag) or "Parts"
    title += f", page {number}" * (number > 1)
    head = f"""<div class="head">
<h1 class="name">Parts</h1>
<p class="text">Things other people's Monos built. <a href="#add">add yours</a></p>
</div>""" if first else '<h1 class="name">Parts</h1>'
    add = f"""
<section class="two how" id="add">
<h2>Add yours</h2>
<div>
{ask(f"Share my NAME part. Follow {SITE}/parts/llms.txt")}
<p>Nothing becomes public without your yes.</p>
<p><a href="{LIST}">by hand</a></p>
</div>
</section>""" if first else ""
    return page(address(number, tag).removeprefix("/"), f"{title} · Monolith", "Things other people's Monos built.", f"""{head}
<form class="search" role="search" hidden>
<label class="unseen" for="q">Search</label>
<input id="q" type="search" placeholder="Search" autocomplete="off" autocapitalize="none" spellcheck="false" aria-keyshortcuts="/"><kbd aria-hidden="true">/</kbd>
</form>
<div class="bar">
<p id="count" role="status" data-all="{said}">{said}</p>
{pager(number, last, tag)}
<p class="tags">{tags(often).replace(f'/{tag}"', f'/{tag}" aria-current="true"')}</p>
</div>
<p id="none" hidden>Nothing found. <a href="/parts/#add">add yours</a></p>
{rows(good[start:start + PAGE], "h2", f' id="all" data-page="{number}" data-last="{last}"')}
<div id="end"></div>
{pager(number, last, tag)}{add}
<dialog class="panel" aria-labelledby="name">
<div class="bar"><button type="button" id="before">previous</button><button type="button" id="after">next</button><button type="button" id="close">close</button></div>
<div id="inside"></div>
<p id="third"><small>{THIRD}</small></p>
</dialog>""", whole=first, here=not tag)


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
    ask_all(good, out)
    found = {x["full"]: {"mark": card_mark(x), **{key: x[key] for key in KEEP}} for x in good}
    (out / "parts").mkdir(parents=True, exist_ok=True)
    (out / "parts/new.html").write_text(newest(good), "utf-8")  # for the main page
    theirs, own = good, pieces()  # the list has what people built, the newest first; the search, the tags and the agents have all
    good = sorted(good + own, key=lambda x: (x["name"], x["by"]))
    for part in own:
        (out / "parts" / part["full"]).mkdir(parents=True)
    tagged = {}
    for number, part in enumerate(good):
        for tag in part.get("tags", []):
            tagged.setdefault(tag, []).append(number)
    for part in good:
        (out / "parts" / part["full"] / "index.html").write_text(one(part, good, tagged), "utf-8")
    often = sorted(tagged, key=lambda tag: (-len(tagged[tag]), tag))
    for tag in (None, *often):
        some = [good[x] for x in tagged[tag]] if tag else theirs
        pages = max(1, -(-len(some) // PAGE))
        for number in range(1, pages + 1):  # there may be owners called page and tag: their parts are folders there, our pages files
            file = out / ("parts/index.html" if number == 1 and not tag else address(number, tag)[1:] + ".html")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(everything(some, often[:12], number, pages, tag), "utf-8")
    (out / "parts/index.json").write_text(index(good), "utf-8")
    (out / "parts/build.json").write_text(json.dumps(found, separators=(",", ":")), "utf-8")  # for the next build
    (out / "parts/style.css").write_text(STYLE, "utf-8")
    (out / "parts/script.js").write_text(SCRIPT, "utf-8")
    (out / "404.html").write_text(page("parts/", "404 · Parts · Monolith", "Not here.", '<h1 class="name">404</h1>'), "utf-8")
    for file in ("llms.txt", "font/parts.woff2", "font/OFL.txt"):
        shutil.copyfile(HERE / file, out / "parts" / Path(file).name)
    (out / "parts.txt").write_text(f"# owner/name | what it does | repository | tags | license | version | path. How to get or share one: {SITE}/parts/llms.txt\n" + "".join(
        " | ".join([x["full"], x["does"], x["repo"], ", ".join(x.get("tags", [])) or "no tags", x.get("license", "no license given"), " ".join(x["version"] or ["no version"]).strip(), x.get("path", "the whole repository")]) + "\n"
        for x in sorted(good, key=lambda x: "source" in x)), "utf-8")  # for agents: the pieces of Mono after what people built
    there, pages = {x["full"] for x in good}, max(1, -(-len(theirs) // PAGE))
    (out / "_redirects").write_text("".join(f"/parts/{old}{end} /parts/{new}/ 301\n" for old, new in OLD.items() if new in there for end in ("", "/"))
                                    + "/parts/monolith /parts/tag/base 302\n/parts/monolith/ /parts/tag/base 302\n" * bool(own)
                                    + "".join(f"/parts/page/{n} /parts/ 302\n" for n in range(pages + 1, 5)), "utf-8")  # there were four pages once
    (out / "_headers").write_text(f"""/*
  Content-Security-Policy: default-src 'none'; script-src 'self' {sha(SCRIPT)}; style-src 'self' {sha(STYLE)}; img-src 'self'; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer

/parts/style.css
  Cache-Control: public, max-age=31536000, immutable

/parts/script.js
  Cache-Control: public, max-age=31536000, immutable

/parts.txt
  Content-Type: text/plain; charset=utf-8

/parts/llms.txt
  Content-Type: text/plain; charset=utf-8
""", "utf-8")
    print(f"{len(good)} parts")


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else HERE / "out").resolve())
