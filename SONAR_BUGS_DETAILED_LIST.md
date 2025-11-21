# SonarQube Bugs - Detailed List with Line Numbers

## 🔴 HIGH PRIORITY - Exception Handling Issues

### backend/services/advanced_analytics_audit_engine.py
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 363 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 378 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 414 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 451 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 453 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 485 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 1098 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 115 | Duplicate literal | `'http://'` (10 times) | Extract to constant `Protocols.HTTP` |
| 115 | Duplicate literal | `'https://'` (10 times) | Extract to constant `Protocols.HTTPS` |
| 343 | Duplicate literal | `'/b/ss/'` (3 times) | Extract to constant `Paths.ADOBE_ANALYTICS_BEACON` |
| 389 | Empty function | Empty `pass` function | Add TODO comment or implement |
| 658 | Duplicate literal | `'Analytics Code Validation'` (3 times) | Extract to constant `ServiceNames.ANALYTICS_CODE_VALIDATION` |

### backend/services/page404_tracking_engine.py
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 142 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 144 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 249 | Duplicate literal | `'404 Landing Page Found, Adobe Analytics not implemented.'` (3 times) | Extract to constant `StatusMessages.PAGE_404_NOT_IMPLEMENTED` |

### backend/services/comprehensive_audit_service.py
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 589 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 119 | Duplicate literal | `'http://'` (3 times) | Extract to constant `Protocols.HTTP` |
| 1062 | Duplicate literal | `"Adobe Analytics"` (5 times) | Extract to constant `AnalyticsPlatforms.ADOBE_ANALYTICS` |
| 1066 | Duplicate literal | `"Adobe Launch"` (3 times) | Extract to constant `AnalyticsPlatforms.ADOBE_LAUNCH` |
| 1066 | Duplicate literal | `"Adobe DTM"` (3 times) | Extract to constant `AnalyticsPlatforms.ADOBE_DTM` |
| 1086 | Duplicate literal | `"Add consent management for GDPR compliance"` (5 times) | Extract to constant `Recommendations.CONSENT_MANAGEMENT` |
| 1170 | Duplicate literal | `'Adobe Analytics'` (7 times) | Extract to constant `AnalyticsPlatforms.ADOBE_ANALYTICS` |
| 1419 | Duplicate literal | `"Implement lazy loading for analytics scripts"` (3 times) | Extract to constant `Recommendations.LAZY_LOADING` |
| 1421 | Duplicate literal | `"Consolidate duplicate tracking codes"` (3 times) | Extract to constant `Recommendations.CONSOLIDATE_CODES` |
| 1422 | Duplicate literal | `"Implement error boundary for tag failures"` (3 times) | Extract to constant `Recommendations.ERROR_BOUNDARY` |
| 1424 | Duplicate literal | `"Optimize data layer structure"` (3 times) | Extract to constant `Recommendations.OPTIMIZE_DATALAYER` |
| 1425 | Duplicate literal | `"Implement tag load timeout handling"` (3 times) | Extract to constant `Recommendations.TIMEOUT_HANDLING` |
| 1426 | Duplicate literal | `"Add performance monitoring for tags"` (3 times) | Extract to constant `Recommendations.PERFORMANCE_MONITORING` |

### backend/services/form_tracking_engine.py
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 91 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 95 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 144 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |

### backend/services/cta_tracking_engine.py
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 156 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 176 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 178 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 208 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 245 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 264 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 273 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 295 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 313 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 337 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 358 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 380 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 452 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 504 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 582 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 592 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 678 | Type mismatch | Function argument type mismatch | Review and fix argument type |
| 772 | Duplicate literal | `"https://"` (4 times) | Extract to constant `Protocols.HTTPS` |
| 786 | Duplicate literal | `"Implement button click tracking properly"` (3 times) | Extract to constant `Recommendations.BUTTON_CLICK_TRACKING` |

### backend/database.py
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 173 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |

### backend/routers/websocket_routes.py
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 61 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |

### backend/routers/base_routes.py
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 2481 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 2489 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |
| 636 | Duplicate literal | `'http://'` (3 times) | Extract to constant `Protocols.HTTP` |
| 638 | Duplicate literal | `'https://'` (3 times) | Extract to constant `Protocols.HTTPS` |
| 1783 | Duplicate literal | `"Audit log not found"` (3 times) | Extract to constant `ErrorMessages.AUDIT_LOG_NOT_FOUND` |
| 40 | Duplicate literal | `"Project not found"` (8 times) | Extract to constant `ErrorMessages.PROJECT_NOT_FOUND` |
| 1592 | Duplicate literal | `"Audit not found"` (8 times) | Extract to constant `ErrorMessages.AUDIT_NOT_FOUND` |

### backend/services/real_time_audit_monitor.py
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 109 | Bare exception | `except:` | Replace with `except Exception as e:` or specific exception |

### backend/services/quick_analytics_scan_service.py
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 167 | Duplicate literal | `"https://"` (4 times) | Extract to constant `Protocols.HTTPS` |

