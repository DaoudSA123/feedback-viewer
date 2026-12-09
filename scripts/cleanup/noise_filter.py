"""Second clean-up filter for GLiNER person predictions (English and French, built for parity).

GLiNER finds *people*, not only *names*, so it flags family words, nationalities,
and program acronyms. Ordinary English and French dictionary words are not repeated
in the lists below. This filter:
  - drops a flag that is only listed cleanup words ("ex-husband", "denturist"),
  - removes a listed word wherever it sits, and keeps every other word redacted
    ("ex-husband Jacob" -> "Jacob", "realtor Sarah" -> "Sarah"),
  - drops a span only when every word is a listed cleanup word.
    A listed word inside a longer span stays visible, and the other words stay redacted
    ("Airbnb Sarah" keeps "Sarah").
    A one-word span that is only a dictionary job word ("Cook", "Farmer", "Crane") is left
    visible by the dictionary check. Those words are not repeated in the lists below.
  - drops nationalities ("Canadian" / "Canadienne", "Nigerian" / "Nigérian"),
  - drops place names ("Ottawa", "Kenya", "Toronto", "Canada"), including a
    multi-word place ("Nova Scotia", "Prince Edward Island"),
  - never redacts Government of Canada program, account and form acronyms that are
    not already dictionary words (EI/AE, CPP/RPC, NAS, TFSA/CELI, IMM 5707...),
    including when GLiNER joins them to a name ("CRA Sarah" -> only "Sarah" is redacted).
  - never redacts federal and provincial service names ("Service Canada", "BCServices",
    "BC Services Card", "Alberta.ca Account", "Interac"), including a name glued on
    ("BCServices Sarah" -> only "Sarah" is redacted).
  - never redacts company and product names that are not already dictionary words
    ("Airbnb", "Uber", "Tim Hortons"), including a name glued on
    ("Airbnb Sarah" -> only "Sarah" is redacted).
    Dictionary brands ("Amazon", "Apple", "Google") stay in the dictionary files.
    A bare surname that is also a dictionary word ("Bell", "Rogers", "Ford") is not listed here.
  - never redacts holidays ("Remembrance Day", "Christmas", "Jour du Souvenir",
    "Action de grâce"), including a name glued on ("Remembrance Day Sarah" -> only
    "Sarah" is redacted). A bare word that is also a given name ("Noël") stays
    redacted, and so does a person's name that is only a holiday when "Day" follows
    ("Louis Riel" stays, "Louis Riel Day" is dropped).
  - never redacts a span that is only 1-3 letters ("RC", "Ann", "P.M.") or a one-word
    code of that length ("W1").

Usage, right after the model (this also runs the pronoun filter):
    entities = drop_noise(entities)   # each entity needs 'text', 'start', 'end'

Missing accents and one-letter typos of every list below (jobs, provinces, nationalities,
acronyms, family words, describing words) are filled in at the bottom of this file.
Place names, service brands, company names, and holidays are not given those
one-letter typos: "Géorgie" is one edit from "George".
A real dictionary word is not treated as a typo.

To cover a new word, add it in lowercase, in BOTH languages where it applies.
If it is already a line in the English or French dictionary, leave it there.
Accents are folded at match time, so add one spelling (crédit covers credit):
  ROLE_WORDS        role and family words that are not already dictionary words.
                    Surname-shaped job words that are dictionary words (cook / farmer / crane)
                    stay in the dictionary and are not listed here.
  DESCRIBING_WORDS  words that describe a role (truck / camion, permanent / permanent)
  NATIONALITIES     nationality words (lebanese / libanais, libanaise)
  PLACES            countries and cities (kenya / ottawa / toronto), plus PLACE_PHRASES
  SERVICES          one-word service brands (bcservices / interac / nslsc)
  SERVICE_PHRASES   multi-word service names (service canada / bc services card)
  COMPANIES         one-word companies and products (amazon / airbnb / uber)
  COMPANY_PHRASES   multi-word companies (tim hortons / canadian tire)
  HOLIDAYS          one-word holidays that are not given names (christmas / halloween)
  HOLIDAY_PHRASES   multi-word holidays (remembrance day / jour du souvenir)
  GC_ACRONYMS       program, account and form acronyms (ei / ae)
  PROGRAM_WORDS     words that go with a program or money (crédit, revenu, salaire)
"""
import re
try:
    from .pronoun_filter import is_pronoun
except ImportError:  # running as a loose script next to pronoun_filter.py
    from pronoun_filter import is_pronoun

DETERMINERS = set("""
yr
""".split())

