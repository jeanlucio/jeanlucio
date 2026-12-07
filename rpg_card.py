"""Build the RPG character sheet (light and dark SVG) from public GitHub data."""

import json
import math
import os
import sys
import urllib.request
from datetime import datetime, timezone
from xml.sax.saxutils import escape

USERNAME = "jeanlucio"
DISPLAY_NAME = "Jean Lúcio"
OUTPUT_DIR = "dist"

XP_PER_COMMIT = 10
XP_PER_RELEASE = 100
XP_PER_MERGED_PR = 50
XP_PER_STAR = 50
# Total XP needed to reach level L is XP_CURVE * L * (L - 1).
XP_CURVE = 50

TITLES = [
    (50, "Lenda / Legend"),
    (35, "Arquimago / Archmage"),
    (20, "Mestre / Master"),
    (10, "Aventureiro / Adventurer"),
    (1, "Aprendiz / Apprentice"),
]

THEMES = {
    "rpg-card.svg": {
        "bg": "#ffffff", "panel": "#f6f8fa", "border": "#d0d7de",
        "text": "#1f2328", "muted": "#59636e", "accent": "#bc4c00",
    },
    "rpg-card-dark.svg": {
        "bg": "#0d1117", "panel": "#161b22", "border": "#30363d",
        "text": "#e6edf3", "muted": "#9198a1", "accent": "#f0883e",
    },
}

USER_QUERY = """
query($login: String!) {
  user(login: $login) {
    id
    createdAt
    pullRequests(states: MERGED) { totalCount }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionCount } }
      }
    }
  }
}
"""

REPOS_QUERY = """
query($login: String!, $author: ID!, $cursor: String) {
  user(login: $login) {
    repositories(first: 50, after: $cursor, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        stargazerCount
        releases { totalCount }
        defaultBranchRef {
          target { ... on Commit { history(author: {id: $author}) { totalCount } } }
        }
      }
    }
  }
}
"""


def graphql(query, variables, token):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.load(response)
    # Failing here keeps the previously published card instead of a broken one.
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    return payload["data"]


def longest_streak(weeks):
    best = current = 0
    for week in weeks:
        for day in week["contributionDays"]:
            current = current + 1 if day["contributionCount"] else 0
            best = max(best, current)
    return best


def fetch_stats(token):
    user = graphql(USER_QUERY, {"login": USERNAME}, token)["user"]
    repos = []
    cursor = None
    while True:
        variables = {"login": USERNAME, "author": user["id"], "cursor": cursor}
        page = graphql(REPOS_QUERY, variables, token)["user"]["repositories"]
        repos.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]

    calendar = user["contributionsCollection"]["contributionCalendar"]
    created = datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00"))
    return {
        "commits": sum(
            repo["defaultBranchRef"]["target"]["history"]["totalCount"]
            for repo in repos if repo["defaultBranchRef"]
        ),
        "releases": sum(repo["releases"]["totalCount"] for repo in repos),
        "plugins": sum(
            1 for repo in repos
            if repo["name"].startswith("moodle-") and repo["releases"]["totalCount"]
        ),
        "stars": sum(repo["stargazerCount"] for repo in repos),
        "mergedprs": user["pullRequests"]["totalCount"],
        "contributions": calendar["totalContributions"],
        "streak": longest_streak(calendar["weeks"]),
        "years": (datetime.now(timezone.utc) - created).days // 365,
    }


def level_for(xp):
    return int((1 + math.sqrt(1 + 4 * xp / XP_CURVE)) / 2)


def achievements(stats):
    """Return (icon, name, current value, goal) tuples."""
    return [
        ("🚀", "Primeiro release", stats["releases"], 1),
        ("📦", "Arsenal: 10 plugins", stats["plugins"], 10),
        ("💯", "100 releases", stats["releases"], 100),
        ("🔥", "30 dias seguidos", stats["streak"], 30),
        ("🛡️", "Veterano: 5 anos", stats["years"], 5),
        ("🤝", "Aliado: 10 PRs aceitos", stats["mergedprs"], 10),
        ("⭐", "25 estrelas", stats["stars"], 25),
        ("🏔️", "10 mil contribuições/ano", stats["contributions"], 10000),
    ]


