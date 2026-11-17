"""Second clean-up filter for GLiNER person predictions (English and French, built for parity).

GLiNER finds *people*, not only *names*, so it flags "my son" / "mon fils", "the agent" /
"l'agent", nationalities and program acronyms. This filter:
  - drops a flag that is only role or family words ("my kid", "ma fille", "le défunt"),
  - TRIMS role words off the front of a flag that also contains a name
    ("my son Jacob" -> "Jacob", "mon fils Jean-François" -> "Jean-François"),
  - drops occupation and role phrases:
      English, last word is the job: "truck driver", "Uber Driver", "permanent resident"
      French, role word first:       "chauffeur de camion", "résident permanent", "agent de l'ARC"
    A company or other unknown word in front of a job is still dropped. A bare job that is
    also a surname ("Driver") can stay redacted when keep_occupation_surnames is on.
  - drops nationalities ("Canadian" / "Canadienne", "Nigerian" / "Nigérian"),
  - never redacts Government of Canada program, account and form acronyms
    (EI/AE, CPP/RPC, SIN/NAS, TFSA/CELI, IMM 5707...), including when GLiNER joins them to a
    role word ("CRA agent", "mon NAS") or a name ("CRA agent Sarah" -> only "Sarah" is redacted).

Usage, right after the model (this also runs the pronoun filter):
    entities = drop_noise(entities)   # each entity needs 'text', 'start', 'end'

Missing accents and one-letter typos of every list below (jobs, provinces, nationalities,
acronyms, family words, describing words) are filled in at the bottom of this file.
A real dictionary word is not treated as a typo.

To cover a new word, add it in lowercase, in BOTH languages where it applies:
  ROLE_WORDS        role and family words (son / fils)
  DESCRIBING_WORDS  words that describe a role (truck / camion, permanent / permanent)
  NATIONALITIES     nationality words (lebanese / libanais, libanaise)
  GC_ACRONYMS       program, account and form acronyms (ei / ae)
  PROGRAM_WORDS     words that go with an acronym (credit / crédit, payment / paiement)
  NEEDS_ARTICLE     role words that are also common surnames: dropped only after my/the/mon/le...
"""
import re
try:
    from .pronoun_filter import is_pronoun
except ImportError:  # running as a loose script next to pronoun_filter.py
    from pronoun_filter import is_pronoun

DETERMINERS = set("""
my our his her their your the a an any another this that new late ex of for
mon ma mes ton ta tes son sa ses notre nos votre vos leur leurs le la les l un une ce cet cette
nouveau nouvelle nouvel feu de du des d sans
old year years yr ans
""".split())

