"""Whether a command only looks at things, or also saves something new.

Auto mode asked before every command that named a folder outside the project, and before every download.
On 2026-12-28 that was 37 questions in 40 minutes, nearly all of them to list a folder or read a file
("every single thing is being asked"). Looking anywhere and downloading go ahead now.

command_risk.py looks for what is dangerous; this is the other way round. It reads the PowerShell and says yes
only when it knows every part: each command is on a list of ones that look, each method and type too. Anything
else, a program it doesn't know or a line it can't follow, is a no, and the person is asked as before.
"""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit


class Unsure(Exception):
    """Not plainly a look. `why` replaces the usual reason when there is a better one."""

    def __init__(self, why: str | None = None):
        super().__init__(why or "")
        self.why = why


def _words(text: str) -> frozenset[str]:
    return frozenset(text.split())


# Commands that read and print. None writes a file, starts a program or talks to another computer.
_LOOKS = _words("""
    get-childitem gci ls dir get-item gi get-content gc cat type more get-itemproperty gp get-itempropertyvalue test-path
    resolve-path rvpa convert-path join-path split-path get-location gl pwd set-location sl cd chdir push-location pushd pop-location popd
    get-filehash get-acl select-string sls findstr findstr.exe tree tree.com where.exe
    select-object select where-object where ? sort-object sort measure-object measure group-object group compare-object compare diff
    get-unique get-member gm format-table ft format-list fl format-wide fw format-hex out-string out-null out-host out-default
    write-output write echo write-host write-warning write-verbose write-error write-progress write-information
    convertfrom-json convertto-json convertfrom-csv convertto-csv import-csv select-xml convertfrom-stringdata
    get-date get-random new-timespan get-culture get-host get-uptime start-sleep sleep
    get-process gps ps get-service gsv get-command gcm get-module get-package get-appxpackage get-hotfix get-computerinfo
    get-ciminstance gcim get-wmiobject gwmi get-psdrive get-volume get-disk get-partition get-physicaldisk
    get-netadapter get-netipaddress get-nettcpconnection get-winevent get-eventlog get-startapps get-scheduledtask
    get-mpthreat get-mpthreatdetection get-mpcomputerstatus get-mppreference whoami whoami.exe hostname hostname.exe systeminfo systeminfo.exe
""")
_EACH = _words("foreach-object %")
_WEB = _words("invoke-webrequest iwr invoke-restmethod irm start-bitstransfer curl curl.exe wget wget.exe")
_KEYWORDS = _words("if elseif else foreach for while until do switch default try catch finally return break continue throw exit in begin process end param")
_OPERATORS = _words("""match notmatch eq ne gt lt ge le like notlike contains notcontains in notin join split replace f and or not xor is isnot as
    band bor bxor bnot shl shr""")
# Methods that hand back a value. `.Delete(`, `.Kill(`, `.Create(`, `.Save(` and any other are a no.
_METHODS = _words("""tostring tolower toupper tolowerinvariant toupperinvariant substring trim trimstart trimend split startswith endswith contains containskey
    containsvalue indexof lastindexof padleft padright equals compareto getenumerator gettype getstring getbytes add addrange toarray tochararray dispose close
    adddays addhours addminutes addseconds subtract tolocaltime touniversaltime matches match ismatch insert""")
_TYPES = re.compile(r"(?:system\.)?(?:math|int|int32|int64|uint32|uint64|long|double|single|float|decimal|string|char|bool|boolean|byte|datetime|datetimeoffset|timespan|regex|"
                    r"text\.regularexpressions\.regex|pscustomobject|psobject|ordered|array|object|hashtable|xml|version|guid|void|"
                    r"collections\.generic\.\w+|collections\.\w+)", re.I)
_STATICS = re.compile(r"(?:system\.)?(?:math::\w+|(?:u?int(?:32|64)?|long|double|decimal|single|byte|timespan|version|guid|char)::\w+|string::(?:join|format|isnullorempty|isnullorwhitespace|concat|empty|compare)|"
                      r"(?:text\.regularexpressions\.)?regex::(?:matches|match|replace|split|escape|unescape|ismatch)|datetime(?:offset)?::\w+|"
                      r"io\.file::(?:readall\w+|readlines|exists|getlast\w+|getcreation\w+|getattributes)|io\.directory::(?:exists|get(?:files|directories|filesystementries|parent)|enumerate\w+)|"
                      r"io\.path::\w+|text\.encoding::\w+|convert::to(?!type)\w+|io\.compression\.zipfile::openread|"
                      r"environment::(?:machinename|username|osversion|processorcount|newline|is64bit\w+|getfolderpath)|stringcomparison::\w+)", re.I)

