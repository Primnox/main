"""What Auto mode still asks about: why a command should be looked at first, or None.

Auto mode (asked for by the owner 2026-12-17, after "Edit automatically" stopped
seven times in 45 seconds to list a folder) runs commands without asking. What
can't be taken back, changes something outside the project or sends something to
another computer is still put to the person. Looking anywhere on the PC and
downloading a file go ahead since 2026-12-28 (command_looks.py).

This reads the command's text. It is a net and not a wall: a script the model
writes and then runs can do what its command line doesn't say. So it leans
towards asking, and a command it can't read asks too.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Callable

from .. import paths
from . import command_looks

MAX_CHARS = 4000
# More than a person's or a model's command has, and enough of them made the git patterns take minutes.
MAX_GIT = 30

# A word that starts a command: at the start, or after something that begins a new one.
# That includes a command handed to another shell, to a program that only runs what follows it, or kept in a
# variable: `cmd /q /c del x`, `bash -c "rm -rf x"` and `$a = Remove-Item x` ran unasked until 2026-12-22.
# `Get-Command winget` only asks whether there is one: it stopped as if winget had been run (2026-12-28).
_AT = (r"(?:^|[;|&({\n`]|\bcmd(?:\.exe)?(?:\s+/[a-z](?::\w+)?)*?\s+/[ck]|\$[\w:]+\s*[+]?=(?!=)"
       r"|\b(?:do|then|else|powershell(?:\.exe)?(?:\s+-\w+)*|pwsh(?:\s+-\w+)*|(?:ba|z|da)?sh(?:\.exe)?(?:\s+-\w+)*|npx|sudo|xargs(?:\s+-\w+(?:\s+\d+)?)*|foreach-object|%"
       r"|time|nohup|(?<!get-)command|exec|eval|env|nice|timeout\s+\S+|-exec(?:dir)?|-ok(?:dir)?)\s)\s*['\"]?\s*(?:&\s*)?")


def _cmd(*names: str) -> re.Pattern:
    return re.compile(_AT + r"(?:" + "|".join(names) + r")(?:\.exe|\.cmd|\.ps1|\.bat)?(?![\w.-])", re.I)


def _any(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.I)


# Code given on the command line, or a program told to fetch what it runs.
_INLINE = _any(r"\b(?:python[\d.]*|py|node|bun|deno|ruby|perl|php)(?:\.exe)?\b[^;|&\n]*?\s(?:-c|-e|-p|-pe|-r|--eval|--print|eval)\b")
# What such code reaches out with, or goes round this check with. `python -c "print(1+1)"` is ordinary
# work; one line that opens a socket is a curl by another name (all of these ran unasked, 2026-12-22).
_INLINE_REACHES = _any(r"\b(?:urllib|requests|httpx|aiohttp|socket|http\.client|ftplib|smtplib|xmlrpc|fetch\s*\(|https?\s*\.\s*(?:get|request)|net\.(?:connect|createconnection)|"
                       r"websocket|xmlhttprequest|dgram|dns|subprocess|child_process|popen|os\.system|importlib|__import__|getattr|b64decode|atob|exec\s*\(|eval\s*\()"
                       r"|require\(\s*['\"](?:node:)?(?:https?|net|tls|dgram|dns|child_process)['\"]")

_REASONS: list[tuple[str, tuple[re.Pattern, ...]]] = [
    ("it hides what it runs", (
        _any(r"\b(?:iex|invoke-expression)\b"), _any(r"\s-e(?:nc|ncodedcommand|c)?\s+[A-Za-z0-9+/=]{16,}"),
        # Loading one of .NET's own libraries by name is how PowerShell opens a zip, and hides nothing.
        _any(r"frombase64string|\badd-type\b(?!\s+-assemblyname\s+['\"]?system\.[\w.]+['\"]?\s*(?:$|[;\n]))|\[(?:system\.)?reflection\.|downloadstring|downloadfile|scriptblock\]::create"),
        # A program whose name is worked out as it runs.
        # `r`m x` is rm to PowerShell, and a new name for a command is the same trick.
        _cmd("set-alias", "new-alias", "sal", "nal"), _any(r"&\s*\"[^\"`]*`"),
        _any(r"(?:^|[;|\n{(])\s*[&.]\s*[\(\$]"), _any(r"\|\s*(?:sh|bash|zsh|powershell|pwsh|cmd|python3?|node)(?:\.exe)?\b"),
    )),
    ("it deletes files", (
        _cmd("remove-item", "rm", "del", "erase", "rd", "rmdir", "ri", "unlink", "rimraf", "clear-content", "clc", "shred", "del-cli", "truncate", "dd"),
        _any(r"::delete\s*\(|\brmtree\b|\bos\.(?:remove|unlink|rmdir)\b|\b(?:unlink|rm|rmdir)(?:sync)?\s*\(|\.delete\s*\(|-delete\b|\brobocopy\b.*/(?:mir|purge|move)\b"),
    )),
    # Git's own settings can name a program, and it runs it: `git -c alias.x=!calc x`, `git -c core.pager=calc log`.
    ("it has git run something else", (
        _any(r"\bgit\b[^;|&\n]*\s(?:-c\s*['\"]?(?:core\.(?:sshcommand|pager=(?!['\"]?(?:cat|less)?\b['\"]?(?:\s|$))|editor|fsmonitor|hookspath|gitproxy|askpass|worktree)|alias\.|pager\.|credential\.|diff\.(?:external|\w+\.)|difftool\.|merge\.\w+\.|"
             r"mergetool\.|filter\.|gpg\.|sequence\.|include\.|includeif\.|protocol\.|ssh\.|url\.|http\.)|--config-env\b|--exec-path=|--upload-pack\b|--receive-pack\b)"),
        _any(r"\bgit_(?:ssh|ssh_command|external_diff|askpass|editor|sequence_editor|exec_path|proxy_command|config\w*|dir)\s*="),
    )),
    ("it throws away work or changes the history in git", (
        _any(r"\bgit\b[^;|&\n]*\s(?:reset\b[^;|&\n]*--(?:hard|merge|keep)|clean\b|restore\b|rebase\b|filter-branch\b|filter-repo\b|gc\b|reflog\s+(?:expire|delete)|update-ref\b|worktree\s+remove\b|stash\s+(?:drop|clear)\b|rm\b)"),
        _any(r"\bgit\b[^;|&\n]*\scheckout\b[^;|&\n]*(?:\s--(?:\s|$)|\s-f\b|\s--force\b|\s\.(?:\s|$))"), _any(r"\bgit\b[^;|&\n]*\sswitch\b[^;|&\n]*(?:\s-f\b|--force|--discard-changes)"),
        _any(r"\bgit\b[^;|&\n]*\s(?:branch|tag)\b[^;|&\n]*\s(?:-d|--delete|-f|--force)\b"), _any(r"\bgit\b[^;|&\n]*\scommit\b[^;|&\n]*--amend"),
        _any(r"\bgit\b[^;|&\n]*\sconfig\b(?![^;|&\n]*(?:--get|--list|\s-l\b))"),
    )),
    ("it sends something out of this computer", (
        _any(r"\bgit\b[^;|&\n]*\s(?:push|send-email|remote\s+(?:add|set-url))\b"),
        # A name looked up is a message to whoever answers for it.
        _cmd("nslookup", "resolve-dnsname", "dig", "ping", "test-connection", "test-netconnection", "tnc", "tracert", "traceroute"),
        # PowerShell's own ways to a socket.
        _any(r"\bnet\.(?:webclient|webrequest|httpwebrequest|sockets|websockets|http|mail|dns)\b|\b(?:tcpclient|udpclient|httpclient|webclient)\b|\b(?:msxml2|winhttp|microsoft)\.\w*xmlhttp|winhttprequest"),
        _any(r"\bgh\s+(?!(?:\w+\s+)?(?:view|list|status|diff|checks)\b)\w"),
        _any(r"\b(?:npm|pnpm|yarn|bun|cargo|poetry|uv|gem|dotnet\s+nuget|docker|podman)\s+(?:run\s+)?(?:publish|push|login|adduser|unpublish|deprecate)\b"),
        _cmd("twine", "vercel", "netlify", "wrangler", "cf", "flyctl", "fly", "heroku", "firebase", "supabase", "aws", "gcloud", "az", "terraform",
             "kubectl", "helm", "ssh", "scp", "sftp", "ftp", "rsync", "rclone", "ngrok", "cloudflared", "nc", "ncat", "telnet", "send-mailmessage"),
        _any(r"\b(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:deploy|release)\b"),
        _any(r"\b(?:make|just|rake|task|nx|turbo|gradlew?|mvnw?|invoke)\b[^;|&\n]*\s(?:deploy|release|publish|upload)\b"),
    )),
    ("it changes this computer, not the project", (
        _cmd("shutdown", "restart-computer", "stop-computer", "stop-process", "spps", "kill", "pkill", "taskkill", "reg", "regedit", "sc", "netsh", "schtasks",
             "setx", "icacls", "takeown", "attrib", "cacls", "chmod", "chown", "format", "diskpart", "bcdedit", "cipher", "wmic", "msiexec", "runas", "sudo",
             "start-process", "saps", "start", "explorer", "invoke-item", "ii", "winget", "choco", "scoop", "apt", "apt-get", "brew", "dism",
             "set-executionpolicy", "set-service", "stop-service", "start-service", "restart-service", "suspend-service", "new-service", "remove-service", "register-scheduledtask", "new-localuser",
             "mklink", "set-acl", "set-clipboard", "invoke-command", "icm", "enter-pssession", "new-pssession", "invoke-wmimethod", "invoke-cimmethod"),
        _any(r"\)\s*\.\s*kill\s*\("),
        # Windows programs whose use here is running something else.
        _cmd("mshta", "rundll32", "regsvr32", "wscript", "cscript", "installutil", "regasm", "odbcconf", "forfiles", "wsl"),
        # A container that is handed part of this disk, or all of the machine.
        _any(r"\b(?:docker|podman)\b[^;|&\n]*\s(?:-v|--volume|--mount|--privileged|--pid|--network[= ]host|--net[= ]host)\b"),
        _any(r"\bhk(?:lm|cu|cr|u)(?::|\\)|\bhkey_\w+|\bregistry::"), _any(r"setenvironmentvariable"),
        _any(r"\b(?:npm|pnpm|yarn|bun)\b[^;|&\n]*\s(?:-g|--global|global)\b"), _any(r"\b(?:npm|pnpm|yarn)\s+config\s+set\b"),
    )),
    ("it may show a password or key", (
        _any(r"(?<![\w$])\.env(?![\w(])|(?<![\w$])\.en?[*?\[]|\bid_(?:rsa|ed25519|ecdsa)\b|\.(?:pem|pfx|p12|key)\b(?!\s*=)|[\\/]\.(?:ssh|aws|gnupg|kube|azure|docker)\b|\.(?:npmrc|pypirc|netrc|git-credentials)\b"),
        _any(r"\bcmdkey\b|\bvaultcmd\b|get-credential|get-secret|convertfrom-securestring|credential\s+fill|login\s+data"),
        _any(r"\b(?:get-childitem|gci|ls|dir|get-item)\s+env:|\b(?:cd|sl|set-location|push-location|pushd)\s+env:|\benv:[\\/]?\w*(?:key|token|secret|pass|pwd\b)\w*|(?:^|[;|&]|\bcmd(?:\.exe)?\s+/[ck])\s*['\"]?\s*(?:set|printenv|env)\s*(?:['\"]?\s*$|[;|&>])"),
        # The whole environment at once, or a variable named for what it holds. One plain variable is fine.
        _any(r"getenvironmentvariables\b|\bprocess\.env\b(?!\s*(?:\.|\[))|\bos\.environ\b(?!\s*(?:\.get\b|\[))"
             r"|\b(?:process\.env|os\.environ|getenv|getenvironmentvariable)\b[^;\n]{0,12}?\w*(?:key|token|secret|passw)"),
    )),
]

_WEB = _any(r"\b(?:invoke-webrequest|iwr|invoke-restmethod|irm|start-bitstransfer|curl|wget|aria2c|certutil|bitsadmin)\b")
# Fetching a program and running it, whatever fetches it.
_FETCHES_CODE = _any(r"\bnpx\b[^;|&\n]*\s(?:-y|--yes)\b|\b(?:pnpm|yarn|bun)\s+(?:dlx|x)\b|\b(?:bunx|uvx|pipx)\b"
                     r"|\bgit\b[^;|&\n]*\s(?:clone|ls-remote|submodule\s+(?:add|update))\b")
# These take an address as happily as a name: a package, a script, a remote.
_TAKES_ADDRESS = _any(r"\b(?:npm|pnpm|yarn|bun|npx|pip[\d.]*|uv|poetry|cargo|go|gem|composer|dotnet|deno|node|python[\d.]*|git)(?:\.exe|\.cmd)?\b[^;|&\n]*?\s['\"]?(?:git\+|github:|git@|(?:https?|ssh|git|ftp)://(?!(?:localhost|127\.0\.0\.1|\[::1\])[:/]))")
# Something in a folder run by its path, but for the tools a project keeps in its own folders.
_RUNS_FILE = _any(r"(?:^|[;|&\n{(=])\s*(?:&\s*['\"]?)?(?!(?:\.[\\/])?(?:\.?venv|node_modules[\\/]\.bin)[\\/])(?:\.{1,2}[\\/]|[a-z]:[\\/]|[\w.-]+[\\/])[^\s;|&]"
                  r"|\bcmd(?:\.exe)?\s+/[^;|&\n]*\.(?:exe|bat|cmd|com|msi)\b")
_UNPACKS = _any(r"\bexpand-archive\b|\btar(?:\.exe)?\s+-?-?[a-z]*x|\b(?:unzip|7z|7za|extracttodirectory|extracttofile)\b")
# Outside the project these hold sign-ins, keys or what was typed. Looking elsewhere is fine; this is still asked.
_PRIVATE = _any(r"[\\/](?:user data|local state|cookies|web data|microsoft[\\/](?:credentials|protect|vault|crypto))(?:[\\/'\"\s]|$)|\b(?:logins\.json|key[34]\.db|cookies\.sqlite|wallet\.dat|"
                r"consolehost_history|config[\\/]sam\b|ntds\.dit)|\.(?:kdbx?|ppk|jks|keystore|ovpn|rdp)\b|[\\/](?:1password|bitwarden|keepass\w*|exodus|electrum)\b|\b(?:credentials?|secrets?|passwords?|tokens?)\.(?:json|txt|ya?ml|toml|ini|db|csv)\b"
                r"|\.(?:azure|config[\\/]gcloud|config[\\/]gh)\b|\brclone\.conf\b|\bauth\.json\b")
_HUNTS = _any(r"\b(?:select-string|sls|findstr|where-object|where|\?)\b[^;|\n]*(?:passw|secret|api[_\s.-]?\??key|private.?key|credential|seed.?phrase|bearer|\btokens?\b)")
_LOCAL_URL = _any(r"https?://(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?(?=[/\s'\"?#)]|$)")
_MESSAGE = re.compile(r"\s(?:-m|--message)[= ]\s*(['\"]).*?\1", re.I | re.S)
_URL = _any(r"\b(?:https?|ftp|file|wss?)://[^\s'\")]+")

# Files that run by themselves later, or say what may run (coding/hooks.py PROTECTED).
_LATER = _any(r"(?:^|[\s'\"\\/=])\.(?:git|primnox|claude|vscode|husky)[\\/]|\.github[\\/]workflows|\.mcp\.json|\$profile\b")
_WRITES = _any(r">|\b(?:set-content|sc|add-content|ac|out-file|tee-object|tee|copy-item|copy|cp|cpi|move-item|move|mv|mi|new-item|ni|ren|rename-item|writeall\w+|writefile\w*|open)\b")
_NOT_A_WRITE = _any(r"\d?>\s*&\s*\d|\d?>\s*(?:\$null|nul|/dev/null)\b|=>|->|\*>\s*\$null")

_DRIVE = re.compile(r"(?<![A-Za-z])([A-Za-z]:[\\/][^\s'\"`;|<>,)]*)")
_QUOTED = re.compile(r"(['\"])([A-Za-z]:[\\/].*?)\1")
_UP = re.compile(r"(?:^|[\s'\"=\\/(,])\.\.(?:[\\/]|$|[\s'\",;)|])")
_HOME = _any(r"(?:^|[\s'\"=(,])~(?:[\\/]|$|\s)|\$home\b|\$env:(?:userprofile|appdata|localappdata|programdata|programfiles|systemroot|windir|temp|tmp|public|onedrive|homepath)\b"
             r"|%(?:userprofile|appdata|localappdata|programdata|programfiles|systemroot|windir|temp|tmp|public|homepath)%|getfolderpath")
# "\\Users\\me" with no drive letter is on this drive all the same.
_ROOTED = _any(r"(?:^|[\s'\"=(,])\\(?:users|windows|programdata|program files(?: \(x86\))?)(?:\\|['\"\s]|$)")
# The same with no letter, another drive with no slash ("type D:a.txt" is wherever D: was last), or a folder as
# other systems write it. Only as what a file command opens: elsewhere "\\d", "x:" and "/users" are ordinary text.
_NAMED = r"/(?:users|windows|programdata|program files|home|root|etc|var|tmp|usr|opt|mnt|media|srv|proc|private|library|system|applications|volumes)(?![\w-])"
_OPENS = (r"(?:^|[\s;|&({\"'])(?:cd|chdir|sl|set-location|push-location|pushd|dir|ls|gci|get-childitem|get-item|gi|type|cat|gc|get-content|more|head|tail|copy|cp|cpi|copy-item|move|mv|mi|move-item|"
          r"set-content|add-content|out-file|new-item|ni|mkdir|md|tar|expand-archive|robocopy|xcopy)")
_ELSEWHERE = _any(_OPENS + r"\s+(?:-\w+\s+)*['\"]?(?:\\(?!\\)|[a-z]:(?![\\/])|" + _NAMED + ")")
_OTHER_DRIVE = _any(r"(?:^|[;&|\n])\s*[a-z]:\s*(?:$|[;&|\n])|\b(?:copy|cp|cpi|copy-item|move|mv|mi|move-item)\s[^;|&\n]*\s['\"]?(?:[a-z]:(?=[\w.$]|['\"]?(?:\s|$))|" + _NAMED + ")")
_POSIX = _any(r"(?:^|[\s'\"=(,])(" + _NAMED + r"[^\s'\"`;|<>,)]*)")
_UNC = re.compile(r"(?:^|[\s'\"=(,])(?:\\\\[\w.$?-]+\\|//[\w.$?-]+/)")

# What a name is compared with is a pattern, not a place: '\\\\node_modules\\\\' read as a network share.
_PATTERN = re.compile(r"(-[ci]?(?:not)?(?:match|like|replace|split|contains)\s+)(['\"]).*?\2", re.I)


# "${env:APPDATA}" is $env:APPDATA.
_BRACED = re.compile(r"\$\{(\w+(?::\w+)?)\}")


def _inside(path: str, folder: Path) -> bool:
    try:
        # The text as it would be opened: "C:\\proj\\..\\other" is other.
        target, root = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder))
        return target == root or target.startswith(root.rstrip("\\/") + os.sep)
    except (OSError, ValueError):
        return False


def _leaves(command: str, folder: Path, also: tuple[Path, ...] = ()) -> bool:
    quoted = [m[1] for m in _QUOTED.findall(command)]
    paths_ = quoted + _DRIVE.findall(_QUOTED.sub(" ", command))
    if str(folder).startswith("/"):
        paths_ += _POSIX.findall(command)
    return (any(not any(_inside(p, f) for f in (folder, *also)) for p in paths_) or bool(_ELSEWHERE.search(command)) or bool(_OTHER_DRIVE.search(command)) or bool(_UP.search(command)) or bool(_HOME.search(command))
            or bool(_UNC.search(command)) or bool(_ROOTED.search(command)))


def _own_port() -> re.Pattern:
    return re.compile(rf"(?<!\d){re.escape(os.getenv('PRIMNOX2_PORT') or '4109')}(?!\d)")


_IN_QUOTES = re.compile(r"\"[^\"]*\"|'[^']*'")
_CHECKOUT = _any(r"\bgit\b[^;|&\n]*?\scheckout\s+([^;|&\n]*)")


def _undoes_a_file(command: str, folder: Path) -> bool:
    """`git checkout src/a.py` drops what was changed in that file; `git checkout feature` moves to a branch."""
    for rest in _CHECKOUT.findall(command):
        for word in rest.split():
            word = word.strip("'\"")
            try:
                if word and not word.startswith("-") and (Path(folder) / word).exists():
                    return True
            except (OSError, ValueError):
                return True
    return False


def _more_than_a_look(command: str, folder: Path, also: tuple[Path, ...], otherwise: str) -> str | None:
    """None when all `command` does is look, make folders and save new files; else why it asks."""
    try:
        command_looks.check(command, folder, also)
    except command_looks.Unsure as unsure:
        return unsure.why or otherwise
    return None


def _primnoxs_own(command: str, folder: Path) -> bool:
    """The folder with every chat, the account and the keys' vault (dirs.py keeps a model out of it too)."""
    named = re.sub(re.escape(str(folder)), " ", command, flags=re.I)
    return bool(re.search(r"primnox\.db|(?<![\w-])" + re.escape(paths.root().name) + r"(?![\w-])", named, re.I))