ROLE_WORDS = set("""
person persons people someone human being man woman lady stranger individual
personne personnes quelqu'un humain homme femme dame monsieur madame inconnu inconnue individu

husband wife spouse partner boyfriend girlfriend ex-husband ex-wife fiance fiancé fiancée
mari épouse époux conjoint conjointe partenaire chum blonde copain copine conjoint-de-fait

son daughter child children kid kids baby grandson granddaughter grandchild grandchildren
fils fille enfant enfants bébé petit-fils petite-fille petits-enfants

mother father mom mommy mum dad daddy parent parents grandparent grandparents grandmother grandfather
great-grandparent great-grandfather great-grandmother stepmother stepfather stepson stepdaughter
mère mere père pere maman papa parent parents grand-parent grands-parents grand-mère grand-père
arrière-grand-père arrière-grand-mère belle-mère beau-père belle-fille beau-fils

brother sister sibling cousin uncle aunt nephew niece mother-in-law father-in-law son-in-law
daughter-in-law brother-in-law sister-in-law
frère frere sœur soeur cousine oncle tante neveu nièce niece beau-frère belle-sœur belle-soeur

friend neighbour neighbor roommate family relative widow widower orphan
ami amie voisin voisine colocataire famille proche veuve veuf orphelin

agent agents agente agentes representative representatives rep officer officers official officials
caseworker employee employees employer staff clerk advisor adviser manager supervisor boss director
représentant représentante représentants conseiller conseillère fonctionnaire employé employée employés
employeur employeuse préposé préposée commis gestionnaire superviseur superviseure patron patronne directeur directrice

applicant applicants client clients customer user users member members citizen citizens resident residents
immigrant immigrants foreigner foreigners refugee visitor visitors senior seniors youth minor dependent
demandeur demandeuse demandeurs client cliente clients usager usagère utilisateur utilisatrice membre membres
citoyen citoyenne citoyens résident résidente résidents immigrant immigrante immigrants étranger étrangère
étrangers réfugié réfugiée visiteur visiteuse aîné aînée aînés jeune jeunes mineur mineure personne-à-charge

deceased executor trustee estate beneficiary guardian guarantor sponsor landlord tenant owner homeowner
défunt défunte liquidateur liquidatrice exécuteur exécutrice succession bénéficiaire tuteur tutrice garant
garante répondant répondante propriétaire locataire

doctor nurse dentist lawyer attorney attorneys counsellor counselor solicitor barrister accountant notary teacher student engineer technician driver worker workers
procureur procuratrice mandataire
caregiver consultant designer realtor operator assistant welder plumber cook farmer retiree musician
producer volunteer psychologist practitioner patient denturist writer midwife supplier
nurses drivers teachers students workers authors author taxpayer taxpayers contribuable contribuables
auteur auteure auteurs fournisseur fournisseuse infirmières étudiants enseignants
médecin docteur infirmier infirmière dentiste avocat avocate comptable notaire enseignant enseignante
professeur professeure étudiant étudiante ingénieur ingénieure technicien technicienne chauffeur chauffeuse
camionneur camionneuse travailleur travailleuse aide-soignant aide-soignante soignant soignante consultant
consultante designer courtier courtière opérateur opératrice assistant assistante soudeur plombier cuisinier
cuisinière agriculteur agricultrice retraité retraitée musicien musicienne producteur bénévole psychologue
patient patiente denturologiste écrivain écrivaine scénariste facteur prestataire sage-femme

couple contact applicant sergeant champion ombudsman receiver
chien chat dog cat

buddy hubby guy guys soldier soldiers chef chefs physician physicians aide aides
recruiter recipient survivor survivors grandma grandpa sir madam gentleman gentlemen
girl girls female male personnel bookkeeper seafarer painter painters professor professors
coordinator coordinators dealer dealers handler handlers lecturer lecturers coach coaches
crew migrant migrants holder holders national nationals retirees plaintiff appellee
appellant defendant proprietor urologist podologo abogada esposa
conducteur conductrice clinicien clinicienne optométriste optometriste
salarié salariée medecin travailleurs travailleur travailleur
décédée décédé decedee decede responsable représenter representer
giver taker doc docs mr mrs ms dr lt head pro se said
name names lastname firstname
tenants experts expert individuals administrators administrator assistants
partners husbands wifes wives homosexuels homosexuel coffreur charpentier
candidate candidates dealer dealers non-resident nonresident
great-grandparents great-grandfather grandparents
anfant enfant enfants employer employers emloyer
pastor pastors pasteur pasteure pasteurs pasteures minister ministers ministre ministres
priest priests prêtre pretres rabbi rabbis imam imams chaplain chaplains aumônier aumonier
admin admins administrative
receptionist receptionists réceptionniste receptionniste cashier cashiers caissier caissière
waiter waitress serveur serveuse bartender barman barmaid
janitor janitors concierge concierges cleaner cleaners housekeeper housekeepers
mechanic mechanics mécanicien mecanicien mécanicienne electrician electricians électricien electricien
carpenter carpenters millwright millwrights machinist machinists
firefighter firefighters pompier pompiers paramedic paramedics ambulancier ambulancière
interpreter interpreters interprète translator translators traducteur traductrice
journalist journalists journaliste researcher researchers chercheur chercheuse
scientist scientists scientifique analyst analysts analyste
programmer programmers programmeur programmeuse developer developers développeur developpeur
pharmacist pharmacists pharmacien pharmacienne veterinarian veterinarians vétérinaire veterinaire
chiropractor physiotherapist physiothérapeute dietitian dietician nutritionniste hygienist hygiéniste
paralegal parajuriste judge judges juge juges intern interns stagiaire stagiaires
apprentice apprentices apprenti apprentie secretary secretaries secrétaire secretaire
inspector inspectors inspecteur inspectrice auditor auditors vérificateur verificateur
contractor contractors entrepreneur entrepreneure freelancer freelancers pigiste
nanny nannies gardienne babysitter éducateur educateur éducatrice educatrice
librarian librarians bibliothécaire economist economists économiste
politician politicians politicien politicienne senator senators sénateur senateur
mayor mayors maire maires councillor councilor conseiller
public-servant fonctionnaire
courier couriers messager messagère taxi taxis trucker truckers dispatcher dispatchers
sailor sailors marin marins fisher fishers pêcheur pecheur butcher boucher boucherie
baker bakers boulanger boulangère landscaper gardener jardinier jardinière
hairstylist coiffeur coiffeuse aesthetician esthéticienne estheticienne
barber barbers
""".split())

