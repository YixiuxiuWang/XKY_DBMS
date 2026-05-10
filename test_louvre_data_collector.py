import csv
import json
import tempfile
import unittest
from pathlib import Path

import louvre_data_collector as ldc


SAMPLE_HTML = """
<a href="/en/ark:/53355/cl010000006">one</a>
<a href="/en/ark:/53355/cl010000006">duplicate</a>
<a href="/en/ark:/53355/cl010000007">two</a>
"""


SAMPLE_OBJECT = {
    "arkId": "cl010000006",
    "url": "https://collections.louvre.fr/ark:/53355/cl010000006",
    "title": "moule d'orfèvre ; boucle d'oreille",
    "displayDateCreated": "Date de création/fabrication : époque islamique (?)",
    "dateCreated": [{"startYear": -30, "endYear": 1952}],
    "creator": [{"value": "Unknown artist", "role": "Maker"}],
    "collection": "Département des Arts de Byzance et des chrétientés en Orient",
    "currentLocation": "non exposé",
    "room": "",
    "materialsAndTechniques": "Matériau : serpentine\r\nTechnique : moulage bivalve",
    "dimension": [{"displayDimension": "7,3 cm"}],
    "description": "Small mold",
    "longTermLoanTo": "Example Museum",
    "index": {
        "material": [{"value": "serpentine"}],
        "technic": [{"value": "moulage bivalve"}],
    },
    "exhibition": [{"title": "Past show", "dates": "2020"}],
    "image": [{"urlImage": "https://example.org/image.jpg"}],
}


class LouvreDataCollectorTest(unittest.TestCase):
    def test_extract_artwork_paths_deduplicates_search_links(self):
        self.assertEqual(
            ldc.extract_artwork_paths(SAMPLE_HTML),
            ["/ark:/53355/cl010000006", "/ark:/53355/cl010000007"],
        )

    def test_transform_artwork_splits_real_louvre_json_into_tables(self):
        rows = ldc.transform_artwork(SAMPLE_OBJECT, fallback_id=1)

        self.assertEqual(rows["artworks"][0]["artwork_id"], 1)
        self.assertEqual(rows["artworks"][0]["ark_id"], "cl010000006")
        self.assertEqual(rows["artworks"][0]["start_year"], -30)
        self.assertEqual(rows["artworks"][0]["image_url"], "https://example.org/image.jpg")
        self.assertEqual(rows["artists"][0]["name"], "Unknown artist")
        self.assertEqual(rows["artwork_artists"][0]["role"], "Maker")
        self.assertEqual(rows["materials"][0]["name"], "serpentine")
        self.assertEqual(rows["materials"][1]["name"], "moulage bivalve")
        self.assertEqual(rows["exhibitions"][0]["title"], "Past show")
        self.assertEqual(rows["loans"][0]["borrower_museum"], "Example Museum")

    def test_build_dataset_writes_expected_csv_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            dataset = ldc.build_dataset([SAMPLE_OBJECT], synthetic_users=3, seed=7)
            ldc.write_dataset(dataset, Path(tmp))

            expected = {
                "artworks.csv",
                "artists.csv",
                "artwork_artists.csv",
                "collections.csv",
                "rooms.csv",
                "materials.csv",
                "artwork_materials.csv",
                "exhibitions.csv",
                "artwork_exhibitions.csv",
                "loans.csv",
                "users.csv",
                "ticket_orders.csv",
                "reviews.csv",
            }
            self.assertEqual({p.name for p in Path(tmp).glob("*.csv")}, expected)

            with open(Path(tmp) / "ticket_orders.csv", newline="", encoding="utf-8") as f:
                orders = list(csv.DictReader(f))
            with open(Path(tmp) / "reviews.csv", newline="", encoding="utf-8") as f:
                reviews = list(csv.DictReader(f))

            self.assertEqual(len(orders), 30)
            self.assertEqual(len(reviews), 6)
            self.assertTrue(all(row["artwork_id"] == "1" for row in reviews))


if __name__ == "__main__":
    unittest.main()
