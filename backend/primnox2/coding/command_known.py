"""Programs and packages Auto mode knows by name (command_plain.py): which are widely used, which commands of a cloud tool
only look, what a person asks for in words. All of it is told in plain words; nothing here reads a shell's own language."""
from __future__ import annotations

import json
import re
import sys
from functools import lru_cache

# ── packages npx may fetch ───────────────────────────────────────────────────
# `npm install` of any name goes ahead and runs what the package brings; npx of one the project hasn't got asked. What it is
# there to catch is a name a model made up or misspelled: `cap` for `@capacitor/cli` is a stranger's package with 1,055
# downloads a week, `elint` 412 and `pretier` 427, `knip` has 37 million (2026-12-29). So npm is asked how many use it, and
# whether it is given up.
ENOUGH_A_WEEK = 10_000
# Makers' own, by the project each is named for, that few enough begin with to miss that; and all of them without a connection.
# Looked up 2026-12-29. `tsc`, `ng`, `nest` and `biome` are somebody else's.
_KNOWN = frozenset("""create-vite vite create-next-app next create-react-app create-react-router create-remix create-astro astro sv
    create-vue create-nuxt nuxi create-solid create-t3-app create-expo-app create-electron-app create-turbo create-tauri-app create-hono
    @angular/cli @nestjs/cli @vue/cli @electron-forge/cli shadcn tailwindcss @tailwindcss/cli prisma drizzle-kit typescript tsx ts-node
    eslint @eslint/create-config prettier @biomejs/biome vitest jest playwright @playwright/test cypress mocha storybook @storybook/cli
    webpack rollup esbuild parcel serve http-server json-server depcheck npm-check-updates""".split())
# However many use them: they send something out, or run or delete whatever they are told.
_NEVER = frozenset("""vercel now netlify netlify-cli wrangler firebase firebase-tools supabase surge gh-pages heroku eas eas-cli serverless sst cdk aws-cdk
    pulumi localtunnel ngrok cloudflared np release-it semantic-release lerna npm pnpm yarn bun node deno npx rimraf del-cli shx shelljs zx cross-env
    env-cmd dotenv dotenv-cli concurrently nodemon npm-run-all run-p run-s onchange chokidar-cli wait-on start-server-and-test degit tiged giget
    kill-port fkill fkill-cli skills open-cli http-proxy electron node-gyp pm2 forever
    @anthropic-ai/claude-code @openai/codex @google/gemini-cli opencode-ai mcp-remote""".split())
_PIP_TOOLS = frozenset("""black ruff isort flake8 mypy pytest pylint pyright bandit poetry uv hatch build twine-check cookiecutter copier pre-commit nox tox httpie
    yt-dlp pip-audit pip-tools jupyter jupyterlab notebook ipython sqlfluff vulture autopep8 yapf djlint mkdocs sphinx""".split())


@lru_cache(maxsize=256)
def _on_npm(name: str) -> bool:
    import httpx
    with httpx.Client(timeout=4.0, follow_redirects=False) as client:
        week = client.get(f"https://api.npmjs.org/downloads/point/last-week/{name}")
        if week.status_code != 200 or int(week.json().get("downloads") or 0) < ENOUGH_A_WEEK:
            return False
        newest = client.get(f"https://registry.npmjs.org/{name.replace('/', '%2f')}/latest")
        return newest.status_code == 200 and not json.loads(newest.content).get("deprecated")


def package(name: str) -> bool:
    """Whether npx may fetch and run `name`. npm would be asked for it anyway; without an answer the person is."""
    name = name.lower()
    if name in _NEVER:
        return False
    if name in _KNOWN:
        return True
    try:
        return _on_npm(name)
    except Exception:                                       # noqa: BLE001 - no connection, or not an answer
        return False


# Among them, the ones that run what stands after such a word.
_RUNS_CODE = frozenset({"tsx", "ts-node"})
_CODE_FOLLOWS = frozenset({"-e", "--eval", "-p", "--print", "-r", "--require", "--import", "--loader", "-pe"})


def told_code(name: str, words: "list[str]") -> bool:
    return name in _RUNS_CODE and bool(_CODE_FOLLOWS & set(words))


def python_tool(name: str) -> bool:
    return name.lower() in _PIP_TOOLS


# ── programs for the whole computer ──────────────────────────────────────────
_WINGET = re.compile(r"(?:python\.python\.3\.\d+|openjs\.nodejs(?:\.lts|\.\d+)?|git\.git|github\.(?:cli|gitlfs)|gyan\.ffmpeg|docker\.dockerdesktop|microsoft\.(?:powershell|windowsterminal|visualstudiocode|visualstudio\.20\d\d\.buildtools|"
                     r"dotnet\.sdk\.\w+|openjdk\.\d+|azurecli|sqlite)|rustlang\.rustup|golang\.go(?:\.[\d.]+)?|oven-sh\.bun|denoland\.deno|astral-sh\.uv|pnpm\.pnpm|yarn\.yarn|jqlang\.jq|sqlite\.sqlite|"
                     r"eclipseadoptium\.temurin\.\d+\.jdk|burntsushi\.ripgrep\.msvc|sharkdp\.(?:fd|bat)|kitware\.cmake|ninja-build\.ninja|llvm\.llvm|imagemagick\.imagemagick|graphviz\.graphviz|"
                     r"ub-mannheim\.tesseractocr|johnmacfarlane\.pandoc|7zip\.7zip|ollama\.ollama|rubyinstallerteam\.ruby\.[\d.]+|postgresql\.postgresql(?:\.\d+)?)")
