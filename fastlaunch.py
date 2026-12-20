#!/usr/bin/env python3
"""Rayman Legends (Steam, Proton/Linux) fast launch: no Ubisoft Connect, no intro logo.

    python3 -I fastlaunch.py status
    python3 -I fastlaunch.py install [--name ACCOUNT] [--no-stub] [--no-intro]
    python3 -I fastlaunch.py uninstall [--no-stub] [--no-intro]

Options for any command: --game DIR (default: the Steam library folder) and, for install,
--name (the Ubisoft account name; found by itself when there is exactly one save folder).
No sudo needed. See README.md for what each part does and the other ways to undo it.
"""
import argparse
import hashlib
import os
import re
import struct
import sys

HOME = os.path.expanduser("~")
GAME = os.path.join(HOME, ".local/share/Steam/steamapps/common/Rayman Legends")
SAVES = os.path.join(HOME, ".local/share/Steam/steamapps/compatdata/242550/pfx/drive_c/users/steamuser/Documents/Rayman Legends")
HERE = os.path.dirname(os.path.abspath(__file__))
INTRO_MOD = os.path.join(HERE, "assets", "ubilogo_lums_framework_720p.bik")

# ---- the stub DLL -------------------------------------------------------------------------
# The game imports 14 functions (all cdecl) from uplay_r1_loader.dll. What the game does with
# each result, read from its code:
#   UPLAY_Startup(418, 1, lang) -> 0 is the success path (then it asks for name and password)
#   UPLAY_USER_GetUsername(buf), UPLAY_USER_GetPassword(buf): copy a string into buf
#   UPLAY_USER_IsConnected -> 1 (the real one says yes while Ubisoft Connect is online)
#   everything else -> 0 (no events, no friends, no achievements)
RET0 = bytes.fromhex("31c0c3")          # xor eax,eax; ret
RET1 = bytes.fromhex("b801000000c3")    # mov eax,1; ret
FUNCS = {
    "UPLAY_ACH_EarnAchievement": RET0, "UPLAY_ACH_GetAchievements": RET0,
    "UPLAY_FRIENDS_GetFriendList": RET0, "UPLAY_FRIENDS_Init": RET0,
    "UPLAY_FRIENDS_RequestFriendship": RET0, "UPLAY_GetNextEvent": RET0,
    "UPLAY_GetOverlappedOperationResult": RET0,
    "UPLAY_HasOverlappedOperationCompleted": RET0, "UPLAY_Release": RET0,
    "UPLAY_Startup": RET0, "UPLAY_Update": RET0, "UPLAY_USER_GetPassword": "pass",
    "UPLAY_USER_GetUsername": "name", "UPLAY_USER_IsConnected": RET1,
}


def copy_string(string_at):
    """cdecl f(char *buf): copy the string `string_at` bytes after this code's start
    (position independent: call/pop finds where we are)."""
    head = bytes.fromhex("5657e8000000005e")          # push esi,edi; call +0; pop esi
    code = head + b"\x81\xc6" + struct.pack("<I", string_at - (len(head) - 1))
    return code + bytes.fromhex("8b7c240cacaa84c075fab8010000005f5ec3")


def build_stub(name):
    name = name.encode("ascii", "replace")[:30] + b"\0"
    password = b"rayman\0"
    text_rva, align, falign = 0x1000, 0x1000, 0x200
    order = sorted(FUNCS)  # the loader binary-searches the names
    sizes = {n: (len(FUNCS[n]) if isinstance(FUNCS[n], bytes) else 0x28) for n in order}
    offsets, pos = {}, 0
    for n in order:
        offsets[n] = pos
        pos += (sizes[n] + 15) // 16 * 16
    name_at, pass_at = pos, pos + len(name)
    pos = (pos + len(name) + len(password) + 15) // 16 * 16
    code = bytearray(pos)
    for n in order:
        f = FUNCS[n]
        if f == "name":
            f = copy_string(name_at - offsets[n])
        elif f == "pass":
            f = copy_string(pass_at - offsets[n])
        assert len(f) <= sizes[n], n
        code[offsets[n]:offsets[n] + len(f)] = f
    code[name_at:name_at + len(name)] = name
    code[pass_at:pass_at + len(password)] = password
    # export table, after the code
    count = len(order)
    base = text_rva + len(code)
    funcs_at, names_at = 40, 40 + 4 * count
    ords_at, strings_at = names_at + 4 * count, names_at + 6 * count
    blob = b"uplay_r1_loader.dll\0"
    name_rvas = []
    for n in order:
        name_rvas.append(base + strings_at + len(blob))
        blob += n.encode() + b"\0"
    exp = struct.pack("<IIHHIIIIIII", 0, 0, 0, 0, base + strings_at, 1, count, count,
                      base + funcs_at, base + names_at, base + ords_at)
    exp += b"".join(struct.pack("<I", text_rva + offsets[n]) for n in order)
    exp += b"".join(struct.pack("<I", r) for r in name_rvas)
    exp += b"".join(struct.pack("<H", i) for i in range(count))
    exp += blob
    section = bytes(code) + exp
    section += bytes(-len(section) % falign)
    text_vsize = len(code) + len(exp)
    reloc_rva = text_rva + (text_vsize + align - 1) // align * align
    reloc = struct.pack("<IIHH", text_rva, 12, 0, 0) + bytes(falign - 12)  # empty block
    size_image = reloc_rva + align
    opt = struct.pack(
        "<HBBIIIIIIIIIHHHHHHIIIIHHIIIIII",
        0x10b, 14, 0,
        len(section), falign, 0,            # size of code, initialised data, uninitialised
        0, text_rva, text_rva,              # entry point (none), base of code, base of data
        0x10000000, align, falign,          # image base, section and file alignment
        4, 0, 0, 0, 4, 0,                   # OS, image and subsystem versions
        0, size_image, 0x200, 0,            # win32 version, image size, header size, checksum
        2, 0,                               # subsystem GUI, DLL characteristics
        0x100000, 0x1000, 0x100000, 0x1000, 0, 16)
    dirs = bytearray(16 * 8)
    struct.pack_into("<II", dirs, 0, base, len(exp))
    struct.pack_into("<II", dirs, 5 * 8, reloc_rva, 12)
    coff = struct.pack("<HHIIIHH", 0x14c, 2, 0, 0, 0, len(opt) + len(dirs), 0x2102)
    sec_text = struct.pack("<8sIIIIIIHHI", b".text", text_vsize, text_rva, len(section), 0x200,
                           0, 0, 0, 0, 0x60000020 | 0x40000000)
    sec_reloc = struct.pack("<8sIIIIIIHHI", b".reloc", 12, reloc_rva, falign,
                            0x200 + len(section), 0, 0, 0, 0, 0x42000040)
    dos = b"MZ" + bytes(0x3a) + struct.pack("<I", 0x40)
    head = dos + b"PE\0\0" + coff + opt + bytes(dirs) + sec_text + sec_reloc
    head += bytes(0x200 - len(head))
    return head + section + reloc


