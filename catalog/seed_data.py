"""
Seed data for the catalogue (EN-02): regions and the 35 starter species.

Source: Basera_Project_Context.md, section 9 ("illustrative starting set").
The botanical attributes are a reasonable starting set that the team should
check against a reliable source (for example Flora of Pakistan) before
presenting. Prices and stock are invented for the demo. Photos live in
catalog/seed_images/<image>.jpg.

Column meaning for SPECIES:
    image, common name, scientific name, regions, light, water, soil,
    setting, invasive, price (Rs), stock, ecological role, description
"""

REGIONS = {
    "PP": ("Punjab Plains", "Flat, fertile river plains of Punjab.", "Semi-arid subtropical"),
    "PO": ("Potohar Plateau", "Rolling, rain-fed uplands around Islamabad and Rawalpindi.", "Semi-arid subtropical"),
    "SI": ("Sindh Indus Plains", "Hot, dry lower Indus plains of Sindh.", "Arid subtropical"),
    "NH": ("Northern Highlands", "Cool mountain valleys and slopes in the north.", "Temperate to alpine"),
    "BU": ("Balochistan Uplands", "Dry, rocky uplands of Balochistan.", "Arid highland"),
}

# Cities and districts people know, by zone (the zone behind the city is what
# matching uses). Order inside each zone = how well known it is, so the first
# few are the "example" cities shown next to the zone.
# Judgement calls: Peshawar, Mardan and Nowshera sit with Potohar Plateau (closest
# climate); Thar (Mithi, Umerkot) with Sindh Indus Plains and Cholistan
# (Bahawalnagar) with Punjab Plains. The Makran coast (Gwadar, Turbat) is left out
# until there is a coastal zone; people there pick the nearest city.
CITIES = {
    "PP": [
        ("Lahore", "PUNJAB"), ("Faisalabad", "PUNJAB"), ("Multan", "PUNJAB"), ("Gujranwala", "PUNJAB"),
        ("Sialkot", "PUNJAB"), ("Bahawalpur", "PUNJAB"), ("Sargodha", "PUNJAB"), ("Sahiwal", "PUNJAB"),
        ("Gujrat", "PUNJAB"), ("Sheikhupura", "PUNJAB"), ("Kasur", "PUNJAB"), ("Jhang", "PUNJAB"),
        ("Okara", "PUNJAB"), ("Rahim Yar Khan", "PUNJAB"), ("Dera Ghazi Khan", "PUNJAB"),
        ("Bahawalnagar", "PUNJAB"),
    ],
    "PO": [
        ("Islamabad", "ISLAMABAD"), ("Rawalpindi", "PUNJAB"), ("Peshawar", "KP"), ("Jhelum", "PUNJAB"),
        ("Attock", "PUNJAB"), ("Chakwal", "PUNJAB"), ("Taxila", "PUNJAB"), ("Mardan", "KP"),
        ("Nowshera", "KP"),
    ],
    "SI": [
        ("Karachi", "SINDH"), ("Hyderabad", "SINDH"), ("Sukkur", "SINDH"), ("Larkana", "SINDH"),
        ("Nawabshah", "SINDH"), ("Mirpur Khas", "SINDH"), ("Thatta", "SINDH"), ("Mithi", "SINDH"),
        ("Umerkot", "SINDH"),
    ],
    "NH": [
        ("Abbottabad", "KP"), ("Murree", "PUNJAB"), ("Swat (Mingora)", "KP"), ("Gilgit", "GB"),
        ("Skardu", "GB"), ("Muzaffarabad", "AJK"), ("Mansehra", "KP"), ("Chitral", "KP"),
    ],
    "BU": [
        ("Quetta", "BALOCHISTAN"), ("Ziarat", "BALOCHISTAN"), ("Khuzdar", "BALOCHISTAN"),
        ("Zhob", "BALOCHISTAN"), ("Loralai", "BALOCHISTAN"), ("Kalat", "BALOCHISTAN"),
    ],
}

B = "OUTDOOR"
BOTH = "BOTH"

