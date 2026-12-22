"""V9.14 new-topic catalogue; discovery hints only, never factual scripts.

Actual source excerpts and decoded moving footage must still pass the existing
independent scientific, language, license and technical checks.
"""
import re

SHORTS=[
    [
        "Why do carrots look orange?",
        "carrot",
        [
            "orange carrots close up",
            "carrots growing garden",
            "carrot harvest",
            "carrots being washed",
            "carrot sliced macro",
            "carrots on market stall",
            "carrot chopping vegetables",
            "fresh carrots",
            "carrot root close up",
            "carrots cooking"
        ]
    ],
    [
        "Why do tomatoes turn red as they ripen?",
        "tomato",
        [
            "ripe red tomatoes",
            "tomatoes on vine",
            "green and red tomatoes",
            "tomato harvest",
            "tomatoes ripening plant",
            "tomato close up",
            "tomatoes in greenhouse",
            "tomato slicing",
            "fresh tomatoes market",
            "red tomato macro"
        ]
    ],
    [
        "Why does chocolate melt in your mouth?",
        "chocolate",
        [
            "chocolate melting",
            "melted chocolate pouring",
            "chocolate bar close up",
            "chocolate pieces",
            "chocolate tempering",
            "chocolate making",
            "chocolate stirring",
            "chocolate breaking",
            "chocolate sauce macro",
            "chocolate in bowl"
        ]
    ],
    [
        "Why does milk look white?",
        "milk",
        [
            "milk pouring glass",
            "white milk close up",
            "milk swirling",
            "milk pouring jug",
            "milk splash slow motion",
            "milk flowing",
            "milk in glass",
            "milk in bowl",
            "milk stream",
            "milk droplets"
        ]
    ],
    [
        "Why is seawater salty?",
        "seawater",
        [
            "sea water waves",
            "seawater ocean shoreline",
            "sea water close up",
            "ocean seawater foam",
            "salt water coastline",
            "ocean water moving",
            "sea water surface",
            "sea water rocky beach",
            "sea water aerial",
            "sea water splash"
        ]
    ],
    [
        "Why are flowers brightly colored?",
        "flower",
        [
            "bright colored flowers",
            "flower petals macro",
            "flowers in meadow",
            "flowers blooming garden",
            "flower close up",
            "colorful flower field",
            "wildflowers moving wind",
            "flower pollination",
            "flower garden macro",
            "flowers sunlight"
        ]
    ],
    [
        "Why do zebras have stripes?",
        "zebra",
        [
            "zebra stripes close up",
            "zebras herd",
            "zebra walking grass",
            "zebra grazing",
            "zebra skin stripes",
            "zebra savanna wildlife",
            "zebra face close up",
            "zebras running",
            "zebra mother foal",
            "zebra wildlife"
        ]
    ],
    [
        "Why do rabbits have long ears?",
        "rabbit",
        [
            "rabbit long ears",
            "rabbit ears close up",
            "rabbit outdoors",
            "rabbit grazing grass",
            "rabbit hopping",
            "wild rabbit ears",
            "rabbit head close up",
            "rabbit wildlife",
            "rabbit in meadow",
            "rabbit turning ears"
        ]
    ],
    [
        "Why does ice float in water?",
        "ice",
        [
            "ice cubes floating water",
            "ice floating water glass",
            "ice cubes in water close up",
            "ice floating in cold water",
            "ice in drinking water",
            "ice cubes melting water",
            "ice floating in lake",
            "floating ice pieces",
            "ice water surface",
            "ice cubes falling into water"
        ]
    ],
    [
        "How do piano keys make sound?",
        "piano",
        [
            "piano keys playing close up",
            "hands playing piano",
            "piano keyboard",
            "grand piano performance",
            "piano keys moving",
            "piano strings and hammers",
            "piano player hands",
            "upright piano keys",
            "piano mechanism",
            "piano playing"
        ]
    ]
]

