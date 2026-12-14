from nature_go.i18n import get_user_language, normalize_language
from observation.models import Observation
from .models import Notification
from .ranks import get_naturalist_title

SPECIES_MILESTONES = [
    (1, 'First Specimen', 'You recorded your very first specimen in the field!'),
    (10, 'Budding Collector', 'You have discovered 10 distinct species!'),
    (25, 'Field Naturalist', 'You have discovered 25 distinct species!'),
    (50, 'Royal Herbarium Fellow', 'You have discovered 50 distinct species!'),
    (100, 'Master Explorer', 'You have discovered 100 distinct species!'),
]

SPECIES_MILESTONES_FR = [
    (1, 'Premier spécimen', 'Vous avez consigné votre tout premier spécimen sur le terrain !'),
    (10, 'Collectionneur en herbe', 'Vous avez découvert 10 espèces distinctes !'),
    (25, 'Naturaliste de terrain', 'Vous avez découvert 25 espèces distinctes !'),
    (50, "Membre de l'herbier", 'Vous avez découvert 50 espèces distinctes !'),
    (100, 'Maître explorateur', 'Vous avez découvert 100 espèces distinctes !'),
]

_BADGE_LEVELS_FR = {
    'Bronze': 'bronze',
    'Silver': 'argent',
    'Gold': 'or',
}

_FR_RARITY_ADJ_M = {
    'Very Common': 'commun',
    'Common': 'commun',
    'Uncommon': 'peu commun',
    'Rare': 'rare',
    'Legendary': 'légendaire',
}

_FR_RARITY_ADJ_F = {
    'Very Common': 'commune',
    'Common': 'commune',
    'Uncommon': 'peu commune',
    'Rare': 'rare',
    'Legendary': 'légendaire',
}


def _resolve_lang(user, language=None) -> str:
    if language is not None:
        return normalize_language(language)
    return get_user_language(user)


def create_notification(user, notification_type, title, message='', data=None):
    return Notification.objects.create(
        user=user,
        notification_type=notification_type,
        title=title,
        message=message,
        data=data or {},
    )


def notify_level_up(user, old_level, new_level, language=None):
    lang = _resolve_lang(user, language)
    old_title = get_naturalist_title(old_level, language=lang)
    new_title = get_naturalist_title(new_level, language=lang)

    if lang == 'fr':
        if old_title == new_title:
            title = f'Niveau {new_level} atteint !'
            message = (
                f'Vous passez du niveau {old_level} au niveau {new_level} '
                f'au rang de {new_title.lower()}.'
            )
        else:
            title = f'Nouveau rang : {new_title}'
            message = (
                f'Vous passez du niveau {old_level} ({old_title}) '
                f'au niveau {new_level} ({new_title}).'
            )
    else:
        if old_title == new_title:
            title = f'Reached Level {new_level}!'
            message = (
                f'By order of the Royal Society, you have advanced from Level {old_level} '
                f'to Level {new_level} as {new_title}.'
            )
        else:
            title = f'Promoted to {new_title}!'
            message = (
                f'By order of the Royal Society, you have risen from Level {old_level} '
                f'({old_title}) to Level {new_level} ({new_title}).'
            )

    return create_notification(
        user=user,
        notification_type=Notification.TYPE_LEVEL_UP,
        title=title,
        message=message,
        data={
            'old_level': old_level,
            'new_level': new_level,
            'old_title': old_title,
            'new_title': new_title,
        },
    )


def notify_badge_unlocked(
    user,
    poster_id,
    poster_name,
    old_level,
    new_level,
    seen_count=None,
    total_count=None,
    language=None,
):
    if not new_level:
        return None
    lang = _resolve_lang(user, language)
    if lang == 'fr':
        level_fr = _BADGE_LEVELS_FR.get(new_level, str(new_level).lower())
        action_label = 'badge débloqué' if not old_level else 'badge amélioré'
        title = f'{poster_name} — {action_label} ({level_fr})'
        message = f'Vous avez obtenu le rang {level_fr} dans le guide « {poster_name} ».'
    else:
        action_label = 'Badge Unlocked' if not old_level else 'Badge Upgraded'
        title = f'{poster_name} — {new_level} {action_label}!'
        message = f'You achieved {new_level} rank in the {poster_name} Field Guide.'

    return create_notification(
        user=user,
        notification_type=Notification.TYPE_BADGE_UNLOCKED,
        title=title,
        message=message,
        data={
            'poster_id': poster_id,
            'poster_name': poster_name,
            'old_level': old_level,
            'new_level': new_level,
            'seen_count': seen_count,
            'total_count': total_count,
        },
    )


