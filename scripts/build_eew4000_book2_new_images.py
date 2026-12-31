# -*- coding: utf-8 -*-
"""Generate one new 16:9 illustration per word for 4000 Essential English Words Book 2.

Pipeline (local models only):
  1. SDXL-turbo (local HF cache) generates 1024x576 JPEG per vocab word.
  2. Qwen2.5-VL-3B audits each image for word-meaning clarity, gibberish text,
     and inappropriate/wrong content.
  3. Unclear/wrong images are regenerated with a new prompt/seed (round based).
  4. Audit is saved incrementally to output/eew4000-book2-new-audit.json.
  5. Once all 600 words are accepted, scenes/eew4000-book2-new.json is written.

Old scenes/eew4000-book2.json and scenes/eew4000-book2/ are never touched.

Examples:
  python scripts/build_eew4000_book2_new_images.py --unit 1 --limit 4
  python scripts/build_eew4000_book2_new_images.py                # resume all
  python scripts/build_eew4000_book2_new_images.py --force --unit 1
  python scripts/build_eew4000_book2_new_images.py --qa-only
  python scripts/build_eew4000_book2_new_images.py --write-catalog
"""
from __future__ import annotations

import argparse
import ctypes
import gc
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB_PATH = ROOT / "books" / "eew4000" / "book2" / "assets" / "vocab.json"
OUT_DIR = ROOT / "scenes" / "eew4000-book2-new"
CATALOG_PATH = ROOT / "scenes" / "eew4000-book2-new.json"
AUDIT_PATH = ROOT / "output" / "eew4000-book2-new-audit.json"

WIDTH = 1024
HEIGHT = 576
JPEG_QUALITY = 88
MAX_ATTEMPTS = 4
DEFAULT_BATCH = 4
DEFAULT_MAX_NEW = 160

SDXL_MODEL = os.environ.get("EEW_SCENE_MODEL", "stabilityai/sdxl-turbo")
VLM_MODEL = Path(r"H:\Frank\models\Qwen2.5-VL-3B-Instruct")
HF_HOME = Path(r"H:\Frank\hf-cache")

# Must be configured before importing huggingface libraries.
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", str(HF_HOME))
os.environ.setdefault("HUGGINGFACE_HUB_CACHE", str(HF_HOME / "hub"))
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("DIFFUSERS_OFFLINE", "1")
# The native caching allocator intermittently hangs on the 2nd SDXL-turbo call
# on this Windows/CUDA setup; cudaMallocAsync is fast (~0.9s/image) and stable.
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "backend:cudaMallocAsync")