ROLE_WORDS = set("""
ex-husband ex-husbands ex-wife ex-wives
mari
conjoint-de-fait

great-grandparent great-grandfather great-grandfathers great-grandmother great-grandmothers
grand-parent
beaux-pères

mother-in-law mothers-in-law father-in-law fathers-in-law
son-in-law sons-in-law daughter-in-law daughters-in-law brother-in-law brothers-in-law
sister-in-law sisters-in-law in-laws
sœur sœurs
belle-sœur belles-sœurs

agentes
employeuse superviseure

usagère
personne-à-charge

liquidatrice
répondante

realtor
denturist
fournisseuse
ingénieure
camionneuse
denturologiste

cheffe
appellee
podologo abogada esposa
mr mrs dr lt
lastname firstname
wifes coffreur
great-grandparents
anfant emloyer
pasteur pasteure pasteures
admin admins
physiothérapeute dietician
parajuriste
entrepreneure
public-servant
aesthetician
recruteuse mamie
coordonnatrice
intimée appelante
non-résident non-résidente
menuisière monteur-ajusteur
répartitrice commis-comptable
aidante investisseuse
plombière
petit-enfant
arrière-grand-parent
locateur locatrice
letter-carrier
développeuse
docteure
formworker forklift-operator
nom-de-famille
maris

realtors
denturists
ombudsmans
dieticians public-servants
aestheticians
letter-carriers formworkers forklift-operators drs cheffes podologos abogadas
employeuses
superviseures
procuratrices auteures
docteures
professeures ingénieures techniciennes
chauffeuses camionneuses
aide-soignants aide-soignantes
consultantes
soudeuses
denturologistes
soldates
cliniciennes optométristes salariées
coffreurs
programmeuses développeurs développeuses pharmaciennes
physiothérapeutes nutritionnistes parajuristes
inspectrices vérificatrices entrepreneures
sénatrices
esthéticiens
recruteuses coordonnateurs coordonnatrices conférencières
urologues podologues praticiennes
administratrices menuisières
monteurs-ajusteurs chiropraticiens chiropraticiennes diététistes
répartiteurs répartitrices commis-comptables aidants aidantes
investisseuses caristes
coursières officières intervenantes gérantes
conceptrices mairesses revendeuses
députées

conjoints-de-fait
madames mmes mlles
demandeuses utilisatrices
résidentes immigrantes
personnes-à-charge
liquidatrices
tutrices répondantes locatrices
appellees esposas
preneuses
migrantes ressortissantes
intimées appelantes défenderesses
non-résidents non-résidentes
noms-de-famille

successeure successeures
pensionnée pensionnées
vétérane vétéranes
traiteuse
aide-familiale
pipefitter pipe-fitter pipefitters tuyauteuse
timonière
psychothérapeutes
apicultrices
instructrice instructrices
endodontist endodontists endodontiste endodontistes
massotherapist massotherapists massothérapeute massothérapeutes
sonologist sonologists échographistes
réclamante réclamants
preparers
communicatrice
co-executor co-executors coexécuteur coexécutrice
hijabi hijabis
nouveau-née
""".split())

# Surname-shaped job words that are ordinary dictionary words (cook, farmer, crane,
# driver, parent) are not repeated here. They stay in the dictionary files.

DESCRIBING_WORDS = set("""
live-in
part-time full-time
dual-citizen
agronomiques
common-law
covid covid-19 covid19
self-employed
binational binationale
accompagnante
compassionnel
evisa
courriels
biometric biometrics
temps-partiel temps-plein mi-temps
benjamin
single-parent
non-profit
parrainages
nato otan ielts
nslc
kacka
vapotage vapoter
identifiants
sous-employé
sans-emploi
e-transfer
quran
avc
thermopompe thermopompes heat-pump
constructrice
tornados
power-of-attorney
""".split())

NATIONALITIES = set("""
canadian canadians cdn
american americans
english scottish
irish
german italian spanish
portuguese russian
romanian bulgarian hungarian
greek turkish
albanian bosnian serbian croatian
slovenian slovenian slovak czech
lithuanian latvian estonian
finnish swedish norwegian
belgian austrian swiss
luxembourgish icelandic
maltese maltaise cypriot moldovan
belarusian biélorusse macedonian
ukrainian
armenian georgian
azerbaijani azerbaïdjanaise kazakhe uzbek ouzbek
tajik turkmen turkmène kyrgyz
korean japanese chinese
taiwanese taïwanais taïwanaise mongolian
burmese cambodian
laotian vietnamese
filipino filipina indonesian
malaysian singaporean singapourien singapourienne
indian pakistani
bangladeshi bangladaise nepali nepalese
bhutanese bhoutanais sri-lankan srilankan lankan
maldivian maldivien
iranian iraqi syrian
lebanese jordanian jordanien
palestinian palestine israeli
saudi émirati émirienne kuwaiti koweïtien koweïtienne
qatari qatarien qatarienne bahraini bahreïni omanais yéménite yemeni
turkish kurdish persian arab
egyptian libyan tunisian
algerian moroccan
mauritanian mauritanien
nigérienne
ghanaian ghanéen ghanéenne ivorian
béninoise togolese
malian senegalese
guinean bissau-guinean bissau-guinéen
sierra-leonean sierra-léonais liberian libérienne
gambian gambien gambienne
cameroonian chadian tchadien tchadienne
central-african gabonese
congolese
equatorial-guinean équato-guinéen sao-tomean santoméen
cape-verdean cap-verdien cap-verdienne
ethiopian eritrean érythréen
somali djiboutian djiboutien djiboutienne
kényane ugandan tanzanian tanzanien tanzanienne
rwandan rwandais rwandaise burundian burundaise
sudanese south-sudanese sud-soudanais sud-soudanaise
south-african
angolan angolaise mozambican mozambicain mozambicaine
zambian zambien zambienne zimbabwean zimbabwéen zimbabwéenne
malawian malawite namibian namibien namibienne botswanan botswanais botswanaise
mosotho basotho swazi swati malagasy mauritian mauricien
seychellois comorian comorien comorienne
mexican american
canadian quebecer quebecker
albertan albertans albertain albertaine albertains albertaines
ontarian ontarians ontarien ontarienne ontariens ontariennes
manitoban manitobans manitobain manitobaine manitobains manitobaines
saskatchewanian saskatchewanais saskatchewanaise
british-columbian britanno-colombien britanno-colombienne
new-brunswicker néo-brunswickois néo-brunswickoise
nova-scotian néo-écossais néo-écossaise
newfoundlander newfoundlanders terre-neuvienne terre-neuviens
labradorian labradorians
prince-edward-islander prince-édouardien
yukoner yukoners yukonnais yukonnaise
nunavummiut nunavummiuq
ténois franco-ténois
maritimer maritimers
torontonian torontonians torontois torontoise
montrealer montrealers montréalais montréalaise
ottawan ottawans ottavien ottavienne
calgarian calgaryens edmontonian edmontonians
vancouverite vancouverites vancouverois vancouveroise
winnipeger winnipegeois haligonian haligonians
saskatonian
guatemalan honduran hondurienne
salvadoran nicaraguan
costa-rican costaricaine panamanian
cuban dominican haitian
jamaican trinidadian trinidadien
barbadian barbadien barbadienne bahamian bahaméen bahaméenne
guyanese guyanaise surinamese surinamais surinamaise
colombian venezuelan
ecuadorian équatorienne peruvian
bolivian chilean
argentinian brazilian
uruguayan uruguayenne paraguayan
australian new-zealander zealander zélandais zélandaise
fijian fidjien fidjienne samoane tongan
african european asian
latino latina hispanic caribéen caribean caribbean
tamil tamoule punjabi
inuit inuk
monténégrine kosovare ouzbèke tadjike bhoutanaise sri-lankais sri-lankaise maldivienne
bahreïnie omanaise émirien émiratie beninese bissau-guinéenne sierra-léonaise
équato-guinéenne santoméenne seychelloise lésothan lésothane guyanien guyanienne
labradorien labradorienne prince-édouardienne calgarien calgarienne
edmontonien edmontonienne winnipegoise haligonien haligonienne
saskatonien saskatonienne tongien tongienne
pendjabie nunavutois nunavutoise
territorian territorians ténoise franco-ténoise
""".split())

