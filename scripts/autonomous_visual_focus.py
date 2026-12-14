"""Topic-specific visual vocabulary for observed false positives, not scripts."""
import re

def family(topic):
    t=str(topic).casefold()
    if re.search(r"\b(?:icebergs?|eisberge?)\b",t) and re.search(r"\b(?:blue|blau\w*)\b",t):
        return "blue_iceberg"
    if re.search(r"\b(?:pink|rosa|rosafarben\w*)\b",t) and re.search(r"\b(?:sand|strände?|beach\w*)\b",t):
        return "pink_sand"
    if re.search(r"\b(?:saturn|saturns)\b",t) and re.search(r"\b(?:rings?|ringe?)\b",t):
        return "saturn"
    if re.search(r"\b(?:fingers?|fingertips?|fingerkuppen)\b",t) and re.search(r"\b(?:water|wasser|wrinkl\w*|schrump\w*)\b",t):
        return "wet_fingers"
    if re.search(r"\b(?:popcorn|popping corn)\b",t):
        return "popcorn"
    if re.search(r"\b(?:owls?|eulen?)\b",t) and re.search(r"\b(?:fly|flight|flying|fliegen|flug|quiet\w*|silent\w*|lautlos\w*)\b",t):
        return "owl_flight"
    if re.search(r"\b(?:cats?|katz\w*)\b",t) and re.search(r"\b(?:purr\w*|schnurr\w*)\b",t):
        return "housecat"
    if re.search(r"\b(?:bees?|honeybees?|bien\w*)\b",t) and re.search(r"\b(?:dance|dancing|waggle|tanz\w*)\b",t):
        return "bee_dance"
    if re.search(r"\b(?:peacocks?|peafowl|pfau\w*)\b",t):
        return "peacock_display"
    if re.search(r"\b(?:penguins?|pinguin\w*)\b",t) and re.search(r"\b(?:huddle\w*|cold|warm\w*|zusammen\w*)\b",t):
        return "penguin_huddle"
    if re.search(r"\b(?:geckos?|gekkos?)\b",t):
        return "gecko"
    if re.search(r"\bflamingos?\b",t):
        return "flamingo"
    if re.search(r"\bhot.air balloons?\b",t):
        return "hot_air_balloon"
    if re.search(r"\bdolphins?\b",t) and re.search(r"\b(?:jump\w*|leap\w*|breach\w*|water)\b",t):
        return "dolphin_jump"
    return ""

