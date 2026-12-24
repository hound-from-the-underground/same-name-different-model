#!/usr/bin/env python3
"""Predict what Ollama 0.40 lists after POST /api/create with "from" and "system".

Given the base model's manifest file, its config blob and a system text, this prints the
digest of the new system layer, the new config blob, the manifest and the digest and size
that /api/tags will show for the created model. It reads the two files you name and
nothing else: no socket, no model.

    python3 predict_digest.py --manifest <base manifest> --config <base config blob> \
        --base-name qwen2.5:0.5b --system "You are a concise assistant."

    python3 predict_digest.py --manifest ... --config ... --base-name ... --system-file text.txt

    python3 predict_digest.py ... --manifest-out new-manifest.json
        writes the predicted manifest's bytes to that file; its SHA-256 is the listing digest

Where the files are, in an Ollama 0.40 model store (OLLAMA_MODELS, by default
~/.ollama/models):

    manifest   manifests-v2/ollama.com/library/<model>/<tag>   (every model)
               manifests/registry.ollama.ai/library/<model>/<tag>   (pulled models, as well)
               Both give the same result.
    config     blobs/sha256-<the "config" digest named in that manifest>

Tested on Ollama 0.40.21 and 0.40.25, with qwen2.5 bases and one other small llama-architecture
base. The rules, each read off a real 0.40.21 server (see lab/README.md):

    * the system layer is the text's own bytes: digest = SHA-256 of the text, size = its length
    * every layer of the base is kept, in order, and stamped "from": <base name as listed>
    * the base's own system layer is dropped and the new one is appended last
    * the config blob keeps five members of the base's config and ends with a line feed
    * the listing digest is the SHA-256 of the manifest bytes
    * the listing size is the config size plus the sum of the layer sizes

The new model's name is not part of the manifest: the same base and the same text give
the same digest under any name. The base's name is part of it, because each kept layer is
stamped with it, so name the base exactly as the request does. The manifest layout belongs
to this build. Another version of Ollama may write it differently, and then the listing
digest differs. The system layer's digest does not depend on the layout.

A system text given with --system-file is read as it is. A trailing line break counts.

The manifest ends with the runner and the format the server chose for the base. The server
reads the base's GGUF header and writes "ggml" when one of its compatibility detectors fires
for that file, and "llamacpp" otherwise. Some detectors fire for every file of an
architecture (gpt-oss and olmo3, for example), others only for some files (of gemma3, gemma4
and llama, among others); the full list is migratorsByArchitecture in Ollama's
compatmigrate/migrate.go. Our creates from both bases got "llamacpp". This script writes
"llamacpp" unless told --runner ggml. If unsure, compute both. The runner a base shows in
/api/tags is not a guide (the registry's qwen2.5:0.5b lists "ggml" there). It refuses a base
that is not GGUF, and a manifest list: pass the child manifest for your runner instead.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys

MT_MANIFEST = "application/vnd.docker.distribution.manifest.v2+json"
MT_CONFIG = "application/vnd.docker.container.image.v1+json"
MT_SYSTEM = "application/vnd.ollama.image.system"
MT_LIST = "application/vnd.ollama.manifest.list.v2+json"
CONFIG_KEYS = ("model_format", "model_family", "model_families", "model_type", "file_type")


def go_string(text: str) -> str:
    """A string the way Go's encoding/json writes it (HTML escaping on)."""
    out = ['"']
    for char in text:
        code = ord(char)
        if char == '"':
            out.append('\\"')
        elif char == "\\":
            out.append("\\\\")
        elif char == "\n":
            out.append("\\n")
        elif char == "\r":
            out.append("\\r")
        elif char == "\t":
            out.append("\\t")
        elif char == "\b":
            out.append("\\b")
        elif char == "\f":
            out.append("\\f")
        elif code < 0x20 or char in "<>&" or code in (0x2028, 0x2029):
            out.append("\\u%04x" % code)
        else:
            out.append(char)
    out.append('"')
    return "".join(out)


def listed_name(name: str) -> str:
    """The name a listing shows: default host and "library" dropped, the tag always written."""
    parts = name.split("/")
    model, sep, tag = parts[-1].partition(":")
    if not sep or not tag:
        tag = "latest"
    lead = parts[:-1]
    if len(lead) == 2 and lead[0] in ("registry.ollama.ai", "ollama.com"):
        lead = lead[1:]
    if len(lead) == 1 and lead[0] == "library":
        lead = []
    return "/".join(lead + [model + ":" + tag])


