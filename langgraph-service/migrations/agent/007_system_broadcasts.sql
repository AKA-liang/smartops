CREATE TABLE IF NOT EXISTS SystemBroadcast (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(120) NOT NULL,
  content TEXT NOT NULL,
  severity ENUM('info', 'maintenance', 'critical') NOT NULL DEFAULT 'info',
  displayMode ENUM('banner', 'modal', 'both') NOT NULL DEFAULT 'banner',
  status ENUM('draft', 'active', 'disabled') NOT NULL DEFAULT 'draft',
  requireConfirm TINYINT(1) NOT NULL DEFAULT 0,
  startsAt DATETIME NULL,
  endsAt DATETIME NULL,
  createdBy BIGINT NULL,
  createdAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_SystemBroadcast_active (status, startsAt, endsAt),
  INDEX idx_SystemBroadcast_createdAt (createdAt)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
