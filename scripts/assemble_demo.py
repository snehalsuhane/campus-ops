"""Assemble the four-slide CampusOps demo; optionally add a supplied MP3 narration."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'deliverables' / 'demo'
RAW = OUT / 'campusops-browser-raw.webm'
TARGET_SECONDS = 350
SLIDE_SECONDS = 12
BROWSER_SECONDS = TARGET_SECONDS - 4 * SLIDE_SECONDS


def run(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)


def duration(path):
    raw = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                   '-of', 'json', str(path)])
    return float(json.loads(raw)['format']['duration'])


def assemble():
    if not RAW.exists():
        raise SystemExit('Record the browser walkthrough first: scripts/record_demo.py')
    parts = []
    for i in range(1, 5):
        source = OUT / f'slide-{i}.png'
        target = OUT / f'.part-slide-{i}.mp4'
        run('ffmpeg', '-y', '-loglevel', 'error', '-loop', '1', '-framerate', '25',
            '-t', str(SLIDE_SECONDS), '-i', str(source), '-vf', 'scale=1280:720,format=yuv420p',
            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-an', str(target))
        parts.append(target)
    factor = BROWSER_SECONDS / duration(RAW)
    browser_part = OUT / '.part-browser.mp4'
    run('ffmpeg', '-y', '-loglevel', 'error', '-i', str(RAW),
        '-vf', f'setpts={factor:.8f}*(PTS-STARTPTS),fps=25,scale=1280:720,format=yuv420p',
        '-t', str(BROWSER_SECONDS), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
        '-an', str(browser_part))
    parts.append(browser_part)
    concat = OUT / '.concat.txt'
    silent = OUT / 'campusops-demo-silent.mp4'
    try:
        concat.write_text(''.join(f"file '{p.name}'\n" for p in parts))
        run('ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', str(concat),
            '-c', 'copy', '-movflags', '+faststart', str(silent))
    finally:
        concat.unlink(missing_ok=True)
        for part in parts:
            part.unlink(missing_ok=True)
    seconds = duration(silent)
    if seconds > 360:
        raise SystemExit(f'Demo exceeds six minutes: {seconds:.2f}s')
    print(f'{silent} ({seconds:.2f}s)')
    return silent, seconds


def add_audio(silent, seconds, audio):
    final = OUT / 'campusops-demo-final.mp4'
    run('ffmpeg', '-y', '-loglevel', 'error', '-i', str(silent), '-i', str(audio),
        '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
        '-af', 'apad', '-t', f'{seconds:.3f}', '-movflags', '+faststart', str(final))
    print(final)


if __name__ == '__main__':
    if len(sys.argv) > 1 and not RAW.exists() and (OUT / 'campusops-demo-silent.mp4').exists():
        silent = OUT / 'campusops-demo-silent.mp4'
        seconds = duration(silent)
    else:
        silent, seconds = assemble()
    if len(sys.argv) > 1:
        add_audio(silent, seconds, Path(sys.argv[1]).resolve())
