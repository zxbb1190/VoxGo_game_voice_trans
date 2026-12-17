# VoxGo user guide

[Back to the README](../../README_EN.md) · [中文指南](../guide.md)

## Installation and models

If you use a portable Release package, unzip it and run `VoxGo.exe`. The current Release provides 3 packages:

| Package | Contents | Best for |
|---------|----------|----------|
| Lite | No Whisper model, no CUDA DLLs, smallest archive; downloads the model on first use | Most users who can download the model |
| Full | Bundled multilingual Whisper small/base models, no CUDA DLLs | CPU users with unstable model-download networks |
| Full-CUDA / GPU | Bundled multilingual Whisper small/base models plus CUDA DLLs | NVIDIA users who want GPU recognition immediately |

The offline translation model is not bundled into Lite, Full, or Full-CUDA by default. All three use the same explicit download from Settings. The bundle is about 317 MB and both directions use about 381 MiB working set, so users who stay online do not pay that download and memory cost. A separate Offline Bundle can be added later for air-gapped deployments.

Lite and Full do not download CUDA DLLs at startup. CUDA is checked only when you explicitly select `NVIDIA GPU / CUDA` in settings. VoxGo detects the current GPU first: AMD/Intel users get a clear "GPU unavailable" notice and keep the previous device; NVIDIA users without bundled CUDA DLLs are prompted while VoxGo downloads the CUDA runtime from the current Release into the app folder, then GPU takes effect after restart.

Full and Full-CUDA do not bundle the English-only `small.en` / `base.en` models. VoxGo downloads them on demand only after you enable the English Fast Path / Pure English environment, so users who do not need that path do not pay the extra package size.

### Offline Translation

Choose **本地离线翻译 / Offline Translation** in setup or Settings, download the approximately 317 MB model bundle, then click **Test Translation**. English ↔ Chinese translation works offline after preparation, needs no API key, and does not fall back to a cloud provider. Models live in `.translation-models` beside the app; **Verify / Repair Model** repairs damaged files. App updates preserve this directory. Whisper speech recognition models must be prepared separately (already bundled in Full).

OPUS-MT models (Apache-2.0) run locally with CPU int8 inference and do not require a GPU. One isolated Windows measurement with both directions loaded used about 381 MiB working set and 1.2 GiB committed memory, excluding Whisper and the game. Gaming slang and context quality may be lower than cloud models.

### Installing App Updates

Upgrading from 0.6.2 to 0.7.0 requires a full download to replace the launcher. Open `VoxGo.exe` and wait for the startup window to close. Opening VoxGo again brings back the existing window.

For later compatible updates, “Patch ready for next launch” means the download is complete. Quit VoxGo from the tray, reopen it and wait for the update to finish. Check the installed version under **Settings → About**. A full download remains available when there is no compatible patch.

When an update appears, click **Download Update**, wait for SHA256 verification, then click **Install and Restart**. The updater waits for VoxGo to exit, replaces the application, preserves settings/models/CUDA runtime, and restarts. Failed replacement or detected startup failure triggers an attempt to restore the old installation. Source checkouts continue to use the download page.

The old installation remains in a sibling `.backup-*` directory for recovery; remove it manually after confirming the new version works. Installation requires a writable application location and space for both versions. Version 0.4.2 cannot install updates itself: the first upgrade to a version supporting this feature remains manual.

### First launch

Choose your interface language and translation provider in the setup wizard. For online translation, enter your provider credentials and run the test. For offline English ↔ Chinese, download the translation models and test them. Select an audio source, play a line of dialogue and check the level meter. Finish setup to load Whisper. Lite downloads the speech model on first use.

## Language support