# Countries and cities (EN and FR). A place word is always left visible, including
# inside a longer span ("Kenya Hassan" keeps "Hassan"). Words that are also
# given names (Victoria, Jordan, London, Hamilton) are here because the place
# is the one GLiNER marks. "Edward", "George", "John" and "Saint" are not:
# they stay redacted unless the whole multi-word place matches PLACE_PHRASES.
PLACES = set("""
canada kenya keny ottawa toronto montréal vancouver calgary edmonton
winnipeg québec hamilton kitchener waterloo london halifax victoria
windsor oshawa saskatoon regina kelowna barrie sherbrooke guelph abbotsford
kingston gatineau laval longueuil burnaby richmond oakville burlington
brampton mississauga markham vaughan scarborough etobicoke fredericton
moncton charlottetown iqaluit whitehorse yellowknife lethbridge nanaimo
kamloops chilliwack peterborough belleville cornwall brandon thompson
ajax pickering whitby milton brantford cambridge welland niagara sudbury
timmins dartmouth brossard terrebonne repentigny blainville drummondville
granby rimouski shawinigan saguenay chicoutimi jonquière
lévis coquitlam langley saanich kanata nepean orléans
chelsea dieppe airdrie leduc lloydminster yorkton
estevan weyburn penticton vernon cranbrook squamish
bathurst edmundston miramichi campbellton truro kentville summerside
stratford stephenville inuvik sarnia woodstock orillia collingwood
kenora dryden victoriaville magog rouyn-noranda alma matane gaspé
boucherville chambly beloeil mirabel
ontario québec alberta manitoba saskatchewan yukon nunavut
newfoundland labrador brunswick pei columbia colombie
colombie-britannique nouvelle-écosse
terre-neuve-et-labrador nouveau-brunswick île-du-prince-édouard
ipe nwt tno c-b cb bc
nairobi mombasa lagos abuja accra cairo johannesburg pretoria durban
kampala kigali lusaka harare dakar abidjan bamako casablanca tunis
alger algiers dubai doha riyadh jeddah delhi mumbai bombay kolkata
chennai bangalore hyderabad karachi lahore islamabad dhaka colombo
kathmandu beijing guangzhou shenzhen taipei tokyo osaka seoul
singapore singapour bangkok jakarta hanoi saigon sydney melbourne brisbane
perth auckland christchurch manchester birmingham glasgow dublin
paris lyon marseille brussels bruxelles amsterdam rotterdam berlin munich
frankfurt rome milan madrid barcelona lisbon lisbonne vienna
geneva genève zurich zurich stockholm oslo copenhagen helsinki
warsaw varsovie prague budapest bucharest athens istanbul ankara moscow
moscou kyiv kiev mexique guadalajara monterrey bogotá
santiago washington seattle boston chicago houston dallas atlanta miami
detroit minneapolis denver philadelphia
afghanistan albania albanie algeria algérie andorra andorre angola
argentina armenia arménie australia australie austria autriche
azerbaijan azerbaïdjan bahamas bahrain bahreïn bangladesh
barbados belarus biélorussie belgium belize
bhutan bhoutan bolivia bolivie bosnia bosnie botswana brazil
brunei bulgaria bulgarie burundi cambodia cambodge cameroon cameroun chad tchad
chile colombia comoros comores congo croatia croatie cuba
cyprus czechia tchéquie denmark danemark djibouti dominica
dominique ecuador egypt égypte eritrea érythrée
estonia estonie eswatini ethiopia éthiopie fiji fidji finland finlande
france gabon gambia gambie georgia géorgie germany ghana
greece grèce grenada guatemala guyana
haïti honduras hungary hongrie iceland islande india indonesia indonésie
iran iraq irak ireland irlande israël italy italie
jamaica jamaïque jordan jordanie kazakhstan kiribati
kosovo kuwait koweït kyrgyzstan kirghizistan laos latvia lettonie
lebanon liban lesotho liberia libya libye liechtenstein lithuania lituanie
luxembourg madagascar malawi malaysia malaisie maldives mali
mauritania mauritanie mauritius micronesia moldova moldavie monaco
mongolia monténégro maroc mozambique myanmar
birmanie namibia namibie nauru népal netherlands nicaragua niger
nigeria norway norvège oman pakistan palau palestine paraguay
peru poland pologne portugal qatar romania roumanie
russia russie rwanda samoa sénégal serbia serbie seychelles
slovakia slovaquie slovenia slovénie somalia somalie spain espagne
sudan soudan suriname sweden switzerland syria syrie
taïwan tajikistan tadjikistan tanzania tanzanie thailand
thaïlande togo tonga tunisia tunisie turquie turkmenistan
tuvalu uganda ouganda ukraine uruguay uzbekistan ouzbékistan
vanuatu venezuela vietnam yémen zambia zambie zimbabwe
pays-bas états-unis royaume-uni émirats-arabes-unis
arabie-saoudite afrique-du-sud soudan-du-sud
nouvelle-zélande corée-du-nord corée-du-sud
guinée-équatoriale côte-d-ivoire
burkina-faso sierra-leone cap-vert sao-paulo buenos-aires los-angeles
hong-kong puerto-rico el-salvador kuala-lumpur addis-ababa dar-es-salaam
cape-town abu-dhabi ho-chi-minh san-francisco new-york
england britain grande-bretagne pays-de-galles
canda canadda
st-catharines saint-catharines st-hyacinthe saint-hyacinthe
""".split())

