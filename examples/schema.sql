-- Intentionally includes findings so the rules have something to report.
CREATE TABLE patients (
  id bigserial PRIMARY KEY,
  name text NOT NULL,
  intake jsonb
);

CREATE TABLE visits (
  id bigserial PRIMARY KEY,
  patient_id bigint REFERENCES patients(id),
  charge_amount double precision,
  notes jsonb
);

CREATE INDEX visits_notes_gin ON visits USING gin (notes jsonb_path_ops);
CREATE INDEX visits_created_brin ON visits USING brin (id);
ALTER TABLE visits ADD COLUMN status text NOT NULL;
GRANT SELECT ON visits TO PUBLIC;
