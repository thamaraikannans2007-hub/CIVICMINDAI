"""Hand labelled complaint urgency corpus (LOW / MEDIUM / HIGH / CRITICAL).

Labels were assigned by a human against the published municipal severity rubric
(risk to life, number of people affected, duration, vulnerable population,
infrastructure damage). The model learns from text + engineered signals; there
are no hardcoded priority rules anywhere in the inference path.
"""

from __future__ import annotations

from core.constants import ComplaintCategory as C
from core.constants import Priority

CRITICAL = [
    ("A live electric wire has fallen on the footpath near the school and children are walking over it.", C.ELECTRICITY_INFRASTRUCTURE),
    ("An open manhole on the main road caused a two wheeler accident yesterday, one person is injured.", C.DRAINAGE_AND_SEWAGE),
    ("Sewage water has mixed with the drinking water line and 40 families are vomiting and having fever.", C.WATER_SUPPLY),
    ("The transformer near the hospital is sparking and there is a risk of electrocution for 200 residents.", C.ELECTRICITY_INFRASTRUCTURE),
    ("A child fell into the uncovered storm drain outside the primary school this morning.", C.DRAINAGE_AND_SEWAGE),
    ("The road has caved in completely and an ambulance could not reach the health centre last night.", C.ROAD_AND_POTHOLE),
    ("A building wall near the bus stand has collapsed on the pavement, people may be trapped.", C.PUBLIC_PROPERTY_DAMAGE),
    ("Garbage is burning in the open dump next to the hospital and thick smoke is entering the wards.", C.ILLEGAL_DUMPING),
    ("There is a gas leak smell near the market for two hours, 300 people are at risk of fire.", C.OTHER_CIVIC),
    ("A stray dog pack attacked three children near the school gate today, one child is badly injured.", C.OTHER_CIVIC),
    ("The electric pole in front of the school is broken and live cables are touching the ground.", C.ELECTRICITY_INFRASTRUCTURE),
    ("Flood water is entering the ground floor houses in our lane and 60 families including elderly are stuck.", C.DRAINAGE_AND_SEWAGE),
    ("The public toilet has collapsed and a person is injured under the debris, urgent help needed.", C.PUBLIC_SANITATION),
    ("A burst water main has flooded the road and the sinkhole is growing near the school bus stop.", C.WATER_SUPPLY),
    ("Sparks from the junction box are falling on parked vehicles and a fire broke out last night.", C.ELECTRICITY_INFRASTRUCTURE),
    ("The footpath tiles have collapsed over the drainage pit and a pregnant woman fell inside today.", C.PUBLIC_PROPERTY_DAMAGE),
    ("Illegal dumping of chemical waste near the school is causing breathing problems for 50 students.", C.ILLEGAL_DUMPING),
    ("A tree has fallen on the electric line and the wire is live on the road in front of the hospital.", C.OTHER_CIVIC),
    ("The sewage overflow has entered the kitchen of the hostel and 80 students are sick.", C.DRAINAGE_AND_SEWAGE),
    ("Our colony has had no water for three days and elderly people with dialysis need are suffering.", C.WATER_SUPPLY),
    ("The transformer has caught fire and the whole area is dark with live wires hanging over the street.", C.ELECTRICITY_INFRASTRUCTURE),
    ("A pothole near the hospital entrance caused an ambulance to overturn last night, patient critical.", C.ROAD_AND_POTHOLE),
    ("Children are playing near the open electrical panel at the park and it gives a shock on touch.", C.ELECTRICITY_INFRASTRUCTURE),
    ("The drain cover is missing at the school crossing and a girl fell in yesterday, she is injured.", C.DRAINAGE_AND_SEWAGE),
]

