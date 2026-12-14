from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from dataclasses import dataclass
import typing as tp

from nature_go.i18n import DEFAULT_LANGUAGE, LANGUAGE_CHOICES, normalize_language


RARITY_COMMON = 'Common'
RARITY_UNCOMMON = 'Uncommon'
RARITY_RARE = 'Rare'
RARITY_LEGENDARY = 'Legendary'

RARITY_CHOICES = [
    (RARITY_COMMON, RARITY_COMMON),
    (RARITY_UNCOMMON, RARITY_UNCOMMON),
    (RARITY_RARE, RARITY_RARE),
    (RARITY_LEGENDARY, RARITY_LEGENDARY),
]

RARITY_RANK = {
    'Very Common': 0,
    RARITY_COMMON: 0,
    RARITY_UNCOMMON: 1,
    RARITY_RARE: 2,
    RARITY_LEGENDARY: 3,
}


def normalize_rarity(value: tp.Optional[str]) -> str:
    if not value or value == 'Very Common':
        return RARITY_COMMON
    return value


class Species(models.Model):
    PLANT_TYPE = 'plant'
    BIRD_TYPE = 'bird'
    INSECT_TYPE = 'insect'
    SPECIES_TYPE_CHOICES = [
        (PLANT_TYPE, PLANT_TYPE),
        (BIRD_TYPE, BIRD_TYPE),
        (INSECT_TYPE, INSECT_TYPE),
    ]

    type = models.CharField(max_length=10, choices=SPECIES_TYPE_CHOICES)
    scientificNameWithoutAuthor = models.CharField(max_length=255, unique=True)
    scientificNameAuthorship = models.CharField(max_length=255, default='')
    commonNames = models.JSONField(default=list, blank=True)
    protonyms = models.JSONField(default=list, blank=True)
    genus = models.CharField(max_length=255)
    family = models.CharField(max_length=255)
    gbif_id = models.CharField(max_length=20, default='', blank=True)
    powo_id = models.CharField(max_length=20, default='', blank=True)
    avibase_id = models.CharField(max_length=20, default='', blank=True)
    wikipedia_word_count = models.IntegerField(null=True, blank=True)
    number_of_occurrences = models.IntegerField(null=True, blank=True)
    occurences_cdf = models.FloatField(null=True, blank=True)
    rarity_gpt = models.FloatField(null=True, blank=True)
    rarity_status = models.CharField(max_length=31, default='', blank=True)
    descriptions = models.JSONField(default=list, blank=True)
    illustration = models.ImageField(upload_to='species/illustration', blank=True)
    illustration_transparent = models.ImageField(upload_to='species/illustration_transparent', blank=True)
    illustration_reference = models.ImageField(upload_to='species/illustration_reference', blank=True)
    illustration_reference_transparent = models.ImageField(upload_to='species/illustration_reference_transparent', blank=True)
    reference_image_url = models.URLField(max_length=255, blank=True)
    audio_description = models.FileField(upload_to='species/audio_description', blank=True, null=True)
    body_length_cm = models.FloatField(null=True, blank=True)

    def __str__(self):
        return self.commonNames[0] if self.commonNames else self.scientificNameWithoutAuthor

    def _get_translation(self, lang: str = DEFAULT_LANGUAGE):
        normalized = normalize_language(lang)
        if normalized == DEFAULT_LANGUAGE:
            return None
        prefetched = getattr(self, '_prefetched_objects_cache', None)
        if prefetched and 'translations' in prefetched:
            for tr in prefetched['translations']:
                if tr.language == normalized:
                    return tr
            return None
        if not self.pk:
            return None
        return self.translations.filter(language=normalized).first()

    def get_common_names(self, lang: str = DEFAULT_LANGUAGE) -> list[str]:
        normalized = normalize_language(lang)
        if normalized != DEFAULT_LANGUAGE:
            tr = self._get_translation(normalized)
            if tr and tr.common_names:
                names = [
                    n.strip()
                    for n in tr.common_names
                    if isinstance(n, str) and n.strip()
                ]
                if names:
                    return names
        return [
            n.strip()
            for n in (self.commonNames or [])
            if isinstance(n, str) and n.strip()
        ]

    def get_display_name(self, lang: str = DEFAULT_LANGUAGE) -> str:
        names = self.get_common_names(lang)
        return names[0] if names else self.scientificNameWithoutAuthor

    def get_descriptions(self, lang: str = DEFAULT_LANGUAGE) -> list[str]:
        normalized = normalize_language(lang)
        if normalized == DEFAULT_LANGUAGE:
            return list(self.descriptions or [])
        tr = self._get_translation(normalized)
        if tr and tr.descriptions:
            return list(tr.descriptions)
        return []

    def get_audio_description(self, lang: str = DEFAULT_LANGUAGE):
        normalized = normalize_language(lang)
        if normalized == DEFAULT_LANGUAGE:
            return self.audio_description if bool(self.audio_description) else None
        tr = self._get_translation(normalized)
        if tr and bool(tr.audio_description):
            return tr.audio_description
        return None

    @property
    def rarity(self):
        rgpt = self.rarity_gpt
        ocdf = self.occurences_cdf
        if rgpt is None:
            return RARITY_COMMON

        if self.type == self.BIRD_TYPE:
            # Bird CSV rarity_gpt was prompted on a 1-5 scale.
            if rgpt <= 1.6:
                return RARITY_COMMON
            elif rgpt <= 2.6:
                return RARITY_UNCOMMON
            elif rgpt <= 3.8:
                return RARITY_RARE
            return RARITY_LEGENDARY

        if self.type == self.INSECT_TYPE:
            # Insect Gemini identification prompt & CSV use a 1.0-5.0 scale.
            if rgpt <= 2.6:
                return RARITY_COMMON
            elif rgpt <= 3.3:
                return RARITY_UNCOMMON
            elif rgpt <= 4.2:
                return RARITY_RARE
            return RARITY_LEGENDARY

        # Plant CSV rarity_gpt was prompted on a 1-9 scale.
        if ocdf is not None:
            if rgpt <= 2.8 or ocdf >= 0.30:
                return RARITY_COMMON
            elif rgpt <= 3.8 or ocdf >= 0.08:
                return RARITY_UNCOMMON
            elif rgpt <= 5.2 or ocdf >= 0.005:
                return RARITY_RARE
            return RARITY_LEGENDARY

        if rgpt <= 2.8:
            return RARITY_COMMON
        elif rgpt <= 3.8:
            return RARITY_UNCOMMON
        elif rgpt <= 5.2:
            return RARITY_RARE
        return RARITY_LEGENDARY

    class Meta:
        verbose_name_plural = 'Species'


