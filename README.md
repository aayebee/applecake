# YouTube Video Transcriber

A Python-based tool to download YouTube videos and generate accurate transcripts using OpenAI's Whisper model.

## Features

- 📥 Download videos from YouTube using yt-dlp
- 🎵 Extract audio tracks to MP3 format
- 🎙️ Transcribe audio using OpenAI Whisper
- 📝 Save transcripts as searchable text files
- 🧹 Automatic cleanup of temporary files
- ⚙️ Configurable video quality and Whisper model

## Project Structure

```
youtube-transcriber/
├── youtube_transcriber.py       # Main tool
├── config.json                   # Video IDs & settings
├── requirements.txt              # Python dependencies
├── README.md                      # Documentation
├── transcripts/                   # Output folder
│   ├── videos/
│   ├── audio/
│   └── transcripts/
└── .gitignore
```

## Prerequisites

- Python 3.8+
- ffmpeg

## Installation

### 1. Clone or Download Project

```bash
git clone <repository-url>
cd youtube-transcriber
```

### 2. Create Virtual Environment

```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 3. Install Python Dependencies

```bash
pip install -r requirements.txt
```

### 4. Install ffmpeg

**macOS:**
```bash
brew install ffmpeg
```

**Linux (Ubuntu/Debian):**
```bash
sudo apt-get install ffmpeg
```

**Windows:**
Download from [ffmpeg.org](https://ffmpeg.org/download.html) and add to PATH.

## Configuration

Edit `config.json` to configure your videos and settings:

```json
{
  "channel_name": "In-Toone",
  "videos": [
    {
      "id": "cYQthIktNtw",
      "title": "Adventure Time's Trippiest Episodes"
    }
  ],
  "whisper_model": "base",
  "video_quality": "360",
  "output_dir": "./transcripts"
}
```

### Configuration Options

- **channel_name**: Name of the YouTube channel (for reference)
- **videos**: Array of video objects with `id` and `title`
- **whisper_model**: Whisper model size (`tiny`, `base`, `small`, `medium`, `large`)
- **video_quality**: Max video height (e.g., `360`, `480`, `720`, `1080`)
- **output_dir**: Directory for output files

### Whisper Model Sizes

| Model  | Parameters | Speed | Accuracy | VRAM |
|--------|------------|-------|----------|------|
| tiny   | 39M        | ~32x  | Lower    | ~1GB |
| base   | 74M        | ~16x  | Good     | ~1GB |
| small  | 244M       | ~6x   | Better   | ~2GB |
| medium | 769M       | ~2x   | Great    | ~5GB |
| large  | 1550M      | 1x    | Best     | ~10GB|

## Usage

Run the transcriber:

```bash
python youtube_transcriber.py
```

The script will:
1. Download each video from YouTube
2. Extract audio to MP3
3. Transcribe using Whisper
4. Save transcript as `.txt` file
5. Clean up temporary files

## Output

Transcripts are saved in `./transcripts/transcripts/`:

```
transcripts/
├── videos/                          (auto-deleted after processing)
├── audio/                           (auto-deleted after processing)
└── transcripts/
    ├── cYQthIktNtw.txt
    ├── 7WyHrEkkEMA.txt
    └── ...
```

## Example Output

```
Processing 15 videos...

============================================================

[1/15]
[Processing] Adventure Time's Trippiest Episodes
  → Downloading...
  ✓ Downloaded: 45.23 MB
  → Extracting audio...
  ✓ Audio extracted: 12.45 MB
  ✓ Transcribing...
  ✓ Transcript saved: 45,231 characters
  Status: success

[2/15]
...

============================================================
COMPLETE!
============================================================
Total processed: 15
Successful: 15 ✓
Failed: 0 ✗

Transcripts saved in: ./transcripts/transcripts
============================================================
```

## Advantages of Local vs Cloud

| Feature | Local Machine | Colab |
|---------|---------------|-------|
| Video Download | ✓ Works perfectly | ✗ YouTube blocks |
| Speed | Fast | Slower |
| Storage | Unlimited | 12.5 GB limit |
| GPU | Use your GPU | Free T4 GPU |
| Privacy | 100% local | On Google servers |
| Cost | One-time setup | Free |

## Troubleshooting

### yt-dlp fails to download
- Update yt-dlp: `pip install --upgrade yt-dlp`
- Check internet connection
- Verify video ID is correct

### ffmpeg not found
- Ensure ffmpeg is installed and in PATH
- Test: `ffmpeg -version`

### Whisper transcription slow
- Use smaller model (`tiny` or `base`)
- Enable GPU acceleration (requires CUDA)

### Out of memory
- Use smaller Whisper model
- Process fewer videos at once
- Close other applications

## License

MIT License

## Credits

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) - YouTube downloader
- [OpenAI Whisper](https://github.com/openai/whisper) - Speech recognition
- [ffmpeg](https://ffmpeg.org/) - Audio/video processing