# Multi-word places whose pieces are names or ordinary words on their own
# ("Prince", "Edward", "Saint", "John", "George"). Matched after accent folding.
PLACE_PHRASES = {
    ("british", "columbia"),
    ("colombie", "britannique"),
    ("nova", "scotia"),
    ("nouvelle", "ecosse"),
    ("new", "brunswick"),
    ("nouveau", "brunswick"),
    ("prince", "edward", "island"),
    ("ile", "du", "prince", "edouard"),
    ("northwest", "territories"),
    ("territoires", "du", "nord", "ouest"),
    ("newfoundland", "and", "labrador"),
    ("terre", "neuve"),
    ("terre", "neuve", "et", "labrador"),
    ("red", "deer"),
    ("thunder", "bay"),
    ("medicine", "hat"),
    ("north", "bay"),
    ("cape", "breton"),
    ("saint", "john"),
    ("st", "john"),
    ("saint", "johns"),
    ("st", "johns"),
    ("prince", "george"),
    ("prince", "albert"),
    ("saint", "albert"),
    ("st", "albert"),
    ("fort", "mcmurray"),
    ("grande", "prairie"),
    ("maple", "ridge"),
    ("port", "coquitlam"),
    ("port", "moody"),
    ("richmond", "hill"),
    ("niagara", "falls"),
    ("new", "westminster"),
    ("sault", "ste", "marie"),
    ("trois", "rivieres"),
    ("saint", "jean"),
    ("saint", "hyacinthe"),
    ("saint", "jerome"),
    ("saint", "john"),
    ("new", "york"),
    ("los", "angeles"),
    ("san", "francisco"),
    ("united", "states"),
    ("united", "kingdom"),
    ("etats", "unis"),
    ("royaume", "uni"),
    ("united", "arab", "emirates"),
    ("emirats", "arabes", "unis"),
    ("south", "africa"),
    ("afrique", "du", "sud"),
    ("south", "sudan"),
    ("soudan", "du", "sud"),
    ("new", "zealand"),
    ("nouvelle", "zelande"),
    ("costa", "rica"),
    ("sri", "lanka"),
    ("saudi", "arabia"),
    ("arabie", "saoudite"),
    ("hong", "kong"),
    ("puerto", "rico"),
    ("el", "salvador"),
    ("czech", "republic"),
    ("republique", "tcheque"),
    ("dominican", "republic"),
    ("republique", "dominicaine"),
    ("ivory", "coast"),
    ("cote", "ivoire"),
    ("burkina", "faso"),
    ("sierra", "leone"),
    ("cape", "verde"),
    ("cap", "vert"),
    ("papua", "new", "guinea"),
    ("north", "korea"),
    ("south", "korea"),
    ("coree", "du", "nord"),
    ("coree", "du", "sud"),
    ("equatorial", "guinea"),
    ("guinee", "equatoriale"),
    ("guinea", "bissau"),
    ("guinee", "bissau"),
    ("bosnia", "and", "herzegovina"),
    ("bosnie", "herzegovine"),
    ("trinidad", "and", "tobago"),
    ("sao", "tome"),
    ("cape", "town"),
    ("abu", "dhabi"),
    ("addis", "ababa"),
    ("dar", "es", "salaam"),
    ("kuala", "lumpur"),
    ("white", "river"),
    ("berens", "river"),
    ("eagle", "river"),
    ("swan", "valley"),
    ("st", "catharines"),
    ("saint", "catharines"),
    ("north", "vancouver"),
    ("mont", "valin"),
    ("buenos", "aires"),
    ("sao", "paulo"),
    ("ho", "chi", "minh"),
}

# Federal and provincial service brands (EN and FR). A service word is always left
# visible, including inside a longer span ("BCServices Sarah" keeps "Sarah").
# One-word and glued forms live in SERVICES. Multi-word names live in SERVICE_PHRASES
# so a bare "Service" or "Partner" still stays redacted.
# CRA and My Service Canada Account sign-in: GCKey, Interac sign-in partner,
# BC Services Card, Alberta.ca Account (MyAlberta Digital ID is the old Alberta name).
# Sun Life delivers the Canadian Dental Care Plan. Canada Life delivers the
# public service health plan. NSLSC is the Canada Student Loans service centre.
SERVICES = set("""
bcservices bc-services bcservicescard bc-services-card bcservicecard
servicecanada myservicecanada myservicecanadaaccount myaccount mondossier
serviceontario servicealberta servicenewbrunswick servicenovascotia
mygovnl mypei myyukon myalberta myalbertadigitalid
clicséqur saaqclic healthgateway worksafebc
mysaskhealthrecord yourhealthns myhealthnb myhealthalberta
arrivecan interac nslsc csnpe icbc wsib ramq saaq
sunlife canadalife alberta.ca ontario.ca guichet-emplois
""".split())