# (image, common, scientific, regions, light, water, soil, setting, invasive, price, stock, role, description)
SPECIES = [
    ("neem", "Neem", "Azadirachta indica", "PP PO SI", "Full sun", "Low", "Loam", B, False, 450, 24,
     "Provides dense shade and its flowers support bees.",
     "A hardy evergreen tree that gives dense shade and tolerates heat and drought. Its leaves and bark have long been used in traditional medicine."),
    ("shisham", "Shisham", "Dalbergia sissoo", "PP PO SI", "Full sun", "Medium", "Loam", B, False, 700, 32,
     "Deep roots hold soil and the leaves enrich the ground below.",
     "A fast-growing timber tree of river plains and roadsides. Its deep roots help stabilise soil."),
    ("kikar", "Kikar (Babul)", "Vachellia nilotica", "PP SI BU", "Full sun", "Low", "Clay", B, False, 350, 40,
     "Stabilises dry soil and its flowers feed bees.",
     "A thorny, drought-tolerant tree that copes with heavy clay and salty ground. Its yellow flower balls are a favourite of bees."),
    ("ber", "Ber", "Ziziphus mauritiana", "PP PO SI BU", "Full sun", "Low", "Sandy", B, False, 650, 28,
     "Fruit feeds birds and people; flowers support pollinators.",
     "A tough fruit tree that thrives in hot, dry, sandy ground. It produces sweet-tart fruit and is a magnet for pollinators."),
    ("jand", "Jand", "Prosopis cineraria", "SI BU PP", "Full sun", "Low", "Sandy", B, False, 550, 18,
     "Gives shade in desert ground and holds sandy soil in place.",
     "A desert tree that survives with very little water. It gives welcome shade and holds loose sandy soil."),
    ("peepal", "Peepal", "Ficus religiosa", "PP PO SI", "Partial shade", "Medium", "Loam", B, False, 1100, 9,
     "An evergreen canopy that shelters birds and cools the air.",
     "A large, long-lived fig tree with heart-shaped leaves. It shelters birds and casts deep shade."),
    ("amaltas", "Amaltas (Golden Shower)", "Cassia fistula", "PP PO SI", "Full sun", "Medium", "Loam", B, False, 900, 0,
     "Golden flowers feed bees and butterflies in early summer.",
     "A showy tree covered in hanging yellow flower clusters in early summer. Often planted in gardens and along roads."),
    ("arjun", "Arjun", "Terminalia arjuna", "PP PO SI", "Full sun", "High", "Clay", B, False, 750, 0,
     "Grows beside water and shades the ground below.",
     "A tall riverside tree that likes damp, heavy soil. Its bark is used in traditional medicine."),
    ("jamun", "Jamun", "Syzygium cumini", "PP PO SI", "Full sun", "Medium", "Loam", B, False, 800, 18,
     "Fruit feeds birds and people; the dense canopy cools the ground.",
     "A dense evergreen tree that bears purple, sweet-sour fruit in summer. It gives deep, cooling shade."),
    ("phulai", "Phulai", "Senegalia modesta", "PO NH BU", "Full sun", "Low", "Rocky", B, False, 400, 36,
     "Grows on rocky hillsides and its flowers feed bees.",
     "A small, thorny tree of dry, rocky slopes. It holds soil on hillsides and its flowers attract bees."),
    ("kachnar", "Kachnar", "Bauhinia variegata", "PO PP NH", "Full sun", "Medium", "Loam", B, False, 650, 22,
     "Flowers feed pollinators; buds and flowers are edible.",
     "A small tree with orchid-like pink and white flowers in spring. The buds and flowers are eaten as a vegetable."),
    ("deodar", "Deodar", "Cedrus deodara", "NH", "Partial shade", "Medium", "Loam", B, False, 2200, 12,
     "Holds mountain soil and shelters wildlife.",
     "A majestic Himalayan cedar that grows in cool mountain valleys. Its dense branches shelter birds and hold slopes."),
    ("chir", "Chir Pine", "Pinus roxburghii", "NH PO", "Full sun", "Low", "Rocky", B, False, 1500, 15,
     "Grows on dry, rocky slopes and holds the soil.",
     "A long-needled pine of dry foothills. It grows on poor, rocky ground and helps prevent erosion."),
    ("bluepine", "Blue Pine", "Pinus wallichiana", "NH", "Partial shade", "Medium", "Loam", B, False, 1800, 8,
     "Stabilises high-altitude slopes.",
     "A graceful mountain pine with soft blue-green needles. It grows in cool northern valleys."),
    ("walnut", "Himalayan Walnut", "Juglans regia", "NH", "Partial shade", "Medium", "Loam", B, False, 1900, 10,
     "Nuts feed people and wildlife; the canopy gives shade.",
     "A broad tree that bears edible walnuts in cool northern valleys. It gives generous summer shade."),
    ("seabuckthorn", "Sea Buckthorn", "Hippophae rhamnoides", "NH BU", "Full sun", "Low", "Sandy", B, False, 600, 26,
     "Binds loose soil and its berries feed birds.",
     "A hardy, thorny shrub with bright orange berries. It thrives on sandy and gravelly ground in the north."),
    ("wildrose", "Wild Rose", "Rosa brunonii", "NH PO", "Partial shade", "Medium", "Loam", B, False, 500, 30,
     "Flowers feed bees; hips feed birds.",
     "A rambling wild rose with clusters of fragrant white flowers. Its hips are a winter food for birds."),
    ("sanatha", "Sanatha (Hopbush)", "Dodonaea viscosa", "PO NH BU PP", "Full sun", "Low", "Rocky", BOTH, False, 300, 44,
     "Holds dry soil and offers shelter to small wildlife.",
     "A resilient evergreen shrub that grows on rocky, dry ground. It makes a good low hedge."),
    ("ak", "Ak (Calotropis)", "Calotropis procera", "SI BU PP", "Full sun", "Low", "Sandy", B, False, 350, 35,
     "Flowers feed bees and butterflies in dry ground.",
     "A drought-proof shrub with waxy lilac flowers and soft grey-green leaves. It grows where little else will."),
    ("karir", "Karir", "Capparis decidua", "SI BU PP", "Full sun", "Low", "Sandy", B, False, 400, 20,
     "Holds desert soil; fruit and buds feed people and wildlife.",
     "A leafless-looking desert shrub with red flowers and small fruit. It is a traditional food plant of dry regions."),
    ("pilu", "Pilu (Salvadora)", "Salvadora oleoides", "SI BU", "Full sun", "Low", "Sandy", B, False, 500, 14,
     "Shade and fruit in salty, dry ground.",
     "A small, salt-tolerant desert tree. Its sweet berries are eaten by people and birds."),
    ("farash", "Farash (Tamarisk)", "Tamarix aphylla", "SI BU PP", "Full sun", "Low", "Sandy", B, False, 600, 25,
     "Windbreak that stabilises salty, sandy soil.",
     "A feathery evergreen tree that tolerates salty, sandy ground. It makes a good windbreak."),
    ("bakain", "Bakain (Adhatoda)", "Justicia adhatoda", "PO PP NH", "Partial shade", "Medium", "Loam", BOTH, False, 400, 33,
     "Flowers feed bees and butterflies.",
     "A bushy shrub with spikes of white flowers and large leaves. It does well in light shade."),
    ("ashwagandha", "Ashwagandha", "Withania somnifera", "PP SI BU", "Full sun", "Low", "Sandy", BOTH, False, 300, 40,
     "Hardy in dry ground; a traditional medicinal plant.",
     "A small shrub grown for its roots, used in traditional medicine. It needs little water."),
    ("tulsi", "Tulsi (Holy Basil)", "Ocimum tenuiflorum", "PP PO SI", "Full sun", "Medium", "Loam", BOTH, False, 250, 48,
     "Flowers feed bees; leaves are used as a tea herb.",
     "A fragrant herb grown in pots and gardens. Its leaves make a popular herbal tea."),
    ("mint", "Mint (Pudina)", "Mentha arvensis", "PP PO NH", "Partial shade", "High", "Loam", BOTH, False, 150, 50,
     "Flowers feed small pollinators.",
     "A fast-spreading herb that likes damp soil and light shade. Its leaves are used in food and drinks."),
    ("aloe", "Aloe (Kunwar Gandal)", "Aloe vera", "SI BU", "Full sun", "Low", "Sandy", BOTH, False, 350, 30,
     "Hardy in dry ground; flowers feed birds and bees.",
     "A succulent with thick, gel-filled leaves that stores its own water. Easy to grow in a pot or a dry bed."),
    ("sarkanda", "Sarkanda", "Saccharum munja", "PP PO SI", "Full sun", "Medium", "Sandy", B, False, 200, 45,
     "Its tall clumps bind riverbank soil.",
     "A tall clumping grass of riverbanks and sandy plains. Its roots hold the soil against floods."),
    ("vetiver", "Vetiver (Khus)", "Chrysopogon zizanioides", "PP SI", "Full sun", "Medium", "Clay", B, False, 250, 38,
     "Deep roots bind soil and slow erosion.",
     "A dense grass with very deep roots, used to hold slopes and canal banks. Its roots smell sweet when dried."),
    ("jasmine", "Himalayan Jasmine", "Jasminum humile", "PO NH", "Partial shade", "Medium", "Loam", BOTH, False, 450, 27,
     "Fragrant flowers feed bees and butterflies.",
     "A shrub with sweet-smelling yellow flowers. It grows well on a sunny wall or in a pot."),
    ("marigold", "Marigold (Genda)", "Tagetes erecta", "PP PO SI", "Full sun", "Medium", "Loam", BOTH, False, 180, 50,
     "Flowers feed bees and hoverflies.",
     "A cheerful annual with bright orange and yellow flowers. Easy to grow from seed and loved by bees."),
    ("mesquite", "Mesquite", "Prosopis juliflora", "SI BU PP", "Full sun", "Low", "Sandy", B, True, 300, 12,
     "No benefit for local wildlife; it crowds out native plants.",
     "A fast-spreading thorny tree introduced for shade and fuel. It forms dense thickets that crowd out native plants."),
    ("lantana", "Lantana", "Lantana camara", "PP PO SI", "Full sun", "Low", "Loam", BOTH, True, 200, 20,
     "No benefit for local wildlife; it spreads aggressively.",
     "A colourful shrub that escaped from gardens and now spreads into natural areas. It is toxic to livestock."),
    ("papermulberry", "Paper Mulberry", "Broussonetia papyrifera", "PO PP", "Full sun", "Medium", "Loam", B, True, 350, 9,
     "No benefit for local wildlife; it crowds out native trees.",
     "A fast-growing tree that produces large amounts of pollen. It spreads quickly and crowds out native trees."),
    ("conocarpus", "Conocarpus", "Conocarpus erectus", "SI PP", "Full sun", "Medium", "Loam", B, True, 500, 15,
     "No ecological benefit for local wildlife.",
     "A fast-growing coastal tree widely planted for hedges and roadside shade. Its aggressive roots and pollen cause problems for pipes, people and local ecosystems."),
]
