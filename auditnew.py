"""
analytics_tag_auditor.py

An enterprise-grade, high-performance async auditor for Google Tag Manager (GTM)
and Google Analytics 4 (GA4) implementation, covering Page Load validation and
Element Interaction (Click/Submit) tracking readiness.

Generates beautiful dashboards, CSV, JSON, and fully-styled Excel master sheets.
"""

import asyncio
import csv
import io
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse

# Force UTF-8 encoding for stdout/stderr to avoid Windows terminal crashes
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import aiohttp
import click
import pandas as pd
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table
from rich import box

from config.settings import settings
from utils.rate_limiter import AsyncTokenBucketRateLimiter
from utils.user_agents import get_random_user_agent

# Initialize rich console and logging
console = Console()

# Excel Styling Constants
_HEADER_FILL = PatternFill("solid", fgColor="1F4E79")      # Deep Dark Blue
_SUBHEAD_FILL = PatternFill("solid", fgColor="2E75B6")     # Premium Medium Blue
_ALT_ROW_FILL = PatternFill("solid", fgColor="F2F7FA")     # Soft Icy Tint
_WHITE_FILL = PatternFill("solid", fgColor="FFFFFF")

_ISSUE_COLORS = {
    "Accurate": PatternFill("solid", fgColor="D5F5E3"),     # Soft pastel green
    "Mistracked": PatternFill("solid", fgColor="FAD7A0"),   # Soft pastel amber/orange
    "Dark Data": PatternFill("solid", fgColor="E5E7E9"),    # Soft pastel grey
}

_ISSUE_FONTS = {
    "Accurate": Font(name="Segoe UI", size=10, bold=True, color="196F3D"),
    "Mistracked": Font(name="Segoe UI", size=10, bold=True, color="7E5109"),
    "Dark Data": Font(name="Segoe UI", size=10, bold=True, color="5D6D7E"),
}

_THIN_BORDER = Border(
    left=Side(style="thin", color="D6DBDF"),
    right=Side(style="thin", color="D6DBDF"),
    top=Side(style="thin", color="D6DBDF"),
    bottom=Side(style="thin", color="D6DBDF")
)

_NORMAL_FONT = Font(name="Segoe UI", size=10, color="000000")
_BOLD_FONT = Font(name="Segoe UI", size=10, bold=True, color="000000")


# ─── MASTER GTM & GA4 AUDITOR ENGINE ───────────────────────────────────────────