SERVICE_PHRASES = {
    ("bc", "services"),
    ("bc", "service"),
    ("bc", "services", "card"),
    ("bc", "service", "card"),
    ("carte", "bc", "services"),
    ("service", "canada"),
    ("services", "canada"),
    ("service", "canada", "labs"),
    ("my", "service", "canada"),
    ("my", "service", "canada", "account"),
    ("mon", "dossier", "service", "canada"),
    ("service", "ontario"),
    ("service", "alberta"),
    ("service", "new", "brunswick"),
    ("service", "nova", "scotia"),
    ("access", "nova", "scotia"),
    ("services", "québec"),
    ("alberta.ca", "account"),
    ("compte", "alberta.ca"),
    ("my", "alberta", "digital", "id"),
    ("myalberta", "digital", "id"),
    ("my", "ontario", "account"),
    ("ontario.ca", "login"),
    ("my", "ns", "account"),
    ("my", "gov", "nl"),
    ("saskatchewan", "account"),
    ("health", "gateway"),
    ("my", "health", "records"),
    ("my", "health", "alberta"),
    ("sign-in", "partner"),
    ("sign", "in", "partner"),
    ("interac", "sign-in", "partner"),
    ("partenaire", "de", "connexion"),
    ("job", "bank"),
    ("guichet", "emplois"),
    ("revenue", "canada"),
    ("revenu", "canada"),
    ("rev", "canada"),
    ("health", "canada"),
    ("santé", "canada"),
    ("immigration", "canada"),
    ("passport", "canada"),
    ("passeport", "canada"),
    ("canada", "pension", "plan"),
    ("régime", "de", "pensions", "du", "canada"),
    ("canadian", "dental", "plan"),
    ("canadian", "dental", "care", "plan"),
    ("régime", "canadien", "de", "soins", "dentaires"),
    ("my", "business", "account"),
    ("mon", "dossier", "entreprise"),
    ("represent", "a", "client"),
    ("représenter", "un", "client"),
    ("my", "vac", "account"),
    ("bc", "housing"),
    ("bc", "health", "care"),
    ("worksafe", "bc"),
    ("retraite", "québec"),
    ("revenu", "québec"),
    ("sun", "life"),
    ("canada", "life"),
    ("national", "student", "loans", "service", "centre"),
    ("centre", "de", "service", "national", "de", "prêts", "aux", "étudiants"),
}

# Companies and products that are not already dictionary words (EN and FR).
# A company word is left visible inside a longer span ("Airbnb Sarah" keeps "Sarah").
# One-word brands live in COMPANIES. Multi-word names live in COMPANY_PHRASES.
# Dictionary brands and surname-brands ("Amazon", "Bell", "Rogers", "Ford") are not listed.
COMPANIES = set("""
airbnb uber lyft doordash door-dash instacart skipthedishes
walmart wal-mart costco shopify ebay etsy paypal remitly amex
facebook instagram tiktok tik-tok netflix spotify youtube
whatsapp snapchat linkedin github microsoft xbox hotmail
gmail icloud aws amzn ibm salesforce nvidia
samsung starbucks westjet telus scotiabank scotia loblaws sobeys
dollarama kijiji mastercard rexall wawanesa desjardins
simplii manulife wealthsimple questrade cibc hsbc eqbank
fedex purolator dhl canpar intelcom dayforce ceridian
honda toyota hyundai nissan mazda volkswagen audi kia subaru chevrolet
chevy gmc chrysler bmw mercedes lexus acura tesla lululemon nike
adidas ikea kfc popeyes pharmaprix
vidéotron couche-tard petro-canada hydro-québec
provigo superc super-c freshco foodland rona canac lcbo saq
bestbuy fido koodo sunwing vrbo
wayfair booking.com hotels.com
molson coors budweiser labatt koho abbvie catelli
""".split())

COMPANY_PHRASES = {
    ("tim", "hortons"),
    ("tim", "horton"),
    ("canadian", "tire"),
    ("home", "depot"),
    ("best", "buy"),
    ("canada", "post"),
    ("postes", "canada"),
    ("air", "canada"),
    ("royal", "bank"),
    ("banque", "royale"),
    ("national", "bank"),
    ("banque", "nationale"),
    ("banque", "nationale", "du", "canada"),
    ("bank", "of", "montreal"),
    ("banque", "de", "montreal"),
    ("shoppers", "drug", "mart"),
    ("no", "frills"),
    ("burger", "king"),
    ("pizza", "hut"),
    ("pizza", "pizza"),
    ("coors", "light"),
    ("blue", "moon"),
    ("bleu", "moon"),
    ("molson", "exel"),
    ("blue", "cross"),
    ("croix", "bleue"),
    ("coast", "capital"),
    ("peoples", "trust"),
    ("swiss", "chalet"),
    ("boston", "pizza"),
    ("second", "cup"),
    ("home", "hardware"),
    ("london", "drugs"),
    ("uber", "eats"),
    ("skip", "the", "dishes"),
    ("door", "dash"),
    ("circle", "k"),
    ("petro", "canada"),
    ("couche", "tard"),
    ("great", "west"),
    ("old", "navy"),
    ("dollar", "tree"),
    ("giant", "tiger"),
    ("food", "basics"),
    ("sport", "chek"),
    ("canada", "goose"),
    ("holiday", "inn"),
    ("via", "rail"),
    ("freedom", "mobile"),
    ("public", "mobile"),
    ("american", "express"),
    ("western", "union"),
    ("prime", "video"),
    ("disney", "plus"),
    ("pc", "financial"),
    ("hydro", "one"),
    ("hydro", "ottawa"),
    ("hydro", "québec"),
    ("bc", "hydro"),
    ("bell", "canada"),
    ("bureau", "en", "gros"),
    ("tiktok", "lite"),
    ("tik", "tok"),
    ("wal", "mart"),
}

