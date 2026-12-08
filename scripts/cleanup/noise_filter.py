"""Second clean-up filter for GLiNER person predictions (English and French, built for parity).

GLiNER finds *people*, not only *names*, so it flags "my son" / "mon fils", "the agent" /
"l'agent", nationalities and program acronyms. This filter:
  - drops a flag that is only role or family words ("my kid", "ma fille", "le défunt"),
  - removes a cleanup word wherever it sits, and keeps every other word redacted
    ("my son Jacob" -> "Jacob", "John teacher Smith" -> "John" and "Smith"),
  - drops a span only when every word is a cleanup word:
      "truck driver", "permanent resident", "chauffeur de camion", "agent de l'ARC"
    A cleanup word inside a longer span stays visible, and the other words stay redacted
    ("Uber Driver" is dropped, "Amazon Sarah" keeps "Sarah", "Jean chauffeur" keeps "Jean").
    A job word is left visible even when it is also a surname ("Cook", "Farmer", "Crane").
  - drops nationalities ("Canadian" / "Canadienne", "Nigerian" / "Nigérian"),
  - drops place names ("Ottawa", "Kenya", "Toronto", "Canada"), including a
    multi-word place ("Nova Scotia", "Prince Edward Island"),
  - never redacts Government of Canada program, account and form acronyms
    (EI/AE, CPP/RPC, SIN/NAS, TFSA/CELI, IMM 5707...), including when GLiNER joins them to a
    role word ("CRA agent", "mon NAS") or a name ("CRA agent Sarah" -> only "Sarah" is redacted).
  - never redacts federal and provincial service names ("Service Canada", "BCServices",
    "BC Services Card", "Alberta.ca Account", "Interac"), including a name glued on
    ("BCServices Sarah" -> only "Sarah" is redacted).
  - never redacts company and product names ("Amazon", "Airbnb", "Uber", "Tim Hortons"),
    including a name glued on ("Amazon Sarah" -> only "Sarah" is redacted).
    A bare word that is also a common surname ("Bell", "Rogers", "Ford") stays redacted.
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

To cover a new word, add it in lowercase, in BOTH languages where it applies:
  ROLE_WORDS        role and family words (son / fils). Job words that are also surnames
                    (cook / farmer / crane) belong here and are always dropped.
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
  PROGRAM_WORDS     words that go with a program or money (credit / crédit, income / revenu, salary / salaire)
"""
import re
try:
    from .pronoun_filter import is_pronoun
except ImportError:  # running as a loose script next to pronoun_filter.py
    from pronoun_filter import is_pronoun

DETERMINERS = set("""
my our his her their your the a an any another this that these those new late ex of for without
mon ma mes ton ta tes son sa ses notre nos votre vos leur leurs le la les l un une ce cet cette ces
nouveau nouvelle nouvel feu de du des d sans pour autre autres
tout toute tous toutes
old year years yr ans année années vieux vieil vieille vieilles
""".split())

