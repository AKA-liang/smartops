-- reconcile_report: stores reconciliation and ghost cleanup reports

CREATE TABLE IF NOT EXISTS reconcile_report (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    report_type VARCHAR(64),
    report_data JSON,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
