import asyncio
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any
import logging
import json

logger = logging.getLogger(__name__)

class LogFileManager:
    """Manages log files and directories"""
    
    def __init__(self, base_log_dir: str = "logs"):
        self.base_log_dir = Path(base_log_dir)
        self.response_dir = self.base_log_dir / "responses"
        self.system_dir = self.base_log_dir / "system"
        self.archive_dir = self.base_log_dir / "archive"
        self.max_file_size_mb = 100
        self.retention_days = 30
    
    async def create_directories(self):
        """Create log directories used by this manager.

        Response dumps under logs/responses/ are opt-in (ENABLE_RESPONSE_LOGS).
        """
        try:
            from monitoring.logging_config import is_response_logging_enabled

            directories = [
                self.base_log_dir,
                self.system_dir,
                self.archive_dir,
            ]
            if is_response_logging_enabled():
                directories.append(self.response_dir)

            for directory in directories:
                directory.mkdir(parents=True, exist_ok=True)
                logger.info(f"📁 Created/verified directory: {directory}")

            if is_response_logging_enabled():
                today = datetime.now().strftime("%Y-%m-%d")
                today_dir = self.response_dir / today
                today_dir.mkdir(exist_ok=True)

            logger.info(" All log directories ready")

        except Exception as e:
            logger.error(f"Failed to create directories: {str(e)}")
            raise
    
    def get_response_file_path(self, endpoint_type: str, date: str = None) -> Path:
        """Get file path for response logs"""
        if date is None:
            date = datetime.now().strftime("%Y-%m-%d")
        
        date_dir = self.response_dir / date
        date_dir.mkdir(parents=True, exist_ok=True)
        
        return date_dir / f"{endpoint_type}.json"
    
    def get_system_file_path(self, log_type: str = "main") -> Path:
        """Get file path for system logs"""
        return self.system_dir / f"{log_type}.log"
    
    async def rotate_logs(self):
        """Rotate logs based on size and age"""
        try:
            logger.info("Starting log rotation...")
            
            # Rotate large files
            await self._rotate_large_files()
            
            # Archive old logs
            await self._archive_old_logs()
            
            # Clean up old archives
            await self._cleanup_old_archives()
            
            logger.info(" Log rotation completed")
            
        except Exception as e:
            logger.error(f"Log rotation failed: {str(e)}")
    
    async def _rotate_large_files(self):
        """Rotate files that exceed size limit"""
        try:
            for log_file in self.response_dir.rglob("*.json"):
                if log_file.is_file():
                    size_mb = log_file.stat().st_size / (1024 * 1024)
                    
                    if size_mb > self.max_file_size_mb:
                        # Create rotated filename
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        rotated_name = f"{log_file.stem}_{timestamp}{log_file.suffix}"
                        rotated_path = log_file.parent / rotated_name
                        
                        # Move file
                        shutil.move(str(log_file), str(rotated_path))
                        logger.info(f"Rotated large file: {log_file.name} -> {rotated_name}")
                        
        except Exception as e:
            logger.error(f"Failed to rotate large files: {str(e)}")
    
    async def _archive_old_logs(self):
        """Archive logs older than retention period"""
        try:
            cutoff_date = datetime.now() - timedelta(days=self.retention_days)
            
            for date_dir in self.response_dir.iterdir():
                if date_dir.is_dir() and date_dir.name != "archive":
                    try:
                        dir_date = datetime.strptime(date_dir.name, "%Y-%m-%d")
                        
                        if dir_date < cutoff_date:
                            # Create archive directory for this date
                            archive_path = self.archive_dir / date_dir.name
                            archive_path.mkdir(parents=True, exist_ok=True)
                            
                            # Move all files to archive
                            for log_file in date_dir.glob("*.json"):
                                shutil.move(str(log_file), str(archive_path / log_file.name))
                            
                            # Remove empty directory
                            if not any(date_dir.iterdir()):
                                date_dir.rmdir()
                                
                            logger.info(f"📦 Archived logs for date: {date_dir.name}")
                            
                    except ValueError:
                        # Skip directories that don't match date format
                        continue
                        
        except Exception as e:
            logger.error(f"Failed to archive old logs: {str(e)}")
    
    async def _cleanup_old_archives(self):
        """Remove archived logs older than extended retention"""
        try:
            extended_cutoff = datetime.now() - timedelta(days=self.retention_days * 3)
            
            for archive_dir in self.archive_dir.iterdir():
                if archive_dir.is_dir():
                    try:
                        dir_date = datetime.strptime(archive_dir.name, "%Y-%m-%d")
                        
                        if dir_date < extended_cutoff:
                            shutil.rmtree(str(archive_dir))
                            logger.info(f"Removed old archive: {archive_dir.name}")
                            
                    except ValueError:
                        continue
                        
        except Exception as e:
            logger.error(f"Failed to cleanup old archives: {str(e)}")
    
    async def get_storage_info(self) -> Dict[str, Any]:
        """Get information about log storage"""
        try:
            info = {
                "directories": {},
                "total_size_mb": 0,
                "file_counts": {},
                "oldest_log": None,
                "newest_log": None
            }
            
            # Analyze each directory
            for dir_path in [self.response_dir, self.system_dir, self.archive_dir]:
                if dir_path.exists():
                    dir_info = await self._analyze_directory(dir_path)
                    info["directories"][dir_path.name] = dir_info
                    info["total_size_mb"] += dir_info["size_mb"]
                    info["file_counts"][dir_path.name] = dir_info["file_count"]
            
            # Find oldest and newest logs
            all_files = []
            for dir_path in [self.response_dir, self.system_dir]:
                if dir_path.exists():
                    all_files.extend(list(dir_path.rglob("*.json")) + list(dir_path.rglob("*.log")))
            
            if all_files:
                oldest_file = min(all_files, key=lambda f: f.stat().st_mtime)
                newest_file = max(all_files, key=lambda f: f.stat().st_mtime)
                
                info["oldest_log"] = {
                    "file": str(oldest_file.relative_to(self.base_log_dir)),
                    "date": datetime.fromtimestamp(oldest_file.stat().st_mtime).isoformat()
                }
                info["newest_log"] = {
                    "file": str(newest_file.relative_to(self.base_log_dir)),
                    "date": datetime.fromtimestamp(newest_file.stat().st_mtime).isoformat()
                }
            
            return info
            
        except Exception as e:
            logger.error(f"Failed to get storage info: {str(e)}")
            return {"error": str(e)}
    
    async def _analyze_directory(self, dir_path: Path) -> Dict[str, Any]:
        """Analyze a directory for size and file count"""
        try:
            total_size = 0
            file_count = 0
            subdirs = []
            
            if dir_path.exists():
                for item in dir_path.rglob("*"):
                    if item.is_file():
                        total_size += item.stat().st_size
                        file_count += 1
                    elif item.is_dir() and item != dir_path:
                        subdirs.append(item.name)
            
            return {
                "size_mb": round(total_size / (1024 * 1024), 2),
                "file_count": file_count,
                "subdirectories": list(set(subdirs))
            }
            
        except Exception as e:
            logger.error(f"Failed to analyze directory {dir_path}: {str(e)}")
            return {"size_mb": 0, "file_count": 0, "subdirectories": []}
    
    async def export_logs(self, date_range: tuple = None, endpoint_types: List[str] = None) -> Path:
        """Export logs to a compressed archive"""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            export_name = f"adobe_aep_logs_export_{timestamp}"
            export_dir = self.base_log_dir / "exports" / export_name
            export_dir.mkdir(parents=True, exist_ok=True)
            
            # Copy relevant log files
            copied_files = 0
            
            for date_dir in self.response_dir.iterdir():
                if date_dir.is_dir():
                    # Check date range if specified
                    if date_range:
                        try:
                            dir_date = datetime.strptime(date_dir.name, "%Y-%m-%d")
                            if not (date_range[0] <= dir_date <= date_range[1]):
                                continue
                        except ValueError:
                            continue
                    
                    # Copy files
                    target_dir = export_dir / "responses" / date_dir.name
                    target_dir.mkdir(parents=True, exist_ok=True)
                    
                    for log_file in date_dir.glob("*.json"):
                        # Check endpoint type filter
                        if endpoint_types and log_file.stem not in endpoint_types:
                            continue
                        
                        shutil.copy2(str(log_file), str(target_dir / log_file.name))
                        copied_files += 1
            
            # Create archive
            archive_path = shutil.make_archive(
                str(export_dir.parent / export_name),
                'zip',
                str(export_dir)
            )
            
            # Cleanup temporary directory
            shutil.rmtree(str(export_dir))
            
            logger.info(f"📦 Exported {copied_files} log files to: {archive_path}")
            return Path(archive_path)
            
        except Exception as e:
            logger.error(f"Failed to export logs: {str(e)}")
            raise
    
    async def cleanup_exports(self, max_age_days: int = 7):
        """Clean up old export files"""
        try:
            exports_dir = self.base_log_dir / "exports"
            if not exports_dir.exists():
                return
            
            cutoff_date = datetime.now() - timedelta(days=max_age_days)
            cleaned_count = 0
            
            for export_file in exports_dir.glob("*.zip"):
                if export_file.stat().st_mtime < cutoff_date.timestamp():
                    export_file.unlink()
                    cleaned_count += 1
            
            logger.info(f"🧹 Cleaned up {cleaned_count} old export files")
            
        except Exception as e:
            logger.error(f"Failed to cleanup exports: {str(e)}")
    
    async def get_log_statistics(self) -> Dict[str, Any]:
        """Get detailed statistics about logs"""
        try:
            stats = {
                "daily_counts": {},
                "endpoint_counts": {},
                "success_rates": {},
                "response_times": [],
                "total_requests": 0,
                "date_range": {
                    "oldest": None,
                    "newest": None
                }
            }
            
            # Analyze response logs
            for date_dir in self.response_dir.iterdir():
                if date_dir.is_dir():
                    date_stats = await self._analyze_date_logs(date_dir)
                    stats["daily_counts"][date_dir.name] = date_stats["total_requests"]
                    
                    for endpoint, count in date_stats["endpoint_counts"].items():
                        stats["endpoint_counts"][endpoint] = stats["endpoint_counts"].get(endpoint, 0) + count
                    
                    for endpoint, rate in date_stats["success_rates"].items():
                        if endpoint not in stats["success_rates"]:
                            stats["success_rates"][endpoint] = []
                        stats["success_rates"][endpoint].append(rate)
                    
                    stats["response_times"].extend(date_stats["response_times"])
                    stats["total_requests"] += date_stats["total_requests"]
            
            # Calculate average success rates
            for endpoint in stats["success_rates"]:
                rates = stats["success_rates"][endpoint]
                stats["success_rates"][endpoint] = sum(rates) / len(rates) if rates else 0
            
            # Calculate response time statistics
            if stats["response_times"]:
                stats["avg_response_time_ms"] = sum(stats["response_times"]) / len(stats["response_times"])
                stats["min_response_time_ms"] = min(stats["response_times"])
                stats["max_response_time_ms"] = max(stats["response_times"])
            else:
                stats["avg_response_time_ms"] = 0
                stats["min_response_time_ms"] = 0
                stats["max_response_time_ms"] = 0
            
            # Date range
            dates = list(stats["daily_counts"].keys())
            if dates:
                stats["date_range"]["oldest"] = min(dates)
                stats["date_range"]["newest"] = max(dates)
            
            return stats
            
        except Exception as e:
            logger.error(f"Failed to get log statistics: {str(e)}")
            return {"error": str(e)}
    
    async def _analyze_date_logs(self, date_dir: Path) -> Dict[str, Any]:
        """Analyze logs for a specific date"""
        try:
            stats = {
                "total_requests": 0,
                "endpoint_counts": {},
                "success_rates": {},
                "response_times": []
            }
            
            for log_file in date_dir.glob("*.json"):
                endpoint_type = log_file.stem
                endpoint_stats = await self._analyze_log_file(log_file)
                
                stats["endpoint_counts"][endpoint_type] = endpoint_stats["request_count"]
                stats["success_rates"][endpoint_type] = endpoint_stats["success_rate"]
                stats["response_times"].extend(endpoint_stats["response_times"])
                stats["total_requests"] += endpoint_stats["request_count"]
            
            return stats
            
        except Exception as e:
            logger.error(f"Failed to analyze date logs: {str(e)}")
            return {"total_requests": 0, "endpoint_counts": {}, "success_rates": {}, "response_times": []}
    
    async def _analyze_log_file(self, log_file: Path) -> Dict[str, Any]:
        """Analyze a single log file"""
        try:
            stats = {
                "request_count": 0,
                "success_count": 0,
                "success_rate": 0,
                "response_times": []
            }
            
            with open(log_file, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Split by separator and parse JSON
            entries = content.split("=" * 80)
            for entry in entries:
                entry = entry.strip()
                if entry:
                    try:
                        log_data = json.loads(entry)
                        stats["request_count"] += 1
                        
                        if log_data.get("success", False):
                            stats["success_count"] += 1
                        
                        execution_time = log_data.get("execution_time_ms")
                        if execution_time is not None:
                            stats["response_times"].append(execution_time)
                            
                    except json.JSONDecodeError:
                        continue
            
            # Calculate success rate
            if stats["request_count"] > 0:
                stats["success_rate"] = (stats["success_count"] / stats["request_count"]) * 100
            
            return stats
            
        except Exception as e:
            logger.error(f"Failed to analyze log file {log_file}: {str(e)}")
            return {"request_count": 0, "success_count": 0, "success_rate": 0, "response_times": []}