# ---------------------------------------------------------------------------
# Curated concrete visual scenes (one per word). Concrete subject first, short
# enough for CLIP's 77-token window. Kept in simple English so SDXL-turbo can
# render a single readable subject that matches the vocab meaning.
# ---------------------------------------------------------------------------
SCENES: dict[str, str] = {
    # Unit 1
    "because": "a tired schoolboy studying at a desk at night because he has a test tomorrow, exam paper and clock, clear cause and effect",
    "east": "the sun rising over the eastern horizon, golden sunrise seen from an open window facing east",
    "expensive": "a shiny red sports car in a showroom with a big blank price tag, a man holding an empty wallet looking shocked at the high price",
    "flower": "a bouquet of pink flowers, a smiling girl giving pink flowers to her grandmother in a garden",
    "garden": "a bright colorful spring garden full of flowers and vegetables, a person watering plants in the sunshine",
    "holiday": "children playing happily outside on a sunny holiday morning, a closed school building in the background, no classes today",
    "many": "a huge crowd of many people walking on a busy street, lots and lots of people filling the scene",
    "million": "a giant stadium packed with a million cheering people, a vast sea of people stretching to the horizon",
    "mountain": "a towering snow-capped mountain peak like Mount Everest rising high into the sky, clouds below the summit",
    "place": "a cozy quiet library interior, people reading books at tables, a calm peaceful place to read",
    "popular": "a popular speaker surrounded by a large crowd of smiling listeners and fans cheering and clapping",
    "ski": "a man skiing down a snowy mountain slope on skis with poles, white powder snow spraying",
    "such": "a breathtakingly beautiful orange and pink sunset over the ocean, a person amazed with hands on cheeks at such a beautiful sunset",
    "total": "a woman at a store checkout counting a pile of groceries and a long blank receipt, calculator on the counter, total cost concept",
    "tower": "the tall narrow Leaning Tower of Pisa in Italy, ancient white stone tower against a blue sky",
    "town": "a small cozy town with colorful houses and a quiet main street, neighbors waving and knowing each other",
    "train": "a fast modern passenger train speeding along railway tracks through green countryside",
    "walk": "children with backpacks walking to school on a sunny morning, strolling along a sidewalk",
    "watch": "two friends sitting on a couch watching a movie on a television, popcorn bowl, dark living room",
    "world": "planet Earth seen from space, blue oceans and green continents, the whole world as a glowing globe",
    # Unit 2
    "anxious": "a worried woman biting her nails and looking at the clock, anxious about being late for an appointment, nervous face",
    "awful": "an awful piano performance on a stage, audience covering their ears in pain, embarrassed performer at the piano",
    "consist": "a lunch plate consisting of pizza, a hamburger and a hot dog arranged together on a table, three foods making up a meal",
    "desire": "a woman daydreaming with hearts in her eyes, thought bubble showing a big house and piles of money, strong desire",
    "eager": "an excited man leaning forward with a big smile, eager to share good news, raised hands, sparkling eyes",
    "household": "a household family of father, mother and child standing together in front of their cozy house, smiling",
    "intent": "a woman planning her summer trip with a thought bubble showing Italy, a map and suitcase, clear intent to visit Italy",
    "landscape": "a beautiful green landscape of rolling hills, mountains and trees under a blue sky, scenic countryside",
    "lift": "a strong man lifting a heavy cardboard box high above his head, muscles showing the effort",
    "load": "a man loading cardboard boxes into the open back of a truck, carrying a box in his arms",
    "lung": "a friendly medical illustration of a pair of healthy human lungs inside a chest, fresh air flowing in, breathing",
    "motion": "a police officer in uniform making a clear hand motion to signal stop, palm raised, cars behind him",
    "pace": "two runners in a race running at different paces, one slow and one fast, the slower runner behind",
    "polite": "a polite boy holding a door open for an elderly woman, bowing slightly with a kind smile",
    "possess": "a proud farmer standing on his farm with three sheep, a chicken, a cow and a dog, everything he possesses",
    "rapidly": "a fast train speeding rapidly along railway tracks, motion blur and speed lines, rushing past",
    "remark": "a teacher pointing at a student's drawing and making a kind remark, speech bubble, student listening happily",
    "seek": "a worried boy asking his older sister for advice, seeking help with a problem, sister listening kindly",
    "shine": "lit candles shining brightly in a dark room, warm glowing flames lighting the darkness",
    "spill": "spilled coffee running out of a white cup on a table, a puddle of brown liquid, upset man reaching for a napkin",
    # Unit 3
    "arrow": "an arrow flying through the air and hitting the center of a round target, archery bow in background",
    "battle": "two medieval armies fighting a battle with swords, shields and banners, knights on horses, no blood",
    "bow": "a man hunting in the forest with a curved wooden bow and arrow, drawing the bowstring, archery weapon",
    "brave": "a brave firefighter carrying a little girl out of a burning building, smoke and flames behind, heroic rescue",
    "chief": "a tribal chief wearing a feathered headdress leading his people through the mountains, respected leader",
    "disadvantage": "a boy with a bandaged knee limping in a race behind the other runners, hurt knee, clear disadvantage",
    "enemy": "an enemy army with banners preparing to attack a castle, soldiers with spears outside the kingdom walls",
    "entrance": "a locked castle gate with a boy walking around the wall to find a different side entrance, finding a way in",
    "hardly": "a boy leaving a concert hall early and looking back through the door, barely able to see the stage, hardly saw the concert",
    "intend": "a student with a thought bubble of a graduation cap, calendar and college building, intending to finish college in three years",
    "laughter": "classmates bursting into laughter at a funny joke in a classroom, laughing with open mouths, joyful",
    "log": "a thick wooden log being added to a small campfire, orange flames growing, forest clearing",
    "military": "soldiers in uniform marching in formation, military tanks and flags, disciplined army",
    "obey": "a child obediently following a parent's instruction and cleaning his room, parent pointing approvingly, obeying",
    "secure": "a student proudly holding a test paper with a gold star after weeks of studying, stack of books, hard-earned good grade",
    "steady": "a calm girl with steady hands stacking a tall tower of wooden blocks without it falling, focused and composed",
    "trust": "a blindfolded girl falling backward into her friend's arms, trusting her friend to catch her, park",
    "twist": "hands twisting spaghetti around a fork, a plate of spaghetti, turning the pasta around and around",
    "unless": "a messy bedroom with toys all over the floor, a mother pointing at the mess and a sad boy holding a ball, cannot play outside unless the room is clean",
    "weapon": "ancient swords and spears displayed as weapons in a medieval armory, blacksmith hammering a blade",
    # Unit 4
    "chest": "a boy standing in a lake with water up to his chest, front torso between neck and stomach visible, blue water",
    "confidence": "a confident girl standing proudly with fists raised and a big smile, feeling sure of herself before a test",
    "consequence": "a boy who missed his bus standing alone at an empty bus stop, having to walk a long road to work, clock showing late, consequence",
    "disaster": "a car crashed into a pole with a broken bumper and smoke rising, shocked driver, roadside disaster",
    "disturb": "a man covering his ears at his desk while loud construction noise from outside disturbs his work, annoyed face",
    "estimate": "a boy estimating his height against a height chart on a wall, squinting and guessing with a question mark, tape measure",
    "honor": "people laying wreaths at a war memorial and saluting, honoring soldiers who died for their country, flags",
    "impress": "a boy showing off cool dance moves while girls clap and look amazed, impressing everyone, confident",
    "narrow": "a very narrow stone bridge over a river, a car too wide to cross, a person walking across the narrow path",
    "pale": "a pale sickly girl lying in bed with very pale washed-out skin, holding a thermometer, looking unwell",
    "rough": "bare feet walking on rough rocky uneven ground, bumpy stones and dirt, uncomfortable steps",
    "satisfy": "a teacher smiling happily at a student's completed homework, satisfied and pleased, thumbs up",
    "scream": "a girl screaming loudly at a spider, mouth wide open, hands raised in fright, spider on the floor",
    "sensitive": "a girl wincing and holding her cheek, sensitive teeth hurting from a cold ice drink, cold glass",
    "shade": "a boy sitting in the cool shade under a big leafy tree on a hot sunny day, dark shadow on the grass",
    "strength": "a healthy strong boy flexing his arm beside fresh fruits and vegetables, good food building strength",
    "supplement": "a bowl of cereal with fresh fruit added on top, a balanced healthy meal, supplementing the diet with fruit",
    "terror": "a boy running away from a tiger with extreme terror on his face, wide eyes, dark jungle",
    "threat": "dark storm clouds gathering over a town, threatening sky, a worried man looking up at the approaching storm",
    "victim": "a sad robbery victim whose bag was stolen, empty wallet in hand, police officer taking notes beside him",
    # Unit 5
    "ancestor": "an old sepia family portrait of ancestors, great-grandparents in old-fashioned clothes, family tree photos",
    "angle": "a giraffe seen from an unusual angle, a photographer crouching low to change the camera angle, looking up at the giraffe",
    "boot": "a child wearing tall rubber boots splashing in a puddle, feet dry and warm, rainy day",
    "border": "a blank postcard with a pretty green pine needle border around the edges, decorative frame around a scenic picture",
    "congratulate": "two coworkers shaking hands and congratulating each other, confetti falling, big smiles",
    "frame": "a wooden picture frame holding a family photo on a table, empty frames beside it, cozy room",
    "heaven": "heavenly golden clouds with bright light and angels, peaceful gates in the sky, paradise",
    "incredible": "a grandfather telling an incredible story with dramatic hands, boy amazed with wide eyes, thought bubble of a giant whale",
    "legend": "an ancient legend of a king and queen in a medieval castle, storybook scene, crown and robes",
    "praise": "a coach patting athletes on the shoulder and praising them, thumbs up, smiling team",
    "proceed": "a father and son with fishing rods walking along a path proceeding toward the beach, blue sea ahead",
    "pure": "a crystal clear pure mountain spring, clean sparkling water and white snow, no dirt",
    "relative": "relatives visiting a new baby, aunts, uncles and grandparents gathered around a cradle, happy family",
    "senior": "an older experienced senior chef teaching a young junior cook in a kitchen, tall white hats",
    "silent": "a completely silent empty house room, a person holding a finger to their lips, still and quiet, clock on wall",
    "sink": "a small boat with a hole sinking into the ocean, water filling the boat, mast tilting",
    "superior": "a chef happily grilling food outdoors, superior to cooking indoors, thumbs up, sunny backyard",
    "surround": "police officers surrounding a suspect from all four sides, forming a circle around him, parking lot",
    "thick": "a person lost in thick dense fog, trees barely visible, fog so thick you cannot see through it",
    "wrap": "hands wrapping a gift box with colorful paper and a ribbon bow, scissors and tape on table",
    # Unit 6
    "also": "a happy child holding two balloons, one blue and one yellow, liking blue and also liking yellow",
    "automatically": "a man smiling automatically without thinking when thinking of a friend, thought bubble with the friend, natural reflex smile",
    "busy": "a busy office with everyone at desks buried in paperwork, phones ringing, people rushing, lots to do",
    "can": "a smiling boy confidently lifting a heavy box above his head, strong and able, showing he can do it, gold star",
    "clear": "a man clearing his messy desk by putting papers and books into boxes, clean empty desktop, tidy room",
    "close": "a man closing a door tightly, hand on the doorknob, door shut completely, cozy room",
    "discuss": "a student discussing his report with his teacher at a desk, talking and pointing at papers, classroom",
    "feel": "a happy girl feeling joyful at her birthday party, balloons and cake, big smile, warm feelings",
    "listen": "a girl cupping her ear and listening carefully to her friend, attentive face, quiet park bench",
    "meet": "a mother meeting her son's teacher at school, shaking hands, friendly smiles, classroom door",
    "music": "a boy playing a guitar and making music, colorful musical notes floating in the air, joyful",
    "normal": "students wearing normal school uniforms walking in a school hallway, ordinary everyday school day",
    "quiet": "a man holding a finger to his lips telling noisy children to be quiet, library, calm",
    "relax": "a girl relaxing on a soft sofa reading a book, cozy blanket, calm and peaceful",
    "sleep": "a child sleeping peacefully in bed at night, soft blanket, moonlight through window, closed eyes",
    "stress": "a stressed man at work holding his head with a huge pile of paperwork, worried face, pressure",
    "study": "a woman studying quietly at a library desk with books and notes for a big test, focused",
    "talk": "two people sitting face to face talking to each other, speech bubbles, friendly conversation",
    "work": "a team of coworkers working together around an office table to finish an important project, laptops and plans",
    "write": "a child writing a story with a pencil in a blank notebook at a desk, homework, focused",
    # Unit 7
    "basis": "an elderly man getting his hearing checked by a doctor, calendar showing a yearly visit, regular yearly basis",
    "biology": "biology class with students looking at a human heart model and plants under microscopes, teacher explaining",
    "cage": "two colorful parrots sitting inside a wire bird cage at night, cage door closed",
    "colleague": "two colleagues working together at an office desk, helping each other finish a job, smiling",
    "colony": "an old colonial town in America with British settlers and a British flag, historical colony village",
    "debate": "a husband and wife debating in a store between two televisions, pointing at each TV, arguing seriously",
    "depart": "an airplane departing from an airport runway, taking off into the blue sky, travelers watching",
    "depress": "a man sitting alone with his head down looking very sad after bad news from work, gloomy dim room",
    "factual": "a serious student reading a thick factual history book with a blank cover, globe and museum artifacts nearby, true facts",
    "fascinate": "a kitten fascinated by a ball of yarn, wide eyes, paw reaching toward the yarn, playful",
    "mission": "a nurse on an important mission to help sick people in a faraway village, carrying medicine, caring for patients",
    "nevertheless": "a boy who is usually cheerful standing grumpy with arms crossed on a gray afternoon, bright sun still shining in the corner, contrast",
    "occupation": "a dentist at work examining a patient's teeth in a dental clinic, job occupation, tools",
    "overseas": "a traveler with a suitcase looking across the ocean at another country, an airplane flying overseas, big ship",
    "persuade": "two children persuading their parents to buy gifts at a toy store, pointing at toys, parents considering",
    "route": "a winding route map with blank lines from one town to another, a hiker following the path, houses along the way",
    "ruins": "ancient ruined Greek temples with broken stone columns in Greece, tourists exploring the ruins",
    "scholar": "a scholarly professor with glasses surrounded by old books and art scrolls, studying art history deeply",
    "significant": "a literature student reading an important significant classic novel in a library, tall stack of meaningful books",
    "volcano": "a volcano erupting with hot red lava and a huge ash cloud, mountain top opening",
    # Unit 8
    "broad": "a very broad wide river stretching across the landscape, long and wide, blue water",
    "bush": "a father and child planting small round bushes around their house, green shrubs in the garden",
    "capable": "an Olympic athlete weightlifting a heavy barbell overhead, strong and capable, cheering crowd",
    "cheat": "two students cheating on a test by sharing answers, whispering and peeking at each other's paper, teacher not looking",
    "concentrate": "a student trying to concentrate on homework and covering his ears because the room is loud, noisy kids around",
    "conclude": "a boy with hands on hips looking at crumbs on his dog's face and an empty cookie plate, concluding his dog ate the cookie",
    "confident": "a confident young woman standing at the foot of a mountain, hands on hips, ready to climb, trained and sure",
    "considerable": "a man paying a considerable large amount of money for a car, handing over a huge stack of cash, shocked salesman",
    "convey": "a painter showing a painting of a crying child to viewers in a gallery, the sad picture conveys sadness clearly",
    "definite": "a clear solid arrow connecting a student studying hard to a shining gold trophy, definite connection between hard work and success",
    "delight": "a man jumping with delight after getting a promotion at work, confetti, huge happy smile",
    "destination": "an airplane landing at its destination city, travelers with suitcases, city skyline and location pin",
    "edge": "a man standing at the very edge of a tall cliff looking down, wind blowing, steep drop",
    "instructions": "a boy following step-by-step picture instructions to build a wooden shelf, pointing at simple diagram cards, tools",
    "path": "a winding dirt path through green woods, two hikers walking along the trail, trees",
    "resort": "two men arguing angrily, one raising his fist about to resort to fighting while the other holds up a hand to stop him, calm resolution",
    "shadow": "a man's long tall shadow cast on a sunny sidewalk, shadow taller than he is, bright sunlight",
    "succeed": "a boy celebrating with raised arms next to a finished working robot, succeeding at his project, happy",
    "suspect": "a suspicious boy watching kids sneak away with money, suspecting they stole it, detective magnifying glass",
    "valley": "a green valley between two tall mountains, viewed from the mountain top, river winding below",
    # Unit 9
    "against": "two boys leaning their backs against a brick wall, resting against the wall, side view",
    "beach": "a little girl building a sandcastle on a sunny sandy beach by the ocean, blue waves",
    "damage": "a damaged car with a crumpled bumper and broken headlight after an accident, dented body, driver upset",
    "discover": "a girl discovering new information in an old book, amazed face, lightbulb glowing above her, library",
    "emotion": "a close-up of a girl's face showing anger, furrowed brows and clenched fists, a strong common emotion",
    "fix": "a father fixing a broken chair with tools, wrench and toolbox, repairing it",
    "identify": "a detective pointing at one man in a police lineup, identifying the suspect, spotlight on the man, magnifying glass",
    "island": "a tropical island in the middle of the blue ocean, palm trees, sandy shore",
    "ocean": "vast blue ocean with powerful rolling waves, salt water surrounding land, seagulls",
    "perhaps": "a boy looking at an apple with a questioning thought bubble showing an apple and a sandwich, unsure, perhaps he will eat it",
    "pleasant": "a person with a pleasant warm smile enjoying a sunny comfortable day, relaxed and happy",
    "prevent": "a man's hands locked in handcuffs, preventing his hands from moving, police officer nearby",
    "rock": "a stack of rocks balanced on top of each other in the dirt, hard gray stones",
    "save": "children saving the Earth, hugging the planet, planting a tree and recycling, protecting the world they love",
    "smile": "a happy baby smiling brightly at the viewer, warm smile, soft light",
    "step": "a person carefully stepping over a puddle on a sidewalk, watching where to put their foot, careful step",
    "still": "people still waiting in a long line for tickets, patient faces, line not moving yet, clock on wall",
    "taste": "a girl tasting a sweet fruit, delighted face, sweet flavor, bowl of fruit",
    "throw": "a baseball pitcher throwing a baseball very fast, arm extended, ball flying, motion",
    "wave": "large blue ocean waves rising high above the water, white foam, powerful waves",
    # Unit 10
    "citizen": "a proud Spanish citizen holding a Spanish flag and a blank passport, smiling, Spain in background",
    "council": "a city council meeting with a group of people around a table discussing new laws, town hall chamber",
    "declare": "a man declaring his love for a woman, on one knee with flowers and a heart, romantic gesture",
    "enormous": "an enormous giant dog standing next to a tiny little dog, huge size difference, shocked owner",
    "extraordinary": "an extraordinary heroic firefighter rescuing a girl from a burning building, medal, amazed crowd",
    "fog": "thick fog covering a country road, a car driving slowly with headlights on, trees barely visible",
    "funeral": "a respectful funeral ceremony for a soldier, people in black around a coffin with flowers, sad and solemn",
    "giant": "a giant monster truck towering over a small car, very big, huge wheels, amazed onlookers",
    "impression": "a group of people whispering and frowning at a grumpy man, forming a bad first impression of him, judgmental looks",
    "intention": "a person with good intentions, thought bubble showing a heart and a gift for a friend, kind plan",
    "mad": "an angry mother with crossed arms scolding her child who did not listen, mad expression, living room",
    "ought": "a boy carrying library books back to a library return desk, doing the right thing, clock reminding him",
    "resist": "a scared patient resisting medical treatment at a hospital, pulling away from a nurse with a syringe, nervous",
    "reveal": "a boy pulling back a curtain to reveal a hidden candy bar, surprised face, hiding spot",
    "rid": "a family using traps to rid their home of mice, empty mousetraps, clean tidy house",
    "sword": "an ancient long sharp sword with a shining blade held by a medieval knight, battle banner",
    "tale": "a girl telling two friends a wild tale, dramatic gestures, campfire, wide-eyed listeners",
    "trap": "a boy trapping butterflies in a net in a meadow, net raised, butterflies fluttering",
    "trial": "a courtroom trial with a judge holding a gavel, jury, defendant standing, lawyer speaking",
    "violent": "an angry violent man shouting and knocking over a chair while a police officer steps in, out of control, no blood",
    # Unit 11
    "admission": "a boy handing an admission ticket to enter a movie theater, ticket booth, red carpet, blank ticket",
    "astronomy": "a boy looking at stars and planets through a telescope at night, astronomy study, glowing constellations",
    "blame": "a mother blaming her son for a broken vase, pointing at the mess, sad boy, living room",
    "chemistry": "a chemistry class with a professor and students, colorful liquids in flasks and beakers, chemical reaction",
    "despite": "children playing a soccer game in the rain despite the cold weather, wet clothes, still playing happily",
    "dinosaur": "a huge dinosaur skeleton displayed in a museum, a boy looking up amazed, bones",
    "exhibit": "an artist's painting exhibited on a gallery wall at an art fair, people admiring it, spotlights",
    "fame": "a famous movie star on a red carpet with flashing cameras and cheering fans, fame and attention, glamorous",
    "forecast": "a weather forecaster on TV pointing at a weather map with rain clouds and sun symbols, studio",
    "genius": "a brilliant young girl genius with glasses surrounded by books and science equipment, glowing lightbulb, proud",
    "gentle": "a gentle man softly holding a baby, kind calm smile, soft warm light, tender",
    "geography": "a student drawing a colorful world map for geography class, globe, colored pencils, classroom",
    "interfere": "a little sister interfering with her brother's study by grabbing his book, brother annoyed, messy desk",
    "lightly": "a hand drawing lightly with a pencil on paper, very faint thin lines, gentle light pressure",
    "principal": "a strict school principal standing in a school hallway with arms crossed, serious face, students walking past",
    "row": "toy soldiers arranged in neat straight rows on a wooden floor, lined up side by side",
    "shelf": "folded clothes stacked on a wooden shelf in a closet, folded neatly, tidy",
    "spite": "an angry boy sneaking into his sister's room and stealing her bag out of spite, mischievous smirk, sister's bedroom",
    "super": "a boy proudly showing a sparkling clean house, super job, thumbs up, shining clean floor",
    "wet": "a wet dog shaking water off its body, droplets flying everywhere, bath time, wet fur",
    # Unit 12
    "abuse": "a mean man shouting angrily at a frightened little dog, the dog cowering under a chair, cruel abuse",
    "afford": "a boy counting his savings in a jar, happy because he can afford to buy the new bike in the shop window",
    "bake": "a woman baking a delicious cake in the oven, mixing bowl and flour on the counter, warm kitchen",
    "bean": "many different kinds of beans in a bowl and bean pods on a table, colorful plant seeds",
    "candle": "several lit candles in the dark after the lights went out, warm glowing flames, wax sticks",
    "convert": "a man converting a messy weed-filled field into a colorful flower garden, transformation, flowers blooming",
    "debt": "a worried man holding a pile of unpaid bills and an empty wallet, owing money, debt",
    "decrease": "a police officer on a safer city street beside a big chart with an arrow going down, crime decreasing, fewer crimes",
    "fault": "a boy who left the door open looking guilty and pointing at himself, cat escaping outside, taking the blame",
    "fund": "club members putting coins into a shared club fund jar, money for the club, teamwork",
    "generous": "a generous man donating several new computers to a school, students cheering, boxes of computers",
    "ingredient": "cake ingredients arranged on a table: eggs, sugar, flour in a bowl, milk, ready to bake",
    "insist": "a kind host insisting a guest try some cookies, pushing a plate of cookies toward the friend, warm smile",
    "mess": "a very messy bedroom with clothes and toys all over the floor, unmade bed, complete mess",
    "metal": "strong shiny steel metal beams and metal tools in a workshop, solid metal blocks",
    "monitor": "a teacher walking between students and monitoring them closely during a test, watching, classroom",
    "oppose": "a police officer standing bravely in front of a thief and holding up a hand to stop crime, opposing crime",
    "passive": "a passive girl shrugging and sitting on the couch while dirty dishes and problems pile up around her, doing nothing",
    "quantity": "a glass containing a small quantity of milk, only a little bit at the bottom, small amount",
    "sue": "a person suing a company in court after slipping on a banana peel, lawyer pointing, judge and gavel, banana peel",
    # Unit 13
    "adequate": "a boy with just enough books and pencils on his school desk, adequate supplies, comfortable satisfied smile",
    "anxiety": "a girl at the top of a high place filled with anxiety and fear, looking down, trembling, wide worried eyes",
    "army": "a large army of soldiers marching in formation, tanks and flags, protecting the country, strong",
    "billion": "an enormous stadium overflowing with countless cheering people, a sea of people stretching to the horizon, huge number",
    "carve": "a father carving a roast turkey at the Thanksgiving dinner table, knife, family watching happily",
    "consult": "a man consulting his accountant about bills at an office desk, accountant pointing at papers, advice",
    "emergency": "an emergency scene with paramedics rushing a patient into an ambulance, flashing red lights, urgency",
    "fortune": "a lucky man smiling at a card game beside a big pile of gold coins and a four-leaf clover, good fortune",
    "guarantee": "a confident man shaking hands and pointing at the rising sun in the morning sky, promising and guaranteeing certainty",
    "initial": "a student writing the very first line at the top of a blank paper, one finger raised, starting the first step",
    "intense": "a skunk spraying a strong intense odor, green stink clouds, people pinching their noses and running away",
    "lend": "a smiling girl lending her pen to her friend at school, hand passing the pen, sharing",
    "peak": "snowy mountains with sharp peaks, snow at the very top, blue sky",
    "potential": "a man thinking about potential problems with an idea, thought bubble with warning symbols and question marks, blueprint",
    "pride": "a student proudly holding a gold star certificate, puffed chest, big proud smile, classmates clapping",
    "proof": "a detective holding up a fingerprint card as proof, magnifying glass, evidence, crime scene",
    "quit": "a tired runner stopping and quitting the race, sitting on the track, exhausted, giving up",
    "spin": "a boy spinning around in circles until dizzy and falling down, motion blur, playground",
    "tiny": "a baby's tiny hand held gently in an adult's hand, very small, soft light",
    "tutor": "a private math tutor helping a girl with homework at a table, one-on-one lesson, books",
    # Unit 14
    "apparent": "a girl with a big smile, her happiness clearly apparent on her face, obvious joy, sunny",
    "blind": "a blind man with dark glasses and a white cane walking, almost stepping into a hole, a child rushing to help",
    "calculate": "a boy calculating how much money he needs to buy a car, calculator and coins, car picture on wall",
    "chat": "a couple far apart chatting every day on a video call, laptops and phones, happy smiles, long distance",
    "commit": "a determined worker in a hard hat staying late to finish building a wall, committed to finishing the job, evening",
    "compose": "a student arranging many books and papers into a report, composing a document from many sources, desk",
    "dormitory": "students moving into a school dormitory with bunk beds and suitcases, campus building, excited",
    "exhaust": "a boy exhausted after swimming all day, lying tired on the poolside, towel, closed eyes",
    "greenhouse": "a small glass greenhouse in a backyard filled with green plants, gardener watering",
    "ignore": "a student ignoring a message on his phone and turning away, keeping on studying, blank message bubble",
    "obvious": "a boy falling asleep in class with his head on the desk, snoring, classmates staring, obvious",
    "physics": "a physics class with Newton's cradle swinging balls on a desk, students learning about energy",
    "portion": "a small portion of pizza on a plate, one slice, the rest of the pizza in a box",
    "remind": "a father reminding his son to do homework, pointing at the clock and books, son remembering",
    "secretary": "a secretary typing a report at an office desk, computer and files, boss nearby",
    "severe": "a man holding his sore hand in severe pain after hitting it with a hammer, wincing, red hand",
    "talent": "a girl playing the piano beautifully, natural talent, colorful musical notes, audience clapping",
    "thesis": "a university student presenting her thesis with a simple diagram on a blank board, books and evidence, professor listening",
    "uniform": "marching band members wearing matching uniforms with instruments, school parade, colorful",
    "vision": "an eye doctor testing a girl's vision with a big eye chart of simple shapes, girl covering one eye",
    # Unit 15
    "absorb": "a sponge absorbing water on the floor, a hand pressing the sponge, water soaking in",
    "boss": "a friendly boss in charge of office workers, standing with the team and pointing at a plan, office",
    "charitable": "a charitable man donating money and food to people in need, donation box with a heart, warm",
    "committee": "a school committee meeting around a table, adults discussing a new dress code, voting",
    "contract": "a woman signing a blank contract for buying a house, pen, document, house keys, agent",
    "crew": "a construction crew of workers building a house together, hard hats, teamwork, tools",
    "devote": "a girl devoted to playing the piano two hours a day, focused practice, clock on wall",
    "dig": "a dog digging a hole in the yard to hide his bone, dirt flying, bone beside the hole",
    "dine": "a young couple dining at home, eating dinner at a candlelit table, cozy",
    "donate": "a family donating money and clothes to charity, donation box with a heart, smiling volunteers",
    "double": "two identical sandwiches on a plate next to one sandwich, double portion, twice as much",
    "flavor": "a girl eating colorful ice cream with a happy face, delicious sweet flavor, scoops of ice cream",
    "foundation": "a charitable foundation raising money for student scholarships, students receiving blank scholarship certificates, donors",
    "generation": "three generations of a family together: grandparents, parents and a child, different generations, warm",
    "handle": "a hand gripping the handle of a hot cooking pot, pot handle, kitchen",
    "layer": "a thick layer of white snow on top of house roofs, distinct snow layer, winter morning",
    "mud": "a boy covered in mud from head to toe, muddy puddle, dirty boots, laughing",
    "smooth": "a hand gently touching a baby's smooth soft cheek, smooth pebble beside them, soft light",
    "soil": "a boy planting flowers in dark soil and watering them, garden bed, spring",
    "unique": "a uniquely striped zebra standing out among plain white sheep, one of a kind, everyone looking",
    # Unit 16
    "academy": "students studying at a special arts academy, grand school building, classrooms, music and art",
    "ancient": "ancient Roman buildings and ruins with very old stone columns, Rome, historical",
    "board": "a carpenter holding a flat wooden board, a blank sign made of a few wooden boards and nails",
    "century": "a grand old company building with a large antique clock and golden banner, celebrating one hundred years of business, people cheering",
    "clue": "a detective with a magnifying glass finding clues on the sidewalk, a footprint, dropped key and note, mystery",
    "concert": "a band playing music on stage at a concert, crowd cheering, colorful stage lights",
    "county": "a representative standing in front of a county courthouse shaking hands with local citizens, farmland and hills around",
    "dictionary": "a thick dictionary book open on a desk with blank pages, a student pointing at a word, magnifying glass, no text",
    "exist": "a curious girl comparing a thought bubble of a magical unicorn with a real horse in front of her, wondering if unicorns exist, question mark",
    "flat": "a perfectly flat level wooden table with a ball sitting still on it, straight smooth surface, no bumps",
    "gentleman": "a kind helpful gentleman grandfather helping a child, opening a door, polite warm smile",
    "hidden": "a small hidden camera tucked among green leaves, secretly recording a parking lot, sneaky, magnifying glass",
    "maybe": "a boy thinking about a math problem with a thought bubble showing a question mark and a lightbulb, unsure, maybe",
    "officer": "an army officer in uniform giving orders to soldiers, saluting, military, confident",
    "original": "the original Mona Lisa painting hanging on a museum wall in a golden frame, visitors admiring the famous original",
    "pound": "a man pounding a nail with a hammer using lots of force, sawdust flying, workbench",
    "process": "making a cake step by step: ingredients, mixing bowl, oven, and a finished cake, arrows showing the process",
    "publish": "a printing press printing blank newspapers, stacks of freshly printed blank newspapers, publishing company",
    "theater": "people in seats watching actors perform a play on stage at a theater, red curtain, spotlights",
    "wealth": "a rich man sitting beside piles of gold coins and treasure, big house and fancy car behind, wealth",
    # Unit 17
    "aim": "a girl pointing at a helicopter in the sky with a determined smile, her aim and goal to become a helicopter pilot, target",
    "attach": "hands attaching socks to a clothesline with clothespins to dry, sunny backyard",
    "bet": "a man at a horse race track betting money on his horse, handing cash, horses racing, excited",
    "carriage": "a horse-drawn carriage ride in a sunny park, a couple riding in the carriage, horses",
    "classic": "a shelf of classic old books and a classical marble statue in a museum, timeless art from the past",
    "commute": "a man commuting to work on a crowded train, holding a briefcase, city skyline outside",
    "confirm": "a referee raising a player's hand to confirm victory, crowd cheering, blank scoreboard",
    "criticize": "a man frowning and pointing at many shopping bags while criticizing his wife, wife upset, receipts on table",
    "differ": "two men standing side by side, one very short and one very tall, clearly different, contrasting",
    "expense": "a woman writing down all her travel expenses, receipts, calculator and wallet with bills, desk",
    "formal": "a couple dressed in formal evening wear at a formal dinner, suits and gown, fancy table, candles",
    "height": "measuring a boy's height against a wall height chart, tape measure, how tall he is, simple marks",
    "invent": "a grandfather inventor showing off interesting inventions in his workshop, gadgets, gears and lightbulb",
    "junior": "a junior young manager standing beside a senior older manager at an office, younger and less experienced",
    "labor": "men doing hard physical labor building a house, shovels, bricks, sweat, teamwork",
    "mechanic": "a mechanic fixing a car in a garage, wrench in hand, hood open, car raised",
    "prime": "a factory with thick dirty smoke blowing toward a coughing sick person, main primary cause of illness, warning",
    "shift": "a man shifting to the other side of the table with his breakfast plate, sliding sideways, moving over",
    "signal": "a coach blowing a whistle as a signal to begin the game, players ready to run, sports field",
    "sincere": "a man sincerely apologizing with his hand on his heart, honest eyes, warm handshake",
    # Unit 18
    "ability": "a strong swimmer swimming across a whole lake, swimming ability, confident, blue water",
    "agriculture": "a farmer in a field growing crops and raising cows, tractor, green farm, agriculture",
    "cartoon": "an artist drawing a funny cartoon character for a newspaper, colorful comic drawing, laughing",
    "ceiling": "a man painting a room ceiling with a roller, looking up, white paint, ladder",
    "convince": "a woman convincing a man to buy a house, showing a house model, man considering, real estate office",
    "curious": "a curious boy opening a clock to see how it works, gears inside, magnifying glass, wondering",
    "delay": "a traveler delayed at an airport, sitting beside a suitcase looking at his watch, airplane outside, long wait",
    "diary": "a girl writing in her secret diary with a small lock and key, hiding it from others, cozy bedroom",
    "element": "a colorful jigsaw puzzle with one key piece lifted out, an element of the whole picture, other pieces around",
    "faith": "a sick girl in bed with hands folded in prayer, warm healing light, strong faith, hopeful smile",
    "grain": "golden wheat, corn, rice and oats in a field and in bowls, grains and food crops",
    "greet": "a boy greeting his friend at the front door with a warm wave and hug, welcome",
    "investigate": "a detective with a magnifying glass investigating a crime scene, footprints and clues, focused",
    "joy": "a child jumping with pure joy, arms raised, playing outdoors, huge smile",
    "label": "a hand pointing at a blank label tag on the back collar of a shirt, blank size tag, clothing store",
    "monk": "a peaceful monk in a simple robe meditating in a quiet mountain monastery, simple life",
    "odd": "a funny odd creature with mismatched clothes walking on two feet, unusual, everyone staring",
    "pause": "a hungry girl pausing her homework to make a snack, hand raised in a pause gesture, kitchen",
    "priest": "a kind priest in church teaching children about God, stained glass windows, collar",
    "profession": "a proud sailor in uniform working on a big ship at sea, his profession, ocean, ropes",
    # Unit 19
    "ball": "a new soccer ball on a green grassy field, a boy about to kick it, goal in background",
    "bottom": "a tall girl's feet touching the bottom of a swimming pool, underwater view of pool floor, blue water",
    "company": "a small software company office with people working at computers, modern workplace, teamwork",
    "drink": "a woman drinking a glass of water after exercising, refreshing, sweat towel",
    "few": "a boy holding only a few coins in his open palm, three coins, small number",
    "line": "a very long line of people waiting outside a building, wrapping around the corner, patience",
    "pet": "a boy playing happily with his pet dog in a park, fetch, sunshine",
    "product": "a shopping bag overflowing with boxes, bottles and products, one more product beside it, full bag",
    "responsible": "a responsible teenager taking care of his little brother, holding hands crossing the street, dependable, caring",
    "sell": "a real estate agent selling a house, handing keys to happy buyers in front of a house, sold",
    "snake": "a long green snake curled around a tree branch, careful, jungle",
    "stand": "a man standing upright at a standing desk working on a laptop, legs straight, posture",
    "strange": "people wearing strange unusual masks and weird costumes at a party, surprising, colorful",
    "tea": "a cup of hot green tea with steam, tea leaves and a teapot on a table, cozy",
    "test": "a technician testing electricity with wires and a multimeter, light bulb glowing, safety",
    "tongue": "a cat using its pink tongue to drink water from a bowl, close-up of tongue",
    "they": "a group of children playing a fun game together in a park, several kids, happy",
    "type": "different types of fruit arranged in separate groups, apples, oranges and bananas, kinds of fruit",
    "very": "an extremely tall giraffe towering over a tiny mouse, very big contrast, emphasis on how tall",
    "wait": "a woman waiting for an airplane at an airport gate, sitting with a suitcase, looking out the window",
    # Unit 20
    "accomplish": "a man crossing a finish line after running ten miles, arms raised in victory, accomplished his goal, marathon",
    "approve": "coworkers smiling and giving thumbs up to approve her new plan, office presentation, agreement",
    "approximate": "a boy measuring his height with a ruler and guessing with a question mark, approximate close estimate, height chart",
    "barrier": "the Great Wall of China as a barrier blocking enemies, ancient wall across mountains, soldiers guarding",
    "detect": "a boy detecting the smell of cookies and running to the kitchen, nose in the air, cookies on a tray",
    "duty": "parents taking care of their children, feeding and protecting them, loving duty and responsibility",
    "elementary": "young children at an elementary school with a teacher, small school building, playground, simple first lessons",
    "failure": "a girl's cooking failure: burnt black food in a pan, smoke rising, girl upset in the kitchen",
    "gradual": "a plant growing gradually from seed to sprout to flower, arrows showing slow step-by-step progress",
    "immigrant": "a family of immigrants from Poland arriving with suitcases, looking at their new country and home, hopeful",
    "insert": "hands inserting a paper slip with a sentence into a book between pages, pencil, close-up",
    "instant": "a microwave oven cooking food instantly, a man snapping his fingers, clock, fast",
    "poverty": "a poor family in a small shabby hut, empty bowl and ragged clothes, poverty, sad but gentle",
    "pretend": "a boy wearing a paper crown pretending to be a king, cardboard castle, using his imagination",
    "rank": "a navy captain in uniform saluting, stripes on sleeve showing high rank, sailors standing in order behind him",
    "recognition": "a hero receiving a shiny medal and applause from a cheering crowd, recognition for his brave deed",
    "refrigerate": "a supermarket worker refrigerating fruit in a cold fridge aisle, cold air, fresh fruit",
    "rent": "a man handing rent money to his landlord at the start of the month, house keys, calendar",
    "retire": "an older man retiring from work, receiving a gold watch and flowers, coworkers clapping",
    "statistic": "a presenter pointing at two equal bar charts on a board, equal results this year and last year, statistic",
    # Unit 21
    "accident": "a car accident with a dented car and broken headlight, drivers upset on the road, unexpected trouble",
    "astronaut": "an astronaut in a white spacesuit walking on the moon, Earth in the sky, flag, footprints",
    "awake": "a boy lying awake in bed at night with eyes wide open, not tired, moonlight through the window",
    "courage": "a brave man calmly reaching out to touch a lion's mane, fearless courage, not afraid, savanna",
    "float": "a toy boat floating on top of a swimming pool, staying on the water, not sinking",
    "grant": "a teacher granting students a break after studying hard, pointing to the door, students cheering",
    "gravity": "an apple falling down from a tree to the ground, arrow pointing down, gravity pulling objects to Earth",
    "jewel": "a sparkling diamond jewel on a velvet cushion, expensive treasure, glowing",
    "miner": "a miner with a helmet and pickaxe looking for gold underground in a mine, lantern",
    "mineral": "colorful minerals and crystals in rocks, geology samples, shiny different kinds",
    "participate": "students participating in a school play on stage, acting in costumes, audience watching",
    "permission": "a boy asking his mom for permission to drive her car, mom handing him the keys, smile",
    "pour": "a girl pouring milk from a carton into her sister's cup, white splash, breakfast table",
    "raw": "raw unprocessed vegetables and raw fish on a wooden board, fresh natural uncooked food",
    "satellite": "a satellite with solar panels orbiting around the Earth in space, stars, sending signals",
    "scale": "a man amazed by the huge scale of downtown skyscrapers, tiny person beside giant buildings, looking up",
    "skip": "a man skipping work by sleeping in bed while his alarm clock rings, instead of going to the office, lazy morning",
    "stretch": "a girl stretching her arms and legs before exercising, warm-up, gym mat, happy",
    "telescope": "a boy looking at the moon and stars through a telescope at night, tripod, starry sky",
    "underground": "a subway train traveling underground in a dark tunnel, station platform, below the Earth",
    # Unit 22
    "alarm": "students hearing a fire alarm and leaving the school building quickly, red alarm bell, smoke, urgency",
    "arrest": "a police officer arresting a man and putting handcuffs on him, breaking the law, police car",
    "award": "a proud student receiving an award trophy for the best grades, applause, stage, gold star",
    "breed": "several different small dog breeds such as terriers side by side, variety of dogs, cute",
    "bucket": "a child filling a round bucket with water from a tap, full bucket, splash",
    "contest": "two girls having a high jump contest to see who jumps higher, bar, audience cheering",
    "convict": "a judge convicting a guilty man in court, gavel, jury, defendant, jail behind",
    "festival": "a lively music festival with a big stage, crowd cheering, colorful lights, celebration",
    "garage": "a clean shiny car parked inside a house garage, garage door, tools on wall",
    "journalist": "a journalist taking notes with a notebook and pen during an interview, camera, press badge",
    "pup": "a cute young puppy sitting in a gift box, a girl hugging it, birthday surprise",
    "qualify": "a runner crossing the finish line first and qualifying for the final match, cheering crowd, trophy",
    "repair": "a man repairing a flat car tire on the roadside, jack and wrench, spare tire",
    "resume": "a man at a breakfast table picking up his newspaper again, resuming reading after eating, coffee cup",
    "rob": "a thief robbing a person of their bag, running away, shocked victim, police chasing",
    "slip": "a man slipping on a wet floor, banana peel, falling backward, motion",
    "somewhat": "a boy looking somewhat upset, mildly disappointed, not very upset, carrying heavy boxes, in-between expression",
    "stable": "a strong wooden table standing firmly on four sturdy legs, stable and not moving, cup on top not spilling",
    "tissue": "a box of soft tissues on a table, a person wiping their nose with a tissue, cold, cozy",
    "yard": "two girls jumping rope in the yard outside a house, green grass, sunny day",
    # Unit 23
    "best": "a student holding up a test with a gold star and a first-place ribbon, best score, classmates applauding, trophy",
    "card": "a hand holding a blank library card and borrowing a book at a library desk, card in a reader, cozy",
    "crowd": "a large crowd of people waving at a camera, packed street, colorful clothes, joyful",
    "day": "the sun moving across the sky above a landscape from morning to evening, one whole day, clock",
    "dish": "a delicious dish of chicken curry served in a bowl at a restaurant, steam, garnish",
    "easy": "a girl happily finishing easy English homework, simple worksheet with check marks and no text, relaxed smile",
    "experience": "a girl at a wonderful concert experiencing the best night ever, joy, stage lights, music",
    "hotel": "a family with suitcases staying at a cozy hotel, bellhop, lobby, comfortable room",
    "hour": "a man sitting on a station bench looking at his watch, an hourglass beside him, waiting a long hour",
    "light": "a hand turning on a lamp switch, bright light filling a dark room, everything clearly visible",
    "market": "a busy outdoor market with vegetable stalls, people buying and selling fresh vegetables, colorful",
    "plan": "a man planning a company party with a blank checklist, balloons and decorations, calendar, thinking",
    "price": "a woman checking the blank price tag of a sweater in a clothing store, comparing prices, thoughtful",
    "short": "a very short pencil next to a long pencil, a short child beside a tall child, short winter day sun low",
    "shop": "a man shopping for groceries at a supermarket, basket of vegetables, on his way home, aisle",
    "station": "a man waiting at a train station platform with a suitcase, train arriving, buses outside",
    "surprise": "parents surprising their son with a puppy in a gift box, confetti, boy amazed and delighted",
    "system": "a building heating system with pipes, boiler, thermostat and radiators, technician pointing at the system diagram",
    "taxi": "a yellow taxi cab with a driver picking up a passenger on a city street, checker cab",
    "two": "two children holding up two fingers each, two apples side by side, a pair of ducks, exactly two",
    # Unit 24
    "bath": "a boy taking a warm bath in a tub after playing in dirt, bubbles, rubber duck, clean",
    "bend": "a boy bending over to pick up a paper from the ground, curved back, park",
    "chew": "a girl chewing her food carefully with teeth before swallowing, fork, dinner table",
    "disabled": "a disabled man moving around in a wheelchair, smiling, ramp, everyday life, independent",
    "fantastic": "a student proudly showing a fantastic art project, award ribbon, teacher clapping, colorful painting",
    "fiction": "a girl reading a fictional storybook about dragons and castles, imagination, cozy blanket, no text",
    "flag": "a beautiful colorful national flag waving on a flagpole in the wind, bright sky",
    "inspect": "a mechanic inspecting a car engine with a flashlight and blank clipboard, checking carefully, garage",
    "journal": "a student working on an article for an academic art journal, magazine stack and laptop, desk, no text",
    "liquid": "water pouring as a clear liquid into a glass, splashing, blue liquid, wet",
    "marvel": "children marveling at amazing piano playing, amazed faces, pianist on stage, sparkling notes",
    "overcome": "a shy girl overcoming her shyness and speaking confidently in front of the class, classmates listening, brave",
    "recall": "a girl trying to recall what she told her friend, thinking hard, thought bubble with a memory, finger on chin",
    "regret": "a boy regretting being mean to his sister, sorry face, sister crying, apologizing, living room",
    "soul": "a person's glowing gentle spirit rising from a peaceful sleeping person, soft golden light, spiritual soul",
    "sufficient": "a boy leaving the table full and satisfied after eating a sufficient amount of food, enough food, empty plate",
    "surgery": "doctors performing surgery on a patient's leg in a hospital operating room, medical team, bright lamp",
    "tough": "a man struggling through a tough driving test, nervous face, steering wheel, cone course, difficult",
    "tube": "a pile of metal tubes and pipes ready to be put in the ground, construction site",
    "value": "a heart and gold coins on a balance scale, love weighing more than gold, true value",
    # Unit 25
    "atom": "a colorful glowing atom model with orbiting electrons around a nucleus, science illustration, tiny",
    "beautiful": "a beautiful colorful sunset over a calm ocean, breathtaking, golden pink sky, sailboat",
    "breadth": "hands measuring the breadth of a wall with a tape measure from one side to the other, width, house frame",
    "comet": "a glowing comet with a bright long tail streaking across starry space, ice and dust, astronomy",
    "cover": "thick white clouds covering the Earth from space, a blanket of clouds over the whole planet",
    "despair": "a salesperson sitting at a desk with his head in his hands, filled with despair after losing a big account, dim office",
    "form": "people forming a new government, a circle of leaders joining hands, capitol building, formation",
    "fragment": "broken glass fragments scattered on the floor after a light bulb shattered, hand with a broom, sharp pieces",
    "galaxy": "a spiral galaxy with billions of stars in deep space, glowing Milky Way, astronomy",
    "gloom": "a gloomy dim morning on a lake, a small boat barely visible in the dark mist, sadness and gloom",
    "large": "a huge large eagle towering over a small child, child amazed and a little scared, big bird",
    "moon": "a beautiful full moon glowing in the night sky, craters, stars, silver light",
    "radiate": "a fireplace radiating warm heat throughout a cozy living room, glowing flames, heat waves spreading",
    "roam": "cows roaming freely around a green field eating grass, no fence, wandering",
    "solitary": "a single solitary chair alone in an empty room, lonely, only thing in the room, bare walls",
    "spectrum": "a rainbow showing the full color spectrum from red to violet, colorful arc, sky",
    "sphere": "colorful balloons inflated into round spheres, three-dimensional round shapes, party",
    "star": "bright shining stars twinkling in the night sky, sparkling, deep blue",
    "status": "a girl standing on a podium with a crown and gold trophy, high status, classmates looking up to her",
    "ugly": "a funny ugly old toad with warts, not pretty, cute, sitting on a lily pad",
    # Unit 26
    "accuse": "a girl angrily accusing her brother of breaking her computer, pointing finger, broken laptop on desk",
    "adjust": "a girl adjusting the tuning pegs on an old guitar to make it sound better, music, focused",
    "amuse": "a clown juggling and amusing a laughing crowd, funny, colorful, circus",
    "coral": "a scuba diver admiring colorful coral under the water, fish, coral reef, blue ocean",
    "cotton": "fluffy white cotton plants in a field and a soft cotton shirt, natural cloth, summer",
    "crash": "a car crashing into a tree with a loud crash, broken bumper, smoke, driver shocked",
    "deck": "a sailor standing on the wooden deck of a ship, supplies stored below, ocean, mast",
    "engage": "a father engaged in sawing a piece of wood in half, focused, saw, woodshop",
    "firm": "a man sleeping well on a firm solid mattress, comfortable, solid but not too hard, bedroom",
    "fuel": "wood logs burning as fuel to make a fire in a fireplace, warm heat, orange flames",
    "grand": "a grand majestic mountain rising high into the sky, impressive, golden light, clouds",
    "hurricane": "a hurricane with strong wind bending palm trees, dark storm clouds, huge ocean waves, rain",
    "loss": "a gambler suffering a big loss, losing money at cards, empty wallet, sad face, casino table",
    "plain": "a pair of plain white shoes, simple undecorated, next to fancy decorated shoes, comparison",
    "reef": "a coral reef with rocks and colorful coral in the ocean, clear water, fish, shallow reef",
    "shut": "a boy shutting the door tightly on a cold day, cold air outside, warm cozy inside",
    "strict": "a strict teacher with arms crossed not letting students talk in class, serious face, classroom",
    "surf": "students surfing on ocean waves with surfboards at the beach, riding waves, sunny",
    "task": "a boy cleaning the entire backyard as his weekend task, rake, pile of leaves, big job",
    "zone": "firefighters working in a dangerous fire zone, warning tape, flames and smoke, focused",
    # Unit 27
    "apology": "a girl writing an apology letter to her teacher after arguing, pen and blank paper, sorry face",
    "bold": "a bold man climbing a high steep mountain, fearless, looking confident, strong",
    "bug": "birds eating small bugs, colorful insects on a leaf, a bug crawling on a plant",
    "capture": "a boy catching bubbles in his hands, bubbles floating, trying to capture them, park",
    "duke": "a duke in royal robes ruling over his land, castle, noble, crown",
    "expose": "a man taking off his shirt to expose his superhero costume underneath, surprise reveal, smiling",
    "guilty": "a girl feeling guilty after taking her sister's cookies, hand in the cookie jar, sorry face",
    "hire": "a homeowner hiring a painter to paint his house, handshake, paint bucket and brush",
    "innocent": "a relieved woman in court smiling as the judge declares her innocent, gavel, kind jury, not guilty",
    "language": "two people from different countries talking with speech bubbles and a globe between them, different languages, communication",
    "minister": "a minister of education speaking at a podium, government building, school children, important",
    "ordinary": "an ordinary normal day on a plain everyday street, people walking, nothing unusual, simple",
    "permanent": "an elderly aunt with many suitcases unpacking in a bedroom, moving in for a long permanent stay, calendar pages",
    "preserve": "a father spraying protective coating on house walls to preserve them from harm, caring for the house, brush",
    "pronounce": "a young child learning to pronounce words correctly, speaking slowly, teacher listening, speech bubble",
    "resemble": "a baby looking exactly like his father, side by side, same face, resemblance, family",
    "symptom": "a sick boy sneezing with a high fever, thermometer, symptoms of a common cold, tissues",
    "tobacco": "a tobacco plant with green leaves beside a cigarette and smoke, harmful, crossed-out symbol, health warning",
    "twin": "identical twin girls standing side by side, same clothes, same faces, twins, holding hands",
    "witch": "a witch in a pointed hat flying on a broomstick in the night sky, magic, stars, smiling",
    # Unit 28
    "accompany": "a big brother accompanying his little sister to the movie theater, walking together, protective",
    "bare": "a boy walking barefoot on the green grass, bare feet, shoes in hand, park",
    "branch": "a monkey hanging from a tree branch with green leaves, jungle, playful",
    "breath": "a boy taking a deep breath of fresh morning air, hand on chest, lungs diagram with air flowing in",
    "bridge": "an old stone bridge over a river, people crossing, arches, green banks",
    "cast": "a fisherman casting his fishing line into the water with a fishing rod, line flying, splash",
    "dare": "a daring man jumping out of an airplane and skydiving, brave, parachute, sky",
    "electronic": "electronic devices such as a tablet, music player and headphones on a desk, gadgets, glowing screens without text",
    "inn": "a cozy old country inn where travelers rest and eat, warm lights, traveler with suitcase arriving",
    "net": "a boy catching butterflies with a net in a meadow, net raised, colorful butterflies",
    "philosophy": "a thoughtful philosopher sitting under a tree thinking about truth and life, books, peaceful, live and let live",
    "pot": "a deep round metal cooking pot on a stove with hot soup, steam rising, kitchen",
    "seed": "a boy planting a seed in the dirt, hoping it grows into a tree, small sprout, watering can",
    "sharp": "a sharp kitchen knife with a thin cutting edge cutting a lemon, careful, shiny blade",
    "sort": "different sorts of musical instruments grouped by type: guitars, drums and violins, kinds of instruments",
    "subtract": "a teacher showing how to subtract numbers by taking apples away from a group, simple shapes on a blank board, classroom",
    "tight": "a very tight knot in a rope, hands trying hard to untie it, firmly in place, close-up",
    "virtual": "a boy wearing a VR headset in a virtual world, glowing digital reality, floating shapes, futuristic",
    "weigh": "a little dog sitting on a weighing scale, scale dial showing three kilograms, measuring how heavy it is",
    "whisper": "two children whispering to each other in a library, finger to lips, quiet books, secret",
    # Unit 29
    "abstract": "a person thinking of an abstract idea, thought bubble filled with swirling colorful shapes and a heart, imagination, not a physical thing",
    "annual": "a big family annual picnic once a year in a park, aunts, uncles and children gathering, calendar with one marked day",
    "clay": "hands shaping a bowl out of wet clay on a pottery wheel, clay pot, messy hands",
    "cloth": "rolls of soft cloth fabric and a shirt made of soft cloth, textile, colors",
    "curtain": "a woman opening curtains to let sunlight into a room, window drapes, bright morning",
    "deserve": "a good dog sitting proudly receiving a bone as a reward, deserved a bone, happy tail wagging",
    "feather": "orange feathers on a bird's chest, close-up of soft fluffy feathers, bird, colorful",
    "fertile": "a farmer growing many vegetables in rich fertile soil, lush green farm, healthy crops",
    "flood": "a city flooded after three days of rain, water covering streets, houses, rescue boat",
    "furniture": "a living room with a few simple pieces of furniture: table, chairs and sofa, cozy",
    "grave": "a quiet graveyard with a grandfather's grave, flowers, family visiting, respectful",
    "ideal": "an ideal perfect home with everything a family needs, cozy house, garden, sunny day",
    "intelligence": "a smart boy solving a puzzle, glowing brain above his head, books, high intelligence, lightbulb",
    "obtain": "a young man proudly holding his blank driver's license after passing the test, car keys, success",
    "religious": "a holy man speaking about religious topics in a church, stained glass windows, congregation listening",
    "romantic": "a young couple on a romantic date watching a romantic movie, holding hands, hearts, cinema",
    "shell": "pretty seashells on the beach, hard shells protecting sea creatures, spiral shapes",
    "shore": "boats floating near the shore, waves lapping at the edge of the water, coastline",
    "wheel": "a car wheel turning, four wheels on a car, round tire, close-up",
    "wooden": "a wooden spoon and a wooden bowl on a table, wood grain, handmade",
    # Unit 30
    "appliance": "kitchen appliances: oven, toaster, refrigerator and blender on a counter, home equipment",
    "basin": "a girl filling a large wash basin with water and washing her face, bowl, bathroom",
    "broom": "a father using a broom to sweep dust in the basement, cleaning, long handle",
    "caterpillar": "a fuzzy caterpillar crawling on a green leaf, eating plants, stripes, nature",
    "cupboard": "kitchen cupboards filled with dishes and food, a woman putting away dishes, organized",
    "delicate": "a mother carefully holding a delicate newborn baby, tiny and fragile, gentle hands, soft light",
    "emerge": "a groundhog emerging from a snow-covered hole, curious, spring, snow melting",
    "handicap": "a smiling man with a slight physical handicap using a walker to get around, determined, everyday life",
    "hole": "a big round hole in a brick wall, broken plaster, hollow space",
    "hook": "a sharp curved metal fish hook in the water, a fish going after it, fishing line",
    "hop": "a kangaroo hopping away from danger, jumping on strong hind legs, Australian outback",
    "laundry": "a man folding clean laundry and putting dirty laundry in a basket, clothes, laundry room",
    "pursue": "a mother chasing her young child down a green hill, running after him, playful, pursue",
    "reluctant": "a woman looking reluctant and hesitant to tell the police what she saw, nervous, biting her lip",
    "sleeve": "a man wearing a new shirt with long sleeves, arms warm, showing the sleeve, smiling",
    "spine": "a human spine shown along the back of a standing person, standing up straight, anatomy, posture",
    "stain": "a red stain on the collar of a white shirt, hard to clean, hand rubbing the dirty mark",
    "strip": "long narrow strips of photographic film held up to light, tiny travel pictures on the film strip",
    "swear": "a man with his hand on a Bible swearing an oath to do his best for his country, flag, solemn, honest",
    "swing": "a boy swinging a golf club powerfully, golf ball flying, golf course, follow-through",
}