ROLE_WORDS = set("""
person persons people someone human being man men woman women lady ladies stranger strangers
human humans being beings individual
personne personnes quelqu'un humain homme femme dame monsieur madame inconnu inconnue individu

husband wife spouse spouses partner boyfriend boyfriends girlfriend girlfriends
ex-husband ex-husbands ex-wife ex-wives fiance fiances fiancé fiancés fiancée fiancées
mari épouse époux conjoint conjoints conjointe conjointes partenaire partenaires
chum chums blonde blondes copain copains copine copines conjoint-de-fait

son sons daughter daughters child children kid kids baby babies grandson grandsons
granddaughter granddaughters grandchild grandchildren
fils fille enfant enfants bébé bébés bebe bebes petit-fils petits-fils petite-fille petites-filles petits-enfants

mother mothers father fathers mom moms mommy mommies mum mums dad dads daddy daddies
parent parents grandparent grandparents grandmother grandmothers grandfather grandfathers
grandma grandmas grandpa grandpas
great-grandparent great-grandfather great-grandfathers great-grandmother great-grandmothers
stepmother stepmothers stepfather stepfathers stepson stepsons stepdaughter stepdaughters
stepbrother stepbrothers stepsister stepsisters
mère mere mères meres père pere pères peres maman mamans papa papas parent parents
grand-parent grands-parents grand-mère grands-mères grand-père grands-pères
arrière-grand-père arrière-grands-pères arrière-grand-mère arrière-grands-mères
belle-mère belles-mères beau-père beaux-pères belle-fille belles-filles beau-fils beaux-fils

brother brothers sister sisters sibling siblings cousin cousins uncle uncles aunt aunts
nephew nephews niece nieces mother-in-law mothers-in-law father-in-law fathers-in-law
son-in-law sons-in-law daughter-in-law daughters-in-law brother-in-law brothers-in-law
sister-in-law sisters-in-law in-laws
frère frere frères freres sœur soeur sœurs soeurs cousin cousine cousins cousines
oncle oncles tante tantes neveu neveux nièce niece nièces nieces
beau-frère beaux-frères belle-sœur belles-sœurs belle-soeur belles-soeurs

friend friends neighbour neighbours neighbor neighbors roommate roommates
family families relative relatives widow widows widower widowers orphan orphans
ami amie amis amies voisin voisine voisins voisines colocataire colocataires
famille familles proche proches veuve veuves veuf veufs orphelin

agent agents agente agentes representative representatives rep officer officers official officials
caseworker employee employees employer staff clerk advisor adviser manager supervisor boss director
représentant représentante représentants conseiller conseillère fonctionnaire employé employée employés
employeur employeuse préposé préposée commis gestionnaire superviseur superviseure patron patronne patrons patronnes directeur directrice

applicant applicants client clients customer user users member members citizen citizens resident residents
immigrant immigrants foreigner foreigners refugee visitor visitors senior seniors youth minor dependent
demandeur demandeuse demandeurs client cliente clients usager usagère utilisateur utilisatrice membre membres
citoyen citoyenne citoyens résident résidente résidents immigrant immigrante immigrants étranger étrangère
étrangers réfugié réfugiée visiteur visiteuse aîné aînée aînés jeune jeunes mineur mineure personne-à-charge

deceased executor trustee estate beneficiary guardian guarantor sponsor landlord tenant owner homeowner
défunt défunte liquidateur liquidatrice exécuteur exécutrice succession bénéficiaire tuteur tutrice garant
garants garante répondant répondante propriétaire locataire

doctor nurse dentist lawyer attorney attorneys counsellor counselor solicitor barrister accountant notary teacher student engineer technician driver worker workers
procureur procuratrice mandataire
caregiver consultant designer realtor operator assistant welder plumber cook cooks farmer farmers retiree musician
producer volunteer psychologist practitioner patient denturist writer midwife supplier
nurses drivers teachers students workers authors author taxpayer taxpayers contribuable contribuables
auteur auteure auteurs fournisseur fournisseuse infirmières étudiants enseignants
médecin docteur infirmier infirmière dentiste avocat avocate comptable notaire enseignant enseignante
professeur professeure étudiant étudiante ingénieur ingénieure technicien technicienne chauffeur chauffeuse
camionneur camionneuse travailleur travailleuse aide-soignant aide-soignante soignant soignante consultant
consultante designer courtier courtière opérateur opératrice assistant assistante soudeur plombier cuisinier
cuisinière agriculteur agricultrice retraité retraitée musicien musicienne producteur bénévole psychologue
patient patiente denturologiste écrivain écrivaine scénariste facteur prestataire sage-femme

couple contact applicant sergeant sergent champion championne champions championnes ombudsman protecteur receiver receveur séquestre
crane case
chien chat dog cat

buddy hubby guy guys gars soldier soldiers soldat soldate soldats chef chefs cheffe physician physicians aide aides
major majors general generals lead leads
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
barber barbers barbier
recruteur recruteuse survivant survivante mamie papi
peintre peintres coordonnateur coordonnatrice conférencier conférencière
entraîneur entraîneuse migrant migrante titulaire titulaires
ressortissant ressortissante ressortissants retraités retraitées
plaignant plaignante intimé intimée appelant appelante défendeur défenderesse
urologue podologue praticien praticienne expert experte
administrateur administratrice candidat candidate candidats
non-résident non-résidente rabbin rabbins
nettoyeur nettoyeuse gouvernante menuisier menuisière machiniste monteur-ajusteur
chiropraticien chiropraticienne diététiste dietetiste
répartiteur répartitrice paysagiste commis-comptable
aidant aidante pilote investisseur investisseuse manutentionnaire
équipage lieutenant productrice soudeuse plombière coursier coursière cariste
gens humaine filles orpheline orphelins orphelines gamin gamine gamins gamines
ex-mari ex-maris ex-épouse ex-épouses ex-femme ex-femmes petit-enfant fratrie fratries
gendre gendres bru brus arrière-grand-parent arrière-grands-parents
officier officière intervenant intervenante gérant gérante concepteur conceptrice
parrain parrains marraine marraines godfather godfathers godmother godmothers
fiduciaire locateur locatrice député députée députés
clinician clinicians optometrist optometrists podiatrist podiatrists pilot pilots
prosecutor prosecutors provider providers screenwriter mailman postman letter-carrier
broker brokers joiner joiners hairdresser hairdressers educator educators
fisherman fishermen pêcheuse bouchère esthéticien électricienne développeuse vérificatrice
sénatrice mairesse aumônière nounou protectrice receveuse docteure volontaire
chienne chatte mec mecs pote revendeur revendeuse concessionnaire
homosexual homosexuals homosexuelle homosexuelles formworker forklift-operator
donneur donneuse preneur preneuse ledit ladite lesdits lesdites represent representing
miss mme mlle mademoiselle messieurs nom noms prénom prénoms nom-de-famille
locataires individus maris épouses administratif ménage midwives sages-femmes

reps caseworkers clerks advisors advisers managers supervisors bosses directors
doctors dentists lawyers counsellors counselors solicitors barristers accountants notaries
engineers technicians caregivers consultants designers realtors operators welders plumbers
musicians producers volunteers psychologists practitioners denturists writers suppliers
sergeants ombudsmen ombudsmans receivers recruiters bookkeepers seafarers proprietors urologists
waiters waitresses bartenders barmen barmans barmaids chiropractors physiotherapists
dietitians dieticians hygienists paralegals babysitters councillors councilors public-servants
butchers landscapers gardeners hairstylists aestheticians screenwriters mailmen postmen
letter-carriers formworkers forklift-operators crews heads pros drs cheffes podologos abogadas
représentantes conseillers conseillères fonctionnaires employées employeurs employeuses
préposés préposées gestionnaires superviseurs superviseures directeurs directrices
procureurs procuratrices mandataires auteures fournisseurs fournisseuses
médecins docteurs docteures infirmiers dentistes avocats avocates comptables notaires
enseignantes professeurs professeures étudiantes ingénieurs ingénieures techniciens techniciennes
chauffeurs chauffeuses camionneurs camionneuses travailleuses
aides-soignants aides-soignantes aide-soignants aide-soignantes soignants soignantes
consultantes courtiers courtières opérateurs opératrices assistantes
soudeurs soudeuses plombiers plombières cuisiniers cuisinières agriculteurs agricultrices
musiciens musiciennes producteurs productrices bénévoles psychologues
denturologistes écrivains écrivaines scénaristes facteurs prestataires
sergents protecteurs protectrices receveurs receveuses séquestres soldates
conducteurs conductrices cliniciens cliniciennes optométristes salariés salariées responsables
coffreurs charpentiers aumôniers aumônières réceptionnistes caissiers caissières serveurs serveuses
mécaniciens mécaniciennes électriciens électriciennes ambulanciers ambulancières
interprètes traducteurs traductrices journalistes chercheurs chercheuses scientifiques analystes
programmeurs programmeuses développeurs développeuses pharmaciens pharmaciennes vétérinaires
physiothérapeutes nutritionnistes hygiénistes parajuristes apprentis apprenties secrétaires
inspecteurs inspectrices vérificateurs vérificatrices entrepreneurs entrepreneures pigistes
gardiennes éducateurs éducatrices bibliothécaires économistes politiciens politiciennes
sénateurs sénatrices messagers messagères pêcheurs pêcheuses bouchers bouchères
boulangers boulangères jardiniers jardinières coiffeurs coiffeuses esthéticiens esthéticiennes barbiers
recruteurs recruteuses coordonnateurs coordonnatrices conférenciers conférencières
entraîneurs entraîneuses urologues podologues praticiens praticiennes expertes
administrateurs administratrices nettoyeurs nettoyeuses gouvernantes menuisiers menuisières
machinistes monteurs-ajusteurs chiropraticiens chiropraticiennes diététistes
répartiteurs répartitrices paysagistes commis-comptables aidants aidantes pilotes
investisseurs investisseuses manutentionnaires caristes lieutenants productrices
coursiers coursières officiers officières intervenants intervenantes gérants gérantes
concepteurs conceptrices fiduciaires mairesses nounous volontaires revendeurs revendeuses
concessionnaires équipages députées

hommes femmes dames humains humaines inconnus inconnues conjoints-de-fait
mesdames madames mademoiselles mesdemoiselles misses mmes mlles
mamies papis potes buddies hubbies sirs madams females males
customers refugees youths minors dependents dependants
demandeuses clientes usagers usagères utilisateurs utilisatrices
citoyennes résidentes immigrantes étrangères réfugiés réfugiées
visiteurs visiteuses aînées mineurs mineures personnes-à-charge
patients patientes couples contacts recipients
executors trustees beneficiaries guardians guarantors sponsors landlords owners homeowners
exécuteurs exécutrices liquidateurs liquidatrices bénéficiaires
tuteurs tutrices garantes répondants répondantes propriétaires locateurs locatrices
défunts défuntes décédés décédées
plaintiffs appellees appellants defendants esposas
givers takers donneurs donneuses preneurs preneuses
survivants survivantes migrantes ressortissantes
plaignants plaignantes intimés intimées appelants appelantes défendeurs défenderesses
non-residents nonresidents non-résidents non-résidentes
noms-de-famille

ouvrier ouvrière ouvriers ouvrières
successor successors successeur successeure successeurs successeures
pensioner pensioners pensionné pensionnée pensionnés pensionnées
veteran veterans vétéran vétérane vétérans vétéranes veteran
obstetrician obstetricians gynaecologist gynaecologists gynecologist gynecologists
obstétricien obstétricienne obstétriciens gynécologue gynécologues gynecologue
custodian custodians gardien gardiens gardienne gardiennes
generalist generalists généraliste généralistes generaliste generalistes
helper helpers fighter fighters
caterer caterers traiteur traiteuse traiteurs
carer carers aide-familiale
pipefitter pipe-fitter pipefitters tuyauteur tuyauteuse tuyauteurs
coxswain coxswains timonier timonière
psychotherapist psychotherapists psychothérapeute psychothérapeutes psychotherapeute
beekeeper beekeepers apiculteur apicultrice apiculteurs apicultrices
evangelist evangelists évangéliste évangélistes evangeliste
instructor instructors instructeur instructrice instructeurs instructrices
endodontist endodontists endodontiste endodontistes
photographer photographers photographe photographes
promoter promoters promoteur promotrice promoteurs
couturier couturière couturiers couturières tailor tailors
policier policière policiers policières policeman policemen policewoman policewomen
jurist jurists juriste juristes
massotherapist massotherapists massothérapeute massothérapeutes masseur masseuse
shopkeeper shopkeepers commerçant commerçante commerçants boutiquier boutiquière
storekeeper storekeepers magasinier magasinière magasiniers
footballer footballers footballeur footballeuse footballeurs
sonologist sonologists échographiste echographiste échographistes
cadets
claimant claimants réclamant réclamante réclamants
registrant registrants
seeker seekers chercheuse
founder founders fondateur fondatrice fondateurs fondatrices
reservist reservists réserviste réservistes reserviste
missionary missionaries missionnaire missionnaires
preparer preparers préparateur préparatrice préparateurs
communicator communicators communicateur communicatrice communicateurs
undergraduate undergraduates
bachelor bachelors bachelier bachelière bacheliers baccalaureat baccalauréat
co-executor co-executors coexécuteur coexécutrice
apostle apostles apôtre apôtres apotre
hijabi hijabis
somebody
heir heirs héritier héritière héritiers héritières heritier heritiere
newborn newborns nouveau-né nouveau-née nouveaux-nés nourrisson nourrissons
infant infants
guard guards
specialist specialists spécialiste spécialistes specialiste
maid maids bonne bonnes domestique domestiques
tutor tutors précepteur préceptrice precepteur
buyer buyers acheteur acheteuse acheteurs
player players joueur joueuse joueurs joueuses
particulier particulière particuliers particulières
laitier laitière laitiers
""".split())

