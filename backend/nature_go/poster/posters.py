"""Poster configurations - all use scientific names for species lookup.

Each poster has:
- species: Core species displayed in the poster UI (20-30 species target)
- species_extended: Additional worldwide species that count for progress (bonus)
"""

POSTERS = {
    # ============================================================
    # BIRDS
    # ============================================================
    # --- Birds: Regional ---
    "birds_us": {
        "name": "United States",
        "type": "bird",
        "icon": "🇺🇸",
        "species": [
            "Turdus migratorius",  # American Robin
            "Cardinalis cardinalis",  # Northern Cardinal
            "Cyanocitta cristata",  # Blue Jay
            "Sialia sialis",  # Eastern Bluebird
            "Haemorhous mexicanus",  # House Finch
            "Poecile atricapillus",  # Black-capped Chickadee
            "Corvus brachyrhynchos",  # American Crow
            "Mimus polyglottos",  # Northern Mockingbird
            "Zenaida macroura",  # Mourning Dove
            "Buteo jamaicensis",  # Red-tailed Hawk
            "Junco hyemalis",  # Dark-eyed Junco
            "Spinus tristis",  # American Goldfinch
            "Agelaius phoeniceus",  # Red-winged Blackbird
            "Archilochus colubris",  # Ruby-throated Hummingbird
            "Anas platyrhynchos",  # Mallard
            "Branta canadensis",  # Canada Goose
            "Melospiza melodia",  # Song Sparrow
            "Thryothorus ludovicianus",  # Carolina Wren
            "Baeolophus bicolor",  # Tufted Titmouse
            "Sitta carolinensis",  # White-breasted Nuthatch
            "Dryobates pubescens",  # Downy Woodpecker
            "Melanerpes carolinus",  # Red-bellied Woodpecker
            "Sturnus vulgaris",  # European Starling
            "Passer domesticus",  # House Sparrow
            "Haliaeetus leucocephalus",  # Bald Eagle
        ],
        "species_extended": [
            "Cathartes aura",  # Turkey Vulture
            "Quiscalus quiscula",  # Common Grackle
            "Molothrus ater",  # Brown-headed Cowbird
            "Setophaga petechia",  # Yellow Warbler
            "Spizella passerina",  # Chipping Sparrow
            "Zonotrichia albicollis",  # White-throated Sparrow
            "Pipilo erythrophthalmus",  # Eastern Towhee
            "Icterus galbula",  # Baltimore Oriole
            "Calypte anna",  # Anna's Hummingbird
            "Selasphorus rufus",  # Rufous Hummingbird
            "Accipiter cooperii",  # Cooper's Hawk
            "Ardea herodias",  # Great Blue Heron
            "Regulus satrapa",  # Golden-crowned Kinglet
            "Vireo olivaceus",  # Red-eyed Vireo
            "Melanerpes formicivorus",  # Acorn Woodpecker
            "Bombycilla cedrorum",  # Cedar Waxwing
            "Meleagris gallopavo",  # Wild Turkey
            "Callipepla californica",  # California Quail
            "Sialia mexicana",  # Western Bluebird
            "Cyanocitta stelleri",  # Steller's Jay
        ],
    },
    "birds_uk": {
        "name": "United Kingdom",
        "type": "bird",
        "icon": "🇬🇧",
        "species": [
            "Erithacus rubecula",  # European Robin
            "Passer domesticus",  # House Sparrow
            "Cyanistes caeruleus",  # Blue Tit
            "Parus major",  # Great Tit
            "Turdus merula",  # Blackbird
            "Fringilla coelebs",  # Chaffinch
            "Columba palumbus",  # Woodpigeon
            "Pica pica",  # Magpie
            "Corvus corone",  # Carrion Crow
            "Carduelis carduelis",  # Goldfinch
            "Aegithalos caudatus",  # Long-tailed Tit
            "Troglodytes troglodytes",  # Wren
            "Sturnus vulgaris",  # Starling
            "Turdus philomelos",  # Song Thrush
            "Milvus milvus",  # Red Kite
            "Buteo buteo",  # Buzzard
            "Sitta europaea",  # Nuthatch
            "Ardea cinerea",  # Grey Heron
            "Anas platyrhynchos",  # Mallard
            "Periparus ater",  # Coal Tit
            "Dendrocopos major",  # Great Spotted Woodpecker
            "Picus viridis",  # Green Woodpecker
            "Garrulus glandarius",  # Jay
            "Coloeus monedula",  # Jackdaw
            "Corvus frugilegus",  # Rook
        ],
        "species_extended": [
            "Poecile palustris",  # Marsh Tit
            "Certhia familiaris",  # Treecreeper
            "Turdus viscivorus",  # Mistle Thrush
            "Prunella modularis",  # Dunnock
            "Chloris chloris",  # Greenfinch
            "Pyrrhula pyrrhula",  # Bullfinch
            "Streptopelia decaocto",  # Collared Dove
            "Falco tinnunculus",  # Kestrel
            "Cygnus olor",  # Mute Swan
            "Branta canadensis",  # Canada Goose
            "Phasianus colchicus",  # Pheasant
            "Regulus regulus",  # Goldcrest
            "Motacilla alba",  # Pied Wagtail
        ],
    },
    "birds_france": {
        "name": "France",
        "type": "bird",
        "icon": "🇫🇷",
        "species": [
            "Erithacus rubecula",  # European Robin
            "Passer domesticus",  # House Sparrow
            "Cyanistes caeruleus",  # Blue Tit
            "Parus major",  # Great Tit
            "Turdus merula",  # Blackbird
            "Fringilla coelebs",  # Chaffinch
            "Columba palumbus",  # Woodpigeon
            "Pica pica",  # Magpie
            "Carduelis carduelis",  # Goldfinch
            "Upupa epops",  # Hoopoe
            "Merops apiaster",  # Bee-eater
            "Hirundo rustica",  # Barn Swallow
            "Apus apus",  # Common Swift
            "Milvus milvus",  # Red Kite
            "Buteo buteo",  # Buzzard
            "Serinus serinus",  # Serin
            "Garrulus glandarius",  # Jay
            "Sturnus vulgaris",  # Starling
            "Phoenicurus ochruros",  # Black Redstart
            "Motacilla alba",  # White Wagtail
            "Delichon urbicum",  # House Martin
            "Falco tinnunculus",  # Kestrel
            "Ardea cinerea",  # Grey Heron
            "Anas platyrhynchos",  # Mallard
            "Cygnus olor",  # Mute Swan
        ],
        "species_extended": [
            "Chroicocephalus ridibundus",  # Black-headed Gull
            "Corvus corone",  # Carrion Crow
            "Turdus philomelos",  # Song Thrush
            "Streptopelia turtur",  # Turtle Dove
            "Circus aeruginosus",  # Marsh Harrier
            "Ardea alba",  # Great Egret
            "Egretta garzetta",  # Little Egret
            "Alcedo atthis",  # Kingfisher
            "Dendrocopos major",  # Great Spotted Woodpecker
            "Sylvia atricapilla",  # Blackcap
        ],
    },
    # --- Birds: Types ---
    "birds_corvids": {
        "name": "Corvids",
        "type": "bird",
        "icon": "🪶",
        "species": [
            "Corvus corax",  # Common Raven
            "Corvus corone",  # Carrion Crow
            "Corvus cornix",  # Hooded Crow
            "Pica pica",  # Magpie
            "Garrulus glandarius",  # Jay
            "Coloeus monedula",  # Jackdaw
            "Corvus frugilegus",  # Rook
            "Pyrrhocorax pyrrhocorax",  # Red-billed Chough
            "Pyrrhocorax graculus",  # Alpine Chough
            "Nucifraga caryocatactes",  # Spotted Nutcracker
            "Cyanopica cooki",  # Iberian Magpie
            "Perisoreus infaustus",  # Siberian Jay
            "Corvus splendens",  # House Crow
        ],
        "species_extended": [
            # American corvids
            "Corvus brachyrhynchos",  # American Crow
            "Corvus ossifragus",  # Fish Crow
            "Corvus cryptoleucus",  # Chihuahuan Raven
            "Cyanocitta cristata",  # Blue Jay
            "Cyanocitta stelleri",  # Steller's Jay
            "Aphelocoma californica",  # California Scrub-Jay
            "Nucifraga columbiana",  # Clark's Nutcracker
            "Pica hudsonia",  # Black-billed Magpie
            "Corvus hawaiiensis",  # Hawaiian Crow
            "Gymnorhinus cyanocephalus",  # Pinyon Jay
        ],
    },
    "birds_owls": {
        "name": "Owls",
        "type": "bird",
        "icon": "🦉",
        "species": [
            "Tyto alba",  # Barn Owl
            "Bubo bubo",  # Eurasian Eagle-owl
            "Athene noctua",  # Little Owl
            "Strix aluco",  # Tawny Owl
            "Asio otus",  # Long-eared Owl
            "Asio flammeus",  # Short-eared Owl
            "Glaucidium passerinum",  # Eurasian Pygmy Owl
            "Bubo scandiacus",  # Snowy Owl
            "Otus scops",  # Eurasian Scops Owl
            "Aegolius funereus",  # Boreal Owl
            "Strix uralensis",  # Ural Owl
            "Strix nebulosa",  # Great Grey Owl
            "Surnia ulula",  # Northern Hawk-owl
        ],
        "species_extended": [
            # American owls
            "Bubo virginianus",  # Great Horned Owl
            "Strix varia",  # Barred Owl
            "Megascops asio",  # Eastern Screech-owl
            "Aegolius acadicus",  # Northern Saw-whet Owl
            "Athene cunicularia",  # Burrowing Owl
            "Megascops kennicottii",  # Western Screech Owl
            "Glaucidium gnoma",  # Northern Pygmy Owl
            "Strix occidentalis",  # Spotted Owl
        ],
    },
    "birds_waterfowl": {
        "name": "Waterfowl",
        "type": "bird",
        "icon": "🦆",
        "species": [
            "Anas platyrhynchos",  # Mallard
            "Cygnus olor",  # Mute Swan
            "Cygnus cygnus",  # Whooper Swan
            "Branta canadensis",  # Canada Goose
            "Anser anser",  # Greylag Goose
            "Aythya fuligula",  # Tufted Duck
            "Aythya ferina",  # Common Pochard
            "Tadorna tadorna",  # Shelduck
            "Bucephala clangula",  # Common Goldeneye
            "Mergus merganser",  # Goosander
            "Anas crecca",  # Eurasian Teal
            "Cygnus columbianus",  # Tundra Swan
            "Anser albifrons",  # Greater White-fronted Goose
            "Branta bernicla",  # Brent Goose
            "Branta leucopsis",  # Barnacle Goose
            "Aythya marila",  # Greater Scaup
            "Somateria mollissima",  # Common Eider
            "Mareca strepera",  # Gadwall
            "Anas acuta",  # Northern Pintail
            "Spatula clypeata",  # Northern Shoveler
        ],
        "species_extended": [
            # American waterfowl
            "Aix sponsa",  # Wood Duck
            "Anas rubripes",  # American Black Duck
            "Bucephala albeola",  # Bufflehead
            "Lophodytes cucullatus",  # Hooded Merganser
            "Oxyura jamaicensis jamaicensis",  # Ruddy Duck
            "Aix galericulata",  # Mandarin Duck
            "Mergellus albellus",  # Smew
            "Clangula hyemalis",  # Long-tailed Duck
            "Melanitta nigra",  # Common Scoter
        ],
    },
    "birds_raptors": {
        "name": "Raptors",
        "type": "bird",
        "icon": "🦅",
        "species": [
            "Buteo buteo",  # Common Buzzard
            "Milvus milvus",  # Red Kite
            "Accipiter nisus",  # Sparrowhawk
            "Accipiter gentilis",  # Northern Goshawk
            "Falco tinnunculus",  # Kestrel
            "Falco peregrinus",  # Peregrine Falcon
            "Circus aeruginosus",  # Marsh Harrier
            "Haliaeetus albicilla",  # White-tailed Eagle
            "Aquila chrysaetos",  # Golden Eagle
            "Pandion haliaetus",  # Osprey
            "Milvus migrans",  # Black Kite
            "Circus cyaneus",  # Hen Harrier
            "Pernis apivorus",  # Honey Buzzard
            "Buteo lagopus",  # Rough-legged Buzzard
            "Falco subbuteo",  # Hobby
            "Falco columbarius",  # Merlin
            "Gyps fulvus",  # Griffon Vulture
            "Neophron percnopterus",  # Egyptian Vulture
            "Circaetus gallicus",  # Short-toed Snake Eagle
            "Hieraaetus pennatus",  # Booted Eagle
        ],
        "species_extended": [
            # American raptors
            "Buteo jamaicensis",  # Red-tailed Hawk
            "Buteo lineatus",  # Red-shouldered Hawk
            "Accipiter cooperii",  # Cooper's Hawk
            "Haliaeetus leucocephalus",  # Bald Eagle
            "Cathartes aura",  # Turkey Vulture
            "Falco sparverius",  # American Kestrel
            "Buteo swainsoni",  # Swainson's Hawk
            "Circus hudsonius",  # Northern Harrier
            "Aquila heliaca",  # Imperial Eagle
        ],
    },
    "birds_waders": {
        "name": "Waders & Herons",
        "type": "bird",
        "icon": "🦩",
        "species": [
            "Ardea cinerea",  # Grey Heron
            "Ardea alba",  # Great Egret
            "Egretta garzetta",  # Little Egret
            "Ciconia ciconia",  # White Stork
            "Grus grus",  # Common Crane
            "Vanellus vanellus",  # Lapwing
            "Haematopus ostralegus",  # Oystercatcher
            "Recurvirostra avosetta",  # Avocet
            "Numenius arquata",  # Curlew
            "Limosa limosa",  # Black-tailed Godwit
            "Botaurus stellaris",  # Bittern
            "Bubulcus ibis",  # Cattle Egret
            "Nycticorax nycticorax",  # Night Heron
            "Pluvialis apricaria",  # Golden Plover
            "Charadrius hiaticula",  # Ringed Plover
            "Tringa totanus",  # Redshank
            "Tringa nebularia",  # Greenshank
            "Actitis hypoleucos",  # Common Sandpiper
            "Gallinago gallinago",  # Common Snipe
            "Himantopus himantopus",  # Black-winged Stilt
            "Ciconia nigra",  # Black Stork
            "Platalea leucorodia",  # Eurasian Spoonbill
        ],
        "species_extended": [
            # American waders
            "Ardea herodias",  # Great Blue Heron
            "Egretta thula",  # Snowy Egret
            "Butorides virescens",  # Green Heron
            "Charadrius vociferus",  # Killdeer
            "Actitis macularius",  # Spotted Sandpiper
            "Tringa melanoleuca",  # Greater Yellowlegs
            "Antigone canadensis",  # Sandhill Crane
            "Nyctanassa violacea",  # Yellow-crowned Night Heron
            "Eudocimus albus",  # White Ibis
            "Plegadis falcinellus",  # Glossy Ibis
        ],
    },
    "birds_songbirds": {
        "name": "Songbirds",
        "type": "bird",
        "icon": "🎵",
        "species": [
            "Erithacus rubecula",  # European Robin
            "Turdus merula",  # Blackbird
            "Turdus philomelos",  # Song Thrush
            "Luscinia megarhynchos",  # Nightingale
            "Troglodytes troglodytes",  # Wren
            "Prunella modularis",  # Dunnock
            "Fringilla coelebs",  # Chaffinch
            "Carduelis carduelis",  # Goldfinch
            "Alauda arvensis",  # Skylark
            "Sylvia atricapilla",  # Blackcap
            "Phoenicurus phoenicurus",  # Common Redstart
            "Saxicola rubicola",  # European Stonechat
            "Oenanthe oenanthe",  # Northern Wheatear
            "Acrocephalus scirpaceus",  # Reed Warbler
            "Phylloscopus collybita",  # Chiffchaff
            "Phylloscopus trochilus",  # Willow Warbler
            "Regulus regulus",  # Goldcrest
            "Emberiza citrinella",  # Yellowhammer
            "Anthus pratensis",  # Meadow Pipit
            "Hirundo rustica",  # Barn Swallow
        ],
        "species_extended": [
            # American songbirds
            "Turdus migratorius",  # American Robin
            "Sialia sialis",  # Eastern Bluebird
            "Mimus polyglottos",  # Northern Mockingbird
            "Cardinalis cardinalis",  # Northern Cardinal
            "Spinus tristis",  # American Goldfinch
            "Melospiza melodia",  # Song Sparrow
            "Setophaga petechia",  # Yellow Warbler
            "Catharus guttatus",  # Hermit Thrush
            "Hylocichla mustelina",  # Wood Thrush
            "Sialia mexicana",  # Western Bluebird
        ],
    },
    # --- Birds: NEW Type Posters ---
    "birds_seabirds": {
        "name": "Seabirds",
        "type": "bird",
        "icon": "🌊",
        "species": [
            "Fratercula arctica",  # Atlantic Puffin
            "Morus bassanus",  # Northern Gannet
            "Uria aalge",  # Common Guillemot
            "Alca torda",  # Razorbill
            "Rissa tridactyla",  # Black-legged Kittiwake
            "Fulmarus glacialis",  # Northern Fulmar
            "Phalacrocorax carbo",  # Great Cormorant
            "Phalacrocorax aristotelis",  # European Shag
            "Sterna hirundo",  # Common Tern
            "Sterna paradisaea",  # Arctic Tern
            "Larus argentatus",  # Herring Gull
            "Larus fuscus",  # Lesser Black-backed Gull
            "Larus marinus",  # Great Black-backed Gull
            "Larus canus",  # Common Gull
            "Chroicocephalus ridibundus",  # Black-headed Gull
            "Cepphus grylle",  # Black Guillemot
            "Alle alle",  # Little Auk
            "Hydrobates pelagicus",  # European Storm Petrel
            "Stercorarius skua",  # Great Skua
            "Stercorarius parasiticus",  # Arctic Skua
        ],
        "species_extended": [
            # American seabirds
            "Pelecanus occidentalis",  # Brown Pelican
            "Larus delawarensis",  # Ring-billed Gull
            "Thalasseus maximus",  # Royal Tern
            "Pelecanus erythrorhynchos",  # American White Pelican
            "Sula leucogaster",  # Brown Booby
            "Puffinus puffinus",  # Manx Shearwater
        ],
    },
    "birds_colorful": {
        "name": "Colorful Birds",
        "type": "bird",
        "icon": "🌈",
        "species": [
            "Alcedo atthis",  # Common Kingfisher
            "Merops apiaster",  # European Bee-eater
            "Upupa epops",  # Hoopoe
            "Coracias garrulus",  # European Roller
            "Picus viridis",  # Green Woodpecker
            "Garrulus glandarius",  # Jay
            "Carduelis carduelis",  # Goldfinch
            "Pyrrhula pyrrhula",  # Bullfinch
            "Phoenicurus phoenicurus",  # Common Redstart
            "Oriolus oriolus",  # Golden Oriole
            "Sitta europaea",  # Nuthatch
            "Chloris chloris",  # Greenfinch
            "Linaria cannabina",  # Common Linnet
            "Loxia curvirostra",  # Red Crossbill
            "Emberiza citrinella",  # Yellowhammer
            "Motacilla cinerea",  # Grey Wagtail
            "Motacilla flava",  # Yellow Wagtail
            "Dendrocopos major",  # Great Spotted Woodpecker
            "Erithacus rubecula",  # European Robin
            "Parus major",  # Great Tit
        ],
        "species_extended": [
            # American colorful birds
            "Cardinalis cardinalis",  # Northern Cardinal
            "Cyanocitta cristata",  # Blue Jay
            "Sialia sialis",  # Eastern Bluebird
            "Icterus galbula",  # Baltimore Oriole
            "Setophaga petechia",  # Yellow Warbler
            "Piranga olivacea",  # Scarlet Tanager
            "Passerina ciris",  # Painted Bunting
            "Colaptes auratus",  # Northern Flicker
        ],
    },
    "birds_rails_grebes": {
        "name": "Rails & Grebes",
        "type": "bird",
        "icon": "🪿",
        "species": [
            "Fulica atra",  # Eurasian Coot
            "Fulica cristata",  # Red-knobbed Coot
            "Gallinula chloropus",  # Common Moorhen
            "Rallus aquaticus",  # Water Rail
            "Porzana porzana",  # Spotted Crake
            "Zapornia parva",  # Little Crake
            "Zapornia pusilla",  # Baillon's Crake
            "Crex crex",  # Corncrake
            "Porphyrio porphyrio",  # Purple Swamphen
            "Podiceps cristatus",  # Great Crested Grebe
            "Podiceps grisegena",  # Red-necked Grebe
            "Podiceps nigricollis",  # Black-necked Grebe
            "Podiceps auritus",  # Slavonian Grebe
            "Tachybaptus ruficollis",  # Little Grebe
        ],
        "species_extended": [
            # American rails & grebes
            "Fulica americana",  # American Coot
            "Gallinula galeata",  # Common Gallinule
            "Rallus crepitans",  # Clapper Rail
            "Rallus elegans",  # King Rail
            "Rallus limicola",  # Virginia Rail
            "Porzana carolina",  # Sora
            "Podilymbus podiceps",  # Pied-billed Grebe
            "Aechmophorus occidentalis",  # Western Grebe
            "Aechmophorus clarkii",  # Clark's Grebe
            "Podiceps major",  # Great Grebe
        ],
    },
    "birds_backyard": {
        "name": "Backyard Birds",
        "type": "bird",
        "icon": "🏡",
        "species": [
            "Passer domesticus",  # House Sparrow
            "Passer montanus",  # Eurasian Tree Sparrow
            "Erithacus rubecula",  # European Robin
            "Turdus merula",  # Blackbird
            "Turdus philomelos",  # Song Thrush
            "Fringilla coelebs",  # Chaffinch
            "Carduelis carduelis",  # Goldfinch
            "Chloris chloris",  # Greenfinch
            "Cyanistes caeruleus",  # Blue Tit
            "Parus major",  # Great Tit
            "Columba livia",  # Rock Dove / Feral Pigeon
            "Streptopelia decaocto",  # Collared Dove
            "Sturnus vulgaris",  # Starling
            "Motacilla alba",  # White Wagtail
            "Pica pica",  # Magpie
            "Corvus corone",  # Carrion Crow
            "Troglodytes troglodytes",  # Wren
            "Sylvia atricapilla",  # Blackcap
            "Pyrrhula pyrrhula",  # Bullfinch
            "Aegithalos caudatus",  # Long-tailed Tit
        ],
        "species_extended": [
            # American backyard birds
            "Cardinalis cardinalis",  # Northern Cardinal
            "Cyanocitta cristata",  # Blue Jay
            "Turdus migratorius",  # American Robin
            "Poecile atricapillus",  # Black-capped Chickadee
            "Sitta carolinensis",  # White-breasted Nuthatch
            "Junco hyemalis",  # Dark-eyed Junco
            "Zenaida macroura",  # Mourning Dove
            "Haemorhous mexicanus",  # House Finch
            "Spinus tristis",  # American Goldfinch
            "Melospiza melodia",  # Song Sparrow
        ],
    },
    "birds_woodland": {
        "name": "Woodland Birds",
        "type": "bird",
        "icon": "🌲",
        "species": [
            "Dendrocopos major",  # Great Spotted Woodpecker
            "Dryobates minor",  # Lesser Spotted Woodpecker
            "Picus viridis",  # Green Woodpecker
            "Dryocopus martius",  # Black Woodpecker
            "Jynx torquilla",  # Wryneck
            "Sitta europaea",  # Nuthatch
            "Certhia familiaris",  # Treecreeper
            "Garrulus glandarius",  # Jay
            "Columba palumbus",  # Woodpigeon
            "Cuculus canorus",  # Cuckoo
            "Strix aluco",  # Tawny Owl
            "Pernis apivorus",  # Honey Buzzard
            "Accipiter gentilis",  # Northern Goshawk
            "Accipiter nisus",  # Sparrowhawk
            "Tetrao urogallus",  # Capercaillie
            "Lyrurus tetrix",  # Black Grouse
            "Phylloscopus sibilatrix",  # Wood Warbler
            "Ficedula hypoleuca",  # Pied Flycatcher
            "Lophophanes cristatus",  # Crested Tit
            "Poecile palustris",  # Marsh Tit
        ],
        "species_extended": [
            # American woodland birds
            "Dryobates pubescens",  # Downy Woodpecker
            "Melanerpes carolinus",  # Red-bellied Woodpecker
            "Dryocopus pileatus",  # Pileated Woodpecker
            "Sitta canadensis",  # Red-breasted Nuthatch
            "Baeolophus bicolor",  # Tufted Titmouse
            "Poecile carolinensis",  # Carolina Chickadee
            "Mniotilta varia",  # Black-and-white Warbler
            "Setophaga virens",  # Black-throated Green Warbler
            "Hylocichla mustelina",  # Wood Thrush
            "Piranga olivacea",  # Scarlet Tanager
        ],
    },
    "birds_pigeons": {
        "name": "Pigeons",
        "type": "bird",
        "icon": "🕊️",
        "species": [
            "Columba livia",  # Rock Pigeon (Pigeon biset)
            "Columba oenas",  # Stock Dove (Pigeon colombin)
            "Columba palumbus",  # Common Wood-Pigeon (Pigeon ramier)
        ],
        "species_extended": [
            # European doves
            "Streptopelia turtur",  # European Turtle-Dove
            "Streptopelia decaocto",  # Eurasian Collared-Dove
            "Spilopelia senegalensis",  # Laughing Dove
            # Macaronesian pigeons
            "Columba bollii",  # Bolle's Pigeon
            "Columba junoniae",  # Laurel Pigeon
            "Columba trocaz",  # Trocaz Pigeon
            # Asian/African doves
            "Spilopelia chinensis",  # Spotted Dove
            "Geopelia striata",  # Zebra Dove
            "Streptopelia roseogrisea",  # African Collared-Dove
            # American doves & pigeons
            "Zenaida macroura",  # Mourning Dove
            "Zenaida asiatica",  # White-winged Dove
            "Columbina passerina",  # Common Ground Dove
            "Columbina inca",  # Inca Dove
            "Columbina talpacoti",  # Ruddy Ground Dove
            "Patagioenas fasciata",  # Band-tailed Pigeon
            "Zenaida aurita",  # Zenaida Dove
            "Zenaida auriculata",  # Eared Dove
        ],
    },
    # ============================================================
    # PLANTS
    # ============================================================
    # --- Plants: Regional ---
    "plants_uk": {
        "name": "British Wildflowers",
        "type": "plant",
        "icon": "🇬🇧",
        "species": [
            "Hyacinthoides non-scripta",  # Bluebell
            "Primula vulgaris",  # Primrose
            "Digitalis purpurea",  # Foxglove
            "Papaver rhoeas",  # Common Poppy
            "Leucanthemum vulgare",  # Oxeye Daisy
            "Ranunculus acris",  # Meadow Buttercup
            "Allium ursinum",  # Wild Garlic
            "Galanthus nivalis",  # Snowdrop
            "Anemone nemorosa",  # Wood Anemone
            "Trifolium pratense",  # Red Clover
            "Centaurea cyanus",  # Cornflower
            "Silene dioica",  # Red Campion
            "Geranium robertianum",  # Herb Robert
            "Viola riviniana",  # Common Dog-violet
            "Ajuga reptans",  # Bugle
            "Geum urbanum",  # Wood Avens
            "Filipendula ulmaria",  # Meadowsweet
            "Silene flos-cuculi",  # Ragged Robin
            "Knautia arvensis",  # Field Scabious
            "Succisa pratensis",  # Devil's-bit Scabious
        ],
        "species_extended": [
            "Crocus vernus",  # Spring Crocus
            "Narcissus pseudonarcissus",  # Wild Daffodil
            "Fritillaria meleagris",  # Snake's Head Fritillary
            "Orchis mascula",  # Early Purple Orchid
            "Aquilegia vulgaris",  # Columbine
            "Campanula rotundifolia",  # Harebell
            "Echium vulgare",  # Viper's Bugloss
            "Hypericum perforatum",  # St John's Wort
        ],
    },
    "plants_france": {
        "name": "French Wildflowers",
        "type": "plant",
        "icon": "🇫🇷",
        "species": [
            "Lavandula angustifolia",  # Lavender
            "Thymus vulgaris",  # Thyme
            "Rosmarinus officinalis",  # Rosemary
            "Papaver rhoeas",  # Common Poppy
            "Centaurea cyanus",  # Cornflower
            "Leucanthemum vulgare",  # Oxeye Daisy
            "Viola tricolor",  # Wild Pansy
            "Echium vulgare",  # Viper's Bugloss
            "Cichorium intybus",  # Chicory
            "Dianthus carthusianorum",  # Carthusian Pink
            "Salvia pratensis",  # Meadow Clary
            "Convolvulus arvensis",  # Field Bindweed
            "Cistus albidus",  # Grey-leaved Cistus
            "Santolina chamaecyparissus",  # Cotton Lavender
            "Iris germanica",  # Bearded Iris
            "Narcissus poeticus",  # Poet's Narcissus
            "Muscari neglectum",  # Grape Hyacinth
            "Orchis purpurea",  # Lady Orchid
            "Gentiana lutea",  # Yellow Gentian
            "Eryngium campestre",  # Field Eryngo
        ],
        "species_extended": [
            "Ophrys insectifera",  # Fly Orchid
            "Lilium martagon",  # Martagon Lily
            "Pulsatilla vulgaris",  # Pasque Flower
            "Anemone coronaria",  # Crown Anemone
            "Tulipa sylvestris",  # Wild Tulip
            "Asphodelus albus",  # White Asphodel
        ],
    },
    "plants_us": {
        "name": "American Wildflowers",
        "type": "plant",
        "icon": "🇺🇸",
        "species": [
            "Echinacea purpurea",  # Purple Coneflower
            "Rudbeckia hirta",  # Black-eyed Susan
            "Lupinus polyphyllus",  # Large-leaved Lupine
            "Asclepias tuberosa",  # Butterfly Milkweed
            "Helianthus annuus",  # Common Sunflower
            "Trillium grandiflorum",  # Large-flowered Trillium
            "Monarda didyma",  # Scarlet Beebalm
            "Phlox paniculata",  # Garden Phlox
            "Solidago canadensis",  # Canada Goldenrod
            "Aquilegia caerulea",  # Colorado Columbine
            "Castilleja coccinea",  # Indian Paintbrush
            "Sanguinaria canadensis",  # Bloodroot
            "Claytonia virginica",  # Spring Beauty
            "Mertensia virginica",  # Virginia Bluebells
            "Penstemon digitalis",  # Foxglove Beardtongue
            "Oenothera biennis",  # Evening Primrose
            "Symphyotrichum novae-angliae",  # New England Aster
            "Liatris spicata",  # Blazing Star
            "Lobelia cardinalis",  # Cardinal Flower
            "Iris versicolor",  # Blue Flag Iris
        ],
        "species_extended": [
            "Eutrochium purpureum",  # Joe-Pye Weed
            "Lilium superbum",  # Turk's Cap Lily
            "Dodecatheon meadia",  # Shooting Star
            "Podophyllum peltatum",  # Mayapple
            "Erythronium americanum",  # Yellow Trout Lily
            "Dicentra cucullaria",  # Dutchman's Breeches
        ],
    },
    # --- Plants: Types ---
    "plants_orchids": {
        "name": "Orchids",
        "type": "plant",
        "icon": "🌸",
        "species": [
            "Orchis mascula",  # Early-purple Orchid
            "Orchis purpurea",  # Lady Orchid
            "Dactylorhiza fuchsii",  # Common Spotted Orchid
            "Anacamptis pyramidalis",  # Pyramidal Orchid
            "Ophrys apifera",  # Bee Orchid
            "Orchis militaris",  # Military Orchid
            "Gymnadenia conopsea",  # Fragrant Orchid
            "Epipactis helleborine",  # Broad-leaved Helleborine
            "Neottia ovata",  # Common Twayblade
            "Cypripedium calceolus",  # Lady's Slipper Orchid
            "Orchis simia",  # Monkey Orchid
            "Ophrys insectifera",  # Fly Orchid
            "Ophrys sphegodes",  # Early Spider Orchid
            "Himantoglossum hircinum",  # Lizard Orchid
            "Cephalanthera damasonium",  # White Helleborine
            "Platanthera bifolia",  # Lesser Butterfly Orchid
            "Spiranthes spiralis",  # Autumn Lady's-tresses
            "Dactylorhiza maculata",  # Heath Spotted-orchid
            "Anacamptis morio",  # Green-winged Orchid
            "Epipactis palustris",  # Marsh Helleborine
        ],
        "species_extended": [
            "Neottia cordata",  # Lesser Twayblade
            "Goodyera repens",  # Creeping Lady's-tresses
            "Cephalanthera rubra",  # Red Helleborine
            "Epipogium aphyllum",  # Ghost Orchid
            "Corallorhiza trifida",  # Coralroot Orchid
            "Hammarbya paludosa",  # Bog Orchid
        ],
    },
    "plants_hedgerow": {
        "name": "Hedgerow & Shrubs",
        "type": "plant",
        "icon": "🌳",
        "species": [
            "Rosa canina",  # Dog Rose
            "Crataegus monogyna",  # Hawthorn
            "Prunus spinosa",  # Blackthorn
            "Sambucus nigra",  # Elder
            "Corylus avellana",  # Hazel
            "Rubus fruticosus",  # Blackberry
            "Ilex aquifolium",  # Holly
            "Viburnum opulus",  # Guelder Rose
            "Lonicera periclymenum",  # Honeysuckle
            "Hedera helix",  # Ivy
            "Rosa rubiginosa",  # Sweet Briar
            "Rosa arvensis",  # Field Rose
            "Euonymus europaeus",  # Spindle
            "Ligustrum vulgare",  # Wild Privet
            "Cornus sanguinea",  # Dogwood
            "Rhamnus cathartica",  # Buckthorn
            "Viburnum lantana",  # Wayfaring Tree
            "Clematis vitalba",  # Old Man's Beard
            "Bryonia dioica",  # White Bryony
            "Humulus lupulus",  # Hop
        ],
        "species_extended": [
            "Sorbus aucuparia",  # Rowan
            "Malus sylvestris",  # Wild Apple
            "Pyrus pyraster",  # Wild Pear
            "Frangula alnus",  # Alder Buckthorn
            "Ribes uva-crispa",  # Gooseberry
            "Ribes rubrum",  # Red Currant
        ],
    },
    "plants_lawn": {
        "name": "Lawn & Garden",
        "type": "plant",
        "icon": "🌿",
        "species": [
            "Bellis perennis",  # Common Daisy
            "Taraxacum officinale",  # Dandelion
            "Trifolium repens",  # White Clover
            "Ranunculus repens",  # Creeping Buttercup
            "Plantago major",  # Greater Plantain
            "Prunella vulgaris",  # Selfheal
            "Veronica chamaedrys",  # Germander Speedwell
            "Glechoma hederacea",  # Ground Ivy
            "Lamium purpureum",  # Red Dead-nettle
            "Stellaria media",  # Chickweed
            "Veronica persica",  # Persian Speedwell
            "Capsella bursa-pastoris",  # Shepherd's Purse
            "Senecio vulgaris",  # Groundsel
            "Cardamine hirsuta",  # Hairy Bittercress
            "Oxalis corniculata",  # Creeping Wood-sorrel
            "Euphorbia peplus",  # Petty Spurge
            "Cerastium fontanum",  # Common Mouse-ear
            "Geranium molle",  # Dove's-foot Crane's-bill
            "Medicago lupulina",  # Black Medick
            "Lotus corniculatus",  # Bird's-foot Trefoil
        ],
        "species_extended": [
            "Urtica dioica",  # Common Nettle
            "Aegopodium podagraria",  # Ground Elder
            "Sonchus oleraceus",  # Smooth Sow-thistle
            "Galium aparine",  # Cleavers
            "Myosotis arvensis",  # Field Forget-me-not
            "Potentilla reptans",  # Creeping Cinquefoil
        ],
    },
    # ============================================================
    # INSECTS & ARTHROPODS (ENTOMOLOGY)
    # ============================================================
    "insects_butterflies": {
        "name": "Butterflies & Moths",
        "type": "insect",
        "icon": "🦋",
        "species": [
            "Aglais io",  # Peacock Butterfly
            "Vanessa atalanta",  # Red Admiral
            "Vanessa cardui",  # Painted Lady
            "Aglais urticae",  # Small Tortoiseshell
            "Papilio machaon",  # Old World Swallowtail
            "Pieris brassicae",  # Large White
            "Pieris rapae",  # Small White
            "Gonepteryx rhamni",  # Common Brimstone
            "Anthocharis cardamines",  # Orange-tip
            "Polyommatus icarus",  # Common Blue
            "Maniola jurtina",  # Meadow Brown
            "Pararge aegeria",  # Speckled Wood
            "Polygonia c-album",  # Comma
            "Argynnis paphia",  # Silver-washed Fritillary
            "Iphiclides podalirius",  # Scarce Swallowtail
            "Macroglossum stellatarum",  # Hummingbird Hawk-moth
            "Acherontia atropos",  # Death's-head Hawkmoth
            "Saturnia pavonia",  # Emperor Moth
            "Tyria jacobaeae",  # Cinnabar Moth
            "Zygaena filipendulae",  # Six-spot Burnet
        ],
        "species_extended": [
            "Danaus plexippus",  # Monarch Butterfly
            "Papilio glaucus",  # Eastern Tiger Swallowtail
            "Actias luna",  # Luna Moth
            "Nymphalis antiopa",  # Mourning Cloak
            "Colias croceus",  # Clouded Yellow
            "Parnassius apollo",  # Apollo
            "Apatura iris",  # Purple Emperor
            "Deilephila elpenor",  # Elephant Hawk-moth
            "Arctia caja",  # Garden Tiger Moth
            "Saturnia pyri",  # Giant Peacock Moth
        ],
    },
    "insects_pollinators": {
        "name": "Bees, Wasps & Hoverflies",
        "type": "insect",
        "icon": "🐝",
        "species": [
            "Apis mellifera",  # Western Honey Bee
            "Bombus terrestris",  # Buff-tailed Bumblebee
            "Bombus lapidarius",  # Red-tailed Bumblebee
            "Bombus pascuorum",  # Common Carder Bee
            "Bombus hypnorum",  # Tree Bumblebee
            "Bombus pratorum",  # Early Bumblebee
            "Xylocopa violacea",  # Violet Carpenter Bee
            "Osmia bicornis",  # Red Mason Bee
            "Andrena fulva",  # Tawny Mining Bee
            "Anthidium manicatum",  # European Wool Carder Bee
            "Vespula vulgaris",  # Common Wasp
            "Vespula germanica",  # German Wasp
            "Vespa crabro",  # European Hornet
            "Vespa velutina",  # Asian Hornet
            "Polistes dominula",  # European Paper Wasp
            "Episyrphus balteatus",  # Marmalade Hoverfly
            "Eristalis tenax",  # Common Drone Fly
            "Volucella zonaria",  # Hornet Mimic Hoverfly
        ],
        "species_extended": [
            "Bombus impatiens",  # Common Eastern Bumblebee
            "Bombus lucorum",  # White-tailed Bumblebee
            "Xylocopa virginica",  # Eastern Carpenter Bee
            "Dolichovespula maculata",  # Bald-faced Hornet
            "Vespula maculifrons",  # Eastern Yellowjacket
            "Volucella pellucens",  # Pellucid Fly
            "Syrphus ribesii",  # Common Hoverfly
            "Pepsis grossa",  # Tarantula Hawk
        ],
    },
    "insects_beetles": {
        "name": "Beetles",
        "type": "insect",
        "icon": "🪲",
        "species": [
            "Coccinella septempunctata",  # Seven-spot Ladybird
            "Adalia bipunctata",  # Two-spot Ladybird
            "Harmonia axyridis",  # Harlequin Ladybird
            "Lucanus cervus",  # European Stag Beetle
            "Oryctes nasicornis",  # European Rhinoceros Beetle
            "Cetonia aurata",  # Rose Chafer
            "Melolontha melolontha",  # Common Cockchafer
            "Cerambyx cerdo",  # Great Capricorn Beetle
            "Clytus arietis",  # Wasp Beetle
            "Rosalia alpina",  # Rosalia Longicorn
            "Carabus violaceus",  # Violet Ground Beetle
            "Cicindela campestris",  # Green Tiger Beetle
            "Lampyris noctiluca",  # Common Glow-worm
            "Ocypus olens",  # Devil's Coach-horse Beetle
            "Anoplotrupes stercorosus",  # Dor Beetle
            "Scarabaeus sacer",  # Sacred Scarab
            "Lilioceris lilii",  # Scarlet Lily Beetle
            "Chrysolina americana",  # Rosemary Beetle
            "Rhagonycha fulva",  # Common Red Soldier Beetle
            "Timarcha tenebricosa",  # Bloody-nosed Beetle
        ],
        "species_extended": [
            "Dynastes hercules",  # Hercules Beetle
            "Popillia japonica",  # Japanese Beetle
            "Photinus pyralis",  # Common Eastern Firefly
            "Leptinotarsa decemlineata",  # Colorado Potato Beetle
            "Aromia moschata",  # Musk Beetle
            "Dorcus parallelipipedus",  # Lesser Stag Beetle
            "Cotinis nitida",  # Green June Beetle
            "Oedemera nobilis",  # Swollen-thighed Beetle
        ],
    },
    "insects_dragonflies": {
        "name": "Dragonflies",
        "type": "insect",
        "icon": "✨",
        "species": [
            "Anax imperator",  # Emperor Dragonfly
            "Libellula depressa",  # Broad-bodied Chaser
            "Libellula quadrimaculata",  # Four-spotted Chaser
            "Orthetrum cancellatum",  # Black-tailed Skimmer
            "Sympetrum striolatum",  # Common Darter
            "Sympetrum sanguineum",  # Ruddy Darter
            "Aeshna cyanea",  # Southern Hawker
            "Aeshna mixta",  # Migrant Hawker
            "Aeshna grandis",  # Brown Hawker
            "Cordulegaster boltonii",  # Golden-ringed Dragonfly
            "Calopteryx splendens",  # Banded Demoiselle
            "Calopteryx virgo",  # Beautiful Demoiselle
            "Coenagrion puella",  # Azure Damselfly
            "Enallagma cyathigerum",  # Common Blue Damselfly
            "Pyrrhosoma nymphula",  # Large Red Damselfly
            "Ischnura elegans",  # Blue-tailed Damselfly
        ],
        "species_extended": [
            "Anax junius",  # Common Green Darner
            "Libellula pulchella",  # Twelve-spotted Skimmer
            "Libellula luctuosa",  # Widow Skimmer
            "Erythemis simplicicollis",  # Eastern Pondhawk
            "Calopteryx maculata",  # Ebony Jewelwing
            "Crocothemis erythraea",  # Scarlet Darter
            "Anax parthenope",  # Lesser Emperor
        ],
    },
    "insects_garden": {
        "name": "Garden Bugs",
        "type": "insect",
        "icon": "🦗",
        "species": [
            "Pyrrhocoris apterus",  # Firebug
            "Palomena prasina",  # Green Shield Bug
            "Nezara viridula",  # Southern Green Stink Bug
            "Halyomorpha halys",  # Brown Marmorated Stink Bug
            "Graphosoma italicum",  # Italian Striped Bug
            "Gerris lacustris",  # Common Pond Skater
            "Mantis religiosa",  # European Mantis
            "Tettigonia viridissima",  # Great Green Bush-cricket
            "Gryllus campestris",  # Field Cricket
            "Chorthippus brunneus",  # Common Field Grasshopper
            "Pseudochorthippus parallelus",  # Meadow Grasshopper
            "Forficula auricularia",  # Common Earwig
            "Chrysoperla carnea",  # Common Green Lacewing
            "Panorpa communis",  # Common Scorpionfly
            "Lasius niger",  # Black Garden Ant
            "Formica rufa",  # Red Wood Ant
            "Cicada orni",  # European Ash Cicada
            "Philaenus spumarius",  # Meadow Froghopper
        ],
        "species_extended": [
            "Magicicada septendecim",  # Pharaoh Cicada
            "Stagmomantis carolina",  # Carolina Mantis
            "Oncopeltus fasciatus",  # Large Milkweed Bug
            "Arilus cristatus",  # North American Wheel Bug
            "Melanoplus differentialis",  # Differential Grasshopper
            "Musca domestica",  # Housefly
            "Tipula oleracea",  # Common Crane Fly
            "Asilus crabroniformis",  # Hornet Robberfly
        ],
    },
    "insects_spiders": {
        "name": "Spiders & Crawlers",
        "type": "insect",
        "icon": "🕷️",
        "species": [
            "Araneus diadematus",  # European Garden Spider
            "Argiope bruennichi",  # Wasp Spider
            "Salticus scenicus",  # Zebra Jumping Spider
            "Pholcus phalangioides",  # Long-bodied Cellar Spider
            "Eratigena atrica",  # Giant House Spider
            "Pisaura mirabilis",  # Nursery Web Spider
            "Misumena vatia",  # Goldenrod Crab Spider
            "Nuctenea umbratica",  # Walnut Orb-weaver
            "Araneus quadratus",  # Four-spot Orb-weaver
            "Micrommata virescens",  # Green Huntsman Spider
            "Phalangium opilio",  # Common Harvestman
            "Oniscus asellus",  # Common Shiny Woodlouse
            "Armadillidium vulgare",  # Common Pill-bug
            "Tachypodoiulus niger",  # White-legged Snake Millipede
            "Lithobius forficatus",  # Brown Centipede
        ],
        "species_extended": [
            "Argiope aurantia",  # Yellow Garden Spider
            "Phidippus audax",  # Bold Jumping Spider
            "Gasteracantha cancriformis",  # Spiny-backed Orb-weaver
            "Latrodectus mactans",  # Southern Black Widow
            "Latrodectus tredecimguttatus",  # Mediterranean Black Widow
            "Heteropoda venatoria",  # Pantropical Huntsman Spider
            "Pardosa amentata",  # Spotted Wolf Spider
            "Dolomedes fimbriatus",  # Raft Spider
        ],
    },
}


def get_poster_list():
  """Return list of all posters with basic info."""
  return [
      {
          "id": poster_id,
          "name": poster["name"],
          "icon": poster.get("icon", "🐦"),
      }
      for poster_id, poster in POSTERS.items()
  ]


def get_poster(poster_id: str):
  """Get a specific poster by ID."""
  return POSTERS.get(poster_id)


def get_all_species_for_poster(poster_id: str) -> list[str]:
  """Get all species (core + extended) that count for a poster."""
  poster = POSTERS.get(poster_id)
  if not poster:
    return []
  return poster.get("species", []) + poster.get("species_extended", [])