# Words whose meaning is genuinely abstract / functional / relational: the VLM
# may accept a clearly conveyed symbolic scene. Concrete words must be obvious.
SYMBOLIC_OK = set(
    """
    because many million such total place popular
    anxious awful consist desire eager household intent motion pace polite possess rapidly remark seek trust
    brave chief disadvantage hardly intend obey secure steady unless laughter
    confidence consequence disturb estimate honor impress sensitive strength supplement terror threat victim satisfy
    ancestor angle border congratulate heaven incredible legend praise proceed pure relative senior silent superior surround
    also automatically can feel normal quiet relax stress study talk work write busy clear close discuss listen meet
    basis colony debate depress factual fascinate nevertheless occupation overseas persuade route scholar significant
    capable cheat concentrate conclude confident considerable convey definite
    against discover emotion perhaps pleasant prevent save still identify
    citizen council declare extraordinary impression intention mad ought resist reveal rid tale trial violent
    admission blame despite exhibit fame forecast genius interfere lightly principal spite super
    abuse afford convert debt decrease fault fund generous insist monitor oppose passive sue
    adequate anxiety billion fortune guarantee initial intense potential pride proof quit talent consult
    apparent calculate chat commit compose ignore obvious remind thesis vision
    charitable committee contract devote donate double foundation generation unique
    century clue county exist hidden maybe process publish wealth
    aim bet classic commute confirm criticize differ expense formal height invent junior prime signal sincere
    ability convince curious delay element faith investigate joy odd profession
    few responsible they type very
    accomplish approve approximate detect duty elementary failure gradual immigrant instant poverty pretend rank recognition rent retire statistic awake courage grant gravity participate permission scale
    alarm award contest convict qualify resume somewhat stable
    best day easy experience hour plan price short surprise system two
    fantastic fiction journal marvel overcome recall regret soul sufficient tough value
    breadth despair form gloom radiate solitary status
    accuse amuse engage firm loss strict task zone
    apology bold guilty hire innocent language minister ordinary permanent pronounce symptom
    accompany breath dare philosophy sort subtract virtual weigh
    abstract annual deserve fertile ideal intelligence obtain religious romantic
    delicate handicap reluctant swear
    pale thick succeed tiny severe original raw skip spectrum plain expose bare
    barrier flag dictionary twin
    """.split()
)

