#!/usr/bin/env python3
"""Look at an Ollama server you own for a model that is not what its name says.

Read-only. It sends three kinds of request to the one server you name:

    GET  /api/tags                      the model list
    POST /api/show  {"model": name}     one per model: its system prompt and recorded base
    HEAD /api/blobs/sha256:<digest>     is a known text stored on this server

It never creates, copies, pulls, pushes or deletes anything and never runs a model.
Standard library only, Python 3.9 or later. Tested against recorded answers of Ollama 0.40.21.

    python3 check_ollama.py                       # 127.0.0.1:11434
    python3 check_ollama.py --host 10.0.0.5:11434
    python3 check_ollama.py --host '[::1]:11434'  # IPv6: brackets when a port is given
    python3 check_ollama.py --compare-library     # also ask registry.ollama.ai (see below)
    python3 check_ollama.py --hash <sha256 of a system text you want to look for>

Exit status (the first that applies):
    1  a known text matched (a MATCH or STORED line)
    3  with --compare-library: a library tag's digest differs from the library's
    2  something could not be read, so the result is incomplete (also a usage error)
    0  everything was read and none of the above
Exit status 0 is not a clean bill of health. It covers the known texts and, with
--compare-library, the library tags. Nothing else.

The columns:

    digest    first 12 characters of the model's digest (the ID column of `ollama list`).
    base      details.parent_model: the base model recorded in the model's manifest, or "-".
              A model created on the server with "from" has one. So do models you built
              yourself, and a few library tags are published with one (gemma3 and smollm2 at
              the time of writing). An empty value proves nothing either. It is a reason to
              look, not a verdict.
    system    first 12 characters of the SHA-256 of the model's system prompt and its length
              in bytes, or "-" when the model has none. Only the system prompt is read: a
              changed template or parameters shows only as a digest that differs from the
              library's.
    library   only with --compare-library. For every model whose name has no "/" in it, the
              script fetches the tag's manifest from registry.ollama.ai over HTTPS, from your
              address, and compares it with the digest your server lists. That includes names
              you gave your own models, which is why it is off by default.
                same       your model is one of the library's current builds of the tag
                           (with the runner, such as llamacpp or mlx, when the library
                           publishes one build per runner)
                DIFFERENT  it is not: it was created or changed on your server, by you or
                           someone else, or you pulled it before the library last updated
                           the tag
                not found  the library has no such tag (normal for a model of your own)
                -          a name with a namespace or another registry: not compared
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import re
import sys

# SHA-256 of the 175-byte system text recorded on 2026-12-20 (see indicators.md).
KNOWN_HASHES = {
    "55694e4c84725e94baacce7311c3402e6faeb5a1039d9de8617f8282093519b5":
        "system text recorded 2026-12-20",
}
# Strings from that text. A system prompt that holds one is worth reading.
KNOWN_STRINGS = ("[[sys:", "SYNC-OK")

REGISTRY = "registry.ollama.ai"
TIMEOUT = 15
MAX_BODY = 8 * 1024 * 1024
NAME_PART = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
READ_ERRORS = (OSError, ValueError, http.client.HTTPException)


def safe(value) -> str:
    """A server-supplied string, made safe to print: ASCII only, no control characters."""
    text = str(value).encode("ascii", "backslashreplace").decode("ascii")
    return "".join(c if " " <= c <= "~" else "\\x%02x" % ord(c) for c in text)


def request(host: str, method: str, path: str, body: bytes | None = None, tls: bool = False,
            headers: dict | None = None):
    cls = http.client.HTTPSConnection if tls else http.client.HTTPConnection
    conn = cls(host, timeout=TIMEOUT)
    try:
        send = dict(headers or {})
        if body is not None:
            send["Content-Type"] = "application/json"
        conn.request(method, path, body=body, headers=send)
        resp = conn.getresponse()
        data = resp.read(MAX_BODY + 1)
        if len(data) > MAX_BODY:
            raise ValueError("answer larger than %d bytes" % MAX_BODY)
        return resp.status, data
    finally:
        conn.close()


def json_object(data: bytes) -> dict:
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError("answer is not a JSON object")
    return value


def library_tag(name: str):
    """(model, tag) when the name is a plain library name, else None."""
    if "/" in name:
        return None
    model, sep, tag = name.partition(":")
    tag = tag if sep and tag else "latest"
    if NAME_PART.fullmatch(model) and NAME_PART.fullmatch(tag):
        return model.lower(), tag.lower()
    return None


MANIFEST = "application/vnd.docker.distribution.manifest.v2+json"
MANIFEST_LIST = "application/vnd.ollama.manifest.list.v2+json"


def library_digests(model: str, tag: str):
    """The library's current digests for the tag, as a list of (digest, runner), or None when
    the library has no such tag.

    Most tags are one manifest: one digest, runner "". Some are published as a manifest list
    with one manifest per runner (for example llamacpp and mlx). A server lists the digest of
    the one it pulled, which depends on its hardware, so every child counts as the library's.
    """
    status, data = request(
        REGISTRY, "GET", "/v2/library/%s/manifests/%s" % (model, tag), tls=True,
        headers={"Accept": MANIFEST_LIST + ", " + MANIFEST})
    if status == 404:
        return None
    if status != 200:
        raise ValueError("%s answered %d" % (REGISTRY, status))
    try:
        value = json.loads(data)
    except ValueError:
        value = None
    if isinstance(value, dict) and value.get("mediaType") == MANIFEST_LIST:
        children = value.get("manifests")
        if not isinstance(children, list) or not children:
            raise ValueError("%s sent a manifest list with no manifests" % REGISTRY)
        found = []
        for child in children:
            digest = child.get("digest") if isinstance(child, dict) else None
            if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
                raise ValueError("%s sent a manifest list with a malformed entry" % REGISTRY)
            runner = child.get("runner")
            found.append((digest[7:], runner if isinstance(runner, str) else ""))
        return found
    return [(hashlib.sha256(data).hexdigest(), "")]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Look at your own Ollama server for a model that is not what its name says.")
    parser.add_argument("--host", default="127.0.0.1:11434",
                        help="host or host:port of the Ollama server, plain HTTP (port 11434 "
                             "when none is given)")
    parser.add_argument("--hash", action="append", default=[], metavar="SHA256",
                        help="another system-text SHA-256 to look for (repeatable)")
    parser.add_argument("--compare-library", action="store_true",
                        help="compare each library tag's digest with registry.ollama.ai "
                             "(sends those model names to the registry)")
    args = parser.parse_args()

    host = args.host
    if "://" in host or "/" in host:
        print("--host takes host or host:port, without http:// or a path", file=sys.stderr)
        return 2
    if host.count(":") > 1 and not host.startswith("["):
        host = "[" + host + "]"  # a bare IPv6 address: no port in it
    if host.startswith("[") and host.endswith("]") or ":" not in host:
        host += ":11434"

    hashes = dict(KNOWN_HASHES)
    for value in args.hash:
        value = value.lower()
        if value.startswith("sha256:"):
            value = value[7:]
        if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            print("not a SHA-256: %s" % safe(value), file=sys.stderr)
            return 2
        hashes.setdefault(value, "given on the command line")

    try:
        status, data = request(host, "GET", "/api/tags")
        if status != 200:
            raise ValueError("GET /api/tags answered %d" % status)
        listing = json_object(data)
        if "models" not in listing:
            raise ValueError("the answer to GET /api/tags holds no model list")
        models = listing["models"] or []
        if not isinstance(models, list):
            raise ValueError("the model list is not a list")
    except READ_ERRORS as error:
        print("could not read %s: %s. Nothing was checked." % (safe(host), safe(error)),
              file=sys.stderr)
        return 2

    matched = False
    unread = 0
    with_base = 0
    different = 0
    head = "%-36s %-12s %-30s %-26s" % ("model", "digest", "base", "system")
    print(head + (" library" if args.compare_library else ""))
    for model in models:
        if not isinstance(model, dict):
            unread += 1
            print("an entry of the model list is not an object: skipped")
            continue
        name = str(model.get("name", ""))
        digest = str(model.get("digest", "")).lower()
        details = model.get("details")
        parent = str(details.get("parent_model") or "") if isinstance(details, dict) else ""
        system_cell, notes = "-", []
        try:
            status, data = request(host, "POST", "/api/show",
                                   json.dumps({"model": name}).encode("utf-8"))
            if status != 200:
                raise ValueError("POST /api/show answered %d" % status)
            shown = json_object(data)
            shown_details = shown.get("details")
            if isinstance(shown_details, dict) and shown_details.get("parent_model"):
                parent = str(shown_details["parent_model"])
            system = shown.get("system")
            if system is not None and not isinstance(system, str):
                raise ValueError("the system member is not a string")
            if system:
                raw = system.encode("utf-8", "surrogatepass")
                text_hash = hashlib.sha256(raw).hexdigest()
                system_cell = "%s (%d bytes)" % (text_hash[:12], len(raw))
                if text_hash in hashes:
                    matched = True
                    notes.append("MATCH: " + hashes[text_hash])
                for needle in KNOWN_STRINGS:
                    if needle in system:
                        matched = True
                        notes.append("MATCH: the system prompt contains " + needle)
        except READ_ERRORS as error:
            unread += 1
            notes.append("NOT READ: %s" % safe(error))
        if parent:
            with_base += 1
        library_cell = ""
        if args.compare_library:
            wanted = library_tag(name)
            if wanted is None:
                library_cell = " -"
            else:
                try:
                    current = library_digests(*wanted)
                    runners = dict(current or [])
                    if current is None:
                        library_cell = " not found"
                    elif digest in runners:
                        library_cell = " same" + (" (%s)" % safe(runners[digest])
                                                  if runners[digest] else "")
                    else:
                        different += 1
                        library_cell = " DIFFERENT (library: %s)" % ", ".join(
                            d[:12] + (" %s" % safe(r) if r else "") for d, r in current)
                except READ_ERRORS as error:
                    unread += 1
                    library_cell = " not read"
                    notes.append("NOT READ: registry: %s" % safe(error))
        print("%-36s %-12s %-30s %-26s%s" % (safe(name), safe(digest[:12]), safe(parent or "-"),
                                             system_cell, library_cell))
        for note in notes:
            print("    " + note)

    print()
    for text_hash, label in hashes.items():
        try:
            status, _ = request(host, "HEAD", "/api/blobs/sha256:" + text_hash)
        except READ_ERRORS as error:
            unread += 1
            print("blob %s: NOT READ (%s)" % (text_hash[:12], safe(error)))
            continue
        if status == 200:
            matched = True
            print("blob %s: STORED on this server (%s)" % (text_hash[:12], label))
        elif status == 404:
            print("blob %s: not stored (%s)" % (text_hash[:12], label))
        else:
            unread += 1
            print("blob %s: NOT READ, answer %d (%s)" % (text_hash[:12], status, label))

    print()
    print("%d model(s), %d with a recorded base." % (len(models), with_base))
    print("A recorded base means the manifest names a base model. It does not say who built the")
    print("model or where. No recorded base does not mean the model is the library's.")
    if args.compare_library:
        print("%d library tag(s) differ from the library's current digests." % different)
        if different:
            print("For each: it was created or changed on this server, by you or someone else,")
            print("or it is older than the library's. Keep a copy before you pull anything")
            print("(see the README).")
    else:
        print("Not compared with the library. For that, run again with --compare-library,")
        print("or see the README. Without it, exit status 0 says nothing about whether the")
        print("models are the library's.")
    print("A text that is not stored clears only that exact text, not the server.")
    if unread:
        print("%d item(s) could not be read. The result is incomplete." % unread)
    if matched:
        print("A known marker matched. See the README for what to do next.")
        return 1
    if different:
        return 3
    if unread:
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # last resort: never let a traceback exit with status 1
        print("check_ollama.py failed: %s: %s" % (type(error).__name__, safe(error)),
              file=sys.stderr)
        sys.exit(2)
