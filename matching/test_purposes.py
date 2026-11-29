"""What a plant is good for, read from its ecological role and description."""

from types import SimpleNamespace

from django.test import SimpleTestCase

from catalog.seed_data import SPECIES

from . import vocabulary


def read(role="", description=""):
    return vocabulary.purposes(SimpleNamespace(ecological_role=role, description=description))


SHADE, FOOD, BEES = "SHADE_COOLING", "FOOD", "POLLINATOR"
SOIL, LOOKS, MEDICINE = "EROSION_CONTROL", "ORNAMENTAL", "MEDICINAL"

# Every starter plant and what it is good for.
SEEDED = {
    "Neem": {SHADE, BEES, MEDICINE}, "Shisham": {SOIL}, "Kikar (Babul)": {SOIL, BEES}, "Ber": {FOOD, BEES},
    "Jand": {SHADE, SOIL}, "Peepal": {SHADE}, "Amaltas (Golden Shower)": {LOOKS, BEES}, "Arjun": {SHADE, MEDICINE},
    "Jamun": {SHADE, FOOD}, "Phulai": {SOIL, BEES}, "Kachnar": {FOOD, LOOKS, BEES}, "Deodar": {SOIL},
    "Chir Pine": {SOIL}, "Blue Pine": {SOIL}, "Himalayan Walnut": {SHADE, FOOD}, "Sea Buckthorn": {SOIL},
    "Wild Rose": {LOOKS, BEES}, "Sanatha (Hopbush)": {SOIL, LOOKS}, "Ak (Calotropis)": {BEES},
    "Karir": {SOIL, FOOD}, "Pilu (Salvadora)": {SHADE, FOOD}, "Farash (Tamarisk)": {SOIL},
    "Bakain (Adhatoda)": {BEES}, "Ashwagandha": {MEDICINE}, "Tulsi (Holy Basil)": {FOOD, LOOKS, BEES},
    "Mint (Pudina)": {FOOD, BEES}, "Aloe (Kunwar Gandal)": {BEES}, "Sarkanda": {SOIL}, "Vetiver (Khus)": {SOIL},
    "Himalayan Jasmine": {LOOKS, BEES}, "Marigold (Genda)": {LOOKS, BEES}, "Mesquite": {SHADE},
    "Lantana": {LOOKS}, "Paper Mulberry": set(), "Conocarpus": {SHADE, LOOKS},
}


class PurposeTests(SimpleTestCase):
    def test_every_seeded_plant_has_the_expected_purposes(self):
        self.assertEqual({row[1] for row in SPECIES}, set(SEEDED))
        for row in SPECIES:
            with self.subTest(plant=row[1]):
                self.assertEqual(read(row[11], row[12]), SEEDED[row[1]])

    def test_shade_a_plant_likes_is_not_shade_it_gives(self):
        for text in ("Likes damp soil and light shade.", "It does well in light shade.", "Prefers partial shade.",
                     "Tolerates deep shade.", "Needs some shade.", "Grows best under shade.",
                     "A shade-loving ground cover.", "Happy in the shade."):
            with self.subTest(text=text):
                self.assertNotIn(SHADE, read(description=text))

    def test_shade_a_plant_gives_still_counts(self):
        for text in ("Provides dense shade.", "Casts deep shade.", "It gives deep, cooling shade.",
                     "Cools the air.", "A broad canopy.", "Tolerates heat and gives welcome shade.",
                     "Likes damp soil and gives good shade."):
            with self.subTest(text=text):
                self.assertIn(SHADE, read(description=text))

    def test_a_plant_that_gives_shade_and_also_likes_it_counts(self):
        self.assertIn(SHADE, read("Gives dense shade.", "It grows well in light shade."))

    def test_a_cool_place_to_grow_is_not_cooling(self):
        self.assertNotIn(SHADE, read(description="It grows in cool northern valleys."))

    def test_food_is_not_found_inside_other_words_or_when_only_for_animals(self):
        self.assertNotIn(FOOD, read(description="It tolerates heat and drought."))
        self.assertNotIn(FOOD, read(description="Its hips are a winter food for birds."))
        self.assertIn(FOOD, read(description="The leaves are eaten in salads."))
        self.assertIn(FOOD, read(description="A traditional food plant of dry regions."))

    def test_erosion_control_means_holding_soil_not_just_growing_on_a_slope(self):
        self.assertNotIn(SOIL, read(description="A small tree of dry, rocky slopes."))
        self.assertNotIn(SOIL, read(description="A succulent that holds water in its leaves, even in dry soil."))
        for text in ("Holds loose sandy soil.", "Used to hold slopes and canal banks.",
                     "Stabilizes salty, sandy soil.", "Helps prevent erosion."):
            with self.subTest(text=text):
                self.assertIn(SOIL, read(description=text))