| Language | Local Whisper recognition | Online translation | Local OPUS translation |
|---|---|---|---|
| Chinese (Mandarin, Simplified subtitles) | Supported | To/from the other four languages | English ↔ Chinese |
| English | Supported | To/from the other four languages | English ↔ Chinese |
| Japanese (Beta) | Supported (Beta) | To/from the other four languages | Not supported |
| Korean (Beta) | Supported (Beta) | To/from the other four languages | Not supported |
| Russian (Beta) | Supported (Beta) | To/from the other four languages | Not supported |

The five languages provide **20 directed online translation pairs**. Recognition runs locally with Whisper; translation uses your configured OpenAI-compatible provider/model or Google Cloud Translation Basic v2. Online mode sends recognized text to that provider, requires your own API key/service access and depends on its language support. It translates directly between the selected languages. Local OPUS remains **English ↔ Chinese only**; the other **18 directions require online translation**, with no silent provider fallback. English-only `.en` recognition models are restricted to English.

Japanese, Korean and Russian are **Beta languages**: missed words, mistranslations and delays remain possible, especially with short callouts, overlapping voices, noise or music. Language availability is not a guarantee of accuracy or latency. Bilingual human review, real-game/FPS and low-end hardware acceptance remain incomplete. Beta labels describe language maturity, independently of internal ASR strategy; no experimental strategy toggle is exposed. Further work will focus on accuracy, performance and subtitle stability, based on independent recordings.

Offline game glossary rules cover combat, movement, armor/healing, grenades, loot and teamwork, with guarded phrase composition and embedded normalization. Questions, quotations and unmatched contexts remain model-driven. English→Chinese explicitly selects Simplified Mandarin. See the [52-case development comparison](../evaluations/game-glossary.md); it is not a general quality benchmark.

## Audio sources and subtitles

VoxGo captures the current playback device by default. To capture just a game or Discord, start the app, then open **Settings → Speech → Translate only one application** and select it. Per-app capture requires Windows build 20348 or later. Capture pauses when the app exits. Select it again after restarting it.

The classic overlay opens by default and keeps a translation history and toolbar. For story dialogue, use the subtitle mode button or press **Ctrl+Alt+M** to switch to cinema subtitles. The translation is centered above a smaller original line. Hover over a visible subtitle to show the controls. Drag it into place and lock it. Hover again to unlock.

### System audio and routing
The app is designed to capture the audio that Windows is playing through your speakers, headphones, HDMI output, USB sound card, or virtual cable.

In the overlay settings, prefer devices labeled `[System Audio]` or `Loopback`, especially the one matching your current Windows playback device. Do not choose a normal microphone unless you intentionally want room audio; microphones usually cannot capture game voice playback directly.

If you only see microphones:
```bash
pip install PyAudioWPatch==0.2.12.8
```

You can also use VB-Cable as a fallback:
1. Download: <https://vb-audio.com/Cable/>
2. Set Windows default playback output to VB-Cable.
3. Select the matching VB-Cable capture/loopback device in the overlay.

NVIDIA GPU users can also try NVIDIA Broadcast / RTX Voice as a speech denoising and virtual-audio fallback:
1. Download NVIDIA Broadcast: <https://www.nvidia.com/en-us/geforce/broadcasting/broadcast-app/>
2. In NVIDIA Broadcast / RTX Voice, select the real microphone or speaker and enable the denoising effects you need.
3. If this app lists an NVIDIA Broadcast / RTX Voice virtual microphone or speaker, select it and test.

Note: NVIDIA Broadcast / RTX Voice is best for voice-chat denoising and virtual microphone/speaker workflows. For full game/system playback capture, prefer `[System Audio]` / `Loopback`, or use VB-Cable.

### Overlay Controls
- **Ctrl+Shift+T**: Show/hide overlay
- **Ctrl+Alt+C**: Clear translation history
- **Ctrl+Alt+M** — Switch between classic and cinema subtitles. Change the shortcut in Settings.
- **Ctrl+Alt+S**: Pause/resume translation
- **Drag overlay**: Move the overlay window
- **Overlay buttons**: Pause/resume translation, toggle compact mode, open the mobile QR code or settings, quit, or lock the overlay.
- **Paused state**: The overlay shows `PAUSED` with a highlighted border; narrow layouts keep the highlighted border and resume button.
- **Gear button**: Configure translation provider, test API Key, test audio device, enable debug mode, submit feedback, and adjust opacity, colors, and hotkeys

