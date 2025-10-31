# Audit Report Multi-Format Download Implementation Plan

## Overview
Add support for **CSV, XLSX, and PDF** download formats for audit reports in two locations:
1. Analytics Audit Dashboard - `Download` button in projects table (Line ~536)
2. Audit Results page - `Download Report` button (Line ~1054)

### Key Differences Between Pages
- **Audit Dashboard:** Downloads summary report for a project (from latest audit)
- **Audit Results:** Downloads detailed report for specific audit session (real-time data)

## Current State Analysis

### Existing Technologies
- ✅ `xlsx` (v0.18.5) - Already installed for XLSX generation
- ✅ `file-saver` (v2.0.5) - Already installed for file downloads
- ✅ `docx` (v9.5.1) - Already installed (used elsewhere)
- ❌ PDF library - **Needs to be added**

### Current Implementation
**Files to modify:**
1. `frontend/components/audit-results-real.tsx` - Line ~1054, handles `handleDownloadReport()`
2. `frontend/components/audit-dashboard.tsx` - Line ~536, handles `handleDownloadProjectReport()`

**Current CSV Structure:**
- Header section (Title, Generated, URL, Health Score, Status)
- Audit Summary (metrics)
- Category Scores
- Page-Based Audit Results
- Issues-Based Report
- Found Code/Evidence Details
- Recommendations
- Technical Details

## Implementation Strategy

### Phase 1: Library Installation & Shared Utilities

#### 1.1 Install PDF Library
```bash
npm install jspdf html2canvas
npm install --save-dev @types/jspdf
```

**Rationale:** Client-side PDF generation with good browser support, no backend changes needed.

#### 1.2 Create Shared Export Utilities
**File:** `frontend/lib/audit-export-utils.ts`

**Functions to create:**
```typescript
// Data transformation
interface AuditExportData {
  header: { title, generated, url, healthScore, status, statusDescription }
  summary: { metrics }
  categories: { category, score }
  pages: { url, scenarioId, title, status, details, recommendation, evidenceCount }
  issues: { category, description, status, page, evidence, recommendation, scenarioId }
  evidence: { scenarioId, scenarioTitle, status, type, code }
  recommendations: { priority, text }
  technical: { details }
}

// CSV export
function generateCSVReport(data: AuditExportData): Blob

// XLSX export
function generateXLSXReport(data: AuditExportData): Blob

// PDF export
async function generatePDFReport(data: AuditExportData): Promise<Blob>
```

### Phase 2: UI Changes - Format Selection

#### 2.1 Audit Results Page (`audit-results-real.tsx`)
**Replace:** Single `Download Report` button (Line ~1054)

**With:** Dropdown menu with three options:
```tsx
<DropdownMenu>
  <DropdownMenuTrigger asChild>
    <Button className="bg-green-600 hover:bg-green-700">
      <FileDown className="mr-2 h-4 w-4" />
      Download Report
      <ChevronDown className="ml-2 h-4 w-4" />
    </Button>
  </DropdownMenuTrigger>
  <DropdownMenuContent>
    <DropdownMenuItem onClick={() => handleDownload('csv')}>
      <FileDown className="mr-2 h-4 w-4" />
      Download as CSV
    </DropdownMenuItem>
    <DropdownMenuItem onClick={() => handleDownload('xlsx')}>
      <FileDown className="mr-2 h-4 w-4" />
      Download as Excel (XLSX)
    </DropdownMenuItem>
    <DropdownMenuItem onClick={() => handleDownload('pdf')}>
      <FileDown className="mr-2 h-4 w-4" />
      Download as PDF
    </DropdownMenuItem>
  </DropdownMenuContent>
</DropdownMenu>
```

#### 2.2 Audit Dashboard (`audit-dashboard.tsx`)
**Replace:** Single `Download` button in table (Line ~536)

**With:** Same dropdown structure, or smaller inline version

### Phase 3: Export Implementation Details

#### 3.1 CSV Generation (Already works)
**Keep existing logic** as-is. Just refactor to use shared data structure.

#### 3.2 XLSX Generation
**Library:** `xlsx` (already installed)

**Structure:**
- **Sheet 1:** Summary (Header + Metrics)
- **Sheet 2:** Category Scores
- **Sheet 3:** Page-Based Results
- **Sheet 4:** Issues Report
- **Sheet 5:** Evidence Details
- **Sheet 6:** Recommendations
- **Sheet 7:** Technical Details