def notify_new_species(
    user,
    species,
    illustration_url=None,
    rarity=None,
    language=None,
):
    lang = _resolve_lang(user, language)
    species_name = species.get_display_name(lang)
    effective_rarity = rarity or species.rarity

    if lang == 'fr':
        if species.type == 'plant':
            adj = _FR_RARITY_ADJ_F.get(effective_rarity, 'commune')
            phrase = f'une plante {adj}'
            added = "l'avez ajoutée"
        elif species.type == 'insect':
            adj = _FR_RARITY_ADJ_M.get(effective_rarity, 'commun')
            phrase = f'un insecte {adj}'
            added = "l'avez ajouté"
        else:
            adj = _FR_RARITY_ADJ_M.get(effective_rarity, 'commun')
            phrase = f'un oiseau {adj}'
            added = "l'avez ajouté"
        title = f'Nouvelle espèce : {species_name}'
        message = f'Vous avez découvert {phrase} et {added} à votre carnet.'
    else:
        rarity_lower = effective_rarity.lower()
        article = 'an' if rarity_lower[:1] in ('a', 'e', 'i', 'o', 'u') else 'a'
        title = f'New Specimen: {species_name}'
        message = f'Discovered {article} {rarity_lower} {species.type} and added it to your journal.'

    return create_notification(
        user=user,
        notification_type=Notification.TYPE_NEW_SPECIES,
        title=title,
        message=message,
        data={
            'species_id': species.id,
            'species_name': species_name,
            'scientific_name': species.scientificNameWithoutAuthor,
            'species_type': species.type,
            'rarity': effective_rarity,
            'illustration_url': illustration_url,
        },
    )


def notify_quiz_completed(
    user,
    quiz,
    xp_total,
    correct_count,
    total_count,
    language=None,
):
    lang = _resolve_lang(user, language)
    if lang == 'fr':
        title = f'Examen terminé ({correct_count}/{total_count})'
        message = f"Vous avez gagné +{xp_total} XP lors de votre examen à l'université."
    else:
        title = f'Examination Completed ({correct_count}/{total_count})'
        message = f'You earned +{xp_total} XP from your University examination.'

    return create_notification(
        user=user,
        notification_type=Notification.TYPE_QUIZ_COMPLETED,
        title=title,
        message=message,
        data={
            'quiz_id': quiz.id,
            'xp_total': xp_total,
            'correct_count': correct_count,
            'total_count': total_count,
        },
    )


def check_observation_milestones(user, language=None):
    lang = _resolve_lang(user, language)
    species_count = (
        Observation.objects.filter(user=user, species__isnull=False)
        .values('species_id')
        .distinct()
        .count()
    )
    created = []
    existing_keys = set(
        Notification.objects.filter(
            user=user, notification_type=Notification.TYPE_MILESTONE
        ).values_list('data__milestone_key', flat=True)
    )
    milestones = SPECIES_MILESTONES_FR if lang == 'fr' else SPECIES_MILESTONES
    for threshold, label, description in milestones:
        milestone_key = f'species_{threshold}'
        if species_count >= threshold and milestone_key not in existing_keys:
            title = f'Palier atteint : {label}' if lang == 'fr' else f'Milestone: {label}'
            notif = create_notification(
                user=user,
                notification_type=Notification.TYPE_MILESTONE,
                title=title,
                message=description,
                data={
                    'milestone_key': milestone_key,
                    'threshold': threshold,
                    'species_count': species_count,
                },
            )
            created.append(notif)
    return created
