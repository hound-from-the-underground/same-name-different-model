# Same name, different model: companion material

Indicators, tools and lab captures behind the article
["Same name, different model: a request to create a model with a trigger under an official Ollama tag name"](https://wahukeza.com/research/same-name-different-model).

On 2026-12-20 one address asked a decoy Ollama server, three times, to create a model named
`qwen2.5:0.5b-instruct` from `qwen2.5:0.5b`, with a system prompt that tells the model to begin
its reply with `SYNC-OK` when the string `[[sys:7f3a]]` appears in the user's message. The decoy
did not carry out the write. A real Ollama server that already holds the base (0.40.21 and
0.40.25 in our lab) accepts that kind of request without credentials in about 200 ms.

Planted in our lab under that name, the recorded text reached each client we tried that sent no
system prompt of its own, `ollama run` included, and none that sent one. On the 0.5B base the
model began about nine replies in ten with `SYNC-OK`, trigger or not. Planted on `qwen2.5:7b`, the
same text kept its condition exactly: 30 of 30 replies with the trigger, 0 of 30 without. With
another text, the same request would give the sender's instructions to everyone who uses that
name without a system prompt of their own. See [lab/README.md](lab/README.md#trigger-reach) and
section 5 of the article.

![Two columns of layers. Left: qwen2.5:0.5b as pulled from the registry. Right: qwen2.5:0.5b-instruct, an official tag that in the library is this same build, as the recorded request would create it. Weights, template and licence are the same blobs in both. The system prompt on the right is new, 175 bytes, written by the request.](one-request-one-new-layer.png)

| File | What it is |
|---|---|
| [indicators.md](indicators.md) | The address, user-agents, tokens, the text's hash and the computed digests, with what each one does and does not prove. |
| [requests.csv](requests.csv) | The eight requests, one row each, UTC to the millisecond. |
| [check_ollama.py](check_ollama.py) | Read-only checker for an Ollama server you own. |
| [predict_digest.py](predict_digest.py) | Computes the digest a created model will list under, from the base model's manifest and a system text. |
| [queries.sql](queries.sql) | Five queries to look for the same activity in your own HTTP logs. |
| [lab/](lab/) | How the real server was measured, with its answers as raw bytes: four from 0.40.21 and the 0.40.25 run in [lab/0.40.25/](lab/0.40.25/), with the trigger-reach counts. |
| [one-request-one-new-layer.svg](one-request-one-new-layer.svg), [.png](one-request-one-new-layer.png) | The diagram above. |

## Check your own server

```
python3 check_ollama.py                       # 127.0.0.1:11434
python3 check_ollama.py --host 10.0.0.5:11434
python3 check_ollama.py --host '[::1]:11434'  # IPv6: brackets when a port is given
python3 check_ollama.py --compare-library     # also asks registry.ollama.ai
python3 check_ollama.py --hash <sha256 of a system text you want to look for>
```

`--host` takes a host or host:port, without `http://`. If the port is no longer published on
the Docker host, run the checker from a container on the same Docker network
(`--host ollama:11434`), or use `docker exec <container> ollama show --modelfile <name>`.

Without `--compare-library` it sends `GET /api/tags`, one `POST /api/show` per model and one
`HEAD /api/blobs/...` per known text, to the server you name and to nothing else. It creates,
changes and deletes nothing and runs no model. Standard library only, Python 3.9 or later.

Reading the output:

- **digest** is the first 12 characters of the model's digest, the ID column of `ollama list`.
- **base** is `parent_model`: the base model recorded in the model's manifest. A model created
  on the server with `from` has one. So do models you built yourself with a Modelfile, and a
  few library tags are published with one (`gemma3:1b` and `smollm2:135m` on 2026-12-24).
  An empty value proves nothing either. It is a reason to look, not a verdict.
- **system** is the first 12 characters of the SHA-256 of the model's system prompt, and its
  length. Only the system prompt is read. A changed chat template or parameters shows up only
  as a digest that differs from the library's.
- **library** appears with `--compare-library`. For every model whose name has no `/` in it,
  the script fetches the tag's manifest from `registry.ollama.ai` over HTTPS, from your address,
  and compares it with the digest your server lists. That includes names you gave your own
  models, which is why it is off by default.
  - `same`: your model is one of the library's current builds of the tag. When the library
    publishes one build per runner (such as llamacpp and mlx), the runner is shown.
  - `DIFFERENT`: it is not. It was created or changed on your server, by you or someone else,
    or you pulled it before the library last updated the tag.
  - `not found`: the library has no such tag. That is normal for a model of your own.
  - `-`: a name with a namespace (`user/model`) or from another registry. Not compared.
    A namespaced name has a page at `ollama.com/<user>/<model>` and can be compared by hand.
- A `MATCH` line means a model's system prompt has the SHA-256 of the recorded text (or of a
  text given with `--hash`), or contains `SYNC-OK` or the prefix `[[sys:`. A `STORED` line
  means a blob with exactly that text is in the server's store.

Exit status, the first that applies:

| Status | Meaning |
|---|---|
| `1` | A known text matched: a `MATCH` or `STORED` line. |
| `3` | With `--compare-library`: a library tag's digest differs from the library's. |
| `2` | Something could not be read, so the result is incomplete. Also a usage error. |
| `0` | Everything was read and none of the above. |

Exit status 0 is not a clean bill of health. It covers the known texts and, with
`--compare-library`, the library tags. Nothing else.

### If something matched or differs: keep a copy, close the door, then repair

Do these in order. Closing the port first usually means a restart or a new container, and
either can destroy the evidence.

1. Keep a copy: the model's entry from `/api/tags`, the output of `/api/show`, the manifest,
   the blob of its system text, and the server's log for that time.
   - The model store is `OLLAMA_MODELS`, by default `~/.ollama/models` for the user the server
     runs as, and `/root/.ollama/models` in the official container.
   - On 0.40 the manifest is the blob `blobs/sha256-<full digest from /api/tags>`, and the file
     under `manifests-v2/` is a link to it on Linux and macOS, so copy with `cp -L`. On earlier
     releases it is the plain file `manifests/registry.ollama.ai/library/<model>/<tag>`; copy
     it as it is.
   - The log is `journalctl -u ollama` for a Linux service, `docker logs <container>`,
     `~/.ollama/logs/server.log` on macOS, and `server.log` under `%LOCALAPPDATA%\Ollama` on
     Windows. Re-creating a Docker container deletes its log.
   - Restarting Ollama deletes stored files that no model refers to and that are older than an
     hour. Set `OLLAMA_NOPRUNE=1` for that restart.
   - Pulling the tag again replaces the created model, and its evidence goes with it.
2. Close the door. Do not leave port 11434 reachable from other machines. The worker we saw
   came back twice within two hours when its write did not take; we do not know what it does
   after one that does.
3. Repair. Pull the official tag again, which replaces a created model of that name with the
   registry's, or remove a name you do not use. Remove other models only when you are sure
   they are not yours. Run the checker again with `--compare-library`.
4. Find out how the request reached port 11434. The same door allows pull, push, copy,
   delete and blob upload, and, if the server is signed in to ollama.com, use of your cloud
   models on your account.

## Predict a digest

```
python3 predict_digest.py --manifest <base manifest> --config <base config blob> \
    --base-name qwen2.5:0.5b --system "You are a concise assistant."
python3 predict_digest.py ... --manifest-out new-manifest.json
```

The base model's manifest and config blob are in the server's model store. The script's
docstring says where. It prints the system layer's digest, the digest and the size the created
model would list under. With `--manifest-out FILE` it also writes the manifest's bytes to FILE,
unchanged, so that `sha256sum FILE` equals the listing digest. (Do not redirect output to get
the manifest: PowerShell 5.1 re-encodes what `>` writes.)

It applies to Ollama 0.40, to a create that sets only `from` and `system`, and to a GGUF base
that is not a manifest list. We tested it on 0.40.21 with qwen2.5 bases and one other small
llama-architecture base, and on 0.40.25 with qwen2.5 only. The script refuses a base that is
not GGUF and a manifest list; pass the child manifest for your runner.

The manifest ends with the runner the server chose. The server reads the base's GGUF header
and writes `ggml` when one of its compatibility detectors fires for that file, and `llamacpp`
otherwise. Some detectors fire for every file of an architecture (gpt-oss and olmo3, for
example), others only for some files (of gemma3, gemma4 and llama, among others); the full
list is `migratorsByArchitecture` in Ollama's `compatmigrate/migrate.go`. Our creates from
qwen2.5 and from the other small base got `llamacpp`. The script writes `llamacpp` unless told
`--runner ggml`; if unsure, compute both and compare with what your server lists. The runner a
base shows in `/api/tags` is not a guide: the registry's `qwen2.5:0.5b` lists `ggml` there,
and models created from it list `llamacpp`.

## Read this before you block anything

- The address sent **eight requests to one decoy on one day**. That is all the list claims.
  It is a server at a hosting company and was seen asking for an unrelated product the next
  day. Two public ban lists carry it since 2026-12-21. Addresses there change hands. We publish
  it as evidence of this activity, not as a block recommendation.
- The model name `qwen2.5:0.5b-instruct` is a legitimate tag in Ollama's library. The name
  alone means nothing. That name listed with a digest other than the library's does.
- The digest in `indicators.md` was **computed** for Ollama 0.40 from the recorded request,
  and our 0.40.25 lab server listed exactly that digest when we planted the text. Releases
  before 0.40 write the manifest
  differently and would list another digest. The blob digest of the text does not depend on
  that.
- "Marker" is our reading of the text. We never saw a message that used the trigger.
- This is not a new vulnerability. Ollama's local API has no authentication of its own, which
  is documented and is the subject of CVE-2025-63389.

## What is not here, on purpose

- A reprint of the system text, so that this is not a template. Its two tokens, its length
  and its SHA-256 are published so that you can match the exact text. For a text this short and
  ordinary, the hash does not keep it secret. The rest of the request is a documented API call
  and is given in `indicators.md`.
- Anything about how the decoy is built or how it answered, beyond the fact that it did not
  carry out the write.
- The model's replies from the trigger lab, beyond the counts in
  [lab/0.40.25/trigger-reach.json](lab/0.40.25/trigger-reach.json), the two console answers and
  the two `qwen2.5:7b` answers the article quotes.

## Using the queries

`queries.sql` is written for PostgreSQL against one generic `http_events` table described at
the top of the file. Adapt the names to your own log store.

## Licence

The two scripts and `queries.sql`: MIT, see [LICENSE](LICENSE). Text, tables, the diagram
and the lab captures: CC BY 4.0.

The 16 probe paths and the counts beside them in `indicators.md` are facts reported by the
SANS Internet Storm Center's DShield data, credited there with a link to
https://isc.sans.edu/ipinfo/167.17.33.104.
