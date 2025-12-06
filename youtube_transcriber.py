#!/usr/bin/env python3
"""
YouTube Video Downloader & Transcriber
Uses: yt-dlp, ffmpeg, OpenAI Whisper
"""

import os
import json
import subprocess
import whisper
from pathlib import Path
from typing import List, Dict, Optional
import sys

class YouTubeTranscriber:
    def __init__(self, config_path: str = "config.json"):
        # Load config
        with open(config_path, 'r') as f:
            self.config = json.load(f)

        self.output_dir = Path(self.config.get("output_dir", "./transcripts"))
        self.videos_dir = self.output_dir / "videos"
        self.audio_dir = self.output_dir / "audio"
        self.transcripts_dir = self.output_dir / "transcripts"

        # Create directories
        for d in [self.videos_dir, self.audio_dir, self.transcripts_dir]:
            d.mkdir(parents=True, exist_ok=True)

        print("Loading Whisper model...")
        self.model = whisper.load_model(self.config.get("whisper_model", "base"))
        print("✓ Model loaded!\n")

    def download_video(self, video_id: str) -> Optional[str]:
        """Download video from YouTube"""
        url = f"https://www.youtube.com/watch?v={video_id}"
        output_path = self.videos_dir / f"{video_id}.mp4"

        quality = self.config.get("video_quality", "360")

        cmd = [
            "yt-dlp",
            "-f", f"best[height<={quality}]",
            "-o", str(output_path),
            url
        ]

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if result.returncode == 0 and output_path.exists():
                size_mb = output_path.stat().st_size / (1024*1024)
                print(f"  ✓ Downloaded: {size_mb:.2f} MB")
                return str(output_path)
            else:
                print(f"  ✗ Download failed")
                return None
        except subprocess.TimeoutExpired:
            print(f"  ✗ Download timeout")
            return None
        except Exception as e:
            print(f"  ✗ Error: {str(e)}")
            return None

    def extract_audio(self, video_path: str, video_id: str) -> Optional[str]:
        """Extract audio to MP3"""
        audio_path = self.audio_dir / f"{video_id}.mp3"

        cmd = [
            "ffmpeg",
            "-i", video_path,
            "-q:a", "9",
            "-n",
            str(audio_path)
        ]

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if result.returncode == 0 and audio_path.exists():
                size_mb = audio_path.stat().st_size / (1024*1024)
                print(f"  ✓ Audio extracted: {size_mb:.2f} MB")
                return str(audio_path)
            else:
                print(f"  ✗ Audio extraction failed")
                return None
        except Exception as e:
            print(f"  ✗ Error: {str(e)}")
            return None

    def transcribe(self, audio_path: str, video_id: str) -> Optional[str]:
        """Transcribe audio using Whisper"""
        try:
            print(f"  ✓ Transcribing...")
            result = self.model.transcribe(audio_path, language="en")
            full_text = " ".join([seg["text"] for seg in result["segments"]])

            # Save transcript
            transcript_path = self.transcripts_dir / f"{video_id}.txt"
            with open(transcript_path, "w", encoding="utf-8") as f:
                f.write(full_text)

            char_count = len(full_text)
            print(f"  ✓ Transcript saved: {char_count:,} characters")
            return full_text
        except Exception as e:
            print(f"  ✗ Transcription error: {str(e)}")
            return None

    def cleanup(self, video_path: str, audio_path: str):
        """Delete temporary files"""
        try:
            if os.path.exists(video_path):
                os.remove(video_path)
            if os.path.exists(audio_path):
                os.remove(audio_path)
        except:
            pass

    def process_video(self, video_id: str, title: str = "") -> Dict:
        """Complete pipeline"""
        result = {
            "video_id": video_id,
            "title": title,
            "status": "pending",
            "transcript": None
        }

        print(f"\n[Processing] {title or video_id}")
        print(f"  → Downloading...")

        video_path = self.download_video(video_id)
        if not video_path:
            result["status"] = "failed_download"
            return result

        print(f"  → Extracting audio...")
        audio_path = self.extract_audio(video_path, video_id)
        if not audio_path:
            result["status"] = "failed_audio"
            self.cleanup(video_path, "")
            return result

        transcript = self.transcribe(audio_path, video_id)
        if transcript:
            result["status"] = "success"
            result["transcript"] = transcript
        else:
            result["status"] = "failed_transcription"

        self.cleanup(video_path, audio_path)
        return result

    def process_channel(self) -> List[Dict]:
        """Process all videos from config"""
        videos = self.config.get("videos", [])
        results = []

        print(f"Processing {len(videos)} videos...\n")
        print("=" * 60)

        for i, video in enumerate(videos, 1):
            vid_id = video.get("id")
            title = video.get("title", "")
            print(f"\n[{i}/{len(videos)}]")

            result = self.process_video(vid_id, title)
            results.append(result)
            print(f"  Status: {result['status']}")

        print("\n" + "=" * 60)
        return results

    def print_summary(self, results: List[Dict]):
        """Print final summary"""
        success = sum(1 for r in results if r["status"] == "success")
        failed = len(results) - success

        print(f"\n{'='*60}")
        print(f"COMPLETE!")
        print(f"{'='*60}")
        print(f"Total processed: {len(results)}")
        print(f"Successful: {success} ✓")
        print(f"Failed: {failed} ✗")
        print(f"\nTranscripts saved in: {self.transcripts_dir}")
        print(f"{'='*60}\n")

def main():
    try:
        transcriber = YouTubeTranscriber()
        results = transcriber.process_channel()
        transcriber.print_summary(results)
    except KeyboardInterrupt:
        print("\n\nInterrupted by user.")
        sys.exit(0)
    except Exception as e:
        print(f"\nError: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    main()