STYLE_PREFIX = "Warm painterly children's textbook illustration"
STYLE_SUFFIX = "One clear subject, soft warm colors, family-friendly, no text, no letters, no watermark."
MAX_WORDS = 60

# Alternate concrete scenes (used from retry 2, or forced at retry 3/4). For
# concrete words these keep one central object and avoid side characters that
# make the VLM read the scene as merely symbolic.
ALT_SCENES: dict[str, str] = {
    "flower": "a close-up bouquet of fresh pink flowers in a glass vase on a table, bright petals, soft warm light",
    "garden": "a bright colorful spring garden full of blooming flowers and green vegetables, no people, sunny day",
    "music": "a wooden acoustic guitar close-up with colorful musical notes floating in the air, warm light",
    "ball": "a new black and white soccer ball on green grass, close-up, goal net behind",
    "telescope": "a brass telescope on a tripod pointed at the starry night sky and full moon, no people",
    "astronomy": "a brass telescope on a tripod under a glowing starry night sky with planets, no people",
    "pet": "a happy dog and a cat sitting together on a rug in a living room, close-up, cute pets",
    "pup": "a cute young puppy sitting in a gift box with a bow, close-up, birthday surprise",
    "festival": "a colorful outdoor music festival stage with bright flags, lanterns and crowds, celebration",
    "instrument": "musical instruments: a guitar, a violin and a drum side by side on a stage",
    "tissue": "a box of soft white tissues on a table with one tissue pulled out, close-up",
    "chew": "a close-up of a child's mouth chewing a red apple, teeth biting, dinner table",
    "bath": "a white bathtub filled with warm water and bubbles, a yellow rubber duck floating, clean",
    "lend": "one hand passing a pen to another hand, close-up, sharing, school desk",
    "capture": "a child's hands cupped around a floating soap bubble, close-up, park",
    "sleeve": "a long-sleeved blue shirt held up on a hanger, showing the long sleeves, warm and tidy",
    "broom": "a broom with a long wooden handle leaning against a wall beside a dustpan, clean floor",
    "basin": "a large white wash basin filled with water and soap bubbles, towel beside it, bathroom",
    "curtain": "open window curtains letting bright sunlight into a cozy room, soft fabric drapes",
    "cupboard": "open kitchen cupboards filled with neat dishes and food jars, tidy shelves",
    "laundry": "a laundry basket full of folded clean clothes and a pile of dirty clothes beside it",
    "seed": "a hand dropping a small seed into dark soil, a tiny green sprout, watering can, garden",
    "nail": "a close-up of a nail being hammered into a wooden board, hammer, sawdust",
    "tower": "the Leaning Tower of Pisa in Italy, tall narrow white stone tower against blue sky",
    "train": "a fast modern passenger train speeding along railway tracks, green countryside",
    "bridge": "an old stone arch bridge over a calm river, green banks, reflection in water",
    "sword": "a long sharp silver sword with a shining blade lying on a stone pedestal, medieval, close-up",
    "arrow": "an arrow stuck in the center of a round archery target, bow beside it, close-up",
    "bow": "a curved wooden bow with a stretched string and an arrow, close-up on a table, archery",
    "candle": "several lit wax candles with warm glowing flames in a dark room, close-up",
    "bucket": "a round metal bucket filled with clear water, handle, tap in background, splash",
    "shelf": "folded colorful clothes stacked neatly on a wooden shelf in a closet",
    "frame": "an empty wooden picture frame on a table beside a mirror, cozy room, close-up",
    "dictionary": "a thick open hardcover dictionary book on a desk with white pages and a magnifying glass, no text",
    "diary": "a small closed diary notebook with a lock and key on a cozy bed, pen, close-up, no text",
    "ceiling": "a freshly painted white room ceiling with a roller on a long pole, bright room, looking up",
    "ceiling2": "a bright white ceiling of a room with a round lamp and wooden beams, looking up",
    "picnic": "a family picnic blanket with baskets of food on green grass, sunny park",
    "taxi": "a yellow taxi cab driving on a sunny city street, checker pattern, no text",
    "camera": "a hidden small camera tucked among green leaves, close-up",
    "row": "toy soldiers lined up in neat straight rows on a wooden floor, seen from above",
    "basin_": "a white ceramic wash basin with water, soap and a towel, bathroom",
    "spine": "a human spine model showing the backbone, anatomy model on a stand, side view",
    "pound": "a heavy hammer pounding a nail into a wooden plank, close-up, sawdust",
    "stretch": "a girl stretching both arms high above her head before exercise, gym mat, happy",
    "skip": "a man sleeping in bed while an alarm clock rings, skipping work, morning sunlight",
    "stand": "a man standing upright at a tall standing desk working on a laptop, good posture",
    "step": "a child's foot stepping carefully over a puddle on a sidewalk, close-up, rubber boots",
    "drink": "a clear glass of water being poured, a hand holding it, refreshing splash, close-up",
    "pet_": "a golden retriever dog and a fluffy cat sitting together in a sunny park, close-up",
    "smile": "a happy child's face with a big warm smile, close-up, soft light",
    "taste": "a close-up of a child biting a sweet red apple, delighted face, bowl of fruit",
    "severe": "a bandaged hand held up in pain, red swelling, medical care, close-up",
    "exhaust": "a tired child resting on a bench after swimming, towel, water bottle, sleepy",
    "physics": "a Newton's cradle with swinging metal balls on a desk, glowing energy, classroom",
    "chemistry": "colorful liquids bubbling in glass flasks and beakers on a lab table, science",
    "biology": "a human heart model and a microscope with green plants on a classroom table, biology",
    "geography": "a colorful globe and a hand-drawn world map with colored pencils on a desk",
    "dinosaur": "a huge dinosaur skeleton in a museum hall, bones, dramatic light, no people",
    "bake": "a freshly baked cake in an oven with warm golden light, mixing bowl and flour on the counter",
    "carve": "a roast turkey being carved with a knife on a dinner table, vegetables around, Thanksgiving",
    "lend_": "a hand lending a pen to another hand, friendly, close-up, school desk",
    "music_": "a boy playing a guitar on a sunny porch, colorful musical notes, joyful",
    "row_": "toy soldiers arranged in neat straight rows on a wooden floor, seen from above",
    "dine": "a candlelit dinner table with two plates of food, wine glasses, cozy home, no people",
    "flavor": "three colorful ice cream scoops in a bowl, chocolate, strawberry and vanilla, close-up",
    "mud": "a pair of muddy rubber boots and a muddy puddle in a yard, splashes, close-up",
    "smooth": "a hand touching a perfectly smooth soft round pebble, close-up, calm water",
    "soil": "dark rich soil with a small green sprout and a hand trowel, garden bed, close-up",
    "concert": "a rock band performing on a lit stage with colorful lights and a cheering crowd, concert",
    "theater": "a stage with red velvet curtains and bright spotlights in an empty theater, seats",
    "carriage": "a horse-drawn carriage with a coachman in a sunny park, elegant carriage, horses",
    "labor": "workers laying bricks and shoveling sand at a house construction site, hard work, teamwork",
    "labor_": "bricks, shovel and wheelbarrow at a construction site, hard physical labor",
    "shift": "a person sliding to the other side of a dining table with a breakfast plate, moving sideways",
    "agriculture": "a green farm field with crops, a tractor and cows, farmer working, agriculture",
    "cartoon": "a funny colorful cartoon drawing of a cat on a sheet of paper with a pencil, art desk",
    "greet": "two friends hugging and waving at the front door of a house, warm welcome",
    "pause": "a girl pausing her homework with a hand raised in a pause gesture, snack on the table",
    "priest": "a kind priest in a church with stained glass windows, clerical collar, warm light",
    "bottom": "the bottom of a clear blue swimming pool seen underwater, pool floor, ladder, light",
    "company": "a small software company office with people working at computers, modern, teamwork",
    "line": "a very long line of people waiting outside a building, wrapping around the corner",
    "strange": "people wearing strange colorful masks and weird costumes at a party, surprising, funny",
    "wait": "a woman waiting for an airplane at an airport gate with a suitcase, looking out the window",
    "barrier": "the Great Wall of China stretching across mountains, ancient stone barrier, no people",
    "pour": "milk being poured from a carton into a glass cup, white splash, breakfast table, close-up",
    "bucket_": "a child filling a round bucket with water from a tap, full bucket, splash",
    "repair": "a man repairing a flat car tire on the roadside, jack and wrench, spare tire",
    "rob": "a thief running away with a stolen bag, shocked victim, police chasing, city street",
    "slip": "a man slipping on a wet floor near a banana peel, falling backward, motion lines",
    "yard": "two girls jumping rope in a green yard outside a house, sunny day, playful",
    "crowd": "a large crowd of people waving at a camera, packed street, colorful clothes, joyful",
    "hotel": "a family with suitcases at a cozy hotel reception, bellhop, warm lobby",
    "market": "a busy outdoor market with vegetable stalls, people buying and selling fresh vegetables",
    "shop": "a man shopping for groceries at a supermarket with a basket of vegetables, aisle",
    "station": "a man waiting at a train station platform with a suitcase, train arriving",
    "bend": "a boy bending over to pick up a paper from the ground, curved back, park",
    "disabled": "a smiling man in a wheelchair moving up a ramp, independent everyday life",
    "large": "a huge eagle with spread wings perched on a branch, very big, close-up, majestic",
    "crash": "a car crashing into a tree with smoke rising, dented bumper, broken headlight, no people",
    "shut": "a hand shutting a door tightly on a cold winter day, cozy warm room inside",
    "surf": "a surfer riding a big ocean wave with a surfboard, sunny beach, splash",
    "expose": "a man opening his jacket to show a superhero costume underneath, surprised smile",
    "preserve": "a father applying protective paint to a wooden house wall with a brush, caring for home",
    "resemble": "a baby looking exactly like his father, side by side, same face, family resemblance",
    "twin": "identical twin girls standing side by side, same clothes, same faces, holding hands",
    "bare": "a boy walking barefoot on green grass, bare feet, shoes in hand, park",
    "net": "a boy catching butterflies with a net in a meadow, colorful butterflies, net raised",
    "whisper": "two children whispering to each other in a library, finger to lips, quiet books",
    "laundry_": "a man folding clean laundry and putting dirty clothes in a basket, laundry room",
    "pursue": "a mother chasing her young child down a green hill, playful, running after him",
    "swing": "a boy swinging a golf club powerfully, golf ball flying, golf course, follow-through",
    "priest_": "a kind priest standing in a church, stained glass windows, clerical collar",
}

