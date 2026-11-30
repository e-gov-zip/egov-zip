import unittest

from egov_zip.procedures import PROCEDURES
from egov_zip.recipes import PROCEDURE_FIELDS, all_recipes, get_recipe, known_field_keys
from egov_zip.employees import HEADER_MAP


class TestRecipes(unittest.TestCase):
    def test_all_implemented_procedures_have_recipe(self):
        implemented = {k for k, p in PROCEDURES.items() if p.implemented}
        self.assertEqual(implemented, set(PROCEDURE_FIELDS))
        for key in implemented:
            r = get_recipe(key)
            self.assertEqual(r["procedure"], key)
            self.assertTrue(r["employee_fields"], key)
            for f in r["employee_fields"]:
                for col in ("key", "label", "description", "type", "required", "format", "source_hint"):
                    self.assertIn(col, f, (key, f))
                self.assertIsInstance(f["required"], bool)

    def test_must_work_four(self):
        for key in ("shutoku", "soshitsu_ari", "soshitsu_nashi", "henko"):
            self.assertTrue(get_recipe(key)["employee_fields"], key)

    def test_soshitsu_nashi_excludes_separation_ticket(self):
        keys = [f["key"] for f in get_recipe("soshitsu_nashi")["employee_fields"]]
        self.assertNotIn("separation_ticket", keys)  # builder fixes it to "2"

    def test_unknown_procedure_raises(self):
        with self.assertRaises(KeyError):
            get_recipe("no_such")

    def test_all_recipes_only_implemented(self):
        rs = all_recipes()
        self.assertTrue(all(r["implemented"] for r in rs))
        self.assertEqual(len(rs), len([p for p in PROCEDURES.values() if p.implemented]))

    def test_recipe_keys_are_known_or_header_mapped(self):
        # Keys should be real input keys: either in HEADER_MAP values or
        # used elsewhere in the codebase (checked loosely via known set).
        known = known_field_keys() | set(HEADER_MAP.values())
        for key, spec in PROCEDURE_FIELDS.items():
            for item in spec:
                k = item if isinstance(item, str) else item[0]
                self.assertIn(k, known, (key, k))


if __name__ == "__main__":
    unittest.main()