### backend/services/comprehensive_category_validator.py
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 599 | Duplicate literal | `"Adobe Analytics"` (5 times) | Extract to constant `AnalyticsPlatforms.ADOBE_ANALYTICS` |
| 603 | Duplicate literal | `"Adobe Launch"` (3 times) | Extract to constant `AnalyticsPlatforms.ADOBE_LAUNCH` |
| 603 | Duplicate literal | `"Adobe DTM"` (3 times) | Extract to constant `AnalyticsPlatforms.ADOBE_DTM` |
| 623 | Duplicate literal | `"Add consent management for GDPR compliance"` (5 times) | Extract to constant `Recommendations.CONSENT_MANAGEMENT` |
| 707 | Duplicate literal | `'Adobe Analytics'` (7 times) | Extract to constant `AnalyticsPlatforms.ADOBE_ANALYTICS` |
| 1090 | Duplicate literal | `"Implement lazy loading for analytics scripts"` (3 times) | Extract to constant `Recommendations.LAZY_LOADING` |
| 1092 | Duplicate literal | `"Consolidate duplicate tracking codes"` (3 times) | Extract to constant `Recommendations.CONSOLIDATE_CODES` |
| 1093 | Duplicate literal | `"Implement error boundary for tag failures"` (3 times) | Extract to constant `Recommendations.ERROR_BOUNDARY` |
| 1095 | Duplicate literal | `"Optimize data layer structure"` (3 times) | Extract to constant `Recommendations.OPTIMIZE_DATALAYER` |
| 1096 | Duplicate literal | `"Implement tag load timeout handling"` (3 times) | Extract to constant `Recommendations.TIMEOUT_HANDLING` |
| 1097 | Duplicate literal | `"Add performance monitoring for tags"` (3 times) | Extract to constant `Recommendations.PERFORMANCE_MONITORING` |

### backend/schemas.py
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 794 | Duplicate literal | `"Project ID"` (5 times) | Extract to constant `ErrorMessages.PROJECT_ID` |

---

## 🟡 MEDIUM PRIORITY - Function Nesting Issues

### frontend/components/chunk-error-handler.tsx
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 105 | Deep nesting (>4 levels) | Nested functions/conditionals | Extract nested logic to separate functions |
| 111 | Deep nesting (>4 levels) | Nested functions/conditionals | Extract nested logic to separate functions |
| 174 | Deep nesting (>4 levels) | Nested functions/conditionals | Extract nested logic to separate functions |
| 178 | Deep nesting (>4 levels) | Nested functions/conditionals | Extract nested logic to separate functions |

### frontend/components/smart-scan-step.tsx
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 337 | Deep nesting (>4 levels) | Nested functions/conditionals | Extract nested logic to separate functions |

### frontend/components/audit-results-real.tsx
| Line | Issue | Current Code Pattern | Fix Required |
|------|-------|---------------------|--------------|
| 972 | Deep nesting (>4 levels) | Nested functions/conditionals | Extract nested logic to separate functions |
| 1061 | Deep nesting (>4 levels) | Nested functions/conditionals | Extract nested logic to separate functions |

---

## 📊 SUMMARY BY FILE

### Backend Files (Total: 11 files, ~70 issues)

1. **backend/services/advanced_analytics_audit_engine.py** - 12 issues
   - 7 bare exceptions
   - 4 duplicate literals
   - 1 empty function

2. **backend/services/comprehensive_audit_service.py** - 13 issues
   - 1 bare exception
   - 12 duplicate literals

3. **backend/services/comprehensive_category_validator.py** - 11 issues
   - 11 duplicate literals

4. **backend/services/cta_tracking_engine.py** - 18 issues
   - 16 bare exceptions
   - 1 type mismatch
   - 2 duplicate literals

5. **backend/routers/base_routes.py** - 6 issues
   - 2 bare exceptions
   - 4 duplicate literals

6. **backend/services/page404_tracking_engine.py** - 3 issues
   - 2 bare exceptions
   - 1 duplicate literal

7. **backend/services/form_tracking_engine.py** - 3 issues
   - 3 bare exceptions

8. **backend/services/quick_analytics_scan_service.py** - 1 issue
   - 1 duplicate literal

9. **backend/database.py** - 1 issue
   - 1 bare exception

10. **backend/routers/websocket_routes.py** - 1 issue
    - 1 bare exception

11. **backend/services/real_time_audit_monitor.py** - 1 issue
    - 1 bare exception

12. **backend/schemas.py** - 1 issue
    - 1 duplicate literal

### Frontend Files (Total: 3 files, 6 issues)

1. **frontend/components/chunk-error-handler.tsx** - 4 issues
   - 4 deep nesting issues

2. **frontend/components/smart-scan-step.tsx** - 1 issue
   - 1 deep nesting issue

3. **frontend/components/audit-results-real.tsx** - 2 issues
   - 2 deep nesting issues

---

## 🎯 FIX ORDER RECOMMENDATION

### Batch 1: Exception Handlers (40 issues)
Fix all bare exception handlers first - highest impact on code quality.

### Batch 2: Duplicate String Literals (30 issues)
Extract all duplicate strings to constants - improves maintainability.

### Batch 3: Function Nesting (6 issues)
Refactor deeply nested functions - improves readability.

### Batch 4: Other Issues (2 issues)
- Empty function
- Type mismatch

---

## ✅ CHECKLIST FORMAT

Use this format when fixing each file:

```
[ ] backend/services/advanced_analytics_audit_engine.py
    [ ] Line 363 - Fix bare exception
    [ ] Line 378 - Fix bare exception
    [ ] Line 414 - Fix bare exception
    [ ] Line 451 - Fix bare exception
    [ ] Line 453 - Fix bare exception
    [ ] Line 485 - Fix bare exception
    [ ] Line 1098 - Fix bare exception
    [ ] Line 115 - Extract 'http://' to constant
    [ ] Line 115 - Extract 'https://' to constant
    [ ] Line 343 - Extract '/b/ss/' to constant
    [ ] Line 389 - Fix empty function
    [ ] Line 658 - Extract 'Analytics Code Validation' to constant
```

Repeat for all files listed above.

