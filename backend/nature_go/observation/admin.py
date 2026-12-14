from django.contrib import admin
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import path
from .models import (
    Observation,
    ObservationPhoto,
    RegionalRarity,
    Species,
    SpeciesTranslation,
    UserSpeciesIllustration,
)


class SpeciesAdmin(admin.ModelAdmin):
  search_fields = ('scientificNameWithoutAuthor', 'commonNames')
  list_filter = ['type']
  actions = ['delete_illustration']

  def get_urls(self):
    urls = super().get_urls()
    custom_urls = [
        path(
            'illustration-review/',
            self.admin_site.admin_view(self.species_illustration_review),
            name='species_illustration_review',
        ),
    ]
    return custom_urls + urls

  def species_illustration_review(self, request):
    """Visit /admin/observation/species/illustration-review/"""

    if request.POST.get('action', '') == 'delete_illustration':
      queryset = Species.objects.filter(id=request.POST['id'])
      self.delete_illustration(request=request, queryset=queryset)

    species = Species.objects.all()
    type_filter = request.GET.get('type')
    if type_filter:
      species = species.filter(type=type_filter)
    allowed_ordering_fields = {f.name for f in Species._meta.concrete_fields}
    ordering = request.GET.get('ordering')
    if ordering and ordering.lstrip('-') in allowed_ordering_fields:
      species = species.order_by(ordering)
    paginator = Paginator(species, 1)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    context = {
        'page_obj': page_obj,
    }
    return render(request, 'admin/species_illustration_review.html', context)

  def delete_illustration(self, request, queryset):
    for species in queryset:
      species.illustration.delete()
      species.illustration_transparent.delete()
      species.save()

  delete_illustration.short_description = 'Delete illustration'


class ObservationPhotoInline(admin.TabularInline):
  model = ObservationPhoto
  extra = 0


class ObservationPhotoAdmin(admin.ModelAdmin):
  list_display = ('id', 'observation', 'organ', 'created_at')
  list_filter = ['organ']


class ObservationAdmin(admin.ModelAdmin):
  list_display = ('id', 'user', 'species', 'rarity', 'datetime')
  list_filter = ['user', 'rarity', 'type']
  inlines = [ObservationPhotoInline]


class RegionalRarityAdmin(admin.ModelAdmin):
  list_display = (
      'species',
      'region_key',
      'season',
      'rarity',
      'local_scarcity',
      'encounter_difficulty',
      'charisma',
      'is_vagrant',
      'updated_at',
  )
  list_filter = ['rarity', 'is_vagrant', 'season']
  search_fields = (
      'species__scientificNameWithoutAuthor',
      'species__commonNames',
      'region_key',
  )


class UserSpeciesIllustrationAdmin(admin.ModelAdmin):
  list_display = ('user', 'species', 'source_observation', 'updated_at')
  list_filter = ['user']
  search_fields = ('user__username', 'species__scientificNameWithoutAuthor', 'species__commonNames')


class SpeciesTranslationAdmin(admin.ModelAdmin):
  list_display = ('species', 'language', 'updated_at')
  list_filter = ['language']
  search_fields = ('species__scientificNameWithoutAuthor', 'common_names')


admin.site.register(Species, SpeciesAdmin)
admin.site.register(SpeciesTranslation, SpeciesTranslationAdmin)
admin.site.register(Observation, ObservationAdmin)
admin.site.register(ObservationPhoto, ObservationPhotoAdmin)
admin.site.register(RegionalRarity, RegionalRarityAdmin)
admin.site.register(UserSpeciesIllustration, UserSpeciesIllustrationAdmin)