# Curated replacements for the final straggler words, written after inspecting
# the VLM's rejection reasons so each scene is literal, single-subject and free
# of context that made the grader read the picture as merely symbolic.
FIX_SCENES: dict[str, str] = {
    "lung": "a medical anatomy illustration of a pair of healthy pink human lungs with the trachea, front view, clear detailed organ, white background",
    "row": "a neat straight row of five identical red wooden chairs standing side by side on a white floor, evenly spaced line, front view",
    "dictionary": "a student in a library looking up a word in a huge thick dictionary on a wooden stand, magnifying glass, colorful index tabs, no letters",
    "bet": "two friends at a wooden table placing coins on a card game, one pushing a pile of plain coins forward to bet, excited, close-up, no numbers",
    "grain": "a close-up handful of golden wheat grains and white rice grains spilling from a small burlap sack onto a wooden table, food crop seeds",
    "barrier": "a red and white striped wooden road barrier blocking a dirt path, striped crossbar on two posts, sunny day, close-up",
    "astronaut": "a single astronaut in a white spacesuit with a round helmet floating weightless inside a bright space station cabin, full body, clear visor",
    "flag": "a bright red rectangular cloth flag flapping on a tall wooden flagpole in a schoolyard, fabric ripples and rope visible, blue sky, close-up",
    "star": "a realistic clear night sky filled with hundreds of tiny twinkling white stars above dark mountain silhouettes, one brightest star shining, deep blue",
    "twin": "two identical twin babies in matching outfits, side by side, each in a small wooden cradle, exactly two cradles and two babies",
    "tobacco": "a close-up of a green tobacco plant with large broad oval leaves growing in a sunny farm field, healthy crop, no smoke",
    "stain": "a close-up of a fresh purple grape juice stain spread on a white tablecloth, messy spilled drink mark, no letters",
    "pale": "a close-up portrait of a sick pale child with very pale white face and pale lips, washed-out skin, sitting in bed",
    "thick": "a close-up of a very thick closed hardcover book next to a thin book, thick spine and many pages, comparison on a wooden table",
    "tiny": "a close-up macro photo of a tiny red ladybug sitting on a human fingertip, very small insect, soft light",
    "spectrum": "a vivid rainbow arc showing seven clear colors from red to violet across a blue sky after rain, full color spectrum, bright",
    "raw": "a fresh raw red meat steak and a piece of raw chicken breast on a white cutting board, uncooked meat, clearly raw, kitchen",
}
FIX_ALT: dict[str, str] = {
    "lung": "two healthy pink human lungs, respiratory organ anatomy model on a stand, clear white background, simple",
    "row": "a row of five identical blue school chairs lined up in a straight line against a white wall, evenly spaced",
    "dictionary": "a very thick reference book with thin pages and many colored index tabs on the edge, lying open on a desk, close-up, no writing",
    "bet": "two friends betting on a coin toss, one holding a coin and pushing chips forward, wooden table, close-up, no text",
    "grain": "golden wheat kernels and rice grains in two small wooden bowls on a table, close-up of food grains, seeds",
    "barrier": "a red and white striped roadblock gate across a path, solid wooden barrier, no people, daytime",
    "astronaut": "an astronaut in a white spacesuit standing full body on a gray moon surface, round helmet, clear visor, no flag",
    "flag": "a bright red flag on a flagpole waving in the wind in a green park, close-up, fabric and rope visible",
    "star": "a dark blue night sky with many bright twinkling stars and the Milky Way galaxy, realistic, sparkling, one prominent bright star",
    "twin": "2 newborn babies in two separate cribs side by side, matching pink blankets, hospital nursery, only 2 babies",
    "tobacco": "a tobacco plant with large green leaves in a field, close-up, single plant, sunny",
    "stain": "a brown coffee stain splashed on a white shirt collar, close-up, dirty mark on fabric, hand rubbing it",
    "pale": "a pale girl with a white face sitting by a window, washed-out pale skin, light clothing, soft light",
    "thick": "a very thick wooden plank seen from the end, thick solid cross-section of timber, close-up, stacked logs",
    "tiny": "a tiny baby mouse standing beside a large apple, size comparison, close-up, clear",
    "spectrum": "a glass prism splitting a beam of light into a rainbow spectrum on a white table, seven colors, bright",
    "raw": "raw uncooked red fish fillets and raw vegetables on a cutting board, clearly uncooked natural food",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


class _GpuMutex:
    """Cross-process GPU mutex so parallel agents never load two models at once.

    Windows releases the named mutex automatically if a holder is killed, so a
    timed-out/stuck builder cannot deadlock the other workers.
    """

    def __init__(self, name: str = "Local\\EEW4000_BOOK2_GPU_LOCK") -> None:
        self.name = name
        self.handle = None
        self.label = ""

    def _ensure(self) -> None:
        if self.handle or os.name != "nt":
            return
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        k32.CreateMutexW.restype = ctypes.c_void_p
        k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k32.WaitForSingleObject.restype = ctypes.c_uint32
        k32.ReleaseMutex.argtypes = [ctypes.c_void_p]
        k32.ReleaseMutex.restype = ctypes.c_bool
        self._k32 = k32
        self.handle = k32.CreateMutexW(None, False, self.name)

    def __enter__(self) -> "_GpuMutex":
        self._ensure()
        if os.name == "nt" and self.handle:
            t0 = time.time()
            last_note = 0.0
            while True:
                rc = self._k32.WaitForSingleObject(self.handle, 5000)
                if rc in (0x00000000, 0x00000080):  # WAIT_OBJECT_0 / WAIT_ABANDONED
                    break
                waited = time.time() - t0
                if waited - last_note >= 15.0:
                    log(f"waiting for GPU lock ({waited:.0f}s)...")
                    last_note = waited
            waited = time.time() - t0
            if waited >= 1.0:
                log(f"GPU lock acquired after waiting {waited:.1f}s")
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if os.name == "nt" and self.handle:
            try:
                self._k32.ReleaseMutex(self.handle)
            except Exception:
                pass


GPU_MUTEX = _GpuMutex()


def gpu_lock() -> _GpuMutex:
    return GPU_MUTEX


def load_vocab() -> list[dict]:
    data = json.loads(VOCAB_PATH.read_text(encoding="utf-8"))
    return list(data["words"])


def image_rel(word_id: str) -> str:
    return f"scenes/eew4000-book2-new/{word_id}.jpg"


def image_path(word_id: str) -> Path:
    return OUT_DIR / f"{word_id}.jpg"


def seed_for(word_id: str, attempt: int, force_count: int) -> int:
    raw = f"{word_id}|attempt={attempt}|force={force_count}".encode("utf-8")
    return int(hashlib.sha256(raw).hexdigest()[:8], 16) & 0x7FFFFFFF


def trim_scene(scene: str, budget: int) -> str:
    words = scene.split()
    if len(words) <= budget:
        return scene
    cut = " ".join(words[:budget]).rstrip(",;:")
    if "," in cut:
        cut = cut[: cut.rfind(",")]
    return cut


def build_prompt(item: dict, attempt: int, prev_qa: dict | None = None) -> str:
    word = str(item["word"]).lower()
    scene = FIX_SCENES.get(word) or SCENES.get(word)
    if not scene:
        raise KeyError(f"missing curated scene for {word!r}")
    body = scene

    if attempt >= 2 and prev_qa:
        verdict = prev_qa.get("verdictEn") or ""
        alt = FIX_ALT.get(word) or FIX_SCENES.get(word) or ALT_SCENES.get(word)
        concrete = word not in SYMBOLIC_OK
        if prev_qa.get("textIssue"):
            body = scene + ", plain blank surfaces with no writing, no letters, no numbers, no signs"
        elif alt and (concrete or prev_qa.get("contentIssue") or verdict == "unclear"):
            body = alt
        elif prev_qa.get("contentIssue") or verdict == "unclear":
            body = f"a simple clear scene literally showing {word}: {scene}"
        elif verdict == "symbolic":
            body = alt if alt else f"a clear literal scene clearly showing the meaning of {word}: {scene}"
    if attempt >= 3:
        alt = FIX_ALT.get(word) or FIX_SCENES.get(word) or ALT_SCENES.get(word)
        if alt:
            body = alt

    # Avoid prompt bloat: keep total whitespace words under MAX_WORDS.
    fixed = len(STYLE_PREFIX.split()) + len(STYLE_SUFFIX.split()) + 2
    budget = max(12, MAX_WORDS - fixed)
    body = trim_scene(body, budget)
    prompt = f"{STYLE_PREFIX}: {body}. {STYLE_SUFFIX}"
    return prompt


# ---------------------------------------------------------------------------
# Audit persistence
# ---------------------------------------------------------------------------
def empty_audit() -> dict:
    return {
        "series": "4000",
        "book": 2,
        "imageVersion": "new",
        "model": SDXL_MODEL,
        "vlm": VLM_MODEL.name,
        "width": WIDTH,
        "height": HEIGHT,
        "updatedAt": now_iso(),
        "summary": {},
        "words": {},
    }


def _merge_main_accepted(data: dict) -> tuple[dict, bool]:
    """For shard audit files, import words already accepted in the main audit."""
    main_path = ROOT / "output" / "eew4000-book2-new-audit.json"
    if AUDIT_PATH.resolve() == main_path.resolve() or not main_path.exists():
        return data, False
    try:
        main_data = json.loads(main_path.read_text(encoding="utf-8"))
    except Exception:
        return data, False
    main_words = main_data.get("words") if isinstance(main_data, dict) else None
    if not isinstance(main_words, dict):
        return data, False
    words = data.setdefault("words", {})
    changed = False
    for wid, ment in main_words.items():
        if not isinstance(ment, dict) or not ment.get("accepted"):
            continue
        lent = words.get(wid)
        if not isinstance(lent, dict) or not lent.get("accepted"):
            words[wid] = ment
            changed = True
        else:
            # Both accepted: keep the one with fewer attempts (better QA path).
            if len(ment.get("attempts") or []) < len(lent.get("attempts") or []):
                words[wid] = ment
                changed = True
    if changed:
        data["updatedAt"] = now_iso()
        try:
            tmp = AUDIT_PATH.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, AUDIT_PATH)
        except Exception as exc:  # noqa: BLE001
            log(f"WARN could not persist merged audit ({exc})")
    return data, changed


