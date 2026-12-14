import base64
from io import BytesIO
import logging
import mimetypes
import shutil
import struct
import subprocess
import threading
import time
from google import genai
from google.genai import types


# Initialize a logger for this module
logger = logging.getLogger(__name__)

# Global client for google.genai, lazily initialized behind a lock.
# Ensure API key is configured (e.g., GOOGLE_API_KEY environment variable).
_client_lock = threading.Lock()
client = None

_TRANSIENT_STATUS_CODES = {429, 503}


def _get_client():
    """Return a lazily initialized, thread-safe google.genai Client."""
    global client
    if client is None:
        with _client_lock:
            if client is None:
                client = genai.Client()
    return client


def _is_transient_error(exc: Exception) -> bool:
    """Return True if an exception represents a retryable 429/503 transient failure."""
    for attr in ("code", "status_code"):
        val = getattr(exc, attr, None)
        if isinstance(val, int):
            return val in _TRANSIENT_STATUS_CODES
    resp = getattr(exc, "response", None)
    resp_status = getattr(resp, "status_code", None)
    if isinstance(resp_status, int):
        return resp_status in _TRANSIENT_STATUS_CODES

    msg = str(exc).lower()
    return (
        "429" in msg
        or "503" in msg
        or "resource_exhausted" in msg
        or "service unavailable" in msg
    )


def _call_with_retry(fn, max_attempts: int = 3, base_delay: float = 1.0):
    """Execute a Gemini API callable with bounded exponential backoff on 429/503 errors."""
    last_exc = None
    for attempt in range(max_attempts):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if not _is_transient_error(exc) or attempt >= max_attempts - 1:
                raise
            delay = base_delay * (2 ** attempt)
            logger.warning(
                "Transient Gemini API error (attempt %d/%d): %s; retrying in %.1fs",
                attempt + 1,
                max_attempts,
                exc,
                delay,
            )
            time.sleep(delay)
    raise last_exc


def generate_text(contents, model_name="gemini-4-hydrogen", response_schema=None):
    config_kwargs = {"response_mime_type": "application/json"}
    if response_schema is not None:
        config_kwargs["response_schema"] = response_schema
    config = types.GenerateContentConfig(**config_kwargs)
    response = _call_with_retry(
        lambda: _get_client().models.generate_content(
            model=model_name,
            contents=contents,
            config=config,
        )
    )
    return response.text


def generate_image(
    text: str,
    model_name: str = "gemini-nano-banana-3",
    transparent: bool = True,
    reference_image_path: str | None = None,
) -> bytes | None:
    try:
        genai_client = _get_client()

        contents: list = [text]
        if reference_image_path:
            from PIL import Image, ImageOps

            with Image.open(reference_image_path) as ref_img:
                ref_img = ImageOps.exif_transpose(ref_img).convert("RGB")
                ref_img.thumbnail((1536, 1536))
            contents.append(ref_img)

        image_config_kwargs = {"aspect_ratio": "1:1"}
        if transparent:
            image_config_kwargs["background"] = types.Background.TRANSPARENT

        config = types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(**image_config_kwargs),
            http_options=types.HttpOptions(api_version="v1beta"),
        )
        response = _call_with_retry(
            lambda: genai_client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
        )

        logger.info("Image generation API call completed.")

        if response.candidates and response.candidates[0].content and response.candidates[0].content.parts:
            for part in response.candidates[0].content.parts:
                if part.inline_data and part.inline_data.data:
                    image_bytes = part.inline_data.data
                    if isinstance(image_bytes, str):
                        image_bytes = base64.b64decode(image_bytes)
                    elif image_bytes[:4] == b"iVBO":  # Base64-encoded PNG signature
                        logger.info("Detected base64-encoded image, decoding...")
                        image_bytes = base64.b64decode(image_bytes)

                    # Ensure PNG bytes if the model returned another image format (e.g. JPEG)
                    if image_bytes[:8] != b"\x89PNG\r\n\x1a\n":
                        from PIL import Image
                        with Image.open(BytesIO(image_bytes)) as img:
                            buf = BytesIO()
                            img.save(buf, format="PNG")
                            image_bytes = buf.getvalue()

                    logger.info("Successfully generated illustration.")
                    return image_bytes

        logger.warning("No images were generated by the API.")
        return None

    except Exception as e:
        logger.error(f"An error occurred in generate_image: {e}", exc_info=True)
        return None


def compress_audio_if_available(
    audio_bytes: bytes,
    file_extension: str,
    bitrate: str = "64k",
) -> tuple[bytes, str]:
    """Compress WAV audio to MP3 directly via ffmpeg if available; otherwise keep WAV."""
    if (
        not audio_bytes
        or not file_extension
        or file_extension.lower() != ".wav"
        or audio_bytes[:4] != b"RIFF"
    ):
        return audio_bytes, file_extension

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        logger.debug("ffmpeg not available on PATH; keeping uncompressed WAV audio.")
        return audio_bytes, file_extension

    try:
        result = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "wav",
                "-i",
                "pipe:0",
                "-codec:a",
                "libmp3lame",
                "-b:a",
                bitrate,
                "-f",
                "mp3",
                "pipe:1",
            ],
            input=audio_bytes,
            capture_output=True,
            timeout=30,
        )
        if result.returncode != 0:
            stderr_msg = (result.stderr or b"").decode("utf-8", errors="replace").strip()
            logger.warning(
                "ffmpeg WAV->MP3 compression exited with code %s; falling back to WAV: %s",
                result.returncode,
                stderr_msg,
            )
            return audio_bytes, file_extension

        mp3_bytes = result.stdout
        if mp3_bytes and len(mp3_bytes) < len(audio_bytes):
            return mp3_bytes, ".mp3"
        logger.warning(
            "ffmpeg WAV->MP3 produced empty or non-smaller output (%d vs %d bytes); falling back to WAV.",
            len(mp3_bytes),
            len(audio_bytes),
        )
    except subprocess.TimeoutExpired as exc:
        logger.warning("ffmpeg WAV->MP3 compression timed out; falling back to WAV: %s", exc)
    except Exception as exc:
        logger.warning("Audio compression to MP3 failed; falling back to WAV: %s", exc)

    return audio_bytes, file_extension