def went_to_the_web(command: str) -> bool:
    """Whether a command that ran may have brought a file in."""
    return any(not _LOCAL_URL.match(u) for u in _URL.findall(command or "")) and bool(_WEB.search(command or ""))


def reason_to_ask(command: str, folder: "Path | None", also: "tuple[Path, ...]" = (), downloaded: Callable[[], bool] = lambda: False) -> str | None:
    """Why Auto mode puts `command` to the person, as the end of "Auto mode stops here because …".

    `also` is the other folders the person gave this session. `downloaded` says whether Auto let it download
    something: what came in unasked is not also run unasked."""
    text = command or ""
    if folder is None or not text.strip():
        return "there is no project folder to run it in"
    if len(text) > MAX_CHARS or len(re.findall(r"\bgit\b", text, re.I)) > MAX_GIT:
        return "it is too long to check"
    # One space means what a thousand do, but a thousand stopped the whole app for as long as this read them.
    text = re.sub(r"[^\S\n]+", " ", re.sub(r"\s*\n\s*", "\n", text))
    text = _BRACED.sub(r"$\1", text)
    plain = _URL.sub(" ", text)
    for why, patterns in _REASONS:
        if any(p.search(text) for p in patterns):
            return why
    # `r`m x` is rm to PowerShell. In quotes a backtick is a new line or a tab, and ordinary.
    if re.search(r"\w`\w", _IN_QUOTES.sub(" ", text)):
        return "it hides what it runs"
    if _undoes_a_file(text, folder):
        return "it throws away work or changes the history in git"
    # Primnox's own service: its settings, memories and sessions. local_key.py refuses it; this says so sooner.
    if _own_port().search(text) and re.search(r"localhost|127\.|0\.0\.0\.0|::1|\[::\]", text, re.I):
        return "it talks to Primnox itself"
    # Without its plain words, `git commit -m "see https://…"` reads as an address to fetch.
    if _FETCHES_CODE.search(text) or _TAKES_ADDRESS.search(_MESSAGE.sub(" ", text)):
        return "it downloads something from the internet"
    if _INLINE.search(text) and (_INLINE_REACHES.search(text) or any(not _LOCAL_URL.match(u) for u in _URL.findall(text))):
        return "it has code in it that reaches past this check"
    if _WEB.search(text):
        urls = _URL.findall(text)
        if not urls or any(not _LOCAL_URL.match(u) for u in urls):
            why = _more_than_a_look(text, folder, also, "it reaches the internet")
            if why:
                return why
    if _LATER.search(plain) and (_WRITES.search(_NOT_A_WRITE.sub(" ", plain)) or _WEB.search(text) or _UNPACKS.search(text)):
        return "it may change a file that runs by itself later"
    if (_RUNS_FILE.search(text) or _UNPACKS.search(text)) and downloaded():
        why = _more_than_a_look(text, folder, also, "it may run something this session downloaded")
        if why:
            return why
    bare = _PATTERN.sub(r"\1 ", plain)
    if _leaves(bare, folder, also):
        # A name on the network is another computer, and Windows signs in to it with your account.
        if _UNC.search(bare):
            return "it reaches another computer on your network"
        if _primnoxs_own(text, folder):
            return "it reads Primnox's own data: your chats, account and keys"
        if _PRIVATE.search(plain) or _HUNTS.search(plain):
            return "it may show a password or key"
        return _more_than_a_look(text, folder, also, "it may change something outside the project folder")
    return None
