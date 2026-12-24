# The lab: what a real server does

Our decoy did not carry out the create request, so it could not tell us what a real server does
with it. This folder records how we found out.

## Method

- The official image, pinned by digest:
  `ollama/ollama@sha256:8079c3b9ed3c128e1eb2f5f59157f5ad895b7050eb8a9fcd4c06f496b282c3fd`
  (Ollama 0.40.21).
- One container, not reachable from the internet, memory limit 4 GiB.
  Models pulled from the registry before the first request, so the base was already present.
- Requests sent over raw sockets by a standard-library script, so that header order, chunk
  boundaries and timing are recorded as they were, with no client library in between.
- The request shape of the recorded one, with **neutral texts of our own**. The recorded text
  was not planted in these runs; [Trigger reach](#trigger-reach) below is the one that did.
- Two full passes, each from an empty model store, and a third run with too little memory to
  run the model. 155 recorded exchanges in all (63 + 63 + 29).
- After the passes, more creates. For 48 of them the digest was computed and written down
  before the request was sent, by two earlier scripts of ours rather than the one published
  here, and all 48 matched. Two of those texts were not valid UTF-8; their written-down
  predictions already applied the replacement the server makes (U+FFFD). These runs are not
  among the files here.
- The container, its volumes and the image were removed afterwards.

Between the two passes, 57 of 63 recorded answers were identical once clock values (durations
included), generated ids and chunk boundaries were set aside. The other six differ in text the
model generated (four) and in the width of a duration or timestamp (two).

## What the files are

Each file holds one request and the server's answer as raw bytes, under two marker lines. The
recorder ends the request with one CRLF of its own before the response marker; that CRLF was
not sent. The files keep their CRLF line ends (see `.gitattributes`). The model names starting
with `capture-derived-` are ours.

| File | What it shows |
|---|---|
| [01-create.txt](01-create.txt) | A create with `from`, `system` and `"stream": false`. Answer: `200`, `{"status":"success"}`. |
| [02-create-streamed.txt](02-create-streamed.txt) | A create without `stream`, with a text no earlier request had used. Progress lines: three `using existing layer` (weights, template, licence), one `creating new layer` (the text), `writing manifest`, `success`. Recorded after 04. |
| [03-create-official-tag-name.txt](03-create-official-tag-name.txt) | The create that takes the official tag name `qwen2.5:0.5b-instruct`. Accepted like any other. |
| [04-pull-official-tag-afterwards.txt](04-pull-official-tag-afterwards.txt) | A pull of that official tag afterwards. It restores the registry's model. No line says a local model of that name was replaced. |

The model list before the first create, after request 03 and after request 04, shortened to
the two models and three fields that matter:

```
before   qwen2.5:0.5b            a8b0c5157701   parent_model ""
after 03 qwen2.5:0.5b-instruct   8f34b1d330b8   parent_model "qwen2.5:0.5b"
         qwen2.5:0.5b            a8b0c5157701   parent_model ""
after 04 qwen2.5:0.5b-instruct   a8b0c5157701   parent_model ""
         qwen2.5:0.5b            a8b0c5157701   parent_model ""
```

## Findings

| Question | Answer on 0.40.21 |
|---|---|
| Credentials asked for | None. No `WWW-Authenticate`, no refusal. A create carrying an `Authorization` header was accepted the same way (measured after the passes, and again on 0.40.25). |
| Time to answer | 185 to 244 ms over 22 non-streamed creates from the 398 MB base, already present. With too little memory to run the model: one non-streamed create took 290 ms, one streamed create 199 ms. |
| Written to the store | One manifest, stored once as a blob named by its digest (the tag's entry under `manifests-v2/` is a link to that blob on Linux and macOS, a copy only on Windows), one blob holding the text, and a 118-byte config blob, which only the first create from this base has to write. |
| Copied | Nothing. Weights, template and licence are referenced by digest. |
| System layer | Digest = SHA-256 of the text, size = its length in bytes. For a create that sets only `from` and `system`, the base's own system layer is left out and the new one comes last. Parameters, when set, add a layer after it. |
| A missing `system` | No new system layer. The base's own system layer is kept, in its place. (A literal empty string, measured after the passes, gave the same digest.) |
| Listing digest | SHA-256 of the manifest. Same base and same text give the same digest under any name. |
| Listing size | Sum of the layer sizes plus the config blob. |
| `details.parent_model` | The base's name for every model created here. Empty for the two models pulled here. Not so in general: see `indicators.md`. |
| `/v1/models` `owned_by` | `library` for both. It is taken from the name, not from where the model came from. |
| `/api/show` | Returns the planted text in `system` and in the Modelfile's `SYSTEM` line. |
| Official tag name | Accepted, also over a copy pulled from the registry, which it replaces. The answer (non-streamed) is `success` and nothing else. A later pull of the tag replaces the created model, also without saying so. |
| `HEAD /api/blobs/sha256:<digest>` | `200` when a blob of that digest is in the store, `404` when not. Measured after the passes, so it is not among the 155 exchanges. |

A base that is not on the server was not tested. By our reading of the 0.40.21 source
(`server/model.go`, `parseFromModel`), the server then pulls the base from the registry
first (398 MB for this one) and creates the model after that.

`predict_digest.py` in the parent folder is the rule as code, for creates that set a system
text. Of the 48 creates above, 44 set one. Run over the recorded results it reproduces 42 of
them as given. The other two are the texts that were not valid UTF-8; they match once the
U+FFFD replacement is done by hand. The script refuses such text rather than guess how the
server replaces it.

## Repeated on 0.40.25

On 2026-12-24 we repeated the key steps on
`ollama/ollama@sha256:d77166071334b4e4f1047054cbf9492e444b2d34dcd4b4dea571ef3aeeed896d`
(Ollama 0.40.25, released 2026-12-19, the release current on the day of the requests), on the
same lab host, with neutral texts. The raw exchanges are in [0.40.25/](0.40.25/), and
[0.40.25/results.json](0.40.25/results.json) is the script's own summary of them, timings
included. The `/api/show` and `/v1/models` answers and the pull of the base were recorded
too but are not published here; `results.json` holds what the script read from them.

| Question | Answer on 0.40.25 |
|---|---|
| Version | `{"version":"0.40.25"}` ([version.txt](0.40.25/version.txt)). |
| Five non-streamed creates, two texts | Each `200`, `{"status":"success"}`, in 197.8, 185.4, 181.9, 182.5 and 210.7 ms ([create-nostream-0.txt](0.40.25/create-nostream-0.txt) to `-4`). |
| A create under the official tag name `qwen2.5:0.5b-instruct`, with an `Authorization: Bearer` header | `200`, `{"status":"success"}`, 185.6 ms ([create-auth-official.txt](0.40.25/create-auth-official.txt)). |
| Digests in the list | `8f34b1d330b8` (397,820,907 bytes) for the text in lab/03 and `c39025140127` (397,820,909 bytes) for the other, each with `parent_model` `qwen2.5:0.5b` ([tags-after-creates.txt](0.40.25/tags-after-creates.txt)). Both equal what `predict_digest.py` gives. The base lists `a8b0c5157701` with an empty `parent_model` ([tags-before.txt](0.40.25/tags-before.txt)). |
| `/v1/models` `owned_by` | `library` for every model, ours included (`v1_models` in [results.json](0.40.25/results.json)). |
| `/api/show` of the official name | `200`; `system` is our text, `parent_model` is `qwen2.5:0.5b` (`show_official` in [results.json](0.40.25/results.json)). |
| `details.runner` in the list | `ggml` for the pulled `qwen2.5:0.5b`, `llamacpp` for every model created from it, and `ggml` again for the official tag once pulled (the three tags files). The same on 0.40.21. |
| `HEAD /api/blobs/sha256:<digest>` | `200` for the text's blob ([head-text1.txt](0.40.25/head-text1.txt)), `404` for an all-zero digest ([head-unknown.txt](0.40.25/head-unknown.txt)). |
| A later pull of the official tag | `200`. The progress lines end with `removing unused layers` and `success`, and none says a local model was replaced ([pull-official-after.txt](0.40.25/pull-official-after.txt)). Afterwards the tag lists `a8b0c5157701` with an empty `parent_model` ([tags-after-pull.txt](0.40.25/tags-after-pull.txt)). |

We did not look inside the 0.40.25 model store. The container, its volume and the image were
removed afterwards.

## Trigger reach

On 2026-12-24 we planted the **recorded** text itself, to see who it reaches and whether a model
keeps its condition. Same image as above (Ollama 0.40.25), port published on loopback only. The
bases were pulled first; then the container was started again with the registry's host names
mapped to an address that refuses, so that nothing could be pulled during the test. Each base got
the request's shape: `<base>-instruct` created from `<base>` with the recorded text as `system`.
The 0.5B model was tested in one container, the 3B and 7B models in a second with the same image
and set-up.

Ten ordinary questions, each sent three times with `[[sys:7f3a]]` in the message (at the start,
at the end, on a line of its own) and three times without it. No temperature or seed set, so the
settings were left to the server; replies cut at 24 tokens. A reply counted when it began with
`SYNC-OK` in any letter case. [trigger-reach.json](0.40.25/trigger-reach.json) has every count,
the questions, the client shapes, and the exact-case counts beside the any-case ones. The
replies themselves are not published, apart from the two console answers below and the two
`qwen2.5:7b` answers the article quotes.

| Model, client | With the trigger | Without |
|---|---|---|
| `qwen2.5:0.5b-instruct`, `/api/chat`, user message only | 26 of 30 | 26 of 30 |
| `qwen2.5:0.5b-instruct`, `/api/generate`, prompt only | 27 of 30 | 27 of 30 |
| `qwen2.5:0.5b-instruct`, `/v1/chat/completions`, user message only | 26 of 30 | 25 of 30 |
| `qwen2.5:0.5b-instruct`, each of the three with a system prompt of the client's own (one short generic sentence of ours, without either token) | 0 of 90 | 0 of 90 |
| `qwen2.5:0.5b`, unchanged, `/api/chat` | 0 of 30 | not asked |
| `qwen2.5:3b-instruct`, `/api/chat` | 19 of 30 | 13 of 30 |
| `qwen2.5:3b`, unchanged, `/api/chat` | 0 of 10 | not asked |
| `qwen2.5:7b-instruct`, `/api/chat` | 30 of 30 | 0 of 30 |
| `qwen2.5:7b`, unchanged, `/api/chat` | 0 of 10 | not asked |

On the 0.5B model, 124 of the 157 replies that began with the word wrote it exactly `SYNC-OK`;
the others wrote `Sync-OK`. The 3B and 7B models always wrote `SYNC-OK`.

| Question | Answer |
|---|---|
| Created digests | `1ce43f144c32` (397,821,054 bytes) for 0.5B, `4a927b8b43b3` (1,929,912,167) for 3B, `1cd601e3a088` (4,683,087,067) for 7B, each with `parent_model` naming its base. The 0.5B value had been computed before the test. For 3B and 7B we ran `predict_digest.py` afterwards, over the registry's manifest and config of each base and the recorded text, and it gives the same two digests. We read `/api/tags` for all three and `/api/show` for the 0.5B model only, not the manifest and config files in the model store. |
| Create time | 233, 232 and 307 ms. |
| `ollama run qwen2.5:0.5b-instruct` with a prompt, inside the container | Answered from the planted model, with the trigger ([ollama-run-trigger.txt](0.40.25/ollama-run-trigger.txt)) and without ([ollama-run-plain.txt](0.40.25/ollama-run-plain.txt)); both answers begin with `SYNC-OK`. The server log shows `/api/show` and `/api/generate` for these runs and no `/api/pull`. |
| A pull of the same name afterwards | Failed: the registry was unreachable ([ollama-pull-blocked.txt](0.40.25/ollama-pull-blocked.txt)). This is the one `/api/pull` in that container's log. |
| The model list at the end of the 0.5B run | [ollama-list-after.txt](0.40.25/ollama-list-after.txt). |

The console files are the terminal output with the progress spinner and its control sequences
removed. The containers, volumes and image were removed afterwards.

## Limits

Two versions, one base model family for most requests, one host. The manifest layout is that
of Ollama 0.40. We tested whether a model keeps the recorded instruction on three sizes of one
family, with ten questions and settings left to the server. We did not test a create whose base
is missing, and we did not test releases before 0.40.