### Translation Direction
Choose the fixed recognition and translation direction directly in the overlay title bar:
- The left dropdown is the recognition language.
- The right dropdown is the translation target language.
- The middle button swaps the direction.
- VoxGo supports 20 online directions across five languages; source and target must differ. Japanese, Korean and Russian are Beta.
- Mixed Chinese/English terms are preserved where possible, but the recognition and translation direction follows the selected dropdowns.
- Offline translation remains English ↔ Chinese only. Choose and configure an online provider explicitly for the other 18 directions; unavailable routes show a notice.

### Status And Error Messages
Important user-facing messages are shown in the overlay, including:
- Startup progress and Whisper model loading
- Whisper model name, download source, downloaded size, total size, and percentage during the lite package's first model download
- Selected system-audio / Loopback device
- Audio capture startup or device enumeration errors
- Pause/resume, clear history, and hotkey events
- Translation API timeout, provider HTTP status code, and provider error message

### Debug And Feedback
The settings dialog can enable debug mode. The app writes latency information to `app.log`. Help & Feedback provides a diagnostic preview, manual copying and GitHub Issues. Community buttons appear only when valid invitation URLs are configured. Diagnostics exclude endpoints, keys, device names and local paths; custom model names are not shared. Actual debug logs differ from this template and should be checked for sensitive content before sharing.

### Mobile View

Starting with 0.7.1, mobile subtitles are off each time VoxGo opens. Use a trusted LAN because the service sends both languages unencrypted.

1. Connect both devices to the same network. Open the QR button on the overlay and select **Enable and show QR code**.
2. Scan the code to authorize one browser tab. The code expires in two minutes and works once. Keep it private. Opening the base URL alone does not grant access.
3. Reload or reconnect in that tab. Select **Add phone** to authorize another browser. Generating a new code invalidates the previous unused invitation.
4. Pausing translation stops new subtitle delivery. **Turn off and disconnect all** or exit VoxGo to revoke access. Pair again next time.

The default application log omits recognized text and translations. Earlier logs
remain unchanged. The queue prioritizes the three most recent waiting lines. In Fast mode with a single online request and no conversation history, a stalled line can be skipped once it is 10 seconds old, has received no text for 4 seconds, and a newer line has waited at least 1.5 seconds.

## Translation and configuration

### Network proxy

Choose a connection in the first-run wizard or under **Settings → Translation → Network proxy**.

- **Use system proxy** follows your system settings for the destination.
- **Manual HTTP proxy** connects through a running proxy. For a local proxy, enter `127.0.0.1` as the host. Enter the HTTP or mixed port shown in your proxy app separately, for example `7890`. Leave the protocol, port and API path out of the host field.
- **Direct connection** bypasses system proxies. Translation servers on loopback addresses always connect directly.

Keep the translation API endpoint unchanged and select **Test translation**. If the proxy is unreachable, check that it is running and that its port accepts HTTP. You can leave the proxy enabled when switching back to offline translation. If model files are missing, run the offline repair check and wait for test translations in both directions to succeed.

### Configure a translation API manually
Copy the example config first:
```bat
copy config.example.json config.json
```

Then edit `config.json`, or start the app and use the gear button in the overlay to choose a translation provider and enter its API Key.

The default provider is OpenAI-compatible:
```json
"translation": {
  "provider": "openai_compatible",
  "api_key": "YOUR_OPENAI_COMPATIBLE_API_KEY",
  "model": "tencent/Hunyuan-MT-7B",
  "endpoint": "https://api.siliconflow.cn/v1/chat/completions"
}
```