**Styling:**
- Bold headers
- Colored health score cells (green/yellow/red)
- Auto-width columns
- Frozen header row

#### 3.3 PDF Generation
**Library:** `jspdf` + `html2canvas`

**Approach:** Generate styled HTML, then convert to PDF

**Structure:**
- **Page 1:** Cover page with logo, title, date, health score
- **Page 2:** Executive Summary (key metrics, status overview)
- **Page 3+:** Detailed sections (Categories, Issues, Evidence, Recommendations)

**Styling:**
- Professional layout with headers/footers
- Color-coded status badges
- Page numbers
- Table borders and alternating row colors

### Phase 4: Refactoring Existing Code

#### 4.1 Data Extraction
Extract current CSV generation logic into `generateAuditExportData()` function that returns `AuditExportData` interface.

#### 4.2 Format Router
Create unified `handleDownload(format: 'csv' | 'xlsx' | 'pdf')` function that:
1. Calls `generateAuditExportData()` to get structured data
2. Routes to appropriate export function
3. Triggers browser download

### Phase 5: Testing Checklist

- [ ] CSV download works (regression test)
- [ ] XLSX downloads with all sheets
- [ ] PDF generates with proper formatting
- [ ] All three formats work on Audit Dashboard
- [ ] All three formats work on Audit Results page
- [ ] Large datasets (100+ scenarios) generate successfully
- [ ] File names include format suffix
- [ ] Browser compatibility (Chrome, Firefox, Safari, Edge)
- [ ] Mobile-friendly (dropdown menu)

## Implementation Order

### Recommended Approach:
1. **Start with Audit Results page** - More complex, serves as template
2. **Then replicate to Dashboard** - Simpler version
3. **Test thoroughly** - Both pages individually

### Rationale:
- Audit Results has more data sections (categories, issues, recommendations)
- Once working, Dashboard is just a subset of functionality
- Reduces code duplication and testing time

## Technical Decisions

### Why Client-Side for PDF?
- No backend changes needed
- Faster implementation
- Reuses existing data flow
- Better user experience (instant download)

### Alternative: Backend PDF Generation
**If needed later:**
- Python: `reportlab`, `weasyprint`, or `pdfkit`
- Create new FastAPI endpoint: `POST /api/audit/{auditId}/export?format=pdf`
- Requires more setup and infrastructure

## File Structure
```
frontend/
├── lib/
│   └── audit-export-utils.ts (NEW)
├── components/
│   ├── audit-results-real.tsx (MODIFY)
│   └── audit-dashboard.tsx (MODIFY)
└── package.json (MODIFY - add dependencies)
```

## Estimated Effort
- **Development:** 6-8 hours
- **Testing:** 2-3 hours
- **Total:** 1 day

## Risk Assessment
- **Low Risk:** CSV (existing), XLSX (proven library)
- **Medium Risk:** PDF formatting on different browsers
- **Mitigation:** Test on multiple browsers, provide fallback to HTML/canvas

## Future Enhancements
1. Add "Email Report" functionality
2. Scheduled report generation
3. Report templates/customization
4. ZIP file with all formats
5. Print-optimized PDF layout

## FAQ / Clarifications Needed

### Questions to Ask Before Implementation:
1. **PDF Branding**: Should PDF include Quantix logo/colors or be plain?
2. **PDF Layout**: 
   - Simple table format (like CSV)?
   - Professional styled with charts/graphics?
   - Multi-page or single page?
3. **XLSX Formatting**:
   - Color-coded cells for health scores?
   - Charts/graphs in Excel?
   - Auto-fit columns?
4. **File Naming**:
   - Current: `quantix-audit-{host}-{timestamp}.csv`
   - Should format be in name? e.g., `quantix-audit-{host}-{timestamp}.pdf`
5. **Performance**:
   - For large audits (100+ pages), prefer client-side (fast but uses browser memory) or backend generation (slower but server handles)?
6. **Data Completeness**:
   - Should all formats have the same sections?
   - Or can PDF/XLSX have additional summary charts?

### Assumptions (if no response):
- PDF: Professional multi-page layout with basic branding
- XLSX: Styled with colors and auto-fit columns
- File names: Include format extension
- Performance: Client-side for simplicity
- Data: Same sections across all formats