# Job words that are also surnames (Cook, Farmer, Crane, Major, patron) are ordinary
# role words above, so they are left visible even when they stand alone.
# "driver" and "parent" are ordinary cleanup words, even when they stand alone.

DESCRIBING_WORDS = set("""
truck insulation nursing certified fashion live-in live university forklift civil mechanical electrical
dental home social food service part-time full-time foreign farm previous senior government permanent
temporary landed married dual-citizen divorced single oldest youngest eldest internationally trained
graduated newly new immigration dear any caf old year years five sixty seventy eighty ninety rural
international elderly disabled sick late adult adults young adoptive biological step legal
camion de du des d la le l' cas permanent permanente temporaire temporaires étranger étrangère étrangers
étrangères agricole agricoles marié mariée divorcé divorcée monoparental monoparentale célibataire
âgé âgée âgés âgées handicapé handicapée malade adulte adultes adoptif adoptive biologique légal légale
international internationale internationaux supérieur supérieure délégué déléguée rural rurale
social sociale sociaux sociales mis aîné sage
sergeant team general sponsoring accompanying designated authorized authorised succeeding
brown black white celibataire testamentaire en sciences agronomiques
protected professional commercial skilled qualified registered graduate bedside
heavy initial revenue status business healthcare health expired former older
intended married last grand biological adopted dependant dependent common law
common-law hearing impaired foreign support self employed ambulance mécanique
mecanique automobile remorque grue mobile professionnel professionnelle
électrique electrique industriel industrielle warehouse entrepôt school école scolaire passport passeport
election community immigration pilot development human resources resource
agency agencies agence agences covid covid-19 covid19 coronavirus
house houses maison maisons
relations compliance finance sales marketing legal investor rural almost over
dear or with disabilities disability non autre sole biochemistry tractor
agriculture industrial clinique clinical bedside border trust material
secondary compassionate marginalized narcissistic football tax expired
current exchange great auto care travelling traveling who is not them
agée agee individuals self-employed
certifié certifiée universitaire dentaire alimentaire gouvernement gouvernemental
formé formée diplômé diplômée cadet cadette binational binationale
équipe général générale accompagnant accompagnante désigné désignée autorisé autorisée
protégé protégée qualifié qualifiée inscrit inscrite enregistré enregistrée
lourd lourde revenu statut santé expiré expirée ancien ancienne adopté adoptée
dépendant dépendante autonome élection communautaire développement
ressource ressources conformité financier financière ventes handicap invalidité
seul seule biochimie tracteur frontière fiducie secondaire compassionnel
marginalisé marginalisée narcissique impôt fiscal actuel actuelle soins
isolant isolation civil civile blanc noir brun mode
visa visas evisa supervisa super transit temporal passport passports passeport passeports
permit permits permis certificate certificates certificat certificats
license licence licenses licences card cards carte cartes
document documents citizenship citoyenneté citoyennete
birth naissance marriage mariage death décès deces
identity identité identite identification id
work travail study étude etude visit visite tourist touriste touristique
travel voyage medical médical medicale police insurance assurance turista
office bureau renewal renouvellement personal personnelle
phone téléphone telephone cell cellulaire email emails e-mail courriel courriels
mail mails mailing mailed letter letters lettre lettres courrier courriers
postal postale postales inbox inboxes voicemail voicemails messagerie
correspondence correspondance correspondant correspondante correspondent correspondents
envelope enveloppe envelopes enveloppes parcel parcels colis postage
alert alerts alerte alertes
biometric biometrics biométrique biométriques
plan plans confirming confirmation confirmations
address addresses adresse adresses receipt reçu payroll paie
université temps partiel partielle plein pleine temps-partiel temps-plein mi-temps
précédent précédente benjamin benjamine nouvellement cher chère chers chères
single-parent delegate delegates wise parrainage suivant suivante
blanche noire brune testamentary in science sciences agronomic commerciale initiale
affaires entreprise prévu prévue dernier dernière grande grands grandes fait loi
audition malentendant malentendante déficient déficiente soutien trailer
communauté commercialisation échange arrière itinérant itinérante chevet matériel matérielle
other autres presque plus ou avec qui est pas
cinq soixante soixante-dix quatre-vingts quatre-vingt quatre-vingt-dix
loan loans prêt prêts gain gains
marital matrimonial matrimoniaux matrimoniale
engaged engagé engagée engages
born né née nee newborn nouveau-ne
religious religieux religieuse religion religions
progress progrès progres tracker trackers suivi suivis
visiting visitant
private privé privée privés privées
early childhood enfance
starting date dates
charity charities charité charitable
pathway pathways parcours voie voies
position positions poste postes
hotel hotels hôtel hôtels
pizza steak bacon meat meats viande viandes milk lait juice jus fruit fruits
profit profits bénéfice bénéfices
nonprofit non-profit
feral sauvage sauvages pig pigs porc porcs cochon cochons
slip slips feuillet feuillets
dementia démence demence
agreement agreements entente ententes accord accords
sponsorship parrainages
affairs
cancer
company companies compagnie compagnies société societe sociétés societes
software logiciel logiciels
puppy puppies chiot chiots
note notes
ahead devant
republic république republique
gross gros groceries épicerie epicerie
mercury mercure
idiot idiots idiote idiotes
those these
nato otan ielts etas
nslc
pipi kacka caca pee
engagés engagées
custody
medal medals médaille médailles medaille
vape vapes vaping vapotage vapoter
retirement retraite
terminated congédié congédiée congedie fired
renew renewal renouveler
fingerprint fingerprints empreinte empreintes
delivery deliveries livraison livraisons
username usernames identifiant identifiants
password passwords
login logins connexion connexions
profile profiles profil profils
hunting chasse
calculator calculators calculateur calculatrice
church churches église églises eglise
grippe influenza flu vaccine vaccines vaccin vaccins
room rooms
autism autisme autistic autiste
association associations
unemployment chômage chomage underemployed sous-employé sous-employe
unemployed sans-emploi chômeur chômeuse chomeur chomeuse
receiving recevant
nicotine
stamp stamps timbre timbres cachet cachets
maintenance entretien
profession professions
lockout verrouillage
guide guides
section sections
language langue langues
treaty treaties traité traités traite
media médias medias média
transfer transfers virement virements e-transfer
blizzard blizzards tempête tempete tempêtes
federal fédéral fédérale federale fédéraux
provincial provinciale
master masters maîtrise maitrise
supplement supplements supplément suppléments supplement
invitation invitations
assessment assessments évaluation évaluations evaluation
area areas zone zones
skill skills compétence compétences competence
machine machines
cleaning nettoyage
elementary élémentaire elementaire
driving conduite
hacker hackers pirate pirates
quran coran
junior
engineering génie genie
eastern eastern oriental orientale
annuity annuities rente rentes
security sécurité securite
schedule schedules annexe annexes horaire horaires
line lines ligne lignes
return returns déclaration declarations
audit audits
northern nord nordique
college colleges collège collèges college
job jobs emploi emplois
program programs programme programmes
embassy embassies ambassade ambassades
pool pools bassin bassins
group groups groupe groupes
average moyen moyenne
poor pauvre pauvres
laboratory laboratoire laboratoires
army armée armee
department departments ministère ministere ministères ministeres
maiden
trade trades métier metier métiers metiers
education éducation education
nursery nurseries garderie garderies
allergy allergies allergie
primary primaire primaires
public publique
grade grades
sex sexe
offender offenders délinquant délinquante delinquant
record records dossier dossiers
teaching enseignement
pack packs paquet paquets
real réel réelle reel reelle
migration
asylum asile
refusal refus
remittance remittances remise remises
voucher vouchers
photo photos
degree degrees diplôme diplome diplômes
pastry pâtisserie patisserie
stroke avc
restoration rétablissement retablissement
processing traitement
center centre centers centres
sharing partage
league ligue ligues
small
independent indépendant indépendante independant
taxes impôts impots
forms formulaires
widowed veuvage
separated séparé séparée separe separee
pregnant enceinte grossesse
deaf sourd sourde sourds sourdes
military militaire militaires
scholarship scholarships bourse bourses
physics physique
somebody
first premier première premiere premiers
nation nations
machinery machinerie
township townships canton cantons
heat pump pompe thermopompe thermopompes heat-pump
mini split
fighter
construction
poultry volaille
familiar familier familière familier
represented représenté représentée represente
regular régulier régulière regulier
genetic génétique genetique
actual
high élevé élevée eleve
blue bleu bleue
red rouge
light légère legere lite
beer beers bière biere bières lager ale ales
seal sceau sceaux
delay delays délai délais delai delais
douane douanes customs
frais fee fees
condo condos condominium condominiums
budget budgets
appointment appointments rendez-vous
diabetes diabète diabete
vitamin vitamins vitamine vitamines
recruitment recrutement
displaced déplacé déplacée deplace
waiver waivers dispense exemption exemptions
witness témoin temoin témoins temoins
graduates graduate
drug drugs drogue drogues
addict addicts toxicomane toxicomanes
glasses lunettes
population populations
hurricane hurricanes ouragan ouragans
victim victims victime victimes
builder builders constructeur constructrice constructeurs
electoral électoral électorale electoral
teen teens ado ados adolescent adolescente adolescents
stakeholder stakeholders
limit limits limite limites plafond plafonds
defense défense defense
dairy
civilian civilians civil
adaptation adapt
tornado tornados tornade tornades
schizophrenic schizophrène schizophrene
power-of-attorney procuration
maternity maternité maternite
leave leaves congé congé conges
full time
express entry entrée entree
aids
bank banks banque banques
union unions syndicat syndicats
commun mortel mortelle mortels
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
inuit métis metis métisse inuk indigenous aboriginal autochtone autochtones indigène indigènes
us usa
monténégrine kosovare ouzbèke tadjike bhoutanaise sri-lankais sri-lankaise maldivienne
bahreïnie omanaise émirien émiratie beninese bissau-guinéenne sierra-léonaise
équato-guinéenne santoméenne seychelloise lésothan lésothane guyanien guyanienne
labradorien labradorienne prince-édouardienne calgarien calgarienne
edmontonien edmontonienne winnipegoise haligonien haligonienne
saskatonien saskatonienne tongien tongienne hispanique hispaniques
caribéenne antillais antillaise pendjabie nunavutois nunavutoise
territorian territorians ténoise franco-ténoise
""".split())