def load_audit() -> dict:
    if AUDIT_PATH.exists():
        try:
            data = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("words"), dict):
                data, _ = _merge_main_accepted(data)
                return data
        except Exception as exc:  # noqa: BLE001
            log(f"WARN could not read audit ({exc}); starting fresh")
    return empty_audit()


def compute_summary(audit: dict, vocab: list[dict]) -> dict:
    words = audit.get("words", {})
    accepted = 0
    obvious = 0
    symbolic = 0
    first_try = 0
    retried = 0
    total_attempts = 0
    weak_symbolic = []
    unaccepted = []
    per_unit: dict[str, dict] = {}
    for item in vocab:
        wid = item["id"]
        ent = words.get(wid)
        if not ent:
            continue
        total_attempts += len(ent.get("attempts") or [])
        if ent.get("accepted"):
            accepted += 1
            verdict = ent.get("finalVerdict") or ""
            if verdict == "象征":
                symbolic += 1
                weak_symbolic.append(
                    {
                        "id": wid,
                        "word": item["word"],
                        "unit": item["unit"],
                        "acceptedAttempt": ent.get("acceptedAttempt"),
                        "reason": ent.get("finalReason", ""),
                    }
                )
            else:
                obvious += 1
            if ent.get("acceptedAttempt") == 1:
                first_try += 1
            else:
                retried += 1
        else:
            if ent.get("attempts"):
                unaccepted.append(
                    {
                        "id": wid,
                        "word": item["word"],
                        "unit": item["unit"],
                        "attempts": len(ent.get("attempts") or []),
                        "verdict": ent.get("finalVerdict", ""),
                        "reason": ent.get("finalReason", ""),
                    }
                )
        u = str(item["unit"])
        pu = per_unit.setdefault(u, {"total": 0, "accepted": 0, "firstTry": 0, "symbolic": 0})
        pu["total"] += 1
        if ent.get("accepted"):
            pu["accepted"] += 1
            if ent.get("acceptedAttempt") == 1:
                pu["firstTry"] += 1
            if ent.get("finalVerdict") == "象征":
                pu["symbolic"] += 1
    return {
        "total": len(vocab),
        "accepted": accepted,
        "unaccepted": len(vocab) - accepted,
        "obvious": obvious,
        "symbolic": symbolic,
        "firstTryAccepted": first_try,
        "retriedAccepted": retried,
        "totalAttempts": total_attempts,
        "weakSymbolic": weak_symbolic,
        "unacceptedList": unaccepted[:80],
        "perUnit": per_unit,
        "updatedAt": now_iso(),
    }


def save_audit(audit: dict, vocab: list[dict]) -> None:
    audit["updatedAt"] = now_iso()
    audit["summary"] = compute_summary(audit, vocab)
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = AUDIT_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, AUDIT_PATH)


def ensure_entry(audit: dict, item: dict) -> dict:
    wid = item["id"]
    ent = audit["words"].get(wid)
    if not ent:
        ent = {
            "id": wid,
            "unit": item["unit"],
            "part": item["part"],
            "word": item["word"],
            "pos": item.get("pos", ""),
            "zh": item.get("zh", ""),
            "description": item.get("description", ""),
            "example": item.get("example", ""),
            "image": image_rel(wid),
            "attempts": [],
            "accepted": False,
            "finalVerdict": "",
            "finalVerdictEn": "",
            "finalReason": "",
            "acceptedAttempt": None,
            "acceptedAs": "",
            "forceCount": 0,
        }
        audit["words"][wid] = ent
    ent.setdefault("forceCount", 0)
    ent.setdefault("attempts", [])
    return ent


