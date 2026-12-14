from django.urls import path
from observation import views
from rest_framework.urlpatterns import format_suffix_patterns
from rest_framework.authtoken.views import obtain_auth_token

urlpatterns = format_suffix_patterns([
    path('', views.SpeciesList.as_view(), name='species-list'),
    path('plant/', views.PlantSpeciesList.as_view(), name='plant-species-list'),
    path('bird/', views.BirdSpeciesList.as_view(), name='bird-species-list'),
    path('insect/', views.InsectSpeciesList.as_view(), name='insect-species-list'),
    path('all/', views.SpeciesAllList.as_view(), name='species-all-list'),
    path('labeled/', views.SpeciesLabeledList.as_view(), name='species-labeled-list'),
    path('search/', views.SpeciesSearch.as_view(), name='species-search'),
    path('<int:pk>/', views.SpeciesDetail.as_view(), name='species-detail'),
    path('<int:pk>/observations/', views.SpeciesObservationsList.as_view(), name='species-observations-list'),
    path('<int:pk>/generate_descriptions/', views.SpeciesGenerateDescription.as_view(), name='species-generate-descriptions'),
    path('<int:pk>/generate_illustration/', views.GenerateIllustrationView.as_view(), name='species-generate-illustration'),
    path('<int:pk>/generate_user_illustration/', views.GenerateUserIllustrationView.as_view(), name='species-generate-user-illustration'),
    path('<int:pk>/generate_audio_description/', views.GenerateAudioDescriptionView.as_view(), name='species-generate-audio-description'),
    path('observation/', views.ObservationListCreate.as_view(), name='observations-list-create'),
    path('observation/<int:pk>/', views.ObservationUpdate.as_view(), name='observations-update'),
    path('observation/<int:pk>/correct/', views.ObservationCorrect.as_view(), name='observation-correct'),
    path('observation/<int:pk>/delete/', views.ObservationDelete.as_view(), name='observation-delete'),
])