HIGH = [
    ("The streetlight in front of our house is not working for two weeks and women are afraid to walk at night.", C.STREETLIGHT),
    ("Garbage has not been collected for four days and 30 families are living with unbearable smell.", C.GARBAGE_MANAGEMENT),
    ("A deep pothole near the school entrance is causing accidents for children every morning.", C.ROAD_AND_POTHOLE),
    ("Water pressure is so low that 25 families on our street get water only for ten minutes a day.", C.WATER_SUPPLY),
    ("Sewage is overflowing on the road in front of the health centre and patients are walking through it.", C.DRAINAGE_AND_SEWAGE),
    ("The public toilet near the bus stand is blocked and overflowing, hundreds of commuters are affected.", C.PUBLIC_SANITATION),
    ("The road surface is broken for 200 metres near the hospital and ambulance drivers avoid this route.", C.ROAD_AND_POTHOLE),
    ("The transformer sparks every evening and 15 houses have already lost their appliances.", C.ELECTRICITY_INFRASTRUCTURE),
    ("The park play equipment is broken and three children have been injured this month.", C.PUBLIC_PROPERTY_DAMAGE),
    ("Construction debris is dumped on the footpath outside the school and children walk on the road.", C.ILLEGAL_DUMPING),
    ("Our area has power cuts of five hours daily and the hospital backup is failing.", C.ELECTRICITY_INFRASTRUCTURE),
    ("The drain is choked and dirty water has entered 12 houses in our lane, the smell is terrible.", C.DRAINAGE_AND_SEWAGE),
    ("Waste is piling up behind the market and flies have increased, two children got fever.", C.GARBAGE_MANAGEMENT),
    ("There is no street light in the entire lane for a month and two chain snatching incidents happened.", C.STREETLIGHT),
    ("The bus shelter roof is broken and falls during rain, 100 daily commuters get wet.", C.PUBLIC_PROPERTY_DAMAGE),
    ("The tap water is muddy and smells like sewage, my family of six cannot drink it for two days.", C.WATER_SUPPLY),
    ("An uncovered manhole near the school has been open for three days, 40 children pass this way.", C.DRAINAGE_AND_SEWAGE),
    ("A stray dog pack near the market is biting pedestrians and 5 people were bitten last week.", C.OTHER_CIVIC),
    ("The footpath tiles near the market are broken and elderly people trip and fall daily.", C.PUBLIC_PROPERTY_DAMAGE),
    ("Illegal dumping of hospital waste in the open bin is a serious health hazard for 50 residents.", C.ILLEGAL_DUMPING),
    ("The water pipeline has been leaking for a week and a large sinkhole is forming on the road.", C.WATER_SUPPLY),
    ("The electric pole is leaning dangerously over the road after the storm and cables are low.", C.ELECTRICITY_INFRASTRUCTURE),
    ("Nobody has cleaned the public urinal near the vegetable market for many days, 200 vendors affected.", C.PUBLIC_SANITATION),
    ("The road near the bus station is uneven and a scooter skidded yesterday, rider was hurt.", C.ROAD_AND_POTHOLE),
]

MEDIUM = [
    ("Garbage is piling up near the community bin and the smell is bad in the evening.", C.GARBAGE_MANAGEMENT),
    ("The streetlight in our lane flickers all night and goes off after midnight.", C.STREETLIGHT),
    ("There is a pothole at the corner of our street, it is difficult for cyclists to pass.", C.ROAD_AND_POTHOLE),
    ("Water supply is irregular and comes at odd hours, making it hard to plan household work.", C.WATER_SUPPLY),
    ("The storm drain is partially blocked and water stays on the road for a few hours after rain.", C.DRAINAGE_AND_SEWAGE),
    ("The public toilet in the park is dirty and needs cleaning once a day.", C.PUBLIC_SANITATION),
    ("Some benches in the neighbourhood park are broken and need repair.", C.PUBLIC_PROPERTY_DAMAGE),
    ("Construction waste has been left on the empty plot next to our building for a week.", C.ILLEGAL_DUMPING),
    ("A street lamp near the park is not working since last week, the walking path is dim.", C.STREETLIGHT),
    ("The road sign near the junction is damaged and hard to read at night.", C.PUBLIC_PROPERTY_DAMAGE),
    ("Garbage collection in our street happens only twice a week and bins overflow by Sunday.", C.GARBAGE_MANAGEMENT),
    ("Low water pressure on the second floor makes it difficult to fill the tank.", C.WATER_SUPPLY),
    ("The drain outside our house smells in the afternoon and needs cleaning.", C.DRAINAGE_AND_SEWAGE),
    ("The park lights are off after 9 pm and the walking track is not well lit.", C.STREETLIGHT),
    ("Hawkers have occupied the footpath near the market and pedestrians walk on the road.", C.OTHER_CIVIC),
    ("A tree branch is hanging low over the road and could hit tall vehicles.", C.OTHER_CIVIC),
    ("The bus stop has no dustbin and litter is collecting around the shelter.", C.GARBAGE_MANAGEMENT),
    ("The footpath near the temple is uneven and needs levelling for elderly walkers.", C.PUBLIC_PROPERTY_DAMAGE),
    ("The community hall toilet has no soap and the floor is not cleaned daily.", C.PUBLIC_SANITATION),
    ("The sewer line in our lane gets choked once a month and needs preventive cleaning.", C.DRAINAGE_AND_SEWAGE),
    ("Power supply flickers during the evening and the voltage is unstable for a few hours.", C.ELECTRICITY_INFRASTRUCTURE),
    ("Rubbish is thrown in the vacant plot near our house and it should be cleared and fenced.", C.ILLEGAL_DUMPING),
    ("The drinking water tank in our block has not been cleaned this year, please schedule it.", C.WATER_SUPPLY),
    ("A broken speed breaker near the temple makes vehicles jump and is noisy at night.", C.ROAD_AND_POTHOLE),
]