# ---------------------------------------------------------------------------
# SDXL-turbo generation
# ---------------------------------------------------------------------------
def load_sdxl():
    import torch
    from diffusers import AutoPipelineForText2Image

    t0 = time.time()
    dtype = torch.float16 if torch.cuda.is_available() else torch.float32
    pipe = AutoPipelineForText2Image.from_pretrained(
        SDXL_MODEL,
        torch_dtype=dtype,
        variant="fp16" if dtype == torch.float16 else None,
        local_files_only=True,
    )
    device = "cuda" if torch.cuda.is_available() else "cpu"
    pipe.to(device)
    pipe.set_progress_bar_config(disable=True)
    log(f"SDXL-turbo ready on {device} in {time.time() - t0:.1f}s")
    return pipe, device


def unload_sdxl(pipe=None, device: str = "cuda") -> None:
    import torch

    try:
        if pipe is not None:
            pipe.to("cpu")
    except Exception:
        pass
    del pipe
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        try:
            torch.cuda.ipc_collect()
        except Exception:
            pass


def generate_image(pipe, device: str, prompt: str, seed: int, dest: Path) -> None:
    import torch
    from PIL import Image

    dest.parent.mkdir(parents=True, exist_ok=True)
    # NOTE: CPU generator is intentional. On this Windows/CUDA setup a
    # torch.Generator(device="cuda") hangs on the second pipeline call, while a
    # CPU generator is ~1s/image and diffusers moves the noise to the GPU.
    generator = torch.Generator(device="cpu").manual_seed(int(seed))
    with torch.inference_mode():
        image = pipe(
            prompt=prompt,
            num_inference_steps=4,
            guidance_scale=0.0,
            width=WIDTH,
            height=HEIGHT,
            generator=generator,
        ).images[0]
    image = image.convert("RGB")
    if image.size != (WIDTH, HEIGHT):
        image = image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    tmp = dest.with_suffix(".jpg.tmp")
    image.save(tmp, "JPEG", quality=JPEG_QUALITY, optimize=True)
    os.replace(tmp, dest)


# ---------------------------------------------------------------------------
# Qwen2.5-VL QA
# ---------------------------------------------------------------------------
QA_PROMPT = """请仔细看这张英语词汇教材配图（整张图），如实回答，不要脑补。

目标单词：{word}（{pos}，{zh}）
英文释义：{description}
例句：{example}

只输出下面四行，不要序号、不要多余内容：
画面：用不超过40字写图中实际画的主体和动作；若图中有乱码文字、字母、数字或水印也请一并如实写出
对应：只选一个词：明显 / 象征 / 看不出
文字：只选一个词：无 / 有
适龄：只选一个词：正常 / 错误

对应判断：明显=一眼就能看出是这个单词的意思，主体准确；象征=画面用具体情境或比喻间接表达词义；看不出=画错、无关、主体不清或太乱。"""


def load_vlm():
    import torch
    from transformers import AutoProcessor

    try:
        from transformers import Qwen2_5_VLForConditionalGeneration as ModelCls
    except Exception:
        from transformers import AutoModelForImageTextToText as ModelCls

    t0 = time.time()
    processor = AutoProcessor.from_pretrained(
        str(VLM_MODEL), min_pixels=256 * 28 * 28, max_pixels=1024 * 1024, local_files_only=True
    )
    if hasattr(processor, "tokenizer") and processor.tokenizer is not None:
        processor.tokenizer.padding_side = "left"
    model = ModelCls.from_pretrained(
        str(VLM_MODEL), torch_dtype=torch.bfloat16, device_map="cuda:0", local_files_only=True
    )
    model.eval()
    log(f"Qwen2.5-VL-3B ready in {time.time() - t0:.1f}s")
    return model, processor, torch


def unload_vlm(model=None, processor=None) -> None:
    import torch

    del model
    del processor
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        try:
            torch.cuda.ipc_collect()
        except Exception:
            pass


def zh_for_prompt(item: dict) -> str:
    zh_full = (item.get("zhFull") or "").strip()
    if zh_full:
        return zh_full
    senses = item.get("zhSenses") or []
    if senses:
        return str(senses[0])
    return (item.get("zh") or "").strip()


def qa_prompt_for(item: dict) -> str:
    return QA_PROMPT.format(
        word=item["word"],
        pos=item.get("pos", ""),
        zh=zh_for_prompt(item),
        description=(item.get("description") or "").strip(),
        example=(item.get("example") or "").strip(),
    )


ECHO_MARKERS = ("只输出下面四行", "用不超过40字写图中实际画的主体", "若图中有乱码文字", "只选一个词")


def looks_like_prompt_echo(raw: str) -> bool:
    text = raw or ""
    if not text.strip():
        return True
    if any(m in text for m in ECHO_MARKERS):
        return True
    return text.count("画面") >= 2


def parse_qa(text: str) -> dict:
    raw = (text or "").strip()
    if looks_like_prompt_echo(raw):
        return {
            "verdict": "看不出",
            "verdictEn": "unclear",
            "textIssue": False,
            "contentIssue": False,
            "picture": "QA回显提示词",
            "reason": "QA回显提示词",
            "correspondLine": "",
            "textLine": "",
            "ageLine": "",
            "raw": raw,
            "echo": True,
        }
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]

    def grab(label: str) -> str:
        for ln in lines:
            m = re.match(rf"^\s*{label}\s*[：:]\s*(.*)$", ln)
            if m:
                return m.group(1).strip()
        return ""

    pic = grab("画面")
    corr = grab("对应")
    text_line = grab("文字")
    age_line = grab("适龄")

    verdict_cn = ""
    if corr:
        # Prefer explicit verdict tokens in order of reliability.
        if re.search(r"看不出", corr):
            verdict_cn = "看不出"
        elif re.search(r"象征", corr) and not re.search(r"^明显|只选一个词[：:]明显$", corr):
            verdict_cn = "象征"
        elif re.search(r"明显", corr):
            verdict_cn = "明显"
    if not verdict_cn:
        if "看不出" in raw:
            verdict_cn = "看不出"
        elif "象征" in raw:
            verdict_cn = "象征"
        elif "明显" in raw:
            verdict_cn = "明显"
        else:
            verdict_cn = "看不出"

    text_issue = False
    if text_line:
        # Any "有" before "无" (e.g. "有，左上角乱码") -> issue.
        if re.search(r"有", text_line) and not re.search(r"^无", text_line) and not re.search(r"没有|无明显|无乱码|不含|未发现", text_line):
            text_issue = True
        elif re.search(r"^无", text_line) or re.search(r"没有|无乱码|无明显|不含|未发现", text_line):
            text_issue = False
        elif "有" in text_line:
            text_issue = True
    else:
        # Fallback on raw response, avoiding negated mentions.
        stripped = re.sub(r"没有?[^，。;\n]{0,8}(文字|字母|数字|水印|乱码)", "", raw)
        if re.search(r"乱码|水印|(?:^|[^无没])(?:有|出现)(?:明显)?(?:文字|字母|数字)", stripped):
            text_issue = True

    content_issue = False
    if age_line:
        if re.search(r"错误|不正常|不适合|无关", age_line):
            content_issue = True
    else:
        if re.search(r"适龄[：:][^正常\n]{0,6}(错误|不正常|不适合)", raw):
            content_issue = True

    verdict_en = {"明显": "obvious", "象征": "symbolic", "看不出": "unclear"}.get(verdict_cn, "unclear")
    reason = pic or raw.replace("\n", " ")[:160]
    return {
        "verdict": verdict_cn,
        "verdictEn": verdict_en,
        "textIssue": bool(text_issue),
        "contentIssue": bool(content_issue),
        "picture": pic,
        "reason": reason,
        "correspondLine": corr,
        "textLine": text_line,
        "ageLine": age_line,
        "raw": raw,
    }


def parse_qa_retry(text: str) -> dict:
    """Fallback when strict line parsing found neither 对应 nor verdict keywords."""
    raw = (text or "").strip()
    m = re.search(r"(明显|象征|看不出)", raw)
    verdict_cn = m.group(1) if m else "看不出"
    return {
        "verdict": verdict_cn,
        "verdictEn": {"明显": "obvious", "象征": "symbolic", "看不出": "unclear"}[verdict_cn],
        "textIssue": bool(re.search(r"乱码|字母|水印", raw) and not re.search(r"没有?[^，。;\n]{0,8}(文字|字母|数字|水印|乱码)", raw)),
        "contentIssue": "错误" in raw,
        "picture": raw.replace("\n", " ")[:160],
        "reason": raw.replace("\n", " ")[:160],
        "correspondLine": "",
        "textLine": "",
        "ageLine": "",
        "raw": raw,
    }


def run_vlm_batch(model, processor, torch, batch: list[tuple[dict, Path]], max_new: int) -> list[str]:
    from PIL import Image

    images = []
    texts = []
    for item, path in batch:
        images.append(Image.open(path).convert("RGB"))
        prompt = qa_prompt_for(item)
        messages = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": prompt}]}]
        texts.append(processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True))
    inputs = processor(text=texts, images=images, padding=True, return_tensors="pt")
    inputs = {k: (v.to("cuda:0") if hasattr(v, "to") else v) for k, v in inputs.items()}
    with torch.inference_mode():
        out = model.generate(**inputs, max_new_tokens=max_new, do_sample=False)
    in_len = inputs["input_ids"].shape[1]
    return [t.strip() for t in processor.batch_decode(out[:, in_len:], skip_special_tokens=True)]


def run_vlm_single(model, processor, torch, item: dict, path: Path, max_new: int) -> str:
    return run_vlm_batch(model, processor, torch, [(item, path)], max_new)[0]


QA_PROMPT_SIMPLE = """这是一张英语单词配图。单词：{word}（{zh}），意思：{description}。
看图后用中文简短回答两行：
图里画了什么
对应：明显 或 象征 或 看不出（是否清楚表达这个单词的意思；图中是否有乱码文字或错误内容也请指出）"""


def run_vlm_simple(model, processor, torch, item: dict, path: Path, max_new: int) -> str:
    from PIL import Image

    prompt = QA_PROMPT_SIMPLE.format(
        word=item["word"], zh=zh_for_prompt(item), description=(item.get("description") or "").strip()
    )
    image = Image.open(path).convert("RGB")
    messages = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": prompt}]}]
    text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = processor(text=[text], images=[image], padding=True, return_tensors="pt")
    inputs = {k: (v.to("cuda:0") if hasattr(v, "to") else v) for k, v in inputs.items()}
    with torch.inference_mode():
        out = model.generate(**inputs, max_new_tokens=max_new, do_sample=False)
    in_len = inputs["input_ids"].shape[1]
    return processor.batch_decode(out[:, in_len:], skip_special_tokens=True)[0].strip()


def parse_qa_simple(text: str, item: dict) -> dict:
    raw = (text or "").strip()
    if "对应" in raw:
        tail = raw.split("对应", 1)[1]
    else:
        tail = raw
    verdict_cn = "看不出"
    for token in ("明显", "象征", "看不出"):
        if token in tail:
            verdict_cn = token
            break
    else:
        for token in ("明显", "象征", "看不出"):
            if token in raw:
                verdict_cn = token
                break
    stripped = re.sub(r"没有?[^，。;\n]{0,12}(文字|字母|数字|水印|乱码)", "", raw)
    text_issue = bool(re.search(r"乱码|水印|(?:有|出现|存在)[^\n，。;]{0,6}(?:文字|字母|数字)", stripped))
    neg_clean = re.sub(r"没有?[^。;\n]{0,14}(错误内容|内容错误|不适龄|不适合|不雅|暴力血腥|错误)", "", raw)
    content_issue = bool(re.search(r"错误内容|内容错误|不适龄|不适合儿童|不雅|暴力血腥", neg_clean))
    first = raw.splitlines()[0].strip() if raw.splitlines() else raw[:120]
    return {
        "verdict": verdict_cn,
        "verdictEn": {"明显": "obvious", "象征": "symbolic", "看不出": "unclear"}[verdict_cn],
        "textIssue": text_issue,
        "contentIssue": content_issue,
        "picture": first[:160],
        "reason": first[:160],
        "correspondLine": tail.strip()[:120],
        "textLine": "",
        "ageLine": "",
        "raw": raw,
        "simple": True,
    }


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
def select_items(vocab: list[dict], units: list[int] | None) -> list[dict]:
    if not units:
        return vocab
    unit_set = {int(u) for u in units}
    return [w for w in vocab if int(w["unit"]) in unit_set]


def is_usable_image(path: Path) -> bool:
    if not path.exists() or path.stat().st_size < 1000:
        return False
    try:
        from PIL import Image

        with Image.open(path) as im:
            im.verify()
        return True
    except Exception:
        return False


def apply_resets(audit: dict, items: list[dict], force: bool, retry_failed: bool) -> int:
    count = 0
    for item in items:
        ent = ensure_entry(audit, item)
        if force:
            ent["forceCount"] = int(ent.get("forceCount", 0)) + 1
            ent["attempts"] = []
            ent["accepted"] = False
            ent["finalVerdict"] = ""
            ent["finalVerdictEn"] = ""
            ent["finalReason"] = ""
            ent["acceptedAttempt"] = None
            ent["acceptedAs"] = ""
            p = image_path(item["id"])
            if p.exists():
                p.unlink()
            count += 1
        elif retry_failed:
            if not ent.get("accepted") and ent.get("attempts"):
                ent["forceCount"] = int(ent.get("forceCount", 0)) + 1
                ent["attempts"] = []
                ent["finalVerdict"] = ""
                ent["finalVerdictEn"] = ""
                ent["finalReason"] = ""
                ent["acceptedAttempt"] = None
                ent["acceptedAs"] = ""
                count += 1
    return count


def needs_generation(ent: dict, max_attempts: int) -> bool:
    if ent.get("accepted"):
        return False
    attempts = ent.get("attempts") or []
    if len(attempts) >= max_attempts:
        return False
    if attempts and not attempts[-1].get("qa"):
        return False  # pending QA first
    return True


def pending_qa_items(entries: list[tuple[dict, dict]]) -> list[tuple[dict, dict, dict]]:
    out = []
    for item, ent in entries:
        if ent.get("accepted"):
            continue
        attempts = ent.get("attempts") or []
        if not attempts:
            continue
        last = attempts[-1]
        if not last.get("qa"):
            out.append((item, ent, last))
    return out


def audit_entry_acceptance(item: dict, qa: dict) -> tuple[bool, str]:
    word = str(item["word"]).lower()
    if qa.get("textIssue") or qa.get("contentIssue"):
        return False, ""
    verdict = qa.get("verdictEn")
    if verdict == "obvious":
        return True, "明显"
    if verdict == "symbolic" and word in SYMBOLIC_OK:
        return True, "象征"
    return False, ""