# What runs when it is opened, or is run by something that is.
_PROGRAM = re.compile(r"\.(?:exe|com|scr|pif|msi|msix|msixbundle|appx|appxbundle|bat|cmd|ps1|psm1|psd1|vbs|vbe|js|jse|mjs|cjs|wsf|wsh|hta|cpl|dll|sys|lnk|url|reg|jar|py|pyw|sh|rb|pl|whl|gem|"
                      r"inf|chm|scf|application|gadget|iso|img|vhdx?)$", re.I)
_MAX_ADDRESS = 300

_MARK = re.compile("\x01(\\d+)\x01")
_NAME = re.compile(r"[A-Za-z%?][\w.-]*(?=\s|$)|[%?](?=\s|$)")
_VAR = r"\$(?:(?:script|global|local|private):)?(\w+)"
# "x =", "$x[0] =" and "$x, $y =" where a statement begins, and nowhere else. Looked for anywhere, the "d=" in
# `iwr https://example.com/?d=$d` was one too: the address ended before it, and a file's words went out unasked (2026-12-29).
_GIVES = re.compile(r"(?:\A|(?<=[;|\n{}(\x02]))\s*(?:\$[\w:]+(?:\[[^\]]*\])?\s*,\s*)*(?:\$[\w:]+(?:\[[^\]]*\])?|\w+|\x01\d+\x01)\s*[-+*/%]?=(?!=)")
# PowerShell fills these in itself, so what a command gave them says nothing.
_AUTOMATIC = _words("_ psitem input args this matches foreach switch error stacktrace myinvocation event sender lastexitcode ofs")
# `-OutVariable d` puts what a command read into $d, and `@p` hands it flags kept in a variable.
_INTO_A_NAME = re.compile(r"(?:^|\s)(?:-(?:ov|outv\w*|pv|pi\w*|ev|errorv\w*|wv|warningv\w*|iv|informationv\w*)\b|@\w)", re.I)


class _Reader:
    """The command with each string swapped for a mark, and the code inside strings brought out beside it."""

    def __init__(self, text: str):
        # PowerShell takes curly quotes and long dashes for the plain ones; here they would be read as letters.
        if "\x01" in text or "\0" in text or re.search("[\u2018-\u201e]", text):
            raise Unsure
        self.strings: list[str] = []
        self.literal: list[bool] = []
        self.code = self._read(text, 0)

    def _string(self, value: str, literal: bool) -> str:
        self.strings.append(value)
        self.literal.append(literal)
        return f"\x01{len(self.strings) - 1}\x01"

    def _double(self, text: str, i: int, depth: int) -> tuple[str, int, list[str]]:
        """The text of a "…" that starts at i, where it ends, and the $( ) in it. \\0 is what can't be known."""
        out, inner, i = [], [], i + 1
        while i < len(text):
            c = text[i]
            if c == "`":
                out.append("\0")
                i += 2
            elif c == '"':
                if text[i + 1:i + 2] != '"':
                    return "".join(out), i + 1, inner
                out.append('"')
                i += 2
            elif text.startswith("$(", i):
                end = self._close(text, i + 2, depth + 1)
                inner.append(text[i + 2:end - 1])
                out.append("\0")
                i = end
            else:
                out.append(c)
                i += 1
        raise Unsure

    def _close(self, text: str, i: int, depth: int) -> int:
        """Just past the ")" that closes what opened before i."""
        if depth > 8:
            raise Unsure
        level = 1
        while i < len(text):
            c = text[i]
            if c == "'":
                i = self._single(text, i)[1]
                continue
            if c == '"':
                i = self._double(text, i, depth)[1]
                continue
            level += (c == "(") - (c == ")")
            i += 1
            if not level:
                return i
        raise Unsure

    @staticmethod
    def _single(text: str, i: int) -> tuple[str, int]:
        out, i = [], i + 1
        while i < len(text):
            if text[i] != "'":
                out.append(text[i])
                i += 1
            elif text[i + 1:i + 2] == "'":
                out.append("'")
                i += 2
            else:
                return "".join(out), i + 1
        raise Unsure

    def _read(self, text: str, depth: int) -> str:
        if depth > 8:
            raise Unsure
        out: list[str] = []
        inner: list[str] = []
        i = 0
        while i < len(text):
            c = text[i]
            if text.startswith(("@'", '@"', "<#", "--%"), i) or ord(c) > 126:
                raise Unsure
            if c == "'":
                value, i = self._single(text, i)
                out.append(self._string(value, True))
            elif c == '"':
                value, i, found = self._double(text, i, depth)
                out.append(self._string(value, False))
                inner += found
            elif c == "`":
                if text[i + 1:i + 2] != "\n":       # at the end of a line it only joins two
                    raise Unsure
                out.append(" ")
                i += 2
            elif c == "#" and (i == 0 or text[i - 1] in " \n;({|"):
                while i < len(text) and text[i] != "\n":
                    i += 1
            else:
                out.append(c)
                i += 1
        return "".join(out) + "".join("\n" + self._read(code, depth + 1) for code in inner)


