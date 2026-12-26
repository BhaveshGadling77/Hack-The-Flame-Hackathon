"""The words that go with a person: what a text written for a nurse, a tenant or a hiker talks about, even if it never says "nurse"."""
import math
import re
from collections import Counter

from .text import stem, words

# who they are, where they are or what they are doing : what such a text mentions
_WORLDS = """
teacher educator lecturer professor instructor tutor school classroom curriculum principal headteacher : pupils students class classroom lesson curriculum school grade homework learn learning teach teaching activity group term worksheet project experiment textbook age
student undergraduate graduate exam college university revising studying thesis essay coursework : study course exam lecture campus theory definition formula equation textbook concept degree tuition notes assignment example calculate
kid kids child children toddler ten-year-old teenager teen pupil youngster : fun easy try play little big imagine tiny school grown-up adult bits called you can parents toy game safe
parent mother father mom mum dad family guardian baby babies newborn infant nanny babysitter pregnant expecting : baby child children kids toddler family school home bedtime feeding birth pregnancy doctor safe nursery play comfort little ones
grandmother grandfather grandparent grandchildren retired retiree elderly senior older pensioner ageing aging : retirement pension grandchildren older age savings simple slowly family health leisure years help estate will inheritance
caregiver carer caring dementia disabled disability wheelchair : care support home mobility accessible needs assist patience routine wheelchair access help daily
nurse clinic hospital ward doctor physician surgeon medical medic clinician healthcare gp paramedic midwife : patient patients clinical dose treatment symptoms diagnosis hospital ward blood pressure care monitor infection medication chart risk therapy procedure
diabetes diabetic insulin glucose : glucose blood sugar insulin carbohydrate diet hypo levels meals
pharmacist pharmacy pharmacologist drug : dose tablet prescription drug interaction side effects dispense medicine capsule storage counter
dentist dental orthodontist hygienist : teeth tooth gum enamel cavity fluoride mouth plaque jaw
therapist psychologist counsellor counselor psychiatrist mental : anxiety stress feelings client session therapy mood coping behaviour emotional support mind sleep trauma
physiotherapist physical rehabilitation chiropractor : muscle joint exercise movement injury recovery stretch pain strength posture
dietitian nutritionist nutrition diet vegan vegetarian weight : calories protein vitamins minerals fibre diet meal plant fat carbohydrates nutrients intake serving
veterinarian vet animal shelter zookeeper : animals dog cat herd feed dose breed disease vaccination owner species wound
pet dog cat puppy owner breeder : pet dog cat walk feed vet leash breed treats fur toy train litter
chef cook kitchen restaurant cafe caterer catering baker bakery barista bartender foodie : kitchen menu dish recipe flavour taste diners guests ingredients cook oven fry prep service serve knife seasoning plate customers table storage hygiene
brewer winemaker sommelier vineyard distiller beer wine : grapes yeast ferment barrel tasting bottle aroma harvest vintage malt hops cellar
farmer farm agriculture agronomist crop crops grower wheat grain orchard almond rice corn field : crop field soil yield harvest hectare acre fertiliser tractor seed drilling irrigation spray pest season bushel tonne weeds land bloom
rancher cattle livestock dairy sheep shepherd herd poultry pig : cattle calves herd pasture grazing feed head flock fence barn milk weaning breed slaughter animals vet
gardener garden gardening allotment horticulture florist : plants garden soil bed prune seedling compost pots water sun bloom shade roots lawn flowers greenhouse mulch
beekeeper hive bees : hive colony honey queen pollen nectar swarm frames bloom
forester forestry logging woodland : trees timber forest stand thinning species felling canopy fire
fisherman fishing angler fishery aquaculture : fish boat catch net bait tackle water stock tank species rod
wildlife conservation conservationist ecologist environmental environmentalist biologist naturalist birdwatcher ranger climate sustainability green : species habitat wildlife birds forest wetland ecosystem conservation biodiversity population decline protected emissions climate pollution carbon land nature restore
marine ocean oceanographer diver diving snorkel : ocean sea whales fish coral reef ships sonar depth tide water dive underwater vessel species
apartment flat condo studio tenant renter roommate dorm urban city : apartment flat small space indoor balcony kitchen neighbours building landlord lease compact window noise stairs shared room
landlord property rental rentals letting lodger real-estate realtor estate : tenant tenants rent lease deposit property house repairs insurance notice let rooms agreement inspection boiler
homeowner house home renovation diy handyman buyer first-time : house home room wall roof cost install tools repair insulation mortgage garden contractor energy save paint
architect architecture interior designer office open-plan : building design space floor ceiling light materials layout walls plan acoustic height room metres structure facade client screens
builder construction contractor site foreman carpenter mason roofer concrete : site build concrete timber load materials foundation scaffold crew schedule code permit beam safety
plumber plumbing heating installer boiler hvac : pipe flow temperature pressure valve install boiler system commissioning refrigerant radiators tools certificate water leak
electrician electrical wiring : voltage current circuit wire breaker load ground panel amps watts code insulation
civil structural engineer bridge infrastructure urban planner planning town mayor city-council : traffic streets road residents public land zoning budget infrastructure town lanes parking drainage population planners voters
mechanic garage automotive car vehicle driver motorist motorcycle : car engine brake oil tyre fuel vehicle road repair mileage battery parts drive garage wheels
truck trucker haulage lorry delivery courier logistics freight supply-chain shipping warehouse fleet distribution : pallet load warehouse freight shipment truck route stock inventory storage bulk cold humidity delivery containers forklift fleet carrier supply handling
factory manufacturing plant production industrial operator machine assembly : machine line workers production shift process quality output maintenance press safety equipment plant material zones
safety health-and-safety hazard occupational inspector : workers exposure hazard protection risk training limit equipment records protective inspection incident hearing shift
mining miner oil gas drilling geologist geology : rock ore drill well seam mineral deposit layer pit reservoir core
energy power utility solar wind renewable grid electricity : power kilowatt grid output turbine panel energy capacity electricity storage battery yield peak generation
off-grid cabin hut remote rural countryside village without mains : battery panel generator well stove lamp water phone wood distance charge fence snow road neighbours
scientist researcher research laboratory lab chemist chemistry : experiment sample reaction measured results method study data laboratory compound concentration test molecule hypothesis
physicist physics thermodynamics engineer mechanical : energy work force heat temperature equation law ideal cycle kelvin pressure efficiency divided coefficient ratio velocity
astronomer astronomy space aerospace : star planet telescope orbit light galaxy sky mass observatory
historian history archaeologist museum curator heritage genealogist : century ancient period war empire archive site artefacts origins king records tradition dated collection exhibition visitors
mathematician statistician statistics data analyst scientist : data model sample average variance probability dataset distribution error estimate chart
software developer programmer coder web app engineer devops game : code function api library server software user bug build data app framework version script test
it administrator admin network system helpdesk cybersecurity security ciso : server users access login single sign-on policy audit log role workstation network credentials vault device lock patch permissions
beginner newbie new novice computers non-technical first : simple easy step think remember help start basic little learn little by little write set up
founder startup entrepreneur business owner shop shopkeeper store retail retailer boutique e-commerce : customers sales profit margin stock shop store price brand market staff product revenue cost cash supplier growth launch
manager management supervisor team leader director executive ceo project : team staff cost plan goals performance meeting budget schedule productivity company deadline employees decision
hr human-resources recruiter hiring employer personnel : employees staff hire candidate policy leave salary contract interview workplace training benefits onboarding
accountant accounting bookkeeper auditor tax taxes : tax income deduct percent rate capital expense records return allowance charge audit relief threshold ledger
banker bank loan lender lending credit finance investor investment trader fund wealthy broker : loan debt interest yield risk return cash capital lenders repayment ratio market asset portfolio percent agreement credit tenor investors
economist economics : demand supply prices inflation growth market employment income gdp trade
insurance insurer underwriter claims : policy premium claim cover risk loss damage liability insured
marketing marketer advertising brand social-media influencer : audience campaign brand customers engagement content post followers message channel
sales salesperson account-executive : customer price quote deal discount client seat plan
procurement purchasing buyer tender : tender supplier bid contract award criteria price penalty bond delivery specification lot
lawyer attorney legal paralegal solicitor counsel judge court : court law clause liability rights claim legal statute case party breach evidence contract jurisdiction damages
police detective officer forensic crime investigator : evidence scene suspect crime witness arrest report officers
firefighter fire rescue emergency responder disaster relief humanitarian crisis aid flood earthquake : emergency disaster shelter relief survivors victims evacuation supplies rescue displaced crisis deploy response feeding water tents affected
soldier military army navy veteran defence defense : troops base combat deployment field unit mission service weapons
politician policy adviser advisor government minister legislator diplomat regulator official civil public : policy law government programme funding ban target public subsidies measures member states regulation citizens reform council levers schemes
council municipal local community neighbourhood social worker : community local residents council programme families neighbours volunteers funding public support town centre
charity nonprofit ngo fundraiser volunteer foundation donor : donors donation volunteers charity fund gift grant community cause mission give raise
church pastor priest religious faith : faith prayer church community service worship tradition holy
journalist reporter writer novelist author editor blogger podcaster press : story sources readers write interview report article publish facts draft quote reader deadline scene character
hostile border dissident activist whistleblower war censorship : border police phone sources risk surveillance arrest encrypted authorities checkpoint hide travel
photographer photography filmmaker camera video film : camera light shot lens shoot images pictures client edit scene film frame exposure location wedding
musician singer band composer guitarist dj producer : music song sound tune instrument notes rhythm stage play audience recording melody
artist painter sculptor illustrator graphic designer craft crafter potter jeweller jeweler : colour paint paper canvas design studio material clay shape brush art pattern
fashion tailor seamstress sewing textile knitting : fabric cloth thread stitch dye cotton wool garment wear pattern colour
actor theatre dancer performer : stage audience role costume rehearsal performance movement scene
freelance freelancer self-employed contractor consultant : client fee invoice project rate contract hours due deadline deliver ownership
coach athlete sport sports player football soccer basketball rugby tennis team training : team players match training season game pitch ball performance recovery coach opponents substitutions fitness speed
runner running marathon triathlete cyclist cycling swimmer fitness gym trainer bodybuilder workout : training pace muscle miles kilometres heart recovery race workout strength legs energy endurance sets
hiker hiking trek trekking backpacker backpacking camper camping mountaineer climber climbing trail guide outdoors : trail camp pack tent weight summit metres altitude sleep ascent weather gear carry days boots stove descend client sun
skier skiing snowboarder winter cold : snow ice slope cold ski freeze temperature layers
sailor sailing captain boat boating yacht seafarer navy : boat sea wind deck sail harbour crew port waves anchor
pilot airline flight aviation cabin crew aircraft : flight cabin aircraft crew passengers feet altitude oxygen descend cockpit airport landing runway pressure
traveller traveler tourist travelling travel trip holiday vacation expat abroad visitor jungle amazon tropical safari : trip travel country airport visa flight passport hotel local pack visit weeks season fly insurance guide border embassy tropical
hotel hospitality travel-agent innkeeper host tour : guests rooms booking hotel service staff visitors season tour check-in
immigrant refugee migrant newcomer foreign language translator interpreter : language country visa documents apply permit speak translate words residence status
event organiser organizer planner wedding festival concert conference party bride venue open-air : event guests crowd festival visitors stage vendors permit hire booking outdoor day queue catering tickets stalls toilets
gamer gaming esports chess board : game play level player strategy console score
collector collecting antique hobbyist hobby enthusiast : collection rare value condition model piece auction hobby
commuter commute bus train railway transit : train station bus commute route ticket rush journey minutes work
remote-worker home-office telecommuter nomad : desk home laptop work video call schedule internet office
unemployed job-seeker career graduate jobseeker : job career skills interview employer apply experience training wage
budget low-income poor cheap frugal broke : cheap cost save money free price afford budget second-hand
worried anxious nervous afraid concerned stressed : normal worry anxious calm feel reassure safe ask doctor help mild
allergic allergy asthma sensitive : allergy reaction symptoms dust pollen avoid skin breathe
insomnia sleep night-shift shift : sleep night dark bed hours rest tired shift
desert hot arid drought : heat water dry shade sun sand evaporate
island coast coastal beach seaside : sea salt storm wind sand tide boats shore
mountain mountains andes himalaya alps high-altitude : altitude metres oxygen acclimatise thin air slope sleep ascent descend
""".strip().split("\n")
_TABLE = [(set(words(who.replace("-", " "))) | {stem(w) for w in who.split()}, words(about)) for who, _, about in (x.partition(" : ") for x in _WORLDS)]
# What every question of the kind has, so a page is no more about "benefits of cycling" for speaking of benefits.
SCAFFOLD = set(words("benefit benefits effect effects advantage advantages disadvantage cause causes reason reasons meaning mean means define definition describe description explain explanation type types kind kinds example examples use uses used "
                     "purpose importance important matter matters work works working difference way ways average best good bad many much long need get make happen difference information facts overview basics guide tips"))


