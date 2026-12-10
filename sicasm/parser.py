"""Source-line parser.

Accepts the free-form layout used in the lectures and in Beck:

    LABEL   MNEMONIC   OPERAND   comment
            MNEMONIC   OPERAND   comment
    . full-line comment

A line that starts with whitespace has no label. A line that starts in
column 0 has a label unless its first token is an instruction/directive and
its second token is not (e.g. ``END FIRST`` or ``RSUB`` written at column 0).
Quoted constants such as ``C'TEST STRING'`` may contain spaces, and spaces
around the index comma (``BUFFER , X``) are tolerated.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .optab import DIRECTIVES, is_keyword, lookup

# Typographic quotes appear when code is copied from slides or Word.
_QUOTE_FIXES = str.maketrans({"’": "'", "‘": "'", "‛": "'", "´": "'", "`": "'"})

# Mnemonics whose operand field is always empty, so anything after the
# mnemonic is a comment.
_NO_OPERAND_DIRECTIVES = frozenset({"LTORG", "NOBASE"})


@dataclass
class SourceLine:
    line_no: int
    raw: str
    label: str = ""
    mnemonic: str = ""      # upper-case, keeps a leading '+' for format 4
    operand: str = ""
    comment: str = ""
    is_comment: bool = False  # full-line comment
    is_blank: bool = False
    errors: list[str] = field(default_factory=list)

    @property
    def has_statement(self) -> bool:
        return not (self.is_comment or self.is_blank)

    def text(self) -> str:
        """Normalised 'LABEL MNEMONIC OPERAND' text (used by listings)."""
        return " ".join(p for p in (self.label, self.mnemonic, self.operand) if p)


def _tokenize(text: str) -> list[str]:
    """Split on whitespace, keeping quoted segments ('...') inside one token."""
    tokens: list[str] = []
    cur: list[str] = []
    in_quote = False
    for ch in text:
        if ch == "'":
            in_quote = not in_quote
            cur.append(ch)
        elif ch.isspace() and not in_quote:
            if cur:
                tokens.append("".join(cur))
                cur = []
        else:
            cur.append(ch)
    if cur:
        tokens.append("".join(cur))
    return tokens


def _upper_outside_quotes(text: str) -> str:
    out: list[str] = []
    in_quote = False
    for ch in text:
        if ch == "'":
            in_quote = not in_quote
            out.append(ch)
        else:
            out.append(ch if in_quote else ch.upper())
    return "".join(out)


def _operand_needed(mnemonic: str) -> str:
    """Return 'yes', 'no' or 'optional' for the operand field of a mnemonic."""
    m = mnemonic.upper()
    if m in _NO_OPERAND_DIRECTIVES:
        return "no"
    if m in ("END", "ORG"):
        return "optional"
    if m in DIRECTIVES:
        return "yes"
    info = lookup(m)
    if info is not None and info.operands == "":
        return "no"
    return "yes"


def parse_line(line_no: int, raw: str) -> SourceLine:
    raw = raw.rstrip("\r\n")
    text = raw.translate(_QUOTE_FIXES)
    sl = SourceLine(line_no=line_no, raw=raw)

    stripped = text.strip()
    if not stripped:
        sl.is_blank = True
        return sl
    if stripped.startswith("."):
        sl.is_comment = True
        sl.comment = stripped[1:].strip()
        return sl

    tokens = _tokenize(text)
    # A token that begins with '.' starts an inline comment.
    for idx, tok in enumerate(tokens):
        if tok.startswith("."):
            sl.comment = " ".join(tokens[idx:])[1:].strip()
            tokens = tokens[:idx]
            break

    has_label = not text[0].isspace()
    if has_label and is_keyword(tokens[0]) and (len(tokens) < 2 or not is_keyword(tokens[1])):
        has_label = False

    pos = 0
    if has_label:
        sl.label = tokens[0].upper()
        pos = 1
    if pos >= len(tokens):
        sl.errors.append("Missing operation field (only a label was found)")
        return sl

    sl.mnemonic = tokens[pos].upper()
    pos += 1

    need = _operand_needed(sl.mnemonic)
    rest = tokens[pos:]
    operand_tokens: list[str] = []
    if need != "no" and rest:
        operand_tokens.append(rest.pop(0))
        # Re-join an index/register list split by spaces: "BUF , X", "BUF, X", "A ,S".
        while rest and (operand_tokens[-1].endswith(",") or rest[0].startswith(",")):
            operand_tokens.append(rest.pop(0))
    sl.operand = _upper_outside_quotes("".join(operand_tokens))
    if rest:
        extra = " ".join(rest)
        sl.comment = f"{extra} {sl.comment}".strip() if sl.comment else extra
    if need == "yes" and not sl.operand:
        sl.errors.append(f"{sl.mnemonic} requires an operand")
    return sl


def parse_source(source: str) -> list[SourceLine]:
    return [parse_line(i + 1, line) for i, line in enumerate(source.splitlines())]
