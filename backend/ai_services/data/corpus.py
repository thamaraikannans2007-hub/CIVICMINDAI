"""Synthetic-but-authored civic complaint corpus used to train the models.

The corpus is built from hand written seeds (realistic citizen phrasing) plus
template composition over category specific objects, symptoms and locations.
Templates are split into train/holdout groups so the reported accuracy measures
generalisation to *unseen phrasings*, not memorisation.

Every row is (text, category). Nothing here is used at inference time.
"""

from __future__ import annotations

import random

from core.constants import ComplaintCategory

C = ComplaintCategory

# --------------------------------------------------------------------------- #
# Hand written seeds (8 per category)
# --------------------------------------------------------------------------- #
SEEDS: list[tuple[str, str]] = [
    # road and pothole
    ("There is a huge pothole near our school entrance, two wheelers keep skidding.", C.ROAD_AND_POTHOLE),
    ("The road in front of my house has deep potholes and becomes a pond when it rains.", C.ROAD_AND_POTHOLE),
    ("A large pothole has formed at the junction of Gandhi street, it damaged my scooter tyre.", C.ROAD_AND_POTHOLE),
    ("The asphalt on the main road is completely broken and uneven for the last 200 metres.", C.ROAD_AND_POTHOLE),
    ("Cracks and potholes on the approach road to the bus depot are getting wider every week.", C.ROAD_AND_POTHOLE),
    ("The speed breaker near the temple is broken and its concrete edges are dangerous.", C.ROAD_AND_POTHOLE),
    ("Part of the road surface has caved in after the water pipeline work and nobody repaired it.", C.ROAD_AND_POTHOLE),
    ("Please repair the potholes on Nehru road, ambulances to the hospital struggle to pass.", C.ROAD_AND_POTHOLE),
    # garbage management
    ("Garbage has not been collected from our street for four days and it is stinking badly.", C.GARBAGE_MANAGEMENT),
    ("The community bin near the vegetable market is overflowing and waste is spread on the road.", C.GARBAGE_MANAGEMENT),
    ("Waste collection vehicle does not come to our lane, so we are forced to pile rubbish outside.", C.GARBAGE_MANAGEMENT),
    ("Household garbage is lying in front of the school gate and stray dogs are tearing the bags.", C.GARBAGE_MANAGEMENT),
    ("Please arrange garbage collection in ward 12, the bins have not been emptied since Monday.", C.GARBAGE_MANAGEMENT),
    ("Rotten waste is piled up behind the apartment block and the smell is unbearable at night.", C.GARBAGE_MANAGEMENT),
    ("The garbage dump near the playground attracts flies and mosquitoes, children cannot play.", C.GARBAGE_MANAGEMENT),
    ("Our street has no door to door waste pickup, the trash keeps accumulating near the corner.", C.GARBAGE_MANAGEMENT),
    # water supply
    ("There has been no water supply in our area since yesterday morning and we are buying cans.", C.WATER_SUPPLY),
    ("Water pressure is extremely low in the mornings, taps run dry on the first floor.", C.WATER_SUPPLY),
    ("The drinking water coming from the tap is muddy and smells like sewage.", C.WATER_SUPPLY),
    ("A water pipeline is leaking continuously near the park and thousands of litres are wasted.", C.WATER_SUPPLY),
    ("The main water pipe burst on Station road and the whole colony has no water.", C.WATER_SUPPLY),
    ("We receive water only for ten minutes a day, and that too with very low pressure.", C.WATER_SUPPLY),
    ("The overhead tank supplying our block has not been cleaned for two years, water is dirty.", C.WATER_SUPPLY),
    ("Please restore the water connection to our street, the valve was closed during pipeline work.", C.WATER_SUPPLY),
    # drainage and sewage
    ("The storm water drain in our street is blocked and sewage is overflowing onto the road.", C.DRAINAGE_AND_SEWAGE),
    ("An open manhole near the school has been uncovered for three days, very dangerous.", C.DRAINAGE_AND_SEWAGE),
    ("Rain water does not drain out and the whole lane is flooded knee deep.", C.DRAINAGE_AND_SEWAGE),
    ("Sewage water is flowing into the street from a broken chamber, unbearable smell.", C.DRAINAGE_AND_SEWAGE),
    ("The drainage canal behind the market is choked with plastic and waste water is stagnant.", C.DRAINAGE_AND_SEWAGE),
    ("Dirty water from the drain is entering our compound whenever it rains.", C.DRAINAGE_AND_SEWAGE),
    ("Please clean the blocked sewer line in ward 7, the overflow is reaching the drinking water tap.", C.DRAINAGE_AND_SEWAGE),
    ("A sewage tanker spills waste on the road while cleaning the drain, the area is filthy.", C.DRAINAGE_AND_SEWAGE),
    # streetlight
    ("The streetlight in front of our house has not been working for two weeks, the lane is pitch dark.", C.STREETLIGHT),
    ("All street lights on the main road are off since the storm, walking at night is unsafe.", C.STREETLIGHT),
    ("One street lamp near the bus stop flickers all night and then goes off completely.", C.STREETLIGHT),
    ("The streetlight pole near the temple is leaning and its light has stopped working.", C.STREETLIGHT),
    ("Our lane has no functioning street light, ladies are afraid to walk after 7 pm.", C.STREETLIGHT),
    ("Please replace the burnt lamp on the corner of Rose street, it has been dark for a month.", C.STREETLIGHT),
    ("Street lighting in the park is broken and anti social activity happens after sunset.", C.STREETLIGHT),
    ("The solar street light installed last year stopped glowing within three months.", C.STREETLIGHT),
    # public sanitation
    ("The public toilet near the bus stand is extremely dirty and has no water supply.", C.PUBLIC_SANITATION),
    ("Nobody has cleaned the public urinal near the vegetable market for many days.", C.PUBLIC_SANITATION),
    ("The footpath is used as an open toilet in the morning, the area needs cleaning and patrolling.", C.PUBLIC_SANITATION),
    ("Public toilets at the railway market are blocked and filth is spilling outside.", C.PUBLIC_SANITATION),
    ("Sanitation workers have not swept our street for a week, dust and litter everywhere.", C.PUBLIC_SANITATION),
    ("The community hall toilet is unhygienic and there is no soap or water for hand washing.", C.PUBLIC_SANITATION),
    ("Stagnant water and litter behind the market is a health hazard, please sanitise the area.", C.PUBLIC_SANITATION),
    ("The public washroom in the park has broken doors and is not cleaned regularly.", C.PUBLIC_SANITATION),
    # electricity infrastructure
    ("A live electric wire is hanging low over the street after the storm, very dangerous.", C.ELECTRICITY_INFRASTRUCTURE),
    ("The transformer near our block sparks every evening and there is a loud humming noise.", C.ELECTRICITY_INFRASTRUCTURE),
    ("Our area has frequent power cuts of five to six hours without any information.", C.ELECTRICITY_INFRASTRUCTURE),
    ("An electric pole is tilted after the accident and the cables are touching the tree.", C.ELECTRICITY_INFRASTRUCTURE),
    ("Street side junction box is open and exposed wiring is reachable by children.", C.ELECTRICITY_INFRASTRUCTURE),
    ("Power supply voltage is fluctuating and three of my appliances burnt last week.", C.ELECTRICITY_INFRASTRUCTURE),
    ("The electric pole in front of the school has no earthing and gives shocks when touched.", C.ELECTRICITY_INFRASTRUCTURE),
    ("Please repair the damaged distribution box in our lane, sparks are falling on parked vehicles.", C.ELECTRICITY_INFRASTRUCTURE),
    # public property damage
    ("The benches in the neighbourhood park are broken and the fence is damaged.", C.PUBLIC_PROPERTY_DAMAGE),
    ("The footpath tiles near the market are broken, people trip and fall every day.", C.PUBLIC_PROPERTY_DAMAGE),
    ("Someone has vandalised the public park with graffiti and broken the play equipment.", C.PUBLIC_PROPERTY_DAMAGE),
    ("The bus shelter roof near the hospital is damaged and falls during rain.", C.PUBLIC_PROPERTY_DAMAGE),
    ("The public water fountain in the square is broken and the pipe is exposed.", C.PUBLIC_PROPERTY_DAMAGE),
    ("Road sign boards near the junction are damaged and one has fallen on the road.", C.PUBLIC_PROPERTY_DAMAGE),
    ("The compound wall of the community ground has collapsed and needs rebuilding.", C.PUBLIC_PROPERTY_DAMAGE),
    ("Playground swings in ward 4 are rusted and broken, unsafe for children.", C.PUBLIC_PROPERTY_DAMAGE),
    # illegal dumping
    ("Construction debris has been dumped on the empty plot next to our house.", C.ILLEGAL_DUMPING),
    ("A truck unloads waste on the roadside every night near the canal.", C.ILLEGAL_DUMPING),
    ("Someone is burning garbage in the open ground behind our street every evening.", C.ILLEGAL_DUMPING),
    ("Builders are dumping sand and rubble on the footpath outside the site.", C.ILLEGAL_DUMPING),
    ("Waste is being dumped illegally along the river bank and plastic is entering the water.", C.ILLEGAL_DUMPING),
    ("An abandoned plot has become an illegal dumping yard for commercial waste.", C.ILLEGAL_DUMPING),
    ("Hospital waste is being thrown in the open dustbin near the residential block.", C.ILLEGAL_DUMPING),
    ("Debris from a demolished building is blocking half of the street, nobody removed it.", C.ILLEGAL_DUMPING),
    # other civic
    ("A stray dog pack near the school gate is attacking children in the morning.", C.OTHER_CIVIC),
    ("A big tree branch fell after the rain and is blocking the pavement.", C.OTHER_CIVIC),
    ("Illegal hawkers have occupied the entire footpath, pedestrians walk on the road.", C.OTHER_CIVIC),
    ("A construction site runs loud machinery at night, we cannot sleep.", C.OTHER_CIVIC),
    ("Cattle are roaming on the main road and causing traffic problems.", C.OTHER_CIVIC),
    ("Cars are parked illegally in the no parking zone near the hospital entrance.", C.OTHER_CIVIC),
    ("Mosquito breeding is happening in the vacant plot, we need fogging in the evening.", C.OTHER_CIVIC),
    ("There is no public dustbin anywhere near the bus stop, people throw waste on the road.", C.OTHER_CIVIC),
]