# Holidays (EN and FR). A holiday word is always left visible, including inside a
# longer span ("Remembrance Day Sarah" keeps "Sarah"). One-word holidays that are
# not given names live in HOLIDAYS. Multi-word names live in HOLIDAY_PHRASES so a
# bare given name stays redacted ("Noël", "Louis Riel", "Terry Fox", "Grace").
# "Day" is cleared only inside a holiday phrase ("Remembrance Day").
HOLIDAYS = set("""
christmas xmas easter halloween
hanukkah hanukah hanoucca chanukah
diwali dipavali kwanzaa nowruz holi vesak passover juneteenth
saint-jean-baptiste st-jean-baptiste saint-valentin st-valentin
eid-al-fitr eid-al-adha aid-el-fitr aid-el-adha
""".split())

HOLIDAY_PHRASES = {
    ("remembrance", "day"),
    ("jour", "du", "souvenir"),
    ("canada", "day"),
    ("fête", "du", "canada"),
    ("victoria", "day"),
    ("fête", "de", "la", "reine"),
    ("fête", "de", "victoria"),
    ("good", "friday"),
    ("vendredi", "saint"),
    ("easter", "sunday"),
    ("easter", "monday"),
    ("dimanche", "de", "pâques"),
    ("lundi", "de", "pâques"),
    ("labour", "day"),
    ("labor", "day"),
    ("fête", "du", "travail"),
    ("thanksgiving", "day"),
    ("action", "de", "grâce"),
    ("action", "de", "grâces"),
    ("christmas", "day"),
    ("christmas", "eve"),
    ("jour", "de", "noël"),
    ("veille", "de", "noël"),
    ("boxing", "day"),
    ("lendemain", "de", "noël"),
    ("new", "year"),
    ("new", "years"),
    ("new", "year", "day"),
    ("new", "years", "day"),
    ("new", "year", "eve"),
    ("new", "years", "eve"),
    ("nouvel", "an"),
    ("jour", "de", "an"),
    ("family", "day"),
    ("louis", "riel", "day"),
    ("islander", "day"),
    ("heritage", "day"),
    ("civic", "holiday"),
    ("civic", "day"),
    ("british", "columbia", "day"),
    ("saskatchewan", "day"),
    ("new", "brunswick", "day"),
    ("natal", "day"),
    ("nunavut", "day"),
    ("discovery", "day"),
    ("terry", "fox", "day"),
    ("simcoe", "day"),
    ("national", "patriots", "day"),
    ("journée", "nationale", "des", "patriotes"),
    ("saint", "jean", "baptiste"),
    ("st", "jean", "baptiste"),
    ("fête", "nationale"),
    ("fête", "nationale", "du", "québec"),
    ("national", "day", "for", "truth", "and", "reconciliation"),
    ("truth", "and", "reconciliation", "day"),
    ("truth", "and", "reconciliation"),
    ("journée", "nationale", "de", "la", "vérité", "et", "de", "la", "réconciliation"),
    ("orange", "shirt", "day"),
    ("journée", "du", "chandail", "orange"),
    ("national", "indigenous", "peoples", "day"),
    ("journée", "nationale", "des", "peuples", "autochtones"),
    ("valentine", "day"),
    ("valentines", "day"),
    ("saint", "valentin"),
    ("st", "valentin"),
    ("saint", "patrick", "day"),
    ("st", "patrick", "day"),
    ("mother", "day"),
    ("father", "day"),
    ("fête", "des", "mères"),
    ("fête", "des", "pères"),
    ("groundhog", "day"),
    ("eid", "al", "fitr"),
    ("eid", "al-fitr"),
    ("eid", "al", "adha"),
    ("eid", "al-adha"),
    ("aid", "el", "fitr"),
    ("aid", "el-fitr"),
    ("aid", "el", "adha"),
    ("aid", "el-adha"),
    ("eid", "mubarak"),
    ("chinese", "new", "year"),
    ("lunar", "new", "year"),
    ("nouvel", "an", "chinois"),
    ("rosh", "hashanah"),
    ("yom", "kippur"),
}

# Government of Canada program, benefit, account and form acronyms (EN and FR).
# Registered accounts sit with CELI: REER, REEE, REEI, FERR, CELIAPP, and the plans
# people open or withdraw from next to them (REEP, FRV). Dictionary words such as
# SIN, RAP, and CRI are not repeated here.
GC_ACRONYMS = set("""
cra esdc edsc ircc sc msca mdsc gc cbsa asfc
ei ae nas noa avc cpp rpc qpp rrq oas sv srg oasp
ccb acs cdb cwb acst actb gst hst tps tvh cerb pcu crb pcre cesb
cdcp rcsd rcsdc dtc ciph rdsp reei resp reee clb tfsa celi rrsp reer fhsa celiapp
rrif ferr lrsp reir lif frv rpp rpa dpsp rpdb prpp rpac rver vrsp
reep llp cesg scee qesi iqee gic cpg cdic sadc
celis tfsas reers rrsps reees resps reeis rdsps fhsas
copr pr rp pgwp pgwpp lmia eimt atip aiprp amm bn nr pm mp mpp
uci iuc noc cnp pnp pcp teer crs scg fsw cec fst trv vrt sowp bowp iec eic
prtd tvrp gcms gckey carm sinp oinp bcpnp ainp nbpnp nspnp peinp
netfile impotnet efile cews ssuc ceba cuec crcb crsb caip piac osap rafeo
ifhp pfsi phac aspc nihb ssna
t1 t3 t4 t4e t4a t5 t5007 rc4018
clégc hbp td1 nr4 nr5 t4oas t4aoas onu gov ns
cesb pcue crcb pcrepa crsb pcmre cwb pgwp ptpd bowp ptot copr crp fsw ptqf fst ptmsf
rcip prra rcmp grc cfia acia nrcan rncan pwgsc tpsgc osbl rcic wepp ppsc sppc
rprf viap itap isbn
""".split())
# Program and money words ("GST credit", "income tax", "impôt sur le revenu", "EI payment").
# "loan" / "prêt" and "gain" / "gains" are describing words instead: Loan and Gains are also names.
# A span that is only those words is dropped, and they stay redacted beside another name ("Loan Nguyen").
PROGRAM_WORDS = set("""
honoraria
paycheque paycheques
créancière
""".split())
FORM_NUMBER = re.compile(r"^(imm|rc|t|nr|isp|ins|sc|ccb|cit|emp)\s?-?\d{1,5}[a-z]{0,4}$", re.I)
ID_LIKE = re.compile(r"^[a-z]{0,8}\d{2,}[a-z0-9]{0,8}$", re.I)

