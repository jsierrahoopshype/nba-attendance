#!/usr/bin/env python3
"""Server-side first paint for the arena, city and front pages.

generate_entity_pages.py bakes the output of these functions into the static
HTML, so the main content (attendance and draw numbers first, then the
records) is in the page before any JavaScript runs. The markup mirrors what
the pages' own scripts render (docs/arena.html, docs/city.html,
docs/index.html, docs/app.js's sortableTable/cardsHtml): same classes, same
order, same labels. When the script loads it replaces these blocks with its
interactive versions, so the finished page looks exactly as before.

Differences from the script's render, all on purpose:
  - No face/logo placeholders (they only fill in with JavaScript anyway).
  - Every team named links to its page (the Attendance Draw tab, where teams
    live on this site), and a team is named as it was in the seasons shown:
    a building that closed in 1985 shows the Kansas City Kings, not the
    Sacramento Kings.
  - The interactive controls (season picker, toggles) are left to the script.

Everything is read from docs/data/ (the committed JSON) plus
data/franchise_names.csv. Nothing here writes data files.
"""

import csv
import json
import math
import os



def player_slug(name, person_id):
    # The one Python implementation lives in generate_entity_pages.py (twin of
    # docs/app.js playerSlug()); imported at call time because that module
    # imports this one.
    from generate_entity_pages import player_slug as ps
    return ps(name, person_id)

HERE = os.path.dirname(os.path.abspath(__file__))
FRANCHISE_CSV = os.path.join(HERE, "data", "franchise_names.csv")

LIST_PAGE_SIZE = 50          # docs/app.js
WIN_PCT_MIN_GAMES = 15       # docs/app.js / generate_dashboard_data.py
FP_ROWS = 10                 # docs/index.html
DRAW_DELTA_LABEL = "Extra fans per game"
DRAW_TOTAL_LABEL = "Total extra fans"
DRAW_EXPLAINER = ("How many more (or fewer) spectators attended these road games, "
                  "compared to a typical game at the same arena in the same season.")
SUBSPAN = "<span style='color:var(--text-secondary);font-weight:400;font-size:.8rem'>"
DASH = '<span class="dash">—</span>'


# --------------------------------------------------------------------------- formatting
# Python twins of docs/app.js's formatters (en-US output, JS Math.round).