class SpeciesTranslation(models.Model):
    species = models.ForeignKey(
        Species,
        on_delete=models.CASCADE,
        related_name='translations',
    )
    language = models.CharField(max_length=8, choices=LANGUAGE_CHOICES)
    common_names = models.JSONField(default=list, blank=True)
    descriptions = models.JSONField(default=list, blank=True)
    audio_description = models.FileField(
        upload_to='species/audio/',
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['species', 'language'],
                name='unique_species_language_translation',
            ),
        ]

    def __str__(self):
        return f'{self.species} [{self.language}]'


class RegionalRarity(models.Model):
    species = models.ForeignKey(
        Species,
        on_delete=models.CASCADE,
        related_name='regional_rarities',
    )
    region_key = models.CharField(max_length=32)
    season = models.CharField(max_length=16, default='any')
    local_scarcity = models.FloatField()
    encounter_difficulty = models.FloatField()
    charisma = models.FloatField()
    is_vagrant = models.BooleanField(default=False)
    rarity = models.CharField(max_length=16, choices=RARITY_CHOICES)
    reason = models.CharField(max_length=280, blank=True, default='')
    reason_translations = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = 'Regional rarities'
        constraints = [
            models.UniqueConstraint(
                fields=['species', 'region_key', 'season'],
                name='unique_species_region_season_rarity',
            ),
        ]

    def get_reason(self, lang: str = DEFAULT_LANGUAGE) -> str:
        normalized = normalize_language(lang)
        if normalized != DEFAULT_LANGUAGE:
            translations = self.reason_translations or {}
            if isinstance(translations, dict):
                translated = translations.get(normalized)
                if isinstance(translated, str) and translated.strip():
                    return translated.strip()
        return self.reason or ''

    def __str__(self):
        return f'{self.species} ({self.region_key}, {self.season}): {self.rarity}'