DOCUMENTARIES=[
    {
        "topic": "How lakes change through the year",
        "subject": "lake",
        "anchor": "\\b(?:lakes?|lakewater|reservoirs?)\\b",
        "queries": [
            "lake water",
            "lake aerial",
            "lake shoreline",
            "lake ripples",
            "lake in autumn",
            "lake in winter",
            "lake reflection moving",
            "lake boating",
            "lake shore waves",
            "lake sunrise",
            "lake landscape",
            "lake reeds",
            "lake summer",
            "lake island",
            "lake water nature",
            "freshwater lake"
        ],
        "refs": [
            "Lake",
            "Limnology",
            "Lake ecosystem",
            "Lake stratification",
            "Thermocline",
            "Water cycle",
            "Lake turnover",
            "Dissolved oxygen",
            "Aquatic plant",
            "Plankton",
            "Eutrophication",
            "Ice cover",
            "Freshwater ecosystem",
            "Lake conservation",
            "Lake formation",
            "Groundwater",
            "Lake sediment",
            "Watershed",
            "Lake effect snow",
            "Water quality"
        ]
    },
    {
        "topic": "How coastlines change over time",
        "subject": "coastline",
        "anchor": "\\b(?:coastlines?|coasts?|coastal|shorelines?|seashores?|sea cliffs?|beaches?)\\b",
        "queries": [
            "coastline aerial",
            "coastal cliffs",
            "shoreline waves",
            "rocky coast",
            "sea cliff coast",
            "coastline storm waves",
            "coastal beach aerial",
            "coastline tidal water",
            "coastline headland",
            "coastline erosion",
            "coastal sand beach",
            "coastal rock formations",
            "coastal lagoon",
            "coastal landscape",
            "coastline drone",
            "coastal waves motion"
        ],
        "refs": [
            "Coast",
            "Coastal erosion",
            "Wave",
            "Tide",
            "Longshore drift",
            "Sediment transport",
            "Beach",
            "Sea cliff",
            "Headland",
            "Estuary",
            "Coastal geomorphology",
            "Coastal flooding",
            "Sea level rise",
            "Coastal management",
            "Barrier island",
            "Spit (landform)",
            "Storm surge",
            "Salt marsh",
            "Coastal sediment",
            "Coastal geography"
        ]
    },
    {
        "topic": "How snow transforms landscapes",
        "subject": "snow",
        "anchor": "\\b(?:snow|snowfall|snowy|snowpack|snowflakes?|blizzard)\\b",
        "queries": [
            "snowfall trees",
            "snow landscape moving",
            "snow falling close up",
            "snowy woodland",
            "snowstorm landscape",
            "snowflakes falling",
            "snow field aerial",
            "snowy village",
            "snow road winter",
            "snow wind drifting",
            "snow clearing",
            "snow melting",
            "snow on branches",
            "snowy hillside",
            "snow covered countryside",
            "snow winter forest"
        ],
        "refs": [
            "Snow",
            "Snowflake",
            "Precipitation",
            "Snowpack",
            "Snowdrift",
            "Blizzard",
            "Albedo",
            "Snowmelt",
            "Snow line",
            "Snow water equivalent",
            "Snow hydrology",
            "Snow insulation",
            "Avalanche",
            "Snow removal",
            "Lake-effect snow",
            "Ice crystal",
            "Winter",
            "Snow measurement",
            "Seasonal snow cover",
            "Sublimation (phase transition)"
        ]
    },
    {
        "topic": "How grasslands support ecosystems",
        "subject": "grassland",
        "anchor": "\\b(?:grasslands?|prairies?|meadows?|savannas?|steppes?|pastures?)\\b",
        "queries": [
            "grassland landscape",
            "prairie grass moving",
            "meadow wild grass",
            "grassland aerial",
            "savanna grassland",
            "grassland wind grass",
            "prairie landscape",
            "meadow flowers",
            "pasture grass",
            "grassland sunrise",
            "steppe landscape",
            "grassland wildlife",
            "meadow nature",
            "grassland rolling hills",
            "prairie grass close up",
            "savanna landscape"
        ],
        "refs": [
            "Grassland",
            "Prairie",
            "Savanna",
            "Steppe",
            "Grass",
            "Grazing",
            "Grassland ecosystem",
            "Soil",
            "Carbon cycle",
            "Fire ecology",
            "Biodiversity",
            "Habitat",
            "Grassland restoration",
            "Conservation biology",
            "Prairie restoration",
            "Pollination",
            "Soil erosion",
            "Food web",
            "Ecological succession",
            "Rangeland"
        ]
    },
    {
        "topic": "How wetland ecosystems work",
        "subject": "wetland",
        "anchor": "\\b(?:wetlands?|marsh(?:es)?|swamps?|bogs?|fens?|mangroves?|salt marsh)\\b",
        "queries": [
            "wetland aerial",
            "marsh water reeds",
            "wetland wildlife",
            "swamp landscape",
            "wetland reed bed",
            "salt marsh aerial",
            "wetland water birds",
            "marsh grass wind",
            "wetland pond",
            "wetland water flowing",
            "mangrove swamp",
            "marsh shoreline",
            "bog landscape",
            "wetland nature reserve",
            "wetland water surface",
            "marsh wetlands aerial"
        ],
        "refs": [
            "Wetland",
            "Marsh",
            "Swamp",
            "Bog",
            "Fen",
            "Mangrove",
            "Wetland ecosystem",
            "Water purification",
            "Flood",
            "Groundwater recharge",
            "Wetland conservation",
            "Salt marsh",
            "Carbon sequestration",
            "Wetland restoration",
            "Peat",
            "Riparian zone",
            "Wetland hydrology",
            "Constructed wetland",
            "Aquatic plant",
            "Water bird"
        ]
    },
    {
        "topic": "How trains move people and goods",
        "subject": "train",
        "anchor": "\\b(?:trains?|railways?|railroads?|locomotives?|railcars?|rail transport|freight rail)\\b",
        "queries": [
            "train moving tracks",
            "passenger train",
            "freight train moving",
            "railway train aerial",
            "train station arrival",
            "electric train",
            "train wheels close up",
            "locomotive moving",
            "train countryside",
            "train crossing bridge",
            "railway track train",
            "high speed train",
            "freight railway",
            "commuter train",
            "train departure",
            "train tunnel"
        ],
        "refs": [
            "Train",
            "Rail transport",
            "Railway track",
            "Locomotive",
            "Electric locomotive",
            "Diesel locomotive",
            "Rolling stock",
            "Railroad car",
            "Railway electrification",
            "Railway signalling",
            "Rail freight transport",
            "Passenger train",
            "High-speed rail",
            "Railway station",
            "Railway brake",
            "Railway wheel",
            "Rail transport operations",
            "Railway switch",
            "Intermodal freight transport",
            "Rail transport modelling"
        ]
    },
    {
        "topic": "How bridges carry people and loads",
        "subject": "bridge",
        "anchor": "\\b(?:bridges?|viaducts?|footbridges?|overpasses?)\\b",
        "queries": [
            "bridge aerial",
            "bridge traffic",
            "suspension bridge",
            "arch bridge",
            "beam bridge",
            "cable stayed bridge",
            "steel bridge",
            "bridge over water",
            "bridge construction",
            "bridge deck traffic",
            "bridge pillars",
            "bridge crossing river",
            "road bridge aerial",
            "rail bridge",
            "footbridge",
            "bridge cables close up"
        ],
        "refs": [
            "Bridge",
            "Beam bridge",
            "Arch bridge",
            "Suspension bridge",
            "Cable-stayed bridge",
            "Truss bridge",
            "Civil engineering",
            "Structural load",
            "Tension (physics)",
            "Compression (physics)",
            "Bridge deck",
            "Bridge bearing",
            "Bridge maintenance",
            "Bridge inspection",
            "Bridge construction",
            "Fatigue (material)",
            "Structural engineering",
            "Expansion joint",
            "Concrete bridge",
            "Bridge foundation"
        ]
    },
    {
        "topic": "How airplanes stay in the air",
        "subject": "airplane",
        "anchor": "\\b(?:airplanes?|aeroplanes?|aircraft|airliners?|aviation|jet planes?|jetliners?)\\b",
        "queries": [
            "airplane takeoff",
            "airplane landing",
            "aircraft flying",
            "airliner flight",
            "airplane wings",
            "airplane runway",
            "airplane taxiing",
            "airplane in sky",
            "aircraft wing close up",
            "airplane propeller",
            "airplane banking",
            "airplane airport",
            "airliner landing gear",
            "aircraft cockpit",
            "airplane engine",
            "airplane aerial"
        ],
        "refs": [
            "Airplane",
            "Aerodynamics",
            "Lift (force)",
            "Drag (physics)",
            "Thrust",
            "Airfoil",
            "Angle of attack",
            "Aircraft flight control system",
            "Aircraft engine",
            "Aircraft wing",
            "Flap (aeronautics)",
            "Landing gear",
            "Flight envelope",
            "Aircraft stability",
            "Aviation",
            "Propeller (aeronautics)",
            "Jet engine",
            "Control surface",
            "Stall (fluid dynamics)",
            "Flight"
        ]
    },
    {
        "topic": "How wind turbines generate electricity",
        "subject": "wind turbine",
        "anchor": "\\b(?:wind turbines?|wind farms?|windmills?|wind power)\\b",
        "queries": [
            "wind turbine spinning",
            "wind farm aerial",
            "wind turbines rotating",
            "offshore wind turbines",
            "wind turbine blades",
            "wind farm landscape",
            "wind turbine close up",
            "wind turbine sunrise",
            "wind turbines countryside",
            "wind turbine tower",
            "wind turbine maintenance",
            "wind power farm",
            "wind turbines on hills",
            "wind turbine coastline",
            "wind farm drone",
            "wind turbines sunset"
        ],
        "refs": [
            "Wind turbine",
            "Wind power",
            "Wind farm",
            "Horizontal-axis wind turbine",
            "Wind turbine design",
            "Wind turbine aerodynamics",
            "Electric generator",
            "Energy conversion",
            "Wind speed",
            "Capacity factor",
            "Offshore wind power",
            "Wind power forecasting",
            "Electricity generation",
            "Renewable energy",
            "Wind turbine rotor",
            "Gearbox",
            "Electric power transmission",
            "Wind turbine maintenance",
            "Wind power in Europe",
            "Electric power system"
        ]
    },
    {
        "topic": "How cargo ships transport goods around the world",
        "subject": "cargo ship",
        "anchor": "\\b(?:cargo ships?|container ships?|freighters?|cargo vessels?|container vessels?|bulk carriers?|merchant ships?)\\b",
        "queries": [
            "cargo ship ocean",
            "container ship sailing",
            "cargo vessel harbor",
            "container ship aerial",
            "freighter moving sea",
            "cargo ship port",
            "container vessel departing",
            "cargo ship loading containers",
            "cargo ship deck",
            "bulk carrier ship",
            "merchant ship at sea",
            "container ship terminal",
            "cargo ship underway",
            "cargo ship crossing ocean",
            "container ship harbor",
            "cargo vessel shipping"
        ],
        "refs": [
            "Cargo ship",
            "Container ship",
            "Freight transport",
            "Containerization",
            "Intermodal container",
            "Maritime transport",
            "Port",
            "Container terminal",
            "Bulk carrier",
            "Merchant navy",
            "Ship propulsion",
            "Marine navigation",
            "Shipping route",
            "Maritime logistics",
            "Bill of lading",
            "Ship stability",
            "Marine fuel",
            "Shipbuilding",
            "Container crane",
            "International trade"
        ]
    }
]

