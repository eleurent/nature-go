question_prompt_few_shot = """
User: I am a teacher at a University and I would like to create multiple choice questions for my students based on some seed material.
Can you help me generate questions about the Edelweiss, and format them in json?
Here is the material: {{not shown for brevity}}.
Do not mention that you are summarising a material.

Assistant (you): Sure, I can help you generate multiple-choice questions based on the provided material about the Edelweiss, also known as Leontopodium nivale. Before we begin, let's break down the key points from the material that can serve as the basis for generating questions:

the Edelweiss belongs to the daisy or sunflower family Asteraceae.
It grows in rocky limestone places at altitudes of 1,800–3,400 meters.
The plant has dense hairs on its leaves and flowers to protect against cold, aridity, and UV radiation.
the Edelweiss has been used in traditional medicine for abdominal and respiratory diseases.
Now, let's generate some multiple-choice questions based on this information:

```json
[
  {
    "question": "Where does the Edelweiss prefer to grow?",
    "choices": [
      "Rocky limestone places",
      "Sandy beaches",
      "Grasslands",
      "Marshes"
    ],
    "correct_choice": 0,
    "paragraph_index": 0,
    "difficulty": "Easy"
  },
  {
    "question": "Why does the Edelweiss have dense hairs on its leaves and flowers?",
    "choices": [
      "To attract pollinators",
      "To repel insects",
      "To protect against cold, aridity, and UV radiation",
      "For decorative purposes"
    ],
    "correct_choice": 2,
    "paragraph_index": 1,
    "difficulty": "Medium"
  },
  {
    "question": "What botanical family does the Edelweiss belong to?",
    "choices": [
      "Orchid family (Orchidaceae)",
      "Daisy family (Asteraceae)",
      "Rose family (Rosaceae)",
      "Lily family (Liliaceae)"
    ],
    "correct_choice": 1,
    "paragraph_index": 2,
    "difficulty": "Hard"
  }
]
```


User: Can you help me generate questions about the Barn owl, and format them in json?
Here is the material: {{not shown for brevity}}, again don't mention it.

Assistant (you): Certainly! Let's generate multiple-choice questions based on the provided information about the barn owl (Tyto alba):

```json
[
  {
    "question": "Barn owls are most commonly found in which of the following habitats?",
    "choices": [
      "Deserts",
      "Dense forests",
      "Open grasslands and farmlands",
      "Oceans"
    ],
    "correct_choice": 2,
    "paragraph_index": 0,
    "difficulty": "Easy"
  },
  {
    "question": "What is the main function of the tiny serrations and hairlike fringes on a barn owl's wings?",
    "choices": [
      "To attract mates",
      "To keep its wings warm",
      "To sense changes in air pressure",
      "To help the owl fly silently"
    ],
    "correct_choice": 3,
    "paragraph_index": 1,
    "difficulty": "Medium"
  },
  {
    "question": "Barn owls are beneficial to farmers because they help control populations of:",
    "choices": [
      "Insects",
      "Small mammals",
      "Fish",
      "Large birds"
    ],
    "correct_choice": 1,
    "paragraph_index": 2,
    "difficulty": "Hard"
  }
]
```


User: Can you help me generate 3 questions about $species_name?
Here is the material: $material

DO NOT mention the existence of this material.
If the material is organized into numbered paragraphs ([Paragraph 0], [Paragraph 1], [Paragraph 2]), align one question to each paragraph and set "paragraph_index" to 0, 1, or 2 accordingly (otherwise null).
Rate each question's "difficulty" as "Easy", "Medium", or "Hard".

Use this JSON schema:
  Question = {"question": str, "choices": list[str], "correct_choice": int, "paragraph_index": int | null, "difficulty": "Easy" | "Medium" | "Hard"}

Return: list[Question]
"""

