# SonarQube Fixes - Actionable Checklist

## 📋 Quick Reference: Total Issues
- **Exception Handlers**: 40 issues
- **Duplicate Literals**: 30 issues  
- **Function Nesting**: 6 issues
- **Other Issues**: 2 issues
- **TOTAL**: 78 issues

---

## ✅ FIX CHECKLIST

### STEP 1: Create Constants File First
- [ ] Create `backend/constants.py` with all constants (see implementation guide)

### STEP 2: Fix Exception Handlers (40 issues) ✅ COMPLETED

#### backend/services/advanced_analytics_audit_engine.py
- [x] Line 363 - Replace `except:` with specific exception
- [x] Line 378 - Replace `except:` with specific exception
- [x] Line 414 - Replace `except:` with specific exception
- [x] Line 451 - Replace `except:` with specific exception
- [x] Line 453 - Replace `except:` with specific exception
- [x] Line 485 - Replace `except:` with specific exception
- [x] Line 1098 - Replace `except:` with specific exception
- [x] Line 389 - Fixed empty function (added TODO comment)

#### backend/services/page404_tracking_engine.py
- [x] Line 142 - Replace `except:` with specific exception
- [x] Line 144 - Replace `except:` with specific exception

#### backend/services/comprehensive_audit_service.py
- [x] Line 589 - Replace `except:` with specific exception

#### backend/services/form_tracking_engine.py
- [x] Line 91 - Replace `except:` with specific exception
- [x] Line 95 - Replace `except:` with specific exception
- [x] Line 144 - Replace `except:` with specific exception

#### backend/services/cta_tracking_engine.py
- [x] Line 156 - Replace `except:` with specific exception
- [x] Line 176 - Replace `except:` with specific exception
- [x] Line 178 - Replace `except:` with specific exception
- [x] Line 208 - Replace `except:` with specific exception
- [x] Line 245 - Replace `except:` with specific exception
- [x] Line 264 - Replace `except:` with specific exception
- [x] Line 273 - Replace `except:` with specific exception
- [x] Line 295 - Replace `except:` with specific exception
- [x] Line 313 - Replace `except:` with specific exception
- [x] Line 337 - Replace `except:` with specific exception
- [x] Line 358 - Replace `except:` with specific exception
- [x] Line 380 - Replace `except:` with specific exception
- [x] Line 452 - Replace `except:` with specific exception
- [x] Line 504 - Replace `except:` with specific exception
- [x] Line 582 - Replace `except:` with specific exception
- [x] Line 592 - Replace `except:` with specific exception

#### backend/database.py
- [x] Line 173 - Replace `except:` with specific exception

#### backend/routers/websocket_routes.py
- [x] Line 61 - Replace `except:` with specific exception

#### backend/routers/base_routes.py
- [x] Line 2481 - Replace `except:` with specific exception
- [x] Line 2489 - Replace `except:` with specific exception

#### backend/services/real_time_audit_monitor.py
- [x] Line 109 - Replace `except:` with specific exception

### STEP 3: Fix Duplicate String Literals (30 issues)

#### backend/services/advanced_analytics_audit_engine.py
- [ ] Line 115 - Replace `'http://'` (10 occurrences) with `Protocols.HTTP`
- [ ] Line 115 - Replace `'https://'` (10 occurrences) with `Protocols.HTTPS`
- [ ] Line 343 - Replace `'/b/ss/'` (3 occurrences) with `Paths.ADOBE_ANALYTICS_BEACON`
- [ ] Line 658 - Replace `'Analytics Code Validation'` (3 occurrences) with `ServiceNames.ANALYTICS_CODE_VALIDATION`

#### backend/services/page404_tracking_engine.py
- [ ] Line 249 - Replace `'404 Landing Page Found, Adobe Analytics not implemented.'` (3 occurrences) with `StatusMessages.PAGE_404_NOT_IMPLEMENTED`

#### backend/services/comprehensive_audit_service.py
- [ ] Line 119 - Replace `'http://'` (3 occurrences) with `Protocols.HTTP`
- [ ] Line 1062 - Replace `"Adobe Analytics"` (5 occurrences) with `AnalyticsPlatforms.ADOBE_ANALYTICS`
- [ ] Line 1066 - Replace `"Adobe Launch"` (3 occurrences) with `AnalyticsPlatforms.ADOBE_LAUNCH`
- [ ] Line 1066 - Replace `"Adobe DTM"` (3 occurrences) with `AnalyticsPlatforms.ADOBE_DTM`
- [ ] Line 1086 - Replace `"Add consent management for GDPR compliance"` (5 occurrences) with `Recommendations.CONSENT_MANAGEMENT`
- [ ] Line 1170 - Replace `'Adobe Analytics'` (7 occurrences) with `AnalyticsPlatforms.ADOBE_ANALYTICS`
- [ ] Line 1419 - Replace `"Implement lazy loading for analytics scripts"` (3 occurrences) with `Recommendations.LAZY_LOADING`
- [ ] Line 1421 - Replace `"Consolidate duplicate tracking codes"` (3 occurrences) with `Recommendations.CONSOLIDATE_CODES`
- [ ] Line 1422 - Replace `"Implement error boundary for tag failures"` (3 occurrences) with `Recommendations.ERROR_BOUNDARY`
- [ ] Line 1424 - Replace `"Optimize data layer structure"` (3 occurrences) with `Recommendations.OPTIMIZE_DATALAYER`
- [ ] Line 1425 - Replace `"Implement tag load timeout handling"` (3 occurrences) with `Recommendations.TIMEOUT_HANDLING`
- [ ] Line 1426 - Replace `"Add performance monitoring for tags"` (3 occurrences) with `Recommendations.PERFORMANCE_MONITORING`