# V9.15 fresh batch: lookup hints only; all original visual gates remain.
V915_FRESH_SHORTS=[
    {
        "topic": "Why do bananas turn brown as they ripen?",
        "subject": "banana",
        "reference_titles": [
            "Banana",
            "Ripening",
            "Enzymatic browning"
        ],
        "research_query": "banana ripening brown peel ethylene enzymatic browning",
        "queries": [
            "yellow bananas close up",
            "ripe bananas with brown spots",
            "banana peel close up",
            "banana bunch market",
            "bananas on banana plant",
            "banana peeling",
            "banana slices close up",
            "banana on cutting board",
            "banana bunch moving camera",
            "green and ripe bananas"
        ]
    },
    {
        "topic": "Why do lemons taste sour?",
        "subject": "lemon",
        "reference_titles": [
            "Lemon",
            "Citric acid",
            "Taste"
        ],
        "research_query": "lemon sour taste citric acid juice acidity",
        "queries": [
            "fresh lemons close up",
            "lemon sliced close up",
            "lemon juice squeezing",
            "lemons on tree",
            "lemon cutting board",
            "lemon squeezed by hand",
            "lemon slices moving water",
            "lemon fruit market",
            "lemon half macro",
            "lemon harvest"
        ]
    },
    {
        "topic": "Why do turtles have shells?",
        "subject": "turtle",
        "reference_titles": [
            "Turtle",
            "Turtle shell",
            "Carapace"
        ],
        "research_query": "turtle shell protection ribs anatomy carapace",
        "queries": [
            "turtle shell close up",
            "turtle walking",
            "turtle swimming underwater",
            "sea turtle shell close up",
            "land turtle walking grass",
            "turtle in pond",
            "turtle head and shell",
            "turtle wildlife close up",
            "turtle crawling rock",
            "turtle swimming water"
        ]
    },
    {
        "topic": "Why do fish have scales?",
        "subject": "fish",
        "reference_titles": [
            "Fish scale",
            "Fish",
            "Integumentary system"
        ],
        "research_query": "fish scales protection body scales skin fish",
        "queries": [
            "fish scales close up",
            "fish swimming underwater",
            "fish skin scales macro",
            "fish school underwater",
            "fish close up underwater",
            "fish swimming river",
            "fish swimming aquarium",
            "fish scales reflecting light",
            "fish side view underwater",
            "freshwater fish swimming"
        ]
    },
    {
        "topic": "Why do bees visit flowers?",
        "subject": "bee",
        "reference_titles": [
            "Bee",
            "Pollination",
            "Nectar"
        ],
        "research_query": "bee flower nectar pollen pollination food",
        "queries": [
            "bee on flower",
            "bee collecting pollen macro",
            "bee visiting flowers",
            "bee flying flower garden",
            "bee nectar flower",
            "honey bee on blossom",
            "bee moving between flowers",
            "bee close up flower",
            "bee flower meadow",
            "bee pollinating flower"
        ]
    },
    {
        "topic": "Why do elephants have trunks?",
        "subject": "elephant",
        "reference_titles": [
            "Elephant",
            "Proboscis",
            "African elephant"
        ],
        "research_query": "elephant trunk breathing grasping water smell",
        "queries": [
            "elephant trunk close up",
            "elephant drinking water trunk",
            "elephant using trunk",
            "elephant eating grass",
            "elephant walking savanna",
            "elephant trunk feeding",
            "elephant elephant herd",
            "elephant bathing water",
            "elephant head close up",
            "elephant reaching with trunk"
        ]
    },
    {
        "topic": "Why do camels have humps?",
        "subject": "camel",
        "reference_titles": [
            "Camel",
            "Dromedary",
            "Bactrian camel"
        ],
        "research_query": "camel humps fat storage energy adaptation",
        "queries": [
            "camel hump close up",
            "camel walking desert",
            "camel grazing",
            "camel herd desert",
            "camel wildlife close up",
            "dromedary camel walking",
            "camel desert landscape",
            "camel eating",
            "camel side view",
            "camel caravan moving"
        ]
    },
    {
        "topic": "Why do butterflies have colorful wings?",
        "subject": "butterfly",
        "reference_titles": [
            "Butterfly",
            "Lepidoptera wing",
            "Structural coloration"
        ],
        "research_query": "butterfly wing colour scales camouflage signal",
        "queries": [
            "colorful butterfly wings close up",
            "butterfly wings opening",
            "butterfly on flower",
            "butterfly flying garden",
            "butterfly wing pattern macro",
            "butterfly landing flower",
            "butterfly colorful wings fluttering",
            "butterfly feeding flower",
            "monarch butterfly wings",
            "butterfly close up nature"
        ]
    },
    {
        "topic": "Why does a candle flame flicker?",
        "subject": "candle",
        "reference_titles": [
            "Candle",
            "Flame",
            "Combustion"
        ],
        "research_query": "candle flame flickering airflow convection oxygen",
        "queries": [
            "candle flame close up",
            "candle flickering flame macro",
            "burning candle",
            "candle flame moving",
            "candle burning dark room",
            "candle wick flame",
            "candle flame slow motion",
            "lit candle flame",
            "candle flame air movement",
            "candle wax melting flame"
        ]
    },
    {
        "topic": "Why do coffee beans turn brown when roasted?",
        "subject": "coffee",
        "reference_titles": [
            "Coffee roasting",
            "Maillard reaction",
            "Coffee bean"
        ],
        "research_query": "coffee beans roasting brown color Maillard reaction",
        "queries": [
            "coffee beans roasting",
            "roasted coffee beans close up",
            "coffee beans tumbling roaster",
            "coffee beans pouring",
            "coffee roasting machine",
            "dark roasted coffee beans macro",
            "coffee beans moving",
            "coffee beans grinding",
            "coffee roaster rotating drum",
            "coffee beans cooling tray"
        ]
    }
]