def number(value):
    return f"{value:,}".replace(",", ".")


def text(x, y, content, size, fill, weight="400", anchor="start"):
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{escape(content)}</text>'
    )


def render(stats, colors):
    xp = (
        stats["commits"] * XP_PER_COMMIT
        + stats["releases"] * XP_PER_RELEASE
        + stats["mergedprs"] * XP_PER_MERGED_PR
        + stats["stars"] * XP_PER_STAR
    )
    level = level_for(xp)
    floor = XP_CURVE * level * (level - 1)
    ceiling = XP_CURVE * level * (level + 1)
    barwidth = round(752 * (xp - floor) / (ceiling - floor))
    title = next(name for minimum, name in TITLES if level >= minimum)
    summary = f"Ficha RPG de {DISPLAY_NAME}: nível {level}, {number(xp)} XP"

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="360" viewBox="0 0 800 360" '
        f'role="img" aria-label="{escape(summary)}" '
        'font-family="-apple-system, Segoe UI, Helvetica, Arial, sans-serif">',
        f"<title>{escape(summary)}</title>",
        "<style>.bar{animation:fill 1.6s ease-out}@keyframes fill{from{width:0}}</style>",
        f'<rect x="1" y="1" width="798" height="358" rx="12" fill="{colors["bg"]}" '
        f'stroke="{colors["border"]}" stroke-width="2"/>',
        text(24, 40, f"🧙 {DISPLAY_NAME}", 22, colors["text"], "700"),
        text(24, 64, "Classe / Class: Professor-Desenvolvedor Moodle", 13, colors["muted"]),
        text(776, 40, f"Nível / Level {level}", 22, colors["accent"], "700", "end"),
        text(776, 64, title, 13, colors["muted"], anchor="end"),
        f'<rect x="24" y="80" width="752" height="14" rx="7" fill="{colors["panel"]}" '
        f'stroke="{colors["border"]}"/>',
        f'<rect class="bar" x="24" y="80" width="{barwidth}" height="14" rx="7" fill="{colors["accent"]}"/>',
        text(24, 112, f"{number(xp)} XP", 12, colors["muted"]),
        text(776, 112, f"Próximo nível / Next level: {number(ceiling - xp)} XP", 12, colors["muted"], anchor="end"),
    ]

    boxes = [
        ("Commits", stats["commits"]),
        ("Releases", stats["releases"]),
        ("Plugins", stats["plugins"]),
        ("Estrelas / Stars", stats["stars"]),
    ]
    for index, (label, value) in enumerate(boxes):
        x = 24 + index * 191
        parts.append(f'<rect x="{x}" y="128" width="179" height="62" rx="8" fill="{colors["panel"]}"/>')
        parts.append(text(x + 89.5, 156, number(value), 22, colors["text"], "700", "middle"))
        parts.append(text(x + 89.5, 177, label, 12, colors["muted"], anchor="middle"))

    parts.append(text(24, 218, "Conquistas / Achievements", 14, colors["text"], "700"))
    for index, (icon, name, current, goal) in enumerate(achievements(stats)):
        x = 24 + (index % 2) * 382
        y = 230 + (index // 2) * 29
        unlocked = current >= goal
        status = "✔" if unlocked else f"🔒 {number(current)}/{number(goal)}"
        parts.append(f'<rect x="{x}" y="{y}" width="370" height="24" rx="6" fill="{colors["panel"]}"/>')
        parts.append(text(x + 10, y + 17, f"{icon} {name}", 13, colors["text" if unlocked else "muted"]))
        parts.append(
            text(x + 360, y + 17, status, 12, colors["accent" if unlocked else "muted"], "700", "end")
        )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main():
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN is required.")
    stats = fetch_stats(token)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    for filename, colors in THEMES.items():
        with open(os.path.join(OUTPUT_DIR, filename), "w", encoding="utf-8") as handle:
            handle.write(render(stats, colors))
    print(stats)


if __name__ == "__main__":
    main()