# --------------------------------------------------------------------------- #
# Template composition
# --------------------------------------------------------------------------- #
OBJECTS = {
    C.ROAD_AND_POTHOLE: ["a deep pothole", "a big pothole", "broken road surface", "cracked asphalt", "an uneven patch of road", "a collapsed road edge"],
    C.GARBAGE_MANAGEMENT: ["garbage bags", "rotting household waste", "overflowing dustbin", "uncollected trash", "a heap of kitchen waste", "piled up rubbish"],
    C.WATER_SUPPLY: ["no water supply", "very low water pressure", "muddy tap water", "a leaking water pipeline", "a burst water main", "contaminated drinking water"],
    C.DRAINAGE_AND_SEWAGE: ["a blocked drain", "overflowing sewage", "an open manhole", "stagnant drain water", "a choked sewer line", "sewage on the road"],
    C.STREETLIGHT: ["a streetlight that is not working", "a flickering street lamp", "a dark stretch of road", "a broken light pole", "a burnt street lamp", "no street lighting"],
    C.PUBLIC_SANITATION: ["an uncleaned public toilet", "a filthy public urinal", "an unswept market area", "dirty public washroom", "litter all over the footpath", "an unhygienic bus stand"],
    C.ELECTRICITY_INFRASTRUCTURE: ["a hanging live wire", "a sparking transformer", "frequent power cuts", "a tilted electric pole", "exposed electrical wiring", "voltage fluctuation"],
    C.PUBLIC_PROPERTY_DAMAGE: ["broken park benches", "damaged footpath tiles", "vandalised play equipment", "a damaged bus shelter", "a fallen road sign", "a collapsed compound wall"],
    C.ILLEGAL_DUMPING: ["construction debris dumped illegally", "waste dumped on an empty plot", "garbage being burnt in the open", "rubble blocking the footpath", "hospital waste in the open bin", "illegal dumping of commercial waste"],
    C.OTHER_CIVIC: ["a stray dog pack", "a fallen tree branch", "hawkers blocking the footpath", "loud night time construction noise", "cattle on the main road", "illegal parking at the hospital gate"],
}

