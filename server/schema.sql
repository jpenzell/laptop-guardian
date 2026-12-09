-- Guardian beta server: one health check-in per Mac per day, and feedback notes.
CREATE TABLE IF NOT EXISTS checkins (
  install TEXT NOT NULL,
  day     TEXT NOT NULL,
  ts      TEXT NOT NULL,
  version TEXT, macos TEXT, model TEXT, ram_gb REAL, kind TEXT,
  payload TEXT NOT NULL,
  PRIMARY KEY (install, day)
);
CREATE INDEX IF NOT EXISTS checkins_day ON checkins (day);
CREATE TABLE IF NOT EXISTS feedback (
  id      INTEGER PRIMARY KEY AUTOINCREMENT,
  install TEXT NOT NULL,
  ts      TEXT NOT NULL,
  version TEXT,
  note    TEXT NOT NULL,
  contact TEXT,
  payload TEXT
);
CREATE INDEX IF NOT EXISTS feedback_install ON feedback (install, ts);