# In "owner of a small cafe who works alone" only the cafe says what they need.
_FILLER = set(words("local large small big plan planner setting set up team manager person people someone lead head senior junior new open living with only who the for owner man woman old interested wants looking very"))


def echo(for_them: list[str], for_anyone: list[str]) -> dict[str, float]:
    """Words that turn up when the question is asked for this person, and much less when anyone asks it."""
    a, b = [set(words(x)) for x in for_them], [set(words(x)) for x in for_anyone]
    here, there = Counter(w for d in a for w in d), Counter(w for d in b for w in d)
    more = {w: math.log((n / len(a) + 0.05) / (there[w] / max(1, len(b)) + 0.05)) for w, n in here.items() if len(w) > 2 and not w.isdigit()}
    return {w: min(x, 2.2) / 1.4 for w, x in more.items() if x > 0.3}


def related(role: str, heard: dict[str, float] | None = None) -> dict[str, float]:
    """Words a text for this person is likely to use, and how much each says. The person's own words count most."""
    own = (set(words(role.replace("-", " "))) | set(words(role))) - _FILLER
    out: Counter = Counter()
    for who, about in _TABLE:
        if hit := own & who:
            for w in set(about):
                out[w] += min(1.0, 0.6 + 0.2 * len(hit))
            for w in who - own:
                out[w] += 0.7
    out = Counter({w: 0.7 * min(x, 1.6) for w, x in out.items()})
    out.update(heard or {})
    return dict(out) | {w: max(2.0, out[w]) for w in own}


def fit(role: dict[str, float], docs: list[list[str]], about: set[str]) -> list[float]:
    """How well each text suits the person, next to the other texts. Words of the question itself and words that most of the texts have say nothing."""
    counts = [Counter(d) for d in docs]
    n = len(docs)
    seen = Counter(w for c in counts for w in c if w in role)
    out = []
    for c in counts:
        size = sum(c.values()) or 1
        total = sum(weight * math.log(1 + n / seen[w]) * min(c[w], 3) ** 0.5 for w, weight in role.items() if c[w] and w not in about)
        out.append(total / (1 + 0.25 * math.log1p(size / 60)))
    return out


def topic(query: str) -> list[str]:
    """What the question is about, without "benefits of" and "how does … work"."""
    q = words(query)
    return [w for w in q if w not in SCAFFOLD] or q
