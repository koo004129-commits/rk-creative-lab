#!/usr/bin/env python3
"""JPEG·PNG 사진에서 촬영 위치(GPS)·기기·날짜 정보를 지운다. 표준 라이브러리만 쓴다.

- JPEG: EXIF 블록을 지우고 사진 방향 정보만 다시 넣는다. XMP 안의 GPS 항목도 지운다.
- PNG: eXIf 블록을 지운다.
- 다시 압축하지 않으므로 화질은 그대로다. C2PA 등 출처 정보는 건드리지 않는다.

사용법: strip_photo_info.py 사진.jpg [-o 사진-정리.jpg]
"""
import argparse
import re
import struct
import sys
from pathlib import Path


def read_exif(b, t):
    le = b[t:t + 2] == b"II"
    e = "<" if le else ">"
    u16 = lambda o: struct.unpack_from(e + "H", b, o)[0]
    u32 = lambda o: struct.unpack_from(e + "I", b, o)[0]

    def ifd(o):
        m = {}
        try:
            for k in range(u16(o)):
                p = o + 2 + k * 12
                m[u16(p)] = p
        except struct.error:
            pass
        return m

    def s(p):
        c = u32(p + 4)
        q = p + 8 if c <= 4 else t + u32(p + 8)
        return b[q:q + c].split(b"\0")[0].decode("ascii", "replace").strip()

    def rat(p, i):
        q = t + u32(p + 8) + i * 8
        return u32(q) / (u32(q + 4) or 1)

    info = {}
    try:
        i0 = ifd(t + u32(t + 4))
        if 0x112 in i0:
            info["orient"] = u16(i0[0x112] + 8)
        cam = " ".join(s(i0[k]) for k in (0x10F, 0x110) if k in i0)
        if cam:
            info["기기"] = cam
        if 0x132 in i0:
            info["날짜"] = s(i0[0x132])
        if 0x8769 in i0:
            ex = ifd(t + u32(i0[0x8769] + 8))
            if 0x9003 in ex:
                info["날짜"] = s(ex[0x9003])
        if 0x8825 in i0:
            g = ifd(t + u32(i0[0x8825] + 8))
            if 2 in g and 4 in g:
                d = lambda p: rat(p, 0) + rat(p, 1) / 60 + rat(p, 2) / 3600
                lat = d(g[2]) * (-1 if 1 in g and s(g[1]) == "S" else 1)
                lon = d(g[4]) * (-1 if 3 in g and s(g[3]) == "W" else 1)
                info["위치"] = f"{lat:.5f}, {lon:.5f}"
            else:
                info["위치"] = "있음(좌표 없음)"
    except (struct.error, IndexError):
        info.setdefault("기타", "EXIF 일부를 읽지 못함")
    return info


def minimal_exif(o):
    body = b"Exif\0\0MM\0*\0\0\0\x08" + struct.pack(">HHHIHH I", 1, 0x112, 3, 1, o, 0, 0)
    return b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body


XMP_ID = b"http://ns.adobe.com/xap/1.0/\0"


def clean_jpeg(b):
    out, found, removed, i = [b[:2]], {}, [], 2
    while i < len(b) - 3 and b[i] == 0xFF:
        m = b[i + 1]
        if m == 0xFF:
            i += 1
            continue
        if m in (0xDA, 0xD9):
            break
        n = struct.unpack_from(">H", b, i + 2)[0]
        seg = b[i:i + 2 + n]
        if m == 0xE1 and seg[4:10] == b"Exif\0\0":
            found.update(read_exif(b, i + 10))
            removed.append("EXIF(위치·기기·날짜 등)")
            if found.get("orient", 1) != 1:
                out.append(minimal_exif(found["orient"]))
        elif m == 0xE1 and seg[4:4 + len(XMP_ID)] == XMP_ID:
            x = seg[4 + len(XMP_ID):].decode("utf-8", "replace")
            y = re.sub(r'\s+exif:GPS[A-Za-z]+="[^"]*"', "", x)
            y = re.sub(r"<exif:GPS([A-Za-z]+)>[\s\S]*?</exif:GPS\1>", "", y)
            if y != x:
                found.setdefault("위치", "있음(XMP)")
                removed.append("XMP 안의 위치 정보")
                body = XMP_ID + y.encode("utf-8")
                out.append(b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body)
            else:
                out.append(seg)
        else:
            out.append(seg)
        i += 2 + n
    out.append(b[i:])
    return b"".join(out), found, removed


def clean_png(b):
    out, found, removed, i = [b[:8]], {}, [], 8
    while i + 8 <= len(b):
        n = struct.unpack_from(">I", b, i)[0]
        typ, end = b[i + 4:i + 8], i + 12 + n
        if typ == b"eXIf":
            found.update(read_exif(b, i + 8))
            removed.append("EXIF(위치·기기·날짜 등)")
        else:
            out.append(b[i:end])
        i = end
        if typ == b"IEND":
            break
    return b"".join(out), found, removed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("photo")
    ap.add_argument("-o", "--output")
    a = ap.parse_args()
    src = Path(a.photo)
    b = src.read_bytes()
    if b[:2] == b"\xff\xd8":
        data, found, removed = clean_jpeg(b)
    elif b[:8] == b"\x89PNG\r\n\x1a\n":
        data, found, removed = clean_png(b)
    else:
        sys.exit("JPEG나 PNG 사진만 지원해요.")
    dst = Path(a.output) if a.output else src.with_name(src.stem + "-정리" + src.suffix)
    dst.write_bytes(data)
    for k in ("위치", "기기", "날짜", "기타"):
        print(f"{k}: {found.get(k, '없음')}")
    print("지운 것: " + (", ".join(removed) if removed else "없음(지울 정보가 없었어요)"))
    print(f"저장: {dst}")


if __name__ == "__main__":
    main()