LOW = [
    ("Please paint the faded zebra crossing near the school gate when possible.", C.PUBLIC_PROPERTY_DAMAGE),
    ("The park bench has a loose armrest, it can be repaired at your convenience.", C.PUBLIC_PROPERTY_DAMAGE),
    ("The street name board in our lane is faded and should be replaced.", C.PUBLIC_PROPERTY_DAMAGE),
    ("Our street could use one more dustbin near the corner, it is only a suggestion.", C.GARBAGE_MANAGEMENT),
    ("The garden in the community park needs new plants, no urgency.", C.OTHER_CIVIC),
    ("Please repair the small crack on the footpath near house number 24, it is not urgent.", C.PUBLIC_PROPERTY_DAMAGE),
    ("The information board at the ward office has old contact numbers, please update it.", C.OTHER_CIVIC),
    ("We would like a speed limit sign near the park as a preventive measure.", C.OTHER_CIVIC),
    ("The public bench near the bus stop could be cleaned, it is only dusty.", C.PUBLIC_SANITATION),
    ("The streetlight near the temple works but the pole needs painting.", C.STREETLIGHT),
    ("There is a small pothole on the internal colony road, please fix it when the team visits.", C.ROAD_AND_POTHOLE),
    ("The park gate hinge is squeaking, a minor repair will do.", C.PUBLIC_PROPERTY_DAMAGE),
    ("Please add a no parking board near the school gate as a precaution.", C.OTHER_CIVIC),
    ("The waste bin outside the ward office is small, a bigger one would help.", C.GARBAGE_MANAGEMENT),
    ("The footpath near the library could be swept in the morning, no health issue.", C.PUBLIC_SANITATION),
    ("The park fountain is switched off, please turn it on during weekends.", C.OTHER_CIVIC),
    ("The tree near our gate needs pruning of small branches, no danger now.", C.OTHER_CIVIC),
    ("The community notice board glass is scratched and could be replaced later.", C.PUBLIC_PROPERTY_DAMAGE),
    ("Please consider a bench for elderly visitors at the ward office.", C.OTHER_CIVIC),
    ("The road marking near the school is slightly faded, please refresh it this month.", C.ROAD_AND_POTHOLE),
    ("Our lane has one streetlight working fine, we request a second one for the far corner.", C.STREETLIGHT),
    ("The public tap near the temple drips slowly, please check when convenient.", C.WATER_SUPPLY),
    ("The playground gate needs oiling, it makes noise.", C.PUBLIC_PROPERTY_DAMAGE),
    ("Please place a small sign about waste segregation near the bins, an awareness request.", C.GARBAGE_MANAGEMENT),
]

PRIORITY_CORPUS: dict[str, list[tuple[str, str]]] = {
    Priority.CRITICAL: CRITICAL,
    Priority.HIGH: HIGH,
    Priority.MEDIUM: MEDIUM,
    Priority.LOW: LOW,
}


def priority_rows() -> list[tuple[str, str, str]]:
    """Flatten to (text, category, priority)."""
    rows: list[tuple[str, str, str]] = []
    for priority, items in PRIORITY_CORPUS.items():
        for text, category in items:
            rows.append((text, category, priority))
    return rows
