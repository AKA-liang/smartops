-- sync_cursor: persists incremental sync cursor to MySQL
-- prevents full re-sync on Redis loss

CREATE TABLE IF NOT EXISTS sync_cursor (
  id          INT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
  cursor_ts   DATETIME(3) NOT NULL DEFAULT '1970-01-01 00:00:00.000',
  cursor_id   BIGINT NOT NULL DEFAULT 0,
  updated_at  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
