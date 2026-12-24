from __future__ import annotations

import codecs
import re

from charset_normalizer import from_bytes

# Map Windows-1252 printable characters in 0x80-0x9F back to their byte values.
_CP1252_EXTRA: dict[int, int] = {
    0x20AC: 0x80,
    0x201A: 0x82,
    0x0192: 0x83,
    0x201E: 0x84,
    0x2026: 0x85,
    0x2020: 0x86,
    0x2021: 0x87,
    0x02C6: 0x88,
    0x2030: 0x89,
    0x0160: 0x8A,
    0x2039: 0x8B,
    0x0152: 0x8C,
    0x017D: 0x8E,
    0x2018: 0x91,
    0x2019: 0x92,
    0x201C: 0x93,
    0x201D: 0x94,
    0x2022: 0x95,
    0x2013: 0x96,
    0x2014: 0x97,
    0x02DC: 0x98,
    0x2122: 0x99,
    0x0161: 0x9A,
    0x203A: 0x9B,
    0x0153: 0x9C,
    0x017E: 0x9E,
    0x0178: 0x9F,
}

_HEADER_CHARSET_RE = re.compile(r"charset\s*=\s*['\"]?([a-zA-Z0-9_.:-]+)", re.IGNORECASE)
_META_CHARSET_RE = re.compile(
    rb"<meta[^>]+charset\s*=\s*['\"]?\s*([a-zA-Z0-9_.:-]+)",
    re.IGNORECASE,
)
_XML_ENCODING_RE = re.compile(
    rb"<\?xml[^>]+encoding\s*=\s*['\"]([a-zA-Z0-9_.:-]+)['\"]",
    re.IGNORECASE,
)
_LATIN1_ALIASES = {"iso-8859-1", "iso8859-1", "latin1", "latin-1", "l1"}


def _char_to_single_byte(ch: str) -> int | None:
    code = ord(ch)
    if 0x80 <= code <= 0xFF:
        return code
    return _CP1252_EXTRA.get(code)


def repair_mojibake_text(text: str | None) -> str | None:
    """Repair UTF-8 byte sequences mistakenly decoded as Latin-1 or Windows-1252.

    Leaves valid UTF-8 characters (including Devanagari/Hindi, rupee symbol ₹,
    curly quotes, dashes, and accented European text) untouched.
    """
    if not text:
        return text

    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        if _char_to_single_byte(text[i]) is not None:
            fixed: tuple[str, int] | None = None
            for seq_len in (4, 3, 2):
                if i + seq_len > n:
                    continue
                byte_vals = [_char_to_single_byte(text[i + offset]) for offset in range(seq_len)]
                if all(val is not None for val in byte_vals):
                    raw = bytes(val for val in byte_vals if val is not None)
                    try:
                        decoded = raw.decode("utf-8", errors="strict")
                        if len(decoded) == 1 and ord(decoded) >= 0x80:
                            fixed = (decoded, seq_len)
                            break
                    except UnicodeDecodeError:
                        continue
            if fixed is not None:
                out.append(fixed[0])
                i += fixed[1]
                continue

        out.append(text[i])
        i += 1

    return "".join(out)


def _extract_declared_charset(raw_bytes: bytes, content_type: str | None) -> str | None:
    if content_type:
        match = _HEADER_CHARSET_RE.search(content_type)
        if match:
            return match.group(1).strip().lower()

    head = raw_bytes[:4096]
    for pattern in (_META_CHARSET_RE, _XML_ENCODING_RE):
        match = pattern.search(head)
        if match:
            try:
                return match.group(1).decode("ascii", errors="ignore").strip().lower()
            except Exception:
                continue
    return None


def decode_http_body(raw_bytes: bytes, content_type: str | None = None) -> str:
    """Decode raw HTTP bytes cleanly without falling back to requests' ISO-8859-1 default."""
    if not raw_bytes:
        return ""

    if raw_bytes.startswith(codecs.BOM_UTF8):
        return raw_bytes.decode("utf-8-sig", errors="replace")
    if raw_bytes.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw_bytes.decode("utf-16", errors="replace")

    declared = _extract_declared_charset(raw_bytes, content_type)
    if declared and declared not in _LATIN1_ALIASES:
        try:
            decoded = raw_bytes.decode(declared, errors="strict")
            return repair_mojibake_text(decoded) or decoded
        except (UnicodeDecodeError, LookupError):
            pass

    # Prefer strict UTF-8 whenever bytes are valid UTF-8 (covers unlabeled feeds/pages
    # and servers emitting UTF-8 bytes with a missing or ISO-8859-1 header).
    try:
        decoded = raw_bytes.decode("utf-8", errors="strict")
        return repair_mojibake_text(decoded) or decoded
    except UnicodeDecodeError:
        pass

    best_match = from_bytes(raw_bytes).best()
    if best_match is not None:
        text = str(best_match)
        return repair_mojibake_text(text) or text

    for fallback in (declared, "cp1252", "iso-8859-1", "utf-8"):
        if not fallback:
            continue
        try:
            decoded = raw_bytes.decode(fallback, errors="strict")
            return repair_mojibake_text(decoded) or decoded
        except (UnicodeDecodeError, LookupError):
            continue

    return raw_bytes.decode("utf-8", errors="replace")