The default template uses SiliconFlow with `tencent/Hunyuan-MT-7B`, a free translation model. Register and create an API Key to use it. Availability and quota are subject to the provider's current policy.

Register/get API Key: <https://cloud.siliconflow.cn/i/iA6DF2nP>

Note: SiliconFlow account or quota access may require Alipay real-name or face verification, which may not be available to some users outside mainland China. If you cannot complete that verification, use Google Cloud Translation, DeepSeek, Qwen, GLM, or a local model service instead.

Common OpenAI-compatible examples:

| Provider | Compatible endpoint example | Model example |
|----------|-----------------------------|---------------|
| SiliconFlow | `https://api.siliconflow.cn/v1/chat/completions` | `tencent/Hunyuan-MT-7B` |
| DeepSeek | `https://api.deepseek.com/chat/completions` | `deepseek-v4-flash` |
| Qwen / Alibaba Model Studio | `https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions` | `qwen-plus` |
| GLM / Zhipu | `https://open.bigmodel.cn/api/paas/v4/chat/completions` | `glm-4.7` |
| Local model | `http://127.0.0.1:11434/v1/chat/completions` or `http://127.0.0.1:8000/v1/chat/completions` | Use your local model name |

VoxGo automatically requests non-thinking mode for selected endpoint and model combinations, including DeepSeek-V4.1-Flash, Qwen3.5-4B, Qwen3.5-35B-A3B and Xing4.1-Preview on SiliconFlow China. If the provider explicitly rejects the option, VoxGo retries the same model without it. The default Hunyuan model, local servers and unlisted combinations keep their existing requests. GLM-5.3-Flash requires reasoning, which can delay subtitles.

If your provider only gives you a `base_url` ending in `/v1`, you can enter that too. The app will append `/chat/completions` automatically. Real API keys are saved in local `user_settings.json`, which is ignored by Git.

You can also use Google Cloud Translation:
```json
"translation": {
  "provider": "google",
  "api_key": "YOUR_GOOGLE_CLOUD_TRANSLATION_API_KEY",
  "source_lang": "en",
  "target_lang": "zh"
}
```

The Google option uses the official **Cloud Translation API Basic v2**, not a generic Google API. Enable Cloud Translation API in your Google Cloud project, then create an API Key. In Google mode, the model name and compatible endpoint are not used; the settings dialog disables those fields.

Google Cloud Translation pricing and free quota are controlled by Google: <https://cloud.google.com/translate/pricing>

### Competitive game settings
For PUBG, APEX, Valorant, and similar real-time competitive games, prioritize frame time and response speed:

- Response Mode: `Fast / Game Performance`
- Recognition Device: `CPU`
- English Fast Path: enable Pure English environment only when teammate voice is almost entirely English

`Fast + Pure English` uses the English-only `base.en` model, which is usually faster than the multilingual `base` model for English game voice. The first enable downloads `base.en` on demand; even the Full package does not pre-bundle it. Keep Pure English off when the audio often contains Chinese or mixed-language speech, so the multilingual model can keep language detection active.

For developer performance benchmarks, skip the real audio device and inject a fixed file into the recognition pipeline with a 4-second speech + 3-second gap loop:
```bash
python main.py --benchmark-audio tests/assets/pubg_voice_30s.m4a
```

Optional knobs: `--benchmark-speech-seconds 4`, `--benchmark-gap-seconds 3`, and `--benchmark-duration-seconds 300`. WAV works directly; M4A/AAC requires PyAV, which is normally available through the faster-whisper install.

For labelled batch ASR comparisons across models, response modes, whole audio, live capture cuts, and the production speech pipeline, see [VoxGo ASR Benchmark](../asr_benchmark.md).

### Configuration reference
Edit `config.json` or use the overlay settings:

