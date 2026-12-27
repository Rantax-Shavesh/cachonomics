"""Strip terminal escape sequences and invisible control characters."""

from __future__ import annotations

import re
import unicodedata

# Terminal escape sequences: OSC (hyperlinks, titles), DCS and friends, CSI
# (colors, cursor movement) and two-character ESC sequences. These are
# stripped whole, including their payload, so none of it reaches the screen.
_ESCAPE_SEQUENCE = re.compile(
    r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?"  # OSC ... BEL or ST (or unterminated)
    r"|\x1b[P^_X][^\x1b]*(?:\x1b\\)?"  # DCS, PM, APC, SOS ... ST
    r"|\x1b\[[0-?]*[ -/]*[@-~]"  # CSI
    r"|\x1b[ -~]"  # other two-character escapes (ESC 7, ESC 8, ESC =, ESC c, ...)
)
# C0/C1 controls and DEL, keeping tab (line breaks are collapsed first).
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
# Unicode line and paragraph separators (and NEL), which some renderers treat
# as line breaks even though they are not CR/LF.
_LINE_SEPARATORS = re.compile(r"[\u0085\u2028\u2029]")


def sanitize(value: str) -> str:
    """Strip terminal escapes, controls and invisible formatting characters.

    Transcript-derived strings (session ids, tool names, causes, tips) are
    attacker-controlled: an OSC 8 hyperlink or a raw escape could rewrite the
    report or drive the terminal. Escape sequences are removed whole, line
    breaks (including U+2028/U+2029/NEL) collapse to a space, C0/C1 controls
    are dropped with tab kept, and Unicode format characters (bidi overrides,
    zero-width spaces and joiners) are removed so text cannot be spoofed.
    """
    text = _ESCAPE_SEQUENCE.sub("", value)
    text = _LINE_SEPARATORS.sub(" ", text)
    text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    text = _CONTROL.sub("", text)
    return "".join(char for char in text if unicodedata.category(char) != "Cf")
