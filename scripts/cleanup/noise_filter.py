"""Second clean-up filter for GLiNER person predictions (English and French, built for parity).

GLiNER finds *people*, not only *names*, so it flags "my son" / "mon fils", "the agent" /
"l'agent", nationalities and program acronyms. This filter:
  - drops a flag that is only role or family words ("my kid", "ma fille", "le défunt"),
  - TRIMS role words off the front of a flag that also contains a name
    ("my son Jacob" -> "Jacob", "mon fils Jean-François" -> "Jean-François"),
  - drops occupation and role phrases in both word orders:
      English, describing word first:  "truck driver", "permanent resident"
    French, role word first:         "chauffeur de camion", "résident permanent", "agent de l'ARC"
    while keeping surnames that are also job words redacted ("john nurse", "Marie Driver"),
  - drops nationalities ("Canadian" / "Canadienne", "Nigerian" / "Nigérian"),
  - never redacts Government of Canada program, account and form acronyms
    (EI/AE, CPP/RPC, SIN/NAS, TFSA/CELI, IMM 5707...), including when GLiNER joins them to a
    role word ("CRA agent", "mon NAS") or a name ("CRA agent Sarah" -> only "Sarah" is redacted).

Usage, right after the model (this also runs the pronoun filter):
    entities = drop_noise(entities)   # each entity needs 'text', 'start', 'end'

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

doctor nurse dentist lawyer accountant notary teacher student engineer technician driver worker workers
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
american américain américaine
nigerian nigérian nigériane
egyptian égyptien égyptienne
haitian haïtien haïtienne haitien haitienne
lebanese libanais libanaise
moroccan marocain marocaine
algerian algérien algérienne
tunisian tunisien tunisienne
syrian syrien syrienne
iranian iranien iranienne
afghan afghane
indian indien indienne
pakistani pakistanais pakistanaise
chinese chinois chinoise
filipino filipina philippin philippine
vietnamese vietnamien vietnamienne
mexican mexicain mexicaine
colombian colombien colombienne
chilean chilien chilienne
jamaican jamaïcain jamaïcaine
ukrainian ukrainien ukrainienne
somali somalien somalienne
ethiopian éthiopien éthiopienne
congolese congolais congolaise
cameroonian camerounais camerounaise
senegalese sénégalais sénégalaise
mauritanian mauritanien mauritanienne
guinean guinéen guinéenne
yemeni yéménite
sudanese soudanais soudanaise
south-african sud-africain sud-africaine
québécois québécoise quebecer quebecker
swiss suisse kenyan kényan kényane bangladeshi ghanaian ghanéen ghanéenne
ivoirien ivoirienne béninois béninoise beninois beninoise sri lankan
us usa american palestinian palestinien palestinienne palestine
nigerian nigérian syrien syrienne
francophone francophones
""".split())