| Key | Description |
|-----|-------------|
| `app.setup_completed` | Whether the first-run wizard has been completed; saved to `user_settings.json` after setup |
| `debug.enabled` | Whether debug mode records the latest end-to-end latency |
| `whisper.model_size` | Whisper model size: tiny/base/small/medium |
| `whisper.fast_model_size` | Multilingual model used by Fast / Game Performance, default `base` |
| `whisper.pure_english_environment` | Pure English environment switch; uses an English-only model for faster English voice, useful for mostly-English PUBG/APEX/Valorant comms |
| `whisper.fast_english_model_size` | English-only model used by Fast + Pure English, default `base.en`; downloaded on first use |
| `whisper.device` | Recognition device, default `cpu` for Game Performance. Users can manually choose `cuda` for NVIDIA GPU / CUDA mode, or `auto` for GPU-first fallback behavior |
| `whisper.compute_type` | Compute precision, default `int8` on CPU. In CUDA mode, `auto` tries float16, int8_float16, then float32 before falling back to CPU; use int8_float16 as an experiment rather than the default |
| `whisper.cpu_threads` | CPU recognition threads, from 1 to 4. Defaults to 2. |
| `whisper.num_workers` | Whisper worker count, default 1; increasing it uses more memory |
| `whisper.model_download_source` | First-run Whisper model download source for lite packages: `modelscope` for ModelScope China source (default and recommended for mainland China), `huggingface` for the official Hugging Face Hub, or `custom_hf_endpoint` for a custom Hugging Face Endpoint |
| `whisper.model_download_endpoint` | Hugging Face-compatible endpoint used only when `model_download_source` is `custom_hf_endpoint`; ModelScope is not a Hugging Face endpoint and should not be entered here |
| `whisper.language` | Derived from source policy: `auto` for Japanese/Korean/Russian and normal English, `en` for Pure English, `zh` for Chinese. The selected source is stored separately in `translation.source_lang`; Beta is never part of the code |
| `whisper.prompt_profile` | Recognition prompt profile, default `none` to avoid Whisper hallucinating the prompt; optionally use `general` or `game` manually |
| `whisper.vad_filter` | faster-whisper internal VAD, disabled by default to avoid double-cutting speech |
| `overlay.text_color` | Overlay text color |
| `overlay.bg_color` | Overlay background color, default dark gray `#20242A` |
| `overlay.bg_opacity` | Overlay background opacity, default 0.82 and adjustable in settings |
| `audio.latency_mode` | Response mode: `fast` (default Game Performance), `balanced`, `accurate`, or `custom`; also available from the gear settings |
| `audio.sample_rate` | Audio sample rate |
| `audio.chunk_duration_ms` | Audio block length in custom mode, balanced default 200ms; smaller is faster but can split speech more aggressively |
| `audio.silence_threshold` | Static fallback speech threshold in dBFS; default -40, avoid values above -20 for real voice chat |
| `audio.speech_threshold_blocks` | Consecutive speech blocks required before speech starts in custom mode, balanced default 2 |
| `audio.silence_limit_blocks` | Consecutive silent blocks required before segment flush in custom mode, balanced default 3 |
| `audio.speech_idle_timeout_ms` | Active segment flush when speech is buffered but no new audio frames arrive, balanced default 450ms |
| `audio.pre_roll_ms` | Audio kept before speech triggers, balanced default 450ms |
| `audio.soft_silence_margin_db` | Treat the tail as silence after it drops this many dB below the segment peak, default 10 |
| `audio.soft_silence_gate_margin_db` | Treat audio close to the speech gate as tail silence, default 5 |
| `audio.noise_calibration_seconds` | Seconds of startup background-audio calibration, default 2 |
| `audio.noise_margin_db` | Dynamic threshold margin above the measured noise floor, default 7 dB |
| `audio.max_speech_seconds` | Maximum seconds before forced splitting during continuous sound, balanced default 4.5s |
| `audio.min_segment_seconds` | Drop segments before recognition when active voice is shorter than this, balanced default 0.35s; set 0 to disable |
| `audio.audio_queue_max_blocks` | Raw audio queue limit, default 5; old audio is dropped when full to avoid buildup while paused or busy |
| `audio.min_segment_peak_margin_db` | Require the segment peak to exceed the current speech gate by this many dB before recognition, balanced default 1.5; set 0 to disable |
| `translation.provider` | Translation provider: `openai_compatible`, `google` or `local` |
| `translation.api_key` | API Key for the selected provider; use a Google Cloud Translation API Key in Google mode |
| `translation.model` | OpenAI-compatible model name, default `tencent/Hunyuan-MT-7B`; unused in Google mode |
| `translation.endpoint` | OpenAI-compatible endpoint or `/v1` base URL; unused in Google mode |
| `translation.incremental_subtitles` | Enabled by default. Fast mode can preview partial translations with an ellipsis on the desktop overlay when using V1 with Hunyuan-MT-7B or Qwen3-30B-A3B-Instruct-2507 at the default SiliconFlow endpoint. History, copying and mobile subtitles use only finished translations. Set to `false` to disable previews |
| `translation.max_tokens` | Defaults to 512. Legacy 80 migrates to 512. Compatible providers receive `max_completion_tokens` first, falling back to `max_tokens` on explicit rejection. An exhausted default budget with empty output or reasoning can trigger one retry at 1024 |
| `translation.temperature` | Retained for compatibility. OpenAI-compatible requests omit it and use the provider's sampling defaults |
| `translation.source_lang` | Fixed recognition language saved from the left title-bar dropdown; codes `en` / `zh` / `ja` / `ko` / `ru` (Beta is a display label, not part of the code) |
| `translation.target_lang` | Fixed translation target saved from the right title-bar dropdown; codes `en` / `zh` / `ja` / `ko` / `ru` (Beta is a display label, not part of the code) |
| `translation.context_messages` | Defaults to 0 and stays at 0 in Fast mode. A positive value resends up to this many completed source and translation pairs from the current session and direction to the compatible endpoint. Pausing or changing routes clears history |
| `translation.subtitle_prompt` | OpenAI-compatible endpoints only. Defaults to `v1`. Optional `v2` specifies one direction in the system message. Whisper, Google and local translation are unaffected |
| `translation.timeout_seconds` | Total time from speech end through queuing and retries, default 12 seconds |
| `translation.max_concurrent_requests` | Fast mode defaults to 1. With streaming previews, V1 and Hunyuan-MT-7B or Qwen3-30B-A3B-Instruct-2507 on the default SiliconFlow endpoint, Settings → Translation can allow two simultaneous subtitles. Ultra-low impact stays at 1 |