# Distinct, bilingual V9.15 production inputs. No generated narration or visual exemptions.
V915_BILINGUAL_SHORTS=[
    {
        "language": "en",
        "topic": "Why do pine trees stay green in winter?",
        "subject": "pine tree",
        "reference_titles": [
            "Pine",
            "Evergreen",
            "Conifer"
        ],
        "research_query": "pine evergreen needles winter leaf retention",
        "queries": [
            "pine trees forest winter",
            "green pine needles close up",
            "pine tree snow",
            "pine forest aerial",
            "pine branches moving wind",
            "pine tree needles macro",
            "evergreen pine winter forest",
            "pine forest sunrise",
            "pine trees woodland",
            "pine branches snow"
        ],
        "english_topic": "Why do pine trees stay green in winter?"
    },
    {
        "language": "en",
        "topic": "Why do mushrooms have caps?",
        "subject": "mushroom",
        "reference_titles": [
            "Mushroom",
            "Pileus (mycology)",
            "Lamella (mycology)"
        ],
        "research_query": "mushroom cap gills spores fruiting body",
        "queries": [
            "mushroom cap macro",
            "mushrooms forest floor",
            "mushroom gills close up",
            "mushroom close up",
            "wild mushroom growing woodland",
            "mushroom underside",
            "mushroom forest macro",
            "mushroom cap detail",
            "mushrooms in nature",
            "mushroom camera movement"
        ],
        "english_topic": "Why do mushrooms have caps?"
    },
    {
        "language": "en",
        "topic": "Why do octopuses change color?",
        "subject": "octopus",
        "reference_titles": [
            "Octopus",
            "Chromatophore",
            "Camouflage"
        ],
        "research_query": "octopus color change chromatophores camouflage",
        "queries": [
            "octopus underwater",
            "octopus changing color",
            "octopus camouflage reef",
            "octopus crawling ocean floor",
            "octopus skin close up",
            "octopus tentacles underwater",
            "octopus swimming",
            "octopus hiding rocks",
            "octopus reef close up",
            "octopus moving marine"
        ],
        "english_topic": "Why do octopuses change color?"
    },
    {
        "language": "en",
        "topic": "Why do penguins have black and white feathers?",
        "subject": "penguin",
        "reference_titles": [
            "Penguin",
            "Countershading",
            "Camouflage"
        ],
        "research_query": "penguin black white plumage countershading camouflage",
        "queries": [
            "penguin black white close up",
            "penguin swimming underwater",
            "penguin walking",
            "penguin colony",
            "penguin feathers close up",
            "penguin diving sea",
            "penguin wildlife",
            "penguin standing ice",
            "penguin swimming ocean",
            "penguin body close up"
        ],
        "english_topic": "Why do penguins have black and white feathers?"
    },
    {
        "language": "en",
        "topic": "Why do waves break near the shore?",
        "subject": "wave",
        "reference_titles": [
            "Breaking wave",
            "Wind wave",
            "Surf zone"
        ],
        "research_query": "ocean wave breaking shallow water shoreline",
        "queries": [
            "breaking waves beach",
            "ocean waves crashing shore",
            "waves breaking rocky coastline",
            "surf waves aerial",
            "wave crest breaking",
            "sea waves beach close up",
            "waves rolling shore",
            "wave crashing slow motion",
            "waves shallow water",
            "ocean surf approaching beach"
        ],
        "english_topic": "Why do waves break near the shore?"
    },
    {
        "language": "en",
        "topic": "Why do dragonflies have large eyes?",
        "subject": "dragonfly",
        "reference_titles": [
            "Dragonfly",
            "Compound eye",
            "Ommatidium"
        ],
        "research_query": "dragonfly large compound eyes vision hunting",
        "queries": [
            "dragonfly macro eyes",
            "dragonfly perched",
            "dragonfly close up",
            "dragonfly wings macro",
            "dragonfly hunting flight",
            "dragonfly on leaf",
            "dragonfly insect close up",
            "dragonfly near water",
            "dragonfly moving",
            "dragonfly head macro"
        ],
        "english_topic": "Why do dragonflies have large eyes?"
    },
    {
        "language": "en",
        "topic": "Why does bread have holes inside?",
        "subject": "bread",
        "reference_titles": [
            "Bread",
            "Leavening agent",
            "Baker's yeast"
        ],
        "research_query": "bread crumb gas bubbles fermentation yeast dough",
        "queries": [
            "bread crumb close up",
            "bread slicing loaf",
            "bread holes macro",
            "bread dough rising",
            "bread loaf cut",
            "fresh bread bakery",
            "bread baking oven",
            "bread tearing close up",
            "artisan bread interior",
            "bread dough kneading"
        ],
        "english_topic": "Why does bread have holes inside?"
    },
    {
        "language": "en",
        "topic": "Why do squirrels bury nuts?",
        "subject": "squirrel",
        "reference_titles": [
            "Squirrel",
            "Hoarding (animal behavior)",
            "Eastern gray squirrel"
        ],
        "research_query": "squirrel caching nuts food winter scatter hoarding",
        "queries": [
            "squirrel holding nut",
            "squirrel burying nut",
            "squirrel forest",
            "squirrel eating nuts close up",
            "squirrel digging ground",
            "squirrel running woodland",
            "squirrel collecting food",
            "squirrel in park",
            "squirrel carrying acorn",
            "squirrel wildlife close up"
        ],
        "english_topic": "Why do squirrels bury nuts?"
    },
    {
        "language": "en",
        "topic": "Why do clouds look white?",
        "subject": "cloud",
        "reference_titles": [
            "Cloud",
            "Mie scattering",
            "Light scattering"
        ],
        "research_query": "cloud white sunlight water droplets light scattering",
        "queries": [
            "white clouds sky",
            "cloudscape moving timelapse",
            "white cumulus clouds",
            "clouds moving blue sky",
            "clouds aerial sunlight",
            "cloud detail sky",
            "clouds above mountains",
            "clouds flowing wind",
            "cloudscape daylight",
            "bright clouds sky"
        ],
        "english_topic": "Why do clouds look white?"
    },
    {
        "language": "en",
        "topic": "Why do frogs have webbed feet?",
        "subject": "frog",
        "reference_titles": [
            "Frog",
            "Webbed foot",
            "Aquatic locomotion"
        ],
        "research_query": "frog webbed toes feet swimming water propulsion",
        "queries": [
            "frog swimming pond",
            "frog webbed feet close up",
            "frog underwater swimming",
            "frog on lily pad",
            "frog jumping water",
            "frog close up feet",
            "frog in wetland",
            "frog swimming river",
            "frog moving pond",
            "frog wildlife macro"
        ],
        "english_topic": "Why do frogs have webbed feet?"
    },
    {
        "language": "de",
        "topic": "Warum bauen Biber Dämme?",
        "subject": "beaver",
        "reference_titles": [
            "Beaver",
            "Beaver dam",
            "Beaver lodge"
        ],
        "research_query": "beaver dams pond habitat protection shelter",
        "queries": [
            "beaver constructing dam",
            "beaver swimming river",
            "beaver dam close up",
            "beaver carrying branch",
            "beaver gnawing tree",
            "beaver lodge pond",
            "beaver walking bank",
            "beaver swimming pond",
            "beaver collecting sticks",
            "beaver wildlife close up"
        ],
        "english_topic": "Why do beavers build dams?"
    },
    {
        "language": "de",
        "topic": "Warum haben Igel Stacheln?",
        "subject": "hedgehog",
        "reference_titles": [
            "Hedgehog",
            "Spine (zoology)",
            "European hedgehog"
        ],
        "research_query": "hedgehog spines defensive curling protection",
        "queries": [
            "hedgehog spines close up",
            "hedgehog walking grass",
            "hedgehog curled up",
            "hedgehog wildlife macro",
            "hedgehog moving forest",
            "hedgehog eating garden",
            "hedgehog close up",
            "hedgehog walking woodland",
            "hedgehog nose spines",
            "hedgehog in leaves"
        ],
        "english_topic": "Why do hedgehogs have spines?"
    },
    {
        "language": "de",
        "topic": "Warum schlagen Pfauen ein Rad?",
        "subject": "peacock",
        "reference_titles": [
            "Peafowl",
            "Sexual selection",
            "Courtship display"
        ],
        "research_query": "peacock tail fan courtship display plumage",
        "queries": [
            "peacock tail display",
            "peacock spreading feathers",
            "peacock displaying open tail",
            "peacock dancing tail",
            "peacock feather fan close up",
            "peacock courtship display",
            "peacock walking grass",
            "peacock colorful tail",
            "peacock front view spread tail",
            "peacock turning fan"
        ],
        "english_topic": "Why do peacocks fan their tails?"
    },
    {
        "language": "de",
        "topic": "Warum haben Giraffen lange Hälse?",
        "subject": "giraffe",
        "reference_titles": [
            "Giraffe",
            "Necking (giraffe)",
            "Natural selection"
        ],
        "research_query": "giraffe long neck feeding high leaves competition",
        "queries": [
            "giraffe long neck close up",
            "giraffe feeding tree",
            "giraffe walking savanna",
            "giraffe head above trees",
            "giraffe grazing leaves",
            "giraffe herd walking",
            "giraffe neck wildlife",
            "giraffe reaching leaves",
            "giraffe close up head",
            "giraffe drinking water"
        ],
        "english_topic": "Why do giraffes have long necks?"
    },
    {
        "language": "de",
        "topic": "Warum jagen Wölfe im Rudel?",
        "subject": "wolf",
        "reference_titles": [
            "Wolf",
            "Pack (canine)",
            "Cooperative hunting"
        ],
        "research_query": "wolf pack hunting cooperation prey",
        "queries": [
            "wolf pack walking",
            "wolves running forest",
            "wolf pack wildlife",
            "gray wolf running",
            "wolves moving snow",
            "wolf pack together",
            "wolf close up",
            "wolf group forest",
            "wolf pack tracking prey",
            "wolves walking meadow"
        ],
        "english_topic": "Why do wolves hunt in packs?"
    },
    {
        "language": "de",
        "topic": "Warum können Kolibris in der Luft stehen?",
        "subject": "hummingbird",
        "reference_titles": [
            "Hummingbird",
            "Hummingbird flight",
            "Bird flight"
        ],
        "research_query": "hummingbird hovering wing movement flight",
        "queries": [
            "hummingbird hovering flower",
            "hummingbird flying slow motion",
            "hummingbird wings close up",
            "hummingbird feeding nectar",
            "hummingbird hovering",
            "hummingbird approaching flowers",
            "hummingbird flying garden",
            "hummingbird hovering feeder",
            "hummingbird macro flight",
            "hummingbird moving wings"
        ],
        "english_topic": "Why can hummingbirds hover in the air?"
    },
    {
        "language": "de",
        "topic": "Warum haben Haie mehrere Zahnreihen?",
        "subject": "shark",
        "reference_titles": [
            "Shark",
            "Shark tooth",
            "Dentition"
        ],
        "research_query": "shark teeth multiple rows replacement jaws",
        "queries": [
            "shark swimming close up",
            "shark mouth teeth",
            "shark jaw underwater",
            "shark underwater ocean",
            "shark head close up",
            "shark swimming reef",
            "shark teeth close up",
            "shark swimming aquarium",
            "shark side view",
            "shark swimming open water"
        ],
        "english_topic": "Why do sharks have multiple rows of teeth?"
    },
    {
        "language": "de",
        "topic": "Warum haben Robben eine dicke Fettschicht?",
        "subject": "seal",
        "reference_titles": [
            "Pinniped",
            "Blubber",
            "True seal"
        ],
        "research_query": "seal blubber insulation cold water fat layer",
        "queries": [
            "seal swimming underwater",
            "seal on beach",
            "seal close up",
            "seal swimming cold ocean",
            "seal colony coast",
            "seal moving rocks",
            "seal underwater close up",
            "seal resting beach",
            "seal swimming aquarium",
            "seal diving ocean"
        ],
        "english_topic": "Why do seals have a thick layer of blubber?"
    },
    {
        "language": "de",
        "topic": "Warum haben Füchse einen buschigen Schwanz?",
        "subject": "fox",
        "reference_titles": [
            "Red fox",
            "Fox",
            "Tail"
        ],
        "research_query": "fox bushy tail balance warmth communication",
        "queries": [
            "fox bushy tail walking",
            "red fox close up",
            "fox running meadow",
            "fox tail close up",
            "fox walking forest",
            "fox resting snow",
            "fox hunting field",
            "fox wildlife close up",
            "fox walking grass",
            "fox moving winter"
        ],
        "english_topic": "Why do foxes have bushy tails?"
    },
    {
        "language": "de",
        "topic": "Warum wälzen sich Pferde am Boden?",
        "subject": "horse",
        "reference_titles": [
            "Horse behavior",
            "Horse",
            "Dust bathing"
        ],
        "research_query": "horse rolling ground behavior grooming",
        "queries": [
            "horse rolling ground",
            "horse rolling grass",
            "horse rolling dirt",
            "horse lying pasture",
            "horse getting up field",
            "horse grazing field",
            "horse rolling dust",
            "horse resting paddock",
            "horse walking pasture",
            "horse close up horsehair"
        ],
        "english_topic": "Why do horses roll on the ground?"
    }
]

def short_plans(topic):
    entries=SHORTS+[[r["topic"],r["subject"],r["queries"]] for r in (*V915_FRESH_SHORTS,*V915_BILINGUAL_SHORTS)]
    for title,subject,queries in entries:
        if topic.strip().casefold()==title.casefold():
            return [dict(object=subject,visual_search_query=q,action="ambient",main_character="",location="",time="") for q in queries]
    return []

def documentary(topic):
    return next((row for row in DOCUMENTARIES if row["topic"].casefold()==topic.strip().casefold()),None)

def by_subject(subject):
    return next((row for row in DOCUMENTARIES if row["subject"]==subject),None)

def chapter_rows(subject, reserve=False):
    row=by_subject(subject)
    if row is None:
        return None
    references=row["refs"]
    start,end=(14,20) if reserve else (0,14)
    return [(f"{article}: {subject} documentary perspective",
             (article,references[0]) if article!=references[0] else (article,references[1]),
             f"{subject} {article}") for article in references[start:end]]