OTHER_LANGUAGE_ROLES = {
    "زوجي", "زوجتي", "ابني", "ابنتي", "موظف", "الهجرة", "الجنسية",
    "سائق", "مواطن", "mujer", "esposa",
}
SENTENCE_STARTS = {
    ("i", "am"), ("i", "get"), ("i", "was"), ("i", "need"), ("i", "live"), ("i", "want"),
    ("je", "suis"), ("j", "ai"), ("je", "reçois"), ("je", "veux"),
    ("you", "guys"), ("who", "to"), ("dear", "sir"), ("am", "a"), ("am", "from"),
    ("im", "a"), ("im", "an"), ("soy", "mujer"),
}

ELISION = re.compile(r"^(l|d|qu|j|m|t|s)['’]", re.I)
WORD = re.compile(r"[\w'’\-\.]+")

def _norm(word):
    """Lowercase, strip punctuation, fold accents, French elision and a trailing possessive."""
    from .typos import fold

    w = word.lower().strip(".,;:!?\"'’()")
    w = ELISION.sub("", w)
    w = re.sub(r"['’]s$", "", w)
    return fold(w)

def _short_letter_span(text):
    """True when a span is only 1-3 letters, or one code of at most 3 characters.

    "RC", "Ann" and "P.M." are short. "W1" is a one-word code of that length.
    "J. Smith" has more than 3 letters, so it stays redacted.
    """
    raw_words = WORD.findall(text)
    if not raw_words:
        return False
    letters = re.findall(r"[^\W\d_]", text, flags=re.U)
    if not letters or len(letters) > 3:
        return False
    if len(raw_words) > 1:
        return not re.search(r"\d", text)
    core = re.sub(r"[^\w]", "", _norm(raw_words[0]), flags=re.U)
    return 1 <= len(core) <= 3

def _noise_token(w):
    return (w in ROLE_WORDS or w in DESCRIBING_WORDS or w in NATIONALITIES or w in PLACES
            or w in SERVICES or w in COMPANIES or w in HOLIDAYS or w in DETERMINERS
            or w in GC_ACRONYMS or w in PROGRAM_WORDS or is_pronoun(w)
            or w.isdigit() or bool(FORM_NUMBER.match(w)) or bool(ID_LIKE.fullmatch(w)))

def _is_role(w):
    return w in ROLE_WORDS or w in GC_ACRONYMS

def _is_cleanup_word(raw, force=False, age_phrase=False):
    """True when this word is a role, determiner, acronym, or other hard cleanup word.

    Describing words and nationalities are handled separately. A colour or folded
    adjective ("brown", "marie" from "marié") must not be pulled out of a name
    unless the span also has one of these hard cleanup words.
    """
    w = _norm(raw)
    if raw.endswith(".") and len(w) <= 2:        # an initial like "A." or "Ma." is part of a name
        return False
    if force:
        return True
    if raw in OTHER_LANGUAGE_ROLES or w in OTHER_LANGUAGE_ROLES:
        return True
    if (w in ROLE_WORDS or w in DETERMINERS or w in GC_ACRONYMS or w in SERVICES
            or w in COMPANIES or w in PROGRAM_WORDS
            or w.isdigit() or bool(FORM_NUMBER.match(w)) or bool(ID_LIKE.fullmatch(w))):
        return True
    if raw.lower().startswith(("l'", "l’", "d'", "d’")) and _is_role(w):
        return True
    # "8 y old": the single letter is part of the age, not a name.
    return bool(age_phrase and len(w) == 1)

def _phrase_hits(norms, phrases):
    """True for each word that sits inside a listed multi-word phrase."""
    hit = [False] * len(norms)
    n = len(norms)
    if n == 0:
        return hit
    lengths = sorted({len(phrase) for phrase in phrases}, reverse=True)
    for length in lengths:
        if length > n or length == 0:
            continue
        for i in range(n - length + 1):
            if tuple(norms[i:i + length]) in phrases:
                for j in range(i, i + length):
                    hit[j] = True
    return hit

def _place_hits(norms):
    """True for a place word, or for each word of a multi-word place."""
    hit = [w in PLACES for w in norms]
    for i, covered in enumerate(_phrase_hits(norms, PLACE_PHRASES)):
        if covered:
            hit[i] = True
    return hit

def _service_hits(norms):
    """True for a service brand, or for each word of a multi-word service name."""
    hit = [w in SERVICES for w in norms]
    for i, covered in enumerate(_phrase_hits(norms, SERVICE_PHRASES)):
        if covered:
            hit[i] = True
    return hit

def _company_hits(norms):
    """True for a company word, or for each word of a multi-word company name."""
    hit = [w in COMPANIES for w in norms]
    for i, covered in enumerate(_phrase_hits(norms, COMPANY_PHRASES)):
        if covered:
            hit[i] = True
    return hit