# Countries and cities (EN and FR). A place word is always left visible, including
# inside a longer span ("Kenya Hassan" keeps "Hassan"). Words that are also
# given names (Victoria, Jordan, London, Hamilton) are here because the place
# is the one GLiNER marks. "Edward", "George", "John" and "Saint" are not:
# they stay redacted unless the whole multi-word place matches PLACE_PHRASES.
PLACES = set("""
canada kenya keny ottawa toronto montreal montréal vancouver calgary edmonton
winnipeg quebec québec hamilton kitchener waterloo london halifax victoria
windsor oshawa saskatoon regina kelowna barrie sherbrooke guelph abbotsford
kingston gatineau laval longueuil burnaby richmond oakville burlington
brampton mississauga markham vaughan scarborough etobicoke fredericton
moncton charlottetown iqaluit whitehorse yellowknife lethbridge nanaimo
kamloops chilliwack peterborough belleville cornwall brandon thompson
ajax pickering whitby milton brantford cambridge welland niagara sudbury
timmins dartmouth brossard terrebonne repentigny blainville drummondville
granby rimouski shawinigan joliette saguenay chicoutimi jonquière jonquiere
lévis levis coquitlam delta langley surrey saanich kanata nepean orléans
orleans hull chelsea dieppe airdrie leduc lloydminster brooks yorkton
estevan weyburn penticton vernon cranbrook nelson squamish whistler
bathurst edmundston miramichi campbellton truro kentville summerside
stratford gander stephenville inuvik sarnia woodstock orillia collingwood
kenora dryden victoriaville magog rouyn-noranda alma matane gaspé gaspe
boucherville chambly varennes beloeil mirabel
ontario quebec québec alberta manitoba saskatchewan yukon nunavut
newfoundland labrador brunswick pei columbia colombie ecosse écosse
colombie-britannique nouvelle-écosse nouvelle-ecosse terre-neuve
terre-neuve-et-labrador nouveau-brunswick île-du-prince-édouard
ile-du-prince-edouard ipe nwt tno c-b cb bc
nairobi mombasa lagos abuja accra cairo johannesburg pretoria durban
kampala kigali lusaka harare dakar abidjan bamako casablanca rabat tunis
alger algiers dubai doha riyadh jeddah manila delhi mumbai bombay kolkata
chennai bangalore hyderabad karachi lahore islamabad dhaka colombo
kathmandu beijing shanghai guangzhou shenzhen taipei tokyo osaka seoul
singapore singapour bangkok jakarta hanoi saigon sydney melbourne brisbane
perth auckland wellington christchurch manchester birmingham glasgow dublin
paris lyon marseille brussels bruxelles amsterdam rotterdam berlin munich
frankfurt hamburg rome milan madrid barcelona lisbon lisbonne vienna vienne
geneva genève geneve zurich zurich stockholm oslo copenhagen helsinki
warsaw varsovie prague budapest bucharest athens istanbul ankara moscow
moscou kyiv kiev mexico mexique guadalajara monterrey bogota bogotá lima
santiago washington seattle boston chicago houston dallas atlanta miami
detroit minneapolis phoenix denver philadelphia
afghanistan albania albanie algeria algérie algerie andorra andorre angola
argentina argentine armenia arménie armenie australia australie austria autriche
azerbaijan azerbaïdjan azerbaidjan bahamas bahrain bahreïn bahrein bangladesh
barbados belarus biélorussie bielorussie belgium belgique belize benin bénin benin
bhutan bhoutan bolivia bolivie bosnia bosnie botswana brazil brésil bresil
brunei bulgaria bulgarie burundi cambodia cambodge cameroon cameroun chad tchad
chile chili china chine colombia comoros comores congo croatia croatie cuba
cyprus chypre czechia tchéquie tchequie denmark danemark djibouti dominica
dominique ecuador équateur equateur egypt égypte egypte eritrea érythrée erythree
estonia estonie eswatini ethiopia éthiopie ethiopie fiji fidji finland finlande
france gabon gambia gambie georgia géorgie georgie germany allemagne ghana
greece grèce grece grenada grenade guatemala guinea guinée guinee guyana haiti
haïti honduras hungary hongrie iceland islande india inde indonesia indonésie
indonesie iran iraq irak ireland irlande israel israël israel italy italie
jamaica jamaïque jamaique japan japon jordan jordanie kazakhstan kiribati
kosovo kuwait koweït koweit kyrgyzstan kirghizistan laos latvia lettonie
lebanon liban lesotho liberia libya libye liechtenstein lithuania lituanie
luxembourg madagascar malawi malaysia malaisie maldives mali malta malte
mauritania mauritanie mauritius mexico micronesia moldova moldavie monaco
mongolia mongolie montenegro monténégro morocco maroc mozambique myanmar
birmanie namibia namibie nauru nepal népal nepal netherlands nicaragua niger
nigeria norway norvège norvege oman pakistan palau palestine panama paraguay
peru pérou perou philippines poland pologne portugal qatar romania roumanie
russia russie rwanda samoa senegal sénégal senegal serbia serbie seychelles
slovakia slovaquie slovenia slovénie slovenie somalia somalie spain espagne
sudan soudan suriname sweden suède suede switzerland suisse syria syrie
taiwan taïwan taiwan tajikistan tadjikistan tanzania tanzanie thailand
thaïlande thailande togo tonga tunisia tunisie turkey turquie turkmenistan
tuvalu uganda ouganda ukraine uruguay uzbekistan ouzbékistan ouzbekistan
vanuatu venezuela vietnam yemen yémen yemen zambia zambie zimbabwe
pays-bas états-unis etats-unis royaume-uni émirats-arabes-unis
emirats-arabes-unis arabie-saoudite afrique-du-sud soudan-du-sud
nouvelle-zélande nouvelle-zelande corée-du-nord coree-du-nord corée-du-sud
coree-du-sud guinée-équatoriale guinee-equatoriale côte-d-ivoire cote-d-ivoire
burkina-faso sierra-leone cap-vert sao-paulo buenos-aires los-angeles
hong-kong puerto-rico el-salvador kuala-lumpur addis-ababa dar-es-salaam
cape-town abu-dhabi ho-chi-minh san-francisco new-york
england angleterre britain grande-bretagne wales pays-de-galles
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
clicsequr clicséqur saaqclic healthgateway worksafebc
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
    ("services", "quebec"),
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
    ("sante", "canada"),
    ("santé", "canada"),
    ("immigration", "canada"),
    ("passport", "canada"),
    ("passeport", "canada"),
    ("canada", "pension", "plan"),
    ("regime", "de", "pensions", "du", "canada"),
    ("régime", "de", "pensions", "du", "canada"),
    ("canadian", "dental", "plan"),
    ("canadian", "dental", "care", "plan"),
    ("regime", "canadien", "de", "soins", "dentaires"),
    ("régime", "canadien", "de", "soins", "dentaires"),
    ("my", "business", "account"),
    ("mon", "dossier", "entreprise"),
    ("represent", "a", "client"),
    ("representer", "un", "client"),
    ("représenter", "un", "client"),
    ("my", "vac", "account"),
    ("bc", "housing"),
    ("bc", "health", "care"),
    ("worksafe", "bc"),
    ("retraite", "quebec"),
    ("retraite", "québec"),
    ("revenu", "quebec"),
    ("revenu", "québec"),
    ("sun", "life"),
    ("canada", "life"),
    ("national", "student", "loans", "service", "centre"),
    ("centre", "de", "service", "national", "de", "prets", "aux", "etudiants"),
    ("centre", "de", "service", "national", "de", "prêts", "aux", "étudiants"),
}

# Companies and products (EN and FR). A company word is always left visible,
# including inside a longer span ("Amazon Sarah" keeps "Sarah", "Uber Driver"
# is dropped). One-word brands live in COMPANIES. Multi-word names live in
# COMPANY_PHRASES so a bare surname that is also a brand ("Bell", "Rogers",
# "Ford", "Hilton") still stays redacted.
COMPANIES = set("""
amazon airbnb uber lyft doordash door-dash instacart skipthedishes
walmart wal-mart costco shopify ebay etsy paypal stripe remitly amex
google facebook instagram tiktok tik-tok netflix spotify crave youtube
whatsapp snapchat twitter linkedin github microsoft xbox outlook hotmail
gmail icloud aws amzn adobe oracle ibm salesforce zoom intel nvidia
samsung apple starbucks westjet telus scotiabank scotia loblaws sobeys
dollarama kijiji mastercard rexall intact aviva wawanesa desjardins
simplii tangerine manulife wealthsimple questrade cibc hsbc eqbank
fedex purolator dhl ups canpar intelcom dayforce ceridian workday
honda toyota hyundai nissan mazda volkswagen audi kia subaru chevrolet
chevy gmc chrysler jeep bmw mercedes lexus acura tesla lululemon nike
adidas staples indigo ikea subway kfc popeyes pharmaprix shoppers
videotron vidéotron couche-tard petro-canada hydro-québec hydro-quebec
maxi provigo superc super-c freshco foodland rona canac lcbo saq
bestbuy fido koodo fizz sunwing transat flair swoop expedia vrbo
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
    ("hydro", "quebec"),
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
christmas xmas easter halloween thanksgiving remembrance
pâques paques hanukkah hanukah hanoucca hanoukka chanukah
diwali dipavali kwanzaa nowruz holi vesak passover juneteenth
saint-jean-baptiste st-jean-baptiste saint-valentin st-valentin
eid-al-fitr eid-al-adha aid-el-fitr aid-el-adha
""".split())

HOLIDAY_PHRASES = {
    ("remembrance", "day"),
    ("jour", "du", "souvenir"),
    ("canada", "day"),
    ("fete", "du", "canada"),
    ("fête", "du", "canada"),
    ("victoria", "day"),
    ("fete", "de", "la", "reine"),
    ("fête", "de", "la", "reine"),
    ("fete", "de", "victoria"),
    ("fête", "de", "victoria"),
    ("good", "friday"),
    ("vendredi", "saint"),
    ("easter", "sunday"),
    ("easter", "monday"),
    ("dimanche", "de", "paques"),
    ("dimanche", "de", "pâques"),
    ("lundi", "de", "paques"),
    ("lundi", "de", "pâques"),
    ("labour", "day"),
    ("labor", "day"),
    ("fete", "du", "travail"),
    ("fête", "du", "travail"),
    ("thanksgiving", "day"),
    ("action", "de", "grace"),
    ("action", "de", "grâce"),
    ("action", "de", "graces"),
    ("action", "de", "grâces"),
    ("christmas", "day"),
    ("christmas", "eve"),
    ("jour", "de", "noel"),
    ("jour", "de", "noël"),
    ("veille", "de", "noel"),
    ("veille", "de", "noël"),
    ("boxing", "day"),
    ("lendemain", "de", "noel"),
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
    ("journee", "nationale", "des", "patriotes"),
    ("journée", "nationale", "des", "patriotes"),
    ("saint", "jean", "baptiste"),
    ("st", "jean", "baptiste"),
    ("fete", "nationale"),
    ("fête", "nationale"),
    ("fete", "nationale", "du", "quebec"),
    ("fête", "nationale", "du", "québec"),
    ("national", "day", "for", "truth", "and", "reconciliation"),
    ("truth", "and", "reconciliation", "day"),
    ("truth", "and", "reconciliation"),
    ("journee", "nationale", "de", "la", "verite", "et", "de", "la", "reconciliation"),
    ("journée", "nationale", "de", "la", "vérité", "et", "de", "la", "réconciliation"),
    ("orange", "shirt", "day"),
    ("journee", "du", "chandail", "orange"),
    ("journée", "du", "chandail", "orange"),
    ("national", "indigenous", "peoples", "day"),
    ("journee", "nationale", "des", "peuples", "autochtones"),
    ("journée", "nationale", "des", "peuples", "autochtones"),
    ("valentine", "day"),
    ("valentines", "day"),
    ("saint", "valentin"),
    ("st", "valentin"),
    ("saint", "patrick", "day"),
    ("st", "patrick", "day"),
    ("mother", "day"),
    ("father", "day"),
    ("fete", "des", "meres"),
    ("fête", "des", "mères"),
    ("fete", "des", "peres"),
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
# people open or withdraw from next to them (RAP, REEP, CRI, FRV).
GC_ACRONYMS = set("""
cra arc esdc edsc ircc sc msca mdsc gc cbsa asfc
ei ae roe re sin nas noa avc cpp rpc qpp rrq oas sv gis srg oasp
ccb acs ace cdb cwb acst actb gst hst tps tvh cerb pcu crb pcre cesb
cdcp rcsd rcsdc dtc ciph rdsp reei resp reee clb bec tfsa celi rrsp reer fhsa celiapp
rrif ferr lira cri lrsp reir lif frv rpp rpa dpsp rpdb prpp rpac rver vrsp
rap reep llp cesg scee qesi iqee gic cpg cdic sadc
celis tfsas reers rrsps reees resps reeis rdsps fhsas
copr pr rp pgwp pgwpp lmia eimt eta ave atip aiprp maid amm bn nr pm mp mpp nexus
uci iuc noc cnp pnp pcp teer crs scg fsw cec fst trv vrt sowp bowp iec eic
prtd tvrp gcms gckey carm sinp oinp bcpnp ainp nbpnp nspnp peinp
netfile impotnet efile cews ssuc ceba cuec crcb crsb caip piac osap rafeo
ifhp pfsi phac aspc nihb ssna
t1 t3 t4 t4e t4a t5 t5007 rc4018
clegc clégc hbp td1 nr4 nr5 t4oas t4aoas caf fac un onu gov ns
cesb pcue crcb pcrepa crsb pcmre cwb act pgwp ptpd bowp ptot copr crp fsw ptqf fst ptmsf
rcip prra rcmp grc cfia acia nrcan rncan pwgsc tpsgc osbl rcic wepp ppsc sppc
rprf viap itap isbn
""".split())
# Program and money words ("GST credit", "income tax", "impôt sur le revenu", "EI payment").
# "loan" / "prêt" and "gain" / "gains" are describing words instead: Loan and Gains are also names.
# A span that is only those words is dropped, and they stay redacted beside another name ("Loan Nguyen").
PROGRAM_WORDS = set("""credit credits crédit crédits benefit benefits prestation prestations payment payments
paiement paiements allowance allocation pension account compte number numéro application demande
form formulaire claim réclamation
income incomes saving savings earning earnings salary salaries wage wages
revenue revenues remuneration remunerations compensation bonus bonuses overtime
deduction deductions refund refunds contribution contributions
dividend dividends interest withholding
instalment installment instalments installments
taxable insurable pensionable
mortgage mortgages debt debts asset assets
deposit deposits withdrawal withdrawals balance balances
fund funds premium premiums stipend stipends honorarium honoraria
gratuity gratuities paycheque paycheck paycheques paychecks
payslip payslips rebate rebates cheque cheques check checks
financial financially finances finance payroll paie
revenu revenus salaire salaires épargne épargnes
rémunération rémunérations honoraire honoraires
déduction déductions retenue retenues remboursement remboursements
cotisation cotisations intérêt intérêts dividende dividendes
hypothèque hypothèques dette dettes actif actifs
placement placements dépôt dépôts retrait retraits solde soldes
versement versements acompte acomptes supplément suppléments
imposable assurable fonds traitement traitements
loyer loyers rent rents rental rentals renter renters
creditor creditors créancier créanciers créancière
pension pensions
trillium
remittance remittances remise remises
voucher vouchers
tax taxes impôt impôts impot impots
form forms formulaire formulaires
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