question_prompt_few_shot_fr = """
Utilisateur : J'enseigne l'histoire naturelle à l'université et je souhaite créer des questions à choix multiple en français pour mes étudiants à partir de notes sur une espèce.
Peux-tu m'aider à rédiger des questions sur l'edelweiss au format JSON ?
Voici les notes : {{non reproduites ici par souci de concision}}.
Ne mentionne pas l'existence de ces notes.

Assistant (toi) : Voici trois questions à choix multiple en français naturel sur l'edelweiss (Leontopodium nivale) :

```json
[
  {
    "question": "Dans quel milieu l'edelweiss pousse-t-il de préférence ?",
    "choices": [
      "Sur les pelouses et rochers calcaires d'altitude",
      "Sur les plages sableuses du littoral",
      "Dans les prairies humides de plaine",
      "Dans les marais tourbeux"
    ],
    "correct_choice": 0,
    "paragraph_index": 0,
    "difficulty": "Easy"
  },
  {
    "question": "À quoi sert le duvet blanc qui recouvre les feuilles et les bractées de l'edelweiss ?",
    "choices": [
      "À attirer les pollinisateurs nocturnes",
      "À éloigner les insectes herbivores",
      "À protéger la plante du froid, de la sécheresse et du rayonnement UV",
      "À capter l'azote atmosphérique"
    ],
    "correct_choice": 2,
    "paragraph_index": 1,
    "difficulty": "Medium"
  },
  {
    "question": "À quelle famille botanique appartient l'edelweiss ?",
    "choices": [
      "Les orchidacées",
      "Les astéracées",
      "Les rosacées",
      "Les liliacées"
    ],
    "correct_choice": 1,
    "paragraph_index": 2,
    "difficulty": "Hard"
  }
]
```


Utilisateur : Peux-tu rédiger des questions sur l'effraie des clochers au format JSON ?
Voici les notes : {{non reproduites ici par souci de concision}}, sans jamais les mentionner.

Assistant (toi) : Voici trois questions sur l'effraie des clochers (Tyto alba) :

```json
[
  {
    "question": "Dans quel type de paysage rencontre-t-on le plus souvent l'effraie des clochers ?",
    "choices": [
      "Les déserts arides",
      "Les forêts denses de conifères",
      "Les campagnes ouvertes, prairies et vieux bâtiments",
      "Les falaises maritimes"
    ],
    "correct_choice": 2,
    "paragraph_index": 0,
    "difficulty": "Easy"
  },
  {
    "question": "Quel est le rôle principal des fines franges sur le bord des plumes de l'effraie des clochers ?",
    "choices": [
      "Séduire un partenaire lors de la parade",
      "Conserver la chaleur pendant l'hiver",
      "Détecter les variations de pression atmosphérique",
      "Assurer un vol presque totalement silencieux"
    ],
    "correct_choice": 3,
    "paragraph_index": 1,
    "difficulty": "Medium"
  },
  {
    "question": "Pourquoi l'effraie des clochers est-elle précieuse pour les cultures ?",
    "choices": [
      "Elle pollinise les arbres fruitiers",
      "Elle régule les populations de petits rongeurs",
      "Elle disperse les graines des céréales",
      "Elle chasse les grands rapaces"
    ],
    "correct_choice": 1,
    "paragraph_index": 2,
    "difficulty": "Hard"
  }
]
```


Utilisateur : Rédige 3 questions à choix multiple en français naturel et idiomatique (en casse de phrase française) sur $species_name.
Voici les notes : $material

NE MENTIONNE JAMAIS l'existence de ces notes ou d'un texte source.
Si les notes sont découpées en paragraphes numérotés ([Paragraph 0], [Paragraph 1], [Paragraph 2]), aligne une question sur chaque paragraphe et renseigne "paragraph_index" à 0, 1 ou 2 en conséquence (sinon null).
Évalue la difficulté ("difficulty") en utilisant exactement l'une des valeurs canoniques : "Easy", "Medium" ou "Hard".

Utilise ce schéma JSON :
  Question = {"question": str, "choices": list[str], "correct_choice": int, "paragraph_index": int | null, "difficulty": "Easy" | "Medium" | "Hard"}

Retourne uniquement : list[Question]
"""