QUERIES={
    "blue_iceberg":("blue iceberg",("blue iceberg close up","deep blue glacial iceberg floating","blue icebergs ocean","blue glacier ice close up","iceberg calving blue ice","blue iceberg aerial","turquoise iceberg","blue ice iceberg texture","iceberg underwater blue ice","blue iceberg arch","blue iceberg drifting","blue glacier ice detail")),
    "pink_sand":("pink sand beach",("pink sand beach close up","pink sand grains beach","pink sand shoreline","pink beach aerial","pink sand waves")),
    "gecko":("gecko",("gecko climbing vertical wall","gecko feet close up","gecko walking glass","gecko climbing tree","gecko close up","gecko")),
    "flamingo":("flamingo",("flamingo standing on one leg","flamingo one leg close up","flamingos standing in water","flamingo flock","flamingo close up")),
    "hot_air_balloon":("hot air balloon",("colorful hot air balloons flying daylight","hot air balloon rising blue sky","hot air balloon burner inflation","hot air balloons landscape","hot air balloon")),
    "dolphin_jump":("dolphin",("dolphins jumping out of ocean","dolphin leaping above water","dolphin pod jumping","dolphins surfacing","dolphin swimming")),

    "housecat":("domestic cat",("domestic cat purring close up","pet cat resting","house cat close up","domestic kitten","domestic cat")),
    "bee_dance":("honey bee",("honey bee waggle dance","honeybee dance hive","honey bees on honeycomb","honey bee colony","honey bee on flower")),
    "peacock_display":("peacock",("peacock spreading tail feathers","peacock fan tail display","peacock displaying open tail","peacock courtship display","peacock close up")),
    "penguin_huddle":("emperor penguin",("emperor penguins huddling snow","emperor penguin colony winter","penguins huddle Antarctica","emperor penguins on ice","emperor penguin snow")),

    "saturn":("Saturn rings",("Saturn telescope video","Saturn rings telescope observation","Saturn planet telescope footage","Cassini Saturn rings camera footage","Saturn rings","Saturn planet","Saturn observatory footage")),
    "wet_fingers":("human fingers",("wrinkled fingertips water","pruney fingers water","hands submerged water close up","wet fingers close up","hand in water","hands washing close up","human fingers close up")),
    "popcorn":("popcorn",("popcorn popping slow motion","corn kernels popping","popcorn popping in pan","popcorn machine popping","popcorn kernels","popcorn close up")),
    "owl_flight":("owl",("owl flying slow motion","barn owl flight","owl flying","owl landing","owl wings close up","owl close up","owl")),
}
PROFILES={
    "blue_iceberg":{"positive":("Real floating glacial iceberg with visible blue ice.","Real blue glacial ice in a recognizable iceberg above or below the water."),"negative":("A jellyfish, fish or unrelated marine animal in blue water.","A satellite weather map, radar graphic, sea surface or unrelated blue object without an iceberg."),"caption_positive":r"\b(?:icebergs?|glacial ice|blue ice|glaciers?)\b","caption_negative":r"\b(?:jellyfish|satellite|weather map|radar|fish|aquarium)\b"},
    "pink_sand":{"positive":("Real beach with distinctly pink or rose colored sand.","Close view of pink sand grains at a shoreline."),"negative":("A beige or white sand beach without pink sand.","Rocks or ocean waves without visible pink sand."),"caption_positive":r"\b(?:pink|rose.colou?red)\s+(?:sand|beach)\b","caption_negative":r"\b(?:white sand|beige sand|rocks only|open ocean)\b"},
    "gecko":{
        "positive":("A recognizable real gecko with broad adhesive toe pads climbing a wall, branch or glass.","A real gecko with its characteristic head and feet in close view."),
        "negative":("A chameleon with grasping feet, an iguana, monitor lizard, skink or bearded dragon.","A snake, frog or crocodile."),
        "caption_positive":r"\b(?:geckos?|gekkos?)\b",
        "caption_negative":r"\b(?:chameleons?|iguanas?|monitor lizards?|skinks?|bearded dragons?|snakes?|frogs?|crocodiles?)\b",
        "strict_caption":True},
    "flamingo":{
        "positive":("A real pink flamingo standing on one leg with its other leg tucked up.","A recognizable real flamingo standing or walking in shallow water."),
        "negative":("A heron, stork, crane or other bird instead of a flamingo.","An animation or illustration."),
        "caption_positive":r"\bflamingos?\b",
        "caption_negative":r"\b(?:herons?|storks?|cranes?|animation|illustration)\b"},
    "hot_air_balloon":{
        "positive":("Real colorful hot air balloons floating in daylight with their baskets visible.","A real hot air balloon being inflated or rising."),
        "negative":("A party balloon, a weather balloon, a parachute or an aircraft without a hot air balloon.","An animation or illustration."),
        "caption_positive":r"\b(?:hot.air balloons?|balloon baskets?)\b",
        "caption_negative":r"\b(?:party balloons?|weather balloons?|parachutes?|animation|illustration)\b"},
    "dolphin_jump":{
        "positive":("Real dolphins leaping above the water surface or surfacing in the ocean.","A recognizable real dolphin swimming."),
        "negative":("A whale, shark, sea lion or unrelated fish.","An animation or illustration."),
        "caption_positive":r"\bdolphins?\b",
        "caption_negative":r"\b(?:whales?|sharks?|sea lions?|animation|illustration)\b"},

    "housecat":{
        "positive":("Real domestic house cat or kitten resting or being petted.","A recognizable domestic pet cat with visible face or body."),
        "negative":("A wild big cat such as a lion, leopard, tiger, jaguar or cheetah.","A dog or other animal without a domestic cat."),
        "caption_positive":r"\b(?:domestic cat|house cat|pet cat|kitten|tabby)\b",
        "caption_negative":r"\b(?:lion|lioness|leopard|tiger|jaguar|cheetah|lynx|big cat|dog)s?\b",
        "strict_caption":True},
    "bee_dance":{
        "positive":("Real honey bees on a hive or honeycomb, including a honey bee waggle dance.","A recognizable honey bee in real macro footage."),
        "negative":("A large round furry bumblebee, wasp or hornet.","An empty flower without a honey bee."),
        "caption_positive":r"\b(?:honey\s?bees?|honeycomb|apis)\b",
        "caption_negative":r"\b(?:bumble\s?bees?|wasps?|hornets?)\b",
        "strict_caption":True},
    "peacock_display":{
        "positive":("A male peacock spreading its colorful tail feathers into a broad fan.","A real recognizable male peacock, close camera view."),
        "negative":("A turkey, chicken or other bird instead of a peacock.","An illustration or animation."),
        "caption_positive":r"\b(?:peacock|peafowl)s?\b",
        "caption_negative":r"\b(?:turkeys?|chickens?|animation|illustration)\b"},
    "penguin_huddle":{
        "positive":("Emperor penguins clustered together on Antarctic snow or ice.","Real emperor penguins in a snowy or icy polar environment."),
        "negative":("Penguins on a sunny sandy beach, in a zoo swimming pool or on a warm green lawn.","Tropical birds or other animals."),
        "caption_positive":r"\b(?:emperor penguins?|penguins? (?:on|in) (?:the )?(?:snow|ice)|penguin huddle)\b",
        "caption_negative":r"\b(?:sandy beach|sunny beach|sand|swimming pool|zoo pool|green lawn|tropical)\b",
        "strict_caption":True},

    "saturn":{
        "positive":("Real telescope or spacecraft camera observation of Saturn with its distinctive broad planetary rings.","Actual astronomical observation of the ringed planet Saturn."),
        "negative":("A factory or industrial plant, pipes, machinery or buildings.","A solar eclipse, Moon or ordinary unringed planet.","Jewelry rings, a logo, computer animation or illustration."),
        "caption_positive":r"\b(?:saturn|ringed planet|planetary rings)\b",
        "caption_negative":r"\b(?:factory|industrial plant|industrial facility|pipes|machinery|solar eclipse|jewelry|animation|illustration)\b"},
    "wet_fingers":{
        "positive":("A clearly visible real human hand or fingertips in water or wet from water.","Close camera view of human fingers, including wrinkled fingertips or a hand being washed."),
        "negative":("A close-up of an elderly person's face or facial wrinkles, no visible hands.","A forest, trees or landscape without human fingers.","Water without a visible hand."),
        "caption_positive":r"\b(?:hands?|fingers?|fingertips?|knuckles?)\b",
        "caption_negative":r"\b(?:face|facial wrinkles|forest|trees|landscape)\b"},
    "popcorn":{
        "positive":("Real popcorn or corn kernels popping in a pan or popcorn maker.","Recognizable popped popcorn or unpopped kernels in real food footage."),
        "negative":("Unrelated food without popcorn or corn kernels.","An empty kitchen or abstract animation."),
        "caption_positive":r"\b(?:popcorn|corn kernels|popping corn)\b",
        "caption_negative":r"\b(?:empty kitchen|animation|illustration)\b"},
}

