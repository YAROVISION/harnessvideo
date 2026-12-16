# Engines, Models, and Licensing Reference

## TTS Engine Selection Matrix

| Use Case / Hardware | Engine | Notes |
| :--- | :--- | :--- |
| Default multilingual & zero-shot cloning (646 languages) | **OmniVoice** (`k2-fsa/OmniVoice`) | Best general-purpose cloning and expressiveness; first run downloads ~2.3 GB |
| Apple Silicon (`macOS` native host) | **MLX-Audio** | Native Metal/MLX acceleration; avoid Docker CPU for heavy runs |
| Lightweight CPU-only / fast response | **KittenTTS**, **sherpa-onnx** | Low RAM footprint, suitable for Docker CPU fallback |
| Expressive / multi-style / GGUF | **CosyVoice 3** (+ GGUF Vulkan), **IndexTTS 2.5**, **MOSS-TTS-v1.5**, **dots.tts** | Use when specific prosody/style or Vulkan GGUF is requested |

## ASR (Transcription) Engine Selection Matrix

| Use Case / Hardware | Engine | Notes |
| :--- | :--- | :--- |
| Dubbing alignment & word timestamps | **WhisperX** | Default for `start_dub_prep` + speaker diarization |
| Fast Linux GPU batch transcription | **Faster-Whisper** | CTranslate2-based; low VRAM footprint |
| Apple Silicon (`macOS` native host) | **MLX Whisper**, **Parakeet TDT v3 (MLX)** | Fastest on M1–M4 Macs |
| Live dictation / CPU | **sherpa-onnx**, **Moonshine**, **Parakeet TDT** | Low latency |

## Voice Profiles & Gallery

- `clone_voice` creates a reusable `profile_id` from a short clean audio clip (`ref_audio_path` inside `OMNIVOICE_MCP_BASE_PATH`).
- `describe_voice` previews attributes without saving; `design_voice` persists a fixed-seed synthetic voice profile.
- `search_gallery_voices` searches the local voice gallery (`limit` 1–100); gallery entries must be saved as profiles before `generate_speech`.

## Licensing Guardrail

- Always check model weights licensing before commercial output (`CC-BY-NC` models cannot be used for commercial deliverables).
- If the user requests commercial output with a non-commercial model, return `status: "needs_user_input"` and suggest a commercially licensed alternative.
