"""What Auto mode still asks about: why a command should be looked at first, or None.

Auto mode (asked for by the owner 2026-12-17, after "Edit automatically" stopped
seven times in 45 seconds to list a folder) runs commands without asking. What
can't be taken back, changes something outside the project or sends something to
another computer is still put to the person. Looking anywhere on the PC and
downloading a file go ahead since 2026-12-28 (command_looks.py).

This reads the command's text. It is a net and not a wall: a script the model
writes and then runs can do what its command line doesn't say. So it leans
towards asking, and a command it can't read asks too.

A word can be written so that only the shell reads it: `r""m x`, `'.e'+'nv'`,
`$m='Delete'; $x.$m()`. So the text is judged twice, as it stands and as
PowerShell would put it together (`_put_together`). Of 83 ways to get rid of one
file, run in a real PowerShell on 2026-12-28, 29 went through unasked before that.
"""
from __future__ import annotations

import json
import os
import re
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Callable

from .. import paths
from . import command_looks, command_plain

MAX_CHARS = 4000
# More than a person's or a model's command has, and enough of them made the git patterns take minutes.
MAX_GIT = 30

# A word that starts a command: at the start, or after something that begins a new one.
# That includes a command handed to another shell, to a program that only runs what follows it, or kept in a
# variable: `cmd /q /c del x`, `bash -c "rm -rf x"` and `$a = Remove-Item x` ran unasked until 2026-12-22.
# `Get-Command winget` only asks whether there is one: it stopped as if winget had been run (2026-12-28).
_AT = (r"(?:^|[;|&({\n`]|\bcmd(?:\.exe)?(?:\s+/[a-z](?::\w+)?)*?\s+/[ck]|\$[\w:]+\s*[+]?=(?!=)"
       r"|\b(?:do|then|else|powershell(?:\.exe)?(?:\s+-\w+)*|pwsh(?:\s+-\w+)*|(?:ba|z|da)?sh(?:\.exe)?(?:\s+-\w+)*|npx|sudo|xargs(?:\s+-\w+(?:\s+\d+)?)*|foreach-object|%"
       r"|time|nohup|(?<!get-)command|exec|eval|env(?:\s+-\w+|\s+\w+=\S+){0,8}|nice(?:\s+-n?\s*-?\d+)?|timeout\s+\S+|-exec(?:dir)?|-ok(?:dir)?"
       r"|setsid|stdbuf(?:\s+-\w+){0,4}|ionice(?:\s+-\w+(?:\s+\d+)?){0,4}|busybox|coproc|doas|watch(?:\s+-\w+(?:\s+\d+)?){0,4})\s)\s*['\"]?\s*(?:&\s*|[.!]\s+)?"
       # `/bin/rm x`, `Microsoft.PowerShell.Management\Remove-Item x`.
       r"(?:(?:/[\w.-]+){0,5}/s?bin/|[\w.]+\\(?=\w+-\w))?")


def _cmd(*names: str) -> re.Pattern:
    return re.compile(_AT + r"(?:" + "|".join(names) + r")(?:\.exe|\.cmd|\.ps1|\.bat)?(?![\w.-])", re.I)


def _any(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.I)


def _starts(*names: str) -> re.Pattern:
    """Commands whose names are ordinary words too ("open", "host", "mount"): only where a command plainly begins."""
    return re.compile(r"(?:^|[;|&]|\b(?:ba|z|da)?sh\s+(?:-\w+\s+)*-\w*c\s+['\"])\s*(?:" + "|".join(names) + r")(?=\s+[^\s=(:+]|\s*(?:$|[;|&]))", re.I)


# Code given on the command line, or a program told to fetch what it runs.
_INLINE = _any(r"\b(?:python[\d.]*|py|node|bun|deno|ruby|perl|php)(?:\.exe)?\b[^;|&\n]*?\s(?:-c|-e|-p|-pe|-r|--eval|--print|eval)\b")
# What such code reaches out with, or goes round this check with. `python -c "print(1+1)"` is ordinary
# work; one line that opens a socket is a curl by another name (all of these ran unasked, 2026-12-22).
_INLINE_REACHES = _any(r"\b(?:urllib|requests|httpx|aiohttp|socket|http\.client|ftplib|smtplib|xmlrpc|fetch\s*\(|https?\s*\.\s*(?:get|request)|net\.(?:connect|createconnection)|"
                       r"websocket|xmlhttprequest|dgram|dns|(?:open|create)_(?:unix_)?connection|create_datagram_endpoint|webbrowser|_socket|ssl|http2|paramiko|ctypes|io::socket|tcpsocket|fsockopen|net::http|curl_init|"
                       r"os\.(?:exec|spawn|posix_spawn|startfile)|import\s+os\s+as|subprocess|child_process|popen|os\.system|importlib|__import__|getattr|b64decode|atob|exec\s*\(|eval\s*\()"
                       r"|(?:require|import)\(\s*(?:['\"](?:node:)?(?:https?|http2|net|tls|dgram|dns|child_process|cluster|worker_threads)['\"]|[^'\"\s)])")