## Troubleshooting

If subtitles are missing, open **Settings → Help & Feedback → Automatic diagnostics**. Play a clear line of dialogue in the selected app, then follow the result to check your audio source, models or translation provider.

### Cannot Capture Audio
- Choose `[System Audio]` / `Loopback`, not a normal microphone.
- First click "Test Audio" in the wizard or gear settings, play game/Discord/video sound, and check whether the level bar moves.
- Run `python diagnostics/list_devices.py` and confirm that system-audio devices are visible.
- Make sure the game sound is playing through the same speaker/headphone device you selected.
- If you use Bluetooth, HDMI, or a USB sound card, choose the matching system-audio/loopback item.
- Re-run `install.bat` or install `PyAudioWPatch==0.2.12.8`.
- Try VB-Cable if your device driver does not expose loopback capture.
- NVIDIA GPU users can try NVIDIA Broadcast / RTX Voice virtual devices, but full game/system playback capture should still prefer `[System Audio]` / `Loopback`.
- Try running as administrator.

### Translation Fails
- Check the overlay message for API status code and provider error details.
- Use "Test API Key" in the wizard or gear settings to verify the Key, model, and endpoint before entering a game.
- Confirm API Key, model name, and endpoint in the gear settings.
- If using a local model, make sure the endpoint is reachable and compatible with Chat Completions.
- Increase `translation.timeout_seconds` if the provider is slow.