def _holiday_hits(norms):
    """True for a holiday word, or for each word of a multi-word holiday name."""
    hit = [w in HOLIDAYS for w in norms]
    for i, covered in enumerate(_phrase_hits(norms, HOLIDAY_PHRASES)):
        if covered:
            hit[i] = True
    return hit

def clean_span(span_text):
    """Return (offset, length) pieces to keep redacted. Empty means the whole span stays visible.

    A cleanup word is left out of those pieces, including when it sits in the middle,
    so "John teacher Smith" keeps "John" and "Smith" and leaves "teacher" visible.
    """
    s = span_text
    if is_pronoun(s) or not s.strip():
        return []
    if s.strip() in {"Im"}:  # Korean surname; do not treat the bare span as a pronoun
        word = s.strip()
        return [(s.find(word), len(word))]
    if FORM_NUMBER.match(s.strip()) or ID_LIKE.fullmatch(s.strip()) or re.fullmatch(r"[\d\W]+", s.strip()):
        return []
    if _short_letter_span(s):  # "RC", "Ann", "W1"; not "J. Smith"
        return []
    words = list(WORD.finditer(s))
    if not words:
        return []
    norms = [_norm(w.group()) for w in words]
    raw = [w.group() for w in words]
    place = _place_hits(norms)
    service = _service_hits(norms)
    company = _company_hits(norms)
    holiday = _holiday_hits(norms)
    if all(_noise_token(w) or place[i] or service[i] or company[i] or holiday[i]
           or w in OTHER_LANGUAGE_ROLES
           for i, w in enumerate(norms)):
        return []

    raw_low = [w.lower() for w in raw]
    forced = [False] * len(words)
    if raw_low[0] in ("j'ai", "j’ai"):
        forced[0] = True
    if len(words) >= 2 and (
        (raw_low[0], norms[1]) in SENTENCE_STARTS or (norms[0], norms[1]) in SENTENCE_STARTS
    ):
        forced[0] = True
        forced[1] = True
    age_phrase = norms[-1] in {"ans", "old"}

    hard = [
        _is_cleanup_word(word, force=forced[i], age_phrase=age_phrase)
        for i, word in enumerate(raw)
    ]
    # Nationalities, places, and holidays are always a cleanup word ("Canadian Sarah"
    # keeps Sarah, "Kenya Hassan" keeps Hassan, "Remembrance Day Sarah" keeps Sarah).
    # Describing words ("truck", "brown") are removed only once a hard cleanup word
    # is in the span, so a bare surname stays redacted.
    phrase = any(hard)
    cleanup = [
        hard[i] or norms[i] in NATIONALITIES or place[i] or service[i] or company[i]
        or holiday[i] or (phrase and norms[i] in DESCRIBING_WORDS)
        for i in range(len(words))
    ]

    ranges = []
    i = 0
    while i < len(words):
        if cleanup[i]:
            i += 1
            continue
        j = i + 1
        while j < len(words) and not cleanup[j]:
            j += 1
        start = words[i].start()
        finish = words[j - 1].end()
        if j == len(words):
            finish = max(finish, len(s.rstrip()))
        piece = s[start:finish]
        if piece.strip() and not _short_letter_span(piece):
            ranges.append((start, finish - start))
        i = j
    return ranges

def is_noise(span_text):
    return not clean_span(span_text)

def _prepare_lists():
    """Fold accents, then add one-letter typos of every hardcoded list."""
    from .typos import add_typos, fold

    GC_ACRONYMS.update(fold(word) for word in list(GC_ACRONYMS))
    SERVICES.update(fold(word) for word in list(SERVICES))
    COMPANIES.update(fold(word) for word in list(COMPANIES))
    HOLIDAYS.update(fold(word) for word in list(HOLIDAYS))
    global SERVICE_PHRASES, COMPANY_PHRASES, HOLIDAY_PHRASES
    SERVICE_PHRASES = {tuple(fold(part) for part in phrase) for phrase in SERVICE_PHRASES}
    COMPANY_PHRASES = {tuple(fold(part) for part in phrase) for phrase in COMPANY_PHRASES}
    HOLIDAY_PHRASES = {tuple(fold(part) for part in phrase) for phrase in HOLIDAY_PHRASES}
    fold_buckets = (
        ROLE_WORDS,
        DESCRIBING_WORDS,
        NATIONALITIES,
        PLACES,
        PROGRAM_WORDS,
        DETERMINERS,
        GC_ACRONYMS,
    )
    for bucket in fold_buckets:
        bucket.update(fold(word) for word in list(bucket))
    global PLACE_PHRASES
    PLACE_PHRASES = {tuple(fold(part) for part in phrase) for phrase in PLACE_PHRASES}
    # Places, service brands, company names, and holidays stay exact. One-letter
    # edits of those names are given names ("Géorgie" -> "George", "Noël" -> a name).
    typo_buckets = tuple(bucket for bucket in fold_buckets if bucket is not PLACES)
    exact = set()
    for bucket in fold_buckets:
        exact.update(bucket)
    for bucket in typo_buckets:
        add_typos(bucket, exact)
    # CELI, REER, TFSA: also allow a wrong or extra letter on these short forms.
    add_typos(GC_ACRONYMS, exact, min_len=4, sub_from=4, insert_from=4, delete_from=6)


_prepare_lists()


def drop_noise(entities, text_key="text"):
    out = []
    for e in entities:
        for off, n in clean_span(e[text_key]):
            if off or n != len(e[text_key]):
                out.append(dict(
                    e,
                    start=e["start"] + off,
                    end=e["start"] + off + n,
                    **{text_key: e[text_key][off:off + n]},
                ))
            else:
                out.append(e)
    return out