_BY_NAME = frozenset("""python python3 python311 python312 python313 node nodejs nodejs-lts nodejs.install nvm fnm volta git gh git-lfs ffmpeg jq yq ripgrep fd bat fzf go golang rust rustup rustup.install
    cmake make ninja uv bun deno pnpm yarn pandoc imagemagick graphviz tesseract 7zip curl wget tree dotnet dotnet-sdk openjdk temurin temurin17 temurin21 maven gradle ruby php composer
    sqlite postgresql shellcheck pre-commit poetry pipx ollama kotlin flutter""".split())


def installs(first: str, words: "list[str]", said: str) -> bool:
    """`winget install Gyan.FFmpeg`: a tool developers everywhere have, or one the person asked for by name."""
    low = [w.lower() for w in words]
    if not low or low[0] not in ("install", "add", "upgrade"):
        return False
    quiet = {"winget": {"-e", "--exact", "--id", "--silent", "-h", "--accept-source-agreements", "--accept-package-agreements", "--scope", "user", "machine", "--disable-interactivity"},
             "choco": {"-y", "--yes", "--no-progress", "--limit-output", "-r"}, "scoop": set(), "brew": {"--cask", "--quiet", "-q"}}.get(first)
    names = [w for w in low[1:] if quiet is not None and w not in quiet]
    if quiet is None or not names or len(names) > 5 or not all(re.fullmatch(r"\w[\w.+-]*", n) for n in names):
        return False
    asked = re.search(r"\b(?:install|set up|get)\b", said, re.I) and not re.search(r"\b(?:don'?t|do not|never|without)\b[^.!?\n]{0,30}\b(?:install|set up)", said, re.I)

    general = {"install", "app", "cli", "tool", "tools", "sdk", "desktop", "setup", "it", "the", "all", "server", "client"}

    def fine(name: str) -> bool:
        if _WINGET.fullmatch(name) if first == "winget" else name in _BY_NAME:
            return True
        last = name.rpartition(".")[2] if first == "winget" else name
        return bool(asked) and len(last) > 1 and last not in general and bool(re.search(rf"(?<![\w-]){re.escape(last)}(?![\w-])", said, re.I))
    return all(map(fine, names))


# ── cloud tools: the commands that only look, or work on this computer ───────
# Not the ones whose answer has the settings of what runs there in it: those hold keys (`aws lambda list-functions`).
_FROM_NPM = frozenset({"supabase", "vercel", "wrangler", "netlify", "firebase", "heroku", "surge", "gh-pages"})
_ONLY_LOOKS: "dict[str, re.Pattern]" = {k: re.compile(v) for k, v in {
    "terraform": r"(?:init|plan|validate|fmt|version|providers|workspace (?:list|show))\b.*",
    "supabase": r"(?:start|stop|status|init|--version|migration (?:new|list)|db (?:diff|lint)|gen types|functions (?:new|serve)|projects list)\b.*",
    "vercel": r"(?:dev|build|ls|list|whoami|inspect|logs|--version)\b.*",
    "wrangler": r"(?:dev|types|whoami|--version|init|(?:d1|kv|r2|pages) (?:list|info)|d1 migrations (?:create|list))\b(?!.*--remote).*",
    "netlify": r"(?:dev|build|status|--version|sites:list)\b.*",
    "firebase": r"(?:emulators:start|projects:list|--version|init)\b.*",
    "fly": r"(?:status|logs|version|apps list|releases)\b.*", "flyctl": r"(?:status|logs|version|apps list|releases)\b.*",
    "heroku": r"(?:logs|apps|ps|--version|releases|status)\b.*",
    "aws": r"(?:s3 ls|sts get-caller-identity|--version|configure list|ec2 describe-(?:instances|regions)|logs describe-log-groups|cloudformation list-stacks)\b.*",
    "gcloud": r"(?:config list|auth list|--version|version|projects list|(?:compute instances|run services|app versions|functions|sql instances) list)\b.*",
    "az": r"(?:account (?:show|list)|--version|version|group list|webapp list)\b.*",
    "kubectl": r"(?:get|describe|logs|top|version|explain|api-resources|config (?:current-context|get-contexts))\b(?!.*(?:secret|configmap|\bcm\b| -o|--output)).*",
    "helm": r"(?:list|template|lint|status|version|show|search)\b.*",
}.items()}


def only_looks(words: "list[str]", fetched: bool = False) -> bool:
    """`fetched`: npx brings it, and `aws` there is somebody else's."""
    if fetched and words[0].lower() not in _FROM_NPM:
        return False
    found = _ONLY_LOOKS.get(words[0].lower())
    return bool(found and found.fullmatch(" ".join(words[1:])))


