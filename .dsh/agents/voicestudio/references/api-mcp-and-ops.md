# API, MCP, Docker & Operations Reference

## Endpoints & Drop-in APIs (Port `3900`)

- **Health:** `GET /health`
- **Capabilities:** `GET /.well-known/voicestudio-speech`
- **MCP (Streamable HTTP):** `POST /mcp/` (and `/mcp`)
- **OpenAI-compatible:** `POST /v1/audio/speech`, `POST /v1/audio/transcriptions`, `WS /v1/audio/transcriptions/stream`
- **ElevenLabs-compatible:** `/elevenlabs/*`
- **Background Jobs (`busy_check`):** `GET /api/jobs?status=running`

## Required Environment Variables (Docker & `harness`)

| Variable | Value | Purpose |
| :--- | :--- | :--- |
| `OMNIVOICE_SERVER_MODE` | `1` | Enables headless/Docker NAT mode |
| `OMNIVOICE_API_KEY` | `<secret>` | Bearer auth for admin/settings/API calls |
| `OMNIVOICE_MCP_OUTPUT_MODE` | `files` | Returns `audio_url` + `output_path` instead of base64 |
| `OMNIVOICE_MCP_BASE_PATH` | `/data/media` | Security sandbox for file inputs/outputs |
| `OMNIVOICE_MCP_ALLOWED_HOSTS` | `voicestudio,voicestudio:3900,yarovision-voice,yarovision-voice:3900,host.docker.internal,host.docker.internal:3900` | Allows FastMCP DNS-rebinding check for Docker & macOS host calls |
| `DEEPSEEK_API_KEY` / `DEEPSEEK_MODEL` / `DEEPSEEK_BASE_URL` | key / `deepseek-flash` | Internal dubbing translation & dictation cleanup |

## Troubleshooting

- **HTTP 421 / 403 on `/mcp` from Docker:** Check `OMNIVOICE_MCP_ALLOWED_HOSTS` includes the exact `Host` header (`voicestudio:3900` or `host.docker.internal:3900`).
- **Path refused (`OMNIVOICE_MCP_BASE_PATH`):** Ensure both `voicestudio` and the caller/orchestrator mount `/data/media` at the same path (or `${DATA_ROOT}/media` on native macOS).
- **Cold start timeout:** First `OmniVoice` run downloads ~2.3 GB (~4 GB total); allow `start_period: 120s–180s` or pre-warm `/data/voicestudio` (`omnivoice_data`).
