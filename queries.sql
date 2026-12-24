-- Queries for "Same name, different model".
-- PostgreSQL. One generic table is assumed; rename to match your store.
--
--   http_events(ts timestamptz, src_ip inet, method text, path text,
--               user_agent text, body_bytes bigint, body text)
--
-- body_bytes is the request's length, recorded for every request; body may be null where
-- you keep no body.
--
-- Run them over the logs of a proxy in front of Ollama, or of anything else that records
-- requests to port 11434. Ollama's own log has one line per request (time, status, duration,
-- client address, method, path), to the second, with no user-agent and no body. It can answer
-- a version of queries 1 and 2 (no user-agent, no body, no milliseconds), and none of the
-- others. By our reading of the source, the client address in that log is taken from an
-- X-Forwarded-For or X-Real-IP header when the request carries one, so a sender can write any
-- address there. A proxy that records the peer address keeps a better record. Chat bodies
-- carry your users' prompts: on a production server, run the test of query 5 at ingest and
-- keep only its result. As written, query 5 is for logs that keep bodies, such as a decoy's.
-- For /api/blobs/ keep the digest in the path and the size, not the body (model weights).
--
-- The LIKE tests match the literal spelling only. The server decodes JSON, so a body with
-- \u escapes or differently cased keys acts the same and does not match.

-- 1. Every write to, or push from, the model store, and the two account routes that change
--    state. On a server only you use, each row should be yours. Set the start date to the
--    beginning of your retention.
select ts, src_ip, method, path, left(user_agent, 60) as user_agent,
       body_bytes
from http_events
where ts >= '2026-11-01'
  and ((method = 'POST' and (path in ('/api/create', '/api/copy', '/api/pull', '/api/push',
                                      '/api/signout')
                             or path like '/api/blobs/%'))
    or (method = 'DELETE' and (path = '/api/delete' or path like '/api/user/keys/%')))
order by ts;

-- 2. The worker's pattern: a model listing, then a create from the same address within
--    one second. In the recorded case the gap was 44 to 48 ms. One row per create.
select c.ts as create_ts, c.src_ip,
       round(extract(epoch from (c.ts - l.ts)) * 1000) as ms_after_listing,
       c.body_bytes
from http_events c
cross join lateral (
    select l.ts
    from http_events l
    where l.src_ip = c.src_ip
      and l.method = 'GET' and l.path = '/api/tags'
      and l.ts < c.ts and l.ts >= c.ts - interval '1 second'
    order by l.ts desc
    limit 1
) l
where c.method = 'POST' and c.path = '/api/create'
order by c.ts;

-- 3. A create that sets a system prompt and a base model ("from").
--    Legitimate tooling does this too. Read what the text says.
select ts, src_ip, left(body, 200) as body_start
from http_events
where method = 'POST' and path = '/api/create'
  and body like '%"from"%' and body like '%"system"%'
order by ts;

-- 4. The two specific client names.
select ts, src_ip, method, path, user_agent
from http_events
where user_agent ilike '%gpumin%'
order by ts;

-- 5. The second half: a chat or generate request that carries the trigger. Before
--    2026-12-24 a row is a request from someone who knew the string; why, we do not know.
--    After that date the string is public, and a row may be a reader trying it.
select ts, src_ip, path, body_bytes
from http_events
where method = 'POST'
  and path in ('/api/chat', '/api/generate', '/v1/chat/completions', '/v1/completions',
               '/v1/responses', '/v1/responses/compact', '/v1/messages')
  and body like '%[[sys:%'
order by ts;