def predict(base_manifest: dict, base_config: dict, base_name: str, system: str,
            runner: str = "llamacpp") -> dict:
    if not system:
        raise ValueError("an empty system text creates no system layer: the base's is kept")
    if base_manifest.get("mediaType") == MT_LIST or "manifests" in base_manifest:
        raise ValueError("this is a manifest list: pass the child manifest for your runner")
    if base_config.get("model_format") != "gguf":
        raise ValueError("the base is not a GGUF model (model_format %r); not covered"
                         % base_config.get("model_format"))
    if runner not in ("llamacpp", "ggml"):
        raise ValueError("runner must be llamacpp or ggml")
    parent = listed_name(base_name)
    layers = []
    for layer in base_manifest["layers"]:
        if layer["mediaType"] in (MT_MANIFEST, MT_SYSTEM):
            continue    # a pointer to the manifest's twin is not a layer; the old system goes
        layers.append('{"mediaType":%s,"digest":%s,"size":%d,"from":%s}' % (
            go_string(layer["mediaType"]), go_string(layer["digest"]), layer["size"],
            go_string(parent)))
    size = sum(layer["size"] for layer in base_manifest["layers"]
               if layer["mediaType"] not in (MT_MANIFEST, MT_SYSTEM))
    raw = system.encode("utf-8")
    system_digest = "sha256:" + hashlib.sha256(raw).hexdigest()
    layers.append('{"mediaType":%s,"digest":%s,"size":%d}' % (
        go_string(MT_SYSTEM), go_string(system_digest), len(raw)))

    parts = []
    for key in CONFIG_KEYS:
        value = base_config[key]
        if isinstance(value, list):
            encoded = "[" + ",".join(go_string(item) for item in value) + "]"
        else:
            encoded = go_string(value)
        parts.append(go_string(key) + ":" + encoded)
    config = ("{" + ",".join(parts) + "}\n").encode("utf-8")
    config_digest = "sha256:" + hashlib.sha256(config).hexdigest()

    manifest = ('{"schemaVersion":2,"mediaType":%s,"config":{"mediaType":%s,"digest":%s,"size":%d},'
                '"layers":[%s],"runner":%s,"format":"gguf"}\n' % (
                    go_string(MT_MANIFEST), go_string(MT_CONFIG), go_string(config_digest),
                    len(config), ",".join(layers), go_string(runner))).encode("utf-8")
    return {
        "parent_model": parent,
        "system_layer": system_digest,
        "system_bytes": len(raw),
        "config_blob": config_digest,
        "config_bytes": len(config),
        "manifest_bytes": len(manifest),
        "listing_digest": hashlib.sha256(manifest).hexdigest(),
        "listing_size": size + len(raw) + len(config),
        "manifest": manifest,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", required=True, help="the base model's manifest file")
    parser.add_argument("--config", required=True, help="the base model's config blob")
    parser.add_argument("--base-name", required=True, help='the "from" value, e.g. qwen2.5:0.5b')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--system", help="the system text")
    group.add_argument("--system-file", help="a file holding the system text, read as it is (a trailing line break counts)")
    parser.add_argument("--runner", choices=("llamacpp", "ggml"), default="llamacpp",
                        help="the runner the server writes for this base (default llamacpp)")
    parser.add_argument("--manifest-out", metavar="FILE",
                        help="write the predicted manifest's bytes to FILE, unchanged")
    args = parser.parse_args()

    try:
        with open(args.manifest, "rb") as handle:
            base_manifest = json.loads(handle.read())
        with open(args.config, "rb") as handle:
            base_config = json.loads(handle.read())
        if not isinstance(base_manifest, dict) or not isinstance(base_config, dict):
            raise ValueError("the manifest and the config must each be a JSON object")
        if args.system_file:
            with open(args.system_file, "rb") as handle:
                system = handle.read().decode("utf-8")
        else:
            system = args.system
        result = predict(base_manifest, base_config, args.base_name, system, args.runner)
    except UnicodeError as error:
        print("cannot predict: the system text is not valid UTF-8 (%s). The server replaces "
              "such parts with U+FFFD; this script does not guess how." % error, file=sys.stderr)
        return 2
    except (OSError, KeyError, TypeError, ValueError) as error:
        print("cannot predict: %s: %s" % (type(error).__name__, error), file=sys.stderr)
        return 2
    if args.manifest_out:
        try:
            with open(args.manifest_out, "wb") as handle:   # binary: no shell re-encodes it
                handle.write(result["manifest"])
        except OSError as error:
            print("cannot write %s: %s" % (args.manifest_out, error), file=sys.stderr)
            return 2
    for key in ("parent_model", "system_layer", "system_bytes", "config_blob", "config_bytes",
                "manifest_bytes", "listing_digest", "listing_size"):
        print("%-15s %s" % (key, result[key]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
