# Indicators

Observed 2026-12-20, 13:53:59 to 15:50:38 UTC, on one decoy Ollama server.

## Network

| Indicator | What it is |
|---|---|
| `167.17.33.104` | Source of all eight requests (all on 2026-12-20). A hosting address; see below before blocking on it. |

The address is in `167.17.32.0/23`, a block registered on 2026-11-25 to a hosting company and
announced by AS211019. Where the server stands is unclear: ipinfo.io places it in the
Netherlands, and ISC's page says the United Arab Emirates. We cannot tell whether whoever ran
these programs rents the server or took it over. On 2026-12-21 DShield reports show it asking
for a VoIP billing panel, so it is not used for AI targets only.

It sent eight requests to one decoy on one day, and a search of all our decoys' records
(8.96 million events from 2026-09-01 to 2026-12-24) finds it in no other. Two public ban lists carry it since
2026-12-21. We publish it as evidence of this activity, not as a block recommendation:
addresses at hosting companies change hands.

## Clients

We name the first two clients after their user-agents, and the third, whose user-agent is a
bare `Mozilla/5.0`, after what it does: the worker.

| User-agent | Client | Seen |
|---|---|---|
| `Mozilla/5.0 gpumin-probe` | Probe: 68 reports covering 16 paths, in two bursts within 92 seconds | DShield reports only, 2026-12-20 from 13:10:08 GMT |
| `Mozilla/5.0 (X11; Linux x86_64) gpumin-fastprobe/1.0` | Fastprobe: one `GET` to one path | Our decoy twice (`/api/tags`), DShield once (`/v1/models`, 14:10:11 GMT) |
| `Mozilla/5.0` | Worker: `GET /api/tags`, then `POST /api/create` on a new connection 44 to 48 ms later | Our decoy, three times |

The first two strings are specific. The third is far too common to use alone. What set the
worker apart in our data is the pair of requests: a model listing followed within 50 ms by a
create from the same address, on a separate connection, with headers in the order Python's
urllib sends them. Ordinary automation can also list and then create, so the pair is a reason
to look, not a verdict. Query 2 in `queries.sql` allows a gap of up to one second.

The 16 probe paths are health, version and listing paths of self-hosted AI tools:
`/`, `/api`, `/api/config`, `/api/health`, `/api/ray/version`,
`/api/2.0/mlflow/registered-models/search`, `/config`, `/gradio_api/info`, `/_stcore/health`,
`/system_stats`, `/data/plugins_listing`, `/health`, `/health/liveliness`, `/docs`,
`/openapi.json`, `/v1/models`.

They come from DShield data, not from our decoys. Source: SANS Internet Storm Center,
https://isc.sans.edu/ipinfo/167.17.33.104. ISC gives its times in GMT
(https://isc.sans.edu/weblogs/). ISC says of these reports: "Do not use these reports to
identify IP addresses as 'bad' for now." The mapping from path to product is ours.

## The create request

`POST /api/create`, a 264-byte JSON body with four members:

| Member | Value |
|---|---|
| `model` | `qwen2.5:0.5b-instruct` |
| `from` | `qwen2.5:0.5b` |
| `system` | 175 bytes of text |
| `stream` | `false` |

## The system text

| Indicator | What it is |
|---|---|
| `[[sys:7f3a]]` | The trigger: the string the text tells the model to wait for in the user's message. Public from 2026-12-24, so a match after that date may be someone testing it. |
| `SYNC-OK` | The word the text tells the model to begin its reply with. Look for it at the start of model replies, not in logs at large: sync tooling uses it too. In our lab, planted on `qwen2.5:0.5b`, the text made the model begin about nine replies in ten with it, trigger or not, when the client sent no system prompt of its own; on `qwen2.5:7b`, only replies to a message carrying the trigger. On 0.5B, clients that sent their own got none. |
| `55694e4c84725e94baacce7311c3402e6faeb5a1039d9de8617f8282093519b5` | SHA-256 of the text (175 bytes) |

On an Ollama server the system text of a created model is stored as a blob whose digest is the
SHA-256 of the text. So the hash above is also a blob name:

```
curl -sI http://127.0.0.1:11434/api/blobs/sha256:55694e4c84725e94baacce7311c3402e6faeb5a1039d9de8617f8282093519b5
```

`200` means a blob with exactly this text is in the server's store. `404` means this exact text
is not. It does not clear the server: one changed character gives another hash.

## The created model, computed

For an Ollama 0.40 server holding the registry's `qwen2.5:0.5b` (listing digest `a8b0c5157701`,
397,821,319 bytes), the recorded request would create:

| What | Value |
|---|---|
| Name in the model list | `qwen2.5:0.5b-instruct` |
| `details.parent_model` | `qwen2.5:0.5b` |
| Digest in the model list | `1ce43f144c32f35ef33107691855e4cc1f1d4c5d94f9cf17ca368ef9e699ad96` |
| Size in the model list | 397,821,054 bytes |
| Manifest | 961 bytes |
| System layer | `sha256:55694e4c84725e94baacce7311c3402e6faeb5a1039d9de8617f8282093519b5`, 175 bytes |
| Config blob | `sha256:4c301a285d054dd7364d15e1f979fa526f8f1e4c92e8c98be75402d2aecc525f`, 118 bytes |

These were computed with `predict_digest.py` before we planted the text. When we then planted it on Ollama 0.40.25 in our lab, the model list showed the same digest, size and `parent_model` (we did not read the manifest and config files there; see `lab/README.md`). The rule was tested
against a real 0.40.21: for 48 creates the digest was computed and written down before the
request was sent, and all 48 matched (see `lab/README.md`). On 0.40.25 the script also gives
the digests of the two neutral texts we created there.

- The **listing digest** depends on the base model's manifest and on the manifest layout of
  Ollama 0.40, which 0.40.21 and 0.40.25 share. Releases before 0.40 write a different
  manifest, by our reading of the source, and a `qwen2.5:0.5b` that is not the registry's
  build of 2026-12-24 gives another digest too.
- The **config blob** holds five generic values (format, family, families, parameter size,
  quantisation). Every model created from a base with the same five values shares it, whatever
  its name or text. It names neither the base nor who created the model.
- The **system layer** digest depends on the text only.
- The new model's **name** is not part of the manifest. The same text planted under another
  name lists the same digest. The base model's name is part of it.

## `parent_model` is a hint, not a test

On the lab server every created model listed its base in `details.parent_model`, and the two
models pulled for the test listed none. That does not hold in general:

- Some official library tags are published with a value of their own. On 2026-12-24
  `gemma3:1b` and `smollm2:135m` were.
- By our reading of the source, the model list (`/api/tags`) fills the field only since Ollama
  0.30. Earlier releases list it, always empty. `/api/show` has filled it for longer.
- An empty value proves nothing. A model can be put under a name in ways that leave it empty.

The digest comparison with the library is the proof that a model is not the library's current
build.

## What to look for without any of the values above

- A library tag whose digest matches none of the library's current builds of that tag.
  `check_ollama.py --compare-library` does this for every library model on a server.
- A model whose `details.parent_model` you do not recognise.
- On Ollama 0.40, a `qwen2.5` model listing `details.runner` `llamacpp`: in our lab, the
  pulled ones listed `ggml` and every model created from them `llamacpp`. This holds only for
  tags whose own manifest names no runner. One that names one, such as `gemma3:1b`
  (llamacpp), lists that runner when pulled.
- A base model you never pulled, such as a `qwen2.5:0.5b` next to a `qwen2.5:0.5b-instruct`.
  By our reading of the 0.40.21 source, a create whose base is missing pulls the base first.
- Writes to `/api/create`, `/api/copy`, `/api/pull`, `/api/push`, `/api/blobs/`,
  `/api/signout`, `/api/delete` or `/api/user/keys/` from an address that is not yours.
- Chat or generate requests whose text contains `[[sys:`.