# Role words that are also surnames or given names (Voisin, Parent, Cousin, Garant, Cook, Farmer,
# Driver, Ami, Champion, Major...): only dropped
# when an article or possessive comes first ("mon voisin", "the champion").
NEEDS_ARTICLE = set("""voisin voisine patron patronne champion major general lead blonde chum
cousin cousine parent garant ami cook farmer driver""".split())
ROLE_WORDS -= NEEDS_ARTICLE

DESCRIBING_WORDS = set("""
truck insulation nursing certified fashion live-in live university forklift civil mechanical electrical
dental home social food service part-time full-time foreign farm previous senior government permanent
temporary landed married dual-citizen divorced single oldest youngest eldest internationally trained
graduated newly new immigration dear any caf old year years five sixty seventy eighty ninety rural
international elderly disabled sick late adult adoptive biological step legal
camion de du des d la le l' cas permanent permanente temporaire temporaires étranger étrangère étrangers
étrangères agricole agricoles marié mariée divorcé divorcée monoparental monoparentale célibataire
âgé âgée âgés âgées handicapé handicapée malade adulte adoptif adoptive biologique légal légale
international internationale internationaux supérieur supérieure délégué déléguée rural rurale
social sociale sociaux sociales mis aîné sage
sergeant team general sponsoring accompanying designated authorized authorised succeeding
brown black white celibataire testamentaire en sciences agronomiques
protected professional commercial skilled qualified registered graduate bedside
heavy initial revenue status business healthcare health expired former older
intended married last grand biological adopted dependant dependent common law
common-law hearing impaired foreign support self employed ambulance mécanique
mecanique automobile remorque grue mobile professionnel professionnelle
électrique electrique industriel industrielle warehouse school passport
election community immigration pilot development human resources resource
relations compliance finance sales marketing legal investor rural almost over
dear or with disabilities disability non autre sole biochemistry tractor
agriculture industrial clinique clinical bedside border trust material
secondary compassionate marginalized narcissistic football tax expired
current exchange great auto care travelling traveling who is not them
agée agee individuals self-employed
ontario quebec québec alberta bc manitoba saskatchewan nova scotia brunswick newfoundland pei yukon nunavut
""".split())