def plans(topic):
    f=family(topic)
    if not f:
        return []
    obj,queries=QUERIES[f]
    return [dict(object=obj,visual_search_query=q,action="ambient",main_character="",location="",time="") for q in queries]

def allowed_plan(topic,obj,query):
    f=family(topic)
    if not f:
        return True
    o=str(obj).casefold()
    q=str(query).casefold()
    patterns={"gecko":r"\b(?:geckos?|gekkos?)\b","flamingo":r"\bflamingos?\b","hot_air_balloon":r"\bhot.air balloons?\b","dolphin_jump":r"\bdolphins?\b","housecat":r"\b(?:cats?|kittens?)\b","bee_dance":r"\b(?:honey\s?bees?)\b","peacock_display":r"\b(?:peacocks?|peafowl)\b","penguin_huddle":r"\b(?:penguins?)\b","saturn":r"\bsaturn\b","wet_fingers":r"\b(?:hands?|fingers?|fingertips?)\b","popcorn":r"\b(?:popcorn|corn kernels|popping corn)\b","owl_flight":r"\bowls?\b"}
    if f in {"blue_iceberg","pink_sand"}:
        pattern=r"\b(?:iceberg|glaci(?:er|al)|blue ice)\w*\b" if f=="blue_iceberg" else r"\bpink\s+(?:sand|beach)\b"
        return bool(re.search(pattern,o) and re.search(pattern,q)) and not wrong_subject(topic,o+" "+q)
    return bool(re.search(patterns[f],o) and re.search(patterns[f],q)) and not wrong_subject(topic,o+" "+q)

