## Path B — Record the YouTube audio on Windows 11, then transcribe it accurately

### Step 1: Record the audio (free) using Audacity loopback

This records **exactly what your computer is playing** (YouTube audio), without using your microphone.

**What you need:** Audacity (free)

**How to record YouTube audio:**

1. Open **Audacity**.
2. Set **Audio Host** to **Windows WASAPI**.
3. Set the **Recording Device** to your playback device with **“(loopback)”** at the end
    (example: **“Speakers (loopback)”**). 
4. Press **Record** in Audacity.
5. Play the YouTube video (start from where you want the transcript).
6. When finished, press **Stop**.
7. Export the recording:
   - **File → Export** → export as **WAV** (best quality) or **MP3** (smaller file)

**Quick troubleshooting (common on Windows 11):**

- If you don’t see a “(loopback)” option, double-check you’re on **Windows WASAPI** host. 
- If it still won’t record, Windows privacy permissions can block audio apps; ensure Audacity is allowed in your microphone/audio permissions (Windows treats some capture paths as “mic access”). (This is a common cause reported by Audacity users.) 

------

### Step 2: Transcribe the audio to text (two good options)

#### Option 1 (very accurate, runs on your PC): Buzz (Whisper-based)

**Buzz** is a desktop app powered by OpenAI’s Whisper model and is designed for offline transcription. 

**Process:**

1. Open **Buzz**.
2. Import your exported **WAV/MP3** file.
3. Set the **language** (important for accuracy).
4. Choose a larger model if offered (usually more accurate, slower).
5. Transcribe, then export to **TXT** / **SRT** / etc.

Why this option: strong accuracy, works even when YouTube has no transcript.

#### Option 2 (easy, Microsoft 365): Word on the web “Transcribe”

If you have Microsoft 365, Word can transcribe uploaded audio files:

1. Open **Word on the web**
2. Go to **Home → Dictate dropdown → Transcribe**
3. Choose **Upload audio**
4. Upload your file (**.wav, .mp4, .m4a, .mp3** supported) 

------

## Accuracy tips (small changes that make a big difference)

- Record at **normal speed (1.0x)** (fast playback can reduce accuracy).
- Make sure the video’s **volume is clear and not distorted** (avoid clipping).
- If multiple speakers overlap, any tool will struggle—plan to do a quick manual cleanup pass.