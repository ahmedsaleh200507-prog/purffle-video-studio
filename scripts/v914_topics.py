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

def short_plans(topic):
    entries=SHORTS+[[r["topic"],r["subject"],r["queries"]] for r in V915_FRESH_SHORTS]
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