def profile(topic):
    return PROFILES.get(family(topic))

def explicit_conflict(topic, captions):
    """Require two distinct observed negative descriptions and no positive.
    Unavailable or merely uncertain captions do not veto a clip."""
    p=profile(topic)
    if not p:
        return False
    captions=[str(c) for c in captions if str(c).strip()]
    if any(re.search(p["caption_positive"],c,re.I) for c in captions):
        return False
    return sum(bool(re.search(p["caption_negative"],c,re.I)) for c in captions)>=2

def wrong_subject(topic,text):
    """Explicit wrong species or environment only; missing labels aren't proof."""
    f=family(topic)
    p=PROFILES.get(f)
    if f not in {"housecat","bee_dance","penguin_huddle","gecko","flamingo","hot_air_balloon","dolphin_jump","blue_iceberg","pink_sand"} or not p:
        return False
    value=str(text).casefold()
    if re.search(r"\b(?:not|no|without|possibly|might)\b",value):
        return False
    return bool(re.search(p["caption_negative"],value) and not re.search(p["caption_positive"],value))

def behavior_bonus(topic,match):
    """Only observed frame captions can earn a behavior preference."""
    f=family(topic)
    patterns={"gecko":r"\b(?:climbing|walking up|clinging to|on a wall)\b","flamingo":r"\b(?:one leg|single leg|other leg tucked)\b","dolphin_jump":r"\b(?:jumping|leaping|breaching|out of the water|above the water)\b","hot_air_balloon":r"\b(?:floating|flying|rising|airborne)\b","peacock_display":r"(?:spread\w*|fan\w*|open\w*|display\w*).{0,55}(?:tail|feathers)|(?:tail|feathers).{0,55}(?:spread\w*|fan\w*|open\w*)",
              "penguin_huddle":r"\b(?:huddling|huddled|huddle|clustered together|packed together)\b",
              "bee_dance":r"\b(?:waggle dance|dancing bees?|bee dancing)\b",
              "owl_flight":r"\b(?:flying|in flight|soaring|gliding)\b",
              "popcorn":r"\b(?:popping|bursting)\b"}
    if f not in patterns:
        return 0
    captions=[str(r.get("caption","")) for r in (match.get("visual_language_review") or {}).get("models",{}).values() if r.get("state")=="observed"]
    return 25 if any(re.search(patterns[f],s,re.I) and not re.search(r"\b(?:not|no|without)\b",s,re.I) for s in captions) else 0
