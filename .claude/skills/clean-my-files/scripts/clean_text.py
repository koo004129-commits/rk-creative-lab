#!/usr/bin/env python3
"""글 속 보이지 않는 문자를 찾아 지운다. 표준 라이브러리만 쓴다.

사용법: clean_text.py 입력.txt [-o 출력.txt]   (입력이 '-'이면 표준 입력)
"""
import argparse
import re
import sys
from collections import Counter

EMOJI = re.compile("[\u2600-\u27BF\U0001F000-\U0001FAFF]")


def kind(cp, prev):
    """(종류 이름, 바꿀 문자) 또는 None."""
    if cp == 0x200D:  # 이모지 사이의 ZWJ는 남긴다
        return None if prev and EMOJI.match(prev) else ("결합 문자(ZWJ)", "")
    if cp in (0x200B, 0x2060, 0xFEFF, 0x180E) or 0x2061 <= cp <= 0x2064:
        return ("보이지 않는 공백", "")
    if cp == 0x200C:
        return ("결합 문자(ZWNJ)", "")
    if cp == 0xAD:
        return ("숨은 하이픈", "")
    if cp in (0x200E, 0x200F, 0x61C) or 0x202A <= cp <= 0x202E or 0x2066 <= cp <= 0x2069:
        return ("방향 제어 문자", "")
    if 0xE0000 <= cp <= 0xE007F:
        return ("태그 문자", "")
    if cp == 0xA0 or 0x2000 <= cp <= 0x200A or cp in (0x202F, 0x205F, 0x3000):
        return ("특수 공백", " ")
    if cp in (0x2028, 0x2029):
        return ("줄 구분 문자", "\n")
    if (cp < 0x20 and cp not in (9, 10, 13)) or cp == 0x7F:
        return ("제어 문자", "")
    return None


def clean(text):
    out, counts, prev = [], Counter(), ""
    for ch in text:
        k = kind(ord(ch), prev)
        if k:
            counts[k[0]] += 1
            out.append(k[1])
        else:
            out.append(ch)
        prev = ch
    return "".join(out), counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("-o", "--output")
    a = ap.parse_args()
    text = sys.stdin.read() if a.input == "-" else open(a.input, encoding="utf-8").read()
    cleaned, counts = clean(text)
    total = sum(counts.values())
    print(f"숨은 문자 {total}개" + ("" if total else " — 깨끗한 글이에요"), file=sys.stderr)
    for name, n in counts.most_common():
        print(f"  {name}: {n}", file=sys.stderr)
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(cleaned)
    else:
        sys.stdout.write(cleaned)


if __name__ == "__main__":
    main()
