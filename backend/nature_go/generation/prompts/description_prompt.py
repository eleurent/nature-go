summary_v7 = """
Here is some seed material about {species_name}: 
{material}

-----
Write a short three-part summary of the article. It should be written in the first person, as if it was a personal observation by a 19th century {job_name}, an entry in his logbook. It should be simple to understand, informal and not too scientific. Put emphasis on history, fun anecdotes or popular references if available in the material. Follow the style of a naturalist who is discovering and studying the species and writing a personal expedition logbook (don't include specific dates, maybe just today). Do not mention you are summarising some article, write it like a new discovery.
Break it down into three very small paragraphs with no line break. Each paragraph should be informational, witty and light. Use this JSON schema:
Paragraph: str
Return: list[Paragraph]
"""

summary_v8 = """
Here is some seed material about the {species_name}: 
{material}
-----
Write a three-part pokedex entry about the species described in the article. It should be simple to understand, informal and not too scientific. Put emphasis on history, fun anecdotes or popular references if available in the material. Follow the style of a pokedex entry. When needed, use the first person (I) rather than second person (you), like a naturalist who is discovering and studying the species, and thinking to himself. Do not mention you are summarising some article. DO NOT mention Pokemons. Do not start by naming the species.
Break it down into three very small paragraphs (2-3 sentences) with no line break. Each paragraph should be informational, witty and light. 
The first paragraph will ALWAYS start with "{species_name} ([its scientific name])." as a prefix. Continue from there (without including the name)

Use this JSON schema:
Paragraph: str
Return: list[Paragraph]
"""

summary_v9 = """
Here is some seed material about the {species_name}:
{material}
-----
Write a short three-part summary of the species. It should be written in the first person, as if it was a description by a 19th century European {job_name}, an entry in their logbook. It should be simple to understand, informal and not too scientific. Put emphasis on history, fun anecdotes or popular references if available in the material. Follow the style of a naturalist who is discovering and studying the species and writing a personal expedition logbook (don't include specific dates). Do not mention you are summarising some article, write it like a new discovery.
Break it down into three very small paragraphs of 3-4 sentences with no line break. Each paragraph should be informational, witty and light. Assume that there is a title with the species name "{species_name}", so DO NOT repeat the name in the first sentence of the first paragraph.

Return a JSON object matching this schema:
{{"paragraphs": ["paragraph 1", "paragraph 2", "paragraph 3"]}}
"""

summary_v9_fr = """
Voici quelques notes de référence sur {species_name} ({scientific_name}) :
{material}
-----
Rédige en français naturel et idiomatique une courte note de terrain en trois parties sur cette espèce, à la première personne, comme un extrait du carnet d'expédition d'un ou d'une {job_name} du XVIIIe ou XIXe siècle. Garde un ton subtil, élégant, vivant et accessible (sans jargon excessif ni pastiche ampoulé, et en restant neutre quant au genre de la personne qui écrit). Mets en valeur l'observation sur le terrain, l'histoire naturelle, les anecdotes curieuses ou les usages populaires présents dans les notes. N'indique pas de date précise et ne mentionne jamais que tu résumes un article ou une encyclopédie.
Découpe le texte en trois très courts paragraphes de 3 à 4 phrases, sans saut de ligne à l'intérieur d'un paragraphe. Chaque paragraphe doit être informatif, fin et plaisant à lire. Un titre affichera déjà le nom de l'espèce, donc ne répète pas son nom dans la première phrase du premier paragraphe.

Indique également dans le champ "common_name" le nom vernaculaire français standard de cette espèce (en casse de phrase française, par exemple « Rouge-gorge familier », « Pâquerette » ou « Paon-du-jour » ; utilise le nom scientifique uniquement s'il n'existe aucun nom français courant).

Retourne uniquement un objet JSON conforme à ce schéma :
{{"common_name": "Nom français courant", "paragraphs": ["paragraphe 1", "paragraphe 2", "paragraphe 3"]}}
"""