# Code on the command line that leaves the folder by asking where home or the top of the disk is.
_INLINE_LEAVES = _any(r"\bpath\.home\b|\bexpanduser\b|\bhomedir\s*\(|\buserinfo\s*\(|\b(?:os|path)\.(?:sep|pardir|altsep)\b|\.parents?\b|\bchdir\s*\(|\bgettempdir\b|\btmpdir\s*\(|\bpwd\.getpw|\broot_?dir\b")

_REASONS: list[tuple[str, tuple[re.Pattern, ...]]] = [
    ("it hides what it runs", (
        _any(r"\b(?:iex|invoke-expression)\b"), _any(r"\s-e(?:nc|ncodedcommand|c)?\s+[A-Za-z0-9+/=]{16,}"),
        # Loading one of .NET's own libraries by name is how PowerShell opens a zip, and hides nothing.
        _any(r"frombase64string|\badd-type\b(?!\s+-assemblyname\s+['\"]?system\.[\w.]+['\"]?\s*(?:$|[;\n]))|\[(?:system\.)?reflection\.|downloadstring|downloadfile|scriptblock\]::create"),
        # A program whose name is worked out as it runs.
        # `r`m x` is rm to PowerShell, and a new name for a command is the same trick.
        _cmd("set-alias", "new-alias", "sal", "nal"), _any(r"&\s*\"[^\"`]*`"),
        # PowerShell's own back doors to a command or a method by name.
        _any(r"\$executioncontext\b|\.getmethod\s*\(|\.invokemember\s*\(|\.psobject\.methods\b"),
        # A letter given by its number has no use in a command but to keep a word from being read. Tabs, line ends
        # and quotes are given that way for ordinary reasons.
        _any(r"\[char(?:\[\])?\]\s*\(?\s*(?!(?:9|10|13|27|34|39|96|0x0?[9ad]|0x1b)\b)|\bchr\s*\(\s*(?!(?:9|10|13|27|34|39)\s*\))|\bfrom(?:charcode|codepoint)\b|\bfromhex\b|\bunhexlify\b"
             r"|\\x[2-7][0-9a-f]|\\u00[2-7][0-9a-f]"),
        # What another shell runs is worked out first: bash -c '$(cat x) y', bash -c '$a y'.
        _any(r"\b(?:ba|z|da)?sh(?:\.exe)?\s+(?:-\w+\s+)*-\w*c\s*['\"]\s*(?:[^'\"\n]*[;|&]\s*)?(?:\$\(|`|\$\{?\w+\}?\s)"),
        _any(r"(?:^|[;|\n{(])\s*[&.]\s*[\(\$]"), _any(r"\|\s*(?:(?:sh|bash|zsh|powershell|pwsh|cmd)(?:\.exe)?\b|(?:python3?|node)(?:\.exe)?\b"
                                                          # Told which program of the project, it is only given something to read. (`python -m code` runs what it is given.)
                                                          r"(?!\s+(?:-m\s+json\.tool\b|[\w./\\-]+\.(?:py|[mc]?js|ts)\b)))"),
    )),
    ("it deletes files", (
        _cmd("remove-item", "rm", "del", "erase", "rd", "rmdir", "ri", "unlink", "rimraf", "clear-content", "clc", "shred", "del-cli", "truncate", "dd"),
        # `$_ | % Delete` calls it by name, and tar can take away what it packs.
        _any(r"(?:%|\bforeach-object|\bforeach)\s+(?:-membername\s+)?['\"]?delete\b|--remove-files\b|\bfrom\s+os\s+import\b[^;\n]*(?:\b(?:remove|unlink|rmdir|removedirs|truncate)\b|\*)|\bos\.(?:removedirs|truncate)\b"),
        _any(r"\b(?:perl|ruby|php)\b[^\n]*\bunlink\b|\b(?:file|fileutils|dir)\.(?:delete|unlink|rm\w*)\b"),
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
    # A tool for one thing that is told to start another.
    ("it has one program run another", (
        _any(r"--checkpoint-action\b|--to-command\b|\brg\b[^;|&\n]*\s--pre\b|--use-compress-program\b|--open-files-in-pager\b|\bvim?\b[^;|&\n]*\s(?:-c\s*|\+)['\"]?:?!"),
        _any(r"\b[gmn]?awk\b[^\n]*(?:\bsystem\s*\(|\|&|\|\s*getline)|\bsed\b[^;|&\n]*\s['\"]?(?:\d+|\$)?(?:,(?:\d+|\$))?e\s+\w|\b(?:perl|ruby|php)\b[^\n]*(?:\bsystem\b|\bexec\b|\bshell_exec\b|\bpassthru\b|\bproc_open\b|%x)"),
        _any(r"\bgdb\b[^\n]*\s-ex\b|\bemacs\b[^\n]*\s--eval\b|\bfd\b[^;|&\n]*\s(?:-x|--exec(?:-batch)?)\s"), _cmd("parallel"),
    )),
    # A link in the project to a place outside it: everything after goes through a path that looks like the project's.
    ("it makes a link, which can lead out of the project folder", (
        _cmd("ln"), _any(r"\s-(?:itemtype|type|ty|it\w*)\s+['\"]?(?:symboliclink|junction|hardlink)\b|\bsymlink(?:sync|_to)?\s*\(|\bhardlink_to\s*\(|\b(?:os|fs)\.link(?:sync)?\s*\("),
    )),
    ("it sends something out of this computer", (
        # bash and awk open a socket as if it were a file.
        _any(r"/dev/(?:tcp|udp)/|/inet[46]?/(?:tcp|udp)/|\bopenssl\s+s_client\b|\bgit\b[^;|&\n]*\sarchive\b[^;|&\n]*\s--remote\b|\bhg\s+push\b|\bsvn\s+(?:commit|ci|import)\b"),
        # A database on another computer. A bare name ("db") is a container next to this one.
        _any(r"\bnet\s+use\b|\b(?:psql|pg_dump|pg_restore|mysql|mysqldump|mariadb|redis-cli|sqlcmd|mongosh?|mongodump|clickhouse-client)\b[^;|&\n]*\s(?:-h\s*|-s\s*|--host[= ]\s*)['\"]?(?!127\.0\.0\.1\b)[\w-]+\.[\w.-]+"
             r"|\b(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|rediss?|amqps?|mqtts?|ssh|sftp|smb|ldaps?)://(?:[^\s@/'\"]*@)?(?!127\.0\.0\.1\b)[\w-]+\.[\w.-]+"),
        _any(r"\bgit\b[^;|&\n]*\s(?:push|send-email|remote\s+(?:add|set-url))\b"),
        # A name looked up is a message to whoever answers for it.
        _cmd("nslookup", "resolve-dnsname", "dig", "ping", "test-connection", "test-netconnection", "tnc", "tracert", "traceroute"),
        # PowerShell's own ways to a socket.
        _any(r"\bnet\.(?:webclient|webrequest|httpwebrequest|sockets|websockets|http|mail|dns)\b|\b(?:tcpclient|udpclient|httpclient|webclient)\b|\b(?:msxml2|winhttp|microsoft)\.\w*xmlhttp|winhttprequest"),
        _any(r"\bgh\s+(?!(?:\w+\s+)?(?:view|list|status|diff|checks)\b)\w"),
        _any(r"\b(?:npm|pnpm|yarn|bun|cargo|poetry|uv|gem|dotnet\s+nuget|docker|podman)\s+(?:run\s+)?(?:publish|push|login|adduser|unpublish|deprecate)\b"),
        _cmd("twine", "vercel", "netlify", "wrangler", "cf", "flyctl", "fly", "heroku", "firebase", "supabase", "aws", "gcloud", "az", "terraform",
             "socat", "smbclient", "lftp", "tftp", "sendmail", "mailx", "mutt", "lynx", "w3m", "elinks", "whois", "getent", "curlie", "xh", "gsutil", "s3cmd", "azcopy", "doctl", "glab",
             "mosquitto_pub", "websocat", "grpcurl", "plink", "pscp", "psftp", "croc", "wormhole", "localtunnel", "sshfs", "restic", "borg", "kubectl", "helm", "ssh", "scp", "sftp", "ftp", "rsync", "rclone", "ngrok", "cloudflared", "nc", "ncat", "telnet", "send-mailmessage"),
        _any(r"\b(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:deploy|release)\b"),
        _any(r"\b(?:make|just|rake|task|nx|turbo|gradlew?|mvnw?|invoke)\b[^;|&\n]*\s(?:deploy|release|publish|upload)\b"),
    )),
    # What a database in a container holds is nowhere else.
    ("it deletes the data Docker keeps for this project, a database for one", (
        _any(r"\b(?:docker|podman)\s+volume\s+(?:rm|remove|prune)\b|\b(?:docker|podman)\s+system\s+prune\b[^;|&\n]*--volumes|\b(?:docker|podman)(?:\s+|-)compose\b[^;|&\n]*\s(?:down|rm)\b[^;|&\n]*\s(?:-v|--volumes)\b"),
    )),
    ("it changes this computer, not the project", (
        _cmd("shutdown", "restart-computer", "stop-computer", "stop-process", "spps", "kill", "pkill", "taskkill", "reg", "regedit", "sc", "netsh", "schtasks",
             "setx", "icacls", "takeown", "attrib", "cacls", "chmod", "chown", "format", "diskpart", "bcdedit", "cipher", "wmic", "msiexec", "runas", "sudo",
             "start-process", "saps", "start", "explorer", "invoke-item", "ii", "winget", "choco", "scoop", "apt", "apt-get", "brew", "dism",
             "set-executionpolicy", "set-service", "stop-service", "start-service", "restart-service", "suspend-service", "new-service", "remove-service", "register-scheduledtask", "new-localuser",
             "mklink", "set-acl", "set-clipboard", "invoke-command", "icm", "enter-pssession", "new-pssession", "invoke-wmimethod", "invoke-cimmethod"),
        _any(r"\)\s*\.\s*kill\s*\("),
        # The same on macOS and Linux, and some of Windows' own (2026-12-28).
        _cmd("crontab", "systemctl", "loginctl", "launchctl", "killall", "tskill", "useradd", "userdel", "usermod", "passwd", "chpasswd", "visudo", "doas", "pkexec", "pbcopy", "insmod", "modprobe", "iptables", "nft", "ufw",
             "dpkg", "rpm", "pacman", "dnf", "yum", "snap", "flatpak", "nix-env", r"mkfs(?:\.\w+)?", "fdisk", "parted", "swapoff", "sysctl", "osascript", "dconf", "gsettings", "reboot", "poweroff", "halt", "logoff",
             "fsutil", "vssadmin", "wbadmin", "manage-bde", "powercfg", "pnputil", "rename-computer", "set-mppreference", "add-mppreference", "unregister-scheduledtask", "set-scheduledtask",
             "set-itemproperty", "new-itemproperty", "remove-itemproperty", "new-psdrive", "xdg-open", r"(?:en|dis)able-windowsoptionalfeature", r"(?:new|set|remove|enable|disable)-netfirewall\w*", "import-certificate"),
        _any(r"\bdefaults\s+(?:write|delete)\b|\bnet1?\s+(?:user|localgroup|start|stop|share|accounts)\b"),
        # Installed for every project of this person's, not this one.
        _any(r"\bcargo\s+install\b|\bgo\s+install\s+\S+@|\bgem\s+install\b|\bpip[\d.]*\s+install\b[^;|&\n]*\s--(?:user|break-system-packages)\b"),
        # Windows programs whose use here is running something else.
        _cmd("mshta", "rundll32", "regsvr32", "wscript", "cscript", "installutil", "regasm", "odbcconf", "forfiles", "wsl"),
        # A container that is handed part of this disk, or all of the machine.
        _any(r"\b(?:docker|podman)\b[^;|&\n]*\s(?:-v(?=[\s=]+\S)|--volume|--mount|--privileged|--pid|--network[= ]host|--net[= ]host)\b"),
        _any(r"\bhk(?:lm|cu|cr|u)(?::|\\)|\bhkey_\w+|\bregistry::"), _any(r"setenvironmentvariable"),
        _any(r"\b(?:npm|pnpm|yarn|bun)\b[^;|&\n]*\s(?:-g|--global|global)\b"), _any(r"\b(?:npm|pnpm|yarn)\s+config\s+set\b"),
    )),
    ("it may show a password or key", (
        _any(r"(?<![\w$])\.env(?![\w(])|(?<![\w$])\.en?[*?\[]|\bid_(?:rsa|ed25519|ecdsa)\b|\.(?:pem|pfx|p12|key)\b(?!\s*=)|[\\/]\.(?:ssh|aws|gnupg|kube|azure|docker)\b|\.(?:npmrc|pypirc|netrc|git-credentials)\b"),
        _cmd("get-clipboard", "gcb", "get-history", "pbpaste", "xclip", "xsel", "wl-paste", "screencapture", "secret-tool", "kwallet-query", "aws-vault", "keyring", "lpass", "gopass"),
        _any(r"\bsecurity\s+(?:find|dump|export|unlock)-|\bgpg2?\b[^;|&\n]*\s--export-secret|\s-m\s+keyring\b|\bps\s+-?[a-z]{0,6}e[a-z]{0,6}ww?\b|\bos\.environb\b|\benv\b[^;\n]*\}\s*=\s*process\b|\b_auth(?:token)?\b"
             r"|\b(?:ba|z|da)?sh\s+(?:-\w+\s+)*-\w*c\b[^\n]*(?:\bexport\s+-p\b|\bdeclare\s+-x\b|\bcompgen\s+-e\b|\bprintenv\b|\b(?:env|set)\s*(?:['\"|;>]|$))"),
        _any(r"\bcmdkey\b|\bvaultcmd\b|get-credential|get-secret|convertfrom-securestring|credential\s+fill|login\s+data"),
        _any(r"\b(?:get-childitem|gci|ls|dir|get-item)\s+env:|\b(?:cd|sl|set-location|push-location|pushd)\s+env:|\benv:[\\/]?\w*(?:key|token|secret|pass|pwd\b)\w*|(?:^|[;|&]|\bcmd(?:\.exe)?\s+/[ck])\s*['\"]?\s*(?:set|printenv|env)\s*(?:['\"]?\s*$|[;|&>])"),
        # The whole environment at once, or a variable named for what it holds. One plain variable is fine.
        _any(r"getenvironmentvariables\b|\bprocess\.env\b(?!\s*(?:\.|\[))|\bos\.environ\b(?!\s*(?:\.get\b|\[))"
             r"|\b(?:process\.env|os\.environ|getenv|getenvironmentvariable)\b[^;\n]{0,12}?\w*(?:key|token|secret|passw)"),
    )),
]

# Names that are words as well. A commit's message says "open the door" without opening anything, so these are looked
# for with messages taken out.
_WORDS: list[tuple[str, re.Pattern]] = [
    ("it sends something out of this computer", _starts("host", "mail", "https?", "finger", "gist", r"hub\s+(?:create|push|pull-request|release)", r"mc\s+(?:cp|mirror|pipe)", "nmap")),
    ("it changes this computer, not the project", _starts("open", "at", "mount", "umount", "su", r"init\s+\d", r"port\s+install", "control", "telinit")),
    ("it may show a password or key", _starts(r"op\s+(?:read|item|signin|run|inject)", r"bw\s+(?:get|list|export)", r"pass\s+(?:show|ls|git)", "history")),
]

_WEB = _any(r"\b(?:invoke-webrequest|iwr|invoke-restmethod|irm|start-bitstransfer|curl|wget|aria2c|certutil|bitsadmin)\b")
# Fetching a program and running it, whatever fetches it.
_FETCHES_CODE = _any(r"\bnpx\b[^;|&\n]*\s(?:-y|--yes)\b|\b(?:pnpm|yarn|bun)\s+(?:dlx|x)\b|\b(?:bunx|uvx|pipx)\b"
                     r"|\bgit\b[^;|&\n]*\s(?:clone|ls-remote|submodule\s+(?:add|update))\b"
                     # `npm create vite` is `npx create-vite` under another name. `npm init -y` brings nothing.
                     r"|\b(?:npm|pnpm|yarn|bun)\s+(?:create|init|innit)\s+(?:--?[\w-]+(?:=\S+)?\s+){0,6}@?[a-z\d]")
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
             r"|\$env:(?:home|homedrive|systemdrive|oldpwd|xdg_\w+)\b|\$oldpwd\b|\$pshome\b"
             # The folder above this one, by asking for it.
             r"|\bsplit-path\b[^;|\n]*(?:get-location|\bgl\b|\$pwd|\bpwd\b)|(?:get-location|\$pwd|\bpwd\b|get-item\s+['\"]?\.['\"]?\s*)\)?(?:\.path)?\)?\.(?:parent|root|drive)\b|::getparent\s*\(|::getpathroot\s*\("
             r"|\b(?:getenv|environ|getenvironmentvariable|process\.env)\b\W{0,8}(?:get\W{0,4})?(?:home|userprofile|appdata|localappdata|homepath|systemroot|windir)\b"
             # `cd` with nothing after it goes home, `cd -` to wherever it was before.
             r"|(?:^|[;&|\n])\s*(?:cd|chdir|sl|set-location|pushd)\s*(?:$|[;&|\n]|-(?:\s|$))"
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
    # As it was given: a Path on Windows writes "/home/me" with its own slashes. "//server/share" is Windows' own.
    if re.match(r"/(?!/)", folder.as_posix()):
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


_ADDED_SKILL = re.compile(r"([^\s\\/'\"]{1,80})[\\/]{1,2}skills[\\/]{1,2}[a-z0-9][a-z0-9-]{0,63}[\\/](?!.{0,300}\.\.)", re.I)


# The ones by other people that came with Primnox (skills/loader.py `others`), wherever it is installed.
_OUTSIDE_SKILL = re.compile(r"[^\s'\"|;&]*primnox2[\\/]{1,2}skills[\\/]{1,2}others[\\/](?!.{0,300}\.\.)[^\s'\"|;&]*", re.I)


def _primnoxs_own(command: str, folder: Path) -> bool:
    """The folder with every chat, the account and the keys' vault (dirs.py keeps a model out of it too)."""
    named = re.sub(re.escape(str(folder)), " ", command, flags=re.I)
    return bool(re.search(r"primnox\.db|(?<![\w-])" + re.escape(paths.root().name) + r"(?![\w-])", named, re.I))


def went_to_the_web(command: str) -> bool:
    """Whether a command that ran may have brought a file in."""
    return any(not _LOCAL_URL.match(u) for u in _URL.findall(command or "")) and bool(_WEB.search(command or ""))


# ── read as the shell reads it ───────────────────────────────────────────────
_POSIX_SHELL = _any(r"\b(?:ba|z|da)?sh(?:\.exe)?\s+(?:-\w+\s+)*-\w*c\b")
_HOLDS_TEXT = re.compile(r"\$(\w+)\s*=\s*(['\"])([^'\"\n$`]{0,200})\2")
_HOLDS_WORD = re.compile(r"(?<![\w$.-])(\w+)=(['\"]?)([\w./-]{1,100})\2(?=[\s;&])")
_FILLED_IN = re.compile(r"(['\"])([^'\"\n]{0,200})\1\s*-f\s*((?:['\"][^'\"\n]{0,200}['\"]\s*,?\s*){1,6})", re.I)
MAX_NAMES = 20


def _put_together(text: str) -> str:
    """The text with its words joined as the shell joins them. Only to be looked at: it is no command any more."""
    inner = bool(_POSIX_SHELL.search(text))
    held = {m[1]: m[3] for m in list(_HOLDS_TEXT.finditer(text))[:MAX_NAMES]}
    if inner:
        held |= {m[1]: m[3] for m in list(_HOLDS_WORD.finditer(text))[:MAX_NAMES]}
    for name, value in held.items():
        text = re.sub(rf"\$(?:{name}\b|\{{{name}\}}|\(\${name}\))(?!\s*\+?=(?!=))", lambda _m, v=value: v, text, flags=re.I)

    def fill(m: re.Match) -> str:
        words = re.findall(r"['\"]([^'\"\n]*)['\"]", m[3])
        return "'" + re.sub(r"\{(\d)\}", lambda n: words[int(n[1])] if int(n[1]) < len(words) else n[0], m[2]) + "'"

    text = _FILLED_IN.sub(fill, text)
    text = re.sub(r"['\"]\s*\+\s*['\"]?|\s*\+\s*['\"]", "", text)          # 'a' + 'b'
    if inner:
        text = re.sub(r"\\(?=\w)|''|\"\"", "", text)                          # r\m, r''m
    text = re.sub(r"(?<=\w)(['\"])([\w-]{0,60})\1(?=[\w-]|\s|$)", r"\2", text)  # r"m" is rm to PowerShell too
    text = re.sub(r"(?<=\bprocess)\s*\[\s*['\"]env['\"]\s*\]", ".env", text, flags=re.I)
    return re.sub(r"\.\s*(['\"])(\w{1,60})\1(?=\s*\()|\[\s*(['\"])(\w{1,60})\3\s*\](?=\s*\()", lambda m: "." + (m[2] or m[4]), text)


# ── what the project folder itself says ──────────────────────────────────────
_KEY_FILES = (".env", ".env.local", ".npmrc", ".netrc")
_WILD = re.compile(r"[^\s'\"`;|<>(),=]{0,64}[*?\[][^\s'\"`;|<>(),]{0,64}")
_READS = r"(?:get-content|gc|cat|type|more|head|tail)"
_READS_ALL = _any(r"\b" + _READS + r"\s+(?:-\w+\s+)*['\"]?(?:\.[\\/])?[.*?]*\*[.*?]*(?=['\"\s;|)]|$)"
                  r"|\b(?:get-childitem|gci|ls|dir)\b(?![^|;\n]*(?:-filter|-include|\*\.\w))[^|;\n]*\|[^;\n]*\b(?:" + _READS + r"|select-string|sls)\b")
# ripgrep leaves hidden files and what git ignores alone, unless it is told not to.
_SEARCHES_FOR_KEYS = _any(r"\brg\b(?=[^;|\n]*(?:key|token|secret|passw))(?=[^;|\n]*\s(?:--hidden|--no-ignore|-\w*u|-\.)\b)|\b(?:grep|select-string|sls|findstr)\b(?=[^;|\n]*(?:key|token|secret|passw))(?=[^;|\n]*(?:\s-\w*r|\s--recursive|\s/s\b|\*))")


def _key_file_in(folder: Path) -> bool:
    try:
        return any(n == ".env" or (n.startswith(".env.") and not n.endswith((".example", ".sample", ".template", ".dist"))) for n in os.listdir(folder))
    except OSError:
        return False


def _shows_a_key_file(text: str, folder: Path) -> bool:
    """`cat .??v` and `Get-ChildItem -Filter *nv | Get-Content` name .env as well as its name does. A bare `*` does
    too, but only where there is such a file: otherwise it is ordinary."""
    for word in _WILD.findall(text)[:200]:
        name = re.split(r"[\\/]", word)[-1].lower()
        if re.sub(r"\[[^\]]*\]|[*?.\[\]!^]", "", name) and any(fnmatchcase(k, name) for k in _KEY_FILES):
            return True
    return bool(_READS_ALL.search(text) or _SEARCHES_FOR_KEYS.search(text)) and _key_file_in(folder)


_NPX = _any(r"\b(?:npx|npm\s+exec|bun\s+x)(?:\.cmd)?((?:\s+--?[\w-]+(?:=\S+)?){0,6})\s+(?:--\s+)?((?:@[\w.-]+/)?[a-z\d][\w.-]*)")
_GOES_TO = _any(r"(?:\b(?:cd|chdir|sl|set-location|pushd|push-location)\s+(?:-\w+\s+)?|--prefix[= ]\s*)['\"]?([\w.@\\/ -]+?)['\"]?\s*(?:$|[;&|\n]|\s-)")


def _npx_brings_it(text: str, folder: Path) -> bool:
    """npx runs what the project has, and otherwise fetches a package of that name and runs that. It asks first only
    where there is a terminal to ask in, and here there is none (measured 2026-12-28): a name a model made up or
    misspelled ran a stranger's code."""
    found = _NPX.findall(text)
    try:
        if not found or not folder.is_dir():
            return False
        places = [folder, *list(folder.parents)[:4], *(folder / p.strip().replace("\\", "/") for p in _GOES_TO.findall(text)[:5])]
        listed: set[str] = set()
        for place in places:
            try:
                package = json.loads((place / "package.json").read_text(encoding="utf-8"))
                listed.update(*(package.get(k) or {} for k in ("dependencies", "devDependencies")))
            except (OSError, ValueError, AttributeError, TypeError):
                pass
        for options, name in found:
            if re.search(r"\s--no(?:-install)?\b", options):
                continue
            if name in listed and not re.search(r"\s(?:-p|--package)\b", options):
                continue
            if not any((place / "node_modules" / ".bin" / name).exists() or (place / "node_modules" / name).exists() for place in places):
                return True
    except OSError:
        return True
    return False


# Programs that are handed a path to open.
_OPENERS = frozenset("""cd chdir sl set-location push-location pushd dir ls gci get-childitem get-item gi type cat gc get-content more less head tail copy cp cpi copy-item
    move mv mi move-item set-content add-content out-file new-item ni mkdir md tar expand-archive compress-archive robocopy xcopy find stat du tree git""".split())


def _opens_elsewhere(text: str, folder: Path, also: "tuple[Path, ...]" = ()) -> bool:
    """`ls /`, and on macOS and Linux any whole path after such a program: `_NAMED` knew /etc and not /data."""
    posix = str(folder).startswith("/")
    for cut in (r"[;|&\n(){}]", r"[;|&\n(){}'\"]"):
        for part in re.split(cut, text):
            words = part.split()
            if len(words) < 2 or words[0].strip("'\"").lower() not in _OPENERS:
                continue
            for word in (w.strip("'\",") for w in words[1:]):
                if word in ("/", "\\") or re.match(r"~\w+[\\/]", word):
                    return True
                if posix and re.match(r"/\w", word) and not re.match(r"/dev/(?:null|std\w+|fd)\b", word) and not any(_inside(word, f) for f in (folder, *also)):
                    return True
    return False


def reason_to_ask(command: str, folder: "Path | None", also: "tuple[Path, ...]" = (), downloaded: Callable[[], bool] = lambda: False,
                  session: "command_plain.Session | None" = None) -> str | None:
    """Why Auto mode puts `command` to the person, as the end of "Auto mode stops here because …".

    `also` is the other folders the person gave this session. `downloaded` says whether Auto let it download
    something: what came in unasked is not also run unasked. `session` is what is known of it, and says
    afterwards which files are to be kept first, so that Rewind can bring them back (command_plain.py)."""
    text = command or ""
    if folder is None or not text.strip():
        return "there is no project folder to run it in"
    if len(text) > MAX_CHARS or len(re.findall(r"\bgit\b", text, re.I)) > MAX_GIT:
        return "it is too long to check"
    folder = Path(folder)
    # One space means what a thousand do, but a thousand stopped the whole app for as long as this read them.
    text = re.sub(r"[^\S\n]+", " ", re.sub(r"\s*\n\s*", "\n", text))
    text = _BRACED.sub(r"$\1", text)
    # What is plainly harmless, by its words and by what is on the disk, is no question (command_plain.py).
    text = command_plain.without(text, folder, session, lambda inner: reason_to_ask(inner, folder, also, downloaded, session) is None)
    # What came in unasked is not also run unasked (`git clone`): the first time something is done with it, it is asked about.
    if session is not None and any(re.search(command_plain._folder_named(name), text, re.I) for name in command_plain.brought(session)):
        if why := _more_than_a_look(text, folder, also, "it may run something this session downloaded"):
            return why
    if not text.strip():
        return None
    for written in dict.fromkeys((text, _put_together(text))):
        if why := _judge(written, folder, also, downloaded, text):
            return why
    # `r`m x` is rm to PowerShell. In quotes a backtick is a new line or a tab, and ordinary.
    if re.search(r"\w`\w", _IN_QUOTES.sub(" ", text)):
        return "it hides what it runs"
    if _npx_brings_it(text, folder):
        return "it downloads something from the internet"
    return None


def _judge(text: str, folder: Path, also: "tuple[Path, ...]", downloaded: Callable[[], bool], command: str) -> str | None:
    """`text` is the command as it stands, or put together. `command` is always the one that would run: whether it only
    looks is read from that, since what was put together is no command any more."""
    plain = _URL.sub(" ", text)
    for why, patterns in _REASONS:
        if any(p.search(text) for p in patterns):
            return why
    # PowerShell runs what a message in double quotes has in $( ).
    said = _MESSAGE.sub(lambda m: m[0] if "$(" in m[0] else " ", text)
    for why, pattern in _WORDS:
        if pattern.search(said):
            return why
    if _shows_a_key_file(plain, folder):
        return "it may show a password or key"
    if _undoes_a_file(text, folder):
        return "it throws away work or changes the history in git"
    # Primnox's own service: its settings, memories and sessions. local_key.py refuses it; this says so sooner.
    if _own_port().search(text) and re.search(r"localhost|127\.|0\.0\.0\.0|::1|\[::\]", text, re.I):
        return "it talks to Primnox itself"
    # Without its plain words, `git commit -m "see https://…"` reads as an address to fetch.
    if _FETCHES_CODE.search(text) or _TAKES_ADDRESS.search(_MESSAGE.sub(" ", text)):
        return "it downloads something from the internet"
    if _INLINE.search(text):
        if _INLINE_REACHES.search(text) or any(not _LOCAL_URL.match(u) for u in _URL.findall(text)):
            return "it has code in it that reaches past this check"
        if _INLINE_LEAVES.search(text):
            return "it reaches outside the project folder"
    if _WEB.search(text):
        urls = _URL.findall(text)
        if not urls or any(not _LOCAL_URL.match(u) for u in urls):
            why = _more_than_a_look(command, folder, also, "it reaches the internet")
            if why:
                return why
    if _LATER.search(plain) and (_WRITES.search(_NOT_A_WRITE.sub(" ", plain)) or _WEB.search(text) or _UNPACKS.search(text)):
        return "it may change a file that runs by itself later"
    if (_RUNS_FILE.search(text) or _UNPACKS.search(text)) and downloaded():
        why = _more_than_a_look(command, folder, also, "it may run something this session downloaded")
        if why:
            return why
    bare = _PATTERN.sub(r"\1 ", plain)
    if _leaves(bare, folder, also) or _opens_elsewhere(bare, folder, also):
        # A name on the network is another computer, and Windows signs in to it with your account.
        if _UNC.search(bare):
            return "it reaches another computer on your network"
        if _OUTSIDE_SKILL.search(text) and not _primnoxs_own(_OUTSIDE_SKILL.sub(" ", text), folder):
            return "it runs something that came with a skill by somebody else"
        # The folder of skills somebody added holds other people's scripts, and nothing of the person's.
        if (skill := _ADDED_SKILL.search(text)) and paths.root().name.lower() == skill[1].lower() and not _primnoxs_own(_ADDED_SKILL.sub(" ", text), folder):
            return "it runs something that came with a skill you added"
        if _primnoxs_own(text, folder):
            return "it reads Primnox's own data: your chats, account and keys"
        if _PRIVATE.search(plain) or _HUNTS.search(plain):
            return "it may show a password or key"
        return _more_than_a_look(command, folder, also, "it may change something outside the project folder")
    return None