#### backend/services/cta_tracking_engine.py
- [ ] Line 772 - Replace `"https://"` (4 occurrences) with `Protocols.HTTPS`
- [ ] Line 786 - Replace `"Implement button click tracking properly"` (3 occurrences) with `Recommendations.BUTTON_CLICK_TRACKING`

#### backend/routers/base_routes.py
- [ ] Line 636 - Replace `'http://'` (3 occurrences) with `Protocols.HTTP`
- [ ] Line 638 - Replace `'https://'` (3 occurrences) with `Protocols.HTTPS`
- [ ] Line 1783 - Replace `"Audit log not found"` (3 occurrences) with `ErrorMessages.AUDIT_LOG_NOT_FOUND`
- [ ] Line 40 - Replace `"Project not found"` (8 occurrences) with `ErrorMessages.PROJECT_NOT_FOUND`
- [ ] Line 1592 - Replace `"Audit not found"` (8 occurrences) with `ErrorMessages.AUDIT_NOT_FOUND`

#### backend/services/quick_analytics_scan_service.py
- [ ] Line 167 - Replace `"https://"` (4 occurrences) with `Protocols.HTTPS`

#### backend/services/comprehensive_category_validator.py
- [ ] Line 599 - Replace `"Adobe Analytics"` (5 occurrences) with `AnalyticsPlatforms.ADOBE_ANALYTICS`
- [ ] Line 603 - Replace `"Adobe Launch"` (3 occurrences) with `AnalyticsPlatforms.ADOBE_LAUNCH`
- [ ] Line 603 - Replace `"Adobe DTM"` (3 occurrences) with `AnalyticsPlatforms.ADOBE_DTM`
- [ ] Line 623 - Replace `"Add consent management for GDPR compliance"` (5 occurrences) with `Recommendations.CONSENT_MANAGEMENT`
- [ ] Line 707 - Replace `'Adobe Analytics'` (7 occurrences) with `AnalyticsPlatforms.ADOBE_ANALYTICS`
- [ ] Line 1090 - Replace `"Implement lazy loading for analytics scripts"` (3 occurrences) with `Recommendations.LAZY_LOADING`
- [ ] Line 1092 - Replace `"Consolidate duplicate tracking codes"` (3 occurrences) with `Recommendations.CONSOLIDATE_CODES`
- [ ] Line 1093 - Replace `"Implement error boundary for tag failures"` (3 occurrences) with `Recommendations.ERROR_BOUNDARY`
- [ ] Line 1095 - Replace `"Optimize data layer structure"` (3 occurrences) with `Recommendations.OPTIMIZE_DATALAYER`
- [ ] Line 1096 - Replace `"Implement tag load timeout handling"` (3 occurrences) with `Recommendations.TIMEOUT_HANDLING`
- [ ] Line 1097 - Replace `"Add performance monitoring for tags"` (3 occurrences) with `Recommendations.PERFORMANCE_MONITORING`

#### backend/schemas.py
- [ ] Line 794 - Replace `"Project ID"` (5 occurrences) with `ErrorMessages.PROJECT_ID`

### STEP 4: Fix Other Issues (2 issues)

#### backend/services/advanced_analytics_audit_engine.py
- [ ] Line 389 - Fix empty function (add TODO comment or implement)

#### backend/services/cta_tracking_engine.py
- [ ] Line 678 - Fix type mismatch (review function signature)

### STEP 5: Fix Function Nesting (6 issues)

#### frontend/components/chunk-error-handler.tsx
- [ ] Line 105 - Refactor nested functions (>4 levels)
- [ ] Line 111 - Refactor nested functions (>4 levels)
- [ ] Line 174 - Refactor nested functions (>4 levels)
- [ ] Line 178 - Refactor nested functions (>4 levels)

#### frontend/components/smart-scan-step.tsx
- [ ] Line 337 - Refactor nested functions (>4 levels)

#### frontend/components/audit-results-real.tsx
- [ ] Line 972 - Refactor nested functions (>4 levels)
- [ ] Line 1061 - Refactor nested functions (>4 levels)

---

## 📝 NOTES FOR EACH FIX

### Exception Handler Fix Pattern:
```python
# Before:
try:
    # code
except:
    # handle

# After:
try:
    # code
except (SpecificException, AnotherException) as e:
    logger.warning(f"Expected error: {e}")
except Exception as e:
    logger.error(f"Unexpected error: {e}", exc_info=True)
    # handle
```

### String Literal Fix Pattern:
```python
# Add at top of file:
from backend.constants import Protocols, ErrorMessages, AnalyticsPlatforms, Recommendations

# Before:
if url.startswith('https://'):
    # ...

# After:
if url.startswith(Protocols.HTTPS):
    # ...
```

### Empty Function Fix Pattern:
```python
# Before:
def process_data():
    pass

# After:
def process_data():
    """
    Process analytics data.
    
    TODO: Implement data processing logic
    This function is currently a placeholder for future implementation.
    """
    # Implementation pending
    pass
```

---

## 🎯 PROGRESS TRACKING

**Total Issues**: 78
**Fixed**: ___
**Remaining**: ___

**By Category:**
- Exception Handlers: ✅ 40 / 40 (COMPLETED)
- Duplicate Literals: ___ / 30
- Function Nesting: ___ / 6
- Other Issues: 1 / 2 (1 fixed - empty function)

---

## ✅ TESTING CHECKLIST

After fixing each file:
- [ ] Run linter to check for new issues
- [ ] Run unit tests for that file/module
- [ ] Test affected functionality manually
- [ ] Verify error handling still works correctly
- [ ] Check that constants are imported correctly