NATIONALITIES = set("""
canadian canadians canadien canadienne canadiens canadiennes cdn
american américain américaine americans
british britannique britanniques english anglais anglaise scottish écossais écossaise
irish irlandais irlandaise welsh gallois galloise
french français française francais francaise francophone francophones
german allemand allemande italian italien italienne spanish espagnol espagnole
portuguese portugais portugaise polish polonais polonaise russian russe
romanian roumain roumaine bulgarian bulgare hungarian hongrois hongroise
greek grec grecque turkish turc turque
albanian albanais albanaise bosnian bosniaque serbian serbe croatian croate
slovenian slovène slovenian slovak slovaque czech tchèque tcheque
lithuanian lituanien lituanienne latvian letton lettone estonian estonien estonienne
finnish finlandais finlandaise swedish suédois suédoise norwegian norvégien norvégienne
danish danois danoise dutch néerlandais néerlandaise hollandais hollandaise
belgian belge austrian autrichien autrichienne swiss suisse
luxembourgish luxembourgeois luxembourgeoise icelandic islandais islandaise
maltese maltais maltaise cypriot chypriote moldovan moldave
belarusian biélorusse macedonian macédonien macédonienne montenegrin monténégrin
kosovar ukrainian ukrainien ukrainienne
armenian arménien arménienne georgian géorgien géorgienne
azerbaijani azerbaïdjanais azerbaïdjanaise kazakh kazakhe uzbek ouzbek
tajik tadjik turkmen turkmène kyrgyz kirghize
korean coréen coréenne japanese japonais japonaise chinese chinois chinoise
taiwanese taïwanais taïwanaise mongolian mongol mongole
thai thaïlandais thaïlandaise burmese birman birmane cambodian cambodgien cambodgienne
laotian laotien laotienne vietnamese vietnamien vietnamienne
filipino filipina philippin philippine indonesian indonésien indonésienne
malaysian malaisien malaisienne malais malaise singaporean singapourien singapourienne
indian indien indienne pakistani pakistanais pakistanaise
bangladeshi bangladais bangladaise nepali népalais népalaise nepalese
bhutanese bhoutanais sri-lankan srilankan lankan
maldivian maldivien afghan afghane
iranian iranien iranienne iraqi irakien irakienne syrian syrien syrienne
lebanese libanais libanaise jordanian jordanien jordanienne
palestinian palestinien palestinienne palestine israeli israélien israélienne
saudi saoudien saoudienne emirati émirati émirienne kuwaiti koweïtien koweïtienne
qatari qatarien qatarienne bahraini bahreïni omani omanais yéménite yemeni
turkish kurdish kurde persian persan persane arab arabe
egyptian égyptien égyptienne libyan libyen libyenne tunisian tunisien tunisienne
algerian algérien algérienne moroccan marocain marocaine
mauritanian mauritanien mauritanienne
nigerian nigérian nigériane nigerien nigérien nigérienne
ghanaian ghanéen ghanéenne ivoirien ivoirienne ivorian
béninois béninoise beninois beninoise togolese togolais togolaise
burkinabe burkinabè malian malien malienne senegalese sénégalais sénégalaise
guinean guinéen guinéenne bissau-guinean bissau-guinéen
sierra-leonean sierra-léonais liberian libérien libérienne
gambian gambien gambienne
cameroonian camerounais camerounaise chadian tchadien tchadienne
central-african centrafricain centrafricaine gabonese gabonais gabonaise
congolese congolais congolaise
equatorial-guinean équato-guinéen sao-tomean santoméen
cape-verdean cap-verdien cap-verdienne
ethiopian éthiopien éthiopienne eritrean érythréen érythréenne
somali somalien somalienne djiboutian djiboutien djiboutienne
kenyan kényan kényane ugandan ougandais ougandaise tanzanian tanzanien tanzanienne
rwandan rwandais rwandaise burundian burundais burundaise
sudanese soudanais soudanaise south-sudanese sud-soudanais sud-soudanaise
south-african sud-africain sud-africaine
angolan angolais angolaise mozambican mozambicain mozambicaine
zambian zambien zambienne zimbabwean zimbabwéen zimbabwéenne
malawian malawite namibian namibien namibienne botswanan botswanais botswanaise
mosotho basotho swazi swati malagasy malgache mauritian mauricien mauricienne
seychellois comorian comorien comorienne
mexican mexicain mexicaine american américain américaine
canadian canadien canadienne québécois québécoise quebecer quebecker
albertan albertans albertain albertaine albertains albertaines
ontarian ontarians ontarien ontarienne ontariens ontariennes
manitoban manitobans manitobain manitobaine manitobains manitobaines
saskatchewanian saskatchewanais saskatchewanaise
british-columbian britanno-colombien britanno-colombienne
new-brunswicker néo-brunswickois neo-brunswickois néo-brunswickoise
nova-scotian néo-écossais neo-ecossais néo-écossaise
newfoundlander newfoundlanders terre-neuvien terre-neuvienne terre-neuviens
labradorian labradorians
prince-edward-islander prince-édouardien prince-edouardien
yukoner yukoners yukonnais yukonnaise
nunavummiut nunavummiuq
ténois tenois franco-ténois
maritimer maritimers
torontonian torontonians torontois torontoise
montrealer montrealers montréalais montrealais montréalaise
ottawan ottawans ottavien ottavienne
calgarian calgaryens edmontonian edmontonians
vancouverite vancouverites vancouverois vancouveroise
winnipeger winnipegeois haligonian haligonians
saskatonian
guatemalan guatémaltèque honduran hondurien hondurienne
salvadoran salvadorien salvadorienne nicaraguan nicaraguayen nicaraguayenne
costa-rican costaricain costaricaine panamanian panaméen panaméenne
cuban cubain cubaine dominican dominicain dominicaine haitian haïtien haïtienne haitien haitienne
jamaican jamaïcain jamaïcaine trinidadian trinidadien trinidadienne
barbadian barbadien barbadienne bahamian bahaméen bahaméenne
guyanese guyanais guyanaise surinamese surinamais surinamaise
colombian colombien colombienne venezuelan vénézuélien vénézuélienne
ecuadorian équatorien équatorienne peruvian péruvien péruvienne
bolivian bolivien bolivienne chilean chilien chilienne
argentine argentin argentinian argentine brazilian brésilien brésilienne
uruguayan uruguayen uruguayenne paraguayan paraguayen paraguayenne
australian australien australienne new-zealander zealander néo-zélandais néo-zélandaise zélandais zélandaise
fijian fidjien fidjienne samoan samoane tongan
african africain africaine european européen européenne asian asiatique
latino latina hispanic caribéen caribean caribbean
tamil tamoul tamoule punjabi pendjabi
inuit métis metis indigenous aboriginal autochtone autochtones
us usa
""".split())