# ---- install / uninstall ------------------------------------------------------------------
def paths(game):
    dll = os.path.join(game, "uplay_r1_loader.dll")
    bik = os.path.join(game, "video", "ubilogo_lums_framework_720p.bik")
    return dll, dll + ".real", bik, bik + ".orig"


def is_real_loader(path):
    """The original loader is big and exports many UPLAY_ functions; our stub is ~2 KB."""
    return os.path.getsize(path) > 100000 and b"UPLAY_" in open(path, "rb").read()


def account_name(given):
    if given:
        return given
    try:
        found = [d for d in os.listdir(SAVES) if os.path.isdir(os.path.join(SAVES, d))]
    except OSError:
        found = []
    if len(found) == 1:
        return found[0]
    sys.exit("Cannot tell the Ubisoft account name (save folders in %s: %s).\n"
             "Run again with --name ACCOUNT (the folder name your save lives in)."
             % (SAVES, ", ".join(found) or "none"))


def status(game):
    dll, real, bik, orig = paths(game)
    print("game folder :", game)
    print("Ubisoft stub:", "ON" if os.path.exists(real) else "off (original loader in place)")
    print("no-intro    :", "ON" if os.path.exists(orig) else "off (original logo video in place)")


def install(game, name, stub, intro):
    dll, real, bik, orig = paths(game)
    for p in (dll, bik):
        if not os.path.exists(p):
            sys.exit("not found: %s (use --game DIR)" % p)
    if stub:
        name = account_name(name)
        if not os.path.exists(real):
            if not is_real_loader(dll):
                sys.exit("%s does not look like the original; run Steam 'verify files' first." % dll)
            os.replace(dll, real)
        with open(dll, "wb") as f:  # also lets a repeated install change the name
            f.write(build_stub(name))
        print("stub installed (account name %r); original kept as %s" % (name, real))
    if intro:
        mod = open(INTRO_MOD, "rb").read()
        if mod[:4] != b"BIKi" or struct.unpack_from("<I", mod, 4)[0] + 8 != len(mod):
            sys.exit("assets/ubilogo_lums_framework_720p.bik is not a sound Bink file")
        if not os.path.exists(orig):
            os.replace(bik, orig)
        with open(bik, "wb") as f:
            f.write(mod)
        print("intro logo replaced; original kept as", orig)
    print("Done. Keep the game's Steam launch options empty.")


def uninstall(game, stub, intro):
    dll, real, bik, orig = paths(game)
    if stub:
        if os.path.exists(real):
            os.replace(real, dll)
            print("original Ubisoft loader restored")
        else:
            print("stub: nothing to undo")
    if intro:
        if os.path.exists(orig):
            os.replace(orig, bik)
            print("original logo video restored")
        else:
            print("intro: nothing to undo")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("status", "install", "uninstall"))
    ap.add_argument("--game", default=GAME)
    ap.add_argument("--name")
    ap.add_argument("--no-stub", action="store_true")
    ap.add_argument("--no-intro", action="store_true")
    a = ap.parse_args()
    if a.command == "status":
        status(a.game)
    elif a.command == "install":
        install(a.game, a.name, not a.no_stub, not a.no_intro)
    else:
        uninstall(a.game, not a.no_stub, not a.no_intro)


if __name__ == "__main__":
    main()