def generate_audio(
    text: str,
    style: str | None = None,
    model_name: str = "gemini-3.8-flash-lite-tts",
    compress: bool = True,
    language_code: str | None = None,
):
    genai_client = _get_client()

    part_kwargs = {"text": text}
    if style:
        part_kwargs["speech_metadata"] = {"style": style}

    contents = [
        {
            "role": "user",
            "parts": [part_kwargs],
        }
    ]
    speech_config_kwargs = {
        "voice_config": types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                voice_name="Puck"
            )
        )
    }
    if language_code:
        speech_config_kwargs["language_code"] = language_code

    generate_content_config = types.GenerateContentConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(**speech_config_kwargs),
        http_options=types.HttpOptions(api_version="v1beta"),
    )

    response = _call_with_retry(
        lambda: genai_client.models.generate_content(
            model=model_name,
            contents=contents,
            config=generate_content_config,
        )
    )

    if (
        response.candidates
        and response.candidates[0].content
        and response.candidates[0].content.parts
    ):
        for part in response.candidates[0].content.parts:
            if part.inline_data and part.inline_data.data:
                inline_data = part.inline_data
                raw_bytes = inline_data.data
                if isinstance(raw_bytes, str):
                    raw_bytes = base64.b64decode(raw_bytes)
                elif raw_bytes[:4] == b"UklG":  # Base64-encoded RIFF/WAV
                    raw_bytes = base64.b64decode(raw_bytes)

                # Gemini 3.8 TTS unary requests return WAV (RIFF) by default
                if raw_bytes[:4] == b"RIFF":
                    file_extension = ".wav"
                else:
                    file_extension = (
                        mimetypes.guess_extension(inline_data.mime_type)
                        if inline_data.mime_type
                        else None
                    )
                    if file_extension is None:
                        file_extension = ".wav"
                        raw_bytes = convert_to_wav(
                            raw_bytes,
                            inline_data.mime_type or "audio/L16;rate=24000",
                        )

                if compress and file_extension == ".wav":
                    return compress_audio_if_available(raw_bytes, file_extension)
                return raw_bytes, file_extension

    return None, None


def convert_to_wav(audio_data: bytes, mime_type: str) -> bytes:
    """Generates a WAV file header for the given audio data and parameters.

    Args:
        audio_data: The raw audio data as a bytes object.
        mime_type: Mime type of the audio data.

    Returns:
        A bytes object representing the WAV file header.
    """
    parameters = parse_audio_mime_type(mime_type)
    bits_per_sample = parameters["bits_per_sample"]
    sample_rate = parameters["rate"]
    num_channels = 1
    data_size = len(audio_data)
    bytes_per_sample = bits_per_sample // 8
    block_align = num_channels * bytes_per_sample
    byte_rate = sample_rate * block_align
    chunk_size = 36 + data_size  # 36 bytes for header fields before data chunk size

    # http://soundfile.sapp.org/doc/WaveFormat/

    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",          # ChunkID
        chunk_size,       # ChunkSize (total file size - 8 bytes)
        b"WAVE",          # Format
        b"fmt ",          # Subchunk1ID
        16,               # Subchunk1Size (16 for PCM)
        1,                # AudioFormat (1 for PCM)
        num_channels,     # NumChannels
        sample_rate,      # SampleRate
        byte_rate,        # ByteRate
        block_align,      # BlockAlign
        bits_per_sample,  # BitsPerSample
        b"data",          # Subchunk2ID
        data_size         # Subchunk2Size (size of audio data)
    )
    return header + audio_data


def parse_audio_mime_type(mime_type: str) -> dict[str, int | None]:
    """Parses bits per sample and rate from an audio MIME type string.

    Assumes bits per sample is encoded like "L16" and rate as "rate=xxxxx".

    Args:
        mime_type: The audio MIME type string (e.g., "audio/L16;rate=24000").

    Returns:
        A dictionary with "bits_per_sample" and "rate" keys. Values will be
        integers if found, otherwise None.
    """
    bits_per_sample = 16
    rate = 24000

    # Extract rate from parameters
    parts = mime_type.split(";")
    for param in parts:  # Skip the main type part
        param = param.strip()
        if param.lower().startswith("rate="):
            try:
                rate_str = param.split("=", 1)[1]
                rate = int(rate_str)
            except (ValueError, IndexError):
                # Handle cases like "rate=" with no value or non-integer value
                pass  # Keep rate as default
        elif param.startswith("audio/L"):
            try:
                bits_per_sample = int(param.split("L", 1)[1])
            except (ValueError, IndexError):
                pass  # Keep bits_per_sample as default if conversion fails

    return {"bits_per_sample": bits_per_sample, "rate": rate}
