-- reconcile_temp: stores bidirectional reconciliation results
-- truncated at start of each reconcile cycle, consumed by Phase B/C

CREATE TABLE IF NOT EXISTS reconcile_temp (
  id              BIGINT AUTO_INCREMENT PRIMARY KEY,
  product_id      BIGINT NOT NULL,
  action          TINYINT NOT NULL COMMENT '0=stale_delete, 1=missing_upsert',
  handled         TINYINT NOT NULL DEFAULT 0,
  batch_seq       INT NOT NULL DEFAULT 0,
  created_at      DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  INDEX idx_handled_batch (handled, batch_seq)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