def _host_is_public(host: str) -> bool:
    """A name on the internet. A bare name, an address in numbers or .local is a router or another PC."""
    return bool(re.fullmatch(r"(?:[a-z0-9_-]+\.)+[a-z][a-z0-9-]+", host, re.I)) and not re.search(r"\.(?:local|lan|internal|intranet|home|corp|localdomain|localhost|arpa)$", host, re.I)


class _Command:
    def __init__(self, text: str, folder: Path, also: "tuple[Path, ...]"):
        self.reader = _Reader(text)
        self.folder, self.also = folder, tuple(also)
        self.values: dict[str, str] = {}
        self.from_env: set[str] = set()              # names in `values` that hold something of this PC's
        self.functions: set[str] = set()
        self.moves = False

    # ── what a word stands for ───────────────────────────────────────────────
    def value(self, word: str) -> str | None:
        """The text `word` comes to, or None when only running it would tell."""
        mark = _MARK.fullmatch(word)
        if mark:
            n = int(mark[1])
            return self.reader.strings[n] if self.reader.literal[n] else self._filled(self.reader.strings[n])
        return None if "\x01" in word or re.search(r"[(){}@,]", word) else self._filled(word)

    def _of_this_pc(self, word: str) -> bool:
        """Whether an environment variable is in what `word` comes to: a folder, a name, and often a key."""
        mark = _MARK.fullmatch(word)
        text = self.reader.strings[int(mark[1])] if mark else word
        return not (mark and self.reader.literal[int(mark[1])]) and (
            bool(re.search(r"\$env:", text, re.I)) or any(m.lower() in self.from_env for m in re.findall(_VAR, text, re.I)))

    def _filled(self, text: str) -> str | None:
        def put(m: re.Match) -> str:
            if m[1]:
                return os.environ.get(m[1], "\0")
            return self.values.get(m[2].lower(), "\0")
        text = re.sub(r"\$env:(\w+)|" + _VAR + r"(?![\w:]|\.\w+\(|\[)", put, text, flags=re.I)
        return None if "\0" in text or "$" in text else text

    # ── where something is saved ─────────────────────────────────────────────
    def _place(self, word: str | None) -> Path:
        text = self.value(word) if word else None
        if not text or "*" in text or "?" in text or text.startswith(("\\\\", "//", "~", "-")):
            raise Unsure
        text = text.rstrip(" .") or text
        if ":" in text[2:] or re.match(r"[a-z]:(?![\\/])", text, re.I) or (text[:1] in "\\/" and os.name == "nt"):
            raise Unsure
        if not os.path.isabs(text) and self.moves:   # it is wherever `cd` went
            raise Unsure
        return Path(os.path.realpath(os.path.join(self.folder, text)))

    def _within(self, path: Path, roots) -> bool:
        here = os.path.normcase(str(path))
        return any(here == r or here.startswith(r.rstrip("\\/") + os.sep) for r in (os.path.normcase(os.path.realpath(x)) for x in roots))

    def _outside_ok(self, path: Path) -> None:
        if re.search(r"[\\/]start menu[\\/]|[\\/]startup(?:[\\/]|$)", str(path), re.I):
            raise Unsure("it may change a file that runs by itself later")
        system = [os.environ[n] for n in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData") if os.environ.get(n)]
        if self._within(path, system):
            raise Unsure("it changes this computer, not the project")

    def saves(self, word: str | None) -> Path:
        path = self._place(word)
        if not self._within(path, (self.folder, *self.also)):
            self._outside_ok(path)
            if os.path.lexists(path) and not self._within(path, (tempfile.gettempdir(),)):
                raise Unsure("it replaces something outside the project folder")
        return path

    def unpacks(self, word: str | None) -> None:
        """Only into a folder that is new or empty: an archive can hold a .git/hooks of its own."""
        path = self._place(word)
        if path == Path(os.path.realpath(self.folder)):
            raise Unsure("it unpacks over files that are already there")
        if not self._within(path, (self.folder, *self.also)):
            self._outside_ok(path)
        try:
            if os.path.lexists(path) and (not path.is_dir() or any(path.iterdir())):
                raise Unsure("it unpacks over files that are already there")
        except OSError:
            raise Unsure from None

    # ── one command ──────────────────────────────────────────────────────────
    _PS_FLAGS = {"-uri": "url", "-source": "url", "-outfile": "out", "-destination": "out", "-method": "method", "-usebasicparsing": "", "-passthru": "", "-verbose": "",
                 "-resume": "", "-erroraction": "1", "-ea": "1", "-timeoutsec": "1", "-maximumredirection": "1", "-maximumretrycount": "1", "-retryintervalsec": "1"}
    _CURL_FLAGS = {"-o": "out", "--output": "out", "-O": "name", "--remote-name": "name", "--location": "", "--silent": "", "--show-error": "", "--fail": "", "--head": "",
                   "--create-dirs": "", "--progress-bar": "", "--compressed": "", "--no-progress-meter": "", "--retry": "1", "--connect-timeout": "1", "--max-time": "1", "-m": "1"}
    _WGET_FLAGS = {"-O": "out", "--output-document": "out", "-q": "", "-c": "", "-nv": "", "--quiet": "", "--continue": "", "--no-verbose": "", "--show-progress": ""}

    def downloads(self, name: str, words: list[str]) -> None:
        """A plain "get this address". Every flag has to be one that sends nothing: -Body, -d, -F, -T, -H and the rest are a no."""
        name = name.removesuffix(".exe")
        tables = {"curl": (self._CURL_FLAGS, self._PS_FLAGS), "wget": (self._WGET_FLAGS, self._PS_FLAGS)}.get(name, (self._PS_FLAGS,))
        addresses, target, named = [], None, name == "wget"
        i = 0
        while i < len(words):
            word = words[i]
            i += 1
            if not word.startswith("-"):
                if name == "start-bitstransfer" and addresses:
                    target = word
                else:
                    addresses.append(word)
                continue
            if name == "curl" and re.fullmatch(r"-[LsSfIO#]+o?", word) and len(word) > 1:
                named = named or "O" in word
                kind = "out" if word.endswith("o") else ""
            else:
                kind = next((t[k] for t in tables for k in (word, word.lower()) if k in t), None)
            if kind is None:
                raise Unsure
            if kind == "name":
                named = True
            if kind in ("url", "out", "method", "1"):
                if i >= len(words):
                    raise Unsure
                given = words[i]
                i += 1
                if kind == "url":
                    addresses.append(given)
                elif kind == "out":
                    target = given
                elif (self.value(given) or "").lower() not in ("get", "head") if kind == "method" else not re.fullmatch(r"\w+", given):
                    raise Unsure
        if not addresses:
            raise Unsure
        for word in addresses:
            address = self.value(word)
            # What is read from a file must not leave in an address, so it has to be there to read.
            if not address or self._of_this_pc(word) or len(address) > _MAX_ADDRESS or not re.match(r"https?://", address, re.I):
                raise Unsure
            parts = urlsplit(address)
            if "@" in parts.netloc or not _host_is_public(parts.hostname or ""):
                raise Unsure
            file = unquote(parts.path).rstrip("/ .").rsplit("/", 1)[-1]
            if (target or named) and _PROGRAM.search(file):
                raise Unsure("it downloads a program")
            if named and not target:
                if not file or self.moves:
                    raise Unsure
        if target and _PROGRAM.search(self.saves(target).name):
            raise Unsure("it downloads a program")

    def statement(self, seg: str, before_group: bool) -> str:
        """Check one command or expression; says what it was: "look", "each", "keyword", "value" or "done"."""
        seg = seg.strip().lstrip("@!,").strip()
        while True:
            m = _NAME.match(seg)
            if not m or m[0].lower() not in _KEYWORDS:
                break
            seg = seg[m.end():].strip()
            if not seg:
                return "keyword"
        if not m:
            self.expression(seg)
            return "value"
        name, rest = m[0].lower(), seg[m.end():].strip()
        if name == "function" or name == "filter":
            return "keyword" if re.fullmatch(r"[\w-]+", rest) else self._no()
        if name in _EACH:
            # `% Delete` calls Delete on each: only a block, which is read like the rest.
            return "each" if re.fullmatch(r"(?:-(?:begin|process|end))?", rest, re.I) and before_group else self._no()
        if name in _LOOKS:
            self.arguments(rest)
            self.moves = self.moves or name in ("set-location", "sl", "cd", "chdir", "push-location", "pushd", "pop-location", "popd")
            return "look"
        if name in self.functions:
            return "look"
        if before_group:                             # the rest is only read as far as the bracket
            return self._no()
        words = rest.split()
        if name in ("mkdir", "md") or (name in ("new-item", "ni") and re.search(r"(?:^|\s)-(?:itemtype|type)\s+directory\b", rest, re.I)):
            left = [w for w in words if w.lower() not in ("-itemtype", "-type", "directory", "-force", "-path", "-erroraction", "silentlycontinue", "stop")]
            if len(left) != 1 or left[0].startswith("-"):
                raise Unsure
            path = self._place(left[0])
            if not self._within(path, (self.folder, *self.also)):
                self._outside_ok(path)
            return "done"
        if name in _WEB:
            self.downloads(name, words)
            return "done"
        if name == "expand-archive":
            given = {}
            while words:
                flag = words.pop(0).lower()
                if flag == "-force":
                    continue
                if not flag.startswith("-") and "-path" not in given:
                    given["-path"] = flag
                    continue
                if flag not in ("-path", "-literalpath", "-destinationpath", "-erroraction") or not words:
                    raise Unsure
                given[flag] = words.pop(0)
            self.unpacks(given.get("-destinationpath"))
            return "done"
        if name in ("tar", "tar.exe") and words:
            if re.fullmatch(r"-?t[vzjJf]*f", words[0]) and len(words) == 2:
                return "look"
            if re.fullmatch(r"-?x[vzjJf]*f", words[0]) and len(words) == 4 and words[2] == "-C":
                self.unpacks(words[3])
                return "done"
        if name == "add-type" and len(words) == 2 and words[0].lower() == "-assemblyname" and re.fullmatch(r"system\.[\w.]+", self.value(words[1]) or "", re.I):
            return "done"
        return self._no()

    @staticmethod
    def _no():
        raise Unsure

    @staticmethod
    def arguments(rest: str) -> None:
        # Another computer's processes or files, asked for over the network.
        if re.search(r"(?:^|\s)-(?:com\w*|cn|cim\w*|asjob)\b", rest, re.I) or _INTO_A_NAME.search(rest):
            raise Unsure

    def expression(self, seg: str) -> None:
        """Variables, numbers, strings and what joins them. A word left over is a command this doesn't know."""
        for op in re.findall(r"(?<![\w$])-([A-Za-z]\w*)", seg):
            if op.lower() not in _OPERATORS and op.lower()[1:] not in _OPERATORS:
                raise Unsure
        left = _MARK.sub(" ", seg)
        left = re.sub(r"\$(?:env:)?\w+|\$[?^$]|(?<![\w$])-[A-Za-z]\w*|(?:\.|::)\w+|(?<![\w.])\d[\w.]*|\bin\b", " ", left, flags=re.I)
        if re.search(r"[^\s\[\],+*/%!?:@.-]", left):
            raise Unsure

    # ── all of it ────────────────────────────────────────────────────────────
    def check(self) -> None:
        code = self.reader.code
        code = re.sub(r"[\d*]?>\s*\$null\b|\d>&\d", " ", code, flags=re.I)
        code = code.replace("&&", ";").replace("||", ";").replace("..", ",")
        if re.search(r"[&<>]|\$\{", code):           # runs what a string names, writes a file, or a name this can't read
            raise Unsure
        # $alias:x and $function:x change what a command means, $c:x is a file; $env:x = … changes what a name finds.
        if re.search(r"\$(?!(?:env|script|global|local|private):)\w+:(?!:)|\$env:\w+\s*[-+*/%]?=(?!=)", code, re.I):
            raise Unsure
        # `.IsReadOnly = `, `."Delete"()`, `. .\x.ps1`: a property set, a member named by a string, a script run in place.
        if re.search(r"(?:\.|::)\s*\w+\s*(?:\[[^\]]*\]\s*)?[-+*/%]?=(?!=)|(?:\.|::)\s*[\x01$(\\/]|(?:^|[;|\n{(])\s*\.\s", code):
            raise Unsure
        for kind, member in re.findall(r"(\[[\w.]+\]|.)\s*::\s*(\w*)", code):
            if not _STATICS.fullmatch(kind.strip("[]") + "::" + member):
                raise Unsure
        for m in re.finditer(r"(?<!:)\.\s*(\w+) *[({]", code):
            name = m[1].lower()
            if name in ("foreach", "where") and code[m.end() - 1:].replace(" ", "").startswith("({"):
                continue                             # .ForEach('Delete') is % Delete again
            if name == "replace" and re.search(r"(?:\.(?:fullname|name|basename|extension|line|value|directoryname|path)|\.tostring\(\)|\x01)\s*$", code[:m.start()], re.I):
                continue                             # of a string: a file has a Replace of its own, which overwrites one
            if name not in _METHODS:
                raise Unsure
        code = re.sub(r"\[[\w.]+\]\s*::\s*\w+", " 0 ", code)
        for kind in re.findall(r"\[([A-Za-z][\w.]*)(?:\[\])?\]", code):
            if not _TYPES.fullmatch(kind):
                raise Unsure
        code = re.sub(r"\[[A-Za-z][\w.]*(?:\[\])?\]", " ", code)

        self.functions = {n.lower() for n in re.findall(r"\b(?:function|filter)\s+([\w-]+)", code, re.I)}
        self._learn(code)
        # What follows "x =" is a command of its own, in a block of names and values too.
        while (rest := _GIVES.sub("\x02", code)) != code:         # again for `$a = $b = 1`
            code = rest

        stack: list[str] = []
        was = ""                                     # the command a closed bracket gave back to
        for seg, end in re.findall(r"([^;|\n{}()\x02]*)([;|\n{}()\x02]|$)", code):
            text, group = seg.strip(), end in ("(", "{") and bool(end)
            if was in ("look", "each") and text:
                if was == "each" and not re.fullmatch(r"-(?:begin|process|end)", text, re.I):
                    raise Unsure
                self.arguments(text)
            elif text and was == "value":
                self.expression(text)
            elif text:
                was = self.statement(text, group)
            if end in ("(", "{") and end:
                if was == "done":
                    raise Unsure
                stack.append(was or "value" if end == "(" else was or "keyword")
                was = ""
            elif end in (")", "}") and end:
                if not stack:
                    raise Unsure
                was = stack.pop()
                if was == "keyword" and end in (")", "}"):
                    was = ""
            else:
                was = ""
        if stack:
            raise Unsure

    def _learn(self, code: str) -> None:
        """`$dir = 'D:\\x'` and `$out = Join-Path $dir 'a.zip'`, when it is the only thing $dir is ever given."""
        if self.functions or re.search(r"\bparam\b", code, re.I):
            return                                   # the same name can be another thing in there
        given = [n.lower() for n in re.findall(_VAR + r"\s*(?:\[[^\]]*\]\s*)?[-+*/%]?=(?!=)", code)]
        given += [n.lower() for n in re.findall(_VAR + r"\s+in\b", code, re.I)]
        for several in re.findall(r"((?:\$[\w:]+(?:\[[^\]]*\])?\s*,\s*)+)\$[\w:]+(?:\[[^\]]*\])?\s*[-+*/%]?=(?!=)", code):
            given += [n.lower() for n in re.findall(_VAR, several, re.I)]
        for m in re.finditer(_VAR + r"\s*=\s*(?:(\x01\d+\x01)|join-path\s+(\S+)\s+(\S+))\s*(?=[;\n]|$)", code, re.I):
            name = m[1].lower()
            if given.count(name) != 1 or name in _AUTOMATIC:
                continue
            if m[2]:
                got = self.value(m[2])
            else:
                a, b = self.value(m[3]), self.value(m[4])
                got = os.path.join(a, b.lstrip("\\/")) if a and b else None
            if got:
                self.values[name] = got
                if any(self._of_this_pc(w) for w in m.groups()[1:] if w):
                    self.from_env.add(name)


def check(command: str, folder: Path, also: "tuple[Path, ...]" = ()) -> None:
    """Returns when `command` only looks, makes folders and saves new files; raises Unsure when it may do more."""
    try:
        _Command(command, folder, also).check()
    except (OSError, ValueError, RecursionError):
        raise Unsure from None
