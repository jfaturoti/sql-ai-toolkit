import unittest

from sqltk.rules import check


def rules(sql):
    return {f.rule for f in check(sql)}


class RuleTests(unittest.TestCase):
    def test_jsonb_without_gin_is_flagged(self):
        self.assertIn("R001", rules("CREATE TABLE t (id bigserial PRIMARY KEY, payload jsonb);"))

    def test_jsonb_with_gin_is_not_flagged(self):
        sql = ("CREATE TABLE t (id bigserial PRIMARY KEY, payload jsonb);\n"
               "CREATE INDEX t_gin ON t USING gin (payload jsonb_path_ops);")
        self.assertNotIn("R001", rules(sql))

    def test_brin_is_noted(self):
        self.assertIn("R002", rules("CREATE INDEX t_brin ON t USING brin (created_at);"))

    def test_fk_without_index_is_flagged(self):
        sql = ("CREATE TABLE parent (id int PRIMARY KEY);\n"
               "CREATE TABLE child (id int PRIMARY KEY, parent_id int REFERENCES parent(id));")
        self.assertIn("R003", rules(sql))

    def test_fk_with_index_is_not_flagged(self):
        sql = ("CREATE TABLE parent (id int PRIMARY KEY);\n"
               "CREATE TABLE child (id int PRIMARY KEY, parent_id int REFERENCES parent(id));\n"
               "CREATE INDEX child_parent ON child (parent_id);")
        self.assertNotIn("R003", rules(sql))

    def test_table_level_fk_without_index_is_flagged(self):
        sql = ("CREATE TABLE child (id int PRIMARY KEY, parent_id int, "
               "CONSTRAINT fk FOREIGN KEY (parent_id) REFERENCES parent(id));")
        self.assertIn("R003", rules(sql))

    def test_add_column_not_null_without_default(self):
        self.assertIn("R005", rules("ALTER TABLE t ADD COLUMN status text NOT NULL;"))
        self.assertNotIn("R005", rules("ALTER TABLE t ADD COLUMN status text NOT NULL DEFAULT 'new';"))

    def test_float_for_money(self):
        self.assertIn("R006", rules("CREATE TABLE o (total_price double precision);"))

    def test_grant_to_public(self):
        self.assertIn("R007", rules("GRANT SELECT ON t TO PUBLIC;"))

    def test_comments_are_ignored(self):
        self.assertNotIn("R001", rules("-- payload jsonb is not real\nCREATE TABLE t (id int);"))

    def test_line_numbers_match_source(self):
        findings = check("CREATE TABLE t (id int);\n\nGRANT SELECT ON t TO PUBLIC;")
        self.assertEqual([f.line for f in findings if f.rule == "R007"], [3])


if __name__ == "__main__":
    unittest.main()