# ── what the person asked for, in words ──────────────────────────────────────
_NOT = r"\b(?:don'?t|do not|never|without|not|no|before|until|unless|instead of|shouldn'?t|why|how|what|if)\b[^.!?\n]{0,40}?\b"
# "deploy it", not "Deploy fails on CI".
_BEGIN = r"(?:^|[.,;:!?\n]\s*|\b(?:and|then|please|also|to|now|just|you|ok|okay|yes)\s+)"
_PUSH = re.compile(r"(?:^|[.,;:!?\n]\s*|\b(?:and|then|please|also|to|now|just|you|lets|let's|commit|ok|okay|yes|yep|great|good)\s+)(?:git\s+)?push(?:\s+(?:it|this|that|them|everything|all|to|my|up|the\s+(?:changes?|commits?|branch|code|work|fix)|"
                   r"changes|commits?|tags?|origin|when|once|after|and|again|now|please))?(?=\s*(?:$|[.,;!?\n])|\s+(?:to|when|once|after|and|again|now|please|on|for)\b|(?<=it)|(?<=this)|(?<=everything))", re.I)
_WORDS: "dict[str, tuple[re.Pattern, str]]" = {
    "push": (_PUSH, r"push"),
    "pr create": (re.compile(r"\b(?:open|create|make|raise|submit|send|put up)\b[^.!?\n]{0,30}\b(?:pull request|pr|merge request)\b", re.I), r"(?:pull request|pr)\b"),
    "pr merge": (re.compile(_BEGIN + r"merge\b(?!\s+(?:conflict|commit|error|fail))", re.I), r"merge\b"),
    "pr comment": (re.compile(r"\b(?:comment|reply)\b[^.!?\n]{0,30}\b(?:issue|pr|pull request|github|thread)\b", re.I), r"(?:comment|reply)\b"),
    "issue create": (re.compile(r"\b(?:open|create|file|make|raise|report)\b[^.!?\n]{0,30}\bissues?\b", re.I), r"issues?\b"),
    "issue comment": (re.compile(r"\b(?:comment|reply)\b[^.!?\n]{0,30}\b(?:issue|github|thread)\b", re.I), r"(?:comment|reply)\b"),
    "issue close": (re.compile(r"\bclose\b[^.!?\n]{0,30}\b(?:issues?|\d+)\b", re.I), r"close\b"),
    "release create": (re.compile(r"\b(?:create|make|cut|draft|do|publish)\b[^.!?\n]{0,30}\brelease\b|" + _BEGIN + r"release\s+(?:it|this|v?\d)", re.I), r"release\b"),
    "repo create": (re.compile(r"\b(?:create|make|put|set up|new|start)\b[^.!?\n]{0,40}\b(?:repo|repository|github)\b", re.I), r"(?:repo|repository|github)\b"),
    "deploy": (re.compile(_BEGIN + r"(?:deploy|ship|publish)(?=\s*(?:$|[.,;!?\n])|\s+(?:it|this|that|them|everything|all|to|the(?!\s+(?:script|step|job|button|logs?|command|config|workflow|pipeline|error|key|url)\b)|my|now|again|on|when|once|after|and|please|with)\b)|\bgo live\b|\bput (?:it|this|them) (?:online|live)\b", re.I), r"(?:deploy|ship|publish|go live|online|live)\b"),
}


def asked_for(what: str, said: str) -> bool:
    sign, word = _WORDS[what]
    return bool(sign.search(said)) and not re.search(_NOT + word, said, re.I)


def said_not_to(what: str, said: str) -> bool:
    return bool(re.search(r"\b(?:don'?t|do not|never|without|no|not)\b[^.!?\n]{0,40}?\b" + _WORDS[what][1], said, re.I))


# ── programs that may be ended ───────────────────────────────────────────────
# What runs a page while somebody works on it. Not `java`, `code` or `electron`, which are whole programs people have open;
# nor `python` where Primnox itself runs in one.
RUNTIMES = frozenset({"node", "bun", "deno", "esbuild", "nodemon", "uvicorn", "gunicorn", "hypercorn", "flask", "ruby", "php", "php-cgi", "chromedriver", "msedgedriver", "geckodriver"}
                     | ({"python", "pythonw"} if getattr(sys, "frozen", False) else set()))


def may_end(pid: int, folder) -> bool:
    """A process by its number: something that serves a page, or was started in this project. Never Primnox."""
    import os
    try:
        import psutil
        process = psutil.Process(pid)
        own = psutil.Process(os.getpid())
        if pid in {own.pid, *(p.pid for p in own.parents())}:
            return False
        if process.name().lower().removesuffix(".exe") in RUNTIMES:
            return True
        at, root = os.path.normcase(os.path.realpath(process.cwd())), os.path.normcase(os.path.realpath(folder))
        return at == root or at.startswith(root + os.sep)
    except Exception:                                       # noqa: BLE001 - gone already, or not ours to look into
        return False