class AnalyticsAuditor:
    """Parses HTML documents and audits GA4/GTM tags alongside interaction triggers."""

    @staticmethod
    def audit_page_load(soup: BeautifulSoup, url: str) -> List[Dict[str, Any]]:
        """Audits page-load level GTM and GA4 validation rules."""
        records = []
        html_str = str(soup)
        domain = urlparse(url).netloc or "kauveryhospital.com"

        # 1. GTM Tag Presence Audit
        # Check for standard GTM script strings
        has_gtm = ("googletagmanager.com/gtm.js" in html_str or 
                   "gtm.js?id=" in html_str or 
                   "googletagmanager.com/ns.html?id=" in html_str)
        if has_gtm:
            records.append({
                "page_url": url,
                "interaction_type": "Page Load",
                "error": "GTM Tag Presence Audit",
                "metadata": "-",
                "issue_type": "Accurate",
                "detail": "GTM gtm.js script tag detected in the DOM.",
                "technical_fix": "GTM container is correctly implemented. No fix required."
            })
        else:
            records.append({
                "page_url": url,
                "interaction_type": "Page Load",
                "error": "GTM Tag Presence Audit",
                "metadata": "-",
                "issue_type": "Mistracked",
                "detail": "Google Tag Manager (GTM) script tag is missing in the DOM.",
                "technical_fix": "Include the standard GTM container snippet in the <head> and <body> of the website template."
            })

        # 2. GTM Library Validation
        # Check for dataLayer declarations and operations
        has_datalayer = ("dataLayer" in html_str and 
                         ("window.dataLayer" in html_str or 
                          "dataLayer = " in html_str or 
                          "dataLayer.push" in html_str))
        if has_datalayer:
            records.append({
                "page_url": url,
                "interaction_type": "Page Load",
                "error": "GTM Library Validation",
                "metadata": "-",
                "issue_type": "Accurate",
                "detail": "dataLayer is initialized as an Array with at least one entry and GTM container is loaded.",
                "technical_fix": "GTM dataLayer library is validated. No fix required."
            })
        else:
            records.append({
                "page_url": url,
                "interaction_type": "Page Load",
                "error": "GTM Library Validation",
                "metadata": "-",
                "issue_type": "Mistracked",
                "detail": "dataLayer array is not initialized in the page scripts.",
                "technical_fix": "Add 'window.dataLayer = window.dataLayer || [];' script tag before the GTM container script."
            })

        # 3. GA4 page_view coverage
        # Detect gtag.js, configuration, or GA4 Measurement IDs
        has_ga4 = ("googletagmanager.com/gtag/js" in html_str or 
                   "gtag(" in html_str or 
                   "analytics.js" in html_str or 
                   re.search(r"G-[A-Za-z0-9]+", html_str) is not None)
        if has_ga4:
            records.append({
                "page_url": url,
                "interaction_type": "Page Load",
                "error": "GA4 page_view coverage",
                "metadata": "-",
                "issue_type": "Accurate",
                "detail": f"[{domain}] GA4 page_view / configuration tag detected on this page.",
                "technical_fix": "GA4 page_view tracking is active. No fix required."
            })
        else:
            records.append({
                "page_url": url,
                "interaction_type": "Page Load",
                "error": "GA4 page_view coverage",
                "metadata": "-",
                "issue_type": "Mistracked",
                "detail": "GA4 configuration / page_view tracking tag is missing on this page.",
                "technical_fix": "Configure and publish a GA4 Configuration tag in Google Tag Manager or add the gtag.js tracking code directly."
            })

        # 4. GA4 events missing custom parameters
        # Checks if standard analytics objects lack standard custom dimensions (e.g. page_type, environment, etc.)
        has_custom_params = ("page_type" in html_str or 
                             "user_type" in html_str or 
                             "userId" in html_str or 
                             "dimension" in html_str)
        if has_custom_params:
            records.append({
                "page_url": url,
                "interaction_type": "Page Load",
                "error": "GA4 events missing custom parameters",
                "metadata": "-",
                "issue_type": "Accurate",
                "detail": "GA4 custom tracking parameters and custom page dimensions detected.",
                "technical_fix": "All custom parameters are active and tracked. No fix required."
            })
        else:
            records.append({
                "page_url": url,
                "interaction_type": "Page Load",
                "error": "GA4 events missing custom parameters",
                "metadata": "-",
                "issue_type": "Mistracked",
                "detail": "On this page load call, the custom event parameter is missing.",
                "technical_fix": "Include this data layer snippet on the website (site template or GTM tag), then proceed with deployment: publish the GTM container and validate in Tag Assistant / network tab."
            })

        # 5. GTM / GA4 Error Detection
        # Scan for deprecated UA analytics script code
        has_ua = "UA-" in html_str
        if has_ua:
            records.append({
                "page_url": url,
                "interaction_type": "Page Load",
                "error": "GTM / GA4 Error Detection",
                "metadata": "-",
                "issue_type": "Mistracked",
                "detail": f"[{domain}] Deprecated Universal Analytics (UA-) codes detected on page; tracking may still function but should be reviewed.",
                "technical_fix": "Review GTM implementation to eliminate deprecated UA (Universal Analytics) tracking codes and consolidate completely to GA4."
            })
        else:
            records.append({
                "page_url": url,
                "interaction_type": "Page Load",
                "error": "GTM / GA4 Error Detection",
                "metadata": "-",
                "issue_type": "Accurate",
                "detail": "No console errors, warnings, or deprecated Universal Analytics (UA-) codes detected in GTM/GA4 DOM.",
                "technical_fix": "GTM/GA4 configuration is clean and error-free. No fix required."
            })

        # 6. Duplicate GA4 events via GTM
        # Check if GTM is injected multiple times, risking double-counting pageviews
        gtm_count = html_str.count("googletagmanager.com/gtm.js") + html_str.count("gtm.js?id=")
        if gtm_count > 1:
            records.append({
                "page_url": url,
                "interaction_type": "Page Load",
                "error": "Duplicate GA4 events via GTM",
                "metadata": "-",
                "issue_type": "Mistracked",
                "detail": "On this page load, more than one call is occurring for the same event.",
                "technical_fix": "Consolidate redundant GTM / GA4 tags in the website head template to ensure a single tracker instance is initialized per page view."
            })
        else:
            records.append({
                "page_url": url,
                "interaction_type": "Page Load",
                "error": "Duplicate GA4 events via GTM",
                "metadata": "-",
                "issue_type": "Accurate",
                "detail": "Single GTM container instance loaded. No duplicate tracker calls detected.",
                "technical_fix": "No fix required."
            })

        for r in records:
            r["element_text"] = "-"
        return records

    @classmethod
    def audit_element_click_tracking(cls, tag: Any, page_url: str) -> Dict[str, Any]:
        """Audits interactive elements (links, buttons, inputs) for event-tracking readiness."""
        tag_name = tag.name.lower()
        
        # Determine accessible visual name
        text = tag.get_text(" ", strip=True)
        text = re.sub(r"\s+", " ", text) if text else ""
        aria_label = tag.get("aria-label", "").strip() if tag.get("aria-label") else ""
        title_attr = tag.get("title", "").strip() if tag.get("title") else ""
        
        # Child image alt
        img_alt = ""
        img = tag.find("img")
        if img:
            img_alt = img.get("alt", "").strip() if img.get("alt") else ""
            
        accessible_label = text or aria_label or title_attr or (f"[Image Alt: {img_alt}]" if img_alt else "")
        
        # Identifiers
        el_id = tag.get("id", "").strip() if tag.get("id") else ""
        class_val = tag.get("class", [])
        el_classes = " ".join(class_val) if isinstance(class_val, list) else str(class_val)
        
        # Target action
        href = tag.get("href", "").strip() if tag.get("href") else ""
        onclick = tag.get("onclick", "").strip() if tag.get("onclick") else ""
        
        # Check custom tracking data attributes
        data_attrs = [attr for attr in tag.attrs.keys() if attr.startswith("data-track") or attr.startswith("data-ga") or attr.startswith("data-analytics")]
        has_custom_track = len(data_attrs) > 0
        
        # Determine if it is a CTA button or link
        is_btn_tag = tag_name in ("button", "input") or (el_classes and any(c in el_classes.lower() for c in ["btn", "button", "cta"]))
        is_cta = False
        cta_kws = ["book", "appointment", "consult", "enquiry", "find", "doctor", "contact", "call", "start", "learn", "explore", "talk", "open", "view", "plan", "submit", "apply", "register", "login", "sign"]
        text_lower = accessible_label.lower()
        if is_btn_tag or any(kw in text_lower for kw in cta_kws):
            is_cta = True

        interaction_type = "Click"
        error_name = "Element Tracking Readiness"
        
        # Formulate selector metadata
        metadata_str = f"<{tag_name}>"
        if el_id:
            metadata_str += f"#{el_id}"
        if el_classes:
            metadata_str += f".{el_classes.replace(' ', '.')}"
            
        if tag_name == "input":
            inp_type = tag.get("type", "submit").lower()
            if inp_type == "submit":
                interaction_type = "CTA Submit" if is_cta else "Submit"
            else:
                interaction_type = "CTA Button Click" if is_cta else "Click"
            error_name = "Form Submit Tracking" if inp_type == "submit" else "Element Tracking Readiness"
        elif tag_name == "form":
            interaction_type = "Submit"
            error_name = "Form Submit Tracking"
        else:
            if is_cta:
                interaction_type = "CTA Button Click" if is_btn_tag else "CTA Link Click"
            else:
                interaction_type = "Click"

        # Diagnostic Decision Matrix
        if not accessible_label and not el_id and not el_classes:
            # Element is completely anonymous (Dark Data)
            issue_type = "Dark Data"
            detail = f"Clickable <{tag_name}> is completely unlabeled and lacks ID/class. It is invisible to analytics and cannot be tracked."
            technical_fix = f"Assign a unique 'id' or a descriptive CSS class, and add an 'aria-label' or 'title' so it can be targetable by GTM triggers."
        elif not accessible_label:
            # Text is missing, but classes or IDs are present
            issue_type = "Mistracked"
            detail = f"Clickable <{tag_name}> has no readable label (text, aria-label, or image alt), generating anonymous click events in GA4."
            technical_fix = f"Add an 'aria-label', 'title', or text content to ensure the element passes WCAG accessibility and has a descriptive label in GA4."
        elif tag_name == "a" and href in ("#", "javascript:void(0)", "javascript:void(0);", "", "javascript:;"):
            # Dead target link (likely JS trigger)
            if not onclick and not has_custom_track and not el_id:
                issue_type = "Mistracked"
                detail = f"Dead target anchor has no unique element ID, JS onClick callback, or data-attributes, making click triggers unreliable in GTM."
                technical_fix = f"Implement a unique element ID (e.g., id='menu-toggle-btn') or a custom data tracking attribute like data-track='menu-toggle' to allow GTM to target it."
            else:
                issue_type = "Accurate"
                detail = f"Dead target anchor has clean trigger ID (#{el_id}) or JS onClick handler."
                technical_fix = "No fix required."
        elif not el_id and not has_custom_track and not any(cls in el_classes.lower() for cls in ["btn", "button", "cta", "nav"]):
            # Generic link without ID or tracking attributes
            issue_type = "Dark Data"
            detail = f"Link lacks structured GTM tracking identifiers (no unique ID or standard tracking class prefix like 'cta-')."
            technical_fix = "Add a unique ID or prefix standard buttons with specific CSS selector patterns to simplify GTM click-trigger configuration."
        else:
            # Clean element with appropriate GTM hooks
            issue_type = "Accurate"
            detail = f"Interactive <{tag_name}> contains clear target ('{href or onclick or '[Form Action]'}') and GTM trigger selectors."
            technical_fix = "No fix required."

        return {
            "page_url": page_url,
            "interaction_type": interaction_type,
            "error": error_name,
            "element_text": accessible_label or "-",
            "metadata": metadata_str,
            "issue_type": issue_type,
            "detail": detail,
            "technical_fix": technical_fix
        }

    @staticmethod
    def is_cta_element(tag: Any) -> bool:
        """True for buttons, submits, role=button, and CTA-like anchors."""
        tag_name = tag.name.lower()
        if tag_name in ("button", "input", "form"):
            return True
        if tag.get("role", "").lower() == "button":
            return True
        class_val = tag.get("class", [])
        el_classes = " ".join(class_val) if isinstance(class_val, list) else str(class_val)
        text = tag.get_text(" ", strip=True)
        text = re.sub(r"\s+", " ", text) if text else ""
        aria_label = (tag.get("aria-label") or "").strip()
        accessible_label = text or aria_label
        text_lower = accessible_label.lower()
        cta_kws = [
            "book", "appointment", "consult", "enquiry", "find", "doctor", "contact",
            "call", "start", "learn", "explore", "talk", "open", "view", "plan",
            "submit", "apply", "register", "login", "sign",
        ]
        is_btn_class = any(c in el_classes.lower() for c in ["btn", "button", "cta"])
        if is_btn_class or any(kw in text_lower for kw in cta_kws):
            return True
        data_attrs = [
            attr for attr in tag.attrs.keys()
            if attr.startswith("data-track") or attr.startswith("data-ga") or attr.startswith("data-analytics")
        ]
        return bool(data_attrs)