### Recognition Is Inaccurate
- Real voice chat is often quieter than normalized video audio; keep `audio.silence_threshold` around -40.
- Keep the room/game relatively quiet for the first 2 seconds so the app can calibrate the background noise floor.
- Increase `whisper.model_size`.
- Keep `whisper.prompt_profile=none` by default; if phrases from the prompt appear in the transcript, do not enable long Whisper prompts.
- Keep `whisper.vad_filter=false` if beginnings or endings of sentences are being clipped.
- Lower background music volume.
- Ensure the selected audio device is the one actually playing game voice.
- If accents, long sentences, livestreams, meetings, or slower games matter more than speed, choose Accurate response mode in the gear settings.

### Startup Says cublas64_12.dll Is Missing
- This means the CUDA/cuBLAS runtime is missing; it is not a translation API problem.
- Lite and Full do not bundle CUDA DLLs and do not download them at startup; Full-CUDA / GPU bundles them.
- When you select `NVIDIA GPU / CUDA`, VoxGo detects the GPU first. AMD/Intel GPUs are not supported for this CUDA path and will keep the previous device.
- On NVIDIA machines, Lite/Full can download the CUDA runtime on demand. Restart VoxGo after the download completes; if it fails, the app explains why and falls back to CPU.

### Lite Package Model Download Is Slow Or Fails
- The overlay shows the Whisper model, repository, download source, downloaded size, total size, and percentage.
- Download failures show the concrete network error and are also written to `app.log` and `crash_report.txt` in the app folder.
- The default source is ModelScope and downloads the required `Systran/faster-whisper-small` / `Systran/faster-whisper-base` files from `modelscope.cn`.
- Enabling Pure English downloads `Systran/faster-whisper-base.en` or the configured English-only model on demand.
- `hf-mirror.com` currently redirects back to `huggingface.co`, so it is unreliable when the user's network cannot reach Hugging Face. If you still want to try it, enter it only as a custom Hugging Face Endpoint.
- If ModelScope or a custom source still fails, switch to the official Hugging Face source and restart, or use the full package.
- The full package already includes the Whisper small and base multilingual models, so the default Game Performance profile does not need the first-run multilingual model download; English-only models still download on demand.

### Translation Latency Is High
- Enable debug mode in the gear settings, reproduce once, then use "Submit Feedback" to copy the latest latency data.
- Fast / Game Performance uses CPU int8, a base-level model, one worker and one translation request at a time by default. Switching back to CPU selects Fast and 2 threads. Choose 1–4 threads in Settings → Speech. The classic overlay and cinema subtitles share this setting.
- Help & Feedback shows translation queue time and time to first text for the latest streamed subtitle. If queue time is high, try “Translate up to two subtitles at once”. Time to first text includes network and provider delays. Parallel requests can finish out of order and may be slower under load.
- Choosing an NVIDIA GPU or automatically detecting CUDA selects Balanced. Fast and CPU thread controls are disabled with an explanation. When auto detection uses CPU, you can adjust the thread count.
- If voice is almost entirely English, enable Pure English to use `base.en`, which is usually faster than multilingual `base`; the model downloads on first use.
- Check network connectivity and provider speed.
- Lower `whisper.model_size` to speed up recognition.
- Use a local translation model if you already have one deployed.

### Mobile troubleshooting
- Allow port `8765` through Windows Firewall.
- Keep the phone and PC on the same LAN.
- If the phone shows 502, first open `http://127.0.0.1:8765/mobile` on the PC. If that works, check the phone URL, proxy, or firewall.
- If prompted to pair, generate a new QR code on the desktop and scan it.

## Performance

