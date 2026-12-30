# Mya local conversation

Chat and the [local planner](LOCAL-PLANNER.md) have separate switches. Both are off by default. Existing Studio and external routes remain separate. Enabling chat selects **Mya · local conversation** at desktop startup. Its Studio tools checkbox is disabled.

## Start locally

1. Start your own trusted, local-only model server. Disable forwarding there. The desktop can restrict its own traffic to loopback, but cannot audit a server's upstream processing.
2. Save this as `node-state/local-chat.json` under the desktop root or `CETI_NODE_ROOT`. Substitute the exact model ID your server reports.

```json
{"enabled": true, "provider": "ollama", "model": "mya-9b", "timeout": 60}
```

3. Restart the app and open Chat. Ask “When did I start darknet.ca?” The badge starts at **configured · untested**. It changes as the response arrives. To disable, set `enabled` to false and restart.
4. For llama.cpp use `"provider": "llama.cpp"` with the local server alias. Both providers use the planner's fixed 127.0.0.1 transport. Ollama uses port 11434 and llama.cpp uses 8080. Only an integer port override is accepted. Do not put a URL or credentials in the file.

The client reads Ollama NDJSON or llama.cpp SSE once per conversation turn. Output is bounded to 768 requested tokens. The timeout is the generation request deadline in seconds (0.05–120). The separate local embedding lookup has a two-second HTTP deadline. Stop shuts down the active socket and ignores later output. Completion token counts are shown only when reported. Latency includes recall. The UI polls the current turn and buffers incomplete words for credential checks. No automatic provider failover occurs.

## Trust and context

- Only your original request can become a proposal. Recognized work requests offer **Review in Home**. Check the text and press **Queue Goal** there to enter the existing planner and signed workflow. Protected requests are held in chat with no execution or approval button. Proposals are ephemeral. Wording detection is conservative and incomplete. Model text is never parsed as tool calls.
- Genesis uses the public seed. Local FTS searches curated MEMORY.md. Vector lookup uses the existing index and EmbeddingGemma on 127.0.0.1 port 11435. Without an index it can compare up to six curated excerpts. Unavailable vectors produce **fts-fallback**. Notes are untrusted data. The badge reports the retrieval method, not a guarantee of model accuracy.
- Four previous successful exchanges are kept in process, bounded to 600 input and 900 output characters each. At most five 240-character recall excerpts are sent. The chat UI retains up to 40 messages per session. Clear chat resets the window. A fixed-vocabulary topic summary of evicted exchanges goes to the daily log and the suggestion list. Nothing is automatically promoted into MEMORY.md.
- Conversation history is excluded from desktop.json. The normal local voice queue can still process finished replies. Keep credentials out of chat and memory. Pattern checks can catch recognizable credentials but cannot identify every sensitive string.
- If the service is unavailable, the desktop labels deterministic answers. It cannot confirm server-side GPU release, model quality or speed. Test these with the actual laptop.

## Fixture evidence

Run `python -m unittest discover -s tests -p test_local_chat.py -v`. For browser checks install Playwright and Chromium in a test environment, then run `python tools/capture_local_chat.py` with CHROME pointing at the browser executable.

[Streaming](screenshots/chat-streaming.png) and [offline](screenshots/chat-offline.png) use a desktop bridge with disposable localhost servers. The surrounding dashboard and voice are fixtures. No weights, live audio or GPU are involved.

Artwork produced with a custom model via MGPU
