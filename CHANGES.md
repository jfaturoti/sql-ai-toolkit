# Changes in this revision

- `python -m sqltk.scan` reported nothing when given a single file (for example
  `examples/schema.sql`) instead of a folder. It now scans a single file too, with a new unit test.
