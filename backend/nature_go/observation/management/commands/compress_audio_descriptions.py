import logging
import os

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError

from generation.gemini import compress_audio_if_available
from observation.models import Species, SpeciesTranslation

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        "Transcode existing .wav audio_description files on Species and "
        "SpeciesTranslation records to .mp3 via ffmpeg."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="List .wav audio descriptions that would be compressed without modifying files or DB.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=None,
            help="Maximum number of audio files to process in this run.",
        )
        parser.add_argument(
            "--keep-wav",
            action="store_true",
            help="Keep the original .wav file on disk after saving the new .mp3 file.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        limit = options["limit"]
        keep_wav = options["keep_wav"]

        if limit is not None and limit < 0:
            raise CommandError("--limit must be a non-negative integer.")

        species_qs = Species.objects.filter(
            audio_description__iendswith=".wav"
        ).order_by("id")
        translations_qs = (
            SpeciesTranslation.objects.select_related("species")
            .filter(audio_description__iendswith=".wav")
            .order_by("id")
        )

        targets = [
            ("Species", sp, f"Species #{sp.pk} ({sp.scientificNameWithoutAuthor})")
            for sp in species_qs
        ] + [
            (
                "SpeciesTranslation",
                tr,
                f"SpeciesTranslation #{tr.pk} ({tr.species.scientificNameWithoutAuthor} [{tr.language}])",
            )
            for tr in translations_qs
        ]

        if limit is not None:
            targets = targets[:limit]

        if not targets:
            self.stdout.write(self.style.SUCCESS("No .wav audio descriptions found."))
            return

        total_compressed = 0
        total_skipped = 0
        total_missing = 0
        total_failed = 0
        total_wav_bytes = 0
        total_mp3_bytes = 0

        for idx, (_model_label, obj, label) in enumerate(targets, start=1):
            field = obj.audio_description
            old_name = field.name
            storage = field.storage

            if dry_run:
                exists_note = "" if storage.exists(old_name) else " [MISSING ON DISK]"
                self.stdout.write(
                    f"[DRY RUN] [{idx}/{len(targets)}] Would compress {label}: {old_name}{exists_note}"
                )
                continue

            if not old_name or not storage.exists(old_name):
                total_missing += 1
                self.stderr.write(
                    self.style.WARNING(
                        f"[{idx}/{len(targets)}] Missing file in storage for {label}: {old_name}"
                    )
                )
                continue

            try:
                with storage.open(old_name, "rb") as fh:
                    wav_bytes = fh.read()
            except Exception as exc:
                total_failed += 1
                logger.warning("Failed reading %s for %s: %s", old_name, label, exc)
                self.stderr.write(
                    self.style.ERROR(
                        f"[{idx}/{len(targets)}] Failed reading {old_name} for {label}: {exc}"
                    )
                )
                continue

            mp3_bytes, ext = compress_audio_if_available(wav_bytes, ".wav")
            if ext != ".mp3" or not mp3_bytes:
                total_skipped += 1
                self.stderr.write(
                    self.style.WARNING(
                        f"[{idx}/{len(targets)}] Skipped {label} ({old_name}): "
                        "compression did not produce MP3 (ensure ffmpeg is installed)."
                    )
                )
                continue

            stem, _ = os.path.splitext(os.path.basename(old_name))
            new_basename = f"{stem}.mp3"
            new_name = None

            try:
                field.save(new_basename, ContentFile(mp3_bytes), save=False)
                new_name = field.name
                obj.save(update_fields=["audio_description"])
            except Exception as exc:
                if new_name and new_name != old_name and storage.exists(new_name):
                    try:
                        storage.delete(new_name)
                    except Exception:
                        pass
                total_failed += 1
                logger.error("Failed saving compressed MP3 for %s: %s", label, exc, exc_info=True)
                self.stderr.write(
                    self.style.ERROR(
                        f"[{idx}/{len(targets)}] Failed saving MP3 for {label}: {exc}"
                    )
                )
                continue

            if not keep_wav and old_name != new_name and storage.exists(new_name):
                try:
                    storage.delete(old_name)
                except Exception as exc:
                    logger.warning(
                        "Saved %s for %s but failed to delete old WAV %s: %s",
                        new_name,
                        label,
                        old_name,
                        exc,
                    )

            total_compressed += 1
            total_wav_bytes += len(wav_bytes)
            total_mp3_bytes += len(mp3_bytes)
            self.stdout.write(
                f"[{idx}/{len(targets)}] Compressed {label}: "
                f"{old_name} ({len(wav_bytes)} B) -> {new_name} ({len(mp3_bytes)} B)"
            )

        if dry_run:
            self.stdout.write(
                self.style.SUCCESS(
                    f"[DRY RUN] Planned compression for {len(targets)} .wav audio description(s)."
                )
            )
            return

        saved_bytes = max(0, total_wav_bytes - total_mp3_bytes)
        self.stdout.write(
            self.style.SUCCESS(
                f"Done: compressed={total_compressed}, skipped={total_skipped}, "
                f"missing={total_missing}, failed={total_failed}, saved={saved_bytes} bytes."
            )
        )