def write_catalog(vocab: list[dict], audit: dict, strict: bool = True) -> bool:
    missing = []
    for item in vocab:
        ent = audit.get("words", {}).get(item["id"]) or {}
        if not ent.get("accepted") or not is_usable_image(image_path(item["id"])):
            missing.append(item["word"])
    if missing:
        log(f"catalog NOT written: {len(missing)} words not accepted yet (e.g. {', '.join(missing[:12])})")
        return False
    scenes = []
    for item in vocab:
        wid = item["id"]
        scenes.append(
            {
                "id": f"nw_{wid}",
                "title": f"Unit {item['unit']} · {item['word']}",
                "units": [int(item["unit"])],
                "image": image_rel(wid),
                "words": [item["word"]],
                "boxes": {},
            }
        )
    catalog = {
        "series": "4000",
        "book": 2,
        "imageVersion": "new",
        "title": "4000 Essential English Words 2",
        "width": WIDTH,
        "height": HEIGHT,
        "count": len(scenes),
        "scenes": scenes,
    }
    tmp = CATALOG_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, CATALOG_PATH)
    log(f"catalog written: {CATALOG_PATH} ({len(scenes)} scenes)")
    return True


def print_summary(audit: dict, vocab: list[dict]) -> None:
    s = compute_summary(audit, vocab)
    brief = {k: s[k] for k in ("total", "accepted", "unaccepted", "obvious", "symbolic", "firstTryAccepted", "retriedAccepted", "totalAttempts")}
    log("SUMMARY " + json.dumps(brief, ensure_ascii=False))
    if s["unacceptedList"]:
        log("UNACCEPTED " + json.dumps(s["unacceptedList"][:15], ensure_ascii=False))


def run(args: argparse.Namespace) -> int:
    vocab = load_vocab()
    words_by_id = {w["id"]: w for w in vocab}
    missing_scenes = [w["word"] for w in vocab if w["word"].lower() not in SCENES]
    if missing_scenes:
        log(f"ERROR missing curated scenes for {len(missing_scenes)} words: {missing_scenes[:20]}")
        return 2

    audit = load_audit()
    for item in vocab:
        ensure_entry(audit, item)
    selected = select_items(vocab, args.unit)

    if args.write_catalog and not args.generate_any:
        ok = write_catalog(vocab, audit, strict=True)
        print_summary(audit, vocab)
        if args.verify:
            rc = verify_all(vocab, audit)
            return rc if rc != 0 else (0 if ok else 3)
        return 0 if ok else 3

    if args.force or args.retry_failed:
        n = apply_resets(audit, selected, args.force, args.retry_failed)
        save_audit(audit, vocab)
        log(f"reset {n} word(s) ({'force' if args.force else 'retry-failed'})")

    # Determine run scope: words not yet accepted (or all selected when --qa-only).
    candidates: list[dict] = []
    for item in selected:
        ent = audit["words"][item["id"]]
        if args.qa_only:
            if (ent.get("attempts") or []) and not ent.get("accepted"):
                if any(not a.get("qa") for a in ent["attempts"][-2:]) or args.reaudit:
                    candidates.append(item)
            elif args.reaudit and ent.get("attempts"):
                candidates.append(item)
        else:
            if needs_generation(ent, args.max_attempts) or pending_qa_items([(item, ent)]):
                candidates.append(item)
            elif args.reaudit and (ent.get("attempts") or []):
                candidates.append(item)
    if args.limit is not None:
        candidates = candidates[: max(0, int(args.limit))]
    log(f"selected units={args.unit or 'all'} candidates={len(candidates)} qa_only={args.qa_only} max_attempts={args.max_attempts}")
    if not candidates:
        print_summary(audit, vocab)
        if all(audit["words"][w["id"]].get("accepted") for w in vocab):
            write_catalog(vocab, audit, strict=False)
        return 0

    # Optional re-audit: clear qa on last attempt for selected candidates.
    if args.reaudit:
        cleared = 0
        for item in candidates:
            ent = audit["words"][item["id"]]
            attempts = ent.get("attempts") or []
            if attempts and attempts[-1].get("qa"):
                attempts[-1]["qa"] = None
                ent["accepted"] = False
                cleared += 1
        save_audit(audit, vocab)
        log(f"reaudit cleared {cleared} qa result(s)")

    t_start = time.time()
    sd_generated = 0
    qa_done = 0

    max_rounds = 1 if args.qa_only else args.max_attempts + 1
    for round_idx in range(1, max_rounds + 1):
        entries = []
        for item in candidates:
            ent = audit["words"][item["id"]]
            if args.reaudit and not ent.get("accepted"):
                entries.append((item, ent))
            elif not ent.get("accepted"):
                entries.append((item, ent))
        if not entries:
            break

        # ---------------- generation phase ----------------
        if not args.qa_only:
            to_gen = [(item, ent) for item, ent in entries if needs_generation(ent, args.max_attempts)]
            # Only generate for words whose last attempt has qa (or no attempts), and not pending QA.
            to_gen = [
                (item, ent)
                for item, ent in to_gen
                if not (ent.get("attempts") and not ent["attempts"][-1].get("qa"))
            ]
            if to_gen:
                with gpu_lock():
                    pipe, device = load_sdxl()
                    try:
                        for idx, (item, ent) in enumerate(to_gen, 1):
                            attempts = ent["attempts"]
                            attempt_no = len(attempts) + 1
                            prev_qa = attempts[-1].get("qa") if attempts else None
                            prompt = build_prompt(item, attempt_no, prev_qa)
                            seed = seed_for(item["id"], attempt_no, int(ent.get("forceCount", 0)))
                            dest = image_path(item["id"])
                            t0 = time.time()
                            try:
                                generate_image(pipe, device, prompt, seed, dest)
                            except torch_out_of_memory_error() as exc:  # type: ignore[misc]
                                log(f"WARN CUDA OOM generating {item['word']}: {exc}; clearing cache and retrying once")
                                import torch

                                torch.cuda.empty_cache()
                                generate_image(pipe, device, prompt, seed, dest)
                            attempt = {
                                "attempt": attempt_no,
                                "prompt": prompt,
                                "seed": int(seed),
                                "image": image_rel(item["id"]),
                                "generatedAt": now_iso(),
                                "qa": None,
                            }
                            attempts.append(attempt)
                            ent["accepted"] = False
                            ent["finalVerdict"] = ""
                            ent["finalVerdictEn"] = ""
                            ent["acceptedAttempt"] = None
                            ent["acceptedAs"] = ""
                            sd_generated += 1
                            save_audit(audit, vocab)
                            log(
                                f"GEN round{round_idx} {idx}/{len(to_gen)} u{item['unit']} {item['word']} "
                                f"attempt={attempt_no} seed={seed} {time.time() - t0:.1f}s"
                            )
                            if idx % 10 == 0:
                                import torch

                                torch.cuda.empty_cache()
                    finally:
                        unload_sdxl(pipe, device)
                        pipe = None

        # ---------------- QA phase ----------------
        qa_list = pending_qa_items(entries)
        if qa_list:
            GPU_MUTEX.__enter__()
            model = processor = None
            try:
                model, processor, torch = load_vlm()
                batch_size = max(1, int(args.batch))
                total = len(qa_list)
                for i in range(0, total, batch_size):
                    chunk = qa_list[i : i + batch_size]
                    payload = [(item, image_path(item["id"])) for item, _ent, _att in chunk]
                    try:
                        decoded = run_vlm_batch(model, processor, torch, payload, args.max_new)
                    except Exception as exc:  # noqa: BLE001
                        log(f"WARN batch QA failed ({exc}); falling back to single items")
                        import torch as _torch

                        _torch.cuda.empty_cache()
                        decoded = []
                        for item, path in payload:
                            try:
                                decoded.append(run_vlm_single(model, processor, torch, item, path, args.max_new))
                            except Exception as exc2:  # noqa: BLE001
                                log(f"WARN single QA failed for {item['word']}: {exc2}")
                                decoded.append("")
                    for (item, ent, attempt), text in zip(chunk, decoded):
                        qa = parse_qa(text)
                        if qa.get("echo") or (not qa.get("correspondLine") and not re.search(r"(明显|象征|看不出)", qa.get("raw", ""))):
                            # Retry the QA with a simpler prompt (no structured-echo format).
                            try:
                                simple_text = run_vlm_simple(model, processor, torch, item, image_path(item["id"]), args.max_new)
                            except Exception as exc_s:  # noqa: BLE001
                                log(f"WARN simple QA failed for {item['word']}: {exc_s}")
                                simple_text = ""
                            qa = parse_qa_simple(simple_text, item) if simple_text else parse_qa_retry(text)
                            if not simple_text:
                                qa["echo"] = True
                        qa["auditedAt"] = now_iso()
                        accepted, accepted_as = audit_entry_acceptance(item, qa)
                        qa["accepted"] = bool(accepted)
                        qa["acceptedAs"] = accepted_as
                        qa["word"] = item["word"]
                        attempt["qa"] = qa
                        if accepted:
                            ent["accepted"] = True
                            ent["acceptedAttempt"] = attempt["attempt"]
                            ent["acceptedAs"] = accepted_as
                            ent["finalVerdict"] = qa["verdict"]
                            ent["finalVerdictEn"] = qa["verdictEn"]
                            ent["finalReason"] = qa.get("reason", "")
                        else:
                            ent["accepted"] = False
                            ent["acceptedAttempt"] = None
                            ent["acceptedAs"] = ""
                            ent["finalVerdict"] = qa["verdict"]
                            ent["finalVerdictEn"] = qa["verdictEn"]
                            ent["finalReason"] = qa.get("reason", "")
                        qa_done += 1
                        save_audit(audit, vocab)
                        n_done = qa_done
                        el = time.time() - t_start
                        log(
                            f"QA {i + len([1 for _ in chunk])}/{total} u{item['unit']} {item['word']} "
                            f"att{attempt['attempt']} => {qa['verdict']} text={'有' if qa['textIssue'] else '无'} "
                            f"age={'错误' if qa['contentIssue'] else '正常'} accept={accepted}({accepted_as or '-'}) "
                            f"| {qa.get('picture', '')[:70]}"
                        )
                    if (i // batch_size) % 5 == 0:
                        try:
                            torch.cuda.empty_cache()
                        except Exception:
                            pass
            finally:
                unload_vlm(model, processor)
                model = processor = None
                GPU_MUTEX.__exit__(None, None, None)

        # Stop early if nobody can be improved further.
        remaining = [
            (item, ent)
            for item, ent in entries
            if not ent.get("accepted")
            and len(ent.get("attempts") or []) < args.max_attempts
        ]
        if args.qa_only:
            break
        if not remaining:
            log(f"round {round_idx} complete; no more attempts possible for current candidates")
            break
        log(f"round {round_idx} complete; {len(remaining)} word(s) need retry")

    save_audit(audit, vocab)
    print_summary(audit, vocab)
    all_done = all(audit["words"][w["id"]].get("accepted") for w in vocab)
    if all_done:
        write_catalog(vocab, audit, strict=True)
    elif args.write_catalog:
        write_catalog(vocab, audit, strict=True)  # logs why it was not written
    if args.verify:
        return verify_all(vocab, audit)
    log(f"run finished in {(time.time() - t_start) / 60:.1f} min; generated={sd_generated} qa={qa_done}")
    return 0


def torch_out_of_memory_error():
    import torch

    return torch.cuda.OutOfMemoryError if hasattr(torch.cuda, "OutOfMemoryError") else RuntimeError


def verify_all(vocab: list[dict], audit: dict) -> int:
    from PIL import Image

    errors = []
    missing = 0
    bad_size = 0
    for item in vocab:
        p = image_path(item["id"])
        if not p.exists():
            missing += 1
            errors.append(f"missing image {item['word']} ({p})")
            continue
        try:
            with Image.open(p) as im:
                if im.size != (WIDTH, HEIGHT):
                    bad_size += 1
                    errors.append(f"bad size {item['word']} {im.size}")
                im.verify()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"cannot open {item['word']}: {exc}")
    accepted = sum(1 for w in vocab if audit["words"][w["id"]].get("accepted"))
    log(f"VERIFY images missing={missing} badSize={bad_size} accepted={accepted}/{len(vocab)} errors={len(errors)}")
    if not CATALOG_PATH.exists():
        errors.append("catalog missing")
    else:
        try:
            cat = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
            if cat.get("count") != 600 or len(cat.get("scenes") or []) != 600:
                errors.append(f"catalog count/scenes mismatch: {cat.get('count')} / {len(cat.get('scenes') or [])}")
            words = [w for s in cat.get("scenes") or [] for w in s.get("words") or []]
            if sorted(w.lower() for w in words) != sorted(w["word"].lower() for w in vocab):
                errors.append("catalog words mismatch")
            for s in cat.get("scenes") or []:
                if "notes" in s:
                    errors.append(f"scene {s.get('id')} has notes")
                if not (ROOT / s["image"]).exists():
                    errors.append(f"catalog image missing: {s['image']}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"catalog invalid: {exc}")
    for e in errors[:25]:
        log("  ERROR " + e)
    return 0 if not errors else 4


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Build new per-word images for EEW4000 Book 2 with SDXL-turbo + Qwen2.5-VL QA.")
    ap.add_argument("--unit", type=int, nargs="+", default=None, help="only process unit(s), e.g. --unit 1 or --unit 1 2")
    ap.add_argument("--limit", type=int, default=None, help="max words to process in this run")
    ap.add_argument("--force", action="store_true", help="regenerate selected words from scratch (new seed)")
    ap.add_argument("--retry-failed", action="store_true", help="reset only selected unaccepted words after max attempts")
    ap.add_argument("--qa-only", action="store_true", help="only run VLM QA on existing images with pending QA; no generation")
    ap.add_argument("--reaudit", action="store_true", help="clear and redo QA on last attempt for selected words")
    ap.add_argument("--write-catalog", action="store_true", help="write catalog once all 600 accepted, then exit if no generation flags")
    ap.add_argument("--verify", action="store_true", help="verify images and catalog at end")
    ap.add_argument("--max-attempts", type=int, default=MAX_ATTEMPTS)
    ap.add_argument("--batch", type=int, default=DEFAULT_BATCH)
    ap.add_argument("--max-new", type=int, default=DEFAULT_MAX_NEW)
    ap.add_argument("--audit-file", default=None, help="use a separate audit JSON (for parallel shard workers)")
    args = ap.parse_args()
    args.generate_any = not (args.write_catalog and not any([args.unit, args.limit, args.force, args.qa_only, args.reaudit, args.retry_failed]))
    return args


def main() -> None:
    global AUDIT_PATH
    args = parse_args()
    if args.audit_file:
        AUDIT_PATH = Path(args.audit_file).resolve()
    sys.exit(run(args))


if __name__ == "__main__":
    main()
