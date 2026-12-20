CREATE TABLE IF NOT EXISTS FeedbackAttachment (
  id BIGINT NOT NULL AUTO_INCREMENT,
  feedbackId BIGINT NOT NULL,
  originalName VARCHAR(255) NOT NULL,
  mimeType VARCHAR(80) NOT NULL,
  sizeBytes INT NOT NULL,
  storagePath TEXT NOT NULL,
  createdAt DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (id),
  INDEX FeedbackAttachment_feedbackId_idx (feedbackId),
  CONSTRAINT FeedbackAttachment_feedbackId_fkey
    FOREIGN KEY (feedbackId) REFERENCES Feedback(id)
    ON DELETE CASCADE ON UPDATE CASCADE
) DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