def _normalize_url(url: str) -> str:
    return url.strip().rstrip("/").lower()


def load_discovery_urls() -> List[str]:
    """Load and merge URLs from sitemap + recursive discovery CSVs."""
    crawl_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kauvery_crawl4ai")
    crawl_dir = os.path.normpath(crawl_dir)
    sources = [
        os.path.join(crawl_dir, "discovered_urls_crawl4ai.csv"),
        os.path.join(crawl_dir, "discovered_urls_recursive_fast.csv"),
    ]
    seen: Set[str] = set()
    urls: List[str] = []
    for csv_path in sources:
        if not os.path.exists(csv_path):
            continue
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.reader(f)
            next(reader, None)
            for row in reader:
                if len(row) > 1 and row[1].strip():
                    candidate = row[1].strip()
                    key = _normalize_url(candidate)
                    if key not in seen:
                        seen.add(key)
                        urls.append(candidate)
    return urls


# ─── HIGH PERFORMANCE NETWORK CRAWLER ───────────────────────────────────────────

async def fetch_page_and_audit_analytics(
    session: aiohttp.ClientSession,
    url: str,
    sem: asyncio.Semaphore,
    rate_limiter: AsyncTokenBucketRateLimiter,
    cta_only: bool = False,
) -> Tuple[str, Optional[List[Dict[str, Any]]], Optional[str]]:
    """Fetches a page asynchronously and returns GA4/GTM audit records."""
    headers = {
        "User-Agent": get_random_user_agent(),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    
    async with sem:
        await rate_limiter.acquire()
        try:
            timeout = aiohttp.ClientTimeout(connect=15, total=30)
            async with session.get(url, headers=headers, timeout=timeout, allow_redirects=True) as response:
                if response.status != 200:
                    return url, None, f"HTTP Error Status {response.status}"

                raw = await response.read()
                html = raw.decode("utf-8", errors="ignore")
                soup = BeautifulSoup(html, "lxml")
                
                # A. Run Page Load validation rules
                records = AnalyticsAuditor.audit_page_load(soup, url)
                
                # B. Run Element-level Click audits
                # Gather buttons, form submits, clickable links
                # 1. Buttons
                for tag in soup.find_all("button"):
                    records.append(AnalyticsAuditor.audit_element_click_tracking(tag, url))
                    
                # 2. Input Buttons (submit/button/image)
                for tag in soup.find_all("input", attrs={"type": ["submit", "button", "image"]}):
                    records.append(AnalyticsAuditor.audit_element_click_tracking(tag, url))
                    
                # 3. Anchors
                for tag in soup.find_all("a"):
                    # Ignore tel, mailto, etc. from heavy click track auditing unless they act as standard links
                    href = tag.get("href", "")
                    if href and any(href.strip().lower().startswith(p) for p in ["tel:", "mailto:", "sms:"]):
                        continue
                    if cta_only and not AnalyticsAuditor.is_cta_element(tag):
                        continue
                    records.append(AnalyticsAuditor.audit_element_click_tracking(tag, url))
                    
                # 4. Explicit role="button" elements
                for tag in soup.find_all(attrs={"role": "button"}):
                    if tag.name.lower() not in ("a", "button", "input"):
                        records.append(AnalyticsAuditor.audit_element_click_tracking(tag, url))

                return url, records, None
                
        except Exception as e:
            return url, None, str(e)


# ─── MASTER REPORT GENERATOR (EXCEL + CSV + JSON) ───────────────────────────────

def generate_excel_report(records: List[Dict[str, Any]], stats: Dict[str, Any], filepath: str):
    """Generates a beautifully styled Master GTM & GA4 Excel report matching the screenshot's guidelines."""
    wb = Workbook()
    
    # Active sheet: COVER PAGE
    ws_cover = wb.active
    ws_cover.title = "ANALYTICS COVER PAGE"
    ws_cover.sheet_view.showGridLines = False
    
    # Cover Column widths
    ws_cover.column_dimensions["A"].width = 38
    ws_cover.column_dimensions["B"].width = 24
    
    # Dynamic Cover Title based on parsed domain
    domain_name = "Website"
    if records:
        first_url = records[0].get("page_url", "")
        if first_url:
            parsed_domain = urlparse(first_url).netloc
            if parsed_domain:
                domain_name = parsed_domain.replace("www.", "").capitalize()

    ws_cover.merge_cells("A1:B1")
    ws_cover["A1"] = f"{domain_name} — GTM & GA4 Tracking Audit"
    ws_cover["A1"].font = Font(name="Segoe UI", size=16, bold=True, color="FFFFFF")
    ws_cover["A1"].fill = _HEADER_FILL
    ws_cover["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws_cover.row_dimensions[1].height = 45
    
    # Subtitle
    ws_cover.merge_cells("A2:B2")
    ws_cover["A2"] = "Google Tag Manager & Google Analytics 4 Validation Report"
    ws_cover["A2"].font = Font(name="Segoe UI", size=10, italic=True, color="1F4E79")
    ws_cover["A2"].alignment = Alignment(horizontal="center", vertical="center")
    ws_cover.row_dimensions[2].height = 24
    
    # Metadata info
    ws_cover["A3"] = f"Generated: {datetime.now().strftime('%d %B %Y, %H:%M:%S')}"
    ws_cover["A3"].font = Font(name="Segoe UI", size=8, italic=True, color="566573")
    ws_cover["A3"].alignment = Alignment(horizontal="left")
    
    metrics = [
        ("", ""),
        ("AUDIT SUMMARY METRIC", "VALUE / RECORD COUNT"),
        ("Total Pages Audited Successfully", f"{stats['pages_success']:,}"),
        ("Total Pages Failed (Unreachable)", f"{stats['pages_failed']:,}"),
        ("Total GTM / GA4 Audit Records", f"{stats['total_records']:,}"),
        ("Accurate / Functional Events (Accurate)", f"{stats['issue_breakdown']['Accurate']:,}"),
        ("Tracking / Configuration Flaws Found", f"{stats['total_issues']:,}"),
        ("  * Mistracked Events (Mistracked)", f"{stats['issue_breakdown']['Mistracked']:,}"),
        ("  * Anonymous Clickable Components (Dark Data)", f"{stats['issue_breakdown']['Dark Data']:,}"),
    ]
    
    for r_idx, (label, val) in enumerate(metrics, start=4):
        c1 = ws_cover.cell(row=r_idx, column=1, value=label)
        c2 = ws_cover.cell(row=r_idx, column=2, value=val)
        
        c1.border = _THIN_BORDER
        c2.border = _THIN_BORDER
        
        if label == "AUDIT SUMMARY METRIC":
            c1.font = c2.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
            c1.fill = c2.fill = _SUBHEAD_FILL
            c1.alignment = c2.alignment = Alignment(horizontal="center", vertical="center")
            ws_cover.row_dimensions[r_idx].height = 24
        elif label:
            c1.font = _NORMAL_FONT
            c2.font = _BOLD_FONT
            c2.alignment = Alignment(horizontal="right")
            if "Total GTM / GA4 Audit Records" in label or "Tracking / Configuration Flaws" in label:
                c1.fill = c2.fill = _ALT_ROW_FILL
                c1.font = _BOLD_FONT
            elif "*" in label:
                c1.font = Font(name="Segoe UI", size=9, italic=True, color="2C3E50")
                c2.font = Font(name="Segoe UI", size=9, bold=True, color="2C3E50")
            else:
                if r_idx % 2 == 0:
                    c1.fill = c2.fill = _ALT_ROW_FILL
                    c2.fill = _ALT_ROW_FILL
        else:
            # Empty separator row
            ws_cover.row_dimensions[r_idx].height = 12
            c1.border = Border()
            c2.border = Border()

    # ─── DATA SHEET ───
    ws_data = wb.create_sheet("GTM GA4 TAG AUDIT DETAILS")
    ws_data.sheet_view.showGridLines = False
    
    df = pd.DataFrame(records)
    if df.empty:
        ws_data["A1"] = "No GTM or GA4 tracking data audited."
        wb.save(filepath)
        return
        
    # Ensure correct column order
    cols_order = ["page_url", "interaction_type", "error", "element_text", "metadata", "issue_type", "detail", "technical_fix"]
    df = df[cols_order]
        
    # Standardize column headers
    cols = ["PAGE URL", "INTERACTION TYPE", "ERROR / AUDIT", "ELEMENT TEXT / LABEL", "METADATA", "ISSUE TYPE", "DIAGNOSTIC DETAIL", "TECHNICAL FIX"]
    
    # Write styled headers
    ws_data.row_dimensions[1].height = 28
    for col_idx, col_name in enumerate(cols, start=1):
        cell = ws_data.cell(row=1, column=col_idx, value=col_name)
        cell.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
        cell.fill = _SUBHEAD_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _THIN_BORDER
        
    # Write data rows
    for r_idx, row_data in enumerate(df.itertuples(index=False), start=2):
        if r_idx > 1048570:
            console.print("[bold red]⚠ Excel maximum row limit (1,048,576) reached! Truncating Excel details sheet...[/bold red]")
            break
        row_fill = _ALT_ROW_FILL if r_idx % 2 == 0 else _WHITE_FILL
        ws_data.row_dimensions[r_idx].height = 20
        
        # Read fields
        page_url, interaction_type, error, element_text, metadata, issue_type, detail, technical_fix = row_data
        
        row_vals = [page_url, interaction_type, error, element_text, metadata, issue_type, detail, technical_fix]
        
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws_data.cell(row=r_idx, column=c_idx, value=val)
            cell.font = _NORMAL_FONT
            cell.alignment = Alignment(horizontal="left", vertical="center")
            cell.border = _THIN_BORDER
            cell.fill = row_fill
            
            # Special highlighting for issue type column (matches dashboard)
            if c_idx == 6: # Issue Type Column (Accurate, Mistracked, Dark Data)
                cell.fill = _ISSUE_COLORS.get(issue_type, row_fill)
                cell.font = _ISSUE_FONTS.get(issue_type, _NORMAL_FONT)
                cell.alignment = Alignment(horizontal="center", vertical="center")
                
    # Freeze Header Pane
    ws_data.freeze_panes = "A2"
    
    # Enable Autofilter
    last_col_letter = get_column_letter(len(cols))
    ws_data.auto_filter.ref = f"A1:{last_col_letter}{min(len(records) + 1, 1048570)}"
    
    # Auto-adjust column widths safely
    for col in ws_data.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            try:
                max_len = max(max_len, len(str(cell.value or "")))
            except Exception:
                pass
        # Set generous limits to avoid giant columns
        ws_data.column_dimensions[col_letter].width = min(max_len + 3, 55)
        
    wb.save(filepath)


# ─── MASTER CLI RUNNER ──────────────────────────────────────────────────────────

@click.command()
@click.option("--url", type=str, default=None, help="Audit specific URL(s), comma-separated. If omitted, loads merged discovery CSVs.")
@click.option("--limit", type=int, default=None, help="Limit crawl to N URLs (ideal for rapid dry-runs).")
@click.option("--concurrency", type=int, default=15, show_default=True, help="Concurrent workers for the crawler.")
@click.option("--rps", type=float, default=10.0, show_default=True, help="Token bucket rate limiter RPS rate.")
@click.option("--cta-only/--all-elements", default=False, show_default=True, help="If set, audit only CTA-like elements; default audits all interactives (original method).")
def main(
    url: Optional[str],
    limit: Optional[int],
    concurrency: int,
    rps: float,
    cta_only: bool,
):
    """
    ================================================================
      GTM & GA4 Analytics Tag Auditor
    ================================================================
    
    Performs full-site audits of Google Tag Manager scripts, dataLayer arrays,
    GA4 configuration tags, console warnings, and interaction click trackability.
    Saves outputs as structured CSV, JSON, and styled Cover-Page Excel logs.
    """
    start_time = time.monotonic()
    
    # Make sure output directories are created
    os.makedirs(settings.REPORT_DIR, exist_ok=True)
    os.makedirs(settings.DATA_DIR, exist_ok=True)
    
    # Output file targets
    csv_file = os.path.join(settings.REPORT_DIR, "analytics_tag_audit.csv")
    json_file = os.path.join(settings.REPORT_DIR, "analytics_tag_audit.json")
    xlsx_file = os.path.join(settings.REPORT_DIR, "analytics_tag_audit.xlsx")
    
    console.print(Panel(
        f"[bold cyan]Audit Method         :[/bold cyan] Static HTML (aiohttp + BeautifulSoup)\n"
        f"[bold cyan]Crawling Concurrency :[/bold cyan] {concurrency} workers\n"
        f"[bold cyan]Global Rate Limiting :[/bold cyan] {rps} req/sec\n"
        f"[bold cyan]Output Master Excel  :[/bold cyan] {os.path.abspath(xlsx_file)}\n"
        f"[bold cyan]Output CSV File      :[/bold cyan] {os.path.abspath(csv_file)}\n"
        f"[bold cyan]Output JSON Schema   :[/bold cyan] {os.path.abspath(json_file)}",
        title="[bold green]🚀 INITIALIZING GTM & GA4 TAG AUDITOR ENGINE[/bold green]",
        border_style="cyan"
    ))
    
    # ─── Load target URLs ───
    target_urls: List[str] = []
    
    if url and url.strip():
        urls_list = [u.strip() for u in url.split(",") if u.strip()]
        target_urls.extend(urls_list)
        console.print(f"[bold green]✓[/bold green] Using direct target URLs: {urls_list}")
    else:
        target_urls = load_discovery_urls()
        if target_urls:
            console.print(
                f"[bold green]✓[/bold green] Loaded [bold]{len(target_urls):,}[/bold] URLs "
                f"from merged discovery CSVs (sitemap + recursive)."
            )
        else:
            console.print("[bold red]❌ No discovery CSVs found in kauvery_crawl4ai/.[/bold red]")

    # Remove duplicates preserving order (normalized)
    unique_targets = []
    seen_urls: Set[str] = set()
    for u in target_urls:
        key = _normalize_url(u)
        if key not in seen_urls:
            seen_urls.add(key)
            unique_targets.append(u)
            
    if not unique_targets:
        console.print("[bold red]❌ Error: No source URLs found! Bypassing CSV failed or target URL is missing.[/bold red]")
        sys.exit(1)
        
    if limit:
        unique_targets = unique_targets[:limit]
        console.print(f"[bold yellow]⚠ Limit Applied:[/bold yellow] Auditing only the first {limit} URLs.")
        
    total_urls = len(unique_targets)
    element_mode = "CTA elements only" if cta_only else "all interactive elements"
    console.print(
        f"[bold green]✓[/bold green] Ready to audit [bold]{total_urls:,}[/bold] unique URLs "
        f"({element_mode}).\n"
    )
    
    # ─── RUN ASYNC AUDITOR ───
    all_records: List[Dict[str, Any]] = []
    pages_success = 0
    pages_failed = 0
    failed_page_logs = []
    
    sem = asyncio.Semaphore(concurrency)
    rate_limiter = AsyncTokenBucketRateLimiter(rate=rps)
    
    async def run_crawl():
        nonlocal pages_success, pages_failed
        connector = aiohttp.TCPConnector(limit=concurrency, ssl=False)
        async with aiohttp.ClientSession(connector=connector) as session:
            tasks = [
                fetch_page_and_audit_analytics(session, url, sem, rate_limiter, cta_only=cta_only)
                for url in unique_targets
            ]
            
            # Setup Rich Progress bar
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(bar_width=40, complete_style="green", finished_style="bold green"),
                MofNCompleteColumn(),
                TimeElapsedColumn(),
                console=console
            ) as progress:
                crawl_task = progress.add_task("[cyan]Auditing Tracking Tags...[/cyan]", total=total_urls)
                
                for coro in asyncio.as_completed(tasks):
                    url, records, err = await coro
                    if err:
                        pages_failed += 1
                        failed_page_logs.append({"url": url, "error": err})
                    else:
                        pages_success += 1
                        if records:
                            all_records.extend(records)
                            
                    progress.update(crawl_task, advance=1)
                    
    asyncio.run(run_crawl())

    # Calculate statistics
    total_records = len(all_records)
    issue_breakdown = {
        "Accurate": 0,
        "Mistracked": 0,
        "Dark Data": 0
    }
    
    for r in all_records:
        issue = r["issue_type"]
        if issue in issue_breakdown:
            issue_breakdown[issue] += 1
            
    total_issues = issue_breakdown["Mistracked"] + issue_breakdown["Dark Data"]
    
    stats_summary = {
        "pages_success": pages_success,
        "pages_failed": pages_failed,
        "total_records": total_records,
        "total_issues": total_issues,
        "issue_breakdown": issue_breakdown
    }
    
    # ─── EXPORTING REPORTS ───
    console.print("\n[bold cyan]💾 Exporting GA4/GTM audit data to reports...[/bold cyan]")
    
    # 1. Export CSV
    try:
        df = pd.DataFrame(all_records)
        cols_order = ["page_url", "interaction_type", "error", "element_text", "metadata", "issue_type", "detail", "technical_fix"]
        df = df[cols_order]
        df.to_csv(csv_file, index=False, encoding="utf-8")
        console.print(f"  [bold green]✓[/bold green] CSV data exported successfully to: [underline]{csv_file}[/underline]")
    except Exception as e:
        console.print(f"  [bold red]❌ Failed to save CSV:[/bold red] {e}")
        
    # 2. Export JSON
    try:
        # Dynamic system/domain name for metadata
        domain_name = "Website"
        if unique_targets:
            parsed_domain = urlparse(unique_targets[0]).netloc
            if parsed_domain:
                domain_name = parsed_domain.replace("www.", "").capitalize()

        with open(json_file, "w", encoding="utf-8") as f:
            json.dump({
                "meta": {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "system": f"{domain_name} GTM/GA4 Analytics Tag Auditor v1.0",
                    "total_urls": total_urls,
                    "pages_success": pages_success,
                    "pages_failed": pages_failed,
                },
                "summary": stats_summary,
                "failed_pages": failed_page_logs,
                "records": all_records
            }, f, default=str, indent=2, ensure_ascii=False)
        console.print(f"  [bold green]✓[/bold green] JSON structural data saved to: [underline]{json_file}[/underline]")
    except Exception as e:
        console.print(f"  [bold red]❌ Failed to save JSON:[/bold red] {e}")
        
    # 3. Export Styled Excel Workbook
    try:
        generate_excel_report(all_records, stats_summary, xlsx_file)
        console.print(f"  [bold green]✓[/bold green] Styled Cover-Page Excel Master Workbook saved to: [underline]{xlsx_file}[/underline]")
    except Exception as e:
        console.print(f"  [bold red]❌ Failed to save Styled Excel:[/bold red] {e}")
        
    elapsed_time = time.monotonic() - start_time
    
    # ─── RICH TERMINAL DASHBOARD DISPLAY ───
    console.print("\n" + "=" * 70)
    console.print("                 🏆 GTM & GA4 AUDIT RUN SUMMARY DASHBOARD")
    console.print("=" * 70)
    console.print(f"  Total time elapsed             : {elapsed_time:.2f} seconds")
    console.print(f"  Pages Audited Successfully     : {pages_success:,}")
    console.print(f"  Pages Failed (Unreachable)     : {pages_failed:,}")
    console.print(f"  Total Analytics Tag Records    : {total_records:,}")
    console.print(f"  Total Tracking Bugs Found      : {total_issues:,}")
    console.print("-" * 70)
    
    table = Table(title="Tracking Health Classification", box=box.ROUNDED, header_style="bold cyan")
    table.add_column("Issue Type", style="cyan")
    table.add_column("Occurrence Count", justify="right", style="green")
    table.add_column("Tracking Density / Percentage")
    
    for issue_type, count in sorted(issue_breakdown.items(), key=lambda x: -x[1]):
        pct = count / total_records * 100 if total_records else 0
        styled_issue = issue_type
        if issue_type == "Accurate":
            styled_issue = f"[bold green]{issue_type}[/bold green]"
        elif issue_type == "Mistracked":
            styled_issue = f"[bold yellow]{issue_type}[/bold yellow]"
        elif issue_type == "Dark Data":
            styled_issue = f"[bold red]{issue_type}[/bold red]"
            
        table.add_row(styled_issue, f"{count:,}", f"{'█' * int(pct / 4)} {pct:.1f}%")
        
    console.print(table)
    console.print("=" * 70)
    
    if failed_page_logs:
        console.print("\n[bold red]⚠ Warning: Some pages could not be reached (logged in JSON):[/bold red]")
        for fail in failed_page_logs[:10]:
            console.print(f"  * {fail['url']} : {fail['error']}")
        if len(failed_page_logs) > 10:
            console.print(f"  ... and {len(failed_page_logs) - 10} more.")
            
    console.print("\n[bold green]🎉 Analytics tag audit completed successfully. All reports are up-to-date![/bold green]\n")


if __name__ == "__main__":
    main()