LOCATIONS = [
    "near the school entrance",
    "in front of the primary health centre",
    "opposite the bus station",
    "on the main road near the market",
    "at the corner of Gandhi street",
    "behind the residential colony",
    "near the railway station approach road",
    "in ward 14 near the community hall",
    "beside the temple on Nehru road",
    "at the entrance of our apartment complex",
    "along the canal side lane",
    "near the vegetable market",
]

TEMPLATES = [
    "There is {obj} {loc} and it has been like this for days.",
    "I want to report {obj} {loc}.",
    "Please look into {obj} {loc}, it is causing a lot of trouble for residents.",
    "{loc} there is {obj}, nobody from the department has visited yet.",
    "This is to complain about {obj} {loc} which needs urgent attention.",
    "Residents of our street are facing {obj} {loc} since last week.",
    "Complaint regarding {obj} {loc}.",
    "Kindly arrange to fix {obj} {loc} as early as possible.",
    "We have already complained twice about {obj} {loc} but no action has been taken.",
    "{obj} {loc} is affecting daily life, please take action.",
]

HOLDOUT_TEMPLATE_INDEXES = {3, 7, 9}


def build_classification_dataset(seed: int = 42) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Return (train_rows, holdout_rows) with no template overlap between them."""
    rng = random.Random(seed)
    train: list[tuple[str, str]] = []
    holdout: list[tuple[str, str]] = []

    for category, objects in OBJECTS.items():
        for template_index, template in enumerate(TEMPLATES):
            for obj in objects:
                for loc in rng.sample(LOCATIONS, 3):
                    text = template.format(obj=obj, loc=loc)
                    target = holdout if template_index in HOLDOUT_TEMPLATE_INDEXES else train
                    target.append((text, category))

    # Seeds are always training data (the holdout must stay unseen phrasing).
    train.extend(SEEDS)

    rng.shuffle(train)
    rng.shuffle(holdout)
    return train, holdout


def augmentation_variants(text: str, rng: random.Random) -> list[str]:
    """Light noise augmentation applied to TRAIN rows only."""
    variants = [text]
    fillers = ["sir", "madam", "please", "kindly", "urgently", "as soon as possible", "thank you"]
    for _ in range(2):
        words = text.split()
        if len(words) > 6:
            drop_at = rng.randrange(1, len(words) - 1)
            words.pop(drop_at)
        if rng.random() < 0.5:
            words.insert(rng.randrange(len(words)), rng.choice(fillers))
        variants.append(" ".join(words))
    return variants