def esc(s):
    return (str("" if s is None else s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def jround(n):
    return int(math.floor(float(n) + 0.5))


def fmt_int(n):
    return "" if n is None or n == "" else f"{jround(n):,}"


def fmt1(n):
    return "" if n is None else f"{float(n):,.1f}"


def pct(n):
    return "" if n is None else f"{float(n) * 100:.1f}%"


def signed(n):
    return ("+" if n > 0 else "") + f"{jround(n):,}"


def delta_cls(n):
    return "pos" if n > 0 else ("neg" if n < 0 else "flat")


def seasons(a, b):
    return str(a) if a == b else f"{a}–{b}"


def season_label(y):
    y = int(y)
    return f"{y - 1}-{str(y)[-2:]}"


def slugify(name):
    """Twin of docs/app.js slugify() (city slugs for the related-arena cards)."""
    import re
    return re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")


def draw_total(r):
    t = r.get("total_delta")
    return t if t is not None else (r.get("mean_delta") or 0) * (r.get("games") or 0)


# --------------------------------------------------------------------------- links
# Pages live one level below docs/ (arenas/, cities/) or at docs/ (front page);
# `root` is "../" or "".

class Links:
    def __init__(self, root):
        self.root = root

    def player(self, pid, name):
        return '<a href="' + esc(self.root + "players/" + player_slug(name, pid) + ".html") + '">' + esc(name) + "</a>"

    def player_href(self, pid, name):
        return self.root + "players/" + player_slug(name, pid) + ".html"

    def arena(self, slug, name):
        return '<a href="' + esc(self.root + "arenas/" + slug + ".html") + '">' + esc(name) + "</a>"

    def arena_href(self, slug):
        return self.root + "arenas/" + slug + ".html"

    def city(self, slug, name):
        return '<a href="' + esc(self.root + "cities/" + slug + ".html") + '">' + esc(name) + "</a>"

    def city_href(self, slug):
        return self.root + "cities/" + slug + ".html"

    def team(self, name):
        # Teams have no page of their own on this site: they live on the
        # Attendance Draw tab (same target as the site search's team results).
        return '<a href="' + esc(self.root + "index.html?tab=draw") + '">' + esc(name) + "</a>"


# --------------------------------------------------------------------------- franchise names

_ERAS = None


def _eras():
    """current franchise name -> [(era display name, first_season, last_season)]"""
    global _ERAS
    if _ERAS is None:
        _ERAS = {}
        if os.path.exists(FRANCHISE_CSV):
            with open(FRANCHISE_CSV, encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    name = (r["teamCity"].strip() + " " + r["teamName"].strip()).strip()
                    _ERAS.setdefault(r["franchise_current_name"].strip(), []).append(
                        (name, int(r["first_season"]), int(r["last_season"]), r["teamCity"].strip()))
    return _ERAS


def era_name(current, lo, hi, city=None):
    """The name `current` (today's franchise) carried over seasons lo..hi: the
    era overlapping that span the most, preferring an era based in `city`
    (a home team in its own building). Falls back to `current`."""
    eras = _eras().get(current)
    if not eras or lo is None or hi is None:
        return current
    best, best_key = current, None
    for name, a, b, ecity in eras:
        ov = min(b, hi) - max(a, lo) + 1
        if ov <= 0:
            continue
        key = (1 if city and ecity == city else 0, ov, -(b - a))
        if best_key is None or key > best_key:
            best, best_key = name, key
    return best


def team_names_by_id(team_draw_by_season):
    """teamId -> (latest season's name, [earlier different names]) from a page's
    season-keyed team draw (each season's rows carry that season's name)."""
    seen = {}
    for k, rows in (team_draw_by_season or {}).items():
        if k == "all":
            continue
        for r in rows or []:
            tid = str(r.get("teamId") or "")
            if tid:
                seen.setdefault(tid, {})[int(k)] = r.get("team") or ""
    out = {}
    for tid, by in seen.items():
        order = [by[s] for s in sorted(by, reverse=True)]
        latest = order[0]
        rest = []
        for n in order[1:]:
            if n and n != latest and n not in rest:
                rest.append(n)
        out[tid] = (latest, rest)
    return out


# --------------------------------------------------------------------------- table port
# Port of docs/app.js sortableTable() + cardsHtml() markup (first render only).

def col(key, label, cell, get=None, align=None):
    return {"key": key, "label": label, "cell": cell, "get": get or (lambda r, k=key: r.get(k)), "align": align}


def _sorted(rows, c):
    def k(r):
        v = c["get"](r)
        return -math.inf if v is None else v
    return sorted(rows, key=k, reverse=True)   # stable, like the JS sort


def sortable_table(cols, rows, sort_key, ranked=False, row_class=None, self_label=None, cap=True):
    sc = next((c for c in cols if c["key"] == sort_key), None)
    arr = _sorted(rows, sc) if sc else list(rows)
    capped = cap and len(arr) > LIST_PAGE_SIZE
    visible = arr[:LIST_PAGE_SIZE] if capped else arr
    head = '<th class="rank"></th>' if ranked else ""
    for c in cols:
        left = " left" if c["align"] == "left" else ""
        if c["key"] == sort_key:
            head += ('<th scope="col" class="sortable' + left + ' sorted-by" aria-sort="descending" data-k="' +
                     esc(c["key"]) + '">' + esc(c["label"]) + '<span class="arr">▼</span></th>')
        else:
            head += '<th scope="col" class="sortable' + left + '" data-k="' + esc(c["key"]) + '">' + esc(c["label"]) + "</th>"
    body = ""
    for i, r in enumerate(visible):
        href = ' data-href="' + esc(r["_href"]) + '"' if r.get("_href") else ""
        rc = row_class(r) if row_class else ""
        tr_cls = ' class="' + esc(rc) + '"' if rc else ""
        tds = '<td class="rank">' + str(i + 1) + "</td>" if ranked else ""
        for c in cols:
            cls = []
            if c["align"] == "left":
                cls.append("name")
            if c["key"] == sort_key:
                cls.append("sorted-by")
            tds += "<td" + (' class="' + " ".join(cls) + '"' if cls else "") + ">" + c["cell"](r) + "</td>"
        body += "<tr" + tr_cls + href + ">" + tds + "</tr>"
    out = ('<div class="table-wrap"><table class="lb"><thead><tr>' + head + "</tr></thead><tbody>" +
           (body or '<tr><td class="dash">No data</td></tr>') + "</tbody></table></div>" +
           cards_html(cols, visible, ranked=ranked, row_class=row_class, self_label=self_label))
    if capped:
        out += '<button type="button" class="show-all-btn">Show all ' + f"{len(arr):,}" + " →</button>"
    return out


def cards_html(cols, rows, ranked=False, row_class=None, self_label=None, always=False):
    if not rows:
        return ""
    title = next((c for c in cols if c["align"] == "left"), cols[0])
    rest = [c for c in cols if c is not title]
    if ranked:
        return ranked_rows_html(title, rest, rows, row_class, self_label)
    items = ""
    for r in rows:
        href = ' data-href="' + esc(r["_href"]) + '"' if r.get("_href") else ""
        rc = row_class(r) if row_class else ""
        stats = "".join('<div class="card-stat"><span class="card-lbl">' + esc(c["label"]) + "</span>"
                        '<span class="card-val">' + c["cell"](r) + "</span></div>" for c in rest)
        items += ('<div class="card' + (" " + esc(rc) if rc else "") + '"' + href + ">"
                  '<div class="card-title">' + title["cell"](r) + "</div>"
                  '<div class="card-grid">' + stats + "</div></div>")
    return '<div class="cards' + (" always" if always else "") + '">' + items + "</div>"


def ranked_rows_html(title, rest, rows, row_class, self_label):
    if self_label:
        return self_label_rows_html(title, rows, row_class, self_label)
    g = next((c for c in rest if c["key"] == "games"), None)
    mean = next((c for c in rest if c["key"] == "mean_delta"), None)
    total = next((c for c in rest if c["key"] == "total_delta"), None)
    if mean and total and len(rest) <= 3:
        sec = [(mean, "/g")] + ([(g, " g")] if g else [])
        return self_label_rows_html(title, rows, row_class, {
            "headline": total, "headline_label": (total["label"] or "total").lower(), "secondary": sec})
    head = ('<div class="rrow rrow-head"><span class="rrank"></span><span class="rname"></span>'
            '<span class="rvals">' + "".join('<span class="rval">' + esc(c["label"]) + "</span>" for c in rest) +
            "</span></div>")
    items = ""
    for i, r in enumerate(rows):
        href = ' data-href="' + esc(r["_href"]) + '"' if r.get("_href") else ""
        rc = row_class(r) if row_class else ""
        items += ('<div class="rrow' + (" " + esc(rc) if rc else "") + '"' + href + ">"
                  '<span class="rrank">' + str(i + 1) + "</span>"
                  '<span class="rname">' + title["cell"](r) + "</span>"
                  '<span class="rvals">' + "".join('<span class="rval">' + c["cell"](r) + "</span>" for c in rest) +
                  "</span></div>")
    return '<div class="cards rlist">' + head + items + "</div>"


def self_label_rows_html(title, rows, row_class, d):
    items = ""
    for i, r in enumerate(rows):
        href = ' data-href="' + esc(r["_href"]) + '"' if r.get("_href") else ""
        rc = row_class(r) if row_class else ""
        name = title["cell"](r) + ('<span class="rsub"> · ' + d["sub"]["cell"](r) + "</span>" if d.get("sub") else "")
        sec = " · ".join(c["cell"](r) + suf for c, suf in d.get("secondary", []))
        meta = (d["headline"]["cell"](r) + " " + esc(d.get("headline_label", "")) +
                (' <span class="rsecondary">(' + sec + ")</span>" if sec else "") +
                (" — " + d["attribution"]["cell"](r) if d.get("attribution") else ""))
        items += ('<div class="rrow rrow-self' + (" " + esc(rc) if rc else "") + '"' + href + ">"
                  '<div class="rrow-top"><span class="rrank">' + str(i + 1) + "</span>"
                  '<span class="rname">' + name + "</span></div>"
                  '<div class="rrow-meta">' + meta + "</div></div>")
    return '<div class="cards rlist">' + items + "</div>"


def mean_cell(r):
    return '<span class="delta ' + delta_cls(r["mean_delta"]) + '">' + signed(r["mean_delta"]) + "</span>"


def total_cell(r):
    t = draw_total(r)
    return '<span class="delta ' + delta_cls(t) + '">' + signed(jround(t)) + "</span>"


def draw_delta_cols():
    return [col("mean_delta", DRAW_DELTA_LABEL, mean_cell),
            col("total_delta", DRAW_TOTAL_LABEL, total_cell, get=draw_total)]


# --------------------------------------------------------------------------- shared data

_CACHE = {}


def _json(path):
    if path not in _CACHE:
        try:
            with open(path, encoding="utf-8") as f:
                _CACHE[path] = json.load(f)
        except (OSError, ValueError):
            _CACHE[path] = None
    return _CACHE[path]


def clear_cache():
    _CACHE.clear()


def allstar_ids(docs_dir):
    d = _json(os.path.join(docs_dir, "data", "allstar.json")) or {}
    return {str(x) for x in d.get("personIds", [])}


# --------------------------------------------------------------------------- detail pages

LB_DEFS = [
    ("total_points", "Most Points", "total points here", "Pts", lambda r: fmt_int(r["total_points"])),
    ("wins", "Most Wins", "games won", "W", lambda r: fmt_int(r["wins"])),
    ("win_pct", "Best Win %", "min 15 games", "Win%", lambda r: pct(r["win_pct"])),
    ("career_high", "Highest Single Game", "career high here", "Hi", lambda r: fmt_int(r["career_high"])),
]


def _draw_section(ent, L, allstars, names, where="here"):
    """'Who drew the most here': explainer, then visiting players (All-Stars,
    the page's default) and visiting teams, all seasons."""
    vs, ts = ent.get("visiting_draw_by_season"), ent.get("team_draw_by_season")
    if not (vs or ts or ent.get("visiting_draw") or ent.get("team_draw")):
        return ""
    if vs or ts:
        players, teams = (vs or {}).get("all") or [], (ts or {}).get("all") or []
    else:
        players, teams = ent.get("visiting_draw") or [], ent.get("team_draw") or []
    out = ("<div class='section-title'>Who drew the most " + where + " " + SUBSPAN + "— all seasons · " +
           esc(ent.get("draw_label") or "") + "</span></div>" +
           '<div class="draw-explainer">' + esc(DRAW_EXPLAINER) + "</div>" +
           '<div class="controls"><div class="field allstar-field"><span class="lbl">Draw players</span>'
           '<div class="toggle allstar-toggle"><button data-as="1" class="active">★ All-Stars only</button>'
           '<button data-as="0" class="">Show all players</button></div></div></div>')
    pl = [dict(r, _href=L.player_href(r["personId"], r["playerName"]))
          for r in players if str(r.get("personId")) in allstars]
    pcols = [col("playerName", "Player", lambda r: L.player(r["personId"], r["playerName"]), align="left"),
             col("games", "G", lambda r: fmt_int(r["games"]))] + draw_delta_cols()
    ptable = (sortable_table(pcols, pl, "total_delta", ranked=True) if pl
              else '<div class="empty">No visiting-player draw on record.</div>')

    def team_cell(r):
        latest, hist = draw_team_name(r, names)
        return L.team(latest) + ('<span class="sub team-hist">incl. games as ' + esc(", ".join(hist)) + "</span>" if hist else "")
    tcols = [col("team", "Team", team_cell, align="left"),
             col("games", "G", lambda r: fmt_int(r["games"]))] + draw_delta_cols()
    ttable = (sortable_table(tcols, list(teams), "total_delta", ranked=True) if teams
              else '<div class="empty">No visiting-team draw on record.</div>')
    out += ('<div class="lb-grid">'
            '<div class="block lb-card"><h3>Visiting players <span class="cap">(avg draw vs baseline)</span></h3><div>' +
            ptable + "</div></div>"
            '<div class="block lb-card"><h3>Visiting teams <span class="cap">(all teams — no All-Star filter applies)</span></h3><div>' +
            ttable + "</div></div></div>")
    return out


def _leaders_and_records(ent, L, row_class=None, home_away=None, empty_where="at this building"):
    gt_label = "Regular Season"
    out = ("<div class='section-title'>" + esc(ent["name"]) + " leaders " + SUBSPAN + "— " + gt_label +
           " · All Seasons · all players</span></div><div class=\"lb-grid\">")
    lbs = (ent.get("leaderboards") or {}).get("regular") or {}
    anyrows = False
    for key, title, cap, colname, val in LB_DEFS:
        rows = [dict(r, _href=L.player_href(r["personId"], r["playerName"])) for r in lbs.get(key) or []]
        anyrows = anyrows or bool(rows)
        cols = [col("playerName", "Player", lambda r: L.player(r["personId"], r["playerName"]), align="left"),
                col("games", "GP", lambda r: fmt_int(r["games"])),
                col(key, colname, val)]
        out += ('<div class="block lb-card"><h3>' + title + ' <span class="cap">(' + cap + ")</span></h3><div>" +
                sortable_table(cols, rows, key, ranked=True, row_class=row_class) + "</div></div>")
    out += "</div>"
    if not anyrows:
        out += '<div class="empty">No ' + gt_label + " records " + empty_where + ".</div>"
    recs = [dict(r, _href=L.player_href(r["personId"], r["playerName"]))
            for r in ent.get("records") or [] if r.get("gameType") == gt_label]
    if recs:
        note = ") · shaded = never played here for the home team" if home_away is not None else ")"
        out += ("<div class='section-title'>All " + gt_label + " records " + SUBSPAN + "(" + str(len(recs)) +
                " · All Seasons" + note + "</span></div>")
        cols = [col("playerName", "Player", lambda r: L.player(r["personId"], r["playerName"]), align="left"),
                col("games", "GP", lambda r: fmt_int(r["games"]))]
        if home_away is not None:
            def hg(r, k):
                ha = home_away.get(str(r["personId"]))
                return ha[k] if ha else None
            cols += [col("home_games", "Home", lambda r: DASH if hg(r, "home_games") is None else fmt_int(hg(r, "home_games")),
                         get=lambda r: hg(r, "home_games")),
                     col("away_games", "Road", lambda r: DASH if hg(r, "away_games") is None else fmt_int(hg(r, "away_games")),
                         get=lambda r: hg(r, "away_games"))]
        cols += [col("wins", "W", lambda r: fmt_int(r["wins"])),
                 col("losses", "L", lambda r: fmt_int(r["losses"])),
                 col("win_pct", "Win%", lambda r: pct(r["win_pct"])),
                 col("total_points", "Pts", lambda r: fmt_int(r["total_points"])),
                 col("ppg", "PPG", lambda r: fmt1(r["ppg"])),
                 col("career_high", "Hi", lambda r: fmt_int(r["career_high"])),
                 col("seasons", "Seasons", lambda r: '<span class="sub">' + seasons(r["first_season"], r["last_season"]) + "</span>",
                     get=lambda r: r["first_season"], align="left")]
        out += "<div>" + sortable_table(cols, recs, "total_points", row_class=row_class) + "</div>"
    return out


def draw_team_name(r, names):
    """(name, [other names]) for an all-seasons team-draw row: the name the
    franchise carried in its latest season on this page, plus the others."""
    latest, rest = names.get(str(r.get("teamId") or ""), (r.get("team") or "", []))
    hist = [h for h in rest + list(r.get("historical") or []) if h != latest]
    return latest, list(dict.fromkeys(hist))


def era_map(ent, names, card_names):
    """window.ENTITY_TEAMS for the page's script, so its own render keeps the
    same era names: {"cards": {today's name: era name}, "draw": {teamId: [name, other names...]}}."""
    draw = {}
    for r in ((ent.get("team_draw_by_season") or {}).get("all") or []):
        tid = str(r.get("teamId") or "")
        if tid:
            latest, hist = draw_team_name(r, names)
            if latest != r.get("team") or hist != list(r.get("historical") or []):
                draw[tid] = [latest] + hist
    return {"cards": {k: v for k, v in card_names.items() if k != v}, "draw": draw}


def _draw_span(ent):
    ds = ent.get("draw_seasons") or []
    return (min(ds), max(ds)) if ds else (ent.get("first_season"), ent.get("last_season"))


def render_arena(docs_dir, slug):
    """{'head','cards','result','related','foot'} inner HTML for docs/arenas/{slug}.html."""
    b = _json(os.path.join(docs_dir, "data", "buildings", slug + ".json"))
    if not b:
        return None
    L = Links("../")
    over = {x["slug"]: x for x in (_json(os.path.join(docs_dir, "data", "buildings", "overview.json")) or [])}
    o = over.get(slug)
    names = team_names_by_id(b.get("team_draw_by_season"))
    city_cell = L.city(b["city_slug"], b["city"]) if b.get("city_slug") else esc(b["city"])
    head = ('<div class="ehead"><h1>' + esc(b["name"]) + "</h1>"
            '<div class="esub"><span class="pill" style="margin-left:0">' + esc(b.get("buildingType")) + "</span>"
            "<span>" + city_cell + '</span><span class="sep">·</span>'
            "<span>" + seasons(b["first_season"], b["last_season"]) + '</span><span class="sep">·</span>'
            "<span>" + fmt_int(b["total_games"]) + ' games hosted</span><span class="sep">·</span>'
            "<span>" + fmt_int(b.get("player_game_rows")) + " player-game records</span></div></div>")

    def card(lbl, num, sub, scope=None):
        sub_text = (sub + " · " + scope if sub else scope) if scope else sub
        return ('<div class="stat-card"><div class="lbl">' + lbl + '</div><div class="num">' + num + "</div>" +
                ('<div class="sub">' + sub_text + "</div>" if sub_text else "") + "</div>")

    cards = ""
    card_names = {}
    if o:
        # Attendance and draw first (same order as renderCards() in docs/arena.html).
        cards += card("Avg Attendance", "—" if o.get("avg_attendance") is None else fmt_int(o["avg_attendance"]),
                      esc(o.get("avg_attendance_label") or "") if o.get("avg_attendance") is not None
                      else "no attendance on record before 1979-80")
        bd = o.get("biggest_draw")
        if bd:
            tid = next((str(r.get("teamId")) for r in ((b.get("team_draw_by_season") or {}).get("all") or [])
                        if r.get("team") == bd["team"]), "")
            lo, hi = _draw_span(b)
            nm = names[tid][0] if tid in names else era_name(bd["team"], lo, hi)
            card_names[bd["team"]] = nm
            cards += card("Biggest Draw", L.team(nm),
                          signed(bd["mean_delta"]) + " extra fans/game · " + str(bd["games"]) + " g (min 15)", "all-time")
        if o.get("sellout"):
            s = o["sellout"]
            cards += card("Sellout Rate", pct(s["pct"]), "within 0.5% of capacity · " + str(s["games"]) + " g",
                          season_label(s["season"]))
        ts, wp, wt = o.get("top_scorer"), o.get("winningest_player"), o.get("winningest_team")
        cards += card("Top Scorer", L.player(ts["personId"], ts["name"]) if ts else "—",
                      fmt_int(ts["points"]) + " total points" if ts else "")
        cards += card("Winningest Player", L.player(wp["personId"], wp["name"]) if wp else "—",
                      pct(wp["win_pct"]) + " · " + str(wp["games"]) + " g (min 15)" if wp else "")
        if wt:
            card_names[wt["team"]] = era_name(wt["team"], b["first_season"], b["last_season"], b.get("city"))
        cards += card("Winningest Team",
                      L.team(card_names[wt["team"]]) if wt else "—",
                      pct(wt["win_pct"]) + " · " + str(wt["games"]) + " g (min 20)" if wt else "")
    cards = '<div class="stat-cards">' + cards + "</div>" if cards else ""

    ha = b.get("home_away") or {}

    def no_home(r):
        x = ha.get(str(r["personId"]))
        return "no-home" if (x and x["home_games"] == 0 and x["away_games"] > 0) else ""

    result = (_draw_section(b, L, allstar_ids(docs_dir), names) +
              _leaders_and_records(b, L, row_class=no_home, home_away=ha))

    idx = _json(os.path.join(docs_dir, "data", "buildings", "index.json")) or []
    others = [x for x in idx if x["slug"] != slug]
    same = sorted([x for x in others if x["city"] == b["city"]], key=lambda x: -x["total_games"])
    rest = sorted([x for x in others if x["city"] != b["city"]], key=lambda x: -x["total_games"])
    picks = [dict(x, _href=L.arena_href(x["slug"])) for x in (same + rest)[:6]]
    rcols = [col("name", "Arena", lambda r: L.arena(r["slug"], r["name"]), align="left"),
             col("city", "City", lambda r: L.city(slugify(r["city"]), r["city"]), align="left"),
             col("total_games", "Games", lambda r: fmt_int(r["total_games"]) + " hosted")]
    related = ("<div class='section-title'>You might also like</div>" + cards_html(rcols, picks, always=True)
               if picks else "")
    foot = ("Leaderboards cover the " + seasons(b["first_season"], b["last_season"]) +
            " seasons · minimum 15 games for the win% board.")
    return {"head": head, "cards": cards, "result": result, "related": related, "foot": foot,
            "teams": era_map(b, names, card_names)}


def render_city(docs_dir, slug):
    """{'head','buildings','cards','result','related','foot'} for docs/cities/{slug}.html."""
    c = _json(os.path.join(docs_dir, "data", "cities", slug + ".json"))
    if not c:
        return None
    L = Links("../")
    over = {x["slug"]: x for x in (_json(os.path.join(docs_dir, "data", "cities", "overview.json")) or [])}
    o = over.get(slug)
    names = team_names_by_id(c.get("team_draw_by_season"))
    n_ar = len(c.get("buildings") or [])
    head = ('<div class="ehead"><h1>' + esc(c["name"]) + "</h1>"
            '<div class="esub"><span class="pill" style="margin-left:0">City</span>'
            "<span>" + str(n_ar) + " arena" + ("" if n_ar == 1 else "s") + '</span><span class="sep">·</span>'
            "<span>" + seasons(c["first_season"], c["last_season"]) + '</span><span class="sep">·</span>'
            "<span>" + fmt_int(c["total_games"]) + " games hosted</span></div></div>")
    chips = "".join(L.arena(x["slug"], x["name"]) for x in c.get("buildings") or [])
    buildings = '<div class="city-buildings">' + chips + "</div>" if chips else ""
    lines = []
    card_names = {}
    if o:
        lines += city_attendance_lines(o, c, L, names, card_names)
    lines.append(str(n_ar) + " arena" + ("" if n_ar == 1 else "s") + " · " + fmt_int(c["total_games"]) +
                 " games hosted · " + esc(seasons(c["first_season"], c["last_season"])))
    if o:
        ts, wp = o.get("top_scorer"), o.get("winningest_player")
        lines.append("Top scorer: " + (L.player(ts["personId"], ts["name"]) + " — " + fmt_int(ts["points"]) + " pts"
                                       if ts else "—"))
        lines.append("Winningest player: " + (L.player(wp["personId"], wp["name"]) + " — " + pct(wp["win_pct"]) +
                                              " (" + str(wp["games"]) + " g, min 15)" if wp else "—"))
    cards = '<div class="info-panel">' + "".join('<div class="info-line">' + x + "</div>" for x in lines) + "</div>"
    result = (_draw_section(c, L, allstar_ids(docs_dir), names, where="in " + esc(c["name"])) +
              _leaders_and_records(c, L, empty_where="in this city"))
    idx = _json(os.path.join(docs_dir, "data", "cities", "index.json")) or []
    picks = sorted([x for x in idx if x["slug"] != slug], key=lambda x: -x["total_games"])[:6]
    picks = [dict(x, _href=L.city_href(x["slug"])) for x in picks]
    rcols = [col("name", "City", lambda r: L.city(r["slug"], r["name"]), align="left"),
             col("arenas", "Arenas", lambda r: fmt_int(len(r.get("buildings") or []))),
             col("total_games", "Games", lambda r: fmt_int(r["total_games"]) + " hosted")]
    related = ("<div class='section-title'>You might also like</div>" + cards_html(rcols, picks, always=True)
               if picks else "")
    foot = ("Every arena in the city is combined · leaderboards cover the " +
            seasons(c["first_season"], c["last_season"]) + " seasons · minimum 15 games for the win% board.")
    return {"head": head, "buildings": buildings, "cards": cards, "result": result, "related": related, "foot": foot,
            "teams": era_map(c, names, card_names)}


def city_attendance_lines(o, c, L, names, card_names):
    """Attendance + draw lines that lead the city info panel (twin of the JS
    in docs/city.html renderCards())."""
    out = []
    if o.get("avg_attendance") is not None:
        out.append("Average attendance: " + fmt_int(o["avg_attendance"]) + " a game (" +
                   esc(o.get("avg_attendance_label") or "") + ")")
    else:
        out.append("Average attendance: no attendance on record before 1979-80")
    bd = o.get("biggest_draw")
    if bd:
        tid = next((str(r.get("teamId")) for r in ((c.get("team_draw_by_season") or {}).get("all") or [])
                    if r.get("team") == bd["team"]), "")
        lo, hi = _draw_span(c)
        nm = names[tid][0] if tid in names else era_name(bd["team"], lo, hi)
        card_names[bd["team"]] = nm
        out.append("Biggest road draw: " + L.team(nm) + " — " + signed(bd["mean_delta"]) +
                   " extra fans a game (" + str(bd["games"]) + " g, min 15)")
    wt = o.get("winningest_team")
    if wt:
        card_names[wt["team"]] = era_name(wt["team"], c["first_season"], c["last_season"], c.get("name"))
        out.append("Winningest team: " + L.team(card_names[wt["team"]]) +
                   " — " + pct(wt["win_pct"]) + " (" + fmt_int(wt["games"]) + " g)")
    return out


# --------------------------------------------------------------------------- front page

def render_front(docs_dir):
    """Inner HTML of #frontpageGrid (class fp-grid): the six ranking boxes."""
    fp = _json(os.path.join(docs_dir, "data", "frontpage.json"))
    if not fp:
        return None
    L = Links("")
    allstars = allstar_ids(docs_dir)
    b = fp.get("boxes") or {}
    sl = fp.get("latest_label") or ""
    arena_c = col("building", "Arena", lambda r: L.arena(r["slug"], r["building"]), align="left")
    city_c = col("city", "City", lambda r: L.city(r["city_slug"], r["city"]) if r.get("city_slug")
                 else '<span class="sub">' + esc(r.get("city") or "") + "</span>", align="left")
    player_c = col("playerName", "Player", lambda r: L.player(r["personId"], r["playerName"]), align="left")
    g_c = col("games", "G", lambda r: fmt_int(r["games"]))
    mean_c = col("mean_delta", DRAW_DELTA_LABEL, mean_cell)
    total_c = col("total_delta", "Total extra fans",
                  lambda r: '<span class="delta ' + delta_cls(r["total_delta"]) + '">' + signed(jround(r["total_delta"])) + "</span>")
    hi_c = col("career_high", "Hi", lambda r: fmt_int(r["career_high"]))
    boxes = [
        ("Biggest draws" + (" · " + sl if sl else ""),
         "top All-Star visiting players, min " + str(fp.get("season_min_games") or 15) + " road games",
         b.get("biggest_draws_season"), "draw", True, None, [player_c, g_c, mean_c], None),
        ("All-time draw kings", "career total & avg draw, min " + str(fp.get("draw_king_min_games") or 100) + " road games",
         b.get("draw_kings_alltime"), "draw", False, "total_delta", [player_c, g_c, mean_c, total_c], None),
        ("Arena attendance" + (" · " + sl if sl else ""), "avg attendance, latest season",
         b.get("arena_attendance"), "records", False, None,
         [arena_c, city_c, col("avg", "Avg Att", lambda r: fmt_int(r["avg"]))], None),
        ("Sellout meter" + (" · " + sl if sl else ""), "share of games within 0.5% of capacity",
         b.get("sellout"), "records", False, None,
         [arena_c, city_c, col("pct", "Sellout%", lambda r: pct(r["pct"]))], None),
        ("Road legends", "highest visiting single game, by arena", b.get("road_legends"), "records", False, None,
         [arena_c, city_c, player_c, hi_c],
         {"sub": city_c, "headline": hi_c, "headline_label": "pts", "attribution": player_c}),
        ("Enemy territory", "top scorers who never played home there", b.get("enemy_territory"), "players", False, None,
         [player_c, arena_c, city_c, col("total_points", "Pts", lambda r: fmt_int(r["total_points"]))], None),
    ]
    out = ""
    for title, sub, rows, tab, allstar, initial, cols, self_label in boxes:
        rows = list(rows or [])
        if allstar:
            rows = [r for r in rows if str(r.get("personId")) in allstars]
        rows = [dict(r, _href=(L.arena_href(r["slug"]) if r.get("slug") and not r.get("personId")
                               else (L.player_href(r["personId"], r["playerName"]) if r.get("personId") else None)))
                for r in rows[:FP_ROWS]]
        for r in rows:
            if r["_href"] is None:
                del r["_href"]
        key = initial or cols[-1]["key"]
        table = (sortable_table(cols, rows, key, ranked=True, self_label=self_label) if rows
                 else '<div class="empty">No data yet.</div>')
        out += ('<div class="block fp-box"><div class="block-head"><h2>' + esc(title) + "</h2>"
                '<span class="sub">' + esc(sub) + "</span></div><div>" + table + "</div>"
                '<a class="fp-more" href="index.html?tab=' + tab + '">See full ranking →</a></div>')
    return out