# Government of Canada program, benefit, account and form acronyms (EN and FR).
GC_ACRONYMS = set("""
cra arc esdc edsc ircc sc msca mdsc gc cbsa asfc
ei ae roe re sin nas noa avc cpp rpc qpp rrq oas sv gis srg oasp
ccb acs ace cdb cwb acst gst hst tps tvh cerb pcu crb pcre cesb
cdcp rcsd rcsdc dtc ciph rdsp reei resp reee clb bec tfsa celi rrsp reer fhsa celiapp
copr pr rp pgwp pgwpp lmia eimt eta ave atip aiprp maid amm bn nr pm mp mpp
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
    """Lowercase, strip punctuation, French elision and a trailing possessive."""
    w = word.lower().strip(".,;:!?\"'’()")
    w = ELISION.sub("", w)
    return re.sub(r"['’]s$", "", w)

def _noise_token(w):
    return (w in ROLE_WORDS or w in DESCRIBING_WORDS or w in NATIONALITIES or w in DETERMINERS
            or w in GC_ACRONYMS or w in PROGRAM_WORDS or w in NEEDS_ARTICLE or is_pronoun(w)
            or w.isdigit() or bool(FORM_NUMBER.match(w)) or bool(ID_LIKE.fullmatch(w)))

def _surname_only(norms):
    """A bare "Driver" / "Parent" can be a surname, so it stays redacted."""
    return bool(norms) and all(w in NEEDS_ARTICLE for w in norms)

def _possessive(words):
    return any("'" in w or "’" in w for w in words)

def _is_role(w, prev_is_article):
    return w in ROLE_WORDS or w in GC_ACRONYMS or (w in NEEDS_ARTICLE and prev_is_article)

def _filler(word, prev_is_article):
    w = _norm(word)
    if word.endswith(".") and len(w) <= 2:       # an initial like "A." or "Ma." is part of a name
        return False
    return (w in DETERMINERS or _is_role(w, prev_is_article) or w in PROGRAM_WORDS or w.isdigit()
            or bool(FORM_NUMBER.match(w))
            or (word.lower().startswith(("l'", "l’", "d'", "d’")) and _is_role(w, True)))

def _role_phrase(words):
    low = [_norm(w) for w in words]
    raw = [w.lower() for w in words]
    if any(w in OTHER_LANGUAGE_ROLES for w in words): return True
    if low[-1] in {"ans", "old"}: return True                                  # "âgée de 96 ans", "8 y old"
    if len(low) >= 2 and ((raw[0], low[1]) in SENTENCE_STARTS or (low[0], low[1]) in SENTENCE_STARTS
                          or raw[0] in ("j'ai", "j’ai")):
        return True
    ok = lambda w: (w in DESCRIBING_WORDS or w in DETERMINERS or w in ROLE_WORDS or w in GC_ACRONYMS
                    or w in NATIONALITIES or w in NEEDS_ARTICLE or w.isdigit() or is_pronoun(w))
    # English order: describing words, then the role word ("truck driver", "permanent resident")
    head_ok = low[-1] in ROLE_WORDS or (
        low[-1] in NEEDS_ARTICLE and any(w in DESCRIBING_WORDS or w in NATIONALITIES for w in low[:-1]))
    if head_ok and len(low) > 1 and all(ok(w) for w in low[:-1]): return True
    # French order: role word, then describing words ("chauffeur de camion", "résident permanent")
    j = 0
    while j < len(low) and low[j] in DETERMINERS: j += 1
    if j < len(low) and (low[j] in ROLE_WORDS or (j > 0 and low[j] in NEEDS_ARTICLE)) and j + 1 < len(low) \
            and all(ok(w) for w in low[j + 1:]): return True
    return False

def clean_span(span_text):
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
        _surname_only(norms) and not _possessive(raw)
    ):
        return None
    if _role_phrase([w.group() for w in words]): return None
    i, prev_article = 0, False
    while i < len(words) and _filler(words[i].group(), prev_article):
        prev_article = _norm(words[i].group()) in DETERMINERS or words[i].group().lower().startswith(("l'", "l’"))
        i += 1
    if i == len(words):                           # nothing but role / family words and acronyms
        return None
    rest = [_norm(w.group()) for w in words[i:]]
    # Leading role words were removed. Drop the span when nothing name-like is left
    # ("technicien en mécanique automobile" must not keep "en mécanique automobile").
    if all(_noise_token(w) for w in rest) and not (
        _surname_only(rest) and not _possessive([w.group() for w in words[i:]])
    ):
        return None
    return words[i].start(), len(s.rstrip()) - words[i].start()

def is_noise(span_text):
    return clean_span(span_text) is None

def drop_noise(entities, text_key="text"):
    out = []
    for e in entities:
        keep = clean_span(e[text_key])
        if keep is None: continue
        off, n = keep
        if off or n != len(e[text_key]):
            e = dict(e, start=e["start"] + off, end=e["start"] + off + n, **{text_key: e[text_key][off:off + n]})
        out.append(e)
    return out
