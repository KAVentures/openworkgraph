from __future__ import annotations

"""Contextual name redaction for AI context: replace, don't remove.

Runs *after* the established presentation pipeline (emails, phones,
personnummer, owner aliases, learned identities, mail rows) and adds recall for
people mentioned in free text: window titles, UI labels, page titles.

Only the sensitive span is replaced with a typed, stable token; every other word
and all punctuation stay, so an AI still sees "Re: Contract for PERSON_1A2B3C -
Gmail" instead of losing the title.

Detection is local and deterministic (no network, no model):

* bundled first-name / surname lists (US Census 1990, public domain; Statistics
  Sweden 2022, CC0) in ``server/name_lexicon``;
* context cues in English and Swedish (``from``, ``chat with``, ``Dr.``,
  ``från``, ``möte med`` ...);
* structure: ``First Surname`` pairs, ``First and First``, ``Surname, First``,
  a title segment that is only a first name;
* identities already learned by the presentation layer (hashed registry).

Names that are also everyday words, places or products (May, Bill, Grace,
Paris, Claude ...) need a stronger signal: an adjacent listed surname or a
person cue. App/site names, UI vocabulary, month/day names and the user's
"never redact" list are never replaced.
"""

import functools
import bisect
import re
import threading
from shared.core.identity_cues import _GENERIC_GREETING, _HEALTH_NON_NAMES, _HEALTH_WORDS, redact_explicit_person_cues, redact_labeled_person_fields
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

LEXICON_DIR = Path(__file__).resolve().parent / "name_lexicon"


def _load_names(name: str) -> frozenset[str]:
    try:
        lines = (LEXICON_DIR / name).read_text(encoding="utf-8").splitlines()
    except OSError:
        return frozenset()
    return frozenset(line.strip() for line in lines if line.strip() and not line.startswith("#"))


# Common lower-case words that are also listed surnames ("can", "do", "back",
# "page"). In lower-case chat text they are never read as a surname, and a
# given name followed by one of them still counts as a name ("hej anna can you").
LOWERCASE_COMMON_WORDS = frozenset("""
a about after again all also am an and any are as ask at back be been before best block but by can
check come could day did do does done down early fast fine for from get go good got had has have he
head her here high him his how i if in into is it its just key know last later law lay let light like
link long look main make may me means more most much must my need new next no not now of off ok on
one only or our out over page please post price quick ready right said see self send set she short
should small so some soon still such sure take tell than thanks that the their them then there these
they this time to today tomorrow too try up us was way we well were what when where which who why
will with would yes yet you your
att av bara bra de det du där efter eller en ett för gärna han har hon hur här idag imorgon inte
jag kan kanske men med mig nu när och om på sen ska som tack till var vi vill är
""".split())

# Curated non-ambiguous given names below the source lists' frequency thresholds.
FIRST_NAMES = _load_names("first_names.txt") | _load_names("first_names_supplement.txt")


def _load_words(name: str) -> frozenset[str]:
    try:
        lines = (LEXICON_DIR / name).read_text(encoding="utf-8").splitlines()
    except OSError:
        return frozenset()
    return frozenset(w for line in lines if not line.startswith("#") for w in line.split())


# Everyday title words ("Spring Sale", "Holiday Party"); listed first names never count.
COMMON_TITLE_WORDS = _load_words("common_title_words.txt") - FIRST_NAMES
SURNAMES = _load_names("surnames.txt") | _load_names("surnames_supplement.txt")

# First names that are also common words, places or product names in work
# titles. They count as a name only next to a listed surname or after a strong
# person cue.
AMBIGUOUS_NAMES = frozenset("""
amber angel april art august aurora autumn bill blair brain candy can carol chase cherry clay cliff
crystal dale dawn dean drew earnest else faith fay fern flora frank gay gene german ginger grace grant
guy hardy hazel heather holly hope hunter ion iris ivy jack jade jewel joy june junior kid kit lance
lane lava lily line lion love luna mark max may melody miles misty nova odd olive opal pat pearl penny
per prince queen rain ray reed rex river rob robin rocky rod rose ruby rusty sage said sandy set sol
son sonny sterling summer tea tone urban van viking violet ward will young win do
bo dag rut maj sten saga tove md numbers nor git don aria lone lon al gun mi my lo lee tor ester sol vera juni ros liv alva nova ella elsa
paris florence jordan victoria georgia virginia austin dallas sydney madison chelsea brooklyn india asia
lima sierra dakota carolina savannah phoenix denver houston charlotte lincoln jackson washington orlando
claude julia siri alexa cortana gemini mercedes tesla jaguar porsche jenkins oracle harmony skye sky
""".split())

MONTHS_DAYS = frozenset("""
january february march april may june july august september october november december
jan feb mar apr jun jul aug sep sept oct nov dec
monday tuesday wednesday thursday friday saturday sunday
januari februari mars maj juni juli augusti oktober januar februar märz dezember
måndag tisdag onsdag torsdag fredag lördag söndag
""".split())

# Capitalized words that are never a person on their own in work titles:
# app/site names, UI and business vocabulary, English/Swedish function words.
STOPWORDS = frozenset("""
packing checklist checklists
podcast podcasts episode episodes
jugend mannschaft herren damen junioren juniorinnen zone zones
amazon knot babylist myregistry crate barrel
attorney attorneys lawyer lawyers counsel district
academy listing listings sweden germany norway denmark finland austria switzerland netherlands italy poland ireland canada australia schweiz suomi
insurance scheme schemes protection guarantee travel trip trips flights flight hotel taxi mileage meals parking supplies conference
homework removal root canal shoot photoshoot repair repairs checkup cleaning whitening filling fillings implant implants braces lesson lessons session sessions fees fee rates pricing hausaufgaben läxor läxa trimming pruning mowing
engineers developers designers scientists managers students teachers nurses employees staff workers partners users members applicants candidates contractors freelancers interns volunteers parents
korset stadsmissionen unicef netflix spotify youtube disney hbo hulu twitch reddit wikipedia foundation stiftelse stiftung management förvaltning hausverwaltung charity property properties fastigheter fastighetsbolag bostadsrättsförening brf friskis svettis intrum justitia lowell svea klarna kronofogden
kids children center centre friend teens toddlers babies men women him her them everyone everybody someone somebody nobody friends mother's father's mothers fathers valentine's valentines christmas xmas united states kingdom emirates mother father valentine sidor ärenden bokningar inställningar meddelanden dokument keine einträge ergebnisse träffar hela teamet ideas ideen idéer idées secret size founders neue neues neuer neuen första tredje linjen företag företaget swish ihr ihre dein deine mein meine unser unsere ausbildung weiterbildung fortbildung deutsche deutscher deutschen alle today tomorrow yesterday tonight reform steuer absetzen befund normalbefund knie bundesgerichtshof bundesverfassungsgericht bundessozialgericht bundesarbeitsgericht mietrecht arbeitsrecht familienrecht erbrecht gymnasiet meritvärde büromanagement einkommensgrenze nordrhein westfalen verordnung bescheinigung sprüche impots impôts gouv mairie préfecture prefecture agencia tributaria ayuntamiento rendez vous electrónica skat agenzia entrate urząd skarbowy modelo simples markt vertrag mobilfunk firma hauptbahnhof trucks formblatt lookup arbetsförmedlingen utbetalning hund computer science medicine europe threshold smarrimento documenti carabinieri rättegång göteborg polisen intesa sanpaolo poste italiane crédit agricole banco banca sabadell unicredit société générale banque postale caixabank rinnovo motorizzazione fornyelse förnyelse renovación renovação duplicado duplicato changement adresse points perdus odnowienie wniosek véhicule occasion categorie aanvragen puntos consultar prix calcul examen pratique perdu commander ameli europea europeo europäische solicitar zilveren kruis menzis bestil nyt covid imprimer télécharger descargar scaricare richiedere downloaden comunidad regione región région provincia uni bac pronote école ecole directe universidad complutense elettronica registro spaggiari havo duo scuola primaria primaire rayuela licence université collège lycée trimestre semestre selectividad andalucía cataluña bachillerato sorbonne janvier février avril juin juillet août septembre octobre novembre décembre enero febrero marzo abril junio agosto septiembre octubre noviembre diciembre gennaio febbraio aprile maggio giugno luglio settembre ottobre dicembre maart augustus giusta causa travail hypotheek formulier treizième mois entrée sortie fac simile opzeggen pièces justificatives comune saisonnière airbnb appartement habitación vivienda piso maison colocation woning huurwoning kamer renouvellement délai cita previa policía questura hakemus poliisi opvragen digid familiar comunitario español española requisitos smarrito denuncia verlopen buitenland urgente talent carte séjour perdido robado volé letter resources grüße grüsse euer eure self kitchen local notices emergency bros beauty lounge spa wellness santa claus american express summer holiday mount everest kungliga slottet also viewed carrier kurier highest lowest bidder real civil registry registrar standesamt verbraucherzentrale bundesverband geburtshaus hebammenpraxis regus workspaces coworking marvel studios studio guest speaker keynote pass required tours tour walks reisen michelin guide wirecutter red doctors rädda barnen window aisle seat middle fensterplatz gangplatz lonely planet parteien beteiligten vertragsparteien platforms lofi radio buy delivery lock doorbell run ride garmin coach verein club klubb blood panel cholesterol thyroid urine glucose vitamin term borussia eintracht rentals apartments apartment suites hostel villas bnb pizza fresh superhost merge queue mergify automerge akutmottagning akutmottagningen södersjukhuset notaufnahme klinikum ambulanz vorstand aufsichtsrat geschäftsführung machine learning robotics analytics président présidente directeur directrice production database staging cluster backend frontend printer router jobs job vacancies steam community xbox playstation hair salon friseur frisör barbershop nails haircut golden retriever retrievers poniedziałku wtorku środy czwartku piątku soboty niedzieli edition class stories portfolio journal points probe zeit probezeit finden suchen meinung erfahrungen erfahrung bewertung bewertungen kosten notdienst kahve müdür komşu hoca hocam öğretmen başkan patron usta abla abi amca teyze menü konağı şef avukat mühendis hölgyem uram domu magazyn hölgyeim uraim satış ekibi ekip departmanı departman müşteri pazarlama yönetim yönetimi ekibiyle központ toimisto iroda ofis ofisi budapest helsinki istanbul ankara izmir debrecen tampere espoo szeged pécs jegyzőkönyv napirend összefoglaló muistio esityslista gündem özet tutanağı tutanak emlékeztető pöytäkirja nominations nomination gaming tech robot artış oranı turu fiyatları fiyat manzaralı otel oteli kampanyası kampanya mosqueta öl kurs kurse kompott konzert programm mater anatomy airport arrivals departures flughafen havalimanı tatili tatil vakfı sözleşmesi sözleşme belgesi raporu kartı cüzdanı özeti beyannamesi dilekçesi örneği notları smlouva přiznání szerződés igazolás başvurusu başvuru randevu sınavı sınav sonuçları sonuç igénylés hosszabbítás ára ziraat bankası garanti akbank yapı kredi ügyfélkapu kormányablak okmányiroda megújítás žádost prodloužení vyřízení yenileme kayıp ücreti fiyatı hesaplama nasıl nasil örneği örnek indir sorgulama vzor výpočet kalkulačka wzór kalkulator obliczanie számítás minta mathematics math mathematik science sciences grade grades history geography biology chemistry physics literature kindergarten questions fréquentes frecuentes fréquente preguntas domande perguntas pytania conseils consejos dicas consigli exemple exemplo esempio ejemplo przykład preparation prep händen personalabteilung tips tricks practice übung vorbereitung förberedelse checklist informatique württemberg baden westfalen anhalt vorpommern informatik wirtschaftsinformatik maschinenbau ingénieur ingenieur gestion droit logbook website relaunch redesign renovation brutto netto watch live gov week three four five six seven eight nine ten eleven twelve vier fünf sechs sieben acht neun zehn zwölf retraite inloggen mijnpensioenoverzicht prime activité precompilata caf familienkasse widerspruch elterngeldstelle bayern hôpital ospedale clínic clinique policlinico ziekenhuis seguridad social duración inps telematico telematica numérique enfant esami sangue ecografia addome inzien mijngezondheid infirmière ehpad sykehus helsenorge maladie indemnités risonanza magnetica richiesta copia solicitud tag rückseite vorderseite kopie rezept einverständnis einverständniserklärung zusammen gemeinsam format sverige deutschland österreich anzeichen frühschwangerschaft schwangerschaft zentrum symptome ursachen vermögen schonvermögen unionen villkor tax charge council befristung regeln vodafone anfordern arbeitszeit reduzierung unitymedia screening alter halbmarathon marathon pdf hallenbad freibad nord süd ost mottoparty piraten agentur erfahrungen caritas diakonie awo johanniter malteser psychology degree msc bsc postident videoident video games game scotland england wales advice trade republic scalable flatex erlaubnis genehmigung vermieter vermieterin mieter mieterin auto verkauf kauf fahrzeug kleider kleid mädchen jungen deko dekoration tisch ring ringe gold silber las vegas allianz ergo axa generali debeka devk hdi huk kündigen rückkaufswert einspruch anwalt anwältin innenstadt diesel melden bestrida transportstyrelsen böter tabell polizei beschuldigter beschuldigte zeuge zeugin verschieben krankheit als dauer restschuldbefreiung experian equifax transunion free schufa creditsafe blaue karte lufthansa eurowings ryanair condor stornieren storno günstig buchen studium arbeiten soziale sozialen arbeit beglaubigen beglaubigung lassen psychologie informatik pädagogik facharzt hausarzt rückgängig machen echtzeit limit einsicht recht commerzbank postbank volksbank raiffeisenbank dkb comdirect consorsbank banking betriebsrat schulung verfall arbeitgeber arbeitnehmer ruhestand beamte beamter beamtin weihnachten ostern kinder kind bezahlung gesetz formulierung hochzeit trauer text haus wohnung grundstück für anfänger fortgeschrittene nach zertifikat verlängern stellen unterlagen erklärung erklärt berechnen rechner höhe zum zur werden sie teil mitgliedschaft python packages package boy fallout pauschale inland ausland pflicht urteil voraussetzungen gehalt vergleichsmiete rechner mietspiegel mietvertrag fehlzeiten vorlage muster datenschutz kosten jugendamt klassenfahrt interpretation grundlagen berechnung tabelle tabellen übungen übung rücken leistungen antrag anträge entwurf utkast draft alla samtliga recursos humanos económico économiques procédure procédures procedimiento uitleg voorbeeld sjabloon modèle gratuit exemple plantilla ejemplo malli pohja kysymykset lista ohje ohjeet esimerkki mal norsk dansk forklaring felt regler regel arbeidsgiver arbejdsgiver leilighet lejlighed husleie husleje videregående skole skolen danmark norge spørsmål gratis eksempel eksempler oversikt oversigt skjema skema veiledning vejledning hiring recruiting recruitment senior junior principal developer engineer designer manager analyst consultant intern architect lehrkraft lehrer lehrerin mathe planung prozess prozesse neu ny nya online offline montag dienstag mittwoch donnerstag freitag samstag sonntag vormittag nachmittag abend morgen förmiddag eftermiddag kväll bitte beachten wichtig dringend suche kö kön vorbereitung fragen teori teoriprov prov uppkörning download downloads personlig personlige tränare fasta inför efter rückgabe gebühr gebühren zinsen zins vergleich bund länder mandat formular formulare förderung jämförelse pris priser gesucht gesuchte estate agent agents fastighetsbyrån fastighetsbyrå mäklare makler maklerin hemma frist fristen kündigung kündigungsfrist regelung regelungen übersicht tipps tricks projekte vorlagen leitfaden checkliste hinweise ablauf beispiel beispiele liste kunden vänner kompisar freunde neukunde neukunden bestandskunde svenska matematik engelska biologi kemi fysik geografi samhällskunskap slöjd mathematik englisch town tilldelad tilldelat otilldelad zugewiesen klass plus premium creative rated private person privat privatperson wlan zugang wifi zwei drei erwachsene erwachsener kundenservice kundendienst kundtjänst kundservice kundsupport kundensupport kundenbetreuung hotline helpdesk alpenverein sektion segelclub segelverein ruderclub ruderverein sportverein turnverein golfclub tennisclub skiclub skiclubb idrottsförening idrottsklubb seglarklubb segelsällskap fahrschule rakuten adults adult beginners beginner advanced intermediate seniors vuxna nybörjare library bibliothek bibliotek biblioteket stadtbibliothek stadsbiblioteket stadsbibliotek bücherei stadtbücherei universitätsbibliothek landesbibliothek bibliothèque biblioteca bibliotheek bonvoy hotels scandic western region kommun landsting körskola trafikskola
program programme programmet season seasons shift shifts clinic clinics klinik kliniken hospital sjukhus sjukhuset vårdcentral vårdcentralen
folktandvården tandvården mottagning mottagningen praxis vårdgivare healthcare
inbox outbox sent drafts draft spam trash archive starred important unread read all mail email e-mail
account accounts contract contracts invoice invoices budget budgets meeting meetings report reports
calendar call calls chat chats channel channels thread threads message messages dm direct conversation home
settings dashboard overview profile search results new open close edit view compose reply forward
fwd fw re sv vb ang aw tr subject untitled document documents doc docs sheet sheets spreadsheet slides
presentation file files folder folders drive shared notes note task tasks ticket tickets issue issues
pull request requests commit commits branch branches repository repo code review reviews project
projects pipeline tracker board boards backlog sprint roadmap release releases deal deals lead leads
opportunity opportunities contact contacts company companies case cases record records lab labs results
result patient patients journal journals referral referrals prescription prescriptions visit visits
booking bookings appointment appointments order orders quote quotes proposal proposals payment
payments customer customers client clients vendor vendors supplier suppliers team teams group groups
department sales marketing finance legal support hr it ops operations admin administration
q1 q2 q3 q4 fy ytd kpi okr okrs agenda minutes summary plan planning strategy weekly monthly daily
annual quarterly update updates status review template templates welcome hello hi hej dear team's
the a an and or of for to from with by about in on at as is are was be it this that your my our re:
och eller för till från med av om hos på i är att det den en ett som ny nytt nya
faktura fakturor avtal möte möten rapport rapporter kalender inkorg utkast skickat skickade
ärende ärenden journalanteckning remiss remisser recept besök bokning bokningar kund kunder
leverantör projekt uppdrag offert offerter beställning beställningar
gmail outlook google microsoft teams slack salesforce hubspot jira github gitlab bitbucket confluence
notion trello asana monday linear figma miro zoom webex meet docs sheets drive excel word powerpoint
onenote onedrive sharepoint dropbox box chrome safari firefox edge arc brave opera vivaldi finder
terminal xcode cursor vscode code chatgpt openai claude anthropic copilot gemini lovable perplexity
whatsapp telegram signal messenger facebook linkedin twitter instagram youtube reddit wikipedia
cosmic cambio epic cerner melior takecare take care pmo journalen 1177 inera
acme corp inc ltd llc gmbh ab aktiebolag oy as asa plc co group holding holdings
hola olá ola oi ciao salve cześć witaj hoi goedemorgen buongiorno bonjour salut
""".split()) | MONTHS_DAYS

_COMPANY_SUFFIXES = frozenset("ab inc ltd llc gmbh oy as asa plc corp co aktiebolag".split())

# Large organizations whose name is also a surname ("Report for Ericsson").
ORGANIZATIONS = frozenset("""
ericsson volvo scania saab skanska telia spotify ikea nordea swedbank handelsbanken seb klarna
electrolux husqvarna sandvik securitas vattenfall northvolt tele2 ica coop atlas copco
ford dell disney boeing siemens philips nokia bosch porsche ferrari mcdonald mcdonalds deere
capio karolinska sahlgrenska aleris praktikertjänst medlink
""".split())

# A name-like word directly followed by one of these is a place or an
# organization ("Hope Street", "Grace Hopper Room", "Chase Bank").
PLACE_ORG_NOUNS = frozenset("""
street st road rd avenue ave lane boulevard square station airport park garden gardens hall room
building tower center centre museum hotel hospital clinic university college school library
bank capital partners foundation institute group committee kommittén kommitté komitee prize award awards stadium arena bridge island beach
gatan vägen gata väg torg torget plan station stationen sjukhus sjukhuset vårdcentral skola
skolan universitet parken hotell museet bank banken stiftelse
stad staden kommun kommunen region regionen landsting länsstyrelsen stadt gemeinde landkreis bezirk finanzamt amtsgericht landgericht jobcenter arbeitsamt skatteverket försäkringskassan tingsrätt tingsrätten apartments apartment hostel suites lägenheter packstation paketshop paketstation postfiliale filiale kontoret kontor büro office ombud paketombud utlämningsställe stadtwerke sparkasse volksbank raiffeisenbank krankenkasse rentenversicherung lehrstuhl fakultät fachbereich institution institutionen verein sportverein förening föreningen idrottsförening schule kita förskola förskolan kindergarten grundschule gymnasium bürgeramt bürgerbüro ausländerbehörde standesamt frisör frisören friseur salong salongen kommune kommunen fylkeskommune skatteetaten borgerservice gemeente gemeentehuis
""".split())
# Staff nouns after a listed given name: "Meddelande till Alla Medarbetare", "Nachricht an Alle Mitarbeiter".
_STAFF_NOUNS = frozenset(
    "medarbetare medarbetarna mitarbeiter mitarbeitende mitarbeiterinnen kollegor kollegorna kollegen anställda kunder".split()
)
PLACE_ORG_NOUNS = PLACE_ORG_NOUNS | _STAFF_NOUNS | frozenset(
    # "Anna Lindqvist Straße", "Marie Curie Fellowship": streets, houses and grants named after a person.
    "straße strasse allee platz gasse fellowship scholarship institut stiftung memorial gedenkstätte denkmal brücke".split()
)

HONORIFICS = (
    # Italian, Spanish, Portuguese, Austrian and Czech professional titles only
    # count with their dot ("Ing. Bianchi", "Avv. Verdi", "Mgr. Novotná").
    # German doctoral titles keep their faculty: "Dr. med. Habermehl", "Dr. rer. nat. Ylvi Habermehl".
    r"(?:Dr\.\s?(?:med\.(?:\s?(?:dent|vet|univ)\.)?|rer\.\s?(?:nat|pol|oec|medic)\.|phil\.|jur\.|iur\.|theol\.|oec\.|h\.\s?c\.)|Sig\.ra|Sig\.na|Prof\.ssa|Dott\.ssa|Gent\.mo|Gent\.ma|Dipl\.-Ing\.|"
    r"(?:Ing|Avv|Arch|Geom|Egr|Lic|Licda|Dña|Dra|Mag|Mgr|PhDr|RNDr|MUDr|JUDr|Ph\.D)\.|"
    # Lowercase titles, as Italian and Dutch usually write them, count only with their dot:
    # "Appuntamento dott. Esposito", "Afspraak dr. Jansen", "Brief aan dhr. Bakker".
    r"(?:dott\.ssa|sig\.ra|dott|dr|prof|avv|sig|mevr|dhr)\.|"
    r"(?:Dr|Doktor|Mr|Mrs|Ms|Mx|Miss|Prof|Professor|Fru|Fröken|Herr|Herrn|Frau|Sir|Madam|Dame|"
    r"Mme|Mlle|Madame|Mademoiselle|Monsieur|Sr|Sra|Srta|Señor|Señora|Señorita|Doña|"
    r"Sig|Signor|Signora|Dott|Dottssa|Mevr|Mevrouw|Dhr|Meneer|Sra|Snr|Srª|M(?=\.\s)|MM(?=\.\s)|Hr(?=\.\s)|"
    # Clergy: "Notes from Rev. Mbeki's sermon", "Call with Pastor Habermehl". Not "Fr.", which is
    # also German Friday ("Mo. Di. Fr. Training").
    r"Rev|Reverend|Pastor|Pastorin|Imam|Rabbi|"
    # Polish and Czech forms of address, with Polish case forms: "Szanowny Panie Quirin Habermehl",
    # "Vážený pane Habermehl", "Spotkanie z panią Nowak", "Rozmowa z panem Kowalskim".
    r"Panie|Pani|Panią|Panem|Panu|Pane|pane|pani|panią|pana|panem|panu|Paní|paní)\.?)"
)

# Strong cues: the next name-shaped words refer to a person.
STRONG_CUES = (
    r"chat\s+with|chatting\s+with|meeting\s+with|meet\s+with|call\s+with|call|called|calling|"
    r"sync\s+with|coffee\s+with|lunch\s+with|dinner\s+with|catch-?up\s+with|approval\s+from|comments\s+from|update\s+from|questions\s+(?:for|from)|answer\s+to|(?:reply|response)\s+from|invite\s+from|recommendation\s+for|hand(?:over|off)\s+to|(?:delegate|assign)\s+to|(?:rejected|led|managed|paid)\s+by|refund\s+to|gratulerar|hejdå|tschüss|vi\s+ses|skriv\s+till|schreib\s+an|möte\s+hos|handläggare|sachbearbeiter(?:in)?|gr[üu](?:ß|ss)e\s+an|hälsningar\s+till|träff\s+med|(?:mail|e-?mail)\s+von|(?:mejl|mail|brev)\s+från|letter\s+(?:from|to)|(?:message|e-?mail|mail)\s+to|rip|(?:proposal|ticket)\s+for|(?:pair(?:ing|\s+programming)|demo|workshop|review|stand-?up|study\s+session|game\s+night)\s+with|visit\s+from|besök\s+(?:från|av)|besuch\s+von|1:1\s+with|1on1\s+with|1-1\s+with|one-on-one\s+with|interview\s+with|according\s+to|"
    # Money transfers: "Send money to Quirin Habermehl", "Request money from Ylvi Brennecke".
    r"send\s+money\s+to|request\s+money\s+from|geld\s+senden\s+an|pengar\s+till|"
    # Call-backs, texts and follow-ups: "Call back Quirin Habermehl", "SMS till Ylvi Brennecke".
    r"call\s+back|text\s+from|sms\s+(?:till|från|from|to|an|von)|zurückrufen|ring\s+tillbaka|note\s+to|"
    r"(?:catch|check|follow)[\s-](?:up|in)\s+with|"
    # Calls and mails in German and Swedish, and video calls: "Rückruf an Quirin Habermehl", "Zoom with Ylvi Brennecke".
    r"anrufen|e-?mail\s+an|mail\s+(?:till|an)|rückruf\s+an|telefonmöte\s+med|videosamtal\s+med|video-?call\s+(?:mit|with|med)|"
    # Leisure in German and Swedish: "Afterwork med Ylvi Brennecke", "Kino mit Quirin Habermehl".
    r"(?:afterwork|aw|drinks|bier|spaziergang|promenad|laufen|joggen|kino|bio|frukost|spieleabend|spelkväll|gym|yoga|klettern|wandern|vandring|skidor|ski\s+fahren|segeln|segling)\s+(?:med|mit)|mentorship\s+(?:with|mit|med)|"
    # Lessons, care and therapy: "Klavierstunde mit Ylvi Brennecke", "Therapie bei Quirin Habermehl", "Barnvakt Ylvi Brennecke".
    r"(?:musiklektion|klavierstunde|pianolektion|gitarrenunterricht|fahrstunde|körlektion|terapi|beratung|rådgivning|babysitting)\s+(?:med|mit|för|with)|"
    # Birthdays and retirements: "Födelsedag för Ylvi Brennecke", "Pensionierung von Quirin Habermehl".
    # A mail sign-off with its comma: "Best, Quirin", "Kind regards, Ylvi Brennecke".
    r"(?:best|best\s+wishes|kind\s+regards|best\s+regards|warm\s+regards|regards|thanks|many\s+thanks|cheers|sincerely|yours)\s*,|"
    # Memorials: "Zum Gedenken an Ylvi Brennecke", "Dödsruna Quirin Habermehl".
    r"(?:zum\s+)?gedenken\s+an|dödsruna|"
    # Eulogies and gift draws: "Eulogy for Grandpa Quirin", "Secret Santa - drew Ylvi".
    # Cover, shadowing, team orders and attendee lists: "Coverage plan while Ylvi is out", "Shadowing Quirin - Day 2",
    # "Lunch order for Ylvi and Quirin", "Standup notes (Ylvi, Quirin)".
    r"(?:coverage(?:\s+plan)?|cover|covering|backup|vertretung)\s+(?:while|for|für)|shadowing|"
    r"(?:lunch|dinner|coffee|food|pizza)\s+order\s+for|(?:standup|stand-up|retro|planning|sync)\s+notes\s*\(|"
    r"eulogy\s+(?:for|of)|trauerrede\s+(?:für|auf)|minnestal\s+(?:för|över)|"
    r"secret\s+santa\s*[-–—:]?\s*(?:drew|got|picked)|wichteln\s*[-–—:]?\s*(?:gezogen|zieht)|"
    # Hen and stag parties, baby showers and housewarmings: "Möhippa för Ylvi Brennecke", "Einweihungsparty bei Quirin Habermehl".
    # Personal training sessions: "PT med Ylvi Brennecke".
    r"pt\s+(?:med|mit|with)|"
    # Tradespeople and household help before a dash: "Plumber - Quirin Habermehl", "Au pair - Ylvi Brennecke".
    # English and Swedish only: German capitalises the nouns that follow ("Maler - Angebot Wohnzimmer").
    r"(?:plumber|electrician|gardener|handyman|carpenter|au\s+pair|trädgårdsmästare|snickare|målare|rörmokare)\s*[-–—:]|"
    r"(?:flight|flug|flyg)\s+[A-Z0-9]{2}\s?\d{1,4}\s*[-–—:]|"
    # German parent evenings and talks capitalise what follows, so only before a dash: "Elternabend - Quirin Habermehl".
    r"(?:elternabend|elterngespräch)\s*[-–—:]|"
    # Criminal complaints and support payments: "Strafanzeige gegen Quirin Habermehl", "Underhåll till Ylvi Brennecke".
    r"(?:straf)?anzeige\s+gegen|underhåll(?:sbidrag)?\s+(?:till|för)|unterhalt\s+(?:für|von)|"
    # Talking to and chasing one person: "Sprechen mit Quirin Habermehl", "Nachfassen bei Ylvi Brennecke", "Kontakta Quirin Habermehl".
    r"(?:sprechen|reden|telefonieren)\s+mit|nachfassen\s+bei|nachhaken\s+bei|kontakta|kontaktieren\s*:?|"
    # Gifts for one person: "Present åt Ylvi Brennecke", "Weihnachtsgeschenk für Quirin Habermehl".
    # "Birthday gift: Lego Set" names the gift, so a separator after "gift" is not a cue.
    r"present\s+åt|julklapp\s+åt|"
    r"(?:weihnachts|geburtstags|hochzeits|abschieds)geschenk\s+für|(?:födelsedags|bröllops)present\s+(?:till|åt)|"
    # Flowers go to one person: "Send flowers to Ylvi Brennecke", "Blommor till Quirin Habermehl".
    r"send\s+flowers\s+to|flowers\s+for|blommor\s+(?:till|åt)|"
    r"hälsa\s+till|hälsningar\s+till|(?:best\s+|kind\s+|warm\s+)?regards\s+to|say\s+(?:hi|hello)\s+to|(?:imessage|whatsapp|signal|telegram|threema|viber|skype|facetime)\s+(?:chat\s+|call\s+)?(?:with|mit|med)|(?:whatsapp|telegram|threema|viber|imessage)\s*:|homework\s+help\s+for|hausaufgabenhilfe\s+für|swimming\s+lessons?\s+for|simskola\s+för|school\s+run\s+for|lämning\s+av|lunch\s?box\s+for|tutor\s+for|(?:football|soccer|tennis|swim(?:ming)?|hockey)\s+practice\s+with|(?:fotbolls|innebandy|hockey|simträning|tennis)träning\s+med|moving\s+day\s+for|umzugshilfe\s+(?:für|bei)|flytthjälp\s+(?:till|åt|hos)|babysitting\s+for|babysitten\s+bei|barnvakt\s+(?:hos|åt)|dog\s?sitting\s+for|hundesitting\s+für|hundvakt\s+åt|lift\s+from|skjuts\s+(?:med|från)|mitfahrt\s+bei|borrowed\s+from|lent\s+to|ausgeliehen\s+von|verliehen\s+an|lånat\s+av|utlånad\s+till|hospital\s+visit(?:\s+(?:to|for|with))?|krankenbesuch\s+bei|sjukhusbesök\s+hos|visiting\s+hours\s+for|gode\s+man\s+för|legal\s+guardian\s+for|(?:sleepover|overnight|übernachtung|övernattning|playdate)\s+(?:at|bei|hos)|hemma\s+hos|zu\s+hause\s+bei|(?:holiday|vacation|getaway)\s+with|(?:urlaub|ferien|kurzurlaub)\s+mit|(?:semester|weekendresa)\s+med|graduation\s+party\s+for|abschlussfeier\s+(?:von|für)|studentfest\s+för|studentmottagning\s+för|namnsdagsfirande\s+för|namnfest\s+för|namensfeier\s+für|gender\s+reveal\s+for|babyshower\s+för|möhippa(?:\s+för)?|svensexa(?:\s+för)?|einweihungsparty\s+bei|inflyttningsfest\s+hos|"
    # Bare birthdays in English and Swedish: "Birthday Quirin Habermehl", "Födelsedag Ylvi Brennecke", "Namnsdag Ylvi".
    r"birthday|födelsedag|namnsdag|"
    r"födelsedag\s+för|pensionierung\s+von|pensionsfest\s+för|retirement\s+(?:party\s+)?for|ruhestand\s+von|verabschiedung\s+von|elternabend\s+bei|"
    r"(?:physio|massage|friseur|therapie|coaching)\s+bei|frisör\s+hos|barnvakt|psykolog|sjukgymnast|tierarzt|"
    # Evenings and help at someone's home: "Grillen bei Ylvi Brennecke", "Spelkväll hos Quirin Habermehl", "Nachhilfe bei …".
    r"(?:übernachten|grillen|grillabend|grillparty|spieleabend|filmabend|nachhilfe|geburtstagsfeier)\s+bei|"
    r"(?:grillning|grillkväll|spelkväll|filmkväll|kalas|födelsedagskalas|läxhjälp)\s+hos|"
    # Bare care and grooming appointments in Swedish and English: "Tandläkare Ylvi Brennecke", "Frisör Quirin Habermehl".
    # German capitalises every noun ("Impfung Grippe Herbst"), so German care words keep their "bei".
    r"tandläkare|tandläkaren|logoped|psychologist|fysioterapeut|vaccination|vaccinering|haircut|frisör|"
    r"zoom\s+(?:mit|med|with)|mentoring\s+(?:with|mit|med)|coaching(?:samtal)?\s+(?:with|mit|med)|"
    r"session\s+with|intro\s+with|check-?in\s+with|lunch\s+med|fika\s+med|kaffe\s+med|"
    r"missed\s+call\s+from|call\s+from|voicemail\s+from|facetime|missat\s+samtal\s+från|röstmeddelande\s+från|"
    r"verpasster\s+anruf\s+von|anruf\s+von|appel\s+manqué\s+de|llamada\s+perdida\s+de|"
    r"ringer(?:\s+upp)?|inkommande\s+samtal|utgående\s+samtal|eingehender\s+anruf|ausgehender\s+anruf|"
    r"appel\s+entrant|llamada\s+entrante|recording\s+(?:started|stopped)\s+by|"
    r"inspelning(?:en)?\s+(?:startad|stoppad|startades|stoppades)\s+av|aufzeichnung\s+(?:gestartet|beendet)\s+von|"
    r"samtal\s+från|avstämning\s+med|genomgång\s+med|intervju\s+med|middag\s+med|"
    r"besprechung\s+mit|termin\s+mit|treffen\s+mit|gespräch\s+mit|réunion\s+avec|rendez-vous\s+avec|"
    r"reunión\s+con|llamada\s+con|riunione\s+con|chiamata\s+con|afspraak\s+met|overleg\s+met|"
    # Turkish, Hungarian and Finnish put no preposition before the person: "Toplantı - Quirin Habermehl", "Palaveri Quirin Habermehl".
    r"toplantı(?:\s*-)?|görüşme(?:\s*-)?|megbeszélés|találkozó|tapaaminen|palaveri|"
    r"(?:last\s+)?edited\s+by|created\s+by|modified\s+by|owned\s+by|approved\s+by|signed\s+by|uploaded\s+by|"
    r"remind\s+|reviewed\s+by|shared\s+(?:with\s+(?:you|me)\s+)?by|delade?\s+av|geteilt\s+von|posted\s+by|submitted\s+by|requested\s+by|authored\s+by|"
    r"talk\s+to|speak\s+(?:to|with)|prata\s+med|snacka\s+med|sprich\s+mit|prepared\s+by|written\s+by|drafted\s+by|compiled\s+by|author\s*:|authors\s*:|författare\s*:|"
    r"verfasser(?:in)?\s*:|autor(?:in)?\s*:|auteur\s*:|erstellt\s+von|verfasst\s+von|skriven\s+av|"
    r"upprättad\s+av|framtagen\s+av|rédigé\s+par|"
    # File transfers and uploads: "Files from …", "Hochgeladen von …", "Angefragt von …", "Partagé par …".
    r"files?\s+from|dateien\s+von|filer\s+från|hochgeladen\s+von|geteilt\s+von|freigegeben\s+von|angefragt\s+von|"
    r"angefordert\s+von|delad\s+av|begärd\s+av|partagé\s+par|créé\s+par|modifié\s+par|compartido\s+por|"
    r"creado\s+por|condiviso\s+da|creato\s+da|gedeeld\s+door|gemaakt\s+door|"
    r"chatt\s+med|chat\s+mit|unterhaltung\s+mit|gespräch\s+mit|conversation\s+avec|discussion\s+avec|"
    r"conversación\s+con|charla\s+con|conversazione\s+con|direktmeddelande\s*:|direktnachricht\s*:|"
    r"message\s+direct\s*:|mensaje\s+directo\s*:|"
    r"å\s+vegne\s+av|på\s+vegne\s+af|im\s+auftrag\s+von|de\s+la\s+part\s+de|en\s+nombre\s+de|"
    r"(?:delegerad|delegerat|delegerade)\s+till|delegiert\s+an|introduced\s+by|presented\s+by|"
    r"(?:senast\s+)?redigerad\s+av|ägare\s*:|besitzer(?:in)?\s*:|eigentümer(?:in)?\s*:|propriétaire\s*:|"
    r"propietario\s*:|geteilt\s+mit|partagé\s+avec|compartido\s+con|"
    r"(?:reviewed|acked|tested|reported|suggested|helped|approved)-by\s*:|"
    r"(?:you\s+)?(?:sent|paid)\s+[$€£]?\d[\d.,]*\s*(?:kr|sek|nok|dkk|eur|usd|€|\$)?\s+to|"
    r"überweisung\s+an|zahlung\s+(?:von|an)|(?:rück)?erstattung\s+an|återbetalning\s+till|virement\s+(?:à|de)|request\s+from|"
    r"(?:sent|paid|you\s+sent|you\s+paid)\s+to|received\s+from|request(?:ed)?\s+access\s+from|freundschaftsanfrage\s+von|cc\s*:?|fyi\s*:?|(?:(?:liebe|viele|beste|herzliche|sonnige)\s+)?gr[üu](?:ß|ss)e,?\s+(?:dein|deine|euer|eure|ihr|ihre)|lg,?\s+(?:dein|deine|euer|eure)|(?:wedding\s+)?anniversary\s+with|(?:hochzeits|jahres)tag\s+mit|(?:bröllops)?[åa]rsdag\s+med|(?<!due\s)(?<!end\s)(?<!start\s)(?<!close\s)(?<!target\s)(?<!release\s)(?<!expiry\s)(?<!payment\s)date(?:\s+night)?\s+(?:with|mit)|begravning\s*:|pall\s?bearers?\s*:|sargtr[äa]ger\s*:|b[äa]rare\s*:|rest\s+in\s+peace|ruhe\s+in\s+frieden|vila\s+i\s+frid|eltern(?:vertreter|sprecher)(?:in)?\s*:|klassf[öo]r[äa]lder\s*:|room\s+parent\s*:|class\s+rep(?:resentative)?\s*:|klassensprecher(?:in)?\s*:|elevr[åa]dsrepresentant\s*:|shop\s+steward\s*:|betriebsrat\s*:|betriebsr[äa]tin\s*:|skyddsombud\s*:|fackombud\s*:|physiotherapeut(?:in)?\s*:|optiker(?:in)?\s*:|apotheker(?:in)?\s*:|notar(?:in)?\s*:|steuerberater(?:in)?\s*:|accountant\s*:|electrician\s*:|elektriker(?:in)?\s*:|r[öo]rmokare\s*:|plumber\s*:|installateur(?:in)?\s*:|dolmetscher(?:in)?\s*:|tolk\s*:|tierhalter(?:in)?\s*:|hundehalter(?:in)?\s*:|(?:hund|katt|djur)[äa]gare\s*:|(?:hair\s*)?stylist\s*:|friseur(?:in)?\s*:|fris[öo]r(?:ska)?\s*:|barber\s*:|masseur(?:in)?\s*:|mass[öo]r\s*:|massage\s+therapist\s*:|kosmetiker(?:in)?\s*:|(?:nail|tattoo|makeup|make-up)\s+artist\s*:|t[äa]towierer(?:in)?\s*:|gift\s+from|geschenk\s+von|present\s+fr[åa]n|(?:birthday\s+|greeting\s+|thank[\s-]you\s+)?card\s+for|(?:geburtstags|gruß|glückwunsch)?karte\s+für|(?:födelsedags|grattis)?kort\s+till|thank[\s-]you\s+(?:note|card|letter)\s+to|tagged\s*:|markiert\s*:|taggad(?:e)?\s*:|in\s+this\s+(?:photo|picture|video)\s*:|auf\s+diesem\s+(?:foto|bild|video)\s*:|p[åa]\s+(?:bilden|fotot|videon)\s*:|people\s*:|personen\s*:|photo\s+of|bild\s+p[åa]|vorgesetzte[rn]?\s*:|direct\s+reports?\s*:|team\s?lead(?:er)?\s*:|team\s?leiter(?:in)?\s*:|(?:authori[sz]ed\s+)?pick-?up(?:\s+person)?\s*:|abholberechtigte?(?:\s+person)?\s*:|(?:wird\s+(?:heute\s+)?)?abgeholt\s+von|h[äa]mtas\s+(?:idag\s+|i\s+dag\s+)?av|(?:will\s+be\s+)?picked\s+up\s+by|volunteer\s*:|ehrenamtliche[rn]?\s*:|volont[äa]r\s*:|medlem\s*:|treasurer\s*:|kassenwart(?:in)?\s*:|kass[öo]r\s*:|chair(?:person|woman|man)\s*:|(?:erste[rn]?\s+|zweite[rn]?\s+)?vorsitzende[rn]?\s*:|ordf[öo]rande\s*:|secretary\s*:|schriftf[üu]hrer(?:in)?\s*:|sold\s+to|verkauft\s+an|s[åa]ld\s+till|best\s?man\s*:|(?:maid|matron)\s+of\s+hono(?:u)?r\s*:|bridesmaids?\s*:|groomsm[ae]n\s*:|t[äa]rna\s*:|marskalk\s*:|god(?:father|mother|parents?)\s*:|pat(?:e|in|en)\s*:|gud(?:mor|far|föräldrar)\s*:|officiant\s*:|bride\s*:|groom\s*:|braut\s*:|br[äa]utigam\s*:|brud\s*:|brudgum\s*:|br[öo]llop\s*:|hochzeit\s+von|angeklagte[rn]?\s*:|m[åa]ls[äa]gande\s*:|tilltalad\s*:|care\s?giver\s*:|(?:alten|kranken)?pfleger(?:in)?\s*:|undersk[öo]terska\s*:|(?:personlig\s+)?assistent(?:in)?\s*:|hebamme\s*:|hausmeister(?:in)?\s*:|caretaker\s*:|superintendent\s*:|fastighetssk[öo]tare\s*:|(?:lease|tenancy|rental\s+agreement)\s+(?:for|with)|(?:team\s+)?captain\s*:|(?:mannschafts)?kapitän(?:in)?\s*:|lagkapten\s*:|goal\s?scorers?\s*:|torsch[üu]tz(?:e|in|en)\s*:|m[åa]lskytt(?:ar)?\s*:|player\s+of\s+the\s+(?:match|game|week)\s*:|spieler(?:in)?\s+des\s+spiels\s*:|matchens\s+lirare\s*:|goalkeeper\s*:|torwart(?:in)?\s*:|m[åa]lvakt\s*:|(?:klass|mentors?|ämnes)l[äa]rare\s*:|instructor\s*:|dozent(?:in)?\s*:|kursleiter(?:in)?\s*:|kursledare\s*:|lecturer\s*:|tutor\s*:|n[öo]dkontakt\s*:|visitor\s*:|your\s+(?:visitor|guest)|besucher(?:in)?\s*:|bes[öo]kare\s*:|angeh[öo]rige[rn]?\s*:|empfohlen\s+von|rekommenderad\s+av|guest\s+list\s*:|g[äa]stlista\s*:|plus[\s-]one\s*:|begleitung\s*:|entgegengenommen\s+von|(?:left|delivered)\s+(?:with|to)\s+(?:your\s+)?neighbou?r|bei\s+(?:ihrem\s+|deinem\s+)?nachbarn?(?:in)?|hos\s+(?:din\s+)?grannen?|g[åa]va\s+fr[åa]n|new\s+donor\s*:|neue[rs]?\s+spender(?:in)?\s*:|ny\s+givare\s*:|im\s+gedenken\s+an|travel+ing\s+with|reise\s+mit|seat\s+\d{1,3}[a-k]?\s*:|sitzplatz(?:\s+\d{1,3}[a-k]?)?\s*:|(?:room|flat|house)mate\s*:|mitbewohner(?:in)?\s*:|rumskamrat\s*:|carpool\s+with|fahrgemeinschaft\s+mit|samåkning\s+med|(?:unterzeichnet|unterschrieben)\s+von|(?:signerat|undertecknat|underskrivet)\s+av|(?:warten\s+auf\s+(?:die\s+)?unterschrift|unterschrift\s+ausstehend)\s+von|väntar\s+på\s+underskrift\s+från|(?:outgoing|missed\s+outgoing)\s+(?:video\s+|voice\s+)?call\s+to|ausgehender\s+(?:video)?anruf\s+an|utgående\s+(?:video)?samtal\s+till|facetime\s+(?:audio\s+|video\s+)?(?:with|mit|med)|anrufen\s*:|lawsuit\s+against|stämning\s+mot|anmälan\s+mot|new\s+(?:subscriber|follower|patron|member|supporter)\s*:|neue[rs]?\s+(?:abonnent(?:in)?|follower(?:in)?|unterstützer(?:in)?|mitglied)\s*:|ny\s+(?:prenumerant|följare|medlem)\s*:|absence\s+(?:notice|report)\s*:|abwesenheitsmeldung\s*:|frånvaroanmälan\s*:|(?:neues|ein)\s+match\s+mit|ny\s+match\s+med|(?:merged|reverted)\s+by|gemergt\s+von|(?:rufbereitschaft|bereitschaft|jourhavande|jour)\s*:|schichttausch\s+mit|passbyte\s+med|eskaliert\s+an|eskalerat\s+till|calendar\s+of|kalender\s+(?:von|för)|review\s+from|bewertung\s+von|recommendation\s+from|empfehlung\s+von|you\s+owe|du\s+schuldest|du\s+är\s+skyldig|settle\s+up\s+with|zugestellt\s+an|levererat\s+till|levererad\s+till|signed\s+for\s+by|unterschrieben\s+von|kvitterat\s+av|call\s+ended\s+with|anruf\s+beendet\s+mit|samtal\s+(?:avslutat|avslutades)\s+med|missed\s+(?:video\s+|voice\s+)?call\s+from|verpasster\s+(?:video)?anruf\s+von|missat\s+(?:video)?samtal\s+från|önskelista\s+(?:för|till)|ønskeliste\s+(?:for|til)|julklapp(?:ar)?\s+(?:till|åt|för)|julegave(?:r)?\s+til|weihnachtsgeschenk(?:e)?\s+für|christmas\s+(?:gift|present)s?\s+for|secret\s+santa\s*(?:[:–—-]|for)|wichteln\s*:|wichtel(?:geschenk)?\s+für|waiting\s+for\s+(?:the\s+)?host|warten\s+auf\s+(?:den\s+|die\s+)?(?:host|gastgeber(?:in)?)|väntar\s+på\s+(?:värden|mötesvärden)|(?:prescription|refill|order)\s+(?:is\s+)?ready\s+for|(?:appointment|termin|tid)\s*(?:reminder|erinnerung|påminnelse)\s*:|(?:baby|wedding|gift)\s+registry\s+for|(?:baby|hochzeits)liste\s+(?:von|für)|vänförfrågan\s+från|venneforespørsel\s+fra|venneanmodning\s+fra|demande\s+d[\'’]ami\s+de|solicitud\s+de\s+amistad\s+de|richiesta\s+di\s+amicizia\s+da|vriendschapsverzoek\s+van|rechnung\s+an|hosted\s+by|värd\s*:|gastgeber(?:in)?\s*:|"
    r"happy\s+birthday,?|grattis\s+på\s+födelsedagen,?|alles\s+gute\s+zum\s+geburtstag,?|joyeux\s+anniversaire,?|"
    r"happy\s+(?:\d{1,2}(?:st|nd|rd|th)\s+)?(?:work\s+|wedding\s+)?anniversary,?|"
    r"feliz\s+cumpleaños,?|welcome\s+aboard,?|herzlich\s+willkommen,?|bienvenue,?|bienvenid[oa],?|"
    r"say\s+(?:hi|hello)\s+to|shout-?out\s+to|kudos\s+to|big\s+thanks\s+to|"
    r"organi[sz]er\s*:|arrangör\s*:|organisatör\s*:|organisateur\s*:|organizador[a]?\s*:|veranstalter(?:in)?\s*:|"
    r"teilnehmer(?:in)?\s*:|participantes?\s*:|participant\s*:|"
    r"appointment\s+with|booking\s+(?:confirmed\s+)?with|"
    # Booking pages: "Schedule time with …", "Office Hours with …", "Termin buchen bei …", "Discovery Call - …".
    r"schedule\s+(?:time|a\s+(?:call|meeting))\s+with|office\s+hours\s+with|termin\s+(?:buchen|vereinbaren)\s+(?:bei|mit)|"
    r"(?:intro|discovery|demo|sales|onboarding|strategy|consultation)\s+call\s*[-–—:]|(?:bokad\s+)?tid\s+hos|besök\s+hos|termin\s+bei|"
    r"cita\s+con|appuntamento\s+con|afspraak\s+met|"
    r"melding\s+fra|besked\s+fra|beskjed\s+fra|viesti\s+henkilöltä|e-?post\s+fra|"
    r"people\s+you\s+may\s+know:?|personer\s+du\s+kanske\s+känner:?|"
    r"reported\s+by:?|opened\s+by|raised\s+by|inlämnad\s+av|rapporterad\s+av|anmäld\s+av|gemeldet\s+von|"
    r"(?:refund|support|access|feature|leave|time\s+off)\s+request\s+from|"
    r"(?:senast\s+)?ändrad\s+av|skapad\s+av|godkänd\s+av|delad\s+av|uppladdad\s+av|"
    r"(?:zuletzt\s+)?bearbeitet\s+von|erstellt\s+von|geändert\s+von|genehmigt\s+von|"
    r"modifié\s+par|créé\s+par|approuvé\s+par|modificado\s+por|creado\s+por|aprobado\s+por|"
    r"delivered\s+to|deliver\s+to|ship\s+to|shipping\s+to|billing\s+name|cardholder|card\s+holder|name\s+on\s+card|"
    r"payment\s+to|payment\s+from|you\s+paid|transfer\s+to|transfer\s+from|your\s+driver|your\s+courier|your\s+dasher|"
    r"leverans\s+till|levereras\s+till|swish\s+till|swish\s+från|överföring\s+till|överföring\s+från|"
    r"betalning\s+till|betalning\s+från|kortinnehavare|din\s+förare|ditt\s+bud|"
    # Signing, legal, account and event roles, written as labelled fields.
    r"signed(?:\s+by)?\s*:|signatory\s*:|unterschrift\s*:|unterzeichner(?:in)?\s*:|underskrift\s*:|undertecknad\s*:|witness\s*:|beneficiary\s*:|account\s+holder\s*:|policy\s*holder\s*:|"
    r"next\s+of\s+kin\s*:|landlord\s*:|landlady\s*:|mentor\s*:|mentee\s*:|buddy\s*:|moderator\s*:|presenter\s*:|"
    r"facilitator\s*:|note\s*taker\s*:|scribe\s*:|nominee\s*:|undertecknad\s*:|vittne\s*:|"
    r"förmånstagare\s*:|kontoinnehavare\s*:|försäkringstagare\s*:|närmast\s+anhörig\s*:|anhörig\s*:|hyresvärd\s*:|"
    r"fadder\s*:|mötesledare\s*:|presentatör\s*:|sekreterare\s*:|justerare\s*:|unterzeichnet\s*:|zeuge\s*:|zeugin\s*:|"
    r"begünstigte[rn]?\s*:|kontoinhaber(?:in)?\s*:|versicherungsnehmer(?:in)?\s*:|vermieter(?:in)?\s*:|"
    r"referent(?:in)?\s*:|protokollführer(?:in)?\s*:|témoin\s*:|bénéficiaire\s*:|titulaire\s*:|testigo\s*:|"
    r"beneficiario\s*:|titular\s*:|payee\s*:|betalningsmottagare\s*:|zahlungsempfänger(?:in)?\s*:|"
    r"fordonsägare\s*:|(?:fahrzeug)?halter(?:in)?\s*:|registered\s+keeper\s*:|"
    # Romance, Dutch, Polish and Turkish record labels: "Paciente: …", "Locataire : …", "Klant: …", "Müşteri: …".
    r"(?:cliente|client[eë]|klant|klientka|müşteri|paciente|paziente|patiënt|pacjent(?:ka)?|hasta|"
    r"inquilin[oa]|locataire|huurder|najemca|lokator(?:ka)?|kiracı|destinataire|destinatari[oa]|odbiorca|alıcı|"
    r"expéditeur|expéditrice|remitente|mittente|nadawca|gönderen|afzender|assicurat[oa]|asegurad[oa]|assurée?|"
    r"verzekerde|ubezpieczon[ya]|sigortalı|alun[oa]|studente|élève|leerling|uczeń|uczennica|öğrenci|"
    # Mail headers in Turkish, Polish, Czech, Hungarian, Finnish and Dutch: "Kimden: …", "Od: …", "Feladó: …".
    r"kime|kimden|feladó|címzett|lähettäjä|vastaanottaja|ontvanger)\s*:|(?<![^\n])(?:od|do)\s*:|"
    r"klient\s*:|pat\.\s*:|(?:hiring\s+)?manager\s*:|employee\s*:|guest\s*:|tenant\s*:|passenger\s*:|interviewer\s*:|recruiter\s*:|"
    r"handläggare\s*:|ansvarig\s*:|beställare\s*:|vårdnadshavare\s*:|förälder\s*:|läkare\s*:|"
    # Parties and counsel in legal matters: "Plaintiff: Ylvi Brennecke", "Dödsbo efter Quirin Habermehl".
    r"(?:plaintiff|defendant|claimant|respondent|appellant|kärande|svarande|klagande|kläger|klägerin|beklagte|"
    r"beklagter|lawyer|attorney|advokat|ombud|anwalt|anwältin|rechtsanwalt|rechtsanwältin|avocat|avocate|"
    r"abogado|abogada|solicitor|counsel)\s*:|"
    r"estate\s+of\s+the\s+late|dödsbo\s+efter|nachlass\s+von|power\s+of\s+attorney\s+for|fullmakt\s+för|"
    r"vollmacht\s+für|(?:last\s+)?will\s+of|"
    # School roles and family links: "Teacher: Ylvi Brennecke", "Förälder till Quirin Habermehl".
    r"(?:teacher|lärare|lärarinna|klassföreståndare|lehrer|lehrerin|klassenlehrer|klassenlehrerin|professeur|"
    r"profesor|profesora|tutor|handledare|schüler|schülerin|pupil|élève|alumno|alumna)\s*:|"
    r"(?:parent|mother|father|guardian)\s+of|(?:förälder|mamma|pappa|vårdnadshavare)\s+(?:till|för)|"
    r"(?:mutter|vater|elternteil)\s+von|"
    # Care providers: "Therapist: Ylvi Brennecke", "Tandläkare: …", "Physio - …", "Prescribed by …".
    r"(?:therapist|behandlare|tandläkare|dentist|zahnarzt|zahnärztin|physio(?:therapist)?|fysioterapeut|"
    r"sjukgymnast|psykolog|psychologist|psychologe|psychologin|psykoterapeut|psychotherapist|doctor|physician|"
    r"arzt|ärztin|médecin|médico|nurse|sjuksköterska|pflegekraft|midwife|barnmorska|förskrivare|prescriber|"
    r"husläkare|hausarzt|hausärztin|gp|counsellor|counselor|kurator)\s*(?::|[-–—](?=\s))|"
    r"(?:session|appointment|tid|termin)\s+(?:with|hos|med|bei)\s+(?:therapist|psykolog|psychologist|dentist|"
    r"tandläkare|physio|läkare|doctor|arzt|ärztin)|prescribed\s+by|förskriven\s+av|verordnet\s+von|"
    r"ansprechpartner(?:in)?\s*:|sachbearbeiter(?:in)?\s*:|interlocut(?:eur|rice)\s*:|contact\s+person\s*:|"
    r"chef\s*:|anställd\s*:|hyresgäst\s*:|mieter(?:in)?\s*:|vermieter(?:in)?\s*:|hyresvärd\s*:|landlord\s*:|debtor\s*:|gäldenär\s*:|schuldner(?:in)?\s*:|creditor\s*:|borgenär\s*:|gläubiger(?:in)?\s*:|guarantor\s*:|borgensman\s*:|bürge\s*:|resenär\s*:|rekryterare\s*:|närmaste\s+chef\s*:|"
    # Approvers: "Approver: Quirin Habermehl", "Godkännare: …".
    r"(?:edit\s+contact|redigera\s+kontakt|kontakt\s+bearbeiten|kontaktkarte|contact\s+card|voicemail|röstbrevlåda|mailbox)\s*[-–—:]|"
    r"(?:people\s*&\s*pets|personer)\s*[-–—:]|"
    r"(?:memories|minnen|erinnerungen)\s+(?:with|med|mit)|"
    r"passagerare\s*:|reisende[rn]?\s*:|fahrgast\s*:|gast\s*:|biljett\s+(?:för|till)|fahrkarte\s+für|"
    r"(?<=[\"”»]\s)(?:by|av|von)|"
    r"säljare\s*:|köpare\s*:|verkäufer(?:in)?\s*:|käufer(?:in)?\s*:|seller\s*:|buyer\s*:|vendeur\s*:|acheteur\s*:|"
    r"meddelande\s+från|nachricht\s+von|annons\s+av|anzeige\s+von|listing\s+by|annonce\s+de|"
    r"bäste|bästa|klient(?:in)?\s*:|mandant(?:in)?\s*:|besprechungsraum\s+von|meetingraum\s+von|"
    r"approver\s*:|kalas\s+(?:för|till)|barnkalas\s+(?:för|hos)|playdate\s+(?:with|med)|lekträff\s+(?:med|hos)|rdv\s+avec|coaching\s+(?:with|med|mit)|(?:lesson|workout)\s+with|gäst\s*:|speaker\s*:|case\s+officer\s*:|caseworker\s*:|verantwortlich(?:e|er)?\s*:|projektledare\s*:|projektleiter(?:in)?\s*:|project\s+(?:manager|lead)\s*:|supervisor\s*:|godkännare\s*:|attestant\s*:|genehmiger(?:in)?\s*:|"
    r"ticket\s+#?\d+\s+from|application\s+from|new\s+application\s*:|referred\s+by|booked\s+by|reports\s+to|"
    r"ansökan\s+från|bokad\s+av|rapporterar\s+till|"
    r"forwarded\s+by|(?:sent\s+)?on\s+behalf\s+of|delegated\s+to|escalated\s+to|handed\s+over\s+to|reach\s+out\s+to|"
    r"farewell\s+to|in\s+memory\s+of|vidarebefordrat\s+av|på\s+uppdrag\s+av|eskalerad\s+till|"
    r"shared\s+with|seen\s+by|viewed\s+by|liked\s+by|you\s+and|du\s+och|"
    r"läst\s+av|sett\s+av|delad\s+med|gesehen\s+von|gelesen\s+von|vu\s+par|visto\s+por|"
    # A meal or fika then a dash or colon: "Lunch – Quirin Habermehl"; "Lunch Menu Today" is not a cue.
    r"(?:lunch|fika|coffee|dinner|middag|frukost|breakfast|catch[-\s]?up)\s*[–—:]|catch[-\s]?up\s+-(?=\s)|"
    # More meals and visits: "Drinks with …", "Lunch w/ …", "Mittagessen mit …", "Middag hos …".
    r"drinks\s+with|breakfast\s+with|brunch\s+with|walk\s+with|"
    r"(?:lunch|coffee|dinner|drinks|breakfast|brunch|call|sync|meeting|1:1|catch-?up|chat)\s+w/|"
    # Shorthand meetings: "mtg w/ Ylvi Brennecke", "TC with Quirin Habermehl", "Telko mit …", "Möte m. …", "f/u with …".
    r"(?:mtg|mtng|tc|telco|telko|f/u)\s+(?:w/|w\.?(?=\s)|with|mit|med|m\.)|(?:möte|mtg|termin|treffen|samtal|telefonat)\s+m\.|"
    r"(?:lunch|coffee|dinner|drinks|breakfast|brunch|call|sync|meeting|1:1|catch-?up|chat)\s+w\.?(?=\s)|"
    r"mittagessen\s+mit|abendessen\s+mit|frühstück\s+mit|kaffee\s+mit|essen\s+mit|"
    r"middag\s+hos|lunch\s+hos|fika\s+hos|abendessen\s+bei|essen\s+bei|dîner\s+(?:avec|chez)|déjeuner\s+avec|"
    r"møte\s+med|møde\s+med|samtale\s+med|opkald\s+fra|anrop\s+fra|ubesvaret\s+opkald\s+fra|tapt\s+anrop\s+fra|"
    r"tapaaminen\s*:|palaveri\s*:|puhelu\s*:|puhelu\s+käyttäjältä|vastaamaton\s+puhelu\s*:|"
    r"talked\s+(?:to|with)|spoke\s+(?:to|with)|speaking\s+with|waiting\s+(?:on|for)|blocked\s+by|"
    r"follow\s+up\s+with|following\s+up\s+with|pratade\s+med|prata\s+med|väntar\s+på|följ\s+upp\s+med|"
    r"sprach\s+mit|gesprochen\s+mit|parlé\s+avec|hablé\s+con|parlato\s+con|"
    r"direct\s+message\s+with|dm\s*:|conversation\s+with|konversation\s+med|thread\s+with|huddle\s+with|"
    r"screen\s+share\s+from|recording\s+of|inspelning\s+av|group\s+chat\s+with|gruppchatt\s+med|"
    r"meeting\s+notes|notes\s+(?:on|from)|feedback\s+(?:for|on|from)|reference\s+check|mötesanteckningar|feedback\s+till|"
    r"congratulate|happy\s+birthday,?|grattis(?:\s+på\s+födelsedagen)?,?|"
    r"message\s+from|email\s+from|mail\s+from|reply\s+to|cc|bcc|attendee|assigned\s+to|assignee|dm\s+with|"
    r"(?:sticky\s+)?note\s+(?:from|by)|anteckning\s+från|notiz\s+von|comment\s+by|kommentar\s+av|birthday\s*:|födelsedag\s*:|geburtstag\s*:|anniversaire\s*:|cumpleaños\s*:|"
    r"geburtstag\s+von|cumpleaños\s+de|anniversaire\s+de|compleanno\s+di|aniversário\s+(?:de|da|do)|urodziny\s+|bursdag\s+(?:til\s+)?|fødselsdag\s+(?:til\s+)?|almoço\s+com|jantar\s+com|café\s+com|obiad\s+z|kolacja\s+z|verjaardag\s+(?:van\s+)?|mariage\s+de|boda\s+de|matrimonio\s+di|bruiloft\s+(?:van\s+)?|frånvarande\s*:|abwesend\s*:|abwesenheit\s*:|"
    r"(?:wedding|funeral|memorial(?:\s+service)?|bröllop|begravning|hochzeit|beerdigung)\s+(?:of|for|för|av|von)|"
    r"in\s+loving\s+memory\s+of|till\s+minne\s+av|minnesstund\s+för|"
    r"(?:baby\s+shower|farewell\s+(?:party|lunch|drinks)|retirement\s+party|leaving\s+(?:party|drinks|do)|"
    r"going-away\s+party|send-off|avtackning|avskedsfest|abschiedsfeier)\s+(?:for|of|för|av|till|für)|"
    r"(?:package|parcel|delivery|shipment|paket|försändelse)\s+(?:for|till|för|für)|"
    r"(?:gift|present|presents|gifts|geschenk|cadeau|regalo)\s+(?:for|to|till|för|für|pour|para)|"
    r"(?:delivery|leverans|lieferung|livraison|entrega)\s+(?:to|till|an|à|a)|"
    r"(?:reservation|booking|table|bokning|bordsbokning|reservierung|buchung|réservation|reserva|"
    r"(?:flight|train|plane)\s+tickets?|e-?tickets?|boarding\s+pass(?:es)?|flugticket|fahrkarte|tågbiljett(?:er)?|flygbiljett(?:er)?)(?:\s+confirmed)?\s+(?:for|för|für|pour|para)|"
    r"booking\s+confirmed\s+for|ticket\s*holder\s*:|(?:guest|passenger|traveller|traveler|holder|customer|"
    r"cardholder|recipient)\s+name\s*:|gästnamn\s*:|resenärens\s+namn\s*:|"
    r"voice\s+(?:memo|message|note)\s+from|röst(?:memo|meddelande)\s+från|sprachnachricht\s+von|mensaje\s+de\s+voz\s+de|"
    r"vergadering\s+met|gesprek\s+met|overleg\s+met|(?:gemiste\s+)?oproep\s+van|bericht\s+van|e-?mail\s+van|"
    r"incontro\s+con|riunione\s+con|chiamata(?:\s+persa)?\s+da|messaggio\s+da|e-?mail\s+da|"
    r"rozmowa\s+z|(?:nieodebrane\s+)?połączenie\s+od|wiadomość\s+od|"
    r"reunião\s+com|conversa\s+com|chamada(?:\s+perdida)?\s+de|mensagem\s+de|"
    r"(?:re)?assigned\s+(?:this|the)\s+(?:issue|task|ticket|card|item)\s+to|comment\s+from|kommentar\s+från|kommentar\s+von|commentaire\s+de|comentario\s+de|reviewers?\s*:|requested\s+reviewers?\s*:|granskare\s*:|prüfer(?:in)?\s*:|relecteur\s*:|revisor(?:a)?\s*:|"
    r"owner|contact|kontakt\s*:|kontaktperson|ansprechpartner(?:in)?|contact\s+person|dear|hi|hello|hej|hejsan|kära|käre|hallå|tjena|hei|hallo|liebe|lieber|bonjour|hola|querid[oa]|estimad[oa]|sayın|kedves|tisztelt|szia|dobrý\s+den|szanown[ya]|vážen[ýá]|möte\s+med|samtal\s+med|ring|ringa|"
    r"skickat\s+av|tilldelad|mottagare|avsändare|patient|c/o|care\s+of|attn\.?|"
    r"einladung\s+von|inbjudan\s+från|invitation\s+from|invitation\s+de\s+la\s+part\s+de|"
    r"(?:sach)?bearbeiter(?:in)?\s*:|zuständig(?:e|er)?\s*:|zugewiesen\s+an|tilldelad\s+till|tilldelat\s+till|"
    r"(?:vipps|mobilepay)\s+(?:til|fra)|(?:fått|received|erhalten)\s+(?:[$€£]\s?[\d.,]+|[\d.,]+\s*(?:kr|sek|nok|dkk|€|eur|\$|usd|£|gbp))\s+(?:från|fra|from|von)|"
    r"elternbrief\s+für|erziehungsberechtigte[rn]?\s*:|sorgeberechtigte[rn]?\s*:|"
    r"reservierung\s+(?:auf|für)(?:\s+(?:den\s+namen|name))?|(?:paket|sendung|päckchen)\s+(?:an|für)|"
    r"(?:dein|deine|ihr|ihre)\s+(?:fahrer(?:in)?|gastgeber(?:in)?|kurier(?:in)?)|din\s+(?:värd|värdinna|chaufför|kurir)|your\s+(?:host|courier)|your\s+(?:personal\s+)?(?:care\s?giver|carer|midwife|(?:baby|dog|pet|house|cat)?\s?sitter|nanny|dog\s+walker|(?:tour\s+)?guide|trainer|tutor|coach|therapist|counsell?or|agent|recruiter|advisor|adviser|account\s+manager|case\s?worker|instructor|mentor|physio(?:therapist)?)|(?:dein|deine|ihr|ihre)\s+(?:reiseleiter(?:in)?|guide|trainer(?:in)?|berater(?:in)?|coach|therapeut(?:in)?|nachhilfelehrer(?:in)?|vermieter(?:in)?|kundenbetreuer(?:in)?|makler(?:in)?)|din\s+(?:guide|reseledare|tränare|coach|handläggare|rådgivare|terapeut|hyresvärd|mäklare|handledare)|"
    r"zoom-meeting\s+von|(?:zoom\s+meeting|personal\s+meeting\s+room)\s+of|(?:video)?anruf\s+mit|telefonat\s+mit|"
    r"besök\s+av|besuch\s+von|(?:zu\s+)?besuch\s+bei|visite\s+chez|visit\s+with|kaffee\s+bei|"
    r"anfrage\s+von|förfrågan\s+från|(?:inquiry|enquiry)\s+from|kunde\s*:|kundin\s*:|rückruf\s+an|rückrufbitte\s*:?|"
    r"återkoppling\s+till|återkoppla\s+till|"
    r"e-?mail\s+von|nouveau\s+message\s+de|nuevo\s+mensaje\s+de|nachricht\s+an|meddelande\s+till|antwort\s+an|"
    r"svar\s+till|weiterleiten\s+an|vidarebefordra\s+till|entwurf\s+an|utkast\s+till|"
    r"taufe\s+von|begräbnis\s+von|beerdigung\s+von|begravning\s+för|trauerfeier\s+für|"
    r"familie|familjen|famille|familia|fam\.|"
    r"recording\s+by|recorded\s+by|aufnahme\s+von|inspelning\s+(?:av|från)|"
    r"(?:bestellung|beställning|gutschein|presentkort|geschenkkarte|gift\s+card|voucher)\s+(?:für|för|for|till|to)|order\s+for|versand\s+an|gutschrift\s+von|reservation\s+under|passagier(?:in)?\s*:|reisende[r]?\s*:|spende\s+von|donation\s+from|mitglied\s*:|member\s*:|(?:verpasster|entgangener)\s+anruf\s*:|missed\s+call\s*:|missat\s+samtal\s*:|(?:whatsapp|signal|teams|facetime)-?anruf|rückruf\s+(?:bei|an)|direct\s+message\s*[-–—:]|krank\s*:|sjuk\s*:|entschuldigung\s+für|klage\s+gegen|mahnung\s+an|gegner(?:in)?\s*:|gegenseite\s*:|motpart\s*:|beileid\s+an|kondolenz\s+(?:an|für)|patenschaft\s+für|gratulation\s+an|glückw(?:unsch|ünsche)\s+an|(?:einweihung(?:sfeier)?|housewarming)\s+(?:bei|at|hos)|till\s*:|gesendet\s+von|skickat\s+från|sent\s+from|(?:lunch|bellen|koffie|etentje)\s+met|(?:appel|dîner|café)\s+avec|(?:almuerzo|cena|café)\s+con|(?:faktura|regning|bestilling|pakke)\s+til|(?:invitasjon|invitation|innbydelse|indbydelse)\s+fra|(?:lunsj|lunch|frokost|middag|kaffe|trening|træning)\s+med|(?:job\s+)?application\s*:|application\s+from|bewerbung\s*:|bewerbung\s+von|ansökan\s*:|ansökan\s+från|(?:in\s+)?vertretung(?:\s+(?:für|von))?|stellvertretung|vikarie\s+för|cover\s+for|übergabe\s+von|nachfolge(?:r(?:in)?)?|efterträdare|i\.\s?v\.|i\.\s?a\.|gez\.|ppa\.|p\.\s?p\.|mfg|(?:meeting|call|lunch|sync|jour\s+fixe|abstimmung|catch-?up|check-?in|standup|stand-up|kick-?off|dinner|frühstück|brunch)\s+(?:mit|med)|(?:training|träning|lauf|löpning)\s+(?:mit|med)|(?:your\s+)?(?:trip|ride|journey|fahrt|resa|tur)\s+(?:with|mit|med)|(?:padel|tennis|golf|squash|badminton)\s+(?:mit|med|with)|(?:personal\s+)?trainer(?:in)?\s*:|tränare\s*:|coach\s*:|betreuer(?:in)?\s*:|doktorvater|doktormutter|tutor(?:in)?\s*:|"
    r"besichtigung\s+mit|visning\s+med|(?:viewing|showing)\s+with|übergabe\s+an|(?:wohnungs)?übergabe\s+mit|tid\s+med|"
    r"(?:hochzeit|geburtstag|geburtstagsfeier|abschied|abschiedsfeier|abholung|verabschiedung)\s+von|"
    r"(?:bröllop|födelsedagskalas|kalas|avtackning|hämtning)\s+(?:för|av)|(?:wedding|farewell|pick\s*up|pickup)\s+(?:of|for)|"
    r"(?:liefer|rechnungs)adresse\s*:|(?:leverans|fakturerings)adress\s*:|(?:shipping|delivery|billing)\s+address\s*:|"
    r"automatische\s+antwort|automatic\s+reply|auto-?reply|autosvar|abwesenheitsnotiz|"
    r"student|elev|pupil|applicant|sökande|trainee|praktikant|barn\s*:|child\s*:|child['’]s\s+name\s*:|barnets\s+namn\s*:|"
    r"reporter|lead|interview|interviewing|candidate|1:1|one-on-one|kandidat\s*:|bewerber(?:in)?\s*:|candidat(?:e)?\s*:|"
    r"antragsteller(?:in)?\s*:|demandeur\s*:|solicitante\s*:|"
    r"wife|husband|daughter|son|mother|father|colleague|"
    r"farmor|farfar|mormor|morfar|moster|faster|morbror|farbror|kusin|syster|bror|mamma|pappa|sambo|dotter|"
    r"svärmor|svärfar|bestemor|bestefar|oma|opa|tante|onkel|"
    r"dotter|son|mor|mamma|far|pappa|make|maka|sambo|kollega|anhörig"
)
# Messaging verbs ("Ping Björn", "text Sara"). Weaker than STRONG_CUES: written in
# lower or sentence case (not "TEXT COLLATE NOCASE"), and the next word must be
# a listed given name or surname -- never two unlisted name-shaped words.
_MESSAGE_CUE_RE = re.compile(
    r"(?:^|(?<=[\s:(\[\-–—|·,\"'`*_{=«»„“”‘’]))(?:[Pp]ing|[Pp]inga|DM|dm|[Ss]ms|SMS|[Tt]ext|[Rr]emind|[Aa]sk|[Tt]ell|"
    r"[Tt]hanks|[Tt]hank|[Tt]ack|[Ff]råga|[Pp]åminn|w/|W/|"
    # Mail sign-offs, usually followed by a comma or a line break: "Mvh, Lotta".
    r"[Mm]vh|MVH|[Hh]älsningar|[Hh]ilsen|[Rr]egards|[Kk]ind\s+regards|[Bb]est\s+regards|[Bb]est|[Cc]heers|BR|"
    r"[Tt]erveisin|[Gg]rüße|[Gg]ruß|[Cc]ordialement|[Ss]aludos|[Gg]roetjes|VG|MfG|"
    # Casual greetings before a listed name: "Servus Anna", "Moin Erik", "Tjenare Lars".
    r"[Mm]oin|[Ss]ervus|[Gg]rüezi|[Tt]jenare|[Mm]orning)\s*[:,]?\s*$"
)
# A signature line: "— Johanna" on its own line, with a listed given name.
_DASH_SIGNATURE_RE = re.compile(
    r"(?P<lead>(?:^|\n)[ \t]*[—–-]{1,2}[ \t]*)(?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿ]+)(?=[ \t]*(?:\n|$))")
# Account handles after a person cue: "Assignee: dmitri.ivanov", "Owner = priya.k",
# "PR by olle-svensson". The first part must be a listed given name and the
# second a listed surname or an initial.
# Chat and meeting presence lines: "Femi Adeyemi joined the meeting", "Ngozi
# left the channel", "Anna Berg reagerade". The name must be a listed given name
# or surname, or two or three name-shaped words ("Sales Team joined" is vocabulary).
# A bare "Name:" field is also used for projects, branches and files, so it only
# counts before an unambiguous listed given name ("Name: Tove Lindahl", not
# "Name: Main Branch" or "Name: Rose Garden").
_NAME_FIELD_RE = re.compile(
    r"(?<![\w-])(?P<label>(?i:name|namn|nome|nombre|nom)\s*[:=]\s*)"
    r"(?P<first>[A-ZÅÄÖÆØÉ][\w'’-]+)(?: (?P<last>[A-ZÅÄÖÆØÉ][\w'’-]+))?(?![\w'’-])"
)
_PRESENCE_LEAD_WORDS = frozenset({"today", "yesterday", "tomorrow", "now", "just", "also", "idag", "igår", "nu", "heute"})
_PRESENCE_RE = re.compile(
    r"(?:^|(?<=[\s:(\[\-–—|·,>]))(?P<name>[A-ZÅÄÖÆØÉ][\w'’-]+(?: [A-ZÅÄÖÆØÉ][\w'’-]+){0,3})"
    r"(?= (?:has |was |is |have )?(?:joined|left|rejoined|added (?:you|\w+ to)|removed|is typing|are typing|reacted|"
    r"invited you|mentioned you|replied|commented|accepted|declined|tentatively accepted|"
    r"(?:started |stopped )?presenting|raised (?:their|a|his|her) hand|lowered (?:their|his|her) hand|"
    r"shared (?:a|the|their|his|her) (?:screen|file|link|document)|"
    r"anslöt|lämnade|gick med|har anslutit|har lämnat|reagerade|svarade|kommenterade|tackade (?:ja|nej)|"
    r"ist beigetreten|hat (?:den|die|das) \w+ verlassen|a rejoint|a quitté)\b)"
)
_HANDLE_AFTER_CUE_RE = re.compile(
    r"(?P<cue>(?i:(?<![\w-])(?:assignee|assigned\s+to|owner|reviewer|author|approver|requester|reporter|by|from|cc|to)(?:\s*[:=]\s*|\s+)))"
    r"(?P<first>[a-z]{2,})(?P<sep>[._-])(?P<second>[a-z]{1,})(?![\w@.-])")
# "Assigned to: mkowalski", "Reviewer: jsmith": an initial and a listed
# surname of five or more letters as one sign-in name after a role label with a colon.
_INITIAL_SURNAME_HANDLE_RE = re.compile(
    r"(?P<cue>(?i:(?<![\w-])(?:assignee|assigned\s+to|owner|reviewer|author|approver|requester|reporter|"
    r"handl[äa]ggare|tilldelad)\s*[:=]\s*@?))"
    r"(?P<handle>(?P<initial>[a-z])(?P<surname>[a-z]{5,}))(?![\w@.-])")
# Weak cues: common prepositions; the next word must already be a listed name.
WEAK_CUES = (
    r"from|for|to|with|by|about|re|regarding|per|"
    r"från|för|till|med|av|hos|om|åt|inför|angående|"
    # Swedish to-do verbs: "Hämta Anna på förskolan", "Träffa Erik Berg"; listed names only.
    r"hämta|träffa|mejla|maila|skjutsa|pick\s+up|abholen|skype|whatsapp|uncle|aunt|auntie|"
    # English to-do verbs: "Email Anna Lindqvist", "Ask Erik about budget", "Intro Anna to Erik".
    r"email|e-mail|thank|intro|introduce|ask|(?:fundraiser|spendenaktion|insamling|cagnotte|recaudación)\s+(?:for|für|för|pour|para)|location\s+of|standort\s+von|playlist\s+by|wiedergabeliste\s+von|spellista\s+av|made\s+for|(?:photos|pictures|profile)\s+of|pay|thinking\s+of|prayers\s+for|(?:fußball|fussball|tennis|schwimm)training\s+mit|betreuung\s+für|rezept\s+für|recept\s+för|test\s+results\s+for|party\s+for|(?:konsert|konzert|concert)\s+(?:med|mit|with)|grillen\s+bei|grillfest\s+hos|visit|stay\s+with|sleepover\s+(?:at|with|hos)|(?:dinner|party)\s+at|(?:fest|middag|kalas)\s+hos|(?:party|abendessen|feier)\s+bei|message\s+de|mensaje\s+de|messaggio\s+da|bericht\s+van|fotos\s+von|bilder\s+(?:på|von|av)|"
    # Funerals and baptisms: "Begravning Anna Lindqvist", "Beerdigung Thomas Schneider"; listed names only.
    r"begräbnis|beerdigung|begravning|trauerfeier|taufe|dop|"
    # Leave: "Urlaub Thomas Schneider", "Semester Anna Lindqvist"; listed names only.
    r"urlaub|semester|vacation|ledighet|föräldraledighet|elternzeit|(?:e-?)?rezept\s+für|(?:e-?)?recept\s+för|prescription\s+for|"
    r"(?:flug|flyg|flight|hotel|hotell|bahnticket|zugticket|tågbiljett|reise|resa)\s+(?:für|för|for)|"
    r"hochzeit|bröllop|wedding|abschied|avtackning|farewell|abholung|hämtning|geburtstagsfeier|födelsedagskalas|kalas|studentfest|studentmottagning|graduation|"
    r"masterarbeit|bachelorarbeit|diplomarbeit|examensarbete|kandidatuppsats|magisteruppsats|thesis|klausur|tentamen|nachhilfe|läxhjälp|"
    r"impfung|impftermin|vaccination|vaccinering|mrt|kinderarzt|kinderärztin|barnläkare|frauenarzt|frauenärztin|gynekolog|hausarzt|hausärztin|zahnarzt|zahnärztin|kieferorthopäde|kieferorthopädin|augenarzt|augenärztin|hautarzt|hautärztin|orthopäde|orthopädin|psychiater|psychiaterin|neurologe|neurologin|kardiologe|kardiologin|tandläkare|barnmorska|hebamme|dentist|ultraschall|"
    r"faktura\s+från|rechnung\s+von|invoice\s+from|kvitto\s+från|quittung\s+von|receipt\s+from|rückruf"
)
# An en or em dash after the cue counts like a colon: "Interview – Ylvi Brennecke – Backend".
# Quotes and markup may open a captured title: '"Meeting with …"', "*Call with …*",
# '{"title": "Chat with …"}'.
# Long cue and document alternations are tried branch by branch at every word
# start. Grouping the branches by their possible first character behind a
# one-character lookahead lets the engine skip whole groups at once, without
# changing which branches can match. Branches whose first character cannot be
# read off safely keep their original form at the end.
_REGEX_SPECIAL = set("\\()[]|.?*+^${}")


def _split_alternation(alt: str) -> list[str]:
    out, cur, depth, cls, i = [], [], 0, False, 0
    while i < len(alt):
        ch = alt[i]
        if ch == "\\":
            cur.append(alt[i:i + 2])
            i += 2
            continue
        if cls:
            cls = ch != "]"
        elif ch == "[":
            cls = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "|" and depth == 0:
            out.append("".join(cur))
            cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1
    out.append("".join(cur))
    return out


def _first_chars(branch: str) -> set[str] | None:
    if not branch:
        return None
    ch = branch[0]
    if ch not in _REGEX_SPECIAL and not ch.isspace():
        if branch[1:2] in ("?", "*", "{"):
            return None
        return {ch.lower()}
    if not branch.startswith("(?:"):
        return None
    depth, i = 0, 0
    while i < len(branch):
        c = branch[i]
        if c == "\\":
            i += 2
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                break
        i += 1
    inner, rest = branch[3:i], branch[i + 1:]
    chars: set[str] = set()
    for sub in _split_alternation(inner):
        first = _first_chars(sub)
        if first is None:
            return None
        chars |= first
    if rest[:1] == "?":
        tail = _first_chars(rest[1:])
        return None if tail is None else chars | tail
    if rest[:1] in ("*", "+", "{"):
        return None
    return chars


def _grouped_alternation(alt: str) -> str:
    buckets: dict[str, list[str]] = {}
    rest: list[str] = []
    for branch in _split_alternation(alt):
        first = _first_chars(branch)
        if first is None:
            rest.append(branch)
            continue
        for ch in sorted(first):
            buckets.setdefault(ch, []).append(branch)
    groups = []
    for ch, branches in buckets.items():
        cls = "".join(sorted({re.escape(ch), re.escape(ch.upper())})) if len(ch.upper()) == 1 else re.escape(ch)
        groups.append(f"(?=[{cls}])(?:{'|'.join(branches)})")
    return "|".join(groups + rest)


# "Merge with Main", "Compare with Head": a git branch or ref, not the surname Main.
_GIT_BRANCH_RE = re.compile(
    r"(?i:\b(?:merge[ds]?|merging|compare|comparing|sync(?:ed|ing)?|diff|rebase[ds]?|rebasing|pull(?:ed|ing)?|"
    r"push(?:ed|ing)?|update[ds]?|updating|branch(?:ed)?|checkout|cherry-pick(?:ed)?|reset)\s+"
    r"(?:with|into|from|onto|against|off|to)\s+(?:the\s+)?)(Main|Head|HEAD|Master)\b"
)
# "Train to Lourdes", "Flight to Sofia": a city that is also a given name, read
# as a place only right after a travel word ("Meeting with Sofia" is a person).
_DESTINATION_RE = re.compile(
    r"(?i:\b(?:trip|flight|flights|train|ferry|drive|bus|travel(?:l?ing)?|journey|holiday|vacation|move|moving|"
    r"reise|flug|zug|fahrt|urlaub|resa|flyg|tåg|semester|weekend|hotel|conference|konferenz|konferens)\s+"
    r"(?:to|from|in|nach|von|till|från|i)\s+)"
    r"(Fatima|Lorraine|Valencia|Alexandria|Odessa|Santiago|Helena|Lourdes|Elba|Geneva|Milan|Sofia|Rio|"
    r"Salvador|Darwin|Augusta|Rosario|Chester|Regina|Concepcion)"
    # Not "Trip to Sofia Lindqvist", "Drive to Sofia's house", "Trip to Sofia and Erik".
    r"(?![\w'’-]|[ \t]+[A-ZÀ-ÖØ-Þ]|[ \t]+(?:and|och|und|&)[ \t])"
)
_STRONG_CUE_RE = re.compile(rf"(?:^|(?<=[\s:(\[\-–—|·,\"'`*_{{=«»„“”‘’]))(?:{_grouped_alternation(STRONG_CUES)})\s*[:–—]?\s*$", re.IGNORECASE)
_WEAK_CUE_RE = re.compile(rf"(?:^|(?<=[\s:(\[\-–—|·,\"'`*_{{=«»„“”‘’]))(?:{_grouped_alternation(WEAK_CUES)})\s*:?\s*$", re.IGNORECASE)
# Written in lowercase mid-sentence in Dutch, French and Spanish ("Beste mevrouw Jansen").
_LOWER_HONORIFICS = r"(?:mevrouw|meneer|madame|monsieur|mademoiselle|señor|señora|señorita|signora|signor|fru|fröken|frøken|herr|hr\.|frk\.)"
_HONORIFIC_WORD_RE = re.compile(HONORIFICS)
_PERSON_NAMED_BRANDS = frozenset({
    "tommy hilfiger", "ralph lauren", "calvin klein", "hugo boss", "marc jacobs", "michael kors", "kate spade",
    "tory burch", "ted baker", "giorgio armani", "emporio armani", "yves saint", "christian dior", "christian louboutin",
    "jimmy choo", "stella mccartney", "vivienne westwood", "paul smith", "karl lagerfeld", "tom ford", "anne klein",
    "kenneth cole", "steve madden", "vera wang", "alexander mcqueen", "victoria beckham", "estée lauder",
    "estee lauder", "bobbi brown", "jo malone", "charlotte tilbury", "ben jerry's", "dr martens",
    "papa john's", "tim hortons", "jack daniel's", "johnnie walker", "jim beam", "ben jerry", "harley davidson", "rolls royce", "aston martin", "mercedes benz", "louis vuitton",
    # Banks, consultancies and law firms named after their founders.
    "morgan stanley", "goldman sachs", "ernst young", "johnson johnson", "procter gamble", "charles schwab",
    "wells fargo", "booz allen", "bain capital", "baker mckenzie", "allen overy",
    "mannheimer swartling", "lehman brothers", "merrill lynch", "dow jones", "warner bros", "warner brothers",
    "marks spencer", "black decker", "smith wesson", "jp morgan", "j.p. morgan", "kirkland ellis",
    "latham watkins", "skadden arps", "clifford chance", "freshfields bruckhaus", "white case", "hogan lovells",
    "norton rose", "slaughter may", "sullivan cromwell", "davis polk", "cleary gottlieb",
    "simpson thacher", "wachtell lipton", "cravath swaine", "gernandt danielsson", "setterwalls advokatbyrå",
    "lindahl advokatbyrå", "delphi advokatbyrå", "hengeler mueller", "gleiss lutz", "noerr partnerschaft",
    "egon zehnder", "korn ferry",
    "heidrick struggles", "trader joe's", "amy's kitchen", "anna's linens",
})
# One-word brands spelled as a possessive name: "Wendy's", "Macy's Sale". Only on
# their own or before a shop word, so "Wendy's Birthday" is still a person.
_POSSESSIVE_BRANDS = frozenset(
    "wendy's macy's denny's arby's hardee's applebee's chili's kohl's dillard's lowe's claire's "
    "kellogg's levi's sainsbury's dunkin' carl's".split()
)
_POSSESSIVE_BRAND_NEXT_RE = re.compile(
    r"\s*(?:$|[-–—|·•:,]|(?i:menu|coupons?|deals?|near\s+me|locations?|order|careers?|jobs|store|stores|sale|"
    r"app|delivery|hours|breakfast|catalog(?:ue)?|weekly\s+ad|gift\s+cards?|rewards)(?![\w]))"
)
_HONORIFIC_BRANDS = frozenset({
    "dr oetker", "dr pepper", "dr martens", "dr who", "dr dre", "dr seuss", "dr phil", "dr house", "dr strange",
    "dr no", "dr evil", "dr jekyll", "dr frankenstein", "dr doolittle", "dr zhivago", "dr hauschka", "dr scholl",
    "dr scholl's", "mr bean", "mr robot", "mr clean", "mr muscle", "mr potato", "mr freeze", "mr burns", "mr bubble",
    "mr porter", "mr magoo", "mrs doubtfire", "mrs maisel", "frau holle", "herr rossi", "mr beast", "mrbeast",
})
_HONORIFIC_RE = re.compile(rf"(?:^|(?<=[\s:(\[\-–—|·,\"'`*_{{=«»„“”‘’]))(?:{HONORIFICS}|{_LOWER_HONORIFICS})\s*$")
# "123 Oak Dr. Suite 200": "Dr" is a street abbreviation when an address unit follows.
_ADDRESS_UNIT_WORDS = frozenset("suite ste apt apartment unit floor fl bldg building".split())
_STREET_DR_RE = re.compile(r"(?i)(?<![\w])dr\.?\s*$")

# Names in other scripts after a person cue: "Chat with Иван Петров",
# "Чат: Ольга Иванова", "Meeting with 王伟", "Chat with محمد أحمد". Cyrillic and
# Greek words must be capitalised; scripts without case are taken as written.
_OTHER_SCRIPT_WORD = (
    r"(?:[Α-ΩΆΈ-ΏЁА-Я][Ͱ-Ͽἀ-῿Ѐ-ӿ'’-]*"
    r"|[؀-ۿ]{2,}|[֐-׿]{2,}|[぀-ヿ㐀-鿿]{1,4}|[가-힯]{2,4}|[ऀ-ॣ]{2,})"
)
_OTHER_SCRIPT_CUES = (
    STRONG_CUES + r"|with|from|to|for|by|чат|с|со|от|для|встреча\s+с|звонок|"
    r"письмо\s+от|με|από|συνάντηση\s+με|مع|من|إلى|与|和|跟|給|与の|"
    # Greetings: "Привет, Ольга!", "Здравствуйте, Иван Петрович", "Γεια σου Μαρία".
    r"привет|здравствуйте|добрый\s+день|уважаемый|уважаемая|дорогой|дорогая|привіт|шановний|шановна|"
    r"γεια\s+σου|γεια\s+σας|αγαπητέ|αγαπητή|"
    # Mail headers: "发件人：张伟", "差出人: 山田 太郎", "보낸 사람: 김민수".
    r"发件人|收件人|抄送人|寄件者|收件者|副本|差出人|宛先|送信者|受信者|보낸\s*사람|받는\s*사람|참조|"
    # Arabic, Hebrew and Hindi forms of address: "السيد أحمد علي", "מר דוד כהן", "श्री राजेश कुमार".
    r"السيد|السيدة|الأستاذ|الأستاذة|الاستاذ|الاستاذة|الدكتور|الدكتورة|د\.|المهندس|المهندسة|الشيخ|عزيزي|عزيزتي|"
    r"מר|גב'|גברת|ד\"ר|עם|מאת|לכבוד|פגישה\s+עם|שיחה\s+עם|"
    r"श्री|श्रीमती|सुश्री|डॉ\.|आदरणीय|प्रिय|"
    # Ukrainian meetings and personal papers in other scripts: "Зустріч з Оленою Коваленко", "Резюме Иван Петров",
    # "Βιογραφικό Γιώργος Παπαδόπουλος", "سيرة ذاتية محمد أحمد", "קורות חיים דוד כהן".
    r"з|зустріч\s+з|дзвінок"
)
# Personal papers in other scripts take a full name of two or three words, so
# "Паспорт Услуги" or "Справка Об Отсутствии Судимости" stay readable.
_OTHER_SCRIPT_DOC_CUES = (
    r"резюме|трудовой\s+договор|трудовий\s+договір|справка|довідка|паспорт|больничный|лікарняний|"
    r"βιογραφικό|σύμβαση\s+εργασίας|μισθοδοσία|سيرة\s+ذاتية|عقد\s+عمل|كشف\s+راتب|קורות\s+חיים|חוזה\s+עבודה|תלוש\s+שכר"
)
# Thai writes the polite "คุณ" straight against the given name ("คุณสมชาย");
# "ขอบคุณ" (thank you) and nouns built on คุณ ("คุณภาพ", quality) are not names.
# A second chunk that ends the title or comes before a separator is the
# surname ("คุณสมชาย ใจดี - Inbox").
_THAI_KHUN_RE = re.compile(
    r"(?<!ขอบ)คุณ(?P<name>[ก-ฮ][ก-๎]{1,19}(?:\s[ก-ฮเ-ไ][ก-๎]{1,19}(?=\s*(?:$|[-–—|:,(])))?)"
)
_THAI_KHUN_NOUNS = ("ภาพ", "สมบัติ", "ค่า", "ธรรม", "ประโยชน์", "ลักษณะ", "วุฒิ", "ูป", "งาม", "ความ", "ครู", "พ่อ", "แม่")
# Hindi adds the respectful "जी" after the name ("राहुल जी से मीटिंग").
_HINDI_JI_RE = re.compile(r"(?<![ऀ-ॣ])(?P<name>[ऀ-ॣ]{2,})(?P<ji>\sजी)(?![ऀ-ॣ])")
_HINDI_NOT_NAMES = frozenset("हाँ हां आप सर मैडम नहीं जी बहन भाई माता पिता गुरु".split())
_OTHER_SCRIPT_NAME_RE = re.compile(
    r"(?P<cue>(?:^|(?<=[\s:(\[\-–—|·,\"'`*_{=«»„“”‘’]))(?i:" + _grouped_alternation(_OTHER_SCRIPT_CUES) + r")\s*[:,：，\-–—]?\s*)"
    r"(?P<name>" + _OTHER_SCRIPT_WORD + r"(?:\s" + _OTHER_SCRIPT_WORD + r"){0,2})(?![\w])"
)
# Airlines and rail operators print the traveller as SURNAME/GIVEN with an
# optional title: "Boarding Pass - HABERMEHL/QUIRIN MR", "E-Ticket BRENNECKE/YLVI".
_TRAVEL_NAME_RE = re.compile(
    r"(?<![\w/])(?P<name>[A-ZÀ-ÖØ-Þ][A-ZÀ-ÖØ-Þ'’-]{1,30}/[A-ZÀ-ÖØ-Þ][A-ZÀ-ÖØ-Þ'’-]{1,30}(?:\s(?!(?:MR|MRS|MS|MISS|MSTR|DR|PROF)(?![\w/]))[A-ZÀ-ÖØ-Þ]{2,20})?)"
    r"(?P<title>\s?(?:MR|MRS|MS|MISS|MSTR|DR|PROF))?(?![\w/])"
)
# Ride, delivery and stay apps name the driver, courier or host by a given
# name alone: "Your trip with Quirin - Uber", "Your courier Ylvi is arriving",
# "Message from Quirin - Airbnb", "Ylvi is on the way - Wolt".
_GIG_ROLE = (
    r"(?:[Yy]our|[Ii]hr|[Ii]hre|[Dd]ein|[Dd]eine|[Dd]in|[Dd]itt|[Vv]otre|[Tt]u)\s+"
    r"(?:courier|driver|dasher|shopper|rider|host|hostess|fahrer(?:in)?|kurier(?:in)?|gastgeber(?:in)?|"
    r"bud|förare|chaufför|värd(?:inna)?|chauffeur|livreur|livreuse|hôte|repartidor(?:a)?|conductor(?:a)?|anfitrión|Fahrer(?:in)?|Kurier(?:in)?|Gastgeber(?:in)?|Dasher|Shopper)"
)
_GIG_APP = (
    r"(?i:uber(?:\s+eats)?|bolt(?:\s+food)?|lyft|free\s?now|cabify|grab|careem|didi|ola|wolt|doordash|instacart|"
    r"deliveroo|foodora|lieferando|just\s+eat|glovo|airbnb|vrbo)(?![\w])"
)
_RIDE_DRIVER_RE = re.compile(
    r"(?P<cue>(?:(?i:(?:your\s+)?(?:trip|ride)\s+with|fahrt\s+mit|resa\s+med|tur\s+med|message\s+from|chat\s+with|"
    r"nachricht\s+von|meddelande\s+från)\s+))"
    r"(?P<name>[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’-]{1,30}(?:\s[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’-]{1,30})?)(?=\s*[-–—|·]\s*" + _GIG_APP + r")"
    r"|(?P<cue2>(?<![\w])" + _GIG_ROLE + r"\s+)(?P<name2>[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’-]{1,30}(?:\s[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’-]{1,30})?)(?![\w'’-])"
    # The driver's name ends the phrase or runs into a lowercase verb, not a noun: "Your driver Quirin is here".
    r"(?=\s*$|\s*[-–—|·,.!:]|\s+[a-zäöüåé])"
    r"|(?<![\w'’-])(?P<name3>(?:[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’-]{1,30}\s)?[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’-]{1,30})"
    r"(?P<cue3>\s+(?:is\s+on\s+(?:the|their|his|her)\s+way|is\s+arriving|is\s+your\s+(?:driver|courier|dasher|shopper|host)|"
    r"will\s+deliver\s+your\s+order|ist\s+unterwegs|är\s+på\s+väg))(?![\w])"
)
_TRAVEL_NON_NAMES = frozenset(
    "GET POST PUT PATCH DELETE HEAD OPTIONS READ WRITE TRUE FALSE INPUT OUTPUT SEND RECV ONE WAY RETURN "
    "OUTBOUND INBOUND ECONOMY BUSINESS FIRST PREMIUM GATE SEAT ZONE GROUP ARR DEP REST MCP API HTTP JSON XML "
    "DNI NIE NIF CIF SSN TIN VAT IBAN BIC SWIFT PNR".split()
)
_TRAVEL_CONTEXT_RE = re.compile(
    r"(?i)boarding|bordkarte|e-?ticket|ticket|flight|flug|itinerary|reiseplan|booking|buchung|pnr|"
    r"check-?in|reservation|passenger|passagier|fahrkarte|biljett|resplan|bokning"
)
_OTHER_SCRIPT_DOC_RE = re.compile(
    r"(?P<cue>(?:^|(?<=[\s:(\[\-–—|·,\"'`*_{=«»„“”‘’]))(?i:" + _OTHER_SCRIPT_DOC_CUES + r")\s*[:,：，\-–—]?\s*)"
    r"(?P<name>" + _OTHER_SCRIPT_WORD + r"(?:\s" + _OTHER_SCRIPT_WORD + r"){1,2})(?![\w])"
)
# The same names before a "wrote"/"replied" verb, the way mail clients quote a
# reply: "Иван Петров написал:", "Γιώργος Παπαδόπουλος έγραψε:".
_OTHER_SCRIPT_AUTHOR_RE = re.compile(
    r"(?:^|(?<=[\s:(\[\-–—|·,>]))(?P<name>" + _OTHER_SCRIPT_WORD + r"(?:\s" + _OTHER_SCRIPT_WORD + r"){0,2})"
    r"(?P<verb>\s+(?:написал|написала|написав|пишет|ответил|ответила|відповів|відповіла|"
    r"έγραψε|απάντησε|γράφει))(?![\w])"
)
# Polish and Czech put a name after "with" in the instrumental case, so the
# inflected form is not in any list: "Spotkanie z Łukaszem Wiśniewskim",
# "Schůzka s Petrem Novákem". A meeting or call cue plus "z"/"s" and two
# capitalised words is a person.
_SLAVIC_LATIN_WORD = r"[A-ZÀ-ÖØ-ÞĀ-ŽŁŚŹŻĆŃČŘŠŽĎŤŇ][a-zà-öø-ÿā-žłśźżćńčřšžďťňůě]+"
# Boards, teams, departments, customers and companies after the same cue.
_SLAVIC_GROUP_STEMS = (
    "zarząd", "zesp", "dział", "klient", "firm", "spółk", "dostawc", "partner", "kierownict", "prezes",
    "vedení", "tým", "odděl", "společ", "zákazn", "dodavatel", "firmou", "klientem", "ředitel", "predstav",
    "odjel", "odjeljen", "uprav", "klijent", "tvrtk", "kupc", "dobavljač", "direktor", "ekip", "vodstv",
)
# "Quirin Habermehl ile toplantı", "Ylvi Habermehl ile görüşme": Turkish puts "with" after the person.
_TURKISH_ILE_RE = re.compile(
    r"(?<![\w])(?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+(?: [A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+){1,2})"
    r"(?= ile (?i:toplantı|görüşme|buluşma|arama|sohbet|mülakat|öğle\s+yemeği)(?![\w]))(?P<name2>(?!))?(?P<name3>(?!))?"
)
# "Quirin Bey", "Ylvi Hanım", "Quirin Habermehl Bey": Turkish puts the form of address after the name.
_TURKISH_HONORIFIC_RE = re.compile(
    r"(?<![\w])(?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+(?: [A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+)?)"
    r"(?= (?:Bey|Hanım|Hanim|Beyefendi|Hanımefendi)(?![\w]))(?P<name2>(?!))?(?P<name3>(?!))?"
)
# "Carpool rota - Miller family", "Census form - the Okafor household": a family named by its surname.
# "Babysitting for the Okonkwo kids": children named by their family's surname (needs "the").
_FAMILY_SURNAME_RE = re.compile(
    # Lowercase "family"/"household" only: title-case names ("The Addams Family",
    # "Smart Household Devices", "Modern Family") are shows and products.
    r"(?<![\w])(?P<the>the\s+)?(?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+)(?=\s+(?P<noun>family|household|kids|children|twins|boys|girls)(?![\w]))"
)
# A care or legal professional named by full name: "Therapeutin Ylvi Brennecke",
# "Rechtsanwalt Quirin Habermehl", "Steuerberaterin Ylvi Brennecke - Termin".
_CARE_PRO_RE = re.compile(
    r"(?<![\w])(?i:(?:psycho|physio|ergo|paar|familien)?therapeut(?:in)?|"
    r"logopäd(?:e|in)|heilpraktiker(?:in)?|hebamme|osteopath(?:in)?|(?:fach|rechts)?anw(?:alt|ältin)|"
    r"steuerberater(?:in)?|notar(?:in)?|mediator(?:in)?|gutachter(?:in)?|"
    r"(?:haus|zahn|kinder|frauen|augen|haut|tier)ar(?:zt|ztin)|(?:haus|zahn|kinder|frauen|augen|haut|tier)ärztin|"
    r"terapeut|advokat|jurist|revisor|fysioterapeut|logoped|kiropraktor|naprapat|"
    r"avocat(?:e)?|abogad[oa]|avvocat[oa]|advocaat|psychologue|psicólog[oa]|psicolog[oa])"
    r"\s+(?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+(?:-[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+)?"
    r"(?: [A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+(?:-[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+)?){1,2})(?![\w'’-])"
    r"(?P<name2>(?!))?(?P<name3>(?!))?"
)
# Life dates follow the person on obituary and memorial pages: "Quirin Habermehl (1950–2026)",
# "Ylvi Brennecke † 2026", "Quirin Habermehl *1950 †2026".
_LIFE_DATES_RE = re.compile(
    r"(?<![\w'’-])(?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+(?:-[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+)?"
    r"(?: [A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+(?:-[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+)?){1,2})"
    r"(?P<dates>\s+(?:\((?P<born>1[89]\d{2}|20[0-2]\d)\s*[-–—]\s*(?P<died>1[89]\d{2}|20[0-2]\d)\)"
    r"|(?:\*\s?(?:1[89]\d{2}|20[0-2]\d)\s+)?[†✝]\s?(?:\d{1,2}\.\s?\d{1,2}\.\s?)?(?:1[89]\d{2}|20[0-2]\d)))(?![\w])"
    r"(?P<name2>(?!))?(?P<name3>(?!))?"
)
_SLAVIC_CUE_NAME_RE = re.compile(
    r"(?P<cue>(?<![\w])(?i:spotkanie|spotkania|rozmowa|rozmowy|czat|wiadomość|telefon|połączenie|"
    r"schůzka|schůzky|hovor|zpráva|porada|stretnutie|rozhovor|správa|"
    # Croatian, Serbian, Bosnian and Slovene: "Sastanak s Ivanom Horvatom".
    r"sastanak|sastanka|razgovor|poziv|poruka|sestanek|pogovor|klic|sporočilo)\s+(?i:ze|z|se|sa|s)\s+)"
    r"(?P<name>" + _SLAVIC_LATIN_WORD + r"(?:\s" + _SLAVIC_LATIN_WORD + r")?)(?![\w])"
)
# Japanese, Chinese and Korean put the honorific after the name, with no
# space in Japanese and Chinese: "山田太郎様", "田中さん", "王伟先生",
# "김민수님", "박지영 씨". Words that take the same suffix but name a role
# or a group ("お客様", "皆さん", "고객님", "선생님") stay readable.
_CJK_HONORIFIC_NAME_RE = re.compile(
    r"(?P<name>[㐀-鿿]{1,4}|[ァ-ヺー]{2,10})(?P<suffix>様|さま|さん|殿|くん|ちゃん|先生|女士|小姐|夫人)"
    # Korean particles may follow the suffix: "김민수님께", "박지영 씨에게".
    r"|(?<![가-힯])(?P<kname>[가-힯]{2,4})(?P<ksuffix>님|\s?씨(?=$|[^가-힯]|께|에게|가|는|를|의|와|도|한테))"
)
_CJK_ROLE_WORDS = frozenset(
    "客 お客 皆 皆々 各位 担当 担当者 ご担当者 神 王 奥 父 母 兄 姉 弟 妹 子 先方 貴社 御社 社長 部長 課長 "
    "会員 利用者 購入者 申込者 関係者 当選者 参加者 応募者 患者 女 男 大家 医 各 亲爱的 尊敬的 "
    "ユーザー メンバー スタッフ オーナー ゲスト ファン チーム ママ パパ カスタマー クライアント お嬢 "
    "고객 선생 사장 부장 팀장 과장 대표 회장 교수 원장 실장 이사 차장 대리 주임 매니저 관리자 담당자 "
    "여러분 회원 학생 부모 아버 어머 형 누나 언니 오빠 손 고객센터 작가 기사 의사 목사 신부".split()
)


def _cjk_role(name: str) -> bool:
    return name in _CJK_ROLE_WORDS or name.endswith(("者", "員", "方", "様", "达", "们"))


# A common surname followed by a job title is how colleagues are named in
# Japanese, Chinese and Korean ("佐藤部長", "王经理", "김부장님"); a surname
# and a given name separated by a space are a Japanese full name ("高橋 健").
_JA_SURNAMES = (
    "佐藤 鈴木 高橋 田中 伊藤 渡辺 渡邊 山本 中村 小林 加藤 吉田 山田 佐々木 山口 松本 井上 木村 斎藤 斉藤 "
    "清水 山崎 池田 橋本 阿部 石川 山下 中島 石井 小川 前田 岡田 長谷川 藤田 後藤 近藤 村上 遠藤 青木 坂本 "
    "福田 太田 西村 藤井 金子 岡本 藤原 中野 三浦 原田 中川 松田 竹内 小野 田村 中山 和田 石田 森田 上田 "
    "内田 酒井 宮崎 横山 高木 安藤 宮本 大野 小島 谷口 工藤 今井 高田 丸山 増田 杉山 村田 大塚 小山 平野 "
    "藤本 河野 上野 野口 武田 松井 千葉 岩崎 菅原 木下 久保 佐野 野村 松尾 菊地 杉本 市川 古川 大西 島田 "
    "水野 桜井 高野 渡部 吉川 山内 西田 菊池 飯田 北村 中田 服部 樋口 西川 永井 関 森 林"
).split()
_ZH_SURNAMES = (
    "王 李 张 張 刘 劉 陈 陳 杨 楊 黄 黃 赵 趙 吴 吳 周 徐 孙 孫 马 馬 朱 胡 郭 何 林 罗 羅 郑 鄭 梁 谢 謝 "
    "宋 唐 许 許 韩 韓 冯 馮 邓 鄧 曹 彭 曾 肖 蕭 董 袁 潘 蒋 蔣 蔡 余 杜 叶 葉 程 苏 蘇 魏 吕 呂 丁 沈 姚 卢 盧 "
    "姜 崔 钟 鍾 谭 譚 陆 陸 汪 范 廖 贾 賈 夏 韦 邹 鄒 孟 熊 秦 邱 尹 薛 闫 段 雷 侯 史 陶 黎 贺 賀 顾 顧 "
    "毛 郝 龚 龔 邵 钱 錢 严 嚴 覃 戴 莫 孔 汤 湯 欧阳 歐陽 司马 司馬 诸葛 諸葛 上官"
).split()
_KO_SURNAMES = (
    "김 이 박 최 정 강 조 윤 장 임 한 오 서 신 권 황 안 송 류 전 홍 고 문 양 손 배 백 허 유 남 심 노 하 곽 "
    "성 차 주 우 구 민 진 나 지 엄 채 원 천 방 공 현 함 변 염 추 도 석 선 설 마 길 연 위 표 명 기 반 라 "
    "왕 금 옥 육 인 맹 제 모 탁 국 어 은 편 용 남궁 황보 제갈 선우"
).split()
_JA_TITLES = "部長|課長|社長|係長|主任|専務|常務|取締役|室長|所長|支店長|本部長|会長|副社長|先輩|教授|先生"
_ZH_TITLES = (
    "经理|經理|总经理|總經理|总监|總監|老师|老師|主任|部长|部長|处长|處長|科长|科長|局长|局長|院长|院長|"
    "校长|校長|董事长|董事長|教授|博士|律师|律師|医生|醫生|总|總|姐|哥"
)
_KO_TITLES = "부장|과장|팀장|사장|대리|차장|실장|이사|대표|교수|선생|주임|본부장|상무|전무|회장|원장|소장"


def _alternation(words: list[str]) -> str:
    return "|".join(sorted({re.escape(w) for w in words}, key=len, reverse=True))


_CJK_SURNAME_TITLE_RE = re.compile(
    r"(?P<name>(?:" + _alternation(_JA_SURNAMES) + r")(?=" + _JA_TITLES + r"|(?:\s|　)?(?:さん|様|くん|ちゃん|殿))"
    # Chinese runs together; a surname may follow a short verb or particle ("请李老师审核").
    r"|(?:(?<![㐀-鿿])|(?<=[请請给給和跟与與向找问問对對让讓叫由被把是的]))(?:" + _alternation(_ZH_SURNAMES) + r")(?=" + _ZH_TITLES + r"))"
    r"|(?<![가-힯])(?P<kname>(?:" + _alternation(_KO_SURNAMES) + r"))(?=\s?(?:" + _KO_TITLES + r")"
    r"님?(?:께서|께|에게|이|은|을|의|과|가|는|를|와|도|한테)?(?![가-힯]))"
)
_CJK_CHAR_RE = re.compile(r"[぀-ヿ㐀-鿿가-힯]")
# Reply-quote headers name the author before "wrote:" in the mail client's
# language: "…, Gaëlle Morvan a écrit :", "… Nunzia Esposito ha scritto:".
_REPLY_AUTHOR_WORD = r"[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]+"
_REPLY_AUTHOR_RE = re.compile(
    r"(?:^|(?<=[\s,]))(?P<name>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r"){1,3})"
    r"(?P<tail>(?:\s<[^<>\s]{1,120}>)?\s(?:wrote|a\s+écrit|escribió|ha\s+scritto|escreveu|schrieb|skrev|schreef|"
    r"pisze|napsal|napísal|kirjoitti|írta|kirjutas|rakstīja|rašė|a\s+scris|έγραψε|yazdı)\s?:)"
)
# German, Swedish, Danish, Norwegian and Dutch clients put the verb first:
# "Am 10.12.2026 um 10:00 schrieb Quirin Habermehl:", "Den 10 dec. 2026
# kl. 10:00 skrev Ylvi Brennecke <ylvi@…>:".
_REPLY_VERB_FIRST_RE = re.compile(
    r"(?<![\w])(?P<verb>(?:schrieb|skrev|schreef|kirjoitti)\s+)(?P<name>" + _REPLY_AUTHOR_WORD
    + r"(?:\s" + _REPLY_AUTHOR_WORD + r"){1,3})(?P<tail>(?:\s<[^<>\s]{1,120}>)?\s?:)"
)
# A messaging or social app's window title names the conversation partner
# in a segment of its own: "Chat | Ylvi Brennecke | Microsoft Teams",
# "WhatsApp - Quirin Habermehl", "(3) Ylvi Brennecke | LinkedIn".
_PEOPLE_APP_RE = re.compile(
    r"(?i)(?<![\w])(?:microsoft\s+teams|teams|slack|whatsapp|signal|messenger|linkedin|telegram|discord|"
    r"imessage|messages|facetime|skype|google\s+chat|webex|viber|threema|element|wire|"
    # Profile pages: "Quirin Habermehl - GitLab", "Ottilie Brandauer – Medium".
    r"gitlab|github|medium|stack\s+overflow|instagram|facebook|mastodon|bluesky|x|twitter|reddit|substack|"
    r"xing|behance|dribbble|goodreads|letterboxd|komoot|untappd|"
    # Research and fitness profiles: "Quirin Habermehl - Google Scholar", "Ylvi Brennecke | Strava".
    r"researchgate|orcid|google\s+scholar|strava|garmin\s+connect|"
    # Payment apps title a transfer by the payee: "Quirin Habermehl | Venmo", "Revolut - Ylvi Brennecke".
    r"venmo|paypal|cash\s+app|revolut|splitwise|swish|vipps|mobilepay|zelle|"
    # Marketplaces title a seller or buyer profile by the person; listings need a known name.
    r"etsy|vinted|(?:ebay\s+)?kleinanzeigen|blocket|tradera|ebay|leboncoin|wallapop|subito|olx|finn(?:\.no)?|tori|dba|marktplaats|"
    # People-search and contact databases list one person per page: "Quirin Habermehl - Ratsit".
    r"spokeo|hitta(?:\.se)?|ratsit|merinfo|eniro|mrkoll|upplysning(?:\.se)?|(?:das\s+)?telefonbuch|das\s+örtliche|whitepages|truepeoplesearch|rocketreach|zoominfo|lusha|apollo|crunchbase|"
    # HR and recruiting systems: a person-shaped segment is an employee or candidate.
    r"workday|personio|bamboohr|hibob|greenhouse|lever|ashby|teamtailor|recruitee|workable|smartrecruiters|jobvite|icims|successfactors|calendly|cal\.com|savvycal|tidycal|zcal|"
    # Address books title a card by the person: "Quirin Schneider - Contacts".
    r"(?:google\s+)?contacts|kontakter|kontakte|(?:google\s+|apple\s+)?photos|"
    # CRMs: a record segment is a person only beside a "Contact" or "Lead" segment.
    r"hubspot|salesforce|pipedrive|zoho\s+crm|lime\s+crm|upsales|freshsales|attio|close\s+crm|"
    # Support desks title a profile or conversation by the customer: "Quirin Habermehl (Customer) - Zendesk".
    r"zendesk|freshdesk|help\s+scout|intercom|"
    # A Sales Navigator page is a lead or an account: "Quirin Habermehl - Sales Navigator".
    r"sales\s+navigator)(?![\w])"
)
_TITLE_SEGMENT_SPLIT_RE = re.compile(r"(\s+[|\-–—·•∙⋅｜―‒]\s+)")
# Profile page titles that carry both the handle and the display name:
# "ybrennecke (Ylvi Brennecke) · GitHub", "Ylvi Brennecke (@ybrennecke) / X".
_PROFILE_TITLE_RE = re.compile(
    r"^(?P<handle>[A-Za-z0-9][A-Za-z0-9-]{0,38}) \((?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][^()@\n]{1,60})\)(?P<site> · (?:GitHub|GitLab))$"
    r"|^(?P<name2>[A-ZÀ-ÖØ-ÞĀ-ɏ][^()@\n]{1,60}) \(@(?P<handle2>[\w.]{1,30}|[\w.-]{1,40}@[\w.-]{1,60}|EMAIL_[0-9A-F]{6,12})\)"
    # Bluesky and Mastodon profiles: "Ylvi Brennecke (@ylvi.bsky.social) — Bluesky".
    r"(?P<site2> / (?:X|Twitter)| • Instagram.*| \| Threads| on (?:Threads|TikTok)| \| TikTok| [—–-] (?:Bluesky|Mastodon))$"
    # Name first, then the handle: "Quirin Habermehl (quirinh) · GitHub".
    r"|^(?P<name3>[A-ZÀ-ÖØ-ÞĀ-ɏ][^()@\n]{1,60}) \((?P<handle3>[A-Za-z0-9][A-Za-z0-9-]{0,38})\)(?P<site3> · (?:GitHub|GitLab)| [-–|] (?:eBay|Etsy|Vinted|Tradera)"
    # Instagram and Pinterest profiles: "Quirin Habermehl (quirinh) • Instagram photos and videos".
    r"| • Instagram photos and videos| - Profile \| Pinterest)$"
)
_PERSON_SEGMENT_RE = re.compile(
    # A payment app puts the transfer verb before the payee: "Paid Quirin Habermehl - Venmo".
    r"(?P<lead>\(\d+\)\s+|(?:Paid|Pay|Send\s+money\s+to|Sent\s+to|Request\s+from|Received\s+from)\s+)?(?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+(?:-[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+)?"
    r"(?:\s+(?:[a-z]{1,3}\s+)?[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+(?:-[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+)?){1,3})"
    r"(?P<tail>\s+\((?:Guest|External|Gast|Extern|Externe?|Invité|Invitado|Ospite|Gäst|DM|Contact|Kontakt|Lead|Customer|Kunde|Kund|Requester|End\s+user|\d{4}-\d{4}-\d{4}-\d{3}[\dX])\))?"
)
_TAGGED_SINGLE_NAME_RE = re.compile(
    r"(?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]{1,30})"
    r"\s+\((?:DM|Guest|External|Gast|Extern|Externe?|Invité|Invitado|Ospite|Gäst)\)"
)
_APP_SEGMENT_WORDS = frozenset(
    "chat chats activity calendar files general channel channels home feed notifications jobs messaging network "
    "threads mentions direct messages saved later huddle huddles meeting meetings call calls contacts settings "
    "search inbox drafts sent archive people status updates communities teams team microsoft slack whatsapp "
    "signal messenger linkedin telegram discord imessage facetime skype google webex viber threema element wire "
    "web desktop new group groups notes stack overflow gitlab github medium instagram facebook mastodon bluesky "
    "twitter reddit substack xing behance dribbble profile profiles workday personio bamboohr hibob greenhouse "
    "lever ashby teamtailor recruitee workable successfactors hubspot salesforce pipedrive zoho crm lime upsales "
    "freshsales contact contacts kontakt kontakter lead leads deal deals privacy policy terms service conditions "
    "cookie cookies legal faq support download downloads pricing features blog careers press security help "
    "center centre login sign log account gaming video videos business suite marketplace reels watch explore events "
    "pages page ads insights memories friends birthdays photos stories top trending "
    "researchgate orcid scholar strava garmin connect venmo paypal app revolut splitwise swish vipps "
    "mobilepay zelle wallet summary activity request money transfer transfers payment payments balance "
    "spokeo hitta ratsit merinfo eniro mrkoll upplysning telefonbuch das örtliche whitepages truepeoplesearch "
    "rocketreach zoominfo lusha apollo crunchbase person information attio close zendesk freshdesk scout "
    "intercom navigator etsy vinted kleinanzeigen blocket tradera ebay leboncoin wallapop subito olx finn tori "
    "dba marktplaats shop goodreads letterboxd komoot untappd route routes planner tour tours reviews ratings "
    "books lists diary films watchlist collections".split()
)
# An owner's room, calendar or notebook names them in the possessive: Zoom's
# "Torvald Kessling's Personal Meeting Room", "Anna's Calendar".
_MULTIWORD_PLACES = frozenset((
    "los angeles", "san francisco", "san diego", "san jose", "san antonio", "santa monica", "santa barbara",
    "santa cruz", "santa clara", "buenos aires", "são paulo", "sao paulo", "hong kong", "tel aviv", "new delhi",
    "kuala lumpur", "cape town", "st louis", "saint louis", "las palmas", "palma de", "rio de", "costa rica",
    "puerto rico", "abu dhabi", "sri lanka", "el salvador", "la paz", "san sebastián", "san sebastian",
))
_ABSTRACT_NOUN_END_RE = re.compile(r"(?:tion|sion|ment|ness|ity|ship)$")
_AT_VENUE_LEAD_WORDS = frozenset("saint st sankt san santa trader uncle aunt mother father papa mama mr mrs ms miss".split())
_POSSESSIVE_OWNER_RE = re.compile(
    r"(?<![\w'’-])(?!(?i:apple|samsung|google|microsoft|dell|lenovo|hp|asus|acer|huawei|xiaomi|oneplus|sony|"
    r"nokia|motorola|nothing|fairphone|framework)['’])"
    r"(?P<name>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r"){0,2})(?P<s>['’]s)"
    r"(?=\s(?i:Personal\s+Meeting\s+Room|Personal\s+Room|Zoom\s+Meeting|Meeting\s+Room|Calendar|Inbox|OneDrive|"
    r"Notebook|Workspace|Profile|Notes|Desk|Team\s+Site|Files|Drive|Board|Dropbox|Box|iCloud\s+Drive)(?![\w])"
    # Default device names stand alone: "Quirin's iPhone", "Ylvi Brennecke's MacBook Pro (2)".
    r"|\s(?:iPhone|iPad(?:\s+(?:Pro|Air|mini))?|MacBook(?:\s+(?:Pro|Air))?|iMac|Mac\s+(?:mini|Studio|Pro)|"
    r"AirPods(?:\s+(?:Pro|Max))?|Apple\s+Watch|Pixel(?:\s+\d+\w*)?|Galaxy(?:\s+[A-Z]?\d+\w*)?|ThinkPad|"
    r"(?i:laptop|phone|pc|dator|telefon|mobil))(?:\s*\(\d+\))?(?=\s*(?:$|[-–—|:,(])"
    # A status line may follow the device: "Quirin Habermehl's iPhone battery is low".
    r"|\s+(?i:is|was|has|needs|battery|ist|hat|är|har)(?![\w]))"
    # Health records name one person even by a first name: "Ylvi's diagnosis",
    # "Quirin's therapy appointment".
    r"|\s(?P<health>)(?i:diagnosis|prescriptions?|medications?|therapy(?:\s+(?:session|appointment|notes))?|"
    r"(?:doctor['’]?s?|dentist|gp)\s+appointment|lab\s+results|test\s+results|blood\s+test|x-ray|mri|surgery|"
    r"treatment(?:\s+plan)?|sick\s+(?:leave|note)|(?:medical|maternity|paternity|parental|bereavement)\s+leave|"
    r"leave\s+(?:request|application)|pregnancy|rehab(?:ilitation)?|iep|care\s+plan|"
    r"medical\s+(?:records?|appointment|history)|(?:current\s+|live\s+)?location|whereabouts|"
    r"(?:home\s+)?address|phone\s+number|mobile\s+number|e-?mail(?:\s+address)?|contact\s+(?:info|details)|"
    # Life events of one person: "Ylvi's farewell party", "Quirin's funeral".
    r"(?:\d{1,3}(?:st|nd|rd|th)\s+)?birthday(?:\s+(?:party|dinner|lunch|gift|card))?|farewell(?:\s+(?:party|lunch|drinks|card))?|"
    r"leaving\s+(?:party|drinks|card)|retirement(?:\s+party)?|funeral|memorial(?:\s+service)?|"
    # "Ylvi Brennecke's baby shower registry", "Quirin's wedding gifts".
    r"(?:wedding|baby\s+shower|bridal\s+shower)(?:\s+(?:registry|gifts?|invite|invitations?|rsvp))?|"
    r"engagement\s+party|divorce|"
    # HR, pay and legal papers of one person: "Quirin's termination letter", "Ylvi's payslip November".
    r"termination(?:\s+letter)?|severance(?:\s+(?:agreement|package|pay))?|pay\s*slips?|salary(?:\s+slip)?|"
    r"performance\s+(?:review|evaluation|improvement\s+plan)|pip|warning\s+letter|disciplinary(?:\s+(?:hearing|meeting))?|"
    r"cv|resume|résumé|offer\s+letter|(?:employment\s+)?contract|tax\s+returns?|background\s+check|credit\s+report|"
    r"exit\s+interview|reference\s+letter|bank\s+statements?|personnel\s+file|visa\s+application|residence\s+permit)"
    r"(?=(?:\s+(?:(?i:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:tember)?|"
    r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)|(?:19|20)\d{2}|Q[1-4]))*\s*(?:$|[-–—|:,(.!])))"
    # Everyday nouns need a two- or three-word name: "Apple's birthday event" is not a person.
    r"|(?<![\w'’-])(?P<full>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r"){1,2})(?P<fs>['’]s)"
    # LinkedIn names the author of a post or activity feed: "Quirin Habermehl's Post | LinkedIn".
    r"(?=\s(?i:(?P<li>)(?:post|posts|activity|recent\s+activity|articles|comments|reactions)(?=\s*[|\-–—]\s*LinkedIn(?![\w])|\s+on\s+LinkedIn(?![\w]))|"
    r"meeting|room|office|birthday|screen|1:1|schedule|cv|resume|résumé|portfolio|availability|booking\s+page|office\s+hours|notion|to-?do\s+list|"
    r"tasks|out\s+of\s+office|photos?|pictures?|headshot|selfie|voicemail|(?:work\s+)?anniversary|wedding|"
    r"funeral|retirement|farewell|pr|pull\s+request|merge\s+request|commit|branch|fork|draft|slides|deck|presentation|"
    r"shop|store|closet|spreadsheet|timesheet|expense\s+report|travel|trip|leave|vacation|parental\s+leave|sick\s+leave|"
    r"library|wish\s?list|playlist|watchlist|reading\s+list|team\s+library|(?:miro\s+)?board|whiteboard|canvas|drafts|"
    r"personal\s+space|place|house|home|flat|apartment|cabin|summer\s+house)(?![\w]))"
    # A visit at someone's home ends the title: "Dinner at Quirin Habermehl's", "Sleepover at Ylvi Brennecke's".
    r"|(?:(?<=(?i:\bat)\s)|(?<=(?i:\bbei)\s)|(?<=(?i:\bhos)\s)|(?<=\s@\s))(?P<atname>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r"){1,2})"
    r"(?P<ats>['’]s)(?=\s*(?:$|[-–—|(,]))"
    # Swedish genitive without an apostrophe, only for two-word names before a
    # personal noun: "Quirin Habermehls kalender", "Ylvi Brenneckes möte".
    r"|(?<![\w'’-])(?P<sv>" + _REPLY_AUTHOR_WORD + r"\s" + _REPLY_AUTHOR_WORD + r")(?<!['’])(?P<svs>s)"
    r"(?=\s(?:kalender|möte|möten|[Zz]oom-möte|[Tt]eams-möte|mötesrum|skärm|födelsedag|anteckningar|inkorg|profil|schema|semester|sjukskrivning|"
    r"läkartid|läkarbesök|diagnos|recept|provsvar|terapi|journal|vårdplan|remiss|"
    # German genitive: "Quirin Habermehls Zoom-Meeting", "Ylvi Brenneckes Kalender".
    r"[Zz]oom-Meeting|[Tt]eams-Meeting|Kalender|Besprechungsraum|Bildschirm|Geburtstag|Notizen|Posteingang|"
    r"Lebenslauf|Urlaub|Krankmeldung|"
    # Device names in Swedish and German: "Quirin Habermehls iPhone".
    r"iPhone|iPad|MacBook|iMac|AirPods|Apple\s+Watch|Galaxy|Pixel)(?![\w]))"
    # A single first name in the genitive only before a dismissal, leave, pay or
    # health noun: "Quirins uppsägning", "Ylvis sjukskrivning", "Quirins Kündigung".
    r"|(?<![\w'’-])(?P<sv1>[A-ZÅÄÖÜ][a-zåäöüéè]{2,})(?P<sv1s>s)"
    r"(?=\s(?:uppsägning|avsked|sjukskrivning|sjukfrånvaro|föräldraledighet|diagnos|lönespecifikation|"
    r"lönesamtal|begravning|skilsmässa|Kündigung|Krankschreibung|Krankmeldung|Elternzeit|Diagnose|"
    r"Lohnabrechnung|Gehaltsabrechnung|Beerdigung|Scheidung|Abmahnung)(?![\w]))"
)
# Months and school subjects that may follow a name in a record title: "Omdöme Anna Engelska".
_TRAILING_QUALIFIERS = frozenset(
    "januari februari mars maj juni juli augusti oktober januar februar märz dezember "
    "svenska matematik engelska biologi kemi fysik geografi samhällskunskap slöjd mathematik englisch".split()
)
_DEVICE_AFTER_RE = re.compile(r"\s(?:iPhone|iPad|MacBook|iMac|AirPods|Apple\s+Watch|Galaxy|Pixel)(?![\w])")
# Chat channel slugs carry names: "#hr-anna-lindqvist", "#anna-erik".
# A social post or article is titled by its author: "Quirin Schneider on LinkedIn: We're hiring",
# "Ylvi Andersson på LinkedIn: Vi söker", "Quirin Schneider • 3 min read".
_SOCIAL_AUTHOR_RE = re.compile(
    r"(?<![\w'’-])(?P<name>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r"){1,2})"
    r"(?=\s(?:(?:on|på|auf|sur|en|su|op)\s(?:LinkedIn|X|Twitter|Threads|Instagram|Facebook|Bluesky|Mastodon)\s?:"
    r"|[•·]\s\d{1,3}\s(?:min|minute|minuters?|Min\.?)\s(?:read|läsning|Lesezeit)))"
)
# German court captions name both parties: "Habermehl ./. Brennecke - Klage", "Az. 12/34 Müller ./. Schulz".
_CASE_CAPTION_RE = re.compile(
    r"(?<![\w'’-])(?P<a>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r"){0,2})(?=\s+\./\.\s)"
    r"|(?<=\./\.\s)(?P<b>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r"){0,2})(?![\w'’-])"
)
_CASE_FILE_WORDS = frozenset("akte akten mandat mandant sache rechtssache verfahren streitsache klage az".split())
_CASE_PUBLIC_PARTIES = frozenset(
    "stadt gemeinde land landkreis kreis republik freistaat bundesrepublik staatsanwaltschaft finanzamt "
    "jobcenter bundesagentur agentur kommune staat".split()
)
# A folder named after a person: "~/Dropbox/Quirin Habermehl/CV.pdf", "OneDrive - Acme/Anna Lindqvist - Personal".
_PATH_PERSON_SEGMENT_RE = re.compile(
    r"(?<=[/\\])(?P<name>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r"){1,2})"
    r"(?=[/\\]|\s[-–]\s[^/\\\n]{1,40}(?:[/\\]|$))"
)
# A contact card is named after the person it describes: "Quirin Habermehl.vcf", "Ylvi_Brennecke.vcf".
_VCARD_NAME_RE = re.compile(
    r"(?<![\w.])(?P<name>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r"){1,2})(?=\.(?i:vcf)(?![\w]))"
)
_CHANNEL_SLUG_RE = re.compile(r"(?<![\w#&])#(?P<slug>[a-z][a-z0-9_-]{2,80})(?![\w-])")
# File names carry a given name and surname anywhere in the stem:
# "Scan_Erik_Johansson_ID.pdf", "headshot_anna_lindqvist.png", "AnnaLindqvist_Resume.docx".
_FILE_STEM_RE = re.compile(
    r"(?<![\w/\\.-])(?P<stem>[A-Za-zÀ-ÖØ-öø-ÿ0-9][A-Za-zÀ-ÖØ-öø-ÿ0-9_.-]{3,160})"
    r"(?P<ext>\.(?i:pdf|docx?|xlsx?|pptx?|png|jpe?g|heic|gif|tiff?|txt|csv|odt|ods|rtf|pages|key|numbers|zip|mov|mp4|m4a|wav|vcf))(?![\w])"
)
# A handle that is a given name and surname run together: "@annalindqvist".
_CONCAT_HANDLE_RE = re.compile(r"(?<![\w@.])@(?P<h>[a-zà-öø-ÿ]{7,30})(?![\w.@-])")
# Code-host owners are usually projects or organisations; a person's account
# shows as a given name and surname: "github.com/annalindqvist", "gitlab.com/erik-johansson".
_CODE_HOST_OWNER_RE = re.compile(
    r"(?i:(?<![\w.-])(?:https?://)?(?:www\.)?(?:github|gitlab|bitbucket)\.(?:com|org)/)(?P<h>[a-z][a-z-]{5,38})(?=[/?#\s)\]]|$)"
)
_CAMEL_PAIR_RE = re.compile(r"[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,}(?=[A-ZÀ-ÖØ-Þ])|[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,}$")
# A wedding or engagement names the couple: "Wedding - Anna & Erik", "Bröllop Anna och Erik Lindqvist".
_COUPLE_EVENT_RE = re.compile(
    r"(?<![\w])(?i:wedding|bröllop|hochzeit|engagement(?:\s+party)?|förlovning(?:sfest)?|verlobung|mariage|boda|"
    r"anniversary|bröllopsdag|hochzeitstag)(?P<sep>\s*[-–—:|]\s*|\s+(?i:of|för|von|for)\s+|\s+)"
    r"(?P<a>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r")?)"
    r"(?P<join>\s*(?:&|\+)\s*|\s+(?:and|och|und|et|y)\s+)"
    r"(?P<b>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r")?)(?![\w'’-])"
    # The couple first: "Quirin Habermehl & Ylvi Brennecke Wedding", "Anna och Erik bröllop".
    r"|(?<![\w'’-])(?P<a2>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r")?)"
    r"(?P<join2>\s*(?:&|\+)\s*|\s+(?:and|och|und|et|y)\s+)"
    r"(?P<b2>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r")?)\s+"
    r"(?=(?i:wedding|bröllop|hochzeit|engagement(?:\s+party)?|förlovning(?:sfest)?|verlobung|"
    r"(?:wedding\s+)?anniversary|bröllopsdag|hochzeitstag)(?![\w]))"
)
# Parties named by their role, not a person: "The Candidate's resume", "The Tenant's contract".
_POSSESSIVE_PARTY_WORDS = frozenset(
    "candidate candidates applicant applicants employee employees user users customer customers client clients "
    "student students child kid baby teacher tenant tenants landlord owner member members person worker contractor "
    "consultant intern buyer seller vendor supplier partner partners spouse family kandidat sökande anställd kund "
    "elev hyresgäst hyresvärd bewerber mitarbeiter kunde mieter vermieter".split()
)
_POSSESSIVE_LEAD_WORDS = frozenset(
    "join open view see check edit accept decline update cancel reschedule next this last my our your their the "
    "approve reject deny review sign submit download print send share forward read "
    "new old gå öppna visa nästa förra denna detta min mitt vår".split()
)
# HR and recruiting documents are about one person, named next to the
# document type: "Re: Offer letter - Ylvi Brennecke", "Onboarding: Quirin
# Habermehl", "Ylvi Brennecke - Performance Review 2026",
# "CV_Ylvi_Brennecke.pdf", "Payslip_Quirin_Habermehl_Nov2026.pdf".
_HR_DOCS = (
    r"offer\s+letter|offer|cv|resume|résumé|curriculum\s+vitae|lebenslauf|cover\s+letter|anschreiben|"
    # A personal site is titled by its owner: "Ylvi Brennecke - Portfolio", "Personal Website | Quirin Habermehl".
    r"portfolio|personal\s+(?:website|homepage|site|blog)|"
    r"payslip|pay\s+slip|salary\s+slip|lohnabrechnung|gehaltsabrechnung|lönespecifikation|lönespec|lönebesked|payroll|"
    r"kaufvertrag|köpekontrakt|köpeavtal|purchase\s+agreement|bürgschaft|borgensåtagande|"
    r"personal\s+space|persönlicher\s+bereich|personligt\s+utrymme|"
    r"steuerbescheid|(?:slut)?skattebesked|föräldrapenning|elterngeld(?:antrag|\s+antrag)?|kindergeld(?:antrag)?|barnbidrag|"
    r"bostadsbidrag|wohngeld(?:antrag)?|sjukpenning|krankengeld|arbeitslosengeld|bürgergeld|"
    r"reisekostenabrechnung|spesenabrechnung|reseräkning|utläggsredovisning|expense\s+(?:report|claim)|"
    r"performance\s+review|appraisal|mitarbeitergespräch|utvecklingssamtal|medarbetarsamtal|"
    r"(?:onboarding|offboarding)(?:\s+(?:checklist|plan|tasks|schedule))?|employee\s+(?:profile|record|file)|"
    r"time\s+off\s+request|absence\s+request|vacation\s+request|ledighetsansökan|semesteransökan|urlaubsantrag|"
    r"reference\s+check|background\s+check|referenzen|referenser|referenstagning|arbetsgivarintyg|tjänstgöringsintyg|"
    r"farewell(?:\s+(?:party|lunch|drinks|card|gift|fika))?|avtackning|"
    # Leaving celebrations and gifts: "Leaving drinks - Quirin Habermehl", "Avskedspresent Ylvi Brennecke".
    r"leaving\s+(?:do|drinks|party|lunch|card|gift|collection)|avskedspresent|avskedslunch|avskedsfest|"
    # Payment reminders and overdue notices: "Mahnung Quirin Habermehl", "Overdue invoice - Ylvi Brennecke".
    r"mahnung|zahlungserinnerung|payment\s+reminder|overdue\s+(?:invoice|notice|payment)|påminnelse\s+(?:om\s+)?faktura|"
    r"betalningspåminnelse|final\s+notice|letzte\s+mahnung|"
    # Complaints, investigations and incident reports about one person:
    # "Complaint about Ylvi Brennecke", "Utredning Quirin Habermehl".
    r"(?:concerns?|complaints?|notes|grievance)\s+(?:about|regarding|on)|allegations?\s+(?:about|regarding|against)|"
    r"klagomål\s+(?:på|om|mot)|anmälan\s+mot|beschwerde\s+(?:über|gegen)|vorwürfe\s+gegen|"
    r"(?:hr\s+|disciplinary\s+|workplace\s+)?investigation|utredning|untersuchung|whistleblower\s+report|"
    r"incident\s+report|harassment(?:\s+complaint)?|trakasserier|kränkande\s+särbehandling|belästigung|"
    # IT and HR tickets about one person: "Offboard Quirin Habermehl", "New hire: Ylvi Brennecke".
    r"pip(?=\s+(?:for|för|für)\s)|onboard|offboard|create\s+(?:an?\s+)?account|(?:user\s+)?account\s+(?:creation|setup)|"
    r"(?:laptop|equipment|hardware|phone|badge)(?=\s+(?:for|för|für)\s)|equipment\s+return|access\s+request|"
    r"revoke\s+access|remove\s+access|deactivate|disable\s+account|new\s+hire|nyanställd|ny\s+medarbetare|"
    r"neue[rn]?\s+mitarbeiter(?:in)?|"
    # Employment proofs and recommendations: "Anställningsbevis Ylvi Brennecke", "Letter of recommendation for …".
    r"employment\s+(?:verification|certificate|letter)|proof\s+of\s+(?:employment|income)|anställningsbevis|"
    r"arbeitsbescheinigung|arbeitgeberbescheinigung|letter\s+of\s+recommendation|recommendation\s+letter|"
    r"rekommendationsbrev|empfehlungsschreiben|salary\s+certificate|lönebesked|gehaltsnachweis|einkommensnachweis|"
    r"visa\s+invitation\s+letter|invitation\s+letter|inbjudningsbrev|"
    # Recruitment and probation records: "Interview feedback: Ylvi Brennecke", "Provanställning Quirin Habermehl".
    r"interview\s+(?:feedback|scorecard|debrief|evaluation|assessment)|intervjuanteckningar|"
    # "Technical interview - Quirin Habermehl", "Phone screen with Ylvi Habermehl", "Kandidat Quirin Habermehl", "Feedback zu Quirin Habermehl".
    r"(?:technical|phone|final|onsite|on-site|panel|culture|hiring\s+manager|second|first)\s+interview|phone\s+screen(?:ing)?|"
    r"kandidat(?:in)?|bewerber(?:in)?|applicant|feedback(?=\s+(?:zu|für|for|on|om|till)\s)|"
    # "Colloquio di lavoro Quirin Habermehl", "Entrevista de trabajo - Ylvi Habermehl", "Rozmowa kwalifikacyjna Quirin Habermehl".
    r"valutazione\s+delle\s+prestazioni|colloquio\s+(?:annuale|di\s+lavoro|conoscitivo|individuale)|"
    r"lettera\s+di\s+(?:referenze|raccomandazione|dimissioni|assunzione|licenziamento)|"
    r"entrevista\s+(?:de\s+(?:trabajo|emprego|trabalho)|laboral)|avaliação\s+de\s+desempenho|evaluaci[oó]n\s+del\s+desempeño|"
    r"carta\s+de\s+(?:demiss[aã]o|refer[eê]ncia|recomenda[cç][aã]o|renuncia|dimisi[oó]n)|"
    r"rozmowa\s+kwalifikacyjna|ocena\s+(?:pracownicza|okresowa|roczna)|świadectwo\s+pracy|wypowiedzenie(?:\s+umowy)?|"
    r"umowa\s+(?:zlecenie|o\s+dzieło)|entretien\s+d['’]embauche|entretien\s+(?:professionnel|individuel)|sollicitatiegesprek|"
    # "Jobintervju Quirin Habermehl", "Työhaastattelu - Ylvi Habermehl", "Životopis Quirin Habermehl", "Özgeçmiş Quirin Habermehl".
    r"jobintervju|jobsamtale|anbefalingsbrev|työhaastattelu|ansioluettelo|ansiluettelo|pracovní\s+smlouva|pohovor|výpověď|"
    r"životopis|[iİ]ş\s+sözleşmesi|mülakat|özgeçmiş|curr[ií]culo|curriculum|önéletrajz|életrajz|munkaszerződés|állásinterjú|"
    # "Výplatní páska Quirin Habermehl", "Bordro - Ylvi Habermehl", "Cedolino Quirin Habermehl", "Jaaropgaaf Quirin Habermehl".
    r"výplatní\s+páska|výplatnice|bordro|maaş\s+bordrosu|lønnslipp|lønnsslipp|pasek\s+wypłaty|pasek\s+płacowy|cedolino|"
    r"fizetési\s+jegyzék|bérjegyzék|jaaropgaaf|palkkatodistus|intervju(?=\s+[A-ZÅÄÖ])|referenstagning|"
    r"referenskontroll|vorstellungsgespräch|bewerbungsgespräch|probation(?:ary)?\s+(?:review|period|assessment)|"
    r"provanställning|probezeit(?:gespräch)?|einarbeitung|einarbeitungsplan|introduktion|introduktionsplan|referenz|referens|gehaltsverhandlung|gehaltsgespräch|löneförhandling|lönesamtal|lönesättning|"
    r"employment\s+(?:contract|agreement)|offer\s+letter|anställningserbjudande|contract|arbeitsvertrag|anstellungsvertrag|anställningsavtal|arbeitszeugnis|zeugnis|"
    r"termination|kündigung|uppsägning|personnel\s+file|personalakte|interview\s+notes|scorecard|"
    r"invoice\s+for|expense\s+report|travel\s+request|leave\s+request|sick\s+note|krankmeldung|"
    r"signed\s+nda|nda|non-disclosure\s+agreement|recording|inspelning|aufzeichnung|"
    # Absence, leave and health records about one person.
    r"sick\s+leave|sjukskrivning|sjukfrånvaro|sjukskriven|krankschreibung|arbeitsunfähigkeit|arrêt\s+maladie|"
    r"baja\s+médica|(?:parental|maternity|paternity|medical)\s+leave|föräldraledighet|föräldraledig|elternzeit|"
    r"mutterschutz|congé\s+(?:maternité|paternité|parental|maladie)|vab|out\s+of\s+office|ooo|vacation|urlaub|(?:semester|sjuk)(?=\s*[-–—:|])|pto|"
    r"rehab(?:ilitation)?\s+(?:meeting|plan)|rehabiliteringsmöte|rehabiliteringsplan|return\s+to\s+work(?:\s+plan)?|"
    r"bem-gespräch|wiedereingliederung(?:splan)?|medical\s+appointment|läkarbesök|läkartid|arzttermin|"
    r"pregnancy|graviditet|schwangerschaft|"
    # Union, party, religious and disability records about one person.
    r"fackmedlemskap|medlemsansökan|gewerkschaftsmitglied(?:schaft)?|partimedlem(?:skap)?|parteimitglied(?:schaft)?|"
    r"baptism|christening|dop|dopet|konfirmation|confirmation\s+of|bar\s+mitzvah|bat\s+mitzvah|"
    r"utträde\s+ur\s+svenska\s+kyrkan|kirchenaustritt|disability\s+(?:card|certificate)|handikappintyg|"
    r"schwerbehindertenausweis|therapy\s+notes|terapianteckningar|psychotherapy\s+notes|behandlingsplan|"
    # Police, court, immigration and social-services records about one person.
    r"polisanmälan|police\s+report|strafanzeige|anzeige\s+gegen|court\s+case|rättegång|gerichtsverfahren|"
    r"asylum\s+(?:application|case)|asylansökan|asylantrag|migrationsverket|ausländerbehörde|criminal\s+record|"
    r"belastningsregister(?:utdrag)?|führungszeugnis|restraining\s+order(?:\s+against)?|kontaktförbud|"
    r"orosanmälan|social\s+services|socialtjänsten|"
    # Contact records about one person.
    r"contact\s+info(?:rmation)?|contact\s+details|kontaktuppgifter|kontaktdaten|"
    # Pay, debt and collection records about one person.
    r"lön|salary|gehalt|skuld|debt\s+collection|inkasso|kronofogden|betalningsanmärkning|"
    r"betalningsföreläggande|faktura\s+till|invoice\s+to|lån\s+till|loan\s+to|"
    # A child's school and care records.
    r"förskola|förskolan|fritids|frånvaro|bvc|barnavårdscentral(?:en)?|elevhälsa|elevhälsomöte|föräldramöte|"
    r"iep(?:\s+meeting)?|parent-teacher\s+(?:conference|meeting)|klass\s+\d\w?|klasse\s+\d\w?|årskurs\s+\d|"
    # Medical records about one patient.
    r"patient(?:in)?|patientjournal|medical\s+records?|journalanteckning|prescriptions?|lab\s+results?|"
    r"provsvar|labbsvar|vaccination\s+(?:record|certificate)|vaccinationsintyg|impfpass|diagnos(?:is|e)?|remiss|"
    r"referral|x-ray|röntgen(?:svar)?|mri(?:\s+report)?|ct\s+scan|blood\s+test|blodprov|blutbild|"
    r"allergy\s+list|medication\s+list|läkemedelslista|medikationsplan|care\s+plan|vårdplan|befund|arztbrief|"
    r"arrêt\s+de\s+travail|parte\s+de\s+baja|certificato\s+di\s+malattia|lettre\s+de\s+liaison|carnet\s+de\s+santé|"
    r"dossier\s+médical|historia\s+clínica|cartella\s+clinica|informe\s+de\s+alta|lettera\s+di\s+dimissione|"
    r"patiëntendossier|medisch\s+dossier|epikrise|"
    # "Neschopenka Quirin Habermehl", "Sağlık raporu Ylvi Habermehl", "Orvosi igazolás Quirin Habermehl", "Wyniki badań Quirin Habermehl".
    r"neschopenka|lékařská\s+zpráva|lékařský\s+předpis|výsledky\s+(?:krve|vyšetření)|sağlık\s+raporu|[iİ]stirahat\s+raporu|"
    r"tahlil\s+sonuçları|orvosi\s+igazolás|táppénz|zaświadczenie\s+lekarskie|wyniki\s+badań|(?:e-?)?recepta|skierowanie|"
    r"epikris|discharge\s+summary|"
    # Employment decisions about one person.
    r"exit\s+interview|avgångssamtal|austrittsgespräch|performance\s+improvement\s+plan|salary\s+review|"
    r"compensation\s+review|lönesamtal|lönerevision|gehaltsgespräch|disciplinary(?:\s+meeting|\s+hearing)?|"
    r"written\s+warning|varning|abmahnung|hiring\s+decision|anställningsbeslut|befordran|"
    r"shortlist(?:ed)?|offer\s+(?:accepted|declined)\s+by|reference\s+for|"
    # Personal certificates, permits and letters.
    r"doctor'?s\s+note|medical\s+certificate|läkarintyg|ärztliches\s+attest|arbeitsunfähigkeitsbescheinigung|"
    r"visa\s+application|work\s+permit|residence\s+permit|arbetstillstånd|uppehållstillstånd|arbeitserlaubnis|"
    r"titre\s+de\s+séjour|permis\s+de\s+(?:séjour|travail)|permesso\s+di\s+soggiorno|permiso\s+de\s+(?:residencia|trabajo)|"
    r"autorización\s+de\s+residencia|autorização\s+de\s+residência|karta\s+pobytu|zezwolenie\s+na\s+pracę|"
    r"verblijfsvergunning|werkvergunning|oppholdstillatelse|opholdstilladelse|arbejdstilladelse|arbeidstillatelse|"
    r"visums?antrag|fiktionsbescheinigung|"
    r"aufenthaltstitel|(?:reference|recommendation|termination|dismissal|resignation)\s+letter|"
    r"uppsägningsbesked|kündigungsschreiben|certificate\s+of\s+employment|employment\s+certificate|"
    # Health, benefits and school portals show the patient, claimant or pupil:
    # "1177 Vårdguiden - Ylvi Brennecke", "MyChart - Quirin Habermehl", "Vklass - Emil Brennecke".
    r"(?:1177\s+)?vårdguiden|1177|journalen|mychart|doctolib|doktolib|kry|min\s+doktor|livi|"
    r"försäkringskassan|elternportal|skolplattformen|unikum|vklass|infomentor|schoolsoft|termin(?=\s+für\s)|"
    r"sdui|webuntis|schulmanager|classdojo|powerschool|seesaw|brightwheel|famly|schoology|librus|"
    r"itslearning|haldor|kita-?info-?app|omdöme|klassenbuch|åtgärdsprogram|förderplan|schülerakte|elevakt|"
    # Identity documents name their holder: "Passport - Ylvi Brennecke", "Körkort Quirin Habermehl".
    r"passport(?:\s+(?:scan|copy|photo|page))?|reisepass|"
    # "Občanský průkaz Quirin Habermehl", "Nüfus cüzdanı Ylvi Habermehl", "Személyi igazolvány Quirin Habermehl", "Žaloba Quirin Habermehl".
    r"občanský\s+průkaz|cestovní\s+pas|řidičský\s+průkaz|rodný\s+list|oddací\s+list|výpis\s+z\s+účtu|žaloba|"
    r"kimlik\s+kartı|nüfus\s+cüzdanı|pasaport|ehliyet|sürücü\s+belgesi|doğum\s+belgesi|evlilik\s+cüzdanı|hesap\s+özeti|dava\s+dilekçesi|"
    r"személyi\s+igazolvány|útlevél|jogosítvány|(?:születési|házassági)?\s*anyakönyvi\s+kivonat|(?:bank)?számlakivonat|"
    r"wyciąg\s+z\s+konta|akt\s+małżeństwa|pozew|"
    # "Nájemní smlouva Quirin Habermehl", "Vergi beyannamesi Ylvi Habermehl", "Bizonyítvány Quirin Habermehl", "PIT-37 Quirin Habermehl".
    r"nájemní\s+smlouva|kira\s+sözleşmesi|bérleti\s+szerződés|pit-?\d{2}|daňové\s+přiznání|vergi\s+beyannamesi|adóbevallás|"
    r"vysvědčení|karne|bizonyítvány|transkript|dyplom|öğrenci\s+belgesi|legitymacja\s+studencka|"
    r"zaświadczenie\s+o\s+zatrudnieniu|potvrzení\s+o\s+zaměstnání|çalışma\s+belgesi|munkáltatói\s+igazolás|passeport|pasaporte|passaporto|paspoort|paszport|identiteitskaart|henkilökortti|ajokortti|documento\s+de\s+identidad|tarjeta\s+de\s+residencia|codice\s+fiscale|burgerservicenummer|fødselsnummer|id[\s-]?card|id-?kort|legitimation|körkort|"
    r"driving\s+licen[cs]e|driver['’]?s\s+licen[cs]e|personalausweis|führerschein|bankid|"
    r"green\s+card|citizenship(?:\s+application)?|medborgarskap(?:sansökan)?|einbürgerung|naturali[sz]ation|"
    # Court papers and fines name the party: "Court summons - Ylvi Brennecke", "Parkeringsbot Quirin Habermehl".
    r"court\s+summons|summons|subpoena|stämning(?:sansökan)?|kallelse\s+till\s+(?:huvud)?förhandling|ladung|klageschrift|"
    r"gewaltschutz(?:antrag|verfahren|anordnung)|näherungsverbot|dépôt\s+de\s+plainte|politianmeldelse|"
    r"vittnesmål|förhörsprotokoll|vernehmungsprotokoll|affidavit|eidesstattliche\s+versicherung|sworn\s+statement|"
    r"statutory\s+declaration|"
    r"parking\s+(?:fine|ticket)|speeding\s+(?:fine|ticket)|parkeringsbot|felparkeringsavgift|fortkörningsböter|"
    r"strafzettel|bu(?:ß|ss)geldbescheid|criminal\s+record(?:\s+check)?|belastningsregister(?:utdrag)?|"
    r"utdrag\s+ur\s+belastningsregistret|führungszeugnis|"
    r"timesheet|tidrapport|stundenzettel|löneförhöjning|gehaltserhöhung|lohnerhöhung|"
    r"promotion\s+(?:case|packet|letter|nomination)|befordran|beförderung|compensation\s+(?:review|letter|statement|change)|"
    r"bonus\s+(?:letter|statement|payout)|equity\s+grant|(?:stock\s+)?option\s+grant|tjänstgöringsintyg|arbetsgivarintyg|tax\s+returns?|steuererklärung|deklaration|inkomstdeklaration|"
    r"skattedeklaration|warning\s+letter|varningsbrev|skriftlig\s+varning|abmahnung|severance(?:\s+(?:agreement|package|letter))?|"
    r"avgångsvederlag|abfindung(?:svereinbarung)?|aufhebungsvertrag|kontoutdrag|bank\s+statements?|kontoauszug|"
    r"borgensförbindelse|skuldsanering|schuldnerberatung|debt\s+collection\s+letter|bankruptcy\s+(?:filing|petition)|"
    r"relevé\s+de\s+compte|extracto\s+bancario|estratto\s+conto|rekeningafschrift|kontoudskrift|wyciąg\s+bankowy|"
    r"divorce(?:\s+papers)?|skilsmässa|scheidung|last\s+will|will\s+and\s+testament|power\s+of\s+attorney|"
    r"fullmakt|vollmacht|bouppteckning|estate\s+inventory|vårdnad(?:stvist)?|sorgerecht|"
    r"adoption\s+(?:papers|application|agreement)|adoptionsansökan|(?:death|birth|marriage)\s+certificates?|"
    r"vorsorgevollmacht|generalvollmacht|patientenverfügung|betreuungsverfügung|erbschein|erbvertrag|framtidsfullmakt|arvsintyg|arvskifte|dödsbevis|födelsebevis|personbevis|personligt\s+brev|lohnsteuerbescheinigung|kontrolluppgift|versicherungsverlauf|rentenauskunft|renteninformation|orange\s+kuvert|arbeidscontract|arbeidsovereenkomst|loonstrook|salarisstrook|ziekmelding|ontslag|ontslagbrief|lettre\s+de\s+licenciement|carta\s+de\s+despido|lettera\s+di\s+licenziamento|arbeidskontrakt|certificat\s+de\s+travail|attestation\s+(?:employeur|pôle\s+emploi|france\s+travail)|certificado\s+de\s+empresa|werkgeversverklaring|arbeidsgiverattest|solde\s+de\s+tout\s+compte|fiche\s+de\s+paie|bulletin\s+de\s+(?:salaire|paie)|functioneringsgesprek|beoordelingsgesprek|contrat\s+de\s+travail|bulletin\s+de\s+(?:paie|salaire)|fiche\s+de\s+paie|licenciement|entretien\s+annuel|attestation\s+de\s+travail|contrato\s+de\s+trabajo|nómina|despido|carta\s+de\s+despido|evaluación\s+de\s+desempeño|työsopimus|palkkalaskelma|palkkakuitti|sairauslomatodistus|lääkärintodistus|irtisanominen|kehityskeskustelu|työtodistus|arbeidsavtale|arbejdskontrakt|ansættelseskontrakt|ansettelseskontrakt|ansættelsesbevis|lønnsslipp|lønsseddel|lønseddel|lønnsoppgave|sykemelding|sygemelding|sykmelding|egenmelding|oppsigelse|opsigelse|avskjed|afsked|medarbeidersamtale|medarbejdersamtale|medarbejderudviklingssamtale|attest|arbeidsattest|vitnemål|eksamensbevis|foreldrepermisjon|barselsorlov|barselpermisjon|forældreorlov|sprechstunde|mottagning|einverständniserklärung|klassenfahrt|beurlaubung|nachteilsausgleich|schulbegleitung|schulbegleiter(?:in)?|integrationshilfe|schulassistenz|eingewöhnung|inskolning|kita-platz|kitaplatz|förskoleplats|schulanmeldung|skolval|elterngespräch|lehrergespräch|abholberechtigung|visum|blue\s+card|blaue\s+karte|meldebescheinigung|anmeldebestätigung|wohnsitzbescheinigung|vigselbevis|sterbeurkunde|geburtsurkunde|heiratsurkunde|"
    r"(?:academic|grade)\s+transcript|transcript\s+of\s+records|grade\s+report|examensbevis|diploma|abschlusszeugnis|"
    r"credit\s+report|kreditupplysning|schufa(?:[-\s]+auskunft)?|pension\s+statement|pensionsbesked|relevé\s+de\s+carrière|informe\s+de\s+vida\s+laboral|vida\s+laboral|estratto\s+(?:conto\s+)?contributivo|pensioenoverzicht|pensionsmeddelelse|certificat\s+de\s+scolarité|attestation\s+(?:caf|de\s+droits|de\s+paiement)|certificado\s+de\s+prestaciones|(?:attestazione|dichiarazione)\s+isee|kindergeldbescheid|elterngeldbescheid|rentenbescheid|insurance\s+claim|skadeanmälan|"
    # School records about one pupil.
    r"grades|betyg|(?:tjänstgörings|arbetsgivar|anställnings|läkar|sjuk)?intyg|report\s+card|absence\s+report|frånvaroanmälan|sjukanmälan|krankmeldung|"
    # Personal legal and credit matters.
    r"loan\s+application|mortgage\s+application|credit\s+application|låneansökan|kreditansökan|kreditantrag|"
    # Loans, insurance, vehicles and tax forms held by one person: "Lånelöfte Ylvi Brennecke", "W-2 Quirin Habermehl".
    r"bolåneansökan|lånelöfte|(?:loan|mortgage)\s+(?:agreement|approval|offer|statement)|darlehensvertrag|kreditvertrag|"
    r"insurance\s+(?:policy|certificate|card)(?!\s*[-–—|:]\s*Blue\s+(?:Cross|Shield))|försäkringsbrev|försäkringsbesked|versicherungsschein|versicherungspolice|"
    r"vehicle\s+(?:registration|title)|registreringsbevis|carte\s+grise|libretto\s+di\s+circolazione|kentekenbewijs|permiso\s+de\s+circulación|v5c|permis\s+de\s+conduire|patente\s+di\s+guida|rijbewijs|kørekort|førerkort|prawo\s+jazdy|carta\s+de\s+condução|carnet\s+de\s+conducir|permiso\s+de\s+conducir|fahrzeugschein|fahrzeugbrief|zulassungsbescheinigung|"
    r"pay\s+stubs?|w-?2|1099(?:-\w+)?|1040|"
    r"entlass(?:ungs)?brief|(?:röntgen|mrt|ct)?-?befund|pflegegrad|pflegegutachten|pflegeantrag|reha-?antrag|therapiebericht|physio|laborwerte|laborbefund|blutwerte|blutbild|blodprov|(?:doctor(?:'s)?|dentist|gp)\s+appointment|laborergebnis(?:se)?|labbsvar|zahnarzttermin|termin\s+(?:beim\s+)?zahnarzt|tandläkartid|tandläkarbesök|physiotherapie|sjukgymnastik|fysioterapi|ergotherapie|logopädie|psychotherapie|psykoterapi|patientenakte|überweisung(?=\s+für\s)\s+für|"
    r"testamente|testament|divorce|skilsmässa|scheidung|custody\s+agreement|vårdnadsavtal|bodelning|"
    r"prenup|prenuptial\s+agreement|äktenskapsförord|ehevertrag|"
    # Tenancy handovers: "Schlüsselübergabe Ylvi Brennecke", "Move-in inspection - Quirin Habermehl".
    r"schlüsselübergabe|nyckelöverlämning|key\s+handover|move-?(?:in|out)\s+inspection|einzugsprotokoll|auszugsprotokoll|"
    r"übergabeprotokoll|inflyttningsbesiktning|utflyttningsbesiktning|"
    # Lawsuits and child support about one person: "Lawsuit - Ylvi Brennecke", "Child support - Quirin Habermehl".
    r"lawsuit(?=\s*[-–—:|])|child\s+support|underhållsbidrag|"
    # Medical history of one patient: "Medical history - Ylvi Brennecke", "Krankengeschichte Quirin Habermehl".
    # Allergy titles list allergens ("Allergies: Peanuts Tree Nuts"), so they are not a cue.
    r"medical\s+history|krankengeschichte|sjukdomshistorik|"
    # Customer accounts and signed-in profile pages: "Kundenkonto Ylvi Brennecke", "My account - Quirin Habermehl", "Benutzer: Ylvi Brennecke".
    # A bare "Profile" or "User" only leads the title: in "Ylvi Brennecke | Profile | Stack Overflow" the site follows it.
    r"kundenkonto|kundkonto|customer\s+account|versicherungsnummer|"
    r"(?:(?:mein|meine|mitt|min|my)\s+(?:konto|account|profil|profile|sida|seite)|(?<![^\n])(?:account|profil|profile|user|benutzer(?:in)?|användare|nutzer(?:in)?))(?=\s*[-–—:|])|"
    # Race bibs, results and personal training of one athlete: "Startnummer: Ylvi Brennecke", "Personal trainer Quirin Habermehl".
    r"startnummer(?=\s*[-–—:|]|\s+(?:für|för|for)\s)|race\s+results|personal\s+trainer|"
    # A child's school start, registrations, camps and lessons: "Einschulung Quirin Habermehl", "Ridlektion Ylvi Brennecke".
    r"einschulung|skolstart|(?:kita|schul|kindergarten|vereins?|\w{2,20}verein)[-\s]?anmeldung|skolanmälan|förskoleanmälan|"
    r"sommerlager|ferienlager|sommarläger|summer\s+camp(?:\s+registration)?|camp\s+registration|"
    r"reitstunde|ridlektion|schwimmkurs|swim(?:ming)?\s+lessons?|recital|klavierabend|"
    # "Simskola Ylvi Brennecke", "Fußballtraining Quirin Habermehl", "Training plan - Quirin Habermehl".
    r"simskola|simlektion|(?:piano|gitarr|fiol|sång)lektion|(?:fußball|fussball|tennis|schwimm)training(?!\s+mit\s)|fotbollsträning(?!\s+med\s)|training\s+plan|"
    # Travel documents issued to one traveller.
    r"boarding\s+pass|boardingkort|bordkarte|carte\s+d'embarquement|tarjeta\s+de\s+embarque|e-?ticket|"
    r"(?:flight\s+|travel\s+)?itinerary|resplan|reiseplan|check-?in|incheckning|"
    # Bookings and travel permits for one traveller: "Flight booking - Ylvi Brennecke", "ESTA application Quirin Habermehl".
    # Places and companies follow these too ("Car rental Los Angeles"), so a dash, colon or "for" must come first.
    r"(?:flight\s+(?:booking|confirmation|reservation)|flugbuchung|flygbokning|esta(?:\s+application)?|eta\s+application|"
    r"car\s+rental|rental\s+car|mietwagen(?:buchung)?|hyrbil(?:sbokning)?)(?=\s*[-–—:|]|\s+(?:for|för|für)\s)|"
    # Signed agreements with one person: "Completed: Agreement with Quirin Habermehl", "Avtal Ylvi Brennecke - Scrive".
    r"(?:agreement|contract|avtal|vertrag|vereinbarung)(?=\s+(?:with|med|mit)\s)\s+(?:with|med|mit)|"
    r"(?:avtal|vertrag|agreement|contract)(?=\s+\S+\s+\S+\s*[-–—|]\s*(?:scrive|oneflow|penneo|assently|docusign|adobe\s+sign)\b)|"
    # Celebrations and condolences for one person: "Baby shower - Ylvi Brennecke", "Kondoleans Quirin Habermehl".
    # Clinical and therapy records: "Session notes - Ylvi Brennecke", "Behandlungsplan Quirin Habermehl".
    r"session\s+notes|progress\s+notes|patient\s+(?:chart|file|record|summary)|intake\s+(?:form|notes|assessment)|"
    r"behandlungsplan|behandlingsplan|vårdplanering|vaccinationskort|vaccinationsintyg|impfbescheinigung|"
    r"anamnes|anamnese|befund(?:bericht)?|röntgensvar|remissvar|"
    r"surprise\s+party|baby\s+shower|bridal\s+shower|condolence\s+card|sympathy\s+card|get\s+well\s+card|"
    r"kondoleans(?:kort)?|beileidskarte|gift\s+ideas?|presenttips|geschenkideen|"
    r"(?:booking|reservation|order)\s+confirmation|bokningsbekräftelse|orderbekräftelse|buchungsbestätigung|"
    r"reservierungsbestätigung|bestellbestätigung|confirmation\s+de\s+réservation|"
    # Housing, utility and membership records for one person.
    # Housing applications and moves: "Rental application - Ylvi Brennecke", "Flyttanmälan Quirin Habermehl".
    r"(?:rental|tenant|tenancy|housing|apartment)\s+application|hyresansökan|bostadsansökan|mieterselbstauskunft|"
    r"mietbewerbung|wohnungsbewerbung|moving\s+checklist|flyttanmälan|flyttchecklista|ummeldung|"
    r"(?:change\s+of\s+address|address\s+change)|adressändring|adressänderung|"
    r"lease\s+agreement|rental\s+agreement|tenancy\s+agreement|hyresavtal|hyreskontrakt|mietschuldenfreiheitsbescheinigung|(?:mieter)?selbstauskunft|mietkaution|kaution|(?:neben|betriebs)kostenabrechnung|mietminderung|mieterhöhung|hyresavi|hyreshöjning|wohnungsgeberbestätigung|(?:unter)?mietvertrag|reisekosten(?:abrechnung)?|utlägg|zeiterfassung|tidrapport|überstunden|dienstplan|schichtplan|abwesenheit|pip|performance\s+improvement\s+plan|grievance|notice\s+period|(?:contractor|consulting|freelance)\s+agreement|zuwendungsbestätigung|spendenquittung|spendenbescheinigung|gåvobevis|beitragsrechnung|mitgliedsbeitrag|austritt|tischreservierung|hotelbuchung|unfallbericht|unfallmeldung|schadensmeldung|schadenmeldung|accident\s+report|incident\s+report|anhörungsbogen|polizeibericht|zeugenaussage|witness\s+statement|elster|grundsteuer(?:bescheid)?|nebenkosten|rentenantrag|alg(?:-?\s*(?:i|ii|1|2))?\s+antrag|pflegegeld|bafög(?:-?antrag)?|hundehaftpflicht|tierarzt(?:rechnung|\s+rechnung)|mutterpass|vaterschaftsanerkennung|sorgerechtserklärung|unterhalt(?:svorschuss)?|namensänderung|adoptionsantrag|adoptionsverfahren|pflegekind|jugendamt|mandant|lohnkonto|personalbogen|personalfragebogen|sozialversicherungsausweis|sv-meldung|steuer-id|steueridentifikationsnummer|bankverbindung|iban|stundenplan|fahrschule|führerscheinprüfung|musikschule|(?:klavier|gitarren|geigen|schwimm|musik)unterricht|nachhilfe|kursbestätigung|teilnahmebestätigung|teilnahmezertifikat|certificate\s+of\s+(?:completion|attendance|participation)|urkunde|(?:verkehrs)?wertgutachten|schadensgutachten|exposé|expose|notartermin|notarvertrag|grundbuchauszug|finanzierungsbestätigung|kreditzusage|baufinanzierung|energieausweis|hochzeitseinladung|trauzeug(?:e|in)|tischordnung|danksagung|traueranzeige|todesanzeige|nachruf|obituary|in\s+memoriam|gedenkseite|celebration\s+of\s+life|minnesord|minnessida|memorial\s+page|beerdigung|funeral|trauerfeier|gästeliste|zweitgespräch|probearbeiten|assessment\s+center|vertragsangebot|rejection\s+letter|anmeldebogen|aufnahmeantrag|aufnahmebogen|stammdatenblatt|notfallkontakt|patientenbogen|anamnesebogen|registration\s+form|abschiedsgeschenk|wunschliste|bewerbungsfoto|referenzschreiben|jahresgespräch|feedbackgespräch|zielvereinbarung(?:sgespräch)?|sonderurlaub|tjänstledighet|sjukintyg|versetzung(?:santrag)?|kündigungsschutzklage|freistellung|resturlaub|teilzeitantrag|home-?office-?antrag|nebentätigkeit(?:santrag)?|bem-?gespräch|arbeitsunfall|dienstwagen|firmenhandy|laptop-?rückgabe|zugangsdaten|account-?sperre|rückkehrgespräch|überweisung|treatment\s+plan|krankenakte|schulzeugnis|immatrikulationsbescheinigung|studienbescheinigung|exmatrikulationsbescheinigung|antagningsbesked|betygsutdrag|relevé\s+de\s+notes|bulletin\s+scolaire|certificado\s+de\s+notas|boletín\s+de\s+notas|cijferlijst|karakterutskrift|świadectwo\s+(?:ukończenia|szkolne|dojrzałości)|report\s+card|abiturzeugnis|entschuldigung\s+schule|entschuldigungsschreiben|kitagutschein|aufenthaltserlaubnis|niederlassungserlaubnis|einbürgerungsantrag|flugticket|bonitätsauskunft|kontoauszüge|pfändung|privatinsolvenz|credit\s+check|strafbefehl|vorladung|gerichtstermin|scheidungsantrag|mahnbescheid|räumungsklage|einstweilige\s+verfügung|kontaktverbot|court\s+date|custody\s+(?:hearing|agreement|order)|heimplatz|pflegeheimplatz|gdb[-\s]antrag|hilfsmittelantrag|färdtjänst|disability\s+claim|sterbebegleitung|palliativversorgung|versicherungsfall|leistungsantrag|schadenfall|kfz-?schaden|fahrverbot|mpu-?gutachten|försäkringsärende|parkeringsböter|fortkörning|lebensversicherung|berufsunfähigkeit(?:sversicherung|santrag)?|hochzeitsfotos|babyfotos|kommunion|studentfirande|geburtsanzeige|bachelor(?:ette)?\s+party|junggesell(?:en|innen)abschied|polterabend|verlobung|engagement\s+party|retirement\s+party|farewell\s+party|abschiedsfeier|übergabeprotokoll|wohnungsübergabe|wohnungsbesichtigung|untermieter(?:in)?|nachsendeauftrag|andrahandsuthyrning|move-?out\s+inspection|tenancy\s+agreement|kontoeröffnung|kontoschließung|kontovollmacht|depotübertrag|erbschaft|nachlass(?:verzeichnis)?|pflichtteil|schenkung(?:svertrag)?|dödsbo|gåvobrev|samboavtal|probate|inheritance|trust\s+deed|therapiesitzung|paartherapie|familienberatung|erziehungsberatung|suchtberatung|samtalsterapi|counsel(?:l)?ing(?:\s+session)?|therapy\s+session|beratungstermin|erstgespräch|kennenlerngespräch|coaching(?:\s+session|termin|-?gespräch)|mentoring\s+session|kontrolltermin|nachsorgetermin|follow-?up\s+(?:call|meeting)|consultation\s+call|probetraining|vereinsanmeldung|spielerpass|trainingsplan|spielerprofil|spielerpass|spelarprofil|spelarlicens|player\s+profile|athlete\s+profile|ernährungsplan|fitnessvertrag|schwimmkurs|babyschwimmen|ferienlager|ferienbetreuung|summer\s+camp|kindergeburtstag|playdate|babysitter|nanny|tutor|(?:wedding\s+)?photographer|realtor|(?:real\s+)?estate\s+agent|mäklare|(?:venmo|paypal|revolut|vipps|mobilepay|zelle|cash\s+app|swish)(?=\s*:)|membership\s+(?:renewal|card|application)|(?:mitglieds|vereins)beitrag|medlemsavgift|bibliotheksausweis|parking\s+permit|parkausweis|anwohnerparkausweis|parkeringstillstånd|(?:car|auto|motor|home|life|health|travel)\s+insurance(?:\s+policy)?|kfz-versicherung|bilförsäkring|(?:academic\s+)?transcript|enrol(?:l)?ment\s+confirmation|studieintyg|betygsutdrag|sleepover|spieltreffen\s+mit|übernachtungsparty|1:1\s+notes|one-on-one(?:\s+notes)?|peer\s+feedback|360(?:°|\s+degree)?\s+(?:review|feedback)|(?:performance|talent|rating)\s+calibration|skip[-\s]level(?:\s+(?:meeting|notes))?|prescription\s+(?:refill|renewal|request)|rezeptanforderung|folgerezept|receptförnyelse|babysitting|(?:daycare|nursery|preschool|kindergarten)\s+(?:enrol(?:l)?ment|application|registration)|hort[-\s]anmeldung|first\s+(?:holy\s+)?communion|erstkommunion|kommunion|namngivning(?:sceremoni)?|firmung|interview(?=\s*[-–—:|])|take-?home\s+(?:assignment|exercise|test)|offer\s+(?:approval|details|call)|allergy\s+(?:form|plan|action\s+plan)|medication\s+(?:consent|form|authori[sz]ation)|allergieformular|allergiformulär|hämtningsfullmakt|lawyer|accountant|rent\s+from|miete\s+von|hyra\s+från|(?:security\s+|rental\s+)?deposit|depositum|nödkontakt|next\s+of\s+kin|närmast\s+anhörig|(?:tennis|padel|squash|badminton)\s+court\s+booking|(?:golf\s+)?tee\s+time\s+with|expenses|expense\s+claims?|spesenabrechnung|vet(?:erinary)?\s+(?:appointment|visit|bill)|veterinärbesök|pet\s+insurance|djurförsäkring|tierversicherung|(?:apartment|flat|house|property)\s+viewing|lägenhetsvisning|thank[-\s]you\s+(?:note|card|letter)(?:\s+(?:for|to))?|tackkort(?:\s+till)?|tackbrev(?:\s+till)?|dankeskarte(?:\s+(?:an|für))?|dankesbrief(?:\s+(?:an|für))?|neighbou?r|granne|harassment\s+complaint\s+against|beschwerde\s+gegen|klagomål\s+mot|anmälan\s+mot|(?:covid(?:-19)?|pcr|antigen|corona|rapid)[-\s]?test(?:\s+results?|\s*ergebnis)?|field\s+trip\s+(?:consent|form|permission)|(?:airport|station)\s+(?:pick-?up|transfer)|flughafentransfer|flygplatstransfer|taufe|retirement\s+of|christening\s+of|coffee\s+chat|visa\s+sponsorship(?:\s+for)?|invoice\s+from|hairdresser|barber|mentor|(?:parent[-\s])?teacher\s+(?:meeting|conference)|driving\s+instructor|fahrlehrer(?:in)?|trafiklärare|(?:piano|guitar|violin|cello|drum|singing|voice|music|swim(?:ming)?|driving)\s+(?:teacher|lessons?)|pianolärare|tagesmutter|dog\s+walker|dog\s+sitter|pet\s+sitter|cat\s+sitter|house\s+sitter|hundesitter(?:in)?|katzensitter(?:in)?|hundvakt|kattvakt|djurvakt|cleaner|putzfrau|putzhilfe|haushaltshilfe|reinigungskraft|städhjälp|städerska|handwerker|hantverkare|nachhilfelehrer(?:in)?|läxhjälp|au-?pair|vorsorgeuntersuchung|schuleingangsuntersuchung|mammographie|darmspiegelung|praktikumsvertrag|werkstudentenvertrag|minijob-?vertrag|honorarvertrag|freelancer-?vertrag|geheimhaltungsvereinbarung|vertragsverlängerung|änderungsvertrag|praktikumszeugnis|praktikumsbescheinigung|internship\s+agreement|contract\s+renewal|kündigungsbestätigung|eigenkündigung|praktikavtal|kinderzuschlag|grundsicherung|sozialhilfe|mutterschaftsgeld|försörjningsstöd|a-kassa|child\s+benefit|universal\s+credit|housing\s+benefit|jobseeker'?s?\s+allowance|unemployment\s+claim|benefit\s+claim|sanktion\s+jobcenter|geburtsplan|kinderwunsch(?:behandlung)?|ivf-?behandlung|fehlgeburt|birth\s+plan|förlossning|mödravård|allergietest|adhs-?diagnostik|autismus-?diagnostik|frühförderung|mutter-?kind-?kur|steuernummer|sozialversicherungsnummer|rentenversicherungsnummer|krankenversichertennummer|personnummer|samordningsnummer|national\s+insurance\s+number|passnummer|ausweisnummer|kundennummer|mitgliedsnummer|carte\s+vitale|tessera\s+sanitaria|tarjeta\s+sanitaria|sjukförsäkringskort|zorgpas|sundhedskort|carnet\s+de\s+(?:vacunación|vaccination)|libretto\s+vaccinale|u-heft|notfallausweis|organspendeausweis|blutspendeausweis|versichertenkarte|gesundheitskarte|kreditkarte|girokonto|sparbuch|kontonummer|pin-?brief|recovery\s+codes|lastschrift|ratenzahlung(?:svereinbarung|splan)?|avbetalningsplan|referensbrev|motivationsschreiben|lettre\s+de\s+(?:motivation|recommandation)|carta\s+de\s+(?:recomendación|presentación|motivación)|lettera\s+(?:di\s+(?:presentazione|raccomandazione)|motivazionale)|statement\s+of\s+purpose|personal\s+statement|hundesteuer(?:bescheid)?|underhållsstöd|aktivitetsersättning|sjukersättning|aktivitetsstöd|etableringsersättning|omvårdnadsbidrag|merkostnadsersättning|heimvertrag|pflegevertrag|pflegeheim(?:antrag|platz)?|biståndsbeslut|hemtjänst(?:beslut)?|särskilt\s+boende|lss(?:-|\s+)beslut|assistansersättning|nursing\s+home|eingliederungshilfe|(?:rollstuhl|hörgeräte?)(?:antrag|verordnung)|abholvollmacht|betreuungsvertrag|hortvertrag|kita-?vertrag|schulbescheinigung|schülerausweis|fritidsplacering|förskoleplacering|barnomsorgsavgift|pickup\s+authori[sz]ation|student\s+id(?:\s+card)?|duldung|folkbokföring(?:sbevis|sintyg|sutdrag)?|belastningsregisterutdrag|unfallanzeige|parkeringsbot|parkingbot|felparkeringsavgift|ordningsbot|gerichtsurteil|vollstreckungsbescheid|pfändungsbeschluss|halbjahreszeugnis|jahreszeugnis|elternbrief|slutbetyg|permission\s+slip|enrol(?:l)?ment\s+form|kita-?anmeldung|förskoleansökan|lehrvertrag|ausbildungsvertrag|zwischenzeugnis|wohnberechtigungsschein|eviction\s+notice|räumungsklage|vräkningsbeslut|(?:ärztliches|medizinisches|psychologisches|psychiatrisches|neurologisches)\s+gutachten|(?:pflege|md|mdk)-?gutachten|konsiliarbericht|heilmittelverordnung|psykologutlåtande|autism\s+assessment|dödsannons|kondolenz(?:schreiben|karte|brief)?|namnbyte|namnändring|faderskapsbekräftelse|föräldraskapsbekräftelse|avis\s+d['’]imposition|acte\s+de\s+(?:naissance|mariage|décès)|carte\s+d['’]identité|carta\s+d['’]identità|certificado\s+de\s+(?:nacimiento|matrimonio|defunción|empadronamiento)|declaración\s+de\s+la\s+renta|informe\s+médico|receta\s+médica|ordonnance\s+médicale|busta\s+paga|geboorteakte|huwelijksakte|uittreksel\s+brp|belastingaangifte|huurcontract|doktersverklaring|fødselsattest|vielsesattest|skatteopgørelse|skattemelding|lejekontrakt|contrat\s+de\s+(?:location|bail)|quittance\s+de\s+loyer|état\s+des\s+lieux|dossier\s+de\s+location|attestation\s+d['’]hébergement|justificatif\s+de\s+domicile|contrato\s+de\s+alquiler|recibo\s+de\s+alquiler|ricevuta\s+(?:dell['’]\s*)?affitto|certificato\s+di\s+residenza|huurovereenkomst|mietbescheinigung|husleiekontrakt|lægeerklæring|legeerklæring|certidão\s+de\s+(?:nascimento|casamento|óbito)|holerite|recibo\s+de\s+vencimento|contrato\s+de\s+(?:arrendamento|trabalho)|atestado\s+médico|declaração\s+de\s+irs|cartão\s+de\s+cidadão|akt\s+(?:urodzenia|małżeństwa|zgonu)|odcinek\s+wypłaty|umowa\s+o\s+pracę|umowa\s+najmu|zwolnienie\s+lekarskie|zaświadczenie\s+lekarskie|dowód\s+osobisty|zeznanie\s+podatkowe|certificato\s+(?:di\s+(?:nascita|matrimonio|morte)|medico)|contratto\s+di\s+(?:lavoro|affitto|locazione)|dichiarazione\s+dei\s+redditi|social\s+security\s+card|marriage\s+licen[cs]e|p60|p45|council\s+tax\s+bill|dbs\s+check|nhs\s+letter|(?:medicaid|snap)\s+application|immuni[sz]ation\s+record|form\s+i-9|green\s+card\s+renewal|paystubs?|(?:einkommen|erbschaft|schenkung)s?teuer(?:erklärung|bescheid)|au-bescheinigung|arbeitsunfähigkeitsbescheinigung|überweisungsschein|journalkopia|journalutdrag|referral\s+letter|röntgen(?:bild|befund)|zahnarztrechnung|tandläkarräkning|sorgerecht(?:sverfügung|santrag|sbeschluss|svereinbarung)?|umgangsrecht|umgangsvereinbarung|unterhalts(?:vereinbarung|titel|bescheid|vorschuss|berechnung)|vårdnadstvist|umgängesavtal|underhållsbidrag|child\s+support\s+(?:order|agreement|payment)|anställningsintervju|referenzcheck|referenscheck|reference\s+check|organspende(?:ausweis|erklärung)|donationskort|living\s+will|advance\s+(?:directive|care\s+plan)|health\s*care\s+proxy|dnr\s+order|scheidungsurkunde|abstammungsurkunde|taufschein|taufurkunde|konfirmationsurkunde|firmungsurkunde|personenstandsurkunde|lebenspartnerschaftsurkunde|dopbevis|skilsmässodom|divorce\s+(?:certificate|decree)|death\s+certificate|baptism(?:al)?\s+certificate|ausweis(?:kopie|scan)?|krankenkassenkarte|id\s+(?:front|back|card)|lohnzettel|gehaltszettel|lohnstreifen|(?:kindergeld|elterngeld|wohngeld|bafög|bürgergeld|pflegegeld|krankengeld|arbeitslosengeld)bescheid|form\s+1099(?:-[a-z]{3,4})?|1099(?:-[a-z]{3,4})?\s+form|1099-(?:nec|misc|int|div|k|r|b|g)|zeugniskonferenz|klassenkonferenz|504\s+plan|skolskjuts|abholschein|impfausweis|impfpass|vaccinationskort|allergiepass|e-rezept|e-recept|darlehen|mitgliedsantrag|medlemsansökan|darlehensvertrag|privatdarlehen|schulden|schuldschein|skuldebrev|kreditavtal|loan\s+agreement|andrahandskontrakt|andrahandsavtal|kfz-versicherung|autoversicherung|bilförsäkring|hemförsäkring|hausratversicherung|nachmieter(?:in)?|"
    r"(?:electricity|utility|water|gas|phone|internet)\s+bill|elräkning|stromrechnung|"
    r"(?:gym\s+)?membership(?:\s+card)?|medlemskort|medlemskap|mitgliedskarte|mitgliedschaft|library\s+card|lånekort"
)
# Words that describe a document rather than name its subject:
# "Passport_Renewal_Form.pdf", "NDA_Mutual_Template.docx".
_DOCUMENT_WORDS = frozenset(
    "form forms renewal application template templates guidelines guide policy checklist scan copy front back "
    "seiten portal konto inloggning auskunft kostenlos gratis universitet universität university högskola hochschule "
    "college gymnasium supplement region regionen landsting buchung buchungen neue neuer termine rights holder "
    "holders requirements eligibility dagens nyheter tidning zeitung news bahn airlines airways railways telekom telecom mall mallar vorlage kollektivavtal hyresrätt bostadsrätt werte normalwerte bürgeramt einwohnermeldeamt bürgerbüro rathaus production staging database databases windows defender server servers environment repository statens offentliga kommunens regeringens "
    "drug drugs disease diseases disorder disorders syndrome symptoms treatment treatments pharmacy pharmacies "
    "apotek apotheke coverage codes infection cancer diabetes schedule schema stad kommun höstlov sportlov "
    "jullov sommarlov påsklov lov ferien features sidor credit permit permits work visa visas "
    "kyrkan kyrka church kirche församling inbjudan inbjudningar invitation invitations "
    "signed final draft request instructions process brand sample example blank mutual standard version "
    "overview summary handbook manual requirements requirement damage status fees deadline deadlines faq tips "
    "documents rules portal tracker modern professional simple creative minimal minimalist clean basic ats "
    "elegant executive classic term terms termin semester spring autumn fall winter summer "
    "mobile app online help weekend trip ideas wallet desk counter tier gold silver platinum bronze options "
    "option leasing plan plans pricing".split()
)
# A double-barrelled surname stays whole: "Lönesamtal Åsa Öberg-Ståhl".
# "Ausländerbehörde Termin Quirin Habermehl": an appointment label before the name.
_LEADING_LABEL_WORDS = frozenset(
    "termin termine appointment tid besuch besök bewerbung initiativbewerbung ansökan application "
    # "Arbeitszeugnis Herr Quirin Habermehl", "Krankmeldung Sohn Quirin Habermehl": the same person as without the label.
    "herr herrn frau mr mrs ms miss sohn tochter son daughter dotter kind child".split()
)
_HR_DOCS_GROUPED = _grouped_alternation(_HR_DOCS)
# Venue words that open a place's own name ("Hotel Sacher Wien", "Restaurant Lindenhof").
_VENUE_HEAD_WORDS = frozenset(
    "hotel hotell hostel motel resort gasthof gasthaus restaurant ristorante trattoria café cafe bar "
    "camping campingplatz ferienwohnung ferienhaus stuga vandrarhem villa".split()
)
# "Quirin O'Brien", "Ylvi D’Angelo", "Quirin McHabermehl": a prefix joined to a capitalised surname.
_HR_WORD = r"(?:(?:[OD]['’]|Ma?c)(?=[A-ZÀ-ÖØ-Þ]))?" + _REPLY_AUTHOR_WORD + r"(?:-[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+)*"
_HR_NAME = _HR_WORD + r"(?:\s" + _HR_WORD + r"){1,2}"
# A date, period or version between the document word and the name: "Lohnabrechnung Dezember 2025 Quirin Habermehl",
# "Lohnabrechnung 12/2025 - Ylvi Habermehl", "Lebenslauf v2 Quirin Habermehl", "Lohnabrechnung #4 Ylvi Habermehl".
_HR_MONTHS = (
    r"january|february|march|april|may|june|july|august|september|october|november|december|"
    r"januar|februar|märz|mai|juni|juli|oktober|dezember|januari|februari|mars|maj|augusti|"
    r"janvier|février|avril|juin|juillet|août|septembre|octobre|novembre|décembre|"
    r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|"
    r"gennaio|febbraio|aprile|maggio|giugno|luglio|settembre|ottobre|dicembre|maart|mei|augustus"
)
_HR_DOC_INFIX = (
    r"(?:\s+(?:(?i:" + _HR_MONTHS + r")\s+)?(?:19|20)\d{2}|\s+\d{1,2}[./-](?:19|20)?\d{2}|\s+[vV]\d{1,2}|\s+#\d{1,4}"
    r"|\s+(?i:" + _HR_MONTHS + r"))?"
)
_HR_DOC_NAME_RE = re.compile(
    r"(?i:(?<![\w])(?:" + _HR_DOCS_GROUPED + r"))(?P<sep>" + _HR_DOC_INFIX + r"\s*[-–—:|]\s*|" + _HR_DOC_INFIX + r"\s+(?:for|für|för|pour|para|an(?:\s+(?:die|den))?|to|till|von|från|fra|van|of|mit|med|with|avec|con|met|zu|om|on|auf)\s+|" + _HR_DOC_INFIX + r"\s*[(\[]\s*|" + _HR_DOC_INFIX + r"\s+)"
    r"(?P<name>" + _HR_NAME + r")(?=\s*(?:$|[-–—|().,;:\]]|\d)|\s(?:an|bei|hos|at|to|till)\s(?-i:[A-Z])|\s(?:åk|klass|Klasse|class|grade)\s|\s(?:KW|kw|v\.|vecka|week|wk)\s?\d|\s(?-i:[A-Z][A-Z0-9]{1,2})\s?\d{1,4}(?!\w)|\s(?:v\d{1,2}|Q[1-4]|(?:DE|EN|SV|FR|ES|IT|NL|DA|NO|FI)(?=\s*(?:$|[-–—|(.,;]))|fristlos|ordentlich|final|draft|updated|signed|scan|copy|unterschrieben|entwurf|kopie|englisch|deutsch|english|german|svenska|engelska|tyska|neu|new)(?![\w])|\s(?:januari|februari|mars|april|maj|juni|juli|augusti|september|oktober|november|december|skolan|förskolan|fritids|jobbet|idag|imorgon|igår|schule|kita|heute|morgen|gestern|school|daycare|today|tomorrow|yesterday|tonight)(?![\w]))"
    r"|(?:^|(?<=[\s:|/\\]))(?P<name2>" + _HR_NAME + r")(?=(?:\s\((?:åk|klass|Klasse|class|grade)\s?\w{1,3}\))?\s*[-–—:|]\s*(?i:" + _HR_DOCS_GROUPED + r")(?![\w])"
    # A forwarded or replied application: "Fwd: Ylvi Brennecke CV", "Re: Quirin Habermehl application".
    r"|\s+(?i:cv|resume|résumé|lebenslauf|ansökan|bewerbung|application|candidature|candidatura)(?:\s+\d{4})?\s*$"
    # A life event after the name ends the title: "Quirin Habermehl birthday", "Ylvi Brennecke 40th birthday", "Quirin Habermehl farewell lunch".
    r"|\s+(?i:(?:\d{1,3}(?:st|nd|rd|th|\.)?\s+)?(?:birthday|födelsedag)(?:\s+(?:party|dinner|lunch|gift|card|kalas|fika))?|"
    r"farewell(?:\s+(?:party|lunch|drinks|card|gift|fika))?|retirement(?:\s+party)?|avtackning|leaving\s+(?:party|drinks|do)|housewarming(?:\s+party)?|wedding(?:\s+(?:party|reception|shower))?|(?:baby|bridal)\s+shower|christening|baptism|graduation(?:\s+party)?|complaint|grievance|(?:zurück)?rufen|anrufen|abholen|treffen|fragen|anschreiben|kontaktieren|erinnern|einladen)\s*$"
    # A saved file named with spaces: "Quirin Habermehl CV.pdf", "Ylvi Brennecke Resume 2026.docx".
    r"|\s+(?i:cv|resume|résumé|lebenslauf|cover\s+letter|payslip|contract|passport)(?:\s+\d{4})?\.(?i:pdf|docx?|odt|pages|jpe?g|png))"
)
# Any document word joined to a name in a file name: "Geboorteakte_Ylvi_Habermehl.pdf",
# "Ratenzahlung-Ylvi-Habermehl.pdf", "Ylvi_Habermehl_Sorgerecht.pdf".
_HR_FILE_WORD = r"(?:(?:[OD]['’]|Ma?c)(?=[A-ZÀ-ÖØ-Þ]))?[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+"
# "Lebenslauf_Quirin_HABERMEHL.pdf", "HABERMEHL_Quirin_CV.pdf": a shouted surname in a file name.
_HR_FILE_UPPER = r"[A-ZÀ-ÖØ-Þ]{3,30}(?![a-zà-öø-ÿ])"
_HR_FILE_PARTICLE = r"(?:von|van|de|del|della|da|di|du|zu|af|ter|dos|das)"
_HR_DOC_FILE_RE = re.compile(
    r"(?i:(?<![A-Za-z])(?:" + _HR_DOCS_GROUPED + r"))[_-](?:(?:19|20)\d{2}(?:[_-]\d{2})?[_-]|[vV]\d{1,2}[_-]|(?i:" + _HR_MONTHS + r")[_-])?"
    r"(?P<name>" + _HR_FILE_WORD + r"(?P<j>[_-])(?:" + _HR_FILE_PARTICLE + r"(?:(?P=j)(?:der|den|la|le|los|las))?(?P=j))?"
    r"(?:" + _HR_FILE_WORD + r"|" + _HR_FILE_UPPER + r")(?:(?P=j)(?!(?i:" + _HR_MONTHS + r"|jan|feb|mar|apr|jun|jul|aug|sept?|oct|okt|nov|dec|dez)(?:[_.\- ]|$))" + _HR_FILE_WORD + r")?)"
    r"(?=[_.\- ]|$)"
    r"|(?<![\w-])(?P<name2>(?:" + _HR_FILE_WORD + r"|" + _HR_FILE_UPPER + r")(?P<k>[_-])" + _HR_FILE_WORD + r"(?:(?P=k)" + _HR_FILE_WORD + r")?)"
    r"(?=(?P=k)(?i:" + _HR_DOCS_GROUPED + r")(?:[_.\-]|$))"
)
# A job application subject naming the candidate: "AW: Bewerbung als Entwickler – Quirin Habermehl",
# "Application for Senior Engineer - Ylvi Habermehl", "Fwd: Bewerbung Quirin Habermehl", "Bewerbung (Quirin Habermehl)".
_APPLICATION_LEAD = (
    r"(?i:^\s*(?:(?:aw|re|fwd?|wg|sv|vs|tr)\s*:\s*)*(?:job\s+|spontaneous\s+)?"
    r"(?:initiativ)?(?:bewerbung|application|candidature(?:\s+spontanée)?|candidatura|ansökan|sollicitatie|søknad|ansøgning))"
)
_APPLICATION_NAME_RE = re.compile(
    _APPLICATION_LEAD + r"(?:[^()\[\]|–—]{0,80}?\s[-–—|]\s|[^()\[\]|–—]{0,80}?\s?\(\s*)(?P<name>" + _HR_NAME + r")(?=\s*\)?\s*$)"
    r"(?P<name2>(?!))?(?P<name3>(?!))?"
)
# The name straight after the lead word, tried first: "Job application Quirin Habermehl - Backend Developer".
_APPLICATION_DIRECT_RE = re.compile(
    _APPLICATION_LEAD + r"\s+(?:(?i:von|from|från|fra|de|van|af)\s+)?(?P<name>" + _HR_NAME + r")(?=\s*(?:$|[-–—|(]))"
    r"(?P<name2>(?!))?(?P<name3>(?!))?"
)
# A title that opens with a document word and names the person in a later segment:
# "Lohnabrechnung - Acme GmbH - Quirin Habermehl", "Lebenslauf | Senior Engineer | Ylvi Habermehl".
# Only the last segment counts: a middle one is usually a class, team or place ("Zeugnis - Klasse Zehn - Gymnasium").
# The first segment is the document word alone, so "Gehalt Rechner - Brutto Netto" stays a search.
_HR_DOC_LEAD_RE = re.compile(r"(?i:^\s*(?:" + _HR_DOCS_GROUPED + r"))\s+[-–—|]\s")
_HR_DOC_SEGMENT_RE = re.compile(
    r"(?<=\s[-–—|]\s)(?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+(?: [A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+){1,2})"
    r"(?P<name2>(?!))?(?P<name3>(?!))?"
    r"(?=\s*$|\.(?i:pdf|docx?|jpe?g|png|heic)$)"
)
# The mirror: the person in the first segment and the document word alone in the last one:
# "Quirin Habermehl - Acme GmbH - Lohnabrechnung", "Ylvi Habermehl | Senior Engineer | Lebenslauf.pdf".
_HR_DOC_TRAIL_RE = re.compile(
    # A bare contract or offer closes many project titles ("Website Redesign - Acme - Contract").
    r"\s[-–—|]\s(?!(?i:contracts?|offers?|agreements?|proposals?|invoices?)(?:\.\w+)?\s*$)"
    r"(?i:" + _HR_DOCS_GROUPED + r")(?:\.(?i:pdf|docx?|jpe?g|png|heic))?\s*$"
)
_HR_DOC_FIRST_SEGMENT_RE = re.compile(
    r"^(?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+(?: [A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+){1,2})"
    r"(?P<name2>(?!))?(?P<name3>(?!))?(?=\s[-–—|]\s.*\s[-–—|]\s)"
)
_HR_FILE_RE = re.compile(
    r"(?i:(?<![A-Za-z])(?:cv|resume|lebenslauf|payslip|lohnabrechnung|gehaltsabrechnung|offer|contract|"
    r"arbeitsvertrag|zeugnis|arbeitszeugnis|coverletter|cover_letter|anschreiben|reference|payroll|"
    # Identity documents, signed agreements and photos of one person.
    r"passport|reisepass|idcard|id-card|id_card|idkort|ausweis|personalausweis|driving_licen[cs]e|"
    r"drivers_licen[cs]e|körkort|führerschein|nda))[_-]"
    r"(?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+(?:[_-][A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+){1,2})(?=[_.\- ]|$)"
    r"|(?<![\w-])(?P<name2>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+(?:(?P<j>[_-])[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+)(?:(?P=j)[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+)?)"
    r"(?=(?P=j)(?i:cv|resume|lebenslauf|payslip|contract|offer|passport|reisepass|id|idcard|id_card|ausweis|"
    r"personalausweis|körkort|führerschein|nda|headshot|portrait|selfie|photo)(?:[_.]|$))"
    # Lower-case names after an identity document word in a file name:
    # "passport-ylvi-brennecke.jpg".
    r"|(?i:(?<![A-Za-z])(?:passport|reisepass|id-card|id_card|idkort|ausweis|personalausweis|"
    r"driving[-_]licen[cs]e|drivers[-_]licen[cs]e|körkort|führerschein|cv|resume|lebenslauf|payslip|contract|"
    r"lab[-_]results?|prescription|sick[-_]note|läkarintyg|medical[-_]records?))[-_]"
    r"(?P<name3>[a-zà-öø-ÿ]{2,}[-_][a-zà-öø-ÿ]{2,})(?=[-_]?[^/\s]*\.(?i:pdf|docx?|jpe?g|png|heic|tiff?|webp))"
    # Lower-case names before an HR or health document word: "ylvi_brennecke_payslip.pdf".
    r"|(?<![A-Za-z0-9])(?P<name5>[a-zà-öø-ÿ]{2,}[-_ ][a-zà-öø-ÿ]{2,})(?=[-_ ](?i:cv|resume|lebenslauf|payslip|contract|"
    r"passport|lab[-_]results?|prescription|sick[-_]note|läkarintyg|medical[-_]records?)(?:[-_.][^/\s]*)?\.(?i:pdf|docx?|jpe?g|png))"
)
# The same document words beside a name written in capitals: "CV - QUIRIN HABERMEHL",
# "Sick leave: YLVI BRENNECKE", "QUIRIN HABERMEHL - CV.pdf".
_HR_NAME_UPPER = r"[A-ZÀ-ÖØ-Þ]{3,30}(?:\s[A-ZÀ-ÖØ-Þ]{3,30}){1,2}"
_HR_DOC_NAME_UPPER_RE = re.compile(
    r"(?i:(?<![\w])(?:" + _HR_DOCS_GROUPED + r"))(?P<sep>\s*[-–—:|]\s*|\s+(?:FOR|FÜR|FÖR|for|für|för)\s+|(?P<space>[ \t]+))"
    r"(?P<name>" + _HR_NAME_UPPER + r")(?=\s*(?:$|[-–—|(.,;:]|\d))"
    r"|(?:^|(?<=[\s:|/\\]))(?P<name2>" + _HR_NAME_UPPER + r")(?=\s*[-–—:|]\s*(?i:" + _HR_DOCS_GROUPED + r")(?![\w]))"
)
# Surname-first and initial forms beside the same document words: "Brennecke, Ylvi - Lab Results",
# "Q. Habermehl - Payslip", "Ylvi B. - Termination", "Quirin H. (sick)".
_HR_NAME_VARIANT = (
    r"(?:[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,30}|[A-ZÀ-ÖØ-Þ]{3,30}),[ \t]+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,30}"
    r"|[A-ZÀ-ÖØ-Þ]\.[ \t]?[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,30}"
    r"|[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,30}[ \t][A-ZÀ-ÖØ-Þ]\."
    # "Lebenslauf Quirin HABERMEHL", "Arbeitsvertrag Quirin von Habermehl", "CV Ylvi de la Habermehl".
    r"|[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,30}[ \t][A-ZÀ-ÖØ-Þ]{3,30}(?![\wÀ-ÖØ-öø-ÿ])"
    r"|[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,30}[ \t](?:von|van|de|del|della|da|di|du|zu|af|ter|dos|das)(?:[ \t](?:der|den|la|le|los|las))?[ \t][A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,30}"
)
_VARIANT_HINT_RE = re.compile(r"[a-zà-öø-ÿ] [A-ZÀ-ÖØ-Þ]{3,}(?![\wÀ-ÖØ-öø-ÿ])| (?:von|van|de|del|della|da|di|du|zu|af|ter|dos|das) (?:(?:der|den|la|le|los|las) )?[A-ZÀ-ÖØ-Þ]")
_HR_DOC_NAME_VARIANT_RE = re.compile(
    r"(?:^|(?<=[\s:|/\\]))(?P<name>" + _HR_NAME_VARIANT + r")"
    r"(?=[ \t]*[-–—:|][ \t]*(?i:" + _HR_DOCS_GROUPED + r")(?![\w])"
    r"|[ \t]+(?i:cv|resume|résumé|lebenslauf|payslip|contract|passport)\.(?i:pdf|docx?)"
    r"|[ \t]*\((?i:" + _HEALTH_WORDS + r")\))"
    r"|(?i:(?<![\w])(?:" + _HR_DOCS_GROUPED + r"))(?:[ \t]*[-–—:|][ \t]*|(?P<space2>[ \t]+))(?P<name2>" + _HR_NAME_VARIANT + r")(?=[ \t]*(?:$|[-–—|(,;])|\.(?i:pdf|docx?|jpe?g|png)$)"
)
# A couple after the same document words: "Steuererklärung 2023 Quirin und Ylvi Habermehl".
_HR_DOC_COUPLE_RE = re.compile(
    r"(?i:(?<![\w])(?:" + _HR_DOCS_GROUPED + r"))(?:[ \t]+(?:19|20)\d{2})?(?:[ \t]*[-–—:|][ \t]*|[ \t]+)"
    r"(?P<first>" + _REPLY_AUTHOR_WORD + r")[ \t]+(?:und|and|och|og|&)[ \t]+"
    r"(?P<name>" + _REPLY_AUTHOR_WORD + r"[ \t]" + _REPLY_AUTHOR_WORD + r")(?=[ \t]*(?:$|[-–—|(.,;:]|\d))"
)
# A numbered case, claim, ticket or order record followed by the person it is about:
# "Claim #4821 - Ylvi Brennecke", "Ärende 12345 - Quirin Habermehl", "Order #10023 - Ylvi Brennecke".
_RECORD_NAME_RE = re.compile(
    r"(?i:(?<![\w])(?:claim|skadeärende|ärende|case|ticket|order|invoice|faktura|rechnung|bestellung|vorgang|"
    r"booking(?:\s+ref(?:erence)?)?|bokning|dossier|incident|request|förfrågan|anfrage))"
    r"[ \t]*(?:(?i:no\.?|nr\.?|number)[ \t]*)?#?[ \t]*(?:[A-Z]+_[0-9A-F]{6,}|[A-Z0-9][\w/.-]*\d[\w/.-]*)"
    r"(?:[ \t]*[-–—:|][ \t]*|[ \t]+)(?P<name>" + _HR_NAME + r")(?=[ \t]*(?:$|[-–—|(,;]))"
)
_ORG_SUFFIX_WORDS = frozenset(
    "corp corporation inc ltd llc gmbh ag ab oy as aps plc co company group holding holdings bank kommun region "
    "stad förening stiftelse".split()
)
# Web mail names the mailbox owner in the segment before the app: "Mail - Ylvi Brennecke - Outlook",
# "Re: Budget - Quirin Habermehl - Outlook", "Ylvi Brennecke (1) - Gmail".
_MAILBOX_OWNER_RE = re.compile(
    r"(?:^|(?<=\s[-–—]\s))(?P<name>" + _HR_NAME + r")(?=[ \t]*(?:\(\d+\))?[ \t]+[-–—][ \t]+"
    r"(?:Outlook|Gmail|Proton\s?Mail|Yahoo\s+Mail|iCloud\s+Mail|Fastmail|GMX|Web\.de|Mail)[ \t]*$)"
)
_TICKET_WORDS = frozenset(
    "password reset printer laptop access request error issue bug outage crash refund return returns replacement "
    "account login logout upgrade downgrade install setup update license licence invoice payment delivery shipment "
    "missing wrong damaged slow fix help support question feedback complaint cancellation cancel change new "
    "lösenord skrivare åtkomst fel problem retur leverans faktura betalning konto ärende passwort drucker fehler "
    "zugang lieferung rechnung zahlung konto".split()
)
_ACRONYM_WORDS = frozenset("nda hr pdf faq api usa eu uk ceo cto cfo vip".split())
_UPPER_PAIR_RE = re.compile(r"[A-ZÀ-ÖØ-Þ]{3,}\s[A-ZÀ-ÖØ-Þ]{3,}")
# The other half of a pair whose first half is already a person token
# ("Ylvi Brennecke / PERSON_1A2B3C 1:1"), and two unlisted names joined by a
# pairing mark before a meeting word ("Ylvi <> Quirin sync").
_PAIR_MARK = r"\s*(?:/|<>|<->|&|\+|×)\s*|\s+x\s+"
_PAIR_NAME = _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r"){0,2}"
_PAIR_BEFORE_TOKEN_RE = re.compile(
    r"(?<![\w'’-])(?P<name>" + _PAIR_NAME + r")(?P<mark>" + _PAIR_MARK + r")(?=PERSON_[0-9A-F]{4,}(?![0-9A-Za-z_]))"
)
_PAIR_AFTER_TOKEN_RE = re.compile(
    r"(?<![0-9A-Za-z_])(?P<tok>PERSON_[0-9A-F]{4,})(?P<mark>" + _PAIR_MARK + r")(?P<name>" + _PAIR_NAME + r")(?![\w'’-])"
)
# "Shared with PERSON_… and Ylvi Brennecke": a full name joined to a person
# already found. A single word must be a listed name ("PERSON_… and Design" is not).
_AND_AFTER_TOKEN_RE = re.compile(
    r"(?<![0-9A-Za-z_])(?P<tok>PERSON_[0-9A-F]{4,})(?P<mark>,?\s+(?:and|och|und|et|y|og)\s+|,[ \t]+(?=\S+[ \t]+\S))(?P<name>" + _PAIR_NAME + r")(?![\w'’-])"
)
# Job titles and seniority after a hidden name: "PERSON_…, Senior Engineer".
# Cities and regions that are also listed surnames; a bare one ending a title is a destination.
_SIGNOFF_WORDS = frozenset("best cheers thanks regards love yours greetings grüße gruß hälsningar tack danke".split())
_CITY_DISTRICT_WORDS = frozenset(
    "city mitte nord süd sud ost west zentrum altstadt innenstadt centrum center centre downtown uptown "
    "syd norr öst väst östra västra södra norra city-gross".split()
)
_CITY_SURNAMES = frozenset(
    "berlin london paris lund boston houston dallas austin denver phoenix orlando york sydney melbourne "
    "jackson lincoln washington madison cleveland florence oxford cambridge bristol leeds hull derby chester "
    "lancaster bath preston kent essex holland dresden bremen essen ulm trier halle kassel bonn münster "
    "gotha uppsala falun mora ystad vienna wien geneva milan rom roma lisbon dublin brighton hamilton "
    "wellington victoria richmond salem camden jersey troy aurora montgomery charlotte sheffield norwich "
    "worcester gloucester lincolnshire stirling perth hobart adelaide darwin calgary halifax kingston "
    "malmö göteborg örebro karlstad kalmar visby borås hamburg köln frankfurt stuttgart münchen leipzig "
    "bergen oslo aarhus odense lyon nice nancy metz zurich zürich basel bern luzern graz linz salzburg "
    "stockholm gothenburg copenhagen köpenhamn helsinki amsterdam brussels".split()
)

_PUBLICATION_WORDS = frozenset(
    "post times globe news journal herald tribune gazette chronicle telegraph courier dispatch "
    "inquirer examiner observer guardian independent bulletin digest weekly daily magazine "
    "tidning tidningen zeitung allehanda kuriren posten nyheter dagbladet dagblad kvällsposten bladet".split()
)

_HR_APP_NON_NAMES = frozenset(
    "talent pool pools payroll pipeline board portal career careers hiring recruiting recruitment "
    "headcount compensation benefits absence absences vacation holiday holidays shift shifts "
    "event events types type scheduled availability routing workflows integrations meetings "
    "ride rides run runs gravel route routes segment segments club clubs challenge challenges workout workouts "
    "trail trails lab group publications publication project projects prices crypto stock stocks exchange "
    "savings vault card cards invest investing trading rates fees limits expenses statement statements "
    "pay paid bills bill send sent received pizza pizzeria restaurant restaurang apotheke apotek friseur frisör "
    "praxis hotel café cafe bäckerei bar kiosk taxi pharmacy salon döner sushi imbiss werkstatt autohaus".split()
)

_ROLE_WORDS = frozenset(
    "senior junior principal staff chief head lead engineer engineering manager director designer developer consultant "
    "analyst architect scientist researcher specialist coordinator officer president founder partner associate advisor "
    "recruiter assistant intern student teacher professor nurse doctor owner administrator representative product "
    "office room hq campus floor".split()
)
_ROLE_SEGMENT_RE = re.compile(
    r"(?i:(?:senior|junior|lead|principal|staff|chief|head\s+of|vice|associate|assistant|sr\.?|jr\.?)\s+)?"
    r"(?i:software\s+|product\s+|data\s+|marketing\s+|sales\s+|project\s+|program\s+|engineering\s+|design\s+)?"
    r"(?i:engineer|developer|designer|manager|director|consultant|analyst|architect|scientist|researcher|"
    r"recruiter|founder|co-founder|ceo|cto|cfo|coo|vp|president|partner|professor|lecturer|attorney|lawyer|"
    r"projektledare|utvecklare|konsult|säljare|chef|vd|geschäftsführer(?:in)?|entwickler(?:in)?|"
    r"directeur|directrice|ingénieur|desarrollador(?:a)?)(?![\w])"
)
_NAME_THEN_ROLE_HINT_RE = re.compile(
    r"\s[|\-–—·]\s+" + _ROLE_SEGMENT_RE.pattern
)
_DEGREE_SUFFIX_RE = re.compile(
    r"(?<![\w'’-])(?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40}(?:[ \t]+[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40}){1,2})"
    r"(?P<deg>,[ \t]*(?:PhD|Ph\.D\.|MBA|MD|M\.D\.|MSc|M\.Sc\.|CPA|CFA|Esq\.?|RN|DDS|JD|PMP|FRCS))"
    r"(?![\w])(?=[ \t]*(?:$|[|\-–—·,;)\n]))"
)
# Outlook's surname-first recipients in a mail or invitation header field:
# "From: Habermehl, Quirin", "To: Habermehl, Quirin; Brennecke, Ylvi",
# "Organizer: Brennecke, Ylvi (EXT)". Each entry must be exactly two
# name-shaped words, ending the entry.
_SURNAME_FIRST_FIELD_RE = re.compile(
    r"(?im)^(?P<head>[ \t]*(?:from|to|cc|bcc|organi[sz]er|attendees?|reply-to|"
    # "Required: Laptop, Charger" is a packing list; Outlook's recipient
    # fields carry a separator, address or tag.
    r"(?:required|optional)(?=[ \t]*:[^\n]*[;<(@])|"
    r"från|till|kopia|organisatör|deltagare|von|an|de|à|para|da|a|"
    # Records list the subject surname first too: "Patient: Habermehl, Quirin".
    r"patient(?:in)?|pat\.|client|klient|kund|customer|candidate|kandidat|applicant|sökande|employee|anställd|"
    r"mitarbeiter(?:in)?|bewerber(?:in)?|tenant|hyresgäst|guest|gäst|passenger|resenär|student|elev|name|namn)[ \t]*:[ \t]*)(?P<rest>[^\n]+)$"
)
_SURNAME_FIRST_ENTRY_RE = re.compile(
    r"(?<![\w'’-])(?P<last>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40}(?:-[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]{1,40})?),[ \t]+"
    r"(?P<first>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40})(?=[ \t]*(?:$|;|<|\(|\[))"
)
# Teams and functions that meet in pairs too: "Design <> Engineering sync".
_TEAM_WORDS = frozenset(
    "design engineering eng sales marketing product finance legal hr ops operations support data security platform "
    "infra infrastructure growth brand research leadership exec execs board partners partner customers customer "
    "vendor vendors team qa devops it recruiting people accounting procurement analytics frontend backend mobile "
    "web ux ui pm cs success revenue strategy comms communications editorial content events facilities admin "
    "input output client server frontend api ml ai monitoring automated automation alerting system systems "
    "scheduler integration integrations".split()
)
# Places, desks and accounts after a delivery, payment or assignment cue:
# "Delivered to Front Desk", "Ship to: Main Office", "Payment to Amazon Web
# Services". Only checked for two unlisted words, never for listed names.
_PLACE_WORDS = _TEAM_WORDS | frozenset(
    "desk office offices services service account accounts department dept reception warehouse store shop room "
    "center centre lobby building floor cloud bank savings checking wallet hub portal gate door entrance front "
    "main home house depot locker box point station pickup dock mailroom amazon google microsoft apple farm cross shield "
    "visual studio code change advisory let's encrypt me forever card visa mastercard amex paypal machine learning "
    "workshop workshops session sessions offsite kickoff retro retrospective demo training webinar summit "
    "conference meetup hackathon wohnung lägenhet lägenheten bostad bostadsrätt villa radhus apartment flat "
    "build failure failures firewall rules rule error errors bug bugs issue issues ci test tests deploy "
    "outage incident migration release dependency dependencies upstream vendor ticket tickets "
    "head time full part not assigned unassigned none unknown pending tbd vacant open "
    "help helpdesk network wifi wi-fi plan process manager director engineer lead owner admin user users".split()
)
# Mail and chat subject prefixes before a title: "Re: ", "AW: ", "SV: ", "[EXT] ", "(2) ".
_SUBJECT_PREFIX = r"(?:(?:(?i:re|fwd?|aw|sv|wg|vb|vs|tr|rv|antw)\s*:|\[(?i:ext|external|extern)\]|\((?i:ext|external|extern)\)|\(\d{1,3}\))\s*)*"
_SUBJECT_PREFIX_RE = re.compile(_SUBJECT_PREFIX)
# Surname-first names after a meeting cue or a mail subject prefix: "Call with
# Habermehl, Quirin", "Termin: Habermehl, Quirin", "Re: Habermehl, Quirin - Vertrag".
_SURNAME_FIRST_CUE_RE = re.compile(
    r"(?im)(?P<head>^[ \t]*" + _SUBJECT_PREFIX + r"(?:(?:termin|meeting|call|möte|besprechung|telefonat|samtal|1:1)[ \t]*:[ \t]*|"
    r"(?P<with>(?:call|meeting|chat|lunch|coffee|sync|1:1|termin|treffen|besprechung|telefonat|möte|samtal|fika)[ \t]+(?:with|mit|med)[ \t]+))"
    r"|^[ \t]*(?:(?:re|aw|sv|wg|fwd?|vs|tr|antw)[ \t]*:[ \t]*)+)"
    r"(?P<last>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40}(?:-[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]{1,40})?),[ \t]+"
    r"(?P<first>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40})(?=[ \t]*(?:$|[;<(\[])|[ \t]+[-–—|][ \t])"
)
_PAIR_MEETING_RE = re.compile(
    r"(?<![\w'’-])(?P<a>" + _PAIR_NAME + r")(?P<mark>" + _PAIR_MARK + r"|\s+(?:and|och|und)\s+)(?P<b>" + _PAIR_NAME + r")"
    r"(?=\s*(?:[-–—:|]\s*)?(?i:1:1|1-1|sync|catch-?up|check-?in|weekly|meeting|call|lunch|coffee|fika|intro|chat|"
    r"planning|standup|stand-up|avstämning)(?![\w]))"
    # The meeting word first: "Weekly 1:1 Ylvi/Quirin", "Sync: Ylvi Brennecke / Quirin Habermehl".
    r"|(?<![\w-])(?i:1:1|1-1|sync|weekly|catch-?up)(?:\s+(?i:1:1|1-1|sync))?:?\s+(?P<a2>" + _PAIR_NAME + r")(?P<mark2>" + _PAIR_MARK + r")"
    r"(?P<b2>" + _PAIR_NAME + r")(?=\s*$|\s*[-–—|(])"
    # Two full names paired on their own: "Ylvi Brennecke <> Quirin Habermehl".
    r"|(?:^|(?<=[\n|]))[ \t]*" + _SUBJECT_PREFIX + r"(?:(?i:intro(?:duction)?|introducing|vorstellung|introduktion)\s*:\s*)?" + r"(?P<a3>" + _REPLY_AUTHOR_WORD + r"\s" + _REPLY_AUTHOR_WORD + r")"
    r"(?P<mark3>\s*(?:<>|<->|×)\s*|\s+x\s+)(?P<b3>" + _REPLY_AUTHOR_WORD + r"\s" + _REPLY_AUTHOR_WORD + r")[ \t]*$"
    # A full name paired with a given name on its own: "Quirin Habermehl <> Anna", "Anna <> Quirin Habermehl".
    r"|(?:^|(?<=[\n|]))[ \t]*" + _SUBJECT_PREFIX + r"(?:(?i:intro(?:duction)?|introducing|vorstellung|introduktion)\s*:\s*)?" + r"(?P<a5>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r")?)"
    r"(?P<mark5>\s*(?:<>|<->|×)\s*)(?P<b5>" + _REPLY_AUTHOR_WORD + r"(?:\s" + _REPLY_AUTHOR_WORD + r")?)[ \t]*$"
    # Calendar invitations: "Invitation: Ylvi Brennecke <> Quirin @ Thu Dec 10, 2026".
    r"|(?i:(?:updated\s+)?invitation|(?:uppdaterad\s+)?inbjudan|(?:aktualisierte\s+)?einladung|"
    r"(?:tentatively\s+)?accepted|declined|accepterad|avböjd|angenommen|abgelehnt)\s*:\s*"
    r"(?P<a4>" + _PAIR_NAME + r")(?P<mark4>" + _PAIR_MARK + r"|\s+(?:and|och|und)\s+)(?P<b4>" + _PAIR_NAME + r")"
    r"(?=\s+(?:(?i:1:1|1-1|sync|weekly|intro|chat|call)\s+)?@\s|\s*$|\s+[-–—|(])"
)
_JA_FULL_NAME_RE = re.compile(
    r"(?<![㐀-鿿])(?P<name>(?:" + _alternation(_JA_SURNAMES) + r")(?:\s|　)[㐀-鿿]{1,3})(?![㐀-鿿぀-ヿ])"
)


# Vietnamese names are written surname first with a middle name ("Nguyen Van An",
# "Trần Thị Mai", "Pham Duc Anh", "Lê Ngọc Hân"); a listed surname and a common
# middle name mark the whole span.
_VI_SURNAMES = (
    "Nguyễn|Nguyen|Trần|Tran|Lê|Phạm|Pham|Hoàng|Hoang|Huỳnh|Huynh|Phan|Vũ|Vu|Võ|Vo|"
    "Đặng|Dang|Bùi|Bui|Đỗ|Hồ|Ngô|Ngo|Dương|Duong|Lý|Le|Trương|Truong|Đinh|Dinh|Lâm"
)
_VI_NAME_RE = re.compile(
    r"(?<![\w])(?:" + _VI_SURNAMES + r")\s+(?:Văn|Van|Thị|Thi|Đức|Duc|Ngọc|Ngoc|Minh|Quang|Hữu|Huu|Thanh|Xuân|Xuan|"
    r"Hồng|Công|Cong|Đình|Quốc|Quoc|Mạnh|Manh|Tuấn|Tuan|Thùy|Thuy|Phương|Phuong|Hoài|Hoai|Bảo|Bao)\s+[A-ZÀ-ỸĐ][a-zà-ỹđ]+(?:\s+[A-ZÀ-ỸĐ][a-zà-ỹđ]+)?(?![\w])"
)
# Places and businesses named like a person: "Tran Quoc Pagoda", "Vu Quang National Park",
# "Le Minh Restaurant". Only the classic Văn/Thị middle names ignore these.
_VI_PLACE_NOUNS = frozenset("""
pagoda temple shrine church restaurant kitchen cafe café pho bakery bar hotel resort spa national park
street road avenue boulevard bridge lake river mountain beach island market mall plaza tower building
district ward province city town village school university college hospital clinic company group corp
bank insurance airport station port
""".split())
# "J. Smith", "A. Svensson": a single initial before a known surname. A
# following lowercase word ("Vitamin D. Brown rice") reads as a phrase instead.
_INITIAL_SURNAME_RE = re.compile(
    r"(?<![\w.])[A-Z]\.\s?(?P<surname>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿ'’-]+)(?![\w])")
# An honorific is a strong person cue, so a particle surname after it is a name
# even when the surname is unknown: "mevrouw de Vries", "Herr von Weizsäcker",
# "Mme de la Tour". The honorific itself stays readable.
# Cheap pre-check so the honorific alternation only runs on text with a particle.
_PARTICLE_HINT_RE = re.compile(r"\s(?:van|von|de|del|della|der|den|da|das|dos|du|di|la|le|ter|ten|af|av|zu)\s")
_HONORIFIC_PARTICLE_RE = re.compile(
    rf"(?<![\w])(?P<honorific>(?:{HONORIFICS}|{_LOWER_HONORIFICS})\s+)"
    r"(?P<name>(?:(?:van|von|de|del|della|der|den|da|das|dos|du|di|la|le|ter|ten|af|av|zu)\s+){1,3}"
    r"[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿ'’-]+(?:-[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿ'’-]+)?)(?![\w])"
)
def _sub_rescanning(pattern: re.Pattern[str], repl, text: str, group: str) -> str:
    """Like pattern.sub, but a rejected match is retried from just after its first word.

    "Dear Anna von Berg" first matches from "Dear"; a plain sub would skip the
    whole span and never try "Anna von Berg".
    """
    out: list[str] = []
    pos = keep = 0
    while True:
        m = pattern.search(text, pos)
        if not m:
            break
        replacement = repl(m)
        if replacement == m.group(0):
            pos = m.end(group)
            continue
        out.append(text[keep:m.start()])
        out.append(replacement)
        keep = pos = m.end()
    out.append(text[keep:])
    return "".join(out)


_GREETING_BEFORE_HONORIFIC_RE = re.compile(
    r"(?i)(?:^|[\s,(])(?:hallo|hej|hejsan|hi|hello|hey|dear|liebe|lieber|sehr\s+geehrte[rn]?|kära|käre|moin|servus|"
    r"grüezi|guten\s+(?:tag|morgen|abend)|god\s+(?:morgon|dag)|termin|anruf|besuch)\s*,?\s*$"
)
_SLASH_SIGNOFF_RE = re.compile(r"(?P<lead>(?:^|(?<=[\s,]))\s*)/(?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿ]+)(?=[ \t]*(?:\n|$))")
# "Vitamin D. Brown rice", "Plan B. Smith": a capitalised word directly before
# the initial makes it part of a product/plan name, not a person's initial.
_CAPITALISED_BEFORE_RE = re.compile(r"[A-ZÀ-ÖØ-ÞĀ-ɏ][\w'’-]*\s+$")
# Surnames that are also everyday words: "Q. Brown fox", "A. Green light".
# Followed by a lowercase word these read as phrases, so they stay readable;
# "J. Smith approved" is still a person.
_WORD_SURNAMES = frozenset({
    "brown", "green", "white", "black", "gray", "grey", "young", "king", "little", "long",
    "rice", "fox", "wood", "stone", "hill", "bell", "rose", "may", "hunt", "cook", "baker",
    "park", "lake", "field", "rich", "west", "north", "south", "east", "moon", "star",
    "price", "best", "love", "hope", "page", "story", "case", "major", "golden", "sharp",
})
_GERMANIC_PARTICLES = frozenset("van von ter ten zu af av".split())
_HTML_TAGS = frozenset(
    "html head body main div span section article aside nav header footer p a ul ol li dl dt dd table thead tbody "
    "tfoot tr td th form input button label select option textarea img picture video audio source script style "
    "link meta title code pre em strong b i u s small sub sup template slot summary details dialog figure "
    "figcaption caption br hr iframe canvas svg path g circle rect text tspan defs use mark time abbr cite "
    "blockquote q kbd samp var output progress meter fieldset legend datalist optgroup noscript object embed "
    "area map track wbr bdi bdo ruby rt rp data search menu address hgroup center font frame frameset".split()
)
_ABSENCE_NOTE_RE = re.compile(
    r"(?<![\w-])(?P<name>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]+(?:\s[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]+)?)"
    r"(?P<note>\s*\((?i:ooo|out\s+of\s+(?:the\s+)?office|away|pto|sick|vacation|holiday|on\s+leave|parental\s+leave|"
    r"wfh|remote|semester|ledig|sjuk|föräldraledig|tjänstledig|urlaub|krank|abwesend|vacances|congé)\))"
)
_GENITIVE_S_RE = re.compile(
    r"(?<![\w'’-])(?P<word>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]{2,}s)(?=\s+[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ])"
)
_NAMES_SEEN = threading.local()
_CAPITALISED_MENTION_RE = re.compile(
    r"(?<![\w'’-])(?P<word>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+(?:-[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+)?)(?P<poss>['’]s)?(?![\w-])"
)
_CHAT_NICK_RE = re.compile(
    r"(?m)(?P<lead>^[ \t]*(?:\[?\d{1,2}:\d{2}(?::\d{2})?(?:\s?[AP]M)?\]?[ \t]*)?)<(?P<nick>[A-Za-z][A-Za-z0-9._-]{1,30})>(?=[ \t])"
)
_PAIRED_NAMES_RE = re.compile(
    r"(?<![\w-])(?P<a>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿ]+)(?P<mark>\s+(?:x|×|<>|<->|\+)\s+)(?P<b>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿ]+)(?![\w-])"
)
_NAME_PARTICLES = frozenset("van von de del della der den da das dos du di la le ter ten af av zu".split())
_ARABIC_ARTICLE_SURNAME_RE = re.compile(r"(?:[Aa][lnrsdtz]|[Ee]l|[Aa]sh|[Uu]l|[Aa]bd)-[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿ'’]+")
_LOWER_NEXT_RE = re.compile(r"\s+[a-zà-öø-ÿ]")
# Team, department and group words in scripts without capitals: a cue
# before "销售团队" (sales team) or "فريق المبيعات" names a group, not a person.
_GROUP_WORD_RE = re.compile(
    r"团队|團隊|小组|小組|部门|部門|(?<=\S\S)(?:部|组|組|中心)(?=\s|$)|委员会|委員会|チーム|部署|グループ|팀|부서|그룹|"
    r"فريق|قسم|إدارة|مجموعة|לצוות|צוות|מחלקת|מחלקה|קבוצת|[Οο]μάδα|[Ττ]μήμα|[Εε]ταιρ|[Υυ]ποστήριξ|отдел|команд|групп|"
    r"(?<!\w)(?:[Кк]омпани|[Фф]ирм|[Сс]лужб|[Пп]оддержк|[Бб]анк(?!\w)|[Аа]дминистрац|[Рр]уководств|[Дд]ирекци)"
)
# Names with surname particles: "Jan van der Berg", "María de la Cruz",
# "Fatima Zahra El Amrani", "Omar bin Khalid", "Siti Aminah binti Yusof". Accepted when the first word is
# a known given name; the whole name becomes one token.
_NAME_CAP = r"[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿ'’-]+"
_PARTICLE_NAME_RE = re.compile(
    r"(?<![\w])(?P<first>" + _NAME_CAP + r")(?:\s+" + _NAME_CAP + r"){0,2}"
    r"(?:\s+(?:van|von|de|del|della|der|den|da|das|dos|du|di|la|le|el|al|El|Al|bin|binti|ben|ibn|abu|Abu|ter|ten|af|av|zu|y)){1,3}"
    r"\s+" + _NAME_CAP + r"(?![\w])"
)
# @mentions in captured chat text ("@sara.lind", "@erik_n"). Only handles with a
# known given name or surname part count, so "@decorator", "@types/node",
# "@everyone" and "@here" stay readable.
_MENTION_RE = re.compile(r"(?<![\w@/.])@(?P<handle>[A-Za-z][A-Za-z0-9._-]{1,38}[A-Za-z0-9])(?![\w/@-]|\.\w)")
_FULL_MENTION_RE = re.compile(
    r"(?<![\w@/.])@(?P<first>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]+) (?P<last>[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]+)(?![\w@-])"
)
# "jane.doe" in body text and handles: a first name and surname joined by a dot.
# A staff or speaker page names its person in the slug: "example.com/team/anna-lindqvist",
# "/mitarbeiter/thomas-schneider/". Listed given name and surname only.
_PEOPLE_PAGE_SLUG_RE = re.compile(
    r"(?i)/(?:team|our-team|people|staff|employees|mitarbeiter|mitarbeitende|medarbetare|personal|"
    r"speakers?|authors?|autor(?:en)?|members?|ansprechpartner|kontaktpersoner)/"
    r"(?P<slug>[a-zà-öø-ÿ]{2,}(?:-[a-zà-öø-ÿ]{2,}){1,2})(?=[/?#\s]|$)"
)
_DOTTED_NAME_RE = re.compile(r"(?<![A-Za-z0-9.@])([A-Za-z]{2,})\.([A-Za-z]{2,})(?![A-Za-z0-9@])")
# "anna_svensson", "John_Smith": a handle or slug joining a given name and surname with "_".
_UNDERSCORE_NAME_RE = re.compile(r"(?<![\w.@/-])([A-Za-z]{2,})_([A-Za-z]{2,})(?![\w@-])")
# "JohnSmith", "@AnnaSvensson": a given name and surname written together.
# "notes from anna svensson", "anna-svensson": a listed given name and surname,
# both in lower case, apart or joined by a hyphen.
_LOWER_PAIR_RE = re.compile(r"(?<![\w@./'-])(?P<f>[a-zà-öø-ÿ]{3,})(?=[ -](?P<l>[a-zà-öø-ÿ]{3,})(?![\w@'-]))")
_CAMEL_NAME_RE = re.compile(r"(?<![\w./-])(?<!\w@)([A-Z][a-z]{1,})([A-Z][a-z]{2,})(?![\w@-]|\.\w)")
# A handle in a person's place: "assigned to @qhabermehl", "@ylvi.b mentioned
# you", "review requested from @ybrennecke". Package scopes and CSS at-rules
# (`@types/node`, `@media`) never sit there.
_HANDLE_CUE_BEFORE_RE = re.compile(
    r"(?i:(?<![\w])(?:assigned(?:\s+to)?|assignee|reviewers?|requested\s+from|review\s+from|by|cc|fyi|ping|thanks|"
    r"owner|author|reporter|tilldelad\s+till|tilldelad)\s*:?\s*(?:@\S+\s*,?\s*(?:and\s+|och\s+)?)*)$"
)
_HANDLE_BOTS = frozenset(
    "renovate copilot codecov sonarcloud vercel netlify jenkins github-actions actions circleci travis "
    "snyk mergify sentry linear jira slackbot zapier".split()
)
# Group mentions in chat apps: "@here can you", "@channel please read".
_GROUP_HANDLES = frozenset("here channel everyone all team group room alle allihop".split())
_DECORATORS = frozenset(
    "override deprecated test before after beforeeach aftereach beforeall afterall autowired component service "
    "bean entity table column id inject injectable input output get post put delete patch mapping requestmapping "
    "restcontroller controller value data getter setter builder transactional suppresswarnings functionalinterface "
    "nullable nonnull notnull param query configuration repository module directive pipe hostlistener viewchild "
    "property staticmethod classmethod dataclass pytest fixture parametrize interface types media import keyframes".split()
)
_HANDLE_CUE_AFTER_RE = re.compile(
    r"\s+(?i:mentioned|replied|commented|reacted|approved|assigned|requested|reviewed|wrote|said|joined|left|"
    r"pushed|merged|opened|closed|liked|shared|nämnde|svarade|kommenterade|"
    # A request to the handle: "@Ylvi please review", "@quirin can you check".
    r"please|pls|plz|can\s+you|could\s+you|would\s+you|kannst\s+du|könntest\s+du|kan\s+du|skulle\s+du|"
    r"ptal|bitte)(?![\w])"
)
# A word ends on a letter, so a closing quote or dash stays outside the name
# ("'Chat with Ylvi Brennecke'"); a trailing apostrophe after s, x or z is
# a possessive ("Mats' bil") and stays.
_WORD_RE = re.compile(
    r"[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ'’-]*[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ])?"
    r"(?:(?<=[sxzSXZ])['’](?![A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ]))?")
# ASCII edges: a token is often written straight against CJK text ("PERSON_1A2B3C様").
_TOKEN_RE = re.compile(r"(?<![0-9A-Za-z_])(?:OWNER(?:_EMAIL|_PHONE)?|PERSON|[A-Z][A-Z_]*_[0-9A-F]{4,})(?![0-9A-Za-z_])")
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
# "+4790012345" is a phone number; "45355.5868055556" and "3.14159265358979" are decimals.
_LONG_ID_RE = re.compile(r"(?<![\w+-])(?<!\d\.)\d{10,}(?![\w-])(?!\.\d)")
_SEGMENT_SPLIT_RE = re.compile(r"\s+[-–—|·•∙⋅｜―‒]\s+|\s*[|·•∙⋅｜]\s*|:\s+")


@dataclass(frozen=True)
class Settings:
    never_redact: tuple[str, ...] = ()
    always_redact: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Word:
    start: int
    end: int
    text: str

    @property
    def key(self) -> str:
        return _base(self.text)


def _base(word: str) -> str:
    return word.strip("'’-").casefold()


def _starts_in_ranges(starts: list[int], ranges: list[tuple[int, int]]) -> list[bool]:
    """For each position, whether some half-open (a, b) range contains it."""
    if not ranges:
        return [False] * len(starts)
    ordered = sorted(ranges)
    lefts = [a for a, _ in ordered]
    # Furthest end reached by any range starting at or before index k.
    reach: list[int] = []
    best = -1
    for _, b in ordered:
        best = max(best, b)
        reach.append(best)
    out = []
    for pos in starts:
        k = bisect.bisect_right(lefts, pos) - 1
        out.append(k >= 0 and pos < reach[k])
    return out


def _fold(key: str) -> str:
    """Accent-folded lexicon key: "maría" -> "maria", "garcía" -> "garcia"."""
    if key.isascii():
        return key
    import unicodedata
    # å, ä, ö, æ and ø are letters of their own in the Nordic languages, not
    # accents: folding them turns words into names ("lön" salary -> "lon",
    # "bö" -> "bo"), so they are kept and other accents are folded.
    # Letters with a stroke or without a dot do not decompose: "łukasz" ->
    # "lukasz", "yılmaz" -> "yilmaz". Icelandic eth and thorn are spelled d
    # and th in other alphabets: "guðrún" -> "gudrun", "þórdís" -> "thordis".
    key = key.translate(_UNDECOMPOSABLE)
    return "".join(
        c if c in _NORDIC_LETTERS else "".join(
            d for d in unicodedata.normalize("NFD", c) if not unicodedata.combining(d)
        )
        for c in key
    )


_NORDIC_LETTERS = frozenset("åäöæøÅÄÖÆØ")
_UNDECOMPOSABLE = str.maketrans({"ł": "l", "Ł": "L", "ı": "i", "đ": "d", "Đ": "D", "ħ": "h", "ð": "d", "Ð": "D", "þ": "th", "Þ": "Th"})


def _possessive_base(word: str) -> str:
    low = _base(word)
    for suffix in ("'s", "’s"):
        if low.endswith(suffix):
            return low[: -len(suffix)]
    return low


def _is_capitalized(word: str) -> bool:
    return bool(word) and word[0].isupper() and not (len(word) > 1 and word.isupper() and len(word) <= 3)


class Detector:
    """Find person-name spans in one string. Thread-safe and side-effect free."""

    def __init__(
        self,
        *,
        token: Callable[[str, str], str],
        is_learned: Callable[[str], bool] = lambda _name: False,
        learned_token: Callable[[str], str | None] = lambda _name: None,
        owner_aliases: frozenset[str] = frozenset(),
        settings: Settings = Settings(),
    ) -> None:
        self._token = token
        self._is_learned = is_learned
        self._learned_token = learned_token
        self._owner = owner_aliases
        self._settings = settings
        self._never = tuple(p.casefold() for p in settings.never_redact if p.strip())
        self._always = tuple(sorted({p.strip() for p in settings.always_redact if p.strip()}, key=len, reverse=True))
        self._never_words = frozenset(w for p in self._never for w in p.split())
        # Built once: unions of the large word lists are costly per title.
        self._name_blocked = STOPWORDS | self._never_words | ORGANIZATIONS
        self._pair_blocked = self._name_blocked | LOWERCASE_COMMON_WORDS | _TEAM_WORDS

    # -- word classification --------------------------------------------------------

    def _stop(self, key: str) -> bool:
        return key in STOPWORDS or key in self._never_words

    def _first(self, word: str) -> bool:
        key = _possessive_base(word)
        if not _is_capitalized(word) or self._stop(key):
            return False
        if key in FIRST_NAMES or self._is_learned(key) or _fold(key) in FIRST_NAMES:
            return True
        # Hyphenated given names: "Per-Olof", "Anna-Karin", and romanized Korean
        # names the lists spell joined: "Seo-jun" for "seojun", "Min-jun" for "minjun".
        parts = [p for p in key.split("-") if p]
        if len(parts) == 2 and "".join(parts) in FIRST_NAMES:
            return True
        return len(parts) > 1 and all(p in FIRST_NAMES for p in parts)

    def _surname(self, word: str) -> bool:
        key = _possessive_base(word)
        if not _is_capitalized(word) or self._stop(key) or key in ORGANIZATIONS or key in PLACE_ORG_NOUNS:
            return False
        if key in SURNAMES or _fold(key) in SURNAMES:
            return True
        # "O'Brien", "D’Angelo": the lists spell these without the apostrophe.
        if ("'" in key or "’" in key) and re.sub(r"['’]", "", key) in SURNAMES:
            return True
        # Swedish genitive "Svenssons", compound "Lindqvist-Berg".
        if key.endswith("s") and key[:-1] in SURNAMES:
            return True
        return "-" in key and all(part in SURNAMES for part in key.split("-") if part)

    def _ambiguous(self, word: str) -> bool:
        key = _possessive_base(word)
        return key in AMBIGUOUS_NAMES or key in ORGANIZATIONS

    def _before_place_or_org(self, words: list[_Word], end: int, text: str) -> bool:
        return (
            end < len(words)
            and text[words[end - 1].end:words[end].start] == " "
            and _base(words[end].text) in PLACE_ORG_NOUNS
        )

    def _plain_name_word(self, word: str) -> bool:
        """Capitalized, alphabetic and not vocabulary: acceptable inside a name."""
        key = _possessive_base(word)
        return (
            _is_capitalized(word)
            and not self._stop(key)
            and key not in _COMPANY_SUFFIXES
            and not any(ch.isdigit() for ch in word)
        )

    # -- span finding ------------------------------------------------------------------

    def _extend_surnames(self, words: list[_Word], j: int, text: str, *, loose: bool) -> int:
        """Return the index after the name that starts at j (first name already accepted)."""
        end = j + 1
        while end < len(words) and end - j < 3 and text[words[end - 1].end:words[end].start] == " ":
            nxt = words[end].text
            if text[words[end].end:words[end].end + 1].isdigit():
                # "Erik Q3 review", "Anna H1 goals": a letter glued to a number is a label, not a surname.
                break
            if (len(nxt) == 1 and text[words[end].end:words[end].end + 1] in ("+", "#")) or re.fullmatch(r"[A-Z]-\w+", nxt):
                # "Erik C++ course", "Anna C# notes", "Erik T-Mobile contract", "Anna X-Ray results".
                break
            if (len(nxt) == 1 and nxt.isupper() and end + 1 < len(words)
                    and text[words[end].end:words[end + 1].start] == ". " and self._surname(words[end + 1].text)):
                # A middle initial before a listed surname: "Erik B. Berg", "Anna M. Lindqvist".
                end += 2
                break
            if self._surname(nxt) or (self._first(nxt) and not self._ambiguous(nxt)):
                end += 1
            elif _ARABIC_ARTICLE_SURNAME_RE.fullmatch(nxt):
                # "Mohammed al-Rashid", "Ali el-Sayed": the article joined to the
                # surname by a hyphen is part of the name after a given name.
                end += 1
            elif (_is_capitalized(nxt) and _base(nxt) in ORGANIZATIONS and _base(nxt) in SURNAMES
                  and not re.search(r"['’]s$", nxt)):
                # "Ian McDonald", "Lars Ericsson": a surname shared with a company
                # is the person's surname right after their given name.
                end += 1
            # "Sophie Scholl Gymnasium", "Erik Johansson Gatan": a place noun ends the name and names the place.
            elif loose and self._plain_name_word(nxt) and not self._ambiguous(nxt) and _base(nxt) not in _STAFF_NOUNS and (
                    _base(nxt) not in PLACE_ORG_NOUNS or (end == j + 1 and _base(nxt) in SURNAMES)):  # "Anna Hall" is a person
                end += 1
            else:
                break
        # A company suffix right after means "Anna Svensson AB" is a company.
        if end < len(words) and _base(words[end].text) in _COMPANY_SUFFIXES:
            return j
        return end

    def spans(self, text: str) -> list[tuple[int, int]]:
        words = [_Word(m.start(), m.end(), m.group(0)) for m in _WORD_RE.finditer(text)]
        if not words:
            return []
        blocked = self._blocked_ranges(text)
        # Standalone name-segment detection used to re-split the ENTIRE title
        # for every name-shaped word (quadratic for large or hostile titles).
        # A set retains the same any-segment matching semantics in constant time.
        standalone_segments = {
            piece.strip(" ,;()[]") for piece in _SEGMENT_SPLIT_RE.split(text)
        }
        found: list[tuple[int, int]] = []
        taken = [False] * len(words)
        # Whether each word starts inside a blocked range (a URL, a token…),
        # computed once: checking every range for every word was quadratic.
        in_blocked = _starts_in_ranges([w.start for w in words], blocked)

        # Brands named after a person: "Ralph Lauren Polo", "Ben & Jerry's", "Wendy's Menu".
        for i in range(len(words)):
            one = _base(words[i].text)
            two = f"{one} {_base(words[i + 1].text)}" if i + 1 < len(words) else ""
            if two in _PERSON_NAMED_BRANDS:
                taken[i] = taken[i + 1] = True
            elif (words[i].text.replace("’", "'").casefold() in _POSSESSIVE_BRANDS
                  and _POSSESSIVE_BRAND_NEXT_RE.match(text, words[i].end)):
                taken[i] = True

        def free(i: int) -> bool:
            return not taken[i] and not in_blocked[i]

        def add(i: int, j: int) -> None:
            if j <= i or not all(free(k) for k in range(i, j)):
                return
            for k in range(i, j):
                taken[k] = True
            found.append((words[i].start, words[j - 1].end))

        def prefix(i: int) -> str:
            # Only immediate preceding cue words matter; avoid copying and
            # repeatedly searching the growing full prefix (quadratic).
            end = words[i].start
            return text[max(0, end - 256):end]

        for i, w in enumerate(words):
            if not free(i) or not _is_capitalized(w.text):
                continue
            before = prefix(i)
            strong = bool(_STRONG_CUE_RE.search(before) or _HONORIFIC_RE.search(before))
            if not strong and _MESSAGE_CUE_RE.search(before) and (self._first(w.text) or self._surname(w.text)):
                end = self._extend_surnames(words, i, text, loose=True)
                if not self._before_place_or_org(words, end, text):
                    add(i, end)
                continue
            weak = bool(_WEAK_CUE_RE.search(before))
            key = _possessive_base(w.text)
            # "Frau Dr. Schmidt-Weber", "Mrs Prof. Lind": a second title is not
            # the name; the name follows it.
            if strong and _HONORIFIC_WORD_RE.fullmatch(w.text):
                continue

            # An initial after a title takes the surname with it: "Mr. J. Mbeki", "Rev. J. Habermehl".
            if (strong and len(w.text) == 1 and w.text.isupper() and i + 1 < len(words) and _HONORIFIC_RE.search(before)
                    and re.fullmatch(r"\.\s", text[w.end:words[i + 1].start]) and self._plain_name_word(words[i + 1].text)):
                add(i, self._extend_surnames(words, i + 1, text, loose=True))
                continue
            # Brands and fictional titles: "Dr. Oetker Pizza", "Mr. Bean - Netflix", "Frau Holle".
            if strong and _HONORIFIC_RE.search(before):
                hon = re.search(r"([^\s:(\[]+)\s*$", before)
                if hon and f"{hon.group(1).rstrip('.').casefold()} {key}" in _HONORIFIC_BRANDS:
                    continue
                if hon and hon.group(1).rstrip(".").casefold() == "rev" and re.fullmatch(r"[A-Z][0-9]?", w.text):
                    # A drawing or board revision: "Rev B - PCB", "Rev. C2 drawings".
                    continue
            if (strong and key in _ADDRESS_UNIT_WORDS and _STREET_DR_RE.search(before)
                    and re.match(r"\s*#?\d", text[w.end:])):
                continue
            # 1. Honorific / strong cue: "Dr. Lindqvist", "Chat with Sara Ek".
            if strong and (self._first(w.text) or self._surname(w.text) or (
                _HONORIFIC_RE.search(before) and self._plain_name_word(w.text)
            )):
                end = self._extend_surnames(words, i, text, loose=True)
                # "Reports to Head Office", "Owner: Billing Service": a surname-like
                # word followed by a place or service noun names a unit, not a person.
                if end > i + 1 and _base(words[end - 1].text) in _PLACE_WORDS and not self._first(w.text):
                    continue
                # "Möte med Lunds Kommun": a public body named after its town.
                if end > i + 1 and _base(words[end - 1].text) in PLACE_ORG_NOUNS and not self._first(w.text):
                    continue
                # "Email from Washington Post", "Wall Street Journal": a publication, not a person.
                if ((not self._first(w.text) or _fold(key) in _CITY_SURNAMES)
                        and any(_base(x.text) in _PUBLICATION_WORDS for x in words[i + 1:min(end + 1, len(words))])):
                    continue
                # "Meeting with Black Friday": a surname-like everyday word before another everyday word.
                stop = max(end, i + 2)
                if (end <= i + 2 and stop <= len(words) and not self._first(w.text) and not _HONORIFIC_RE.search(before)
                        and all(_base(x.text) in COMMON_TITLE_WORDS for x in words[i:stop])
                        and text[w.end:words[i + 1].start] == " "):
                    continue
                # "Meeting with Stockholm City", "Call with Berlin Mitte": a city and its district.
                if (i + 1 < len(words) and _fold(key) in _CITY_SURNAMES and not self._first(w.text)
                        and text[w.end:words[i + 1].start] == " " and _base(words[i + 1].text) in _CITY_DISTRICT_WORDS):
                    continue
                # "Sync with London team", "Call with Berlin office": a city that is also a surname.
                if (end == i + 1 and end < len(words) and _fold(key) in _CITY_SURNAMES
                        and text[w.end:words[end].start] == " " and _base(words[end].text) in _PLACE_WORDS):
                    continue
                if not self._before_place_or_org(words, end, text):
                    add(i, end)
                continue
            # 1b. Strong cue + two unlisted name-shaped words: "Chat with Priya Patel".
            if strong and self._plain_name_word(w.text) and i + 1 < len(words):
                nxt = words[i + 1]
                if (
                    text[w.end:nxt.start] == " "
                    and self._plain_name_word(nxt.text)
                    and not self._ambiguous(w.text)
                    and _base(w.text) not in _PLACE_WORDS and _base(nxt.text) not in _PLACE_WORDS
                    and _base(w.text) not in PLACE_ORG_NOUNS
                    and _base(nxt.text) not in _PUBLICATION_WORDS and _base(nxt.text) not in PLACE_ORG_NOUNS
                    and _base(nxt.text) not in _CITY_DISTRICT_WORDS
                    and not (_base(w.text) in COMMON_TITLE_WORDS and _base(nxt.text) in COMMON_TITLE_WORDS)
                    and not (i + 2 < len(words) and _base(words[i + 2].text) in _COMPANY_SUFFIXES)
                    and not self._before_place_or_org(words, i + 2, text)
                ):
                    add(i, i + 2)
                    continue

            if self._first(w.text):
                end = self._extend_surnames(words, i, text, loose=not self._ambiguous(w.text))
                has_surname = end > i + 1
                if self._before_place_or_org(words, end, text):
                    continue
                if self._ambiguous(w.text):
                    # "Rose Svensson" yes; "Rose garden", "May report" no.
                    if has_surname and self._surname(words[i + 1].text):
                        add(i, end)
                    elif not has_surname and self._coordinated(words, i, text):
                        # "Mark / Jessica": paired with an unambiguous first name.
                        add(i, end)
                    continue
                # 2. "First Surname" pair anywhere, or a listed first name after a cue.
                if has_surname or weak:
                    add(i, end)
                    continue
                # 3. "Johan and Anna" / "Johan och Anna".
                if self._coordinated(words, i, text):
                    add(i, end)
                    continue
                # 4. A title segment that is just a first name: "Johan | Microsoft Teams".
                if w.text in standalone_segments:
                    add(i, end)
                    continue
                # 4b. Possessive first name: "Rachel's onboarding checklist".
                if w.text.endswith(("'s", "’s")):
                    add(i, end)
                    continue
                continue

            # 5. "Surname, Firstname" / "Surname Firstname" (EHR / directory order).
            if self._surname(w.text) and not self._ambiguous(w.text) and i + 1 >= len(words):
                # A surname that ends the text after a cue: "Invoice from Lindqvist".
                # Cities that are also surnames end travel titles: "Flight to Berlin".
                if weak and key not in AMBIGUOUS_NAMES and _fold(key) not in _CITY_SURNAMES:
                    add(i, i + 1)
                continue
            if self._surname(w.text) and not self._ambiguous(w.text) and i + 1 < len(words):
                gap = text[w.end:words[i + 1].start]
                # Same line only: "Best,\nRose" is a sign-off and a name, not "Surname, First".
                # A sign-off word is never the surname: "Best, Anna Lindqvist".
                if (gap.strip() == "," and "\n" not in gap and self._first(words[i + 1].text)
                        and key not in _SIGNOFF_WORDS):
                    # "Wise, Anna Lindqvist": a surname after the given name belongs to the same span.
                    if (i + 2 < len(words) and text[words[i + 1].end:words[i + 2].start] == " "
                            and self._surname(words[i + 2].text)):
                        add(i, i + 3)
                    else:
                        add(i, i + 2)
                    continue
                nxt = words[i + 1].text
                if gap == " " and self._first(nxt) and not self._ambiguous(nxt) and not self._surname(nxt) and (
                    i + 2 >= len(words) or not self._surname(words[i + 2].text)
                ):
                    add(i, i + 2)
                    continue
                if weak and key not in AMBIGUOUS_NAMES:
                    # "with Bartholomew Quist": both listed surnames are one name.
                    end = self._extend_surnames(words, i, text, loose=False)
                    if end == i:  # "with Lindqvist Bygg AB" is a company
                        continue
                    if end == i + 1 and _fold(key) in _CITY_SURNAMES:  # "Trip to Berlin - Notes"
                        continue
                    # "Re: Green Field": surnames that are also everyday words name a topic.
                    # "Re: Black Friday": the same for one such surname before an everyday word.
                    stop = max(end, i + 2) if end == i + 1 and text[w.end:words[i + 1].start] == " " else end
                    if (stop > i + 1 and stop <= len(words) and not _HONORIFIC_RE.search(text[max(0, w.start - 12):w.start])
                            and all(_base(x.text) in COMMON_TITLE_WORDS for x in words[i:stop])):
                        continue
                    if not self._before_place_or_org(words, end, text):
                        add(i, end)
                    continue

            # 6. Already learned full identities: "Koyar Afrasyab".
            if i + 1 < len(words) and text[w.end:words[i + 1].start] == " ":
                pair = f"{key} {_possessive_base(words[i + 1].text)}"
                if (
                    self._is_learned(pair)
                    and not self._stop(key)
                    and key not in ORGANIZATIONS
                    and self._plain_name_word(words[i + 1].text)
                ):
                    add(i, i + 2)

        return sorted(found)

    def _coordinated(self, words: list[_Word], i: int, text: str) -> bool:
        """True for either side of "Johan and Anna" / "Johan och Anna" / "Johan & Anna"."""
        joiners = {"and", "och", "og", "und"}

        # At least one side must be an unambiguous first name: "Mark / Jessica"
        # counts, "May / June" does not.
        this_clear = not self._ambiguous(words[i].text)

        def partner(j: int) -> bool:
            if not (0 <= j < len(words) and self._first(words[j].text)):
                return False
            return this_clear or not self._ambiguous(words[j].text)

        # "&" is not a word token, so it shows up as the gap between neighbours.
        symbols = {"&", "/", "+"}
        if i + 1 < len(words) and text[words[i].end:words[i + 1].start].strip() in symbols and partner(i + 1):
            return True
        if i > 0 and text[words[i - 1].end:words[i].start].strip() in symbols and partner(i - 1):
            return True
        if i + 2 < len(words) and words[i + 1].text.casefold() in joiners and partner(i + 2):
            return True
        return i >= 2 and words[i - 1].text.casefold() in joiners and partner(i - 2)

    def _alone_in_segment(self, text: str, w: _Word) -> bool:
        pieces = _SEGMENT_SPLIT_RE.split(text)
        return any(piece.strip(" ,;()[]") == w.text for piece in pieces)

    def _blocked_ranges(self, text: str) -> list[tuple[int, int]]:
        ranges = [(m.start(), m.end()) for m in _TOKEN_RE.finditer(text)]
        ranges += [(m.start(), m.end()) for m in _URL_RE.finditer(text)]
        ranges += [(m.start(1), m.end(1)) for m in _GIT_BRANCH_RE.finditer(text)]
        ranges += [(m.start(1), m.end(1)) for m in _DESTINATION_RE.finditer(text)]
        low = text.casefold()
        for phrase in self._never:
            for m in re.finditer(rf"(?<!\w){re.escape(phrase)}(?!\w)", low):
                ranges.append((m.start(), m.end()))
        return ranges

    # -- replacement --------------------------------------------------------------------

    def person_token(self, name: str) -> str:
        normalized = re.sub(r"\s+", " ", name).strip().casefold()
        for suffix in ("'s", "’s"):
            if normalized.endswith(suffix):
                normalized = normalized[: -len(suffix)]
        seen = getattr(_NAMES_SEEN, "names", None)
        if seen is not None:
            seen.append(normalized)
        if normalized in self._owner:
            return "OWNER"
        return self._learned_token(normalized) or self._token("PERSON", normalized)

    def redact(self, text: str) -> str:
        if not text or not any(ch.isalpha() or ch.isdigit() for ch in text):
            return text
        # Unusual spacing, invisible characters, decomposed accents or
        # fullwidth letters must not hide a name ("Anna\u00a0Svensson",
        # "Jo\u0308nsson" from macOS file names). Text with nothing to hide is
        # returned exactly as typed.
        from shared.core.text_variants import detect_on_plain

        return detect_on_plain(text, self._redact_text)

    def _redact_text(self, text: str) -> str:
        outer = getattr(_NAMES_SEEN, "names", None)
        _NAMES_SEEN.names = []
        try:
            if "_" in text:
                text = _UNDERSCORE_NAME_RE.sub(self._underscore_name, text)
            text = _CAMEL_NAME_RE.sub(self._underscore_name, text)
            text = self._lowercase_full_names(text)
            out = self._redact_once(text)
            return self._repeat_mentions(out, _NAMES_SEEN.names)
        finally:
            _NAMES_SEEN.names = outer

    def _underscore_name(self, m: re.Match[str]) -> str:
        first, last = m.group(1).capitalize(), m.group(2).capitalize()
        if self._first(first) and not self._ambiguous(first) and self._surname(last):
            return self.person_token(f"{first} {last}")
        return m.group(0)

    def _lowercase_full_names(self, text: str) -> str:
        """Tokenise "anna svensson" when both words are listed and neither is a word.

        A surname that is also a given name ("james wilson", "morgan stanley")
        or an everyday word ("emma brown", "mark price") stays as written.
        """
        pieces: list[str] = []
        pos = 0
        for m in _LOWER_PAIR_RE.finditer(text):
            first, last = m.group("f"), m.group("l")
            if m.start() < pos or first not in FIRST_NAMES or last not in SURNAMES or last in FIRST_NAMES:
                continue
            if any(w in STOPWORDS or w in LOWERCASE_COMMON_WORDS or w in COMMON_TITLE_WORDS or w in _WORD_SURNAMES
                   or w in AMBIGUOUS_NAMES or w in ORGANIZATIONS or w in PLACE_ORG_NOUNS or w in self._never_words
                   for w in (first, last)):
                continue
            end = m.start() + len(first) + 1 + len(last)
            pieces += [text[pos:m.start()], self.person_token(f"{first.capitalize()} {last.capitalize()}")]
            pos = end
        return "".join(pieces) + text[pos:] if pieces else text

    def _repeat_mentions(self, out: str, names: list[str]) -> str:
        """Later bare mentions of a person found in this text get that person's token.

        "Meeting with Anna Berg. Later Berg said..." and "Hej Anna! Anna, kan
        du..." name the same person twice; the second mention has no cue of its
        own. Only capitalised words that are part of a detected name count, and
        ambiguous given names, stop words and parts shared by two people do not.
        """
        if not names:
            return out
        parts: dict[str, str] = {}
        shared: set[str] = set()
        for name in dict.fromkeys(names):
            for word in name.split():
                key = word.strip("'’-.")
                if (len(key) < 3 or not key.isalpha() or key in STOPWORDS or key in AMBIGUOUS_NAMES
                        or key in ORGANIZATIONS or key in LOWERCASE_COMMON_WORDS or key in self._never_words):
                    continue
                if parts.get(key, name) != name:
                    shared.add(key)
                parts.setdefault(key, name)
        for key in shared:
            parts.pop(key, None)
        if not parts:
            return out

        # URLs, tokens and path segments stay as they are, like in detection.
        blocked = self._blocked_ranges(out)
        candidates = [m for m in _CAPITALISED_MENTION_RE.finditer(out) if m.group("word").casefold() in parts]
        if not candidates:
            return out
        inside = _starts_in_ranges([m.start() for m in candidates], blocked)
        pieces: list[str] = []
        last = 0
        for m, in_blocked in zip(candidates, inside):
            before = out[m.start() - 1] if m.start() else ""
            after = out[m.end()] if m.end() < len(out) else ""
            if in_blocked or (before and before in "/\\") or (after and after in "/\\"):
                continue
            pieces.append(out[last:m.start()])
            pieces.append(self.person_token(parts[m.group("word").casefold()]) + (m.group("poss") or ""))
            last = m.end()
        pieces.append(out[last:])
        return "".join(pieces)

    def _redact_once(self, text: str) -> str:
        out = text
        # User "always redact" phrases first (whole-word, case-insensitive).
        for phrase in self._always:
            out = re.sub(
                rf"(?<!\w){re.escape(phrase)}(?!\w)",
                lambda m: self._token("PERSON", m.group(0)),
                out,
                flags=re.IGNORECASE,
            )
        # Long reference numbers (10+ digits) that storage hardening kept.
        blocked = self._blocked_ranges(out)
        out = _LONG_ID_RE.sub(
            lambda m: m.group(0) if any(a <= m.start() < b for a, b in blocked) else self._token("ID", m.group(0)),
            out,
        )
        # Surname-first entries ("Patient: Habermehl, Quirin") run before the
        # field cues, which would otherwise take the surname alone.
        surname_blocked = self._pair_blocked
        def surname_first_field(m: re.Match[str]) -> str:
            def entry(e: re.Match[str]) -> str:
                last, first = e.group("last"), e.group("first")
                if any(w.casefold() in surname_blocked or w.casefold() in _PLACE_WORDS for w in (last, first)):
                    return e.group(0)
                return self.person_token(f"{first} {last}")
            rest = m.group("rest")
            # "Attendees: Oskar, Lars, Priya" is a list of given names; Outlook
            # separates surname-first entries with semicolons.
            if rest.count(",") > 1 and ";" not in rest:
                return m.group(0)
            return m.group("head") + _SURNAME_FIRST_ENTRY_RE.sub(entry, rest)

        if "," in out and ":" in out:
            out = _SURNAME_FIRST_FIELD_RE.sub(surname_first_field, out)
        if "," in out:
            def surname_first_cue(m: re.Match[str]) -> str:
                last, first = m.group("last"), m.group("first")
                # "Re: Budget, Timeline", "Call with Sales, Marketing": topics, not a person.
                if any(w.casefold() in surname_blocked or w.casefold() in _PLACE_WORDS or w.casefold() in LOWERCASE_COMMON_WORDS
                       or w.casefold() in COMMON_TITLE_WORDS or w.casefold() in ORGANIZATIONS or self._stop(w)
                       or w.casefold() in _TEAM_WORDS or w.casefold() in _CITY_SURNAMES for w in (last, first)):
                    return m.group(0)
                # Without "with", "Re: Stockholm, Sweden" or "Re: Salt, Pepper" is a topic: one side must be a listed name.
                if m.group("with") is None and not (
                        (self._first(first) and not self._ambiguous(first)) or self._surname(last)):
                    return m.group(0)
                return m.group("head") + self.person_token(f"{first} {last}")
            out = _SURNAME_FIRST_CUE_RE.sub(surname_first_cue, out)
        # Field identity cues run before generic span detection so an
        # unrelated status word (e.g. "Refund Approved") isn't swallowed
        # as a third component of an uncommon name.
        out = redact_labeled_person_fields(
            out, person_token=self.person_token,
            blocked_names=self._name_blocked,
        )
        out = _OTHER_SCRIPT_NAME_RE.sub(
            lambda m: m.group(0) if _GROUP_WORD_RE.search(m.group("name"))
            else m.group("cue") + self.person_token(m.group("name")), out)
        def gig_person(m: re.Match[str]) -> str:
            name = m.group("name") or m.group("name2") or m.group("name3")
            # A full name ("Your driver Quirin Habermehl") is checked word by word,
            # so "Your Order is on the way" or "Your host Airbnb Plus" stay readable.
            if name.casefold() in ORGANIZATIONS or any(
                    w.casefold() in reply_gig_blocked or w.casefold() in LOWERCASE_COMMON_WORDS
                    or w.casefold() in _APP_SEGMENT_WORDS or w.casefold() in ORGANIZATIONS
                    or (w.casefold() in STOPWORDS and w.casefold() not in FIRST_NAMES) for w in name.split()):
                return m.group(0)
            # "Your host Berlin Apartments": a city first names a place, unless it is also a given name.
            lead = name.split()[0]
            if " " in name and (_fold(lead) in _CITY_SURNAMES or lead.casefold() in _CITY_SURNAMES) and not self._first(lead):
                return m.group(0)
            # German nouns are capitalised too ("Ihr Fahrer Handbuch"), so a
            # capitalised role needs the app or a known given name.
            if m.group("cue2") and re.search(r"Fahrer|Kurier|Gastgeber|Dasher|Shopper", m.group("cue2")) and not (
                    self._first(name.split()[0]) or re.search(_GIG_APP, out)):
                return m.group(0)
            if m.group("name3"):
                return self.person_token(name) + m.group("cue3")
            return (m.group("cue") or m.group("cue2")) + self.person_token(name)
        reply_gig_blocked = {"uber", "bolt", "lyft", "friends", "family", "order", "package", "food", "support",
                             "team", "account", "trip", "help", "the", "it", "this", "everyone", "santa",
                             "airbnb", "vrbo", "wolt", "doordash", "instacart", "deliveroo", "foodora", "lieferando",
                             "glovo", "grab", "cabify", "careem", "didi", "ola", "summer", "winter", "spring", "autumn",
                             "fall", "christmas", "winter", "dinner", "lunch", "breakfast", "delivery", "driver", "host",
                             "profil", "profile", "license", "licence", "dashboard", "app", "rating", "ratings"}
        out = _RIDE_DRIVER_RE.sub(gig_person, out)
        if "/" in out:
            def travel_name(m: re.Match[str]) -> str:
                surname, given = m.group("name").split("/", 1)
                # The travel word sits just before the name, as on a pass or ticket.
                before = re.split(r"[.!?;\n]\s", out[max(0, m.start() - 40):m.start()])[-1]
                if not _TRAVEL_CONTEXT_RE.search(before) or {surname, given.split()[0]} & _TRAVEL_NON_NAMES or not (
                        m.group("title") or (len(surname) >= 3 and len(given.split()[0]) >= 3)):
                    return m.group(0)
                return self.person_token(m.group("name")) + (m.group("title") or "")
            out = _TRAVEL_NAME_RE.sub(travel_name, out)
        out = _OTHER_SCRIPT_DOC_RE.sub(
            lambda m: m.group(0) if _GROUP_WORD_RE.search(m.group("name"))
            or any(len(w) < 3 for w in m.group("name").split())
            else m.group("cue") + self.person_token(m.group("name")), out)
        reply_blocked = self._name_blocked
        def hr_name_lower(m: re.Match[str]) -> str:
            key = "name3" if m.group("name3") else "name5"
            words = re.split(r"[-_ ]", m.group(key))
            if any(w in reply_blocked or w in LOWERCASE_COMMON_WORDS or w in _PLACE_WORDS
                   or w in _DOCUMENT_WORDS or w in _ROLE_WORDS or w in {"page", "photo", "old", "new"}
                   for w in words):
                return m.group(0)
            s0, e0 = m.start(key) - m.start(), m.end(key) - m.start()
            return m.group(0)[:s0] + self.person_token(" ".join(w.capitalize() for w in words)) + m.group(0)[e0:]
        def hr_name(m: re.Match[str], fold_upper: bool = False) -> str:
            key = "name" if m.group("name") else "name2" if m.group("name2") else "name3"
            name = m.group(key)
            # "Itinerary - Los Angeles", "Boarding pass - San Francisco": a destination, not the traveller.
            if " ".join(name.split()[:2]).casefold() in _MULTIWORD_PLACES:
                return m.group(0)
            # "Reisekostenabrechnung Quirin Habermehl März": a trailing month is not part of the name.
            tail = ""
            # "Uppsägning Quirin Habermehl-Rapport": a hyphenated suffix that is an
            # everyday or document word is a file label, not a double-barrelled surname.
            while "-" in name.rsplit(" ", 1)[-1]:
                stem, _, suffix = name.rpartition("-")
                folded = suffix.casefold()
                if not (folded in reply_blocked or folded in COMMON_TITLE_WORDS or folded in _DOCUMENT_WORDS
                        or folded in LOWERCASE_COMMON_WORDS):
                    break
                name, tail = stem, "-" + suffix + tail
            # "Mahnung-Media-Markt.pdf": once the label is stripped a single word is left, not a full name.
            if tail and not re.search(r"[\s_-]", name):
                return m.group(0)
            parts = name.split(" ")
            while (len(parts) > 2 or (len(parts) == 2 and self._first(parts[0]) and not self._ambiguous(parts[0])
                                       and parts[-1].casefold() in _TRAILING_QUALIFIERS)) \
                    and parts[-1].casefold() in reply_blocked:
                tail = " " + parts.pop() + tail
            if tail:
                name = " ".join(parts)
            # "Booking confirmation - Hotel Sacher Wien": after a venue word the rest names the venue.
            if len(parts) >= 2 and parts[0].casefold() in _VENUE_HEAD_WORDS:
                return m.group(0)
            # "Krankmeldung Schule Quirin Habermehl": a leading institution word is not part of the name.
            head = ""
            if len(parts) == 3 and (parts[0].casefold() in PLACE_ORG_NOUNS or parts[0].casefold() in reply_blocked
                                    or parts[0].casefold() in _LEADING_LABEL_WORDS):
                head = parts.pop(0) + " "
                name = " ".join(parts)
            if any(w.casefold() in reply_blocked or w.casefold() in LOWERCASE_COMMON_WORDS
                   or w.casefold() in _DOCUMENT_WORDS or w.casefold() in _ROLE_WORDS or w.casefold() in _PLACE_WORDS
                   or w.casefold() in PLACE_ORG_NOUNS
                   for w in re.split(r"[\s_-]+", name) if w not in _NAME_PARTICLES):
                return m.group(0)
            # "Neighbour - Noise Reduction", "Lawyer - Contract Termination": an abstract noun ending is
            # not a given name or surname unless a name list knows it ("Blankenship", "Clement").
            if any(_ABSTRACT_NOUN_END_RE.search(w.casefold()) and w.casefold() not in SURNAMES
                   and w.casefold() not in FIRST_NAMES for w in re.split(r"[\s_-]+", name) if w):
                return m.group(0)
            # "Reseräkning Stockholm Göteborg" names a trip, not a person.
            if all(_fold(w) in _CITY_SURNAMES or w.casefold() in _CITY_SURNAMES
                   for w in re.split(r"[\s_-]+", name) if w):
                return m.group(0)
            # "Physiotherapie Berlin Mitte": a city first is a place, unless it is also a given name ("Victoria").
            first_word = re.split(r"[\s_-]+", name)[0]
            # "Bewerbung MacBook Pro": a Mac or Mc word where the given name belongs is a product, not a person.
            if re.match(r"Ma?c[A-Z]", first_word) and first_word.casefold() not in SURNAMES:
                return m.group(0)
            if first_word.casefold() in _CITY_SURNAMES and not self._first(first_word):
                return m.group(0)
            s0, e0 = m.start(key) - m.start(), m.end(key) - m.start()
            canonical = name.replace("_", " ")
            if " " not in name:  # a file name joins the words: "Ylvi-Habermehl-Resume.pdf", "Reisepass-Ylvi-Habermehl.jpg"
                canonical = canonical.replace("-", " ")
            if fold_upper:
                canonical = " ".join(w.capitalize() if len(w) > 2 and w.isupper() else w for w in canonical.split(" "))
            return m.group(0)[:s0] + head + self.person_token(canonical) + tail + m.group(0)[e0:]
        def hr_file_name(m: re.Match[str]) -> str:
            raw = m.group("name") or m.group("name2")
            for w in re.split(r"[_-]", raw):
                # "Arbeitsvertrag_Teilzeit_NRW.pdf", "Lohnabrechnung_Acme_GMBH.pdf": agencies and acronyms rarely carry two vowels.
                if len(w) > 2 and w.isupper() and (w.casefold() in _ACRONYM_WORDS or (
                        sum(ch in "AEIOUYÄÖÜÅÉÈ" for ch in w) < 2 and w.casefold() not in SURNAMES)):
                    return m.group(0)
            return hr_name(m, fold_upper=True)
        out = _HR_FILE_RE.sub(
            lambda m: hr_name(m) if m.groupdict().get("name") or m.groupdict().get("name2") else hr_name_lower(m), out)
        if "_" in out or "-" in out:
            out = _HR_DOC_FILE_RE.sub(hr_file_name, out)
        out = _HR_DOC_NAME_RE.sub(hr_name, out)
        if ".vcf" in out.casefold():
            out = _VCARD_NAME_RE.sub(hr_name, out)
        def hr_application(m: re.Match[str]) -> str:
            # "Application Load Balancer", "Application Express - Oracle Apex": the English word also names
            # software, so after it the name needs a known given name; "Bewerbung" and "ansökan" do not.
            lead = m.group(0)[:m.start("name") - m.start()].casefold()
            if "application" in lead and not re.search(r"(?:job|spontaneous)\s+application|^\s*(?:aw|re|fwd?|wg|sv|vs|tr)\s*:", lead):
                first = m.group("name").split()[0]
                if not self._first(first) or self._ambiguous(first):
                    return m.group(0)
            return hr_name(m)
        out = _APPLICATION_NAME_RE.sub(hr_application, _APPLICATION_DIRECT_RE.sub(hr_application, out))
        if _HR_DOC_LEAD_RE.match(out):
            out = _HR_DOC_SEGMENT_RE.sub(hr_name, out)
        if _HR_DOC_TRAIL_RE.search(out):
            out = _HR_DOC_FIRST_SEGMENT_RE.sub(hr_name, out)
        def record_name(m: re.Match[str]) -> str:
            words = m.group("name").split()
            folded = [w.casefold() for w in words]
            if any(w in _ORG_SUFFIX_WORDS or w in _TICKET_WORDS for w in folded):
                return m.group(0)
            # Ticket subjects are free text: an unlisted pair needs to look like a name.
            listed = any(_fold(w) in FIRST_NAMES or _fold(w) in SURNAMES for w in folded)
            if not listed and any(w.endswith(("ed", "ing", "en", "ad", "at")) for w in folded):
                return m.group(0)
            return hr_name(m)
        out = _RECORD_NAME_RE.sub(record_name, out)
        if out.endswith(("Outlook", "Gmail", "Mail", "Fastmail", "GMX", "Web.de")):
            out = _MAILBOX_OWNER_RE.sub(
                lambda m: m.group(0) if any(w.casefold() in _TICKET_WORDS or w.casefold() in _ORG_SUFFIX_WORDS
                                            for w in m.group("name").split())
                # An open message's subject sits in the same place: "Green Field - Outlook".
                or (not self._first(m.group("name").split()[0])
                    and all(w.casefold() in COMMON_TITLE_WORDS for w in m.group("name").split()))
                else hr_name(m), out)
        if _UPPER_PAIR_RE.search(out):
            out = _HR_DOC_NAME_UPPER_RE.sub(
                # A bare space only joins a name when the document word is shouted too: "LEBENSLAUF YLVI HABERMEHL".
                lambda m: m.group(0) if m.group("space") and not m.group(0)[:m.start("sep") - m.start()].isupper()
                else hr_name(m) if not any(len(w) > 1 and w.isupper() and w.casefold() in _ACRONYM_WORDS
                                                for w in (m.group("name") or m.group("name2")).split()) else m.group(0),
                out)
        def hr_name_variant(m: re.Match[str]) -> str:
            key = "name" if m.group("name") else "name2"
            raw = m.group(key)
            words = [w.strip(".,") for w in raw.split() if len(w.strip(".,")) > 1 and w not in _NAME_PARTICLES]
            if any(w.casefold() in reply_blocked or w.casefold() in LOWERCASE_COMMON_WORDS
                   or w.casefold() in _DOCUMENT_WORDS or w.casefold() in _ROLE_WORDS
                   or w.casefold() in _PLACE_WORDS or w.casefold() in _ACRONYM_WORDS
                   or w.casefold() in _GENERIC_GREETING for w in words):
                return m.group(0)
            # "Arbeitsvertrag Anlage A.": after a bare space only the comma form counts.
            # "Lebenslauf Q. Habermehl": an initial before a surname still names the person.
            upper_surname = len(words) == 2 and words[1].isupper() and not words[0].isupper()
            particle = any(w in _NAME_PARTICLES for w in raw.split())
            if (upper_surname or particle) and (not self._first(words[0]) and not particle):
                # "Lebenslauf Quirin HABERMEHL" without a known given name may be a heading with an acronym.
                # Agencies and acronyms ("Logbook DVLA") rarely carry two vowels; surnames do ("HABERMEHL").
                if words[1].casefold() in _ACRONYM_WORDS or len(words[1]) <= 3 \
                        or (upper_surname and sum(ch in "AEIOUYÄÖÜÅÉÈ" for ch in words[1]) < 2
                            and _fold(words[1]) not in SURNAMES and words[1].casefold() not in SURNAMES):
                    return m.group(0)
            if key == "name2" and m.group("space2") and "," not in raw and not re.match(r"[A-ZÀ-ÖØ-Þ]\.", raw) \
                    and not upper_surname and not particle:
                return m.group(0)
            # "Mietvertrag S. Berlin": an initial before a city names a place.
            if re.match(r"[A-ZÀ-ÖØ-Þ]\.", raw) and (_fold(words[-1]) in _CITY_SURNAMES or words[-1].casefold() in _CITY_SURNAMES):
                return m.group(0)
            if "," in raw:
                last, first = (part.strip() for part in raw.split(",", 1))
                # "Mietvertrag Berlin, Mitte": without a dash or colon the given name must be a known one.
                # "Lebenslauf Habermehl, Anna", "Arbeitsvertrag Schmidt, Quirin": a listed surname first also counts.
                if key == "name2" and m.group("space2") and not self._first(first) \
                        and (_fold(last).casefold() not in SURNAMES or _fold(last) in _CITY_SURNAMES or last.casefold() in _CITY_SURNAMES):
                    return m.group(0)
                canonical = f"{first} {last.capitalize() if last.isupper() else last}"
            elif upper_surname:
                canonical = f"{words[0]} {words[1].capitalize()}"
            else:
                canonical = raw
            s0, e0 = m.start(key) - m.start(), m.end(key) - m.start()
            return m.group(0)[:s0] + self.person_token(canonical) + m.group(0)[e0:]
        if "," in out or "." in out or _VARIANT_HINT_RE.search(out):
            out = _HR_DOC_NAME_VARIANT_RE.sub(hr_name_variant, out)
        def hr_couple(m: re.Match[str]) -> str:
            first, name = m.group("first"), m.group("name")
            if any(w.casefold() in reply_blocked or w.casefold() in LOWERCASE_COMMON_WORDS
                   or w.casefold() in _DOCUMENT_WORDS or w.casefold() in _ROLE_WORDS
                   or w.casefold() in _PLACE_WORDS or w.casefold() in PLACE_ORG_NOUNS
                   or w.casefold() in _GENERIC_GREETING for w in [first, *name.split()]):
                return m.group(0)
            # "Kündigung Strom und Gas Anbieter": one of the two must be a known given name.
            if not (self._first(first) or self._first(name.split()[0])):
                return m.group(0)
            surname = name.split()[-1]
            s1, e1 = m.start("first") - m.start(), m.end("first") - m.start()
            s2, e2 = m.start("name") - m.start(), m.end("name") - m.start()
            g = m.group(0)
            return g[:s1] + self.person_token(f"{first} {surname}") + g[e1:s2] + self.person_token(name) + g[e2:]
        if " und " in out or " and " in out or " och " in out or " og " in out or " & " in out:
            out = _HR_DOC_COUPLE_RE.sub(hr_couple, out)
        def possessive_owner(m: re.Match[str]) -> str:
            if m.group("sv1"):
                w = m.group("sv1").casefold()
                bases = {w, w + "s", w[:-1], w[:-2], w[:-3]}
                if any(b in reply_blocked or b in LOWERCASE_COMMON_WORDS or b in STOPWORDS
                       or b in _DOCUMENT_WORDS or b in _ROLE_WORDS or b in _POSSESSIVE_PARTY_WORDS
                       or b in _PLACE_WORDS or b in _HEALTH_NON_NAMES or b in _GENERIC_GREETING for b in bases):
                    return m.group(0)
                # Common nouns take the genitive too ("Chefens", "Bolagets"), so the base must be a given name.
                if not self._first(m.group("sv1")):
                    return m.group(0)
                return self.person_token(m.group("sv1")) + "s"
            name = m.group("name") or m.group("full") or m.group("sv") or m.group("atname")
            suffix = m.group("s") or m.group("fs") or m.group("svs") or m.group("ats")
            words = name.split()
            lead = ""
            # "Join Quirin Habermehl's meeting": a leading verb or determiner is not the name.
            health = m.group("health") is not None
            if health and any(w.casefold() in LOWERCASE_COMMON_WORDS or w.casefold() in _HEALTH_NON_NAMES
                              or w.casefold() in _GENERIC_GREETING or w.casefold() in _ROLE_WORDS
                              or w.casefold() in _POSSESSIVE_PARTY_WORDS for w in words[-1:]):
                return m.group(0)
            # "Washington Post's Post | LinkedIn": company pages post too, so every word must read as a name.
            # "Shopping at Trader Joe's", "Mass at St Patrick's": shops and churches take the possessive too.
            if m.group("atname") and words[0].casefold() in _AT_VENUE_LEAD_WORDS:
                return m.group(0)
            if (m.group("li") is not None or m.group("atname")) and any(
                    w.casefold() in COMMON_TITLE_WORDS or w.casefold() in ORGANIZATIONS or self._stop(w)
                    or w.casefold() in _ROLE_WORDS or w.casefold() in LOWERCASE_COMMON_WORDS for w in words):
                return m.group(0)
            if words[0].casefold() in _POSSESSIVE_LEAD_WORDS:
                if len(words) < (2 if health else 3):
                    return m.group(0)
                lead, name = words[0] + " ", " ".join(words[1:])
            if any(w.casefold() in reply_blocked for w in name.split()):
                return m.group(0)
            # "Apple Stores iPhone", "Media Markts iPhone": a shop or brand in the genitive.
            if m.group("sv") and _DEVICE_AFTER_RE.match(m.string, m.end()) and any(w.casefold() in COMMON_TITLE_WORDS or w.casefold() in ORGANIZATIONS
                                     or (w + "s").casefold() in COMMON_TITLE_WORDS for w in name.split()) and not (
                    self._first(name.split()[0]) and not self._ambiguous(name.split()[0])):
                return m.group(0)
            return lead + self.person_token(name) + suffix

        def couple_event(m: re.Match[str]) -> str:
            sides = [m.group("a") or m.group("a2"), m.group("b") or m.group("b2")]
            owner = ""
            if m.group("a2") and sides[1][-2:] in ("'s", "’s"):  # "Ylvi Brennecke and Quirin Habermehl's wedding"
                sides[1], owner = sides[1][:-2], sides[1][-2:]
            for side in sides:
                words = side.split()
                if any(w.casefold() in reply_blocked or w.casefold() in LOWERCASE_COMMON_WORDS
                       or w.casefold() in _DOCUMENT_WORDS or w.casefold() in _PLACE_WORDS
                       or w.casefold() in _GENERIC_GREETING for w in words):
                    return m.group(0)
                # A lone first name must be a listed given name: "Wedding - Salt & Pepper" is not a couple.
                if len(words) == 1 and not self._first(words[0]):
                    return m.group(0)
            if m.group("a2"):
                rest = m.group(0)[m.end("b2") - m.start():]
                return self.person_token(sides[0]) + m.group("join2") + self.person_token(sides[1]) + owner + rest
            prefix = m.group(0)[:m.start("a") - m.start()]
            return prefix + self.person_token(sides[0]) + m.group("join") + self.person_token(sides[1])

        if "&" in out or "+" in out or re.search(r"\s(?:and|och|und|et|y)\s", out):
            out = _COUPLE_EVENT_RE.sub(couple_event, out)

        out = _POSSESSIVE_OWNER_RE.sub(
            possessive_owner, out)

        def channel_slug(m: re.Match[str]) -> str:
            parts = re.split(r"([-_])", m.group("slug"))
            words = parts[0::2]
            if len(words) < 2:
                return m.group(0)
            out_parts = list(parts)
            i = 0
            changed = False
            while i + 1 < len(words):
                a, b = words[i].capitalize(), words[i + 1].capitalize()
                if len(a) > 2 and len(b) > 2 and self._first(a) and not self._ambiguous(a):
                    if self._surname(b) and not self._ambiguous(b):
                        out_parts[2 * i] = self.person_token(f"{a} {b}")
                        out_parts[2 * i + 1] = out_parts[2 * i + 2] = ""
                        changed, i = True, i + 2
                        continue
                    if self._first(b) and not self._ambiguous(b):
                        out_parts[2 * i] = self.person_token(a)
                        out_parts[2 * i + 2] = self.person_token(b)
                        changed, i = True, i + 2
                        continue
                i += 1
            return "#" + "".join(out_parts) if changed else m.group(0)

        if "#" in out:
            out = _CHANNEL_SLUG_RE.sub(channel_slug, out)

        def full_listed(a: str, b: str) -> bool:
            a, b = a.capitalize(), b.capitalize()
            return (len(a) > 2 and len(b) > 2 and self._first(a) and not self._ambiguous(a)
                    and self._surname(b) and not self._ambiguous(b))

        def title_name(word: str) -> bool:
            return len(word) > 2 and word.isalpha() and word[0].isupper() and word[1:].islower()

        def file_vocabulary(word: str) -> bool:
            key = word.casefold()
            return (key in STOPWORDS or key in LOWERCASE_COMMON_WORDS or key in COMMON_TITLE_WORDS
                    or key in _DOCUMENT_WORDS or key in ORGANIZATIONS or key in _PLACE_WORDS
                    or key in PLACE_ORG_NOUNS or key in MONTHS_DAYS or key in _TEAM_WORDS)

        def file_stem(m: re.Match[str]) -> str:
            parts = re.split(r"([-_.])", m.group("stem"))
            changed = False
            for idx in range(0, len(parts), 2):
                camel = _CAMEL_PAIR_RE.findall(parts[idx])
                if len(camel) == 2 and "".join(camel) == parts[idx] and full_listed(*camel):
                    parts[idx] = self.person_token(" ".join(camel))
                    changed = True
            idx = 0
            while idx + 2 < len(parts):
                a, b = parts[idx], parts[idx + 2]
                if a.isalpha() and b.isalpha() and (a.islower() == b.islower()) and full_listed(a, b):
                    parts[idx] = self.person_token(f"{a.capitalize()} {b.capitalize()}")
                    parts[idx + 1] = parts[idx + 2] = ""
                    changed = True
                    idx += 4
                    continue
                # Surname first, as HR and school systems export: "Lindqvist_Anna_Zeugnis.pdf".
                if (a.isalpha() and b.isalpha() and (a.islower() == b.islower()) and parts[idx + 1] == "_"
                        and full_listed(b, a)):
                    parts[idx] = self.person_token(f"{b.capitalize()} {a.capitalize()}")
                    parts[idx + 1] = parts[idx + 2] = ""
                    changed = True
                    idx += 4
                    continue
                # A listed given name and a Title-case second name inside a longer document
                # stem: "Report_Ewa_Nowicka.pdf", "ID_scan_Fatima_Zahra.jpg". The stem must
                # have another part, so "Victoria_Falls.jpg" stays readable.
                if (len(parts) > 3 and parts[idx + 1] == "_" and title_name(a) and title_name(b)
                        and self._first(a) and not self._ambiguous(a) and not self._ambiguous(b)
                        and not file_vocabulary(b)):
                    parts[idx] = self.person_token(f"{a} {b}")
                    parts[idx + 1] = parts[idx + 2] = ""
                    changed = True
                    idx += 4
                    continue
                idx += 2
            return "".join(parts) + m.group("ext") if changed else m.group(0)

        if "." in out:
            out = _FILE_STEM_RE.sub(file_stem, out)

        def path_person(m: re.Match[str]) -> str:
            words = m.group("name").split()
            if any(w.casefold() in reply_blocked or w.casefold() in LOWERCASE_COMMON_WORDS or w.casefold() in COMMON_TITLE_WORDS
                   or w.casefold() in _DOCUMENT_WORDS or w.casefold() in ORGANIZATIONS or w.casefold() in _PLACE_WORDS
                   or w.casefold() in _TEAM_WORDS for w in words):
                return m.group(0)
            if not ((self._first(words[0]) and not self._ambiguous(words[0])) or self._surname(words[-1])):
                return m.group(0)
            return self.person_token(m.group("name"))

        if "/" in out or "\\" in out:
            out = _PATH_PERSON_SEGMENT_RE.sub(path_person, out)

        def concat_handle(m: re.Match[str]) -> str:
            h = m.group("h")
            splits = [(h[:i], h[i:]) for i in range(3, len(h) - 2) if full_listed(h[:i], h[i:])]
            # One reading only: "@annalindqvist" splits one way; ambiguous run-togethers stay.
            if len(splits) != 1:
                return m.group(0)
            return "@" + self.person_token(" ".join(p.capitalize() for p in splits[0]))

        if "@" in out:
            out = _CONCAT_HANDLE_RE.sub(concat_handle, out)


        def code_host_owner(m: re.Match[str]) -> str:
            h = m.group("h")
            if "-" in h:
                bits = h.split("-")
                ok = len(bits) == 2 and full_listed(*bits)
                name = " ".join(b.capitalize() for b in bits) if ok else ""
            else:
                splits = [(h[:i], h[i:]) for i in range(3, len(h) - 2) if full_listed(h[:i], h[i:])]
                ok = len(splits) == 1
                name = " ".join(p.capitalize() for p in splits[0]) if ok else ""
            if not ok:
                return m.group(0)
            return m.group(0)[:m.start("h") - m.start()] + self.person_token(name)

        def social_author(m: re.Match[str]) -> str:
            words = m.group("name").split()
            if any(w.casefold() in reply_blocked or w.casefold() in LOWERCASE_COMMON_WORDS
                   or w.casefold() in _DOCUMENT_WORDS or w.casefold() in _ROLE_WORDS
                   or w.casefold() in _TEAM_WORDS or w.casefold() in ORGANIZATIONS for w in words):
                return m.group(0)
            if not ((self._first(words[0]) and not self._ambiguous(words[0])) or self._surname(words[-1])):
                return m.group(0)
            return self.person_token(m.group("name"))

        if ":" in out or "•" in out or "·" in out:
            out = _SOCIAL_AUTHOR_RE.sub(social_author, out)

        def case_caption(m: re.Match[str]) -> str:
            name = m.group("a") or m.group("b")
            words = name.split()
            head = ""
            # A file label before the claimant ("Mandat Quirin Habermehl ./. Müller",
            # "Akte Habermehl ./. Schneider") stays readable.
            while m.group("a") and len(words) > 1 and (
                    words[0].casefold() in reply_blocked or words[0].casefold() in _DOCUMENT_WORDS
                    or words[0].casefold() in _CASE_FILE_WORDS):
                head += words.pop(0) + " "
            name = " ".join(words)
            if any(w.casefold() in reply_blocked or w.casefold() in LOWERCASE_COMMON_WORDS
                   or w.casefold() in _DOCUMENT_WORDS or w.casefold() in ORGANIZATIONS or w.casefold() in _PLACE_WORDS
                   or w.casefold() in _CASE_PUBLIC_PARTIES or w.casefold() in _COMPANY_SUFFIXES for w in words):
                return m.group(0)
            if m.group("b") and re.match(r"\s+(?i:gmbh|ag|ab|kg|ohg|ug|se|e\.\s?v\.|inc|ltd)(?![\w])", out[m.end():]):
                return m.group(0)
            return head + self.person_token(name)

        if "./." in out:
            out = _CASE_CAPTION_RE.sub(case_caption, out)
        if "github" in out or "gitlab" in out or "bitbucket" in out:
            out = _CODE_HOST_OWNER_RE.sub(code_host_owner, out)
        profile = _PROFILE_TITLE_RE.match(out)
        # A platform's own account is not a person: "Bluesky Social (@bsky.app) — Bluesky".
        if profile and any(
                w.casefold() in _APP_SEGMENT_WORDS or w.casefold() in ORGANIZATIONS
                for w in (profile.group("name") or profile.group("name2") or profile.group("name3")).split()):
            profile = None
        # Brands and topics have Instagram and Pinterest accounts too: "National
        # Geographic (natgeo) • Instagram photos and videos" stays readable.
        if profile and profile.group("name3") and re.search(r"Instagram|Pinterest", profile.group("site3")) and any(
                w.casefold() in COMMON_TITLE_WORDS or w.casefold() in PLACE_ORG_NOUNS or w.casefold() in LOWERCASE_COMMON_WORDS
                or w.casefold() in _PLACE_WORDS or w.casefold() in _CITY_SURNAMES
                or (re.search(r"(?:ing|tion|ics|ogy|ism|ment|ness|ity|ies|al|ic)$", w.casefold())
                    and w.casefold() not in SURNAMES and not self._first(w))
                for w in profile.group("name3").split()):
            profile = None
        if profile:
            name = profile.group("name") or profile.group("name2") or profile.group("name3")
            handle = profile.group("handle") or profile.group("handle2") or profile.group("handle3")
            if profile.group("name3"):
                out = f"{self.person_token(name)} ({self.person_token(handle)}){profile.group('site3')}"
            elif profile.group("name"):
                out = f"{self.person_token(handle)} ({self.person_token(name)}){profile.group('site')}"
            else:
                out = f"{self.person_token(name)} (@{self.person_token(handle)}){profile.group('site2')}"
        app = _PEOPLE_APP_RE.search(out)
        if app:
            parts = _TITLE_SEGMENT_SPLIT_RE.split(out)
            # Team chat apps also put channels and teams in a segment ("Brand
            # Refresh | Microsoft Teams"), so there the segment needs a person
            # signal; one-to-one messengers name a person or a group chat.
            # Code hosts and publishing sites name repositories, organisations
            # and posts too, so a segment there also needs a person signal.
            messenger = not re.fullmatch(
                r"(?i)(?:microsoft\s+)?teams|slack|discord|webex|element|wire|google\s+chat|github|gitlab|x|"
                r"medium|substack|reddit|stack\s+overflow|workday|personio|bamboohr|hibob|greenhouse|lever|ashby|"
                r"teamtailor|recruitee|workable|successfactors|calendly|cal\.com|savvycal|tidycal|zcal|(?:google\s+)?contacts|kontakter|kontakte|(?:google\s+|apple\s+)?photos|hubspot|salesforce|pipedrive|zoho\s+crm|lime\s+crm|"
                r"upsales|freshsales|etsy|vinted|(?:ebay\s+)?kleinanzeigen|blocket|tradera|ebay|leboncoin|wallapop|subito|olx|finn(?:\.no)?|tori|dba|marktplaats|attio|close\s+crm|zendesk|freshdesk|help\s+scout|intercom|sales\s+navigator|researchgate|orcid|google\s+scholar|strava|garmin\s+connect|venmo|paypal|cash\s+app|revolut|splitwise|swish|vipps|mobilepay|zelle|spokeo|hitta(?:\.se)?|ratsit|merinfo|eniro|mrkoll|upplysning(?:\.se)?|(?:das\s+)?telefonbuch|das\s+örtliche|whitepages|truepeoplesearch|rocketreach|zoominfo|lusha|apollo|crunchbase",
                app.group(0))
            hr_app = bool(re.fullmatch(
                r"(?i)workday|personio|bamboohr|hibob|greenhouse|lever|ashby|teamtailor|recruitee|workable|smartrecruiters|jobvite|icims|successfactors|calendly|cal\.com|savvycal|tidycal|zcal|"
                r"(?:google\s+)?contacts|kontakter|kontakte|(?:google\s+|apple\s+)?photos|"
                r"sales\s+navigator|researchgate|orcid|google\s+scholar|strava|garmin\s+connect|xing|venmo|paypal|cash\s+app|revolut|splitwise|swish|vipps|mobilepay|zelle|spokeo|hitta(?:\.se)?|ratsit|merinfo|eniro|mrkoll|upplysning(?:\.se)?|(?:das\s+)?telefonbuch|das\s+örtliche|whitepages|truepeoplesearch|rocketreach|zoominfo|lusha|apollo|crunchbase",
                app.group(0)))
            directory_app = bool(re.fullmatch(
                r"(?i)spokeo|hitta(?:\.se)?|ratsit|merinfo|eniro|mrkoll|upplysning(?:\.se)?|(?:das\s+)?telefonbuch|"
                r"das\s+örtliche|whitepages|truepeoplesearch", app.group(0)))
            if len(parts) > 1:
                def bad_word(w: str) -> bool:
                    w = w.casefold()
                    return (w in reply_blocked or w in _APP_SEGMENT_WORDS or w in LOWERCASE_COMMON_WORDS
                            or w in _ROLE_WORDS or w in _PLACE_WORDS)

                for i in range(0, len(parts), 2):
                    # A group conversation lists its members: "Ylvi Brennecke,
                    # Quirin Habermehl - Acme - Slack".
                    if ", " in parts[i]:
                        members = [p.strip() for p in parts[i].split(",")]
                        found = [_PERSON_SEGMENT_RE.fullmatch(p) for p in members]
                        if len(members) >= 2 and all(
                                f and not f.group("lead") and len(re.split(r"[\s-]+", f.group("name"))) >= 2
                                and not any(bad_word(w) for w in re.split(r"[\s-]+", f.group("name")))
                                for f in found):
                            parts[i] = ", ".join(
                                self.person_token(f.group("name")) + (f.group("tail") or "") for f in found)
                            continue
                    seg_text = parts[i].strip()
                    # "Re: Ylvi Brennecke - WhatsApp": a reply prefix is not part of the name.
                    if i == 0:
                        seg_text = seg_text[_SUBJECT_PREFIX_RE.match(seg_text).end():]
                    # Directories add the town: "Quirin Habermehl, Berlin - Telefonbuch".
                    if directory_app:
                        seg_text = re.sub(r",\s+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+(?:[\s-][A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+)?$", "", seg_text)
                    # A one-to-one tag names a person even by a given name alone: "Ylvi (DM) - Acme - Slack".
                    single = _TAGGED_SINGLE_NAME_RE.fullmatch(seg_text)
                    if (single and not bad_word(single.group("name")) and single.group("name").casefold() not in _ROLE_WORDS
                            and not single.group("name").casefold().endswith("bot")
                            and single.group("name").casefold() not in _HANDLE_BOTS):
                        seg = parts[i]
                        start = seg.find(single.group("name"))
                        parts[i] = seg[:start] + self.person_token(single.group("name")) + seg[start + len(single.group("name")):]
                        continue
                    m = _PERSON_SEGMENT_RE.fullmatch(seg_text)
                    words = re.split(r"[\s-]+", m.group("name")) if m else []
                    if not m or any(w.casefold() in reply_blocked or w.casefold() in _APP_SEGMENT_WORDS
                                    or w.casefold() in LOWERCASE_COMMON_WORDS or w.casefold() in _ROLE_WORDS
                                    for w in words):
                        continue
                    after_chat = (i >= 2 and parts[i - 2].strip().casefold() in {"chat", "chatt", "chats", "dm"}) or (
                        i + 2 < len(parts) and parts[i + 2].strip().casefold() in {
                            "profile", "profil", "user profile", "contact", "kontakt", "kontaktperson", "lead",
                            "person", "candidate", "kandidat", "employee", "medarbetare", "mitarbeiter"})
                    # HR and recruiting systems title a record by the person: "Ylvi Brennecke - Greenhouse".
                    # Applicant tracking systems title a record by the candidate, so there an
                    # unlisted two-word name counts too: "Quirin Habermehl - Workable".
                    ats_app = bool(re.fullmatch(
                        r"(?i)greenhouse|lever|ashby|teamtailor|recruitee|workable|smartrecruiters|jobvite|icims|personio|"
                        r"sales\s+navigator|calendly|cal\.com|savvycal|tidycal|zcal|researchgate|orcid|google\s+scholar|strava|garmin\s+connect|xing|venmo|paypal|cash\s+app|revolut|splitwise|swish|vipps|mobilepay|zelle|spokeo|hitta(?:\.se)?|ratsit|merinfo|eniro|mrkoll|upplysning(?:\.se)?|(?:das\s+)?telefonbuch|das\s+örtliche|whitepages|truepeoplesearch|rocketreach|zoominfo|lusha|apollo|crunchbase", app.group(0)))
                    hr_person = hr_app and len(words) >= 2 and (
                        self._surname(words[-1])
                        or (ats_app and len(words) == 2
                            and not any(w.casefold() in COMMON_TITLE_WORDS or w.casefold() in PLACE_ORG_NOUNS
                                        or w.casefold() in ORGANIZATIONS
                                        # Research topics and activity names on profile sites:
                                        # "Quantum Computing | ResearchGate", "Zwift Racing | Strava".
                                        or w.casefold() in _CITY_SURNAMES
                                        or (re.search(r"(?:ing|tion|ics|ogy|ism|ment|ness|ity|ies)$", w.casefold())
                                            and w.casefold() not in SURNAMES and not self._first(w))
                                        for w in words))) and not any(
                        w.casefold() in _DOCUMENT_WORDS or w.casefold() in _PLACE_WORDS or w.casefold() in LOWERCASE_COMMON_WORDS
                        or w.casefold() in _APP_SEGMENT_WORDS or w.casefold() in _ROLE_WORDS
                        or w.casefold() in _HR_APP_NON_NAMES for w in words)
                    # A record type in brackets ("(Contact)", "(Customer)") marks a person only in a CRM or help desk.
                    tail_signal = bool(m.group("tail")) and (
                        not re.search(r"(?i)contact|kontakt|lead|customer|kund|requester|end\s+user", m.group("tail"))
                        or bool(re.fullmatch(
                            r"(?i)hubspot|salesforce|pipedrive|zoho\s+crm|lime\s+crm|upsales|freshsales|attio|close\s+crm|"
                            r"zendesk|freshdesk|help\s+scout|intercom", app.group(0))))
                    # A marketplace listing can start with a given name ("Felix Kinderbett"), so there
                    # the surname must be listed too.
                    marketplace = bool(re.fullmatch(
                        r"(?i)etsy|vinted|(?:ebay\s+)?kleinanzeigen|blocket|tradera|ebay|leboncoin|wallapop|subito|olx|"
                        r"finn(?:\.no)?|tori|dba|marktplaats", app.group(0)))
                    if not (messenger or tail_signal or after_chat or hr_person
                            or (self._first(words[0]) and not self._ambiguous(words[0])
                                and (not marketplace or self._surname(words[-1])))):
                        continue
                    seg = parts[i]
                    start = seg.find(m.group("name"))
                    parts[i] = seg[:start] + self.person_token(m.group("name")) + seg[start + len(m.group("name")):]
                out = "".join(parts)
        # A name segment followed by a job-title segment, as on profile, team and
        # speaker pages: "Quirin Habermehl - Senior Engineer - Acme",
        # "Ylvi Brennecke | Product Manager at Acme"; or a name with a degree
        # suffix: "Quirin Habermehl, PhD".
        if _NAME_THEN_ROLE_HINT_RE.search(out):
            parts = _TITLE_SEGMENT_SPLIT_RE.split(out)
            for i in range(0, len(parts) - 2, 2):
                role = _ROLE_SEGMENT_RE.match(parts[i + 2].strip())
                seg_text = parts[i].strip()
                if i == 0:  # "Re: Quirin Habermehl - Senior Engineer - Acme"
                    seg_text = seg_text[_SUBJECT_PREFIX_RE.match(seg_text).end():]
                m = _PERSON_SEGMENT_RE.fullmatch(seg_text)
                if not role or not m or m.group("lead"):
                    continue
                words = re.split(r"[\s-]+", m.group("name"))
                if any(w.casefold() in reply_blocked or w.casefold() in _APP_SEGMENT_WORDS or w.casefold() in _ROLE_WORDS
                       or w.casefold() in _PLACE_WORDS or w.casefold() in LOWERCASE_COMMON_WORDS for w in words):
                    continue
                seg = parts[i]
                start = seg.find(m.group("name"))
                parts[i] = seg[:start] + self.person_token(m.group("name")) + seg[start + len(m.group("name")):]
            out = "".join(parts)
        out = _DEGREE_SUFFIX_RE.sub(
            lambda m: m.group(0) if any(w.casefold() in reply_blocked or w.casefold() in _ROLE_WORDS
                                        for w in m.group("name").split())
            else self.person_token(m.group("name")) + m.group("deg"), out)
        out = _REPLY_AUTHOR_RE.sub(
            lambda m: m.group(0) if any(w.casefold() in reply_blocked for w in m.group("name").split())
            else self.person_token(m.group("name")) + m.group("tail"), out)
        # The header carries the sent time on the same line: "… kl. 10:00 skrev …".
        out = _REPLY_VERB_FIRST_RE.sub(
            lambda m: m.group(0) if any(w.casefold() in reply_blocked for w in m.group("name").split())
            or not re.search(r"\d{1,2}[:.]\d\d[^\n]{0,40}$", m.string[max(0, m.start() - 80):m.start()])
            else m.group("verb") + self.person_token(m.group("name")) + m.group("tail"), out)
        out = _OTHER_SCRIPT_AUTHOR_RE.sub(
            lambda m: m.group(0) if _GROUP_WORD_RE.search(m.group("name"))
            else self.person_token(m.group("name")) + m.group("verb"), out)
        def cjk_honorific(m: re.Match[str]) -> str:
            name = m.group("name") or m.group("kname")
            suffix = m.group("suffix") or m.group("ksuffix")
            title = re.search(r"(?:" + _KO_TITLES + r")$", name) if m.group("kname") else None
            if title and name[:title.start()] in _KO_SURNAMES:  # "김부장님": keep the title readable
                return self.person_token(name[:title.start()]) + title.group(0) + suffix
            if _cjk_role(name) or _GROUP_WORD_RE.search(name):
                return m.group(0)
            return self.person_token(name) + suffix
        out = _THAI_KHUN_RE.sub(
            lambda m: m.group(0) if m.group("name").startswith(_THAI_KHUN_NOUNS)
            else "คุณ" + self.person_token(m.group("name")), out)
        out = _HINDI_JI_RE.sub(
            lambda m: m.group(0) if m.group("name") in _HINDI_NOT_NAMES
            else self.person_token(m.group("name")) + m.group("ji"), out)
        if _CJK_CHAR_RE.search(out):
            out = _CJK_HONORIFIC_NAME_RE.sub(cjk_honorific, out)
            out = _CJK_SURNAME_TITLE_RE.sub(lambda m: self.person_token(m.group(0)), out)
            out = _JA_FULL_NAME_RE.sub(lambda m: self.person_token(m.group("name")), out)
        def particle_name(m: re.Match[str]) -> str:
            words = m.group(0).split()
            first, last = m.group("first"), words[-1]
            arabic = any(w in {"bin", "binti", "ben", "ibn", "abu", "Abu", "el", "al", "El", "Al"} for w in words[1:-1])
            given = self._first(first) or first.casefold() in MONTHS_DAYS  # "Jan van der Berg"
            # Two particles ("van der", "de la") after a clear given name are a
            # surname shape even when the surname itself is not listed.
            particles = sum(1 for w in words[1:-1] if w.casefold() in _NAME_PARTICLES)
            spelled = (particles >= 2 or (
                # One Germanic particle only: "de"/"da"/"di" also join place
                # names ("Rio de Janeiro", "Santiago de Chile").
                particles == 1 and self._first(first) and not self._ambiguous(first)
                and any(w.casefold() in _GERMANIC_PARTICLES for w in words[1:-1])
                and _base(last) not in ORGANIZATIONS and not self._ambiguous(last))) and (
                (self._first(first) and not self._ambiguous(first)) or first.casefold() in MONTHS_DAYS)
            if given and (self._surname(last) or (arabic and self._first(first)) or spelled):
                return self.person_token(m.group(0))
            # Right after a strong cue an unlisted given name takes a particle
            # surname too: "Meeting with Ylvi von Brennecke", "Chat with Quirin
            # van der Habermehl". A lone Romance "de"/"da" still joins places
            # ("Trip with Rio de Janeiro" stays readable).
            if ((particles >= 2 or any(w.casefold() in _GERMANIC_PARTICLES for w in words[1:-1]))
                    and not arabic and _STRONG_CUE_RE.search(m.string[max(0, m.start() - 256):m.start()])
                    and all(self._plain_name_word(w) and not self._ambiguous(w)
                            and _base(w) not in COMMON_TITLE_WORDS and _base(w) not in _PLACE_WORDS
                            and _base(w) not in PLACE_ORG_NOUNS and _fold(_base(w)) not in _CITY_SURNAMES
                            and _base(w) not in ORGANIZATIONS
                            for w in words if w.casefold() not in _NAME_PARTICLES)):
                return self.person_token(m.group(0))
            return m.group(0)

        out = _sub_rescanning(_PARTICLE_NAME_RE, particle_name, out, "first")
        if " Bey" in out or " Han" in out:
            out = _TURKISH_HONORIFIC_RE.sub(hr_name, out)
        if " ile " in out:
            out = _TURKISH_ILE_RE.sub(hr_name, out)
        if any(f" {noun}" in out for noun in ("family", "household", "kids", "children", "twins", "boys", "girls")):
            def family_name(m: re.Match[str]) -> str:
                name = m.group("name")
                key = _base(name)
                if (key in STOPWORDS or key in COMMON_TITLE_WORDS or key in LOWERCASE_COMMON_WORDS
                        or key in ORGANIZATIONS or key in _PLACE_WORDS or key in PLACE_ORG_NOUNS
                        or self._ambiguous(name)):
                    return m.group(0)
                if m.group("noun") not in ("family", "household"):
                    # Children need "the" and a listed surname: "the Okonkwo kids", but not
                    # "Okonkwo kids" alone, "the Lost boys" or "the Chosen children".
                    if m.group("the") and self._surname(name):
                        return m.group("the") + self.person_token(name)
                    return m.group(0)
                # Without "the", the family noun must close the phrase: "Miller family",
                # "Miller family - Rota"; "Smart household devices" describes a product.
                closes = re.match(r"\s+(?:family|household)(?:\s*$|\s*[-–—|:,;(]|\s+[A-Z0-9])", m.string[m.end():])
                if (self._surname(name) and (m.group("the") or closes)) or (m.group("the") and self._plain_name_word(name)):
                    return (m.group("the") or "") + self.person_token(name)
                return m.group(0)
            out = _FAMILY_SURNAME_RE.sub(family_name, out)
        def care_pro(m: re.Match[str]) -> str:
            # German capitalises every noun ("Therapeut Finden Berlin", "Zahnarzt Angst
            # Behandlung"), so the name needs a known given name or surname.
            words = m.group("name").replace("-", " ").split()
            if any(w.casefold() in reply_blocked or w.casefold() in LOWERCASE_COMMON_WORDS
                   or w.casefold() in COMMON_TITLE_WORDS or w.casefold() in _PLACE_WORDS
                   or w.casefold() in PLACE_ORG_NOUNS or w.casefold() in _DOCUMENT_WORDS for w in words):
                return m.group(0)
            if not ((self._first(words[0]) and not self._ambiguous(words[0]))
                    or (self._surname(words[-1]) and words[-1].casefold() not in _CITY_SURNAMES)):
                return m.group(0)
            return hr_name(m)
        out = _CARE_PRO_RE.sub(care_pro, out)
        def life_dates(m: re.Match[str]) -> str:
            words = m.group("name").replace("-", " ").split()
            if any(w.casefold() in reply_blocked or w.casefold() in LOWERCASE_COMMON_WORDS
                   or w.casefold() in COMMON_TITLE_WORDS or w.casefold() in _PLACE_WORDS
                   or w.casefold() in PLACE_ORG_NOUNS or w.casefold() in ORGANIZATIONS for w in words):
                return m.group(0)
            if m.group("born"):
                # A span of a person's life, not an era: "Weimar Republic (1918–1933)".
                span = int(m.group("died")) - int(m.group("born"))
                if not 0 <= span <= 115:
                    return m.group(0)
                if not ((self._first(words[0]) and not self._ambiguous(words[0]))
                        or (self._surname(words[-1]) and words[-1].casefold() not in _CITY_SURNAMES)
                        or re.search(r"(?i)obituary|nachruf|traueranzeige|todesanzeige|dödsannons|memoriam|gedenk|funeral|beerdigung|legacy\.com", out)):
                    return m.group(0)
            return self.person_token(m.group("name")) + m.group("dates")
        if "(1" in out or "(20" in out or "†" in out or "✝" in out:
            out = _LIFE_DATES_RE.sub(life_dates, out)
        out = _SLAVIC_CUE_NAME_RE.sub(
            lambda m: m.group(0) if m.group("name").casefold().startswith(_SLAVIC_GROUP_STEMS)
            else m.group("cue") + self.person_token(m.group("name")), out)

        # "Anna x Lars sync", "Anna <> Lars": two clear given names joined by a
        # pairing mark name two people.
        def paired(m: re.Match[str]) -> str:
            a, b = m.group("a"), m.group("b")
            if all(self._first(w) and not self._ambiguous(w) for w in (a, b)):
                return self.person_token(a) + m.group("mark") + self.person_token(b)
            return m.group(0)

        out = _PAIRED_NAMES_RE.sub(paired, out)
        pair_blocked = self._pair_blocked

        def pair_ok(name: str) -> bool:
            return not any(w.casefold() in pair_blocked for w in name.split())

        def pair_meeting(m: re.Match[str]) -> str:
            k = "" if m.group("a") else "2" if m.group("a2") else "3" if m.group("a3") else "4" if m.group("a4") else "5"
            a, b = m.group("a" + k), m.group("b" + k)
            # "Quirin Habermehl <> Anna": exactly one side a full name, the other a clear given name.
            if k == "5" and not any(len(x.split()) == 2 and len(y.split()) == 1 and self._first(y) and not self._ambiguous(y)
                                    for x, y in ((a, b), (b, a))):
                return m.group(0)
            # "Einladung: Quirin Habermehl / Ylvi Brennecke" without a time: full or clear given
            # names only, never places or vocabulary ("Invitation: Berlin / Stockholm Offsite").
            if k == "4" and not out[m.end():].lstrip().startswith("@") and not all(
                    (len(n.split()) >= 2 or (self._first(n) and not self._ambiguous(n)))
                    and not any(self._stop(w) or w.casefold() in _CITY_SURNAMES or w in ORGANIZATIONS for w in n.split())
                    for n in (a, b)):
                return m.group(0)
            # "Black and White Photography Meeting": a word joiner needs full or listed given names.
            if m.group("mark" + k).strip() in ("and", "och", "und") and not all(
                    len(n.split()) >= 2 or self._first(n) for n in (a, b)):
                return m.group(0)
            if pair_ok(a) and pair_ok(b):
                lead = m.group(0)[:m.start("a" + k) - m.start()]
                return lead + self.person_token(a) + m.group("mark" + k) + self.person_token(b)
            return m.group(0)

        out = _PAIR_MEETING_RE.sub(pair_meeting, out)

        # "[10:42] <erik> deploy done", "<anna.berg> ok": a chat log speaker
        # whose nickname carries a clear given name or a listed surname.
        def chat_nick(m: re.Match[str]) -> str:
            nick = m.group("nick")
            if nick.casefold() in _HTML_TAGS:
                return m.group(0)
            parts = [p.capitalize() for p in re.split(r"[._\d-]+", nick) if len(p) > 1]
            timed = bool(m.group("lead").strip())
            if any((self._first(p) and not self._ambiguous(p)) or (timed and self._surname(p)) for p in parts):
                return m.group("lead") + "<" + self.person_token(m.group("nick")) + ">"
            return m.group(0)

        out = _CHAT_NICK_RE.sub(chat_nick, out)

        # "Anna (OOO)", "Lars Holm (PTO)": a clear given name with an absence note.
        def absent(m: re.Match[str]) -> str:
            words = m.group("name").split()
            if self._first(words[0]) and not self._ambiguous(words[0]) and (
                    len(words) == 1 or self._surname(words[1]) or self._plain_name_word(words[1])):
                return self.person_token(m.group("name")) + m.group("note")
            return m.group(0)

        out = _ABSENCE_NOTE_RE.sub(absent, out)

        # "Annas födelsedag", "Eriks bil", "Saras Geburtstag": a genitive -s on a
        # clear given name. Names that end in s themselves ("Lars", "Jonas") are
        # their own entries and stay with the normal rules.
        def genitive(m: re.Match[str]) -> str:
            word = m.group("word")
            stem = word[:-1]
            if (self._first(stem) and not self._ambiguous(stem) and not self._first(word)
                    and not self._surname(word) and not self._ambiguous(word) and not self._stop(word.casefold())):
                return self.person_token(stem)  # one token per person; the -s would merge into it
            return m.group(0)

        out = _GENITIVE_S_RE.sub(genitive, out)
        def vi_name(m: re.Match[str]) -> str:
            parts = m.group(0).split()
            following = re.match(r"\s+([^\W\d_]+)", m.string[m.end():])
            nouns = [_base(x) for x in parts[2:]] + ([_base(following.group(1))] if following else [])
            if _base(parts[1]) not in ("văn", "van", "thị", "thi") and any(
                    x in _VI_PLACE_NOUNS or x in PLACE_ORG_NOUNS or x in _PLACE_WORDS for x in nouns):
                return m.group(0)
            return self.person_token(m.group(0))
        out = _VI_NAME_RE.sub(vi_name, out)
        def mention(m: re.Match[str]) -> str:
            if _TOKEN_RE.fullmatch(m.group("handle")):
                return m.group(0)  # "@PERSON_1FD818" was already masked
            parts = [p for p in re.split(r"[._-]+", m.group("handle")) if len(p) > 1]
            in_person_place = bool(
                _HANDLE_CUE_BEFORE_RE.search(m.string[max(0, m.start() - 80):m.start()])
                or _HANDLE_CUE_AFTER_RE.match(m.string, m.end()))
            handle = m.group("handle").casefold()
            is_bot = (handle.endswith(("bot", "[bot]", "-actions")) or handle in _HANDLE_BOTS
                      or handle in _DECORATORS or handle in _GROUP_HANDLES)
            if (in_person_place and handle not in STOPWORDS and not is_bot) or (
                    any(_fold(p.casefold()) in FIRST_NAMES or _fold(p.casefold()) in SURNAMES for p in parts)
                    and not any(p.casefold() in STOPWORDS for p in parts[:1])):
                from shared.core.sensitive_identifiers import stable_token
                return "@" + stable_token("PERSON", m.group("handle").casefold())  # same token as chat titles
            return m.group(0)

        # "@Priya Shah can you check": chat apps write the display name after @.
        def full_mention(m: re.Match[str]) -> str:
            first, last = m.group("first"), m.group("last")
            mention_blocked = self._pair_blocked
            listed = (self._first(first) and not self._ambiguous(first) and self._surname(last)
                      and not self._ambiguous(last))
            # An unlisted "@Display Name" is a person unless either word is
            # ordinary vocabulary ("@Sales Team", "@Microsoft Teams") or it is
            # code: a decorator ("@Override Foo.java") or a file or call after it.
            code = first.casefold() in _DECORATORS or re.match(r"\.\w|\(", m.string[m.end():m.end() + 2])
            if listed or not (code or any(w.casefold() in mention_blocked for w in (first, last))):
                from shared.core.sensitive_identifiers import stable_token
                return "@" + stable_token("PERSON", f"{first} {last}".casefold())
            return m.group(0)

        out = _FULL_MENTION_RE.sub(full_mention, out)
        out = _MENTION_RE.sub(mention, out)
        out = _DASH_SIGNATURE_RE.sub(
            lambda m: m.group("lead") + self.person_token(m.group("name"))
            if self._first(m.group("name")) else m.group(0), out)
        out = _HANDLE_AFTER_CUE_RE.sub(
            lambda m: m.group("cue") + self.person_token(f"{m.group('first').capitalize()} {m.group('second').capitalize()}")
            if self._first(m.group("first").capitalize())
            and (len(m.group("second")) <= 2 or self._surname(m.group("second").capitalize()))
            else m.group(0), out)
        def initial_surname(m: re.Match[str]) -> str:
            surname = m.group("surname")
            if (self._surname(surname.capitalize()) and not self._stop(surname) and not self._stop(m.group("handle"))
                    and not re.search(r"(?:ing|ers|tion|sion|ness|ment|able|ible|ous|ive|ful|less|ly)$", m.group("handle"))):
                return m.group("cue") + self.person_token(m.group("handle"))
            return m.group(0)

        out = _INITIAL_SURNAME_HANDLE_RE.sub(initial_surname, out)
        # Swedish/Nordic mail sign-off "/Anders" at the end of a line.
        out = _SLASH_SIGNOFF_RE.sub(
            lambda m: m.group("lead") + "/" + self.person_token(m.group("name"))
            if self._first(m.group("name")) else m.group(0), out)
        def presence(m: re.Match[str]) -> str:
            words = m.group("name").split()
            while words and (self._stop(_possessive_base(words[0])) or _possessive_base(words[0]) in ORGANIZATIONS
                             or _base(words[0]) in MONTHS_DAYS or _base(words[0]) in _PRESENCE_LEAD_WORDS):
                words = words[1:]  # "Today Anna Berg joined" -> "Anna Berg"
            if not words or not all(self._plain_name_word(w) and _possessive_base(w) not in ORGANIZATIONS for w in words):
                return m.group(0)
            if len(words) == 1:
                # One word must be an unambiguous given name ("Ngozi left", not "Dependabot commented").
                if not (self._first(words[0]) and not self._ambiguous(words[0])):
                    return m.group(0)
            elif not (self._first(words[0]) or any(self._surname(w) for w in words[1:])):
                return m.group(0)
            name = " ".join(words)
            return m.group(0)[: len(m.group(0)) - len(name)] + self.person_token(name)

        out = _PRESENCE_RE.sub(presence, out)

        def name_field(m: re.Match[str]) -> str:
            first, last = m.group("first"), m.group("last")
            if not self._first(first) or self._ambiguous(first) or _possessive_base(first) in ORGANIZATIONS:
                return m.group(0)
            if last and _base(last) in PLACE_ORG_NOUNS:
                return m.group(0)  # "Name: Carter Lake"
            if last and (self._surname(last) or (self._plain_name_word(last) and _possessive_base(last) not in ORGANIZATIONS)):
                return m.group("label") + self.person_token(f"{first} {last}")
            return m.group("label") + self.person_token(first) + (m.group(0)[m.end("first") - m.start():])

        out = _NAME_FIELD_RE.sub(name_field, out)
        if "/" in out:
            def people_page(m: re.Match[str]) -> str:
                parts = [w.capitalize() for w in m.group("slug").split("-")]
                if (self._first(parts[0]) and not self._ambiguous(parts[0]) and self._surname(parts[-1])
                        and not any(w.casefold() in STOPWORDS for w in parts)):
                    return m.group(0)[: m.start("slug") - m.start()] + self.person_token(" ".join(parts))
                return m.group(0)

            out = _PEOPLE_PAGE_SLUG_RE.sub(people_page, out)
        out = _DOTTED_NAME_RE.sub(
            lambda m: self.person_token(f"{m.group(1).capitalize()} {m.group(2).capitalize()}")
            if self._first(m.group(1).capitalize()) and self._surname(m.group(2).capitalize()) else m.group(0), out)
        if _PARTICLE_HINT_RE.search(out):
            def honorific_particle(m: re.Match[str]) -> str:
                before = m.string[max(0, m.start() - 40):m.start()]
                # A capitalised word before usually makes a product name, but a
                # greeting or a person cue does not: "Hallo Frau von Brennecke",
                # "Termin Herr van Habermehl".
                if _CAPITALISED_BEFORE_RE.search(before) and not (
                        _GREETING_BEFORE_HONORIFIC_RE.search(before) or _STRONG_CUE_RE.search(before)):
                    return m.group(0)
                return m.group("honorific") + self.person_token(m.group("name"))

            out = _HONORIFIC_PARTICLE_RE.sub(honorific_particle, out)
        def initial_and_surname(m: re.Match[str]) -> str:
            before = m.string[max(0, m.start() - 60):m.start()]
            surname = m.group("surname")
            # After a strong person cue ("Dear A. Lindqvist", "Möte med Q. Habermehl")
            # the initial marks a person even when the surname is not listed.
            # "M." is the French "Monsieur": the honorific path keeps it readable.
            if not m.group(0).startswith("M.") and _STRONG_CUE_RE.search(before):
                folded = surname.casefold()
                if (len(surname) >= 3 and folded not in STOPWORDS and folded not in COMMON_TITLE_WORDS
                        and folded not in PLACE_ORG_NOUNS
                        and not (folded in _WORD_SURNAMES and _LOWER_NEXT_RE.match(m.string, m.end()))):
                    return self.person_token(m.group(0))
                return m.group(0)
            if (self._surname(surname) and not self._ambiguous(surname)
                    and not _CAPITALISED_BEFORE_RE.search(before)
                    and not (surname.casefold() in _WORD_SURNAMES and _LOWER_NEXT_RE.match(m.string, m.end()))):
                return self.person_token(m.group(0))
            return m.group(0)

        out = _INITIAL_SURNAME_RE.sub(initial_and_surname, out)
        spans = self.spans(out)
        # Build once rather than repeatedly copying the remaining full string.
        # Existing token, punctuation and possessive semantics are unchanged.
        fragments: list[str] = []
        previous = 0
        for start, end in spans:
            fragments.append(out[previous:start])
            name = out[start:end]
            suffix = ""
            for poss in ("'s", "’s"):
                if name.endswith(poss):
                    name, suffix = name[: -len(poss)], poss
            fragments.append(self.person_token(name) + suffix)
            previous = end
        if spans:
            fragments.append(out[previous:])
            out = "".join(fragments)
        # The other half of a pair whose first half is now a person token.
        pair_blocked = self._pair_blocked

        def pair_ok(name: str, mark: str = "&", m: re.Match[str] | None = None) -> bool:
            words = name.split()
            # A folder beside a person's folder ("/Music/Anna Berg/") is a path, not a pair:
            # a single everyday word there stays readable.
            if (m is not None and mark == "/" and len(words) == 1
                    and (m.string[m.start() - 1:m.start()] in ("/", "\\") or m.string[m.end():m.end() + 1] in ("/", "\\"))
                    and words[0].casefold() in COMMON_TITLE_WORDS):
                return False
            # One unlisted word after a slash may be a place ("Anna Berg / Stockholm");
            # "&", "+", "<>" and "x" join people.
            return not any(w.casefold() in pair_blocked for w in words) and (
                len(words) > 1 or mark.strip() != "/" or self._first(words[0]) or self._surname(words[0]))

        prev_pair = None
        while prev_pair != out:  # "A / B / PERSON_…": walk the chain
            prev_pair = out
            out = _PAIR_BEFORE_TOKEN_RE.sub(
                lambda m: self.person_token(m.group("name")) + m.group("mark")
                if pair_ok(m.group("name"), m.group("mark"), m) else m.group(0),
                out)
            out = _PAIR_AFTER_TOKEN_RE.sub(
                lambda m: m.group("tok") + m.group("mark") + self.person_token(m.group("name"))
                if pair_ok(m.group("name"), m.group("mark"), m) else m.group(0),
                out)
            out = _AND_AFTER_TOKEN_RE.sub(
                lambda m: m.group("tok") + m.group("mark") + self.person_token(m.group("name"))
                if pair_ok(m.group("name"), "/") and not any(
                    w.casefold() in _PLACE_WORDS or w.casefold() in _ROLE_WORDS for w in m.group("name").split())
                # A lone city after a comma is where the person lives: "PERSON_…, Berlin - Telefonbuch".
                and not (m.group("mark").startswith(",") and " " not in m.group("name")
                         and m.group("name").casefold() in _CITY_SURNAMES)
                else m.group(0),
                out)
        # Use the same high-precision explicit Swedish/English personal-name
        # cues as the hosted projection, retaining local token identity.
        return redact_explicit_person_cues(
            out, person_token=self.person_token,
            blocked_names=self._name_blocked,
        )


class CachedRedactor:
    """Per-string memoization keyed by the inputs that change the answer."""

    def __init__(self, maxsize: int = 50_000) -> None:
        self._lock = threading.Lock()
        self._maxsize = maxsize
        self._state: tuple[Any, ...] | None = None
        self._detector: Detector | None = None
        self._cache: dict[str, str] = {}

    def get(self, state: tuple[Any, ...], factory: Callable[[], Detector]) -> Callable[[str], str]:
        with self._lock:
            if state != self._state or self._detector is None:
                self._state = state
                self._detector = factory()
                self._cache = {}
            detector, cache = self._detector, self._cache

        def redact(text: str) -> str:
            hit = cache.get(text)
            if hit is not None:
                return hit
            value = detector.redact(text)
            if len(cache) < self._maxsize:
                cache[text] = value
            return value

        return redact


@functools.lru_cache(maxsize=1)
def lexicon_stats() -> dict[str, int]:
    return {"first_names": len(FIRST_NAMES), "surnames": len(SURNAMES), "ambiguous": len(AMBIGUOUS_NAMES)}