# Government of Canada program, benefit, account and form acronyms (EN and FR).
# Registered accounts sit with CELI: REER, REEE, REEI, FERR, CELIAPP, and the plans
# people open or withdraw from next to them (RAP, REEP, CRI, FRV).
GC_ACRONYMS = set("""
cra arc esdc edsc ircc sc msca mdsc gc cbsa asfc
ei ae roe re sin nas noa avc cpp rpc qpp rrq oas sv gis srg oasp
ccb acs ace cdb cwb acst actb gst hst tps tvh cerb pcu crb pcre cesb
cdcp rcsd rcsdc dtc ciph rdsp reei resp reee clb bec tfsa celi rrsp reer fhsa celiapp
rrif ferr lira cri lrsp reir lif frv rpp rpa dpsp rpdb prpp rpac rver vrsp
rap reep llp cesg scee qesi iqee gic cpg cdic sadc
celis tfsas reers rrsps reees resps reeis rdsps fhsas
copr pr rp pgwp pgwpp lmia eimt eta ave atip aiprp maid amm bn nr pm mp mpp
uci iuc noc cnp pnp pcp teer crs scg fsw cec fst trv vrt sowp bowp iec eic
prtd tvrp gcms gckey carm sinp oinp bcpnp ainp nbpnp nspnp peinp
netfile impotnet efile cews ssuc ceba cuec crcb crsb caip piac
ifhp pfsi phac aspc nihb ssna
t1 t3 t4 t4e t4a t5 t5007 rc4018
clegc clégc hbp td1 nr4 nr5 t4oas t4aoas caf un gov ns
""".split())
# Program words that go with an acronym ("GST credit", "crédit TPS", "EI payment").
PROGRAM_WORDS = set("""credit credits crédit crédits benefit benefits prestation prestations payment payments
paiement paiements allowance allocation pension account compte number numéro application demande
form formulaire claim réclamation""".split())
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

def _noise_token(w):
    return (w in ROLE_WORDS or w in DESCRIBING_WORDS or w in NATIONALITIES or w in DETERMINERS
            or w in GC_ACRONYMS or w in PROGRAM_WORDS or w in NEEDS_ARTICLE or is_pronoun(w)
            or w.isdigit() or bool(FORM_NUMBER.match(w)) or bool(ID_LIKE.fullmatch(w)))

def _surname_only(norms, keep_occupation_surnames=True):
    """A bare "Driver" / "Parent" can be a surname, so it stays redacted.

    When keep_occupation_surnames is false, those words are ordinary occupations
    and are dropped like any other role word.
    """
    if not keep_occupation_surnames:
        return False
    return bool(norms) and all(w in NEEDS_ARTICLE for w in norms)

def _possessive(words):
    return any("'" in w or "’" in w for w in words)

def _is_role(w, prev_is_article, keep_occupation_surnames=True):
    if w in ROLE_WORDS or w in GC_ACRONYMS:
        return True
    if w not in NEEDS_ARTICLE:
        return False
    return (not keep_occupation_surnames) or prev_is_article

def _filler(word, prev_is_article, keep_occupation_surnames=True):
    w = _norm(word)
    if word.endswith(".") and len(w) <= 2:       # an initial like "A." or "Ma." is part of a name
        return False
    return (w in DETERMINERS or _is_role(w, prev_is_article, keep_occupation_surnames) or w in PROGRAM_WORDS or w.isdigit()
            or bool(FORM_NUMBER.match(w))
            or (word.lower().startswith(("l'", "l’", "d'", "d’")) and _is_role(w, True, keep_occupation_surnames)))