class Observation(models.Model):
    WHOLE_ORGAN = 'whole'
    LEAF_ORGAN = 'leaf'
    FLOWER_ORGAN = 'flower'
    FRUIT_ORGAN = 'fruit'
    BARK_ORGAN = 'bark'
    ORGAN_CHOICES = [
        (WHOLE_ORGAN, WHOLE_ORGAN),
        (LEAF_ORGAN, LEAF_ORGAN),
        (FLOWER_ORGAN, FLOWER_ORGAN),
        (FRUIT_ORGAN, FRUIT_ORGAN),
        (BARK_ORGAN, BARK_ORGAN),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    image = models.ImageField(upload_to='observation/image')
    type = models.CharField(max_length=10, choices=Species.SPECIES_TYPE_CHOICES)
    organ = models.CharField(max_length=10, choices=ORGAN_CHOICES)
    species = models.ForeignKey(Species, on_delete=models.CASCADE, blank=True, null=True)
    location = models.JSONField(default=dict, blank=True, null=True)
    identification_response = models.JSONField(default=dict, blank=True, null=True)
    datetime = models.DateTimeField(default=timezone.now, blank=True)
    xp = models.JSONField(default=dict, blank=True, null=True)
    rarity = models.CharField(max_length=16, choices=RARITY_CHOICES, blank=True, default='')
    rarity_reason = models.CharField(max_length=280, blank=True, default='')
    regional_rarity = models.ForeignKey(
        RegionalRarity,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='observations',
    )

    @property
    def effective_rarity(self) -> str:
        if self.rarity:
            return normalize_rarity(self.rarity)
        if self.species is not None:
            return self.species.rarity
        return RARITY_COMMON

    def get_rarity_reason(self, lang: str = DEFAULT_LANGUAGE) -> str:
        normalized = normalize_language(lang)
        if self.regional_rarity_id and self.regional_rarity:
            if normalized != DEFAULT_LANGUAGE:
                translations = self.regional_rarity.reason_translations or {}
                if isinstance(translations, dict):
                    translated = translations.get(normalized)
                    if isinstance(translated, str) and translated.strip():
                        return translated.strip()
            elif self.regional_rarity.reason:
                return self.regional_rarity.reason
        return self.rarity_reason or ''

    def __str__(self):
        return f'{self.species} observed by {self.user}'


class ObservationPhoto(models.Model):
    observation = models.ForeignKey(
        Observation,
        on_delete=models.CASCADE,
        related_name='extra_photos',
    )
    image = models.ImageField(upload_to='observation/image/')
    organ = models.CharField(
        max_length=10,
        choices=Observation.ORGAN_CHOICES,
        default=Observation.WHOLE_ORGAN,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f'Extra photo ({self.organ}) for observation {self.observation_id}'


class UserSpeciesIllustration(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='species_illustrations',
    )
    species = models.ForeignKey(
        Species,
        on_delete=models.CASCADE,
        related_name='user_illustrations',
    )
    source_observation = models.ForeignKey(
        Observation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='generated_illustrations',
    )
    illustration = models.ImageField(
        upload_to='species/user_illustration',
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'species'],
                name='unique_user_species_illustration',
            ),
        ]

    def __str__(self):
        return f'{self.species} illustration for {self.user}'


@dataclass
class IdentificationCandidate:
    species: Species
    confidence: float

@dataclass
class IdentificationResponse:
    candidates: tp.List[IdentificationCandidate]
    raw_response: tp.Optional[str] = None
