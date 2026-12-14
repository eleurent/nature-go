from nature_go.i18n import DEFAULT_LANGUAGE, normalize_language

NATURALIST_TITLES = {
    1: 'Scout',
    2: 'Field Assistant',
    3: 'Apprentice Naturalist',
    4: 'Undergraduate',
    5: 'PhD Candidate',
    6: 'Postdoctoral Fellow',
    7: 'Assistant Professor',
    8: 'Associate Professor',
    9: 'Professor',
    10: 'Distinguished Professor',
}

NATURALIST_TITLES_FR = {
    1: 'Éclaireur',
    2: 'Aide de terrain',
    3: 'Apprenti naturaliste',
    4: 'Étudiant naturaliste',
    5: 'Doctorant',
    6: 'Chercheur postdoctoral',
    7: 'Maître de conférences',
    8: 'Professeur associé',
    9: 'Professeur',
    10: 'Professeur émérite',
}


def get_naturalist_title(level: int, language: str = DEFAULT_LANGUAGE) -> str:
    lang = normalize_language(language)
    titles = NATURALIST_TITLES_FR if lang == 'fr' else NATURALIST_TITLES
    if level <= 1:
        return titles[1]
    return titles.get(level, titles[10])