These are influencing factors, not fixed latency or game FPS guarantees. Debug mode shows actual stage timings.

| Stage | Main factors |
|---|---|
| Capture and segmentation | Pauses, continuous speech, response mode and audio device |
| Local Whisper recognition | CPU/GPU, model size, audio duration and competition with the game |
| Online translation | Queueing, network, provider/model response and timeouts |
| Subtitle updates | Completion of earlier stages and UI scheduling |

## Scope
This tool captures Windows system playback audio. It is not hard-coded for specific games and should not claim individual game compatibility without testing. If the game voice is audible through the selected playback device and Windows exposes a matching system-audio/loopback capture device, it can usually be tried.

Some games, anti-cheat systems, exclusive audio mode, remote streaming tools, DRM protection, or special sound drivers may block capture. Use another output device, disable exclusive mode, or route audio through VB-Cable when needed.

## Run from source

From the repository root, double-click `install.bat` to install dependencies, then `run.bat` to launch. You can also run these commands in a terminal.

```powershell
python -m pip install -r requirements.txt
python main.py
```

### Project layout
```text
VoxGo_game_voice_trans/
├── main.py               # Launcher
├── voxgo/                # Application package
│   ├── app.py            # VoxGoApp lifecycle coordinator
│   ├── config/           # Config schema, loading, migration, and presets
│   ├── audio/            # Audio capture, devices, and segmentation
│   ├── asr/              # Whisper recognition and model download
│   ├── translation/      # Translation providers and prompts
│   ├── runtime/          # Runtime events and work items
│   ├── ui/               # Overlay, settings, tray, QR, and dialogs
│   ├── mobile/           # Mobile server and static assets
│   └── update/           # Update checker
├── tests/                # Lightweight automated tests
├── diagnostics/          # Manual troubleshooting scripts
├── config.example.json   # Configuration template
├── config.json           # Local config, ignored by Git
├── requirements.txt      # Python dependencies
├── install.bat           # Windows installer script
├── run.bat               # Windows launcher
├── assets/voxgo.ico      # Windows desktop/installer icon
├── docs/                 # Website and brand assets
├── README.md             # Chinese documentation
└── README_EN.md          # English documentation
```

Run automated tests with:
```bash
python -m unittest discover -s tests
```

Manual troubleshooting scripts live in `diagnostics/`, including import checks, translation API checks, and mobile QR generation. Scripts that call real APIs read the local `config.json` and are not part of normal startup or packaging.

## Usage Statistics and Privacy

Source runs and third-party packages send Basic statistics through a separate community endpoint. The dashboard groups these reports under unknown builds. Full statistics follow the same consent settings.

Basic statistics are always enabled to count Daily Active Installations using identifiers that are not linked across UTC dates. They include version, package edition, same-day first-run status, setup completion, and the Full statistics state and source. These are installation counts, not unique people or cross-day retention. The receiving service sees the network IP but does not store it in D1.

Optional Full usage and stability statistics can be disabled in Settings. New installations default to checked in the setup wizard and start Full only after completion; upgrades preserve historical allowed, denied or unknown choices. Disabling Full does not disable Basic. Neither channel uploads audio, recognized text, translations, API keys, hardware identifiers, file paths, crash stacks or error messages.

## Demo image credits

The README shows Windows captures of [cinema subtitles](screens/cinema.png) and the [classic overlay](screens/classic.png) on the same gameplay still. Both use the same sample dialogue.

The background shows the Silent Siege map in Xonotic. Screenshot by greewrfdsfsf, game artwork credited to Justin and kuniu the frogg. The demo crops the screenshot and adds the VoxGo overlay, mode name and language direction. The source image is licensed under GPL-2.0-or-later and the composites under GPL-3.0. [Original image and license](https://commons.wikimedia.org/wiki/File:Xonotic_Game_Play_-_Silent_Siege.jpg) · [GPL-3.0](../../LICENSE)
