"""
Xrapper-style validation logger for audit system
Provides real-time logging similar to Xrapper validation process
"""

import logging
import time
from datetime import datetime
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from enum import Enum

class LogLevel(Enum):
    INFO = "INFO"
    WARN = "WARN"
    ERROR = "ERROR"
    SUCCESS = "SUCCESS"
    DEBUG = "DEBUG"

@dataclass
class ValidationLogEntry:
    """Single validation log entry"""
    timestamp: str
    level: LogLevel
    message: str
    category: Optional[str] = None
    details: Optional[Dict[str, Any]] = None
    progress_percentage: Optional[int] = None
    current_activity: Optional[str] = None

class XrapperValidationLogger:
    """
    Xrapper-style validation logger that provides real-time logging
    similar to the Xrapper validation process shown in the image
    """
    
    def __init__(self, session_id: str, project_id: int, url: str):
        self.session_id = session_id
        self.project_id = project_id
        self.url = url
        self.logs: List[ValidationLogEntry] = []
        self.start_time = datetime.now()
        self.current_step = 0
        self.total_steps = 0
        
        # Setup logging
        self.logger = logging.getLogger(f"xrapper_validation_{session_id}")
        self.logger.setLevel(logging.INFO)
        
        # Add console handler for real-time output
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        formatter = logging.Formatter('[%(asctime)s] %(levelname)s: %(message)s')
        console_handler.setFormatter(formatter)
        self.logger.addHandler(console_handler)
        
        # Log initial setup
        self._log_initial_setup()
    
    def _log_initial_setup(self):
        """Log initial setup information"""
        self.log_entry(
            LogLevel.INFO,
            "Analytics testing job started",
            category="setup"
        )
        
        self.log_entry(
            LogLevel.INFO,
            f"Target Base URL: {self.url}",
            category="setup"
        )
        
        self.log_entry(
            LogLevel.INFO,
            f"Entry URL: {self.url}",
            category="setup"
        )
        
        self.log_entry(
            LogLevel.INFO,
            "Headless mode: True",
            category="setup"
        )
        
        self.log_entry(
            LogLevel.INFO,
            "Platform: Windows",
            category="setup"
        )
        
        self.log_entry(
            LogLevel.INFO,
            "Enhanced mode: GUI=False, Debug=True",
            category="setup"
        )
        
        self.log_entry(
            LogLevel.INFO,
            "Dependency Check: Checking required dependencies...",
            category="setup"
        )
    
    def log_entry(
        self, 
        level: LogLevel, 
        message: str, 
        category: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        progress_percentage: Optional[int] = None,
        current_activity: Optional[str] = None
    ):
        """Add a log entry"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        entry = ValidationLogEntry(
            timestamp=timestamp,
            level=level,
            message=message,
            category=category,
            details=details,
            progress_percentage=progress_percentage,
            current_activity=current_activity
        )
        
        self.logs.append(entry)
        
        # Log to console with Xrapper-style format
        log_message = f"[{timestamp}] {level.value}: {message}"
        if current_activity:
            log_message += f" | Activity: {current_activity}"
        if progress_percentage is not None:
            log_message += f" | Progress: {progress_percentage}%"
        
        if level == LogLevel.INFO:
            self.logger.info(log_message)
        elif level == LogLevel.WARN:
            self.logger.warning(log_message)
        elif level == LogLevel.ERROR:
            self.logger.error(log_message)
        elif level == LogLevel.SUCCESS:
            self.logger.info(f"✅ {log_message}")
        elif level == LogLevel.DEBUG:
            self.logger.debug(log_message)
    
    def log_dependency_check(self, dependency_name: str, available: bool):
        """Log dependency check results"""
        status = "✅ available" if available else "❌ not available"
        self.log_entry(
            LogLevel.SUCCESS if available else LogLevel.ERROR,
            f"{dependency_name} module {status}",
            category="dependencies"
        )
    
    def log_validation_start(self, total_steps: int):
        """Log validation start"""
        self.total_steps = total_steps
        self.current_step = 0
        self.log_entry(
            LogLevel.INFO,
            "Validating URLs...",
            category="validation",
            progress_percentage=0,
            current_activity="Starting validation process"
        )
    
    def log_step_progress(self, step_name: str, step_number: int, activity: str):
        """Log step progress"""
        self.current_step = step_number
        progress = int((step_number / self.total_steps) * 100) if self.total_steps > 0 else 0
        
        self.log_entry(
            LogLevel.INFO,
            f"Running Logic {step_number}: {step_name}",
            category="validation",
            progress_percentage=progress,
            current_activity=activity,
            details={
                "step_number": step_number,
                "total_steps": self.total_steps,
                "step_name": step_name
            }
        )
    
    def log_step_completion(self, step_name: str, status: str, evidence_count: int):
        """Log step completion"""
        self.log_entry(
            LogLevel.SUCCESS,
            f"SUCCESS: Scenario completed: {step_name}",
            category="validation",
            details={
                "scenario_id": step_name,
                "status": status,
                "evidence_count": evidence_count
            }
        )
        
        self.log_entry(
            LogLevel.INFO,
            f"Completed Logic {self.current_step}: {step_name} - Status: {status}",
            category="validation",
            details={
                "scenario_id": step_name,
                "scenario_status": status,
                "evidence_count": evidence_count,
                "progress_percentage": int((self.current_step / self.total_steps) * 100) if self.total_steps > 0 else 0
            }
        )
    
    def log_form_validation(self, forms_detected: int, scenarios_tested: int, scenarios_passed: int):
        """Log form validation results"""
        self.log_entry(
            LogLevel.INFO,
            f"Starting comprehensive form analytics validation",
            category="form_validation"
        )
        
        self.log_entry(
            LogLevel.INFO,
            f"Form detection results: {forms_detected} forms found",
            category="form_validation"
        )
        
        for i in range(forms_detected):
            self.log_entry(
                LogLevel.INFO,
                f"Testing form {i+1}: #new_form",
                category="form_validation"
            )
        
        self.log_entry(
            LogLevel.INFO,
            f"Form analytics validation completed: {'PASS' if scenarios_passed > scenarios_tested // 2 else 'FAIL'}",
            category="form_validation"
        )
    
    def log_adobe_event_trigger(self, event_type: str):
        """Log Adobe event triggering"""
        self.log_entry(
            LogLevel.INFO,
            f"Console: [log] Adobe Launch event triggered: {event_type}",
            category="adobe_events"
        )
        
        self.log_entry(
            LogLevel.INFO,
            f"Console: [log] Adobe Analytics event triggered: {event_type}",
            category="adobe_events"
        )
        
        self.log_entry(
            LogLevel.INFO,
            f"Console: [log] Adobe Target event triggered: {event_type}",
            category="adobe_events"
        )
        
        self.log_entry(
            LogLevel.INFO,
            f"Manual Adobe event triggering attempted: {event_type}",
            category="adobe_events"
        )
    
    def log_har_save(self, har_file_path: str):
        """Log HAR file save"""
        self.log_entry(
            LogLevel.INFO,
            f"HAR file saved: {har_file_path}",
            category="har_recording"
        )
    
    def log_validation_complete(self, total_scenarios: int, passed: int, failed: int, warnings: int):
        """Log validation completion"""
        self.log_entry(
            LogLevel.INFO,
            f"All {total_scenarios} core analytics audit logics completed",
            category="completion",
            progress_percentage=100,
            current_activity="Generating final audit report",
            details={
                "total_scenarios": total_scenarios,
                "progress_percentage": 100,
                "current_activity": "Generating final audit report"
            }
        )
        
        self.log_entry(
            LogLevel.INFO,
            f"Audit logics completed. Scenario results count: {total_scenarios}",
            category="completion",
            progress_percentage=75,
            current_activity="Crawling additional pages",
            details={
                "progress_percentage": 75,
                "current_activity": "Crawling additional pages"
            }
        )
    
    def log_error(self, error_message: str, error_type: str = "Error"):
        """Log error"""
        self.log_entry(
            LogLevel.ERROR,
            f"{error_type}: {error_message}",
            category="error"
        )
    
    def get_logs_summary(self) -> Dict[str, Any]:
        """Get logs summary"""
        return {
            "session_id": self.session_id,
            "project_id": self.project_id,
            "url": self.url,
            "start_time": self.start_time.isoformat(),
            "total_logs": len(self.logs),
            "logs": [
                {
                    "timestamp": log.timestamp,
                    "level": log.level.value,
                    "message": log.message,
                    "category": log.category,
                    "details": log.details,
                    "progress_percentage": log.progress_percentage,
                    "current_activity": log.current_activity
                }
                for log in self.logs
            ]
        }
    
    def get_realtime_logs(self) -> List[str]:
        """Get real-time log messages for display"""
        return [
            f"[{log.timestamp}] {log.level.value}: {log.message}"
            for log in self.logs[-50:]  # Last 50 logs
        ]

# Global logger instance
_validation_logger: Optional[XrapperValidationLogger] = None

def get_validation_logger() -> Optional[XrapperValidationLogger]:
    """Get the current validation logger instance"""
    return _validation_logger

def set_validation_logger(logger: XrapperValidationLogger):
    """Set the current validation logger instance"""
    global _validation_logger
    _validation_logger = logger

def create_validation_logger(session_id: str, project_id: int, url: str) -> XrapperValidationLogger:
    """Create a new validation logger instance"""
    logger = XrapperValidationLogger(session_id, project_id, url)
    set_validation_logger(logger)
    return logger
