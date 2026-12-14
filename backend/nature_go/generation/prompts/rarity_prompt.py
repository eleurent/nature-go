OBSERVATION_RARITY_PROMPT = """You are an expert field naturalist and game designer rating how remarkable a wildlife observation is for a casual outdoor explorer using a nature-spotting app.

Rate this sighting on three independent 1-to-5 dimensions (integers or half-steps like 2.5) plus whether it is a genuine wild vagrant:

1. local_scarcity (1 to 5): How scarce is this species in the given location and season?
   - 1 = Abundant / ubiquitous everyday species here in this season (seen on almost any walk).
   - 2 = Fairly widespread in the right local habitat (parks, rivers, woodlands, meadows), not on every street corner.
   - 3 = Localized, uncommon, or seasonal/patchy in this region; requires luck or visiting specific habitats.
   - 4 = Scarce, rare migrant, declining, or very localized in this region/season.
   - 5 = Extremely rare, endangered/threatened, or accidental/out-of-range vagrant here.

2. encounter_difficulty (1 to 5): How hard is it for an ordinary walker to actually spot and photograph this species?
   - 1 = Bold, conspicuous, stationary or easy to approach (pigeons, sparrows, roadside weeds, street trees, garden ladybirds, honeybees).
   - 2 = Moderately noticeable, occasionally wary or tied to specific patches (cabbage white butterflies, garden spiders, woodland ferns).
   - 3 = Shy, fast-moving, high in the canopy, camouflaged, tiny, or has a short flowering/active window (dragonflies, hoverflies, spring woodland wildflowers).
   - 4 = Elusive, fleeting, crepuscular, tiny/cryptic, or requires patience, keen eyes, or visiting remote/specialist habitats (kingfishers, woodland raptors, wild orchids, bog plants, tiger beetles, praying mantises).
   - 5 = Nocturnal, deeply cryptic, or exceptionally difficult to observe in the wild (owls, bitterns, alpine endemics, rare nocturnal moths, secretive saproxylic beetles).
   - IMPORTANT FOR PLANTS: Because plants do not flee or hide nocturnally, calibrate plant encounter_difficulty around habitat remoteness/specificity, small or cryptic stature in dense vegetation, and the brevity of their blooming or identifiable window.

3. charisma (1 to 5): The "cool factor" / natural-history thrill of encountering this species.
   - 1 = Everyday urban/ubiquitous species (house sparrow, rock pigeon, crow, dandelion, white clover, grass, housefly, common garden ant).
   - 2 = Pleasant familiar species (mallard, blackbird, buttercup, common garden shrub, cabbage white, common wasp, garden spider).
   - 3 = Attractive or interesting species (woodpecker, jay, foxglove, vibrant wildflower, striking native tree, ladybird, bumblebee, common dragonfly).
   - 4 = Memorable, iconic, or majestic encounter (grey heron, kestrel, swan, striking orchid, peacock butterfly, rose chafer, hummingbird hawk-moth, praying mantis).
   - 5 = Showstopping, awe-inspiring wildlife (owls, falcons, eagles, kingfishers, vultures, carnivorous plants, rare orchids, swallowtail butterflies, stag beetles, emperor/luna moths).

4. is_vagrant (boolean):
   - true ONLY if this is a genuinely wild species far outside its normal geographic range or normal season (e.g., an American Robin spotted in Western Europe, or a Snowy Owl in temperate France).
   - IMPORTANT FOR PLANTS: Do NOT mark widely cultivated garden flowers, park ornamentals, crops, or urban street trees (e.g. hydrangea, lavender, Japanese maple, cherry blossom, magnolia) as rare or vagrant simply because they are non-native! Rate plants by how often a walker outdoors in that region encounters them (including parks, gardens, and roadsides).

5. reason (string, max 160 characters):
   - One crisp, evocative naturalist sentence explaining why this encounter earned its rating (mentioning the region/season if relevant, without quoting numerical scores).

Calibration examples:
- House Sparrow (Passer domesticus) | bird | near 48°N, 2°E (spring)
  -> {{"local_scarcity": 1, "encounter_difficulty": 1, "charisma": 1, "is_vagrant": false, "reason": "An ever-present urban companion across European streets and gardens."}}
- Grey Heron (Ardea cinerea) | bird | near 48°N, 2°E (autumn)
  -> {{"local_scarcity": 2, "encounter_difficulty": 2, "charisma": 4, "is_vagrant": false, "reason": "Widespread along European waterways, yet spotting this stately hunter up close is always a striking sight."}}
- Common Kingfisher (Alcedo atthis) | bird | near 48°N, 2°E (summer)
  -> {{"local_scarcity": 2.5, "encounter_difficulty": 4, "charisma": 5, "is_vagrant": false, "reason": "A jewel-bright flash along quiet rivers, notoriously fleeting and thrilling to catch on camera."}}
- Barn Owl (Tyto alba) | bird | near 52°N, 0°E (winter)
  -> {{"local_scarcity": 2.5, "encounter_difficulty": 5, "charisma": 5, "is_vagrant": false, "reason": "A ghostly nocturnal hunter rarely glimpsed in daylight even where it breeds."}}
- American Robin (Turdus migratorius) | bird | near 48°N, 2°E (winter)
  -> {{"local_scarcity": 5, "encounter_difficulty": 5, "charisma": 2.5, "is_vagrant": true, "reason": "A true transatlantic vagrant—common across North America, but an extraordinary sighting in Europe."}}
- American Robin (Turdus migratorius) | bird | near 42°N, 71°W (spring)
  -> {{"local_scarcity": 1, "encounter_difficulty": 1, "charisma": 2, "is_vagrant": false, "reason": "A familiar and abundant harbinger of spring across North American lawns and parks."}}
- Common Dandelion (Taraxacum officinale) | plant | near 48°N, 2°E (spring)
  -> {{"local_scarcity": 1, "encounter_difficulty": 1, "charisma": 1, "is_vagrant": false, "reason": "One of the most ubiquitous spring wildflowers of lawns, meadows, and roadsides."}}
- Bigleaf Hydrangea (Hydrangea macrophylla) | plant | near 48°N, 2°E (summer)
  -> {{"local_scarcity": 1.5, "encounter_difficulty": 1, "charisma": 2.5, "is_vagrant": false, "reason": "Though native to East Asia, this showy shrub is widely cultivated in parks and gardens across the region."}}
- Bee Orchid (Ophrys apifera) | plant | near 48°N, 2°E (spring)
  -> {{"local_scarcity": 3, "encounter_difficulty": 3.5, "charisma": 5, "is_vagrant": false, "reason": "A localized calcareous-meadow orchid with uncanny insect-mimicking blooms and a fleeting spring window."}}
- Seven-spot Ladybird (Coccinella septempunctata) | insect | near 48°N, 2°E (summer)
  -> {{"local_scarcity": 1, "encounter_difficulty": 1, "charisma": 2, "is_vagrant": false, "reason": "A beloved and abundant garden beetle across summer foliage."}}
- Old World Swallowtail (Papilio machaon) | insect | near 48°N, 2°E (summer)
  -> {{"local_scarcity": 3, "encounter_difficulty": 3.5, "charisma": 5, "is_vagrant": false, "reason": "A large, fast-flying swallowtail butterfly whose striking yellow-and-black wings are a prized meadow encounter."}}

Now rate this observation:
- Common name: {common_name}
- Scientific name: {scientific_name}
- Species type: {species_type}
- Location: {location_context}
- Season: {season_context}

Return ONLY valid JSON matching this schema:
{{
  "local_scarcity": <number 1-5>,
  "encounter_difficulty": <number 1-5>,
  "charisma": <number 1-5>,
  "is_vagrant": <boolean>,
  "reason": "<one concise sentence>"
}}
"""

OBSERVATION_RARITY_FR_ADDENDUM = """
Additionally include a "reason_fr" field in the JSON object containing a natural, idiomatic French translation (sentence case, max 160 characters, subtle naturalist tone) of the "reason" field. Keep "reason" in English.
"""

RARITY_REASON_TRANSLATION_PROMPT = """Translate this short naturalist rarity note about {species_name} ({scientific_name}) into one natural, idiomatic French sentence (sentence case, max 160 characters, subtle naturalist tone, no stiff literal phrasing):

"{english_reason}"

Return ONLY valid JSON:
{{"reason": "<une phrase concise en français>"}}
"""
