"""Generate extra scene boards for 2000 Core words that still have no picture.

Existing scenes/bookN/*.jpg and the original catalog entries are left unchanged.
New panels and boards go under scenes/bookN/more/.

Usage:
  H:\\Frank\\venvs\\eew4000-scenes\\Scripts\\python.exe scripts/build_2000_missing_scenes.py --all
  H:\\Frank\\venvs\\eew4000-scenes\\Scripts\\python.exe scripts/build_2000_missing_scenes.py --book 1 --limit 4
  python scripts/build_2000_missing_scenes.py --catalog-only --all
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENES = ROOT / "scenes"
WIDTH = 1280
HEIGHT = 720
PANEL_W = 640
PANEL_H = 360
GUTTER = 8
WORDS_PER_SCENE = 4
MODEL_ID = os.environ.get("CORE2000_SCENE_MODEL", "stabilityai/sdxl-turbo")

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", str(Path(r"H:\Frank\hf-cache")))
os.environ.setdefault("HUGGINGFACE_HUB_CACHE", str(Path(r"H:\Frank\hf-cache") / "hub"))

# Visual scenes for words whose textbook gloss is too abstract for a default prompt.
SCENE_HINTS = {
    "among": "A girl in a red coat standing among many other children in winter coats.",
    "both": "Two children, a brother and a sister, both holding ice cream cones.",
    "else": "A child at a shop counter pointing past one toy toward another toy, choosing something else.",
    "have": "A family having pizza together at the dinner table, eating and sharing slices.",
    "instead": "A boy putting back a red hat and taking a blue hat instead.",
    "get": "A parent getting a bag of groceries at a supermarket checkout.",
    "take": "A girl taking her own cloth shopping bag as she leaves home.",
    "around": "A family walking around a bright shopping mall, looking at different stores.",
    "below": "A plant with leaves above the soil and roots clearly below the ground, cutaway view.",
    "place": "A traveler looking at a village, a lake, and a mountain, choosing a place to visit.",
    "center": "A city map laid on a table with a finger pointing at the exact center of the city.",
    "outside": "Children studying with books on a picnic blanket outside a school, sunny weather.",
    "full": "A woman leaning back from an empty plate, smiling and holding her stomach, already full.",
    "live": "A family carrying boxes into a new apartment, now living there.",
    "final": "A soccer scoreboard showing the match is over, players shaking hands after the final whistle.",
    "meter": "A very tall man standing beside a measuring stick that reaches about two meters.",
    "move": "A child stretching and moving arms and legs during exercise in a sunny park.",
    "touch": "A child's hand reaching toward a glass window, another child gently stopping the touch.",
    "win": "A girl crossing a finish line first, about to win the race.",
    "hit": "A baseball player swinging a bat and hitting a ball hard.",
    "play": "Children playing a board game together on a living-room floor.",
    "goal": "A soccer ball flying into the net as a player scores a goal.",
    "look": "Children looking closely at toys on a shop shelf.",
    "find": "A girl in a clothing store finding a new jacket she likes.",
    "pick": "A boy picking a gray t-shirt from a clothing rack.",
    "try": "A girl trying on a pair of shoes in a shop, deciding what to buy.",
    "sell": "A shopkeeper selling makeup to a customer at a cosmetics counter.",
    "price": "A woman checking a small blank price tag on a dress in a boutique.",
    "expensive": "A woman looking shocked at a luxury handbag in a shop window, too expensive.",
    "wonderful": "A man smiling widely inside a bright toy store, delighted by the wonderful shop.",
    "afford": "A woman putting a coat back on the rack, counting coins, unable to afford it.",
    "choose": "A boy choosing one shirt from several shirts on hangers.",
    "closed": "A cafe with chairs stacked and the door shut, clearly closed for the day.",
    "label": "A parent reading a blank food jar label in a kitchen, no writing visible.",
    "piece": "A child taking one piece of candy from a bowl.",
    "receipt": "A cashier handing a blank paper receipt to a customer, no readable text.",
    "return": "A woman returning a blouse at a clothing store counter because it does not fit.",
    "style": "Two sisters wearing the same style of clothes, matching jackets and skirts.",
    "wear": "A girl happily wearing a bright t-shirt and smiling in a mirror.",
    "present": "Students presenting a school play on a small classroom stage.",
    "soul": "A singer performing soul music on a warm club stage with a microphone.",
    "gas": "Pale steam-like gas rising from a crack in rocky ground.",
    "lost": "A traveler with a suitcase looking lost on a city street, searching for a hotel.",
    "tour": "Students on a guided city tour looking at old buildings.",
    "arrive": "A family arriving home with suitcases, smiling at the front door.",
    "away": "A family leaving home with luggage, going away for the weekend.",
    "north": "A hiker facing the rising sun, pointing left toward the north.",
    "south": "Wind blowing from the south across a grassy hill, a weather vane turning.",
    "toward": "A bus traveling toward a tall clock tower down the road.",
    "stay": "A businessman staying at a hotel, unpacking a suitcase in the room.",
    "traffic": "A busy city road packed with cars, heavy traffic.",
    "make": "A grandmother and granddaughter making cookies together in a kitchen.",
    "smell": "A girl smelling a warm dessert, eyes closed, enjoying the scent.",
    "taste": "A child tasting honey from a spoon and smiling.",
    "drink": "A person drinking hot chocolate from a mug on a winter day.",
    "breath": "A runner breathing hard after a race, visible breath in cold air.",
    "condition": "A tired patient resting, a doctor checking the person's health condition.",
    "habit": "A teenager biting fingernails, showing a nervous habit.",
    "harm": "A no-smoking scene: a person turning away from a cigarette pack, protecting lungs.",
    "often": "A runner exercising in the park on many different days, shown as a repeating routine.",
    "result": "A doctor showing a patient a clipboard of good test results, no readable text.",
    "normal": "A person resting on a bench after exercise, calmly accepting normal tiredness.",
    "career": "A school counselor talking kindly with a student in an office.",
    "opportunity": "A graduate standing before several open doors, excited about new job opportunities.",
    "benefit": "A university student walking across campus with books, gaining the benefit of study.",
    "deal": "Two business people shaking hands after making a deal.",
    "duty": "A police officer helping an elderly person cross the street as a duty.",
    "clearly": "A news reporter speaking clearly into a microphone to an audience.",
    "comment": "A reader looking at comment bubbles on a tablet, no readable letters.",
    "detail": "Students pointing at small details on a group-project poster with pictures only.",
    "meaning": "A teacher explaining a picture story to students, showing the meaning.",
    "news": "A family smiling as they receive good news on a phone call.",
    "problem": "An office worker looking worried at a jammed printer, dealing with a problem.",
    "repeat": "A girl repeating after her teacher in a classroom.",
    "show": "A man showing his smartphone screen to a shop salesman.",
    "speak": "A man speaking to a small group about his work.",
    "forget": "A boy scratching his head, unable to remember a greeting, looking puzzled.",
    "maybe": "A large conference hall that might hold about a hundred people, some seats empty.",
    "sorry": "A waitress looking sorry after spilling coffee near a customer.",
    "sure": "A student carefully putting a period at the end of a sentence, making sure.",
    "talk": "A teacher talking kindly to a little boy.",
    "tell": "A mother telling a secret to her daughter, whispering.",
    "purpose": "A student studying with a clear purpose, books and a lamp, focused.",
    "rank": "An athlete standing on the first-place podium, ranked first.",
    "understand": "A student frowning at homework, not understanding the math problem.",
    "check": "A teacher checking a student's notebook.",
    "mistake": "A teacher gently fixing a student's mistake on a worksheet with pictures, no letters.",
    "remember": "A girl thinking hard, trying to remember what she studied today.",
    "congratulations": "Friends hugging and congratulating each other after a success.",
    "emotional": "Friends crying together while watching a sad movie.",
    "fool": "A man sitting on the floor after slipping, feeling like a fool.",
    "happiness": "A couple smiling together on a park bench, finding happiness.",
    "helpful": "A helpful clerk at a tourist office giving a visitor a map with pictures only.",
    "lazy": "A man lounging on a sofa all weekend, doing nothing.",
    "lovely": "Children having a lovely picnic with their grandmother.",
    "pleased": "A student smiling proudly at a good report card with no readable text.",
    "powerful": "A mayor speaking from a podium to a crowd.",
    "scary": "Children reading scary stories by flashlight in a dark room.",
    "serious": "Parents having a serious conversation at the kitchen table.",
    "silly": "A brother realizing he left his keys in the locked car, a silly mistake.",
    "stupid": "A boy looking embarrassed after a clumsy mistake.",
    "surprised": "Workers surprised by good news from their boss.",
    "attitude": "A teacher looking unhappy at a student with a sulky, bad attitude.",
    "background": "Students from different cultural backgrounds sharing lunch together.",
    "boring": "A person yawning on a sofa during a dull movie.",
    "calm": "A woman sitting calmly on a mountain top, peaceful and quiet.",
    "careful": "A driver holding the wheel carefully, watching the road.",
    "feeling": "A boy sitting alone, overwhelmed by a feeling of sadness.",
    "happily": "A woman happily baking bread in a sunny kitchen.",
    "interested": "Two friends watching a yoga class with keen interest.",
    "lucky": "A surprised winner receiving a prize envelope.",
    "noisy": "People covering their ears in a noisy street market.",
    "realize": "A girl suddenly realizing her mistake the next morning.",
    "scared": "A child scared of the dark, hugging a teddy bear.",
    "wish": "A child looking at a travel poster and wishing to go on a trip.",
    "beautiful": "A woman trying on a beautiful red dress in a shop.",
    "forever": "An old couple holding hands under a tree, hoping their love lasts forever.",
    "pure": "A close-up of a pure gold ring in a jewelry box.",
    "seek": "A man seeking a new job, looking through picture job ads with no readable text.",
    "current": "A person looking at a sunrise clock on a bedside table, the current morning time.",
    "development": "Engineers watching a product prototype slowly becoming more complete.",
    "improve": "A student drawing, then proudly showing a better improved drawing.",
    "online": "A person paying bills online on a laptop at home.",
    "technique": "A painter teaching a student a new painting technique.",
    "update": "A person updating a website on a laptop, adding new event photos, no readable text.",
    "access": "Students using computers in a school library with internet access.",
    "display": "New laptops displayed on a shop table for customers to see.",
    "electric": "A musician playing an electric guitar on a small stage.",
    "electricity": "A dark room lighting up as someone switches on electric lamps.",
    "energy": "A child turning off lights when leaving a room to save energy.",
    "information": "A person looking up information on a company website, pictures only.",
    "link": "Office workers connected by glowing lines of email between computers.",
    "load": "A person waiting while a computer program loads, a progress bar with no text.",
    "memory": "A person plugging an extra memory stick into a computer.",
    "off": "A hand turning a television off.",
    "search": "A person searching a website on a laptop, looking carefully.",
    "user": "Several students using classroom computers.",
    "code": "Programmers working together on a new software program at computers, screens showing colored blocks not letters.",
    "connection": "A girl outside losing her phone internet connection, looking at a blank signal icon with no text.",
    "data": "Scientists collecting research data on clipboards with charts and pictures, no words.",
    "error": "A person frowning at a computer showing a broken webpage with no readable text.",
    "function": "A smartwatch showing picture icons for calls and messages, no letters.",
    "generate": "A wind turbine and solar panels generating electricity.",
    "network": "Office computers connected by cables, sharing files.",
    "nuclear": "A distant nuclear power station with cooling towers across a river, peaceful countryside.",
    "storage": "An external hard drive plugged into a computer for more storage.",
    "technical": "A help-desk worker giving technical support over a headset.",
    "unit": "Air conditioning units mounted on the outside wall of a building.",
    "volume": "A child turning down a speaker volume knob, covering ears.",
    "download": "A person downloading software onto a smartphone.",
    "item": "A museum visitor looking at many historical items in glass cases.",
    "publish": "Newspapers coming off a printing press, ready to be published.",
    "release": "A singer announcing a new song with a microphone, album art with no text.",
    "series": "A stack of matching fantasy adventure books, a popular book series, covers with pictures only.",
    "shot": "A film camera capturing a wide opening shot of a city skyline.",
    "dramatic": "A reader unable to stop reading an exciting dramatic story.",
    "edition": "Very old antique books, early editions, on a library table.",
    "expression": "A dancer performing, using dance as creative expression.",
    "humor": "Friends laughing at a funny storybook.",
    "media": "People getting news and entertainment from phones, TV, and tablets.",
    "buy": "A couple buying a new house, receiving keys from an agent.",
    "cent": "A close-up of coins, a dime among other coins, no numbers readable.",
    "currency": "Coins and banknotes from different countries spread on a table, designs without readable text.",
    "debt": "A worried person looking at a pile of unpaid bills with no readable text.",
    "dollar": "A green banknote and coins on a table, no readable numbers or letters.",
    "earn": "A shop worker earning money, putting wages into an envelope.",
    "economic": "A simple picture chart showing a country's growth, bars only, no labels.",
    "exchange": "A traveler exchanging money at a currency counter.",
    "income": "A farmer selling vegetables, farming as the family's income.",
    "pay": "A customer paying with a card at a shop.",
    "save": "A girl putting coins into a piggy bank, saving for a car.",
    "spend": "A woman spending money on clothes in a shop.",
    "account": "A man checking his bank account on a laptop, numbers blurred.",
    "award": "A college awarding certificates to students, certificates with seals but no readable words.",
    "balance": "A woman surprised that her bank balance on a phone looks low, numbers blurred.",
    "charge": "A cafe charging a customer for a coffee at the counter.",
    "cost": "A passenger asking a taxi driver about the cost of a ride.",
    "economy": "A busy tourist town market, visitors helping the local economy.",
    "financial": "A couple looking worried over household bills, financial problems, no readable text.",
    "loan": "A banker handing car keys after approving a loan.",
    "rate": "A hotel receptionist showing room rates with a picture menu, no readable numbers.",
    "tax": "A worker handing a tax form envelope to a government clerk, no readable text.",
    "value": "A woman wondering about the value of an old painting in a gallery.",
    "wealth": "A person in a luxury shop looking at expensive things.",
    "worth": "A man admiring a shiny new car that is worth a lot.",
    "ruin": "A house ruined after a fire, blackened walls, no people hurt.",
    "feature": "A city famous for colorful buildings, an interesting feature.",
    "locate": "A restaurant located in the central square of a city.",
    "cancer": "A hopeful patient sitting with a doctor in a bright hospital room, receiving care.",
    "cell": "A friendly science illustration of red and white blood cells, no labels.",
    "badly": "A girl sitting on a soccer field holding her ankle, hurt badly, a friend helping.",
    "entire": "A swimmer whose entire body is underwater in a clear pool.",
    "growth": "A girl measuring her friend's height against a wall with a picture ruler, no numbers.",
    "survive": "A woman standing safely beside a dented car after an accident, having survived.",
    "imagination": "A boy imagining he can fly to the moon, a dreamy night sky above his bedroom.",
    "patient": "A teacher waiting patiently while a student slowly finishes work.",
    "pleasure": "A woman painting at an easel, clearly enjoying the pleasure of painting.",
    "proud": "A graduate in a cap and gown, proud after finishing university.",
    "regret": "An older person looking at unused travel tickets, feeling regret.",
    "selfish": "A girl refusing to share toys, other children upset by the selfish behavior.",
    "suffer": "Tired athletes sitting on a track after a long hard practice, suffering from fatigue.",
    "violent": "Parents arguing intensely in a living room, a child looking sad, no hitting.",
    "courage": "A girl showing courage while recovering in a hospital, smiling bravely.",
    "doubt": "A person shaking their head at a cigarette, no doubt that smoking is harmful.",
    "emotion": "Parents feeling many emotions as they hold a newborn baby.",
    "faith": "A teacher smiling with faith that her students will pass their exams.",
    "force": "A person forcing themselves to exercise on a treadmill, reluctant but trying.",
    "freedom": "People voting at a polling station, freedom to vote.",
    "honor": "A guest arriving at a formal ceremony, honored to be invited.",
    "truly": "A painter showing a truly original painting in a studio.",
    "dead": "A quiet memorial table with flowers and a framed photo, respectful and gentle.",
    "pray": "People praying together for peace in a quiet chapel.",
    "religion": "A woman studying a religious book in a peaceful room.",
    "unlucky": "A person stepping under a ladder and spilling tea, an unlucky moment.",
    "evil": "A spooky haunted house at night, mist and shadows, no gore.",
    "false": "A child looking at a globe and an old flat-earth drawing, the flat idea shown as false.",
    "hunt": "A person waking from a dream of being chased by a cartoon ghost.",
    "image": "A girl imagining a picture in her mind of traveling in space.",
    "invisible": "A boy fading until only footprints remain, becoming invisible, playful.",
    "luck": "A girl stepping on chewing gum, having some bad luck.",
    "mysterious": "Explorers discovering a mysterious stone tomb.",
    "climate": "A traveler shivering in a snowy town, the climate too cold.",
    "galaxy": "A swirling galaxy of stars in deep space.",
    "recycle": "A family sorting plastic, glass, and newspapers into recycling bins.",
    "trash": "Dirty trash bags on a city street.",
    "universe": "The universe filled with billions of stars and planets.",
    "disaster": "A town after a tornado, damaged roofs, rescue workers helping, no injuries shown.",
    "environment": "A moist rainforest, plants thriving in that natural environment.",
    "forecast": "A weather presenter pointing at a picture forecast showing rain clouds, no letters.",
    "global": "A globe surrounded by smog and clean air, a global pollution problem.",
    "polar": "A polar bear on Arctic ice.",
    "rise": "Water slowly rising in a glass measuring tank.",
    "movement": "A sleepy passenger on a moving bus, the movement making them drowsy.",
    "tourism": "Tourists visiting sunny Spanish streets and landmarks.",
    "fuel": "A driver putting fuel into a car at a petrol station.",
    "signal": "A ground worker giving a hand signal to a pilot near a gate.",
    "southern": "A map-like view of Africa with the southern tip highlighted, no labels.",
    "vehicle": "Different vehicles on a road: car, bus, and truck.",
    "western": "A map-like view of Africa with the western coast highlighted, no labels.",
    "apply": "A person applying for a job online, filling a form with blank lines, no readable text.",
    "full-time": "A parent staying home full time with a child while the other parent leaves for work.",
    "hire": "A shop owner hiring a new salesperson, shaking hands.",
    "import": "Shipping containers arriving at a port, imported parts from overseas.",
    "issue": "Factory workers discussing working conditions around a table.",
    "promotion": "A happy employee receiving a promotion handshake in an office.",
    "chart": "A simple sales chart with rising and falling bars, no labels or numbers.",
    "debate": "Two people debating different views at a table.",
    "promote": "A shop sending out picture flyers to promote new discounts, no readable text.",
    "report": "A worker compiling photos and notes into a report folder.",
    "responsibility": "A work group cleaning the company grounds as their responsibility.",
    "schedule": "A busy desk calendar with colored blocks, no readable text, adding one more task.",
    "spare": "A worker with no spare time, desk full of tasks.",
    "survey": "People filling picture survey sheets, no readable text.",
    "attack": "Soldiers taking cover, a tense standoff, no blood or gore.",
    "attention": "Soldiers standing at attention, bodies stiff and straight.",
    "peace": "Soldiers going home after peace is declared, families welcoming them.",
    "weapon": "Old museum cannons displayed as historical weapons.",
    "agreement": "Soldiers coming to an agreement around a map table, shaking hands.",
    "capital": "A ceremonial parade through a capital city street.",
    "crisis": "Emergency vehicles arriving as a city crisis grows, calm and non-gory.",
    "government": "Officials in a government hall making decisions.",
    "independent": "People celebrating independence day with flags that have no readable text.",
    "leader": "A national leader speaking calmly after a crisis.",
    "nation": "Soldiers standing with a Canadian-style landscape, representing their nation.",
    "national": "Families gathering for a national holiday with flags and no readable text.",
    "official": "An official postage stamp showing old soldiers, no readable letters.",
    "president": "A historical-style portrait scene of the first US president addressing a crowd.",
    "public": "A leader making a public announcement to a crowd.",
    "social": "People enjoying social activities together at a community picnic.",
    "society": "Citizens thanking soldiers, society showing respect.",
    "authority": "A judge in a courtroom with authority over everyone else.",
    "blame": "A mayor pointing at a council table, trying to blame others.",
    "deny": "A man shaking his head, trying to deny involvement.",
    "election": "A voter placing a ballot into a box at a local election.",
    "govern": "Citizens voting, happy to govern themselves.",
    "influence": "A speaker influencing an audience, people nodding.",
    "massive": "A massive crowd at a peaceful protest.",
    "policy": "Office staff reading a new policy folder, no readable text.",
    "politics": "A woman announcing she will enter politics and run for office.",
    "royal": "A royal crown displayed, only for the royal family.",
    "clue": "Police noticing footprints on a floor as a clue.",
    "crime": "A detective examining a broken shop window after a robbery, no violence shown.",
    "danger": "Police officers walking carefully into a risky situation.",
    "death": "A quiet hospital room with a sheet-covered bed and flowers, respectful, no body visible.",
    "evidence": "Investigators sealing evidence in a plastic bag.",
    "illegal": "A thief stealing a phone, clearly an illegal act, no injury.",
    "justice": "A courtroom after a fair verdict, people feeling justice was done.",
    "law": "A driver being stopped for speeding, having broken the law.",
    "legal": "A lawyer giving legal advice to a client.",
    "punish": "A judge ordering a fine, the man paying money as punishment.",
    "rule": "A painted line on the floor and people stopping behind it, following the rule.",
    "trick": "A woman realizing she was fooled by a trick and gave away money.",
    "armed": "Masked robbers holding guns, tense but no shooting or blood.",
    "arrest": "Police arresting a man, placing handcuffs, no violence.",
    "bullet": "A close-up of several bullets beside an unloaded gun on a table, no shooting.",
    "commit": "A person committing a computer crime at a laptop, police arriving.",
    "fear": "A man feeling fear when he sees another person holding a gun, no shooting.",
    "hold": "Police holding a woman by the arm to stop her running away.",
    "pretend": "A child pretending to be a police officer with a toy badge.",
    "risk": "Police officers wearing protective gear, aware of the risks.",
    "suspect": "A woman beginning to suspect a man of lying.",
    "suspicion": "A woman looking suspiciously at a sealed letter.",
    "trial": "A courtroom at the end of a trial, a man looking relieved.",
    "billion": "A huge crowd representing a vast world population, no numbers.",
    "calculate": "A girl calculating how much money she has, coins on a table.",
    "divide": "A person dividing a pie into eight equal pieces.",
    "division": "A math teacher explaining division with apples split into groups.",
    "dozen": "A carton holding a dozen eggs.",
    "equation": "A student solving a difficult equation with colored blocks, no letters.",
    "even": "Pairs of apples in groups of two, four, six, showing even groups.",
    "formula": "A teacher writing a formula with colored shapes on a blackboard, no letters.",
    "fraction": "A pizza cut in half, one half shown as a fraction of the whole.",
    "graph": "Colorful bar graphs on a classroom wall, no labels.",
    "less": "Two glasses of water, one with less water than the other.",
    "minus": "Seven apples, one taken away, six left.",
    "multiply": "Two groups of two apples becoming four apples.",
    "plus": "One apple plus one apple making two apples.",
    "quarter": "A burger with one quarter already eaten.",
    "degree": "A student receiving a university degree scroll, no readable text.",
    "demand": "A child firmly asking for a pencil back.",
    "direction": "Confused students listening to vague teacher directions.",
    "education": "A young child in a classroom, formal education.",
    "examination": "A worried student sitting an examination in a quiet hall.",
    "focus": "A girl focusing on a project in a quiet room.",
    "instruction": "A teacher instructing a boy how to build a robot.",
    "intelligence": "A young chess player known for high intelligence.",
    "knowledge": "A girl impressing classmates with her knowledge of history maps and artifacts.",
    "major": "A university student studying computer programming as a major.",
    "master": "A girl practicing piano, trying to master the instrument.",
    "solve": "A clever student quickly solving a puzzle.",
    "standard": "A student speaking French confidently to a high standard.",
    "academic": "A student walking into a famous academic building.",
    "draft": "A professor writing the first draft of a book by hand, no readable text.",
    "educate": "A teacher educating a class about politics with picture posters, no letters.",
    "educational": "An educational toy helping a child learn to read picture cards.",
    "fail": "A disappointed student leaving an exam hall, fearing he will fail.",
    "graduation": "Parents attending their son's graduation ceremony.",
    "institution": "An old academic institution building, hundreds of years old.",
    "reference": "A girl finding a reference to an ancient philosopher in a library book, no readable text.",
    "tutorial": "A student having a tutorial with a professor in an office.",
    "annoy": "A woman getting annoyed at a slow website on her laptop.",
    "belong": "Boys in matching jerseys, belonging to a soccer team.",
    "cheat": "A woman discovering a dishonest partner hiding a phone, feeling cheated.",
    "disappoint": "A soccer team losing badly, disappointing their fans.",
    "embarrassed": "A man embarrassed after falling off his chair in a meeting.",
    "intelligent": "A young chess player who is extremely intelligent.",
    "jealous": "A girl jealous of her younger brother receiving a gift.",
    "lively": "A lively fitness class full of energy.",
    "lonely": "A woman watching the sunset alone, feeling lonely.",
    "miserable": "A girl feeling miserable after her cat died, hugging an empty pet bed.",
    "negative": "A man giving a thumbs-down on a survey, a negative response.",
    "nervous": "A young man extremely nervous before giving a speech.",
    "positive": "A woman smiling, feeling really positive today.",
    "respect": "A girl showing respect for her grandmother, listening carefully.",
    "satisfy": "A woman satisfied after finishing her work.",
    "anger": "A boy showing anger by slamming a laptop shut, no damage gore.",
    "appreciate": "A man appreciating a gift from a friend.",
    "aware": "A girl aware of a tall dark figure watching from a doorway, tense but not gory.",
    "command": "A teacher commanding students to stop chatting.",
    "concern": "A girl showing concern for a sick friend.",
    "confidence": "A sales team standing confidently before a presentation.",
    "hopeless": "A man staring at a pile of failed manuscript pages, feeling hopeless.",
    "blood": "A doctor checking a small drop of blood on a child's fingertip in a clinic.",
    "body": "A child stretching the whole body during exercise in a sunny park.",
    "chin": "Close-up of a child's face, a crumb of food sitting on the chin below the mouth.",
    "finger": "A girl holding up one finger on her hand, close view of the hand.",
    "lips": "Close-up of dry lips on a child's face in cold winter air.",
    "neck": "A girl touching her neck, the body part between head and shoulders.",
    "cheek": "A girl touching her cheeks, the face parts just below the eyes.",
    "headache": "A boy holding his head in pain, a friend looking concerned.",
    "hurt": "A tired worker holding his aching back after a long day.",
    "pain": "A man holding his sore arm, wincing in pain.",
    "sick": "A child in bed with a thermometer, feeling sick in winter.",
    "stomachache": "A girl holding her stomach after eating too much.",
    "toothache": "A boy holding his cheek, unable to eat because of a toothache.",
    "accident": "A small car accident, a woman sitting safely and holding her hurt ankle, no gore.",
    "ill": "A girl in bed because she is ill, a parent bringing tea.",
    "safety": "A child wearing a helmet and paying attention to safety while biking.",
    "well": "A man who was sick yesterday now smiling and feeling well.",
    "fit": "A healthy man riding a bike to stay fit.",
    "among_skip": "",
}


def load_vocab(book: int) -> list[dict]:
    path = ROOT / "books" / f"book{book}" / "assets" / "vocab.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data["words"])


def catalog_path(book: int) -> Path:
    return SCENES / f"book{book}.json"


def more_dir(book: int) -> Path:
    return SCENES / f"book{book}" / "more"


def panel_path(book: int, word_id: str) -> Path:
    return more_dir(book) / "panels" / f"{word_id}.jpg"


def scene_path(book: int, scene_id: str) -> Path:
    return more_dir(book) / f"{scene_id}.jpg"


def load_catalog(book: int) -> dict:
    path = catalog_path(book)
    return json.loads(path.read_text(encoding="utf-8"))


def covered_words(scenes: list[dict]) -> set[str]:
    words: set[str] = set()
    for scene in scenes:
        for word in scene.get("words") or []:
            words.add(str(word).lower())
    return words


def is_extra_scene(scene: dict) -> bool:
    scene_id = str(scene.get("id") or "")
    image = str(scene.get("image") or "").replace("\\", "/")
    return scene_id.startswith("more_") or "/more/" in image


def original_scenes(catalog: dict) -> list[dict]:
    return [scene for scene in (catalog.get("scenes") or []) if not is_extra_scene(scene)]


def missing_words(book: int) -> list[dict]:
    catalog = load_catalog(book)
    covered = covered_words(original_scenes(catalog))
    return [item for item in load_vocab(book) if str(item["word"]).lower() not in covered]


def scene_groups(book: int, words: list[dict]) -> list[dict]:
    by_unit: dict[int, list[dict]] = {}
    for item in words:
        by_unit.setdefault(int(item["unit"]), []).append(item)
    groups = []
    for unit in sorted(by_unit):
        unit_words = by_unit[unit]
        for idx in range(0, len(unit_words), WORDS_PER_SCENE):
            chunk = unit_words[idx : idx + WORDS_PER_SCENE]
            slot = idx // WORDS_PER_SCENE + 1
            groups.append(
                {
                    "id": f"more_u{unit:02d}s{slot}",
                    "unit": unit,
                    "slot": slot,
                    "items": chunk,
                }
            )
    return groups


def seed_for(word_id: str) -> int:
    digest = hashlib.sha256(word_id.encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def prompt_for(item: dict) -> str:
    word = str(item["word"])
    hint = SCENE_HINTS.get(word)
    desc = (item.get("description") or "").strip()
    example = (item.get("example") or "").strip()
    zh = (item.get("zh") or "").strip()
    visual = hint or (
        f"Show the meaning clearly: {desc} Example scene: {example}"
        if desc or example
        else f"Show the meaning of {word}"
    )
    prompt = (
        "Painterly children's illustration, no text, no letters. "
        f"{word}: {visual}"
    )
    return prompt


def load_pipeline():
    import torch
    from diffusers import AutoPipelineForText2Image

    dtype = torch.float16 if torch.cuda.is_available() else torch.float32
    pipe = AutoPipelineForText2Image.from_pretrained(
        MODEL_ID,
        torch_dtype=dtype,
        variant="fp16" if dtype == torch.float16 else None,
    )
    device = "cuda" if torch.cuda.is_available() else "cpu"
    pipe.to(device)
    pipe.set_progress_bar_config(disable=True)
    return pipe, device


def crop_resize(image, width: int, height: int):
    from PIL import Image

    image = image.convert("RGB")
    src_w, src_h = image.size
    target_ratio = width / height
    src_ratio = src_w / src_h
    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        image = image.crop((left, 0, left + new_w, src_h))
    else:
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        image = image.crop((0, top, src_w, top + new_h))
    return image.resize((width, height), Image.Resampling.LANCZOS)


def clip_prompt(pipe, prompt: str) -> str:
    tokenizer = getattr(pipe, "tokenizer", None)
    if tokenizer is None:
        return prompt
    ids = tokenizer(prompt, truncation=True, max_length=77, return_tensors="pt").input_ids[0]
    return tokenizer.decode(ids, skip_special_tokens=True)


def generate_panel(pipe, device: str, item: dict, dest: Path) -> None:
    import torch

    dest.parent.mkdir(parents=True, exist_ok=True)
    generator = torch.Generator(device=device).manual_seed(seed_for(item["id"]))
    image = pipe(
        prompt=clip_prompt(pipe, prompt_for(item)),
        num_inference_steps=4,
        guidance_scale=0.0,
        width=768,
        height=512,
        generator=generator,
    ).images[0]
    image = crop_resize(image, PANEL_W, PANEL_H)
    image.save(dest, "JPEG", quality=88, optimize=True)


def panel_boxes(count: int) -> list[list[int]]:
    if count == 1:
        return [[GUTTER, GUTTER, WIDTH - GUTTER, HEIGHT - GUTTER]]
    if count == 2:
        mid = WIDTH // 2
        return [
            [GUTTER, GUTTER, mid - GUTTER, HEIGHT - GUTTER],
            [mid + GUTTER, GUTTER, WIDTH - GUTTER, HEIGHT - GUTTER],
        ]
    if count == 3:
        mid_x = WIDTH // 2
        mid_y = HEIGHT // 2
        return [
            [GUTTER, GUTTER, mid_x - GUTTER, mid_y - GUTTER],
            [mid_x + GUTTER, GUTTER, WIDTH - GUTTER, mid_y - GUTTER],
            [GUTTER, mid_y + GUTTER, WIDTH - GUTTER, HEIGHT - GUTTER],
        ]
    boxes = []
    for index in range(count):
        col = index % 2
        row = index // 2
        x0 = col * PANEL_W + GUTTER
        y0 = row * PANEL_H + GUTTER
        x1 = (col + 1) * PANEL_W - GUTTER
        y1 = (row + 1) * PANEL_H - GUTTER
        boxes.append([x0, y0, x1, y1])
    return boxes


def paste_panel(canvas, panel, box: list[int]) -> None:
    from PIL import Image

    x0, y0, x1, y1 = box
    fitted = panel.convert("RGB").resize((x1 - x0, y1 - y0), Image.Resampling.LANCZOS)
    canvas.paste(fitted, (x0, y0))


def stitch_scene(book: int, group: dict) -> Path:
    from PIL import Image

    canvas = Image.new("RGB", (WIDTH, HEIGHT), (28, 36, 32))
    boxes = panel_boxes(len(group["items"]))
    for item, box in zip(group["items"], boxes):
        src = panel_path(book, item["id"])
        if not src.exists():
            raise FileNotFoundError(src)
        paste_panel(canvas, Image.open(src), box)
    dest = scene_path(book, group["id"])
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dest, "JPEG", quality=88, optimize=True)
    return dest


def scene_title(group: dict) -> str:
    glosses = [str(item.get("zh") or item["word"]) for item in group["items"]]
    return f"Unit {group['unit']} · " + " / ".join(glosses)


def write_catalog(book: int) -> dict:
    catalog = load_catalog(book)
    kept = original_scenes(catalog)
    covered = covered_words(kept)
    missing = missing_words(book)
    groups = scene_groups(book, missing)
    added = []
    still_missing = []
    for group in groups:
        image = scene_path(book, group["id"])
        if not image.exists() or image.stat().st_size < 1000:
            still_missing.append(group["id"])
            continue
        boxes_list = panel_boxes(len(group["items"]))
        scene_words = [item["word"] for item in group["items"]]
        added.append(
            {
                "id": group["id"],
                "title": scene_title(group),
                "units": [group["unit"]],
                "image": f"scenes/book{book}/more/{group['id']}.jpg",
                "words": scene_words,
                "boxes": {item["word"]: boxes_list[i] for i, item in enumerate(group["items"])},
            }
        )
        for word in scene_words:
            covered.add(word.lower())
    catalog["scenes"] = kept + added
    catalog_path(book).write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    vocab_count = len(load_vocab(book))
    return {
        "book": book,
        "originalScenes": len(kept),
        "addedScenes": len(added),
        "covered": len(covered),
        "expected": vocab_count,
        "missingBoards": still_missing,
    }


def process_book(book: int, pipe, device: str, limit: int | None, catalog_only: bool) -> dict:
    missing = missing_words(book)
    groups = scene_groups(book, missing)
    made = 0
    skipped = 0
    for group in groups:
        for item in group["items"]:
            dest = panel_path(book, item["id"])
            if dest.exists() and dest.stat().st_size > 1000:
                skipped += 1
                continue
            if catalog_only:
                continue
            if limit is not None and made >= limit:
                break
            print(f"book {book} {item['id']} {item['word']}", flush=True)
            generate_panel(pipe, device, item, dest)
            made += 1
        if limit is not None and made >= limit and not catalog_only:
            break
        if all(panel_path(book, item["id"]).exists() for item in group["items"]):
            stitch_scene(book, group)
    summary = write_catalog(book)
    summary["generated"] = made
    summary["skipped"] = skipped
    summary["missingWords"] = len(missing_words(book))
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return summary


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", type=int, choices=range(1, 5))
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--limit", type=int, default=None, help="max new panels to generate")
    ap.add_argument("--catalog-only", action="store_true")
    return ap.parse_args()


def main() -> None:
    args = parse_args()
    books = list(range(1, 5)) if args.all or not args.book else [args.book]
    pipe = device = None
    if not args.catalog_only:
        pipe, device = load_pipeline()
        print(f"pipeline ready on {device}", flush=True)
    reports = []
    remaining = args.limit
    for book in books:
        report = process_book(book, pipe, device or "cpu", remaining, args.catalog_only)
        reports.append(report)
        if remaining is not None:
            remaining -= report["generated"]
            if remaining <= 0:
                break
    incomplete = [r for r in reports if r["covered"] < r["expected"]]
    if incomplete and not args.limit:
        print("incomplete:", json.dumps(incomplete, ensure_ascii=False), flush=True)
        sys.exit(2)


if __name__ == "__main__":
    main()
