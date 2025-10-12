
-- Create analytics_presence_audits table
CREATE TABLE IF NOT EXISTS analytics_presence_audits (
    id INT AUTO_INCREMENT PRIMARY KEY,
    project_id INT NOT NULL,
    audit_session_id VARCHAR(255) NOT NULL,
    url VARCHAR(500) NOT NULL,
    overall_status VARCHAR(20) DEFAULT 'UNKNOWN',
    health_score INT DEFAULT 0,
    total_scenarios INT DEFAULT 0,
    passed_scenarios INT DEFAULT 0,
    failed_scenarios INT DEFAULT 0,
    warning_scenarios INT DEFAULT 0,
    evidence_summary JSON,
    recommendations JSON,
    technical_details JSON,
    created_date DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_project_id (project_id),
    INDEX idx_audit_session_id (audit_session_id)
);

-- Create analytics_presence_scenarios table
CREATE TABLE IF NOT EXISTS analytics_presence_scenarios (
    id INT AUTO_INCREMENT PRIMARY KEY,
    audit_id INT NOT NULL,
    scenario_id VARCHAR(100) NOT NULL,
    scenario_title VARCHAR(255) NOT NULL,
    status VARCHAR(20) DEFAULT 'UNKNOWN',
    evidence JSON,
    details TEXT,
    recommendation TEXT,
    created_date DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_audit_id (audit_id),
    INDEX idx_scenario_id (scenario_id),
    FOREIGN KEY (audit_id) REFERENCES analytics_presence_audits(id) ON DELETE CASCADE
);
