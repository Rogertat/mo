"""Contract / exact validation checking for validation runs."""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import uuid
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

import pymysql

from core.validate.common import (  # noqa: F401
    LogCapture,
    MYSQL_CONFIG,
    TimestampFormatter,
    ValidationCancelledError,
)
from core.validate.exact_validation_result import ExactValidationResult


LABEL_EVENT_NAME_IS_MISSING_FOR_S = "Event name is missing for %s"
LABEL_DIMENSION_VALUES_IS_MISSING_FOR_S = "Dimension values is missing for %s"
MSG_DIMENSION_IS_MISSING_FROM_THE_WEBSITE_SINCE_DIMENSION_IS_IN = "Dimension is missing from the Website Since dimension is in the Data layer %s"
MSG_DIMENSION_IS_MISSING_FROM_THE_DATALAYER_SINCE_DIMENSION_IS_I = "Dimension is missing from the Datalayer Since dimension is in the Website %s"

_LEGACY_OUTPUT_LOCK = threading.Lock()
_SUMMARY_REPORT_FILENAME = "summary_report.json"
_ERROR_LOG_FILENAME = "final_Error_log1.json"

class ExactValidationService:
    """
    Enhanced validation service with race condition fixes and auto-validation
    
    Updated: 2024-12-19 - Deployment marker for dev environment sync
    - Fixed constructor cleanup race condition
    - Added fallback data collection for browser failures
    - Aligned basic and exact validation error messages
    """
    
    PAGELOAD_KEY = "PageLoad"
    
    # Constants for summary report keys to avoid duplication
    TOTAL_PAGES_KEY = "Total Number of Page"
    FAILED_PAGES_KEY = "Failed Status (no. of pages)"
    PASSED_PAGES_KEY = "Passed Status (no. of pages)"
    
    # Constant for validation trigger field
    DATALAYER_TRIGGER_KEY = "Datalayer Trigger"
    
    # Constant for event name to avoid duplication
    PAGE_LOAD_EVENT = "Page Load"
    # Accept common page load aliases (GTM often uses `pageLoad`)
    PAGE_LOAD_EVENT_ALIASES = {
        "page load",
        "pageload",
        "pageloaded",
        "pageLoad",
        "PageLoad",
        "page_load",
        "pageview",
        "page_view",
    }
    
    # Error message constants to avoid duplication
    PAGELOAD_MISSING_ERROR = "PageLoad is missing in the Url"
    FORMLOAD_MISSING_ERROR = "Formload is missing since it is form page"
    FORMSTART_MISSING_ERROR = "FormStart is missing since it is form page"
    # Synthetic URL when no per-page payload exists (aligns with GTM validation service)
    GLOBAL_ISSUE_URL = "__global__"

    def __init__(
        self,
        log_capture=None,
        *,
        audit_session_id: Optional[str] = None,
        write_output_files: bool = False,
        output_dir: Optional[str] = None,
    ):
        self.summary = []
        self.negative_log = []
        self.log_capture = log_capture
        self.audit_session_id = str(audit_session_id).strip() if audit_session_id else None
        self.output_dir = str(output_dir).strip() if output_dir else None
        self.write_output_files = bool(write_output_files or self.output_dir)
        self.last_result: Optional[ExactValidationResult] = None
        # Don't clean up files in constructor - this causes race conditions
        # Files will be cleaned up right before generation instead

    @staticmethod
    def _safe_session_id(audit_session_id: str) -> str:
        cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", str(audit_session_id or "").strip())
        return cleaned or "anonymous"

    def _output_directory(self) -> Optional[Path]:
        if not self.write_output_files:
            return None
        if self.output_dir:
            return Path(self.output_dir)
        if self.audit_session_id:
            return Path("output") / self._safe_session_id(self.audit_session_id)
        return Path("output")

    def _cleanup_previous_results(self):
        """Clean prior result files in this service's output directory only."""
        output_dir = self._output_directory()
        if output_dir is None:
            return
        try:
            files_to_clean = [_SUMMARY_REPORT_FILENAME, _ERROR_LOG_FILENAME]
            for file_name in files_to_clean:
                file_path = output_dir / file_name
                if file_path.exists():
                    try:
                        file_path.unlink()
                        print(f"DEBUG: Cleaned up previous result file: {file_path}")
                    except Exception as cleanup_error:
                        print(f"DEBUG: Could not clean up {file_path}: {cleanup_error}")
        except Exception as e:
            print(f"DEBUG: Error during cleanup: {str(e)}")
            # Don't fail validation if cleanup fails

    def _write_output_artifacts(
        self,
        grouped_output: Dict[str, Any],
        summary_rows: List[Dict[str, Any]],
    ) -> Optional[Dict[str, str]]:
        output_dir = self._output_directory()
        if output_dir is None:
            return None

        def _write() -> Dict[str, str]:
            output_dir.mkdir(parents=True, exist_ok=True)
            error_path = output_dir / _ERROR_LOG_FILENAME
            summary_path = output_dir / _SUMMARY_REPORT_FILENAME
            with open(error_path, "w", encoding="utf-8") as handle:
                json.dump(grouped_output, handle, indent=2, ensure_ascii=False)
            with open(summary_path, "w", encoding="utf-8") as handle:
                json.dump(summary_rows, handle, indent=2, ensure_ascii=False)
            return {
                "error_log": str(error_path),
                "summary_report": str(summary_path),
            }

        if self.audit_session_id:
            return _write()

        with _LEGACY_OUTPUT_LOCK:
            self._cleanup_previous_results()
            return _write()

    def _get_project_data(self, project_id: int, total_pages: int, scanned_pages: int):
        """Get project data from database with error handling"""
        try:
            # Debug environment variables
            if MYSQL_CONFIG:
                db_host = (MYSQL_CONFIG.get("host") or "").strip()
                db_user = (MYSQL_CONFIG.get("user") or "").strip()
                db_password = MYSQL_CONFIG.get("password") or ""
                db_name = (MYSQL_CONFIG.get("database") or "acc_xdr").strip()
            else:
                db_host = (os.environ.get("DB_HOST") or "").strip()
                db_user = (os.environ.get("DB_USER") or "").strip()
                db_password = os.environ.get("DB_PASSWORD") or ""
                db_name = (os.environ.get("DB_NAME") or "acc_xdr").strip()

            if isinstance(db_password, str):
                db_password = db_password.strip().strip('"').strip("'")

            print(f"DEBUG: DB_HOST = {db_host}")
            print(f"DEBUG: DB_PASSWORD = {'***' if db_password else 'None'}")
            print(f"DEBUG: Attempting to connect to database with project_id: {project_id}")

            if not db_host or not db_user or not db_password:
                raise ValueError("Database credentials not configured (DB_HOST/DB_USER/DB_PASSWORD)")
            
            connection = pymysql.connect(
                host=db_host,
                user=db_user,
                password=db_password,
                database=db_name
            )
            cursor = connection.cursor()

            sql_query = f"SELECT * FROM {db_name}.projects where id=%s"
            cursor.execute(sql_query, (project_id,))
            row = cursor.fetchone()

            if row is None:
                print("ERROR: No project found with ID: %s" % project_id)
                connection.close()
                msg = "No project found for id %s" % project_id
                return None, self._generate_failure_summary(total_pages, scanned_pages, msg)

            print("SUCCESS: Project found. Row length: %s" % len(row))
            
            # Check if columns 16 and 17 exist and have data
            res_output = row[16] if len(row) > 16 and row[16] else '{"events": []}'
            res_output1 = row[17] if len(row) > 17 and row[17] else '{"goals": []}'
            
            print("INFO: Column 16 (res_output): %s" % res_output)
            print("INFO: Column 17 (res_output1): %s" % res_output1)

            connection.close()
            print("DEBUG: Successfully got project data, will use _generate_exact_summary")
            return (res_output, res_output1), None

        except Exception as db_error:
            print("DATABASE ERROR: %s" % str(db_error))
            print("DEBUG: Database connection failed, returning failure summary")
            msg = "Database error while loading project: %s" % str(db_error)
            return None, self._generate_failure_summary(total_pages, scanned_pages, msg)

    def _safe_json_loads(self, value, *, default):
        """Best-effort JSON parsing for DB + web capture values."""
        if value is None:
            return default
        # Already structured
        if isinstance(value, (dict, list)):
            return value
        # Common MySQL drivers may return byte strings
        if isinstance(value, (bytes, bytearray)):
            try:
                value = value.decode("utf-8", errors="replace")
            except Exception:
                return default
        # Only attempt json.loads on strings
        if isinstance(value, str):
            s = value.strip()
            if not s:
                return default
            try:
                return json.loads(s)
            except Exception:
                return default
        # Anything else (e.g., int) is not valid JSON input
        return default

    def _parse_validation_data(self, res_output: str, res_output1: str, total_pages: int, scanned_pages: int):
        """Parse JSON data with error handling"""
        try:
            data_layers = self._safe_json_loads(res_output, default={"events": []})
            excel_layers = self._safe_json_loads(res_output1, default={"goals": []})

            data_layer = data_layers.get("events", []) if isinstance(data_layers, dict) else []
            excel_layer = excel_layers.get("goals", []) if isinstance(excel_layers, dict) else []
            
            return data_layer, excel_layer, None

        except json.JSONDecodeError as json_error:
            print("JSON PARSE ERROR: %s" % str(json_error))
            msg = "Invalid project configuration JSON: %s" % str(json_error)
            return None, None, self._generate_failure_summary(total_pages, scanned_pages, msg)

    def _effective_summary_page_total(self, web_data: str, total_pages: int) -> int:
        try:
            wdl = self._safe_json_loads(
                web_data.replace("'", '"') if isinstance(web_data, str) else web_data,
                default={},
            )
            if isinstance(wdl, dict) and len(wdl) > 0:
                return len(wdl)
        except (json.JSONDecodeError, TypeError, ValueError):
            pass
        return total_pages

    def _log_web_data_info(self, web_data: str, data_layer, excel_layer):
        """Log web data processing information"""
        print(f"🔍 _process_web_data: Starting with web_data length: {len(web_data)}")
        print(f"🔍 _process_web_data: data_layer has {len(data_layer) if data_layer else 0} items")
        print(f"🔍 _process_web_data: excel_layer has {len(excel_layer) if excel_layer else 0} items")

    def _get_data_layer_status(self, data_layer):
        """Get data layer status description"""
        if not data_layer:
            return 'None'
        return 'empty' if len(data_layer) == 0 else f'{len(data_layer)} items'

    def _get_excel_layer_status(self, excel_layer):
        """Get excel layer status description"""
        if not excel_layer:
            return 'None'
        return 'empty' if len(excel_layer) == 0 else f'{len(excel_layer)} items'

    def _choose_validation_method(self, web_data_layers, data_layer, excel_layer):
        """Choose and run appropriate validation method"""
        if data_layer and excel_layer:
            # Full validation with database config
            print(" INFO: Running full validation with database config")
            print("🔍 DEBUG [ENV]: Environment check - Running EXACT validation")
            print(f"🔍 Sample data_layer items: {data_layer[:2] if len(data_layer) > 0 else 'None'}")
            print(f"🔍 Sample excel_layer items: {excel_layer[:2] if len(excel_layer) > 0 else 'None'}")
            self._run_exact_validation(web_data_layers, data_layer, excel_layer)
        else:
            # Basic validation without database config
            print("⚠️ WARNING: Missing database config, running basic validation")
            print("🔍 DEBUG [ENV]: Environment check - Running BASIC validation")
            data_layer_status = self._get_data_layer_status(data_layer)
            excel_layer_status = self._get_excel_layer_status(excel_layer)
            print(f"🔍 data_layer is {data_layer_status}")
            print(f"🔍 excel_layer is {excel_layer_status}")
            self._run_basic_validation(web_data_layers)

    def _process_web_data(self, web_data: str, data_layer, excel_layer):
        """Process web data and run validation"""
        try:
            self._log_web_data_info(web_data, data_layer, excel_layer)
            
            web_data_layers = self._safe_json_loads(
                web_data.replace("'", '"') if isinstance(web_data, str) else web_data,
                default={},
            )
            print(" SUCCESS: Successfully parsed web_data_layers with %s URLs" % len(web_data_layers))
            
            if web_data_layers:
                print(f"🔍 Sample URLs from web_data_layers: {list(web_data_layers.keys())[:3]}")
                self._choose_validation_method(web_data_layers, data_layer, excel_layer)
            else:
                print("⚠️ WARNING: No web data found, skipping validation")
                print(f"🔍 web_data_layers content: {web_data_layers}")
                self.negative_log.append({
                    "url": self.GLOBAL_ISSUE_URL,
                    "issue": "No page data collected for validation.",
                })

        except json.JSONDecodeError as web_data_error:
            print("❌ WEB DATA PARSE ERROR: %s" % str(web_data_error))
            print(f"🔍 Failed to parse web_data: {web_data[:200]}...")
            self.negative_log.append({
                "url": self.GLOBAL_ISSUE_URL,
                "issue": "Web capture data is not valid JSON: %s" % str(web_data_error),
            })
    
    def _check_pageload_event(self, value):
        """Check if pageLoad event exists in console data"""
        if "console_data" not in value or not value["console_data"]:
            return False
        
        for console_data_value in value["console_data"]:
            ev = console_data_value.get("event")
            if ev == self.PAGE_LOAD_EVENT:
                return True
            # Normalize and match aliases (case/spacing/underscore)
            if isinstance(ev, str):
                norm = ev.strip().lower().replace("_", " ")
                norm = " ".join(norm.split())
                if norm in {a.strip().lower().replace("_", " ") for a in self.PAGE_LOAD_EVENT_ALIASES}:
                    return True
        return False

    def _check_form_event(self, value, event_name):
        """Check if specific form event exists in console data"""
        if "console_data" not in value or not value["console_data"]:
            return False
        
        for console_data_value in value["console_data"]:
            if console_data_value.get("event") == event_name:
                return True
        return False

    def _add_dimension_missing_errors(self, key, value):
        """Add dimension missing errors for form events"""
        if "console_data" not in value or not value["console_data"]:
            return
            
        for console_data_value in value["console_data"]:
            event_name = console_data_value.get("event")
            if event_name in ["formLoad", "formStart"]:
                data = {"url": key, "issue": f"Dimension is missing from the Website Since dimension is in the Data layer for {event_name}"}
                self.negative_log.append(data)

    def _add_pageload_dimension_missing_errors(self, key, value):
        """Add dimension missing errors for pageLoad events"""
        if "console_data" not in value or not value["console_data"]:
            return
            
        for console_data_value in value["console_data"]:
            event_name = console_data_value.get("event")
            if event_name == self.PAGE_LOAD_EVENT:
                data = {"url": key, "issue": f"Dimension is missing from the Website Since dimension is in the Data layer for {event_name}"}
                self.negative_log.append(data)

    def _validate_page_load_basic(self, key, value):
        """Validate PageLoad event in basic validation"""
        if not self._check_pageload_event(value):
            data = {"url": key, "issue": self.PAGELOAD_MISSING_ERROR}
            self.negative_log.append(data)
        else:
            # Check for dimension missing errors in pageLoad events
            self._add_pageload_dimension_missing_errors(key, value)

    def _validate_form_basic(self, key, value):
        """Validate form events in basic validation"""
        if "formtype" not in value or not value.get("formtype") or len(value["formtype"]) == 0:
            return
            
        if value["formtype"][0].get("Form") != "Yes":
            return
            
        # FormLoad validation
        if not self._check_form_event(value, "formLoad"):
            data = {"url": key, "issue": self.FORMLOAD_MISSING_ERROR}
            self.negative_log.append(data)
        
        # FormStart validation
        if not self._check_form_event(value, "formStart"):
            data = {"url": key, "issue": self.FORMSTART_MISSING_ERROR}
            self.negative_log.append(data)
        
        # Add dimension missing errors
        self._add_dimension_missing_errors(key, value)

    def _run_basic_validation(self, web_data_layers):
        """Run basic validation when database config is missing - matches exact validation errors"""
        print("INFO: Running basic validation without database config (matching exact validation errors)")
        
        for key, value in web_data_layers.items():
            self._validate_page_load_basic(key, value)
            self._validate_form_basic(key, value)
        
        print("INFO: Basic validation completed, found %s issues (matching exact validation format)" % len(self.negative_log))

    def _log_completion(self, total_pages: int):
        """Log validation completion"""
        if self.log_capture:
            self.log_capture.add_log("INFO:  Data validation completed successfully")
            
            # Count pages with errors for final log
            failed_count = len(set(item['url'] for item in self.negative_log)) if self.negative_log else 0
            self.log_capture.add_log("INFO: Validation completed: %s pages tested, %s pages with errors" % (total_pages, failed_count))
            self.log_capture.add_log("SUCCESS: Analytics testing job completed successfully!")

    async def validate_data(self, total_pages: int, scanned_pages: int, web_data: str, project_id: int):
        try:
            self.summary = []
            self.negative_log = []
            print(f"🚀 VALIDATION START: project_id={project_id}, total_pages={total_pages}, scanned_pages={scanned_pages}")
            print(f"🔍 WEB_DATA received: {web_data[:200]}..." if len(str(web_data)) > 200 else f"🔍 WEB_DATA received: {web_data}")
            
            if self.log_capture:
                self.log_capture.add_log("INFO:  Validator created with config path: /app")
            
            # Handle None or empty web_data
            if not web_data or web_data == "None":
                print("⚠️ WARNING: web_data is None or empty, setting to empty dict")
                web_data = "{}"
            
            # Get project data from database
            print("📊 STEP 1: Getting project data from database...")
            project_data, error_result = self._get_project_data(project_id, total_pages, scanned_pages)
            if error_result:
                print("❌ STEP 1 FAILED: Database error, returning default summary")
                return error_result
            
            print(" STEP 1 SUCCESS: Got project data from database")
            res_output, res_output1 = project_data
            
            # Parse validation data
            print("📋 STEP 2: Parsing validation data...")
            print(f"🔍 res_output (events): {res_output[:100]}..." if len(str(res_output)) > 100 else f"🔍 res_output (events): {res_output}")
            print(f"🔍 res_output1 (goals): {res_output1[:100]}..." if len(str(res_output1)) > 100 else f"🔍 res_output1 (goals): {res_output1}")
            
            data_layer, excel_layer, parse_error = self._parse_validation_data(res_output, res_output1, total_pages, scanned_pages)
            if parse_error:
                print("❌ STEP 2 FAILED: JSON parsing error, returning default summary")
                return parse_error
            
            print(f" STEP 2 SUCCESS: Parsed data_layer={len(data_layer) if data_layer else 0} items, excel_layer={len(excel_layer) if excel_layer else 0} items")
            
            # Process web data and run validation
            print("🔍 STEP 3: Processing web data and running validation...")
            print(f"📊 Before validation: negative_log has {len(self.negative_log)} items")
            
            self._process_web_data(web_data, data_layer, excel_layer)
            
            print(f"📊 After validation: negative_log has {len(self.negative_log)} items")
            if self.negative_log:
                print("🔍 Sample negative_log items:")
                for i, item in enumerate(self.negative_log[:3]):  # Show first 3 items
                    print(f"  {i+1}. {item}")
            else:
                print("⚠️ WARNING: negative_log is empty - no validation errors found!")
            
            summary_total = self._effective_summary_page_total(web_data, total_pages)
            if self.log_capture:
                self.log_capture.add_log(
                    "INFO: Summary page total=%s (from capture keys or crawl count=%s)"
                    % (summary_total, total_pages)
                )

            # Log completion
            self._log_completion(summary_total)

            # Generate summary
            print("📋 STEP 4: Generating summary...")
            results = self._generate_exact_summary(total_pages, scanned_pages, summary_total)
            print(f" VALIDATION COMPLETE: Generated summary with {results.get('failed_pages', 0)} failed pages")
            print(f"🔍 DEBUG [ENV]: validate_data returning: {results}")
            return results

        except Exception as e:
            print("❌ VALIDATION ERROR: %s" % str(e))
            print("🔍 DEBUG [ENV]: Validation failed, falling back to default summary")
            print(f"🔍 DEBUG [ENV]: negative_log before fallback: {len(self.negative_log)} items")
            print(f"🔍 DEBUG [ENV]: Exception type: {type(e).__name__}")
            print("🔍 DEBUG [ENV]: Exception traceback:")
            import traceback
            traceback.print_exc()
            logging.error("Error in validation: %s", e)
            return self._generate_failure_summary(total_pages, scanned_pages, str(e))

    def _validate_form_load(self, key, value, data_layer, excel_layer, console_data_value):
        """Validate form load events"""
        if "formload" in str(data_layer).lower():
            for xdr_data_vaue in data_layer:
                if xdr_data_vaue["event"] == console_data_value["event"]:
                    form_load_dimension = xdr_data_vaue["form"]
                    if all(str(k).lower() in str(form_load_dimension).lower() for k in console_data_value["form"].keys()):
                        if all(str(k).lower() in str(console_data_value["form"]).lower() for k in form_load_dimension.keys()):
                            if all(str(v).strip() != "" for v in console_data_value["form"].values()):
                                for xdr_coredb_value in excel_layer:
                                    if xdr_coredb_value[self.DATALAYER_TRIGGER_KEY] == "Form Load":
                                        if (xdr_coredb_value["Event"]) in value["event_name_tracking"]:
                                            # Event found in tracking - validation successful
                                            continue
                                        else:
                                            data = {"url": key, "issue": LABEL_EVENT_NAME_IS_MISSING_FOR_S % console_data_value['event']}
                                            self.negative_log.append(data)
                            else:
                                data = {"url": key, "issue": LABEL_DIMENSION_VALUES_IS_MISSING_FOR_S % console_data_value['event']}
                                self.negative_log.append(data)
                        else:
                            data = {"url": key, "issue": "Dimension is missing from the Website Since dimension is in the Data layer for %s" % xdr_data_vaue['event']}
                            self.negative_log.append(data)
                    else:
                        data = {"url": key, "issue": "Dimension is missing from the Datalayer Since dimension is in the Website for %s" % xdr_data_vaue['event']}
                        self.negative_log.append(data)
        else:
            data = {"url": key, "issue": self.FORMLOAD_MISSING_ERROR}
            self.negative_log.append(data)

    def _validate_form_start(self, key, value, data_layer, excel_layer, console_data_value):
        """Validate form start events"""
        if "formstart" in str(data_layer).lower():
            for xdr_data_vaue in data_layer:
                if xdr_data_vaue["event"] == console_data_value["event"]:
                    form_load_dimension = xdr_data_vaue["form"]
                    if all(str(k).lower() in str(form_load_dimension).lower() for k in console_data_value["form"].keys()):
                        if all(str(k).lower() in str(console_data_value["form"]).lower() for k in form_load_dimension.keys()):
                            if all(str(v).strip() != "" for v in console_data_value["form"].values()):
                                for xdr_coredb_value in excel_layer:
                                    if xdr_coredb_value[self.DATALAYER_TRIGGER_KEY] == "Form Load":
                                        if (xdr_coredb_value["Event"]) in value["event_name_tracking"]:
                                            # Event found in tracking - validation successful
                                            continue
                                        else:
                                            data = {"url": key, "issue": LABEL_EVENT_NAME_IS_MISSING_FOR_S % console_data_value['event']}
                                            self.negative_log.append(data)
                            else:
                                data = {"url": key, "issue": LABEL_DIMENSION_VALUES_IS_MISSING_FOR_S % console_data_value['event']}
                                self.negative_log.append(data)
                        else:
                            data = {"url": key, "issue": MSG_DIMENSION_IS_MISSING_FROM_THE_WEBSITE_SINCE_DIMENSION_IS_IN % xdr_data_vaue['event']}
                            self.negative_log.append(data)
                    else:
                        data = {"url": key, "issue": MSG_DIMENSION_IS_MISSING_FROM_THE_DATALAYER_SINCE_DIMENSION_IS_I % xdr_data_vaue['event']}
                        self.negative_log.append(data)
        else:
            data = {"url": key, "issue": "FormStart is missing since it is form page"}
            self.negative_log.append(data)

    def _validate_internal_campaign_clicks(self, key, value, data_layer, excel_layer):
        """Validate internal campaign clicks"""
        if "internalcampaign" in str(data_layer).lower():
            for xdr_data_vaue in data_layer:
                if xdr_data_vaue["event"] == "internalcampaignClick":
                    xdr_cta_dimension = xdr_data_vaue.get("internalCampaign", xdr_data_vaue.get("cta", {}))
                    for internal_click in value["internal_campaign_clicks"]:
                        if all(str(k).lower() in str(xdr_cta_dimension).lower() for k in internal_click["data"]["internalCampaign"].keys() if k != "href"):
                            if all(str(k).lower() in str(internal_click["data"]["internalCampaign"]).lower() for k in xdr_cta_dimension.keys() if k != "href"):
                                if all(str(v).strip() != "" for k, v in internal_click["data"]["internalCampaign"].items() if k != "href"):
                                    for xdr_coredb_value in excel_layer:
                                        if xdr_coredb_value[self.DATALAYER_TRIGGER_KEY] == "Internal Campaign Click":
                                            if (xdr_coredb_value["Event"]) in value["event_name_tracking"]:
                                                # Event found in tracking - validation successful
                                                continue
                                            else:
                                                data = {"url": key, "issue": "Event name is missing for CTA:%s" % str(internal_click)}
                                                self.negative_log.append(data)
                                else:
                                    data = {"url": key, "issue": LABEL_DIMENSION_VALUES_IS_MISSING_FOR_S % str(internal_click)}
                                    self.negative_log.append(data)
                            else:
                                data = {"url": key, "issue": MSG_DIMENSION_IS_MISSING_FROM_THE_WEBSITE_SINCE_DIMENSION_IS_IN % str(internal_click)}
                                self.negative_log.append(data)
                        else:
                            data = {"url": key, "issue": MSG_DIMENSION_IS_MISSING_FROM_THE_DATALAYER_SINCE_DIMENSION_IS_I % str(internal_click)}
                            self.negative_log.append(data)
        else:
            data = {"url": key, "issue": "Internal campaign clicks is missing in the datalayer"}
            self.negative_log.append(data)

    def _validate_no_interaction_clicks(self, key, value):
        """Validate no interaction clicks"""
        href = []
        print(value["no_interaction_clicks"])
        for no_click in value["no_interaction_clicks"]:
            href.append({"href": no_click["href"], "text": no_click["txt"]})

        # Remove duplicates
        seen = set()
        unique_href = []
        for item in href:
            identifier = json.dumps(item, sort_keys=True)
            if identifier not in seen:
                seen.add(identifier)
                unique_href.append(item)

        link_descriptions = ['%s (%s)' % (x["text"], x["href"]) for x in unique_href]

        data = {
            "url": key,
            "issue": "No Button interaction for these links: %s from the URL" % link_descriptions
        }
        self.negative_log.append(data)

    def _validate_page_load(self, key, value, data_layer, excel_layer, console_data_value):
        """Validate page load events"""
        if "pageload" in str(data_layer).lower():
            for xdr_data_vaue in data_layer:
                if xdr_data_vaue["event"] == console_data_value["event"]:
                    page_load_dimension = xdr_data_vaue["pageInfo"]
                    if all(str(k).lower() in str(page_load_dimension).lower() for k in console_data_value["pageInfo"].keys()):
                        if all(str(k).lower() in str(console_data_value["form"]).lower() for k in page_load_dimension.keys()):
                            if all(str(v).strip() != "" for v in console_data_value["pageInfo"].values()):
                                for xdr_coredb_value in excel_layer:
                                    if xdr_coredb_value[self.DATALAYER_TRIGGER_KEY] == self.PAGE_LOAD_EVENT:
                                        if (xdr_coredb_value["Event"]) in value["event_name_tracking"]:
                                            # Event found in tracking - validation successful
                                            continue
                                        else:
                                            data = {"url": key, "issue": LABEL_EVENT_NAME_IS_MISSING_FOR_S % console_data_value['event']}
                                            self.negative_log.append(data)
                            else:
                                data = {"url": key, "issue": LABEL_DIMENSION_VALUES_IS_MISSING_FOR_S % console_data_value['pageInfo']}
                                self.negative_log.append(data)
                        else:
                            data = {"url": key, "issue": MSG_DIMENSION_IS_MISSING_FROM_THE_WEBSITE_SINCE_DIMENSION_IS_IN % console_data_value['pageInfo']}
                            self.negative_log.append(data)
                    else:
                        data = {"url": key, "issue": MSG_DIMENSION_IS_MISSING_FROM_THE_DATALAYER_SINCE_DIMENSION_IS_I % console_data_value['pageInfo']}
                        self.negative_log.append(data)
        else:
            data = {"url": key, "issue": "PageLoad is missing in the Url"}
            self.negative_log.append(data)

    def _run_exact_validation(self, web_data_layers, data_layer, excel_layer):
        """Run the complete validation logic from jsonvalidation.py"""
        
        for key, value in web_data_layers.items():
            
            # Form validation
            if value["formtype"][0]["Form"] == "Yes":
                # FormLoad validation
                if "formload" in str(value["console_data"]).lower():
                    for console_data_value in value["console_data"]:
                        if console_data_value["event"] == "formLoad":
                            self._validate_form_load(key, value, data_layer, excel_layer, console_data_value)
                else:
                    data = {"url": key, "issue": self.FORMLOAD_MISSING_ERROR}
                    self.negative_log.append(data)

                # FormStart validation
                if "formstart" in str(value["console_data"]).lower():
                    for console_data_value in value["console_data"]:
                        if console_data_value["event"] == "formStart":
                            self._validate_form_start(key, value, data_layer, excel_layer, console_data_value)
                else:
                    data = {"url": key, "issue": self.FORMSTART_MISSING_ERROR}
                    self.negative_log.append(data)

            # Internal campaign clicks validation
            if "internal_campaign_clicks" in str(value):
                self._validate_internal_campaign_clicks(key, value, data_layer, excel_layer)
                
            # No interaction clicks validation
            if "no_interaction_clicks" in str(value):
                self._validate_no_interaction_clicks(key, value)

            # PageLoad validation
            if "page load" in str(value["console_data"]).lower():
                for console_data_value in value["console_data"]:
                    if console_data_value["event"] == self.PAGE_LOAD_EVENT:
                        self._validate_page_load(key, value, data_layer, excel_layer, console_data_value)
            else:
                data = {"url": key, "issue": self.PAGELOAD_MISSING_ERROR}
                self.negative_log.append(data)

    def _generate_failure_summary(self, total_pages: int, scanned_pages: int, issue: str) -> dict:
        self.summary = []
        count = total_pages if total_pages > 0 else 1
        logging.error("Validation aborted: %s", issue)
        if self.log_capture:
            self.log_capture.add_log("ERROR: Validation could not complete: %s" % issue)
        grouped = {"__validation__": [{"issue": issue}]}
        summary_rows = [{
            self.TOTAL_PAGES_KEY: str(count),
            self.FAILED_PAGES_KEY: str(count),
            self.PASSED_PAGES_KEY: "0",
        }]
        output_paths = None
        if self.write_output_files:
            output_paths = self._write_output_artifacts(grouped, summary_rows)
        self.summary = list(summary_rows)
        result = ExactValidationResult(
            total_pages=count,
            scanned_pages=scanned_pages,
            failed_pages=count,
            passed_pages=0,
            issues_count=1,
            negative_log=list(self.negative_log),
            summary_rows=summary_rows,
            grouped_errors=grouped,
            audit_session_id=self.audit_session_id,
            output_paths=output_paths,
        )
        self.last_result = result
        return result.to_legacy_dict()

    def _generate_exact_summary(
        self, total_pages: int, scanned_pages: int, summary_page_total: int | None = None
    ):
        """Generate exact summary like original"""
        denom = summary_page_total if summary_page_total is not None else total_pages

        print("SUCCESS: Validation completed. Found %s issues" % len(self.negative_log))
        print(f"🔍 DEBUG [ENV]: negative_log contents: {self.negative_log[:5]}...")  # Show first 5 errors
        print(f"🔍 DEBUG [ENV]: negative_log length: {len(self.negative_log)}")
        print(f"🔍 DEBUG [ENV]: negative_log type: {type(self.negative_log)}")

        failed_pages = 0
        passed_pages = denom
        grouped_output: Dict[str, Any] = {}

        if len(self.negative_log) != 0:
            grouped_data = defaultdict(list)

            for item in self.negative_log:
                url = item['url']
                issue = item['issue']

                # Check if issue already exists for the URL
                if issue not in [i['issue'] for i in grouped_data[url]]:
                    grouped_data[url].append({'issue': issue})

            grouped_output = dict(grouped_data)
            urls_with_issues = set(grouped_output.keys())
            if urls_with_issues == {self.GLOBAL_ISSUE_URL}:
                failed_pages = denom if denom > 0 else 1
                passed_pages = 0
            else:
                failed_pages = len(grouped_output)
                passed_pages = max(0, denom - failed_pages)

            summary_rows = [{
                self.TOTAL_PAGES_KEY: str(denom),
                self.FAILED_PAGES_KEY: str(failed_pages),
                self.PASSED_PAGES_KEY: str(passed_pages),
            }]
            self.summary = list(summary_rows)
        else:
            summary_rows = [{
                self.TOTAL_PAGES_KEY: str(denom),
                self.FAILED_PAGES_KEY: "0",
                self.PASSED_PAGES_KEY: str(denom),
            }]
            self.summary = list(summary_rows)

        output_paths = None
        if self.write_output_files:
            output_paths = self._write_output_artifacts(grouped_output, self.summary)
            if output_paths:
                print("SUCCESS: Summary report saved to %s" % output_paths.get("summary_report"))

        result = ExactValidationResult(
            total_pages=denom,
            scanned_pages=scanned_pages,
            failed_pages=failed_pages if len(self.negative_log) != 0 else 0,
            passed_pages=passed_pages if len(self.negative_log) != 0 else denom,
            issues_count=len(self.negative_log),
            negative_log=list(self.negative_log),
            summary_rows=list(self.summary),
            grouped_errors=grouped_output,
            audit_session_id=self.audit_session_id,
            output_paths=output_paths,
        )
        self.last_result = result
        legacy = result.to_legacy_dict()
        print(f"🔍 DEBUG [ENV]: _generate_exact_summary returning: {legacy}")
        return legacy

# Global log capture instance
log_capture = LogCapture()

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

# Add custom handler to capture logs
class CustomLogHandler(logging.Handler):
    def emit(self, record):
        log_capture.add_log("%s: %s" % (record.levelname, record.getMessage()))

custom_handler = CustomLogHandler()
logger.addHandler(custom_handler)

# Ensure default output directory exists
os.makedirs("output", exist_ok=True)

# Step 2.8 — architecture §5 / Appendix F.3 preferred name
ContractChecker = ExactValidationService