def _role_phrase(words, keep_occupation_surnames=True):
    low = [_norm(w) for w in words]
    raw = [w.lower() for w in words]
    if any(w in OTHER_LANGUAGE_ROLES for w in words): return True
    if low[-1] in {"ans", "old"}: return True                                  # "âgée de 96 ans", "8 y old"
    if len(low) >= 2 and ((raw[0], low[1]) in SENTENCE_STARTS or (low[0], low[1]) in SENTENCE_STARTS
                          or raw[0] in ("j'ai", "j’ai")):
        return True
    ok = lambda w: (w in DESCRIBING_WORDS or w in DETERMINERS or w in ROLE_WORDS or w in GC_ACRONYMS
                    or w in NATIONALITIES or w in NEEDS_ARTICLE or w.isdigit() or is_pronoun(w))
    # English order: the last word is the job. The words in front do not have to be on a list
    # ("Uber Driver", "truck driver"). A leading job is still trimmed so "driver Jacob" keeps Jacob.
    if len(low) >= 2 and (low[-1] in ROLE_WORDS or low[-1] in NEEDS_ARTICLE):
        return True
    # French order: role word, then describing words ("chauffeur de camion", "résident permanent")
    j = 0
    while j < len(low) and low[j] in DETERMINERS: j += 1
    if j < len(low) and (low[j] in ROLE_WORDS or ((j > 0 or not keep_occupation_surnames) and low[j] in NEEDS_ARTICLE)) and j + 1 < len(low) \
            and all(ok(w) for w in low[j + 1:]): return True
    return False

def clean_span(span_text, keep_occupation_surnames=True):
    """Return (offset, length) of the part of the span to keep, or None to drop it."""
    s = span_text
    if is_pronoun(s) or not s.strip(): return None
    if s.strip() in {"Im"}:  # Korean surname; do not treat the bare span as a pronoun
        return 0, len(s.strip())
    if FORM_NUMBER.match(s.strip()) or ID_LIKE.fullmatch(s.strip()) or re.fullmatch(r"[\d\W]+", s.strip()):
        return None
    if re.fullmatch(r"[^\W\d_]", s.strip(), re.U):  # a lone letter ("Q"), not "J. Smith"
        return None
    words = list(WORD.finditer(s))
    if not words: return None
    norms = [_norm(w.group()) for w in words]
    raw = [w.group() for w in words]
    if all(_noise_token(w) or w in OTHER_LANGUAGE_ROLES for w in norms) and not (
        _surname_only(norms, keep_occupation_surnames) and not _possessive(raw)
    ):
        return None
    if _role_phrase([w.group() for w in words], keep_occupation_surnames): return None
    i, prev_article = 0, False
    while i < len(words) and _filler(words[i].group(), prev_article, keep_occupation_surnames):
        prev_article = _norm(words[i].group()) in DETERMINERS or words[i].group().lower().startswith(("l'", "l’"))
        i += 1
    if i == len(words):                           # nothing but role / family words and acronyms
        return None
    rest = [_norm(w.group()) for w in words[i:]]
    # Leading role words were removed. Drop the span when nothing name-like is left
    # ("technicien en mécanique automobile" must not keep "en mécanique automobile").
    if all(_noise_token(w) for w in rest) and not (
        _surname_only(rest, keep_occupation_surnames) and not _possessive([w.group() for w in words[i:]])
    ):
        return None
    return words[i].start(), len(s.rstrip()) - words[i].start()

def is_noise(span_text):
    return clean_span(span_text) is None

def _prepare_lists():
    """Fold accents, then add one-letter typos of every hardcoded list."""
    from .typos import add_typos, fold

    GC_ACRONYMS.update(fold(word) for word in list(GC_ACRONYMS))
    buckets = (
        ROLE_WORDS,
        DESCRIBING_WORDS,
        NATIONALITIES,
        PROGRAM_WORDS,
        NEEDS_ARTICLE,
        DETERMINERS,
        GC_ACRONYMS,
    )
    for bucket in buckets:
        bucket.update(fold(word) for word in list(bucket))
    exact = set()
    for bucket in buckets:
        exact.update(bucket)
    for bucket in buckets:
        add_typos(bucket, exact)
    # CELI, REER, TFSA: also allow a wrong or extra letter on these short forms.
    add_typos(GC_ACRONYMS, exact, min_len=4, sub_from=4, insert_from=4, delete_from=6)


_prepare_lists()


def drop_noise(entities, text_key="text", keep_occupation_surnames=True):
    out = []
    for e in entities:
        keep = clean_span(e[text_key], keep_occupation_surnames)
        if keep is None: continue
        off, n = keep
        if off or n != len(e[text_key]):
            e = dict(e, start=e["start"] + off, end=e["start"] + off + n, **{text_key: e[text_key][off:off + n]})
        out.append(e)
    return out
