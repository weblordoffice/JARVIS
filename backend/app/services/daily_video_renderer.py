"""Zero-Cost Automated HD MP4 Video Generator (Pillow Story Slides + Neural Voiceover + FFmpeg)."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.core.db import store
from app.services.voice_engine import ALLOWED_TTS_VOICES, synthesize_realtime_human_audio

_LOG = logging.getLogger(__name__)

_BACKEND_DIR = Path(__file__).resolve().parents[2]
GENERATED_VIDEOS_DIR = _BACKEND_DIR / "data" / "generated_videos"

VIDEO_ASPECT_FORMATS: dict[str, tuple[int, int]] = {
    "portrait": (1080, 1920),  # 9:16 Instagram Reels / YouTube Shorts
    "square": (1080, 1080),  # 1:1 LinkedIn / Feed
}

VIDEO_THEMES: dict[str, dict[str, Any]] = {
    "saffron_royal": {
        "label": "Saffron & Royal Navy (Gita Classic)",
        "bg_top": (15, 23, 52),
        "bg_bottom": (42, 24, 16),
        "card_bg": (255, 251, 243),
        "card_border": (217, 119, 6),
        "accent": (217, 119, 6),
        "accent_soft": (254, 243, 199),
        "accent_text": (146, 64, 14),
        "heading_fg": (15, 23, 42),
        "body_fg": (51, 65, 85),
        "footer_fg": (253, 230, 138),
    },
    "corporate_blue": {
        "label": "Wesal Executive Navy (Consulting)",
        "bg_top": (9, 27, 68),
        "bg_bottom": (15, 58, 122),
        "card_bg": (255, 255, 255),
        "card_border": (37, 99, 235),
        "accent": (37, 99, 235),
        "accent_soft": (219, 234, 254),
        "accent_text": (30, 64, 175),
        "heading_fg": (15, 23, 42),
        "body_fg": (51, 65, 85),
        "footer_fg": (191, 219, 254),
    },
    "emerald_calm": {
        "label": "Calm Lotus Emerald (Wealth & Wisdom)",
        "bg_top": (6, 44, 38),
        "bg_bottom": (15, 34, 48),
        "card_bg": (250, 253, 251),
        "card_border": (5, 150, 105),
        "accent": (5, 150, 105),
        "accent_soft": (209, 250, 229),
        "accent_text": (6, 95, 70),
        "heading_fg": (15, 23, 42),
        "body_fg": (51, 65, 85),
        "footer_fg": (167, 243, 208),
    },
}

_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\Nirmala.ttc",
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
_BOLD_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\NirmalaB.ttf",
    r"C:\Windows\Fonts\Nirmala.ttc",
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)


def resolve_ffmpeg_bin() -> str:
    """Locate ffmpeg executable on PATH or standard Windows install path."""
    env_bin = os.getenv("FFMPEG_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return env_bin
    on_path = shutil.which("ffmpeg")
    if on_path:
        return on_path
    win_default = Path(r"C:\ffmpeg\ffmpeg-7.1.1-essentials_build\bin\ffmpeg.exe")
    if win_default.is_file():
        return str(win_default)
    win_alt = Path(r"C:\ffmpeg\bin\ffmpeg.exe")
    if win_alt.is_file():
        return str(win_alt)
    raise RuntimeError("FFmpeg is not installed on the server. Install FFmpeg to enable MP4 video rendering.")


def resolve_ffprobe_bin(ffmpeg_bin: str) -> str:
    ffp = str(Path(ffmpeg_bin).with_name("ffprobe.exe" if ffmpeg_bin.lower().endswith(".exe") else "ffprobe"))
    if Path(ffp).is_file():
        return ffp
    return shutil.which("ffprobe") or ""


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    pool = _BOLD_FONT_CANDIDATES if bold else _FONT_CANDIDATES
    for cand in pool:
        try:
            if Path(cand).is_file():
                # index=1 on Nirmala.ttc is Semibold/Bold when available
                idx = 1 if (bold and cand.lower().endswith("nirmala.ttc")) else 0
                return ImageFont.truetype(cand, size=size, index=idx)
        except Exception as exc:
            _LOG.debug("Font candidate %s skipped: %s", cand, exc)
            continue
    return ImageFont.load_default()


def _safe_video_id(video_id: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "", str(video_id or "").strip())[:48]
    if not clean:
        raise ValueError("Invalid video ID.")
    return clean


def get_rendered_video_path(company_id: int, video_id: str) -> Path:
    cid = int(company_id)
    vid = _safe_video_id(video_id)
    base_dir = (GENERATED_VIDEOS_DIR / str(cid)).resolve()
    target = (base_dir / f"{vid}.mp4").resolve()
    if base_dir not in target.parents:
        raise ValueError("Invalid video storage path.")
    return target


def remove_rendered_video_file(company_id: int, video_id: str) -> None:
    try:
        path = get_rendered_video_path(company_id, video_id)
        if path.is_file():
            path.unlink()
    except Exception as exc:
        _LOG.debug("Could not unlink rendered video file: %s", exc)


def _strip_for_canvas(text: str) -> str:
    # Remove variation selectors / awkward glyphs that bitmap fonts render as boxes
    cleaned = re.sub(r"[\u200d\ufe0f\U00010000-\U0010ffff]", "", str(text or ""))
    return re.sub(r"\s+", " ", cleaned).strip()


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int) -> list[str]:
    clean = _strip_for_canvas(text)
    if not clean:
        return []
    words = clean.split(" ")
    lines: list[str] = []
    cur = ""
    for w in words:
        test = f"{cur} {w}".strip()
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_width or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _paint_gradient(
    width: int, height: int, top_rgb: tuple[int, int, int], bot_rgb: tuple[int, int, int]
) -> Image.Image:
    grad = Image.new("RGB", (1, height))
    px = grad.load()
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(top_rgb[0] + (bot_rgb[0] - top_rgb[0]) * t)
        g = int(top_rgb[1] + (bot_rgb[1] - top_rgb[1]) * t)
        b = int(top_rgb[2] + (bot_rgb[2] - top_rgb[2]) * t)
        px[0, y] = (r, g, b)
    return grad.resize((width, height), Image.Resampling.BILINEAR)


def _render_slide_png(
    *,
    out_path: Path,
    width: int,
    height: int,
    palette: dict[str, Any],
    org_name: str,
    header_kicker: str,
    step_num: int,
    total_steps: int,
    step_badge: str,
    headline: str,
    body_text: str,
    sub_note: str = "",
) -> None:
    """Render one crisp branded vertical or square slide PNG at oversampled canvas size for smooth camera motion."""
    img = _paint_gradient(width, height, palette["bg_top"], palette["bg_bottom"])
    draw = ImageDraw.Draw(img, "RGBA")

    # Ambient luminous radial studio glows (Reels / Shorts depth)
    glow_r = int(width * 0.45)
    draw.ellipse(
        [width - glow_r, -int(glow_r * 0.35), width + glow_r // 2, int(glow_r * 1.15)], fill=(*palette["accent"], 36)
    )
    draw.ellipse(
        [-int(glow_r * 0.4), height - glow_r, int(glow_r * 0.9), height + int(glow_r * 0.3)], fill=(255, 255, 255, 18)
    )

    pad_x = int(width * 0.085)
    is_portrait = height > width
    top_y = int(height * (0.095 if is_portrait else 0.08))
    card_top = int(height * (0.195 if is_portrait else 0.185))
    card_bot = int(height * (0.835 if is_portrait else 0.84))

    f_kicker = _load_font(28 if is_portrait else 24, bold=True)
    f_pill = _load_font(26 if is_portrait else 22, bold=True)
    f_head = _load_font(48 if is_portrait else 38, bold=True)
    f_body = _load_font(42 if is_portrait else 33, bold=False)
    f_sub = _load_font(29 if is_portrait else 24, bold=False)
    f_footer = _load_font(28 if is_portrait else 23, bold=True)

    # Top kicker bar & step dots
    draw.text((pad_x, top_y), _strip_for_canvas(header_kicker).upper(), font=f_kicker, fill=palette["footer_fg"])
    seg_w = int((width - pad_x * 2 - 24) / total_steps)
    bar_y = top_y + 46
    for idx in range(total_steps):
        sx = pad_x + idx * (seg_w + 8)
        fill_col = palette["accent"] if idx < step_num else (82, 96, 128)
        draw.rounded_rectangle([sx, bar_y, sx + seg_w, bar_y + 8], radius=4, fill=fill_col)

    # Subtle card shadow & main executive card
    draw.rounded_rectangle(
        [pad_x + 8, card_top + 12, width - pad_x + 8, card_bot + 12],
        radius=34,
        fill=(0, 0, 0, 75),
    )
    draw.rounded_rectangle(
        [pad_x, card_top, width - pad_x, card_bot],
        radius=34,
        fill=palette["card_bg"],
        outline=palette["card_border"],
        width=5,
    )

    inner_x = pad_x + 48
    inner_w = (width - pad_x * 2) - 96
    cur_y = card_top + 48

    # Step Pill
    pill_txt = f"  {step_num}/{total_steps} · {_strip_for_canvas(step_badge).upper()}  "
    pb = draw.textbbox((0, 0), pill_txt, font=f_pill)
    pw = (pb[2] - pb[0]) + 22
    ph = (pb[3] - pb[1]) + 22
    draw.rounded_rectangle([inner_x, cur_y, inner_x + pw, cur_y + ph], radius=999, fill=palette["accent_soft"])
    draw.text((inner_x + 11, cur_y + 8), pill_txt, font=f_pill, fill=palette["accent_text"])
    cur_y += ph + 34

    # Headline
    head_lines = _wrap_text(draw, headline, f_head, inner_w)[:4]
    for ln in head_lines:
        draw.text((inner_x, cur_y), ln, font=f_head, fill=palette["heading_fg"])
        cur_y += 62 if is_portrait else 48
    cur_y += 18

    # Accent divider
    draw.rounded_rectangle([inner_x, cur_y, inner_x + 120, cur_y + 6], radius=3, fill=palette["accent"])
    cur_y += 32

    # Body lines
    max_body_lines = 9 if is_portrait else 7
    body_lines = _wrap_text(draw, body_text, f_body, inner_w)[:max_body_lines]
    for ln in body_lines:
        draw.text((inner_x, cur_y), ln, font=f_body, fill=palette["body_fg"])
        cur_y += 56 if is_portrait else 44

    # Optional bottom hint inside card
    if sub_note:
        sub_lines = _wrap_text(draw, sub_note, f_sub, inner_w)[:3]
        sub_y = max(cur_y + 24, card_bot - 42 - len(sub_lines) * 38)
        for ln in sub_lines:
            draw.text((inner_x, sub_y), ln, font=f_sub, fill=palette["accent_text"])
            sub_y += 38

    # Branded bottom footer
    foot_y = card_bot + 42
    brand_txt = f"{_strip_for_canvas(org_name)}  ·  Save & Share"
    draw.text((pad_x, foot_y), brand_txt, font=f_footer, fill=palette["footer_fg"])

    img.save(str(out_path), format="PNG", optimize=True)


def _probe_audio_duration(ffprobe_bin: str, ffmpeg_bin: str, audio_path: Path, fallback_words: int) -> float:
    if ffprobe_bin and Path(ffprobe_bin).is_file():
        try:
            res = subprocess.run(  # noqa: S603
                [
                    ffprobe_bin,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(audio_path),
                ],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            dur = float((res.stdout or "").strip() or 0.0)
            if dur > 0.4:
                return round(dur, 2)
        except Exception as exc:
            _LOG.debug("ffprobe audio duration check failed: %s", exc)
    # Fallback via stderr duration parsing from ffmpeg
    try:
        res = subprocess.run(  # noqa: S603
            [ffmpeg_bin, "-i", str(audio_path)], capture_output=True, text=True, timeout=8, check=False
        )
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr or "")
        if m:
            dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
            if dur > 0.4:
                return round(dur, 2)
    except Exception as exc:
        _LOG.debug("ffmpeg stderr audio duration parse failed: %s", exc)
    return max(3.5, round(fallback_words / 2.4, 2))


async def _synthesize_scene_audio(text: str, voice: str, out_base: Path) -> tuple[Path | None, str, str]:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(clean) < 3:
        return None, "silent_fallback", ""
    try:
        res = await synthesize_realtime_human_audio(text=clean[:900], voice=voice)
        raw = res.get("bytes") or b""
        ext = str(res.get("ext") or "mp3")
        provider = str(res.get("provider") or "edge_neural")
        notice = str(res.get("notice") or "")
        if raw:
            out_path = out_base.with_suffix(f".{ext}")
            out_path.write_bytes(raw)
            return out_path, provider, notice
        return None, provider, notice
    except Exception as exc:
        _LOG.debug("Scene narration skipped (%s); falling back cleanly.", exc)
        return None, "silent_fallback", str(exc)


async def _emit_prog(
    cb: Callable[[str, int, str], Awaitable[None]] | None,
    step: str,
    progress: int,
    label: str,
) -> None:
    if cb is not None:
        await cb(step, progress, label)


async def render_daily_video_mp4(
    *,
    company_id: int,
    video_id: str,
    organization_name: str = "Our Company",
    voice: str = "coral",
    aspect_format: str = "portrait",
    theme: str = "auto",
    progress_cb: Callable[[str, int, str], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    """Render a real 1080p HD .mp4 video (4 synced story scenes + voiceover + branding) for a video entry."""
    cid = int(company_id)
    vid = _safe_video_id(video_id)
    entry = store.daily_video_logs.find_one({"company_id": cid, "video_id": vid})
    if not entry:
        raise ValueError("Daily video entry not found.")

    ffmpeg_bin = resolve_ffmpeg_bin()
    ffprobe_bin = resolve_ffprobe_bin(ffmpeg_bin)

    fmt_key = aspect_format if aspect_format in VIDEO_ASPECT_FORMATS else "portrait"
    width, height = VIDEO_ASPECT_FORMATS[fmt_key]
    mode = str(entry.get("video_mode") or "gita").lower()
    if theme == "auto" or theme not in VIDEO_THEMES:
        theme_key = "corporate_blue" if mode == "consulting" else "saffron_royal"
    else:
        theme_key = theme
    palette = VIDEO_THEMES[theme_key]
    chosen_voice = voice.strip().lower() if voice and voice.strip().lower() in ALLOWED_TTS_VOICES else "coral"

    await _emit_prog(progress_cb, "slides", 18, "Designing 4 branded HD story scenes...")

    ref_lbl = str(entry.get("shloka_ref") or ("Consulting" if mode == "consulting" else "Bhagavad Gita"))
    title = str(entry.get("title") or "Daily Business Wisdom")
    verse_txt = str(entry.get("verse_text") or title)
    meaning_txt = str(entry.get("meaning_text") or "Practical clarity for everyday business decisions.")
    lesson_txt = str(entry.get("business_lesson") or "Consistent ethical execution compounds client trust.")
    action_txt = str(entry.get("one_action") or "Take 1 focused step with your top client today.")

    scenes = [
        {
            "badge": "Shloka & Theme" if mode == "gita" else "Today's Consulting Hook",
            "headline": f"{ref_lbl} · {title}" if mode == "gita" and ref_lbl not in title else title,
            "body": verse_txt,
            "sub": "Daily Wisdom for Indian Business Owners" if mode == "gita" else "Practical MSME Strategy",
            "speech": f"{title}. {verse_txt}.",
        },
        {
            "badge": "Simple Meaning" if mode == "gita" else "Core Reality",
            "headline": "What It Means Simply" if mode == "gita" else "Why Most Businesses Miss This",
            "body": meaning_txt,
            "sub": "",
            "speech": meaning_txt,
        },
        {
            "badge": "Business Lesson",
            "headline": f"Lesson for {organization_name}"[:54],
            "body": lesson_txt,
            "sub": "",
            "speech": lesson_txt,
        },
        {
            "badge": "One Action Today",
            "headline": "Do This 1 Step Today",
            "body": action_txt,
            "sub": f"Save & follow {organization_name} for tomorrow's lesson!",
            "speech": f"Your one action for today: {action_txt}. Thank you from {organization_name}!",
        },
    ]

    output_mp4 = get_rendered_video_path(cid, vid)
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix=f"wesal_vid_{vid}_"))

    try:
        # Step 1: Paint 4 oversampled HD slides (allows smooth camera pan/glide without pixelation)
        canvas_w = int(round(width * 1.07))
        canvas_h = int(round(height * 1.07))
        slide_paths: list[Path] = []
        for idx, sc in enumerate(scenes, start=1):
            sp = tmp_dir / f"slide_{idx}.png"
            _render_slide_png(
                out_path=sp,
                width=canvas_w,
                height=canvas_h,
                palette=palette,
                org_name=organization_name,
                header_kicker=(
                    f"Bhagavad Gita Business Series · {ref_lbl}" if mode == "gita" else "Business Consulting Series"
                ),
                step_num=idx,
                total_steps=len(scenes),
                step_badge=sc["badge"],
                headline=sc["headline"],
                body_text=sc["body"],
                sub_note=sc["sub"],
            )
            slide_paths.append(sp)

        await _emit_prog(progress_cb, "voice", 45, f"Recording Wesal Realtime human voiceover ({chosen_voice})...")

        # Step 2: Synthesize per-scene ultra-human voiceover concurrently
        audio_bases = [tmp_dir / f"voice_{idx}" for idx in range(1, len(scenes) + 1)]
        audio_results = await asyncio.gather(
            *[_synthesize_scene_audio(scenes[i]["speech"], chosen_voice, audio_bases[i]) for i in range(len(scenes))]
        )
        audio_paths = [r[0] for r in audio_results]
        voice_flags = [p is not None for p in audio_paths]
        has_real_audio = any(voice_flags)
        primary_provider = next((r[1] for r in audio_results if r[0] is not None), "silent_fallback")
        voice_notice = next((r[2] for r in audio_results if r[2]), "")

        # Compute exact per-scene clip duration
        target_total = int(entry.get("target_seconds") or 45)
        fallback_each = max(4.0, round(target_total / len(scenes), 1))
        durations: list[float] = []
        for i in range(len(scenes)):
            ap = audio_paths[i]
            if ap is not None:
                words_cnt = len(scenes[i]["speech"].split())
                dur = await asyncio.to_thread(_probe_audio_duration, ffprobe_bin, ffmpeg_bin, ap, words_cnt) + 0.45
                durations.append(max(3.5, round(dur, 2)))
            else:
                durations.append(fallback_each)

        await _emit_prog(progress_cb, "encode", 74, "Compiling HD MP4 video with smooth studio motion...")

        # Step 3: Build per-scene MP4 clips cleanly with gentle camera pan glide + fade & matching audio
        segment_paths: list[Path] = []
        for i in range(len(scenes)):
            seg_mp4 = tmp_dir / f"seg_{i + 1}.mp4"
            dur = durations[i]
            fade_out_at = max(0.2, round(dur - 0.35, 2))
            # Alternate smooth pan direction per scene for dynamic Reels feel
            if i % 2 == 0:
                crop_expr = f"crop={width}:{height}:'round((iw-ow)*(t/{dur}))':'round((ih-oh)*0.3)'"
            else:
                crop_expr = f"crop={width}:{height}:'round((iw-ow)*(1-t/{dur}))':'round((ih-oh)*0.7)'"
            vf = f"{crop_expr},format=yuv420p,fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out_at}:d=0.35"
            cmd = [ffmpeg_bin, "-y", "-loop", "1", "-t", str(dur), "-i", str(slide_paths[i])]
            ap = audio_paths[i]
            if ap is not None:
                cmd.extend(["-i", str(ap)])
                audio_args = ["-c:a", "aac", "-b:a", "160k", "-ac", "2", "-ar", "44100", "-af", "apad", "-shortest"]
            else:
                cmd.extend(["-f", "lavfi", "-t", str(dur), "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"])
                audio_args = ["-c:a", "aac", "-b:a", "128k", "-shortest"]

            cmd.extend(
                [
                    "-vf",
                    vf,
                    "-r",
                    "24",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-pix_fmt",
                    "yuv420p",
                    *audio_args,
                    str(seg_mp4),
                ]
            )
            proc = await asyncio.to_thread(
                subprocess.run,
                cmd,
                capture_output=True,
                text=True,
                timeout=90,
                check=False,
            )
            if proc.returncode != 0 or not seg_mp4.is_file():
                raise RuntimeError(f"Video encoding failed at scene {i + 1}: {(proc.stderr or '')[-240:]}")
            segment_paths.append(seg_mp4)

        concat_txt = tmp_dir / "concat.txt"
        concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in segment_paths), encoding="utf-8")
        tmp_final = tmp_dir / f"{vid}_{uuid.uuid4().hex[:6]}.mp4"
        merge_cmd = [
            ffmpeg_bin,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_txt),
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            str(tmp_final),
        ]
        mproc = await asyncio.to_thread(
            subprocess.run,
            merge_cmd,
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        if mproc.returncode != 0 or not tmp_final.is_file():
            raise RuntimeError(f"Final MP4 assembly failed: {(mproc.stderr or '')[-240:]}")

        shutil.move(str(tmp_final), str(output_mp4))
        total_dur = round(sum(durations), 1)
        size_bytes = output_mp4.stat().st_size
        meta = {
            "filename": output_mp4.name,
            "format": fmt_key,
            "resolution": f"{width}x{height}",
            "theme": theme_key,
            "voice": chosen_voice,
            "voice_provider": primary_provider,
            "voice_notice": voice_notice,
            "duration_sec": total_dur,
            "size_bytes": size_bytes,
            "has_audio": has_real_audio,
            "rendered_at": datetime.now(UTC).isoformat(),
        }
        store.daily_video_logs.update_one(
            {"company_id": cid, "video_id": vid},
            {"$set": {"rendered_video": meta, "updated_at": datetime.now(UTC).isoformat()}},
        )
        await _emit_prog(
            progress_cb, "done", 100, f"HD MP4 Ready ({total_dur}s · {round(size_bytes / 1024 / 1024, 2)} MB)!"
        )
        return meta
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
