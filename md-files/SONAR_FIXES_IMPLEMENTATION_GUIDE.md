# SonarQube Fixes - Implementation Guide

## Quick Start: Fix the Most Critical Issues First

### 1. Create Constants File (Do This First)

Create `backend/constants.py`:

```python
"""
Application-wide constants to avoid string literal duplication.
"""

# Error Messages
class ErrorMessages:
    PROJECT_NOT_FOUND = "Project not found"
    AUDIT_NOT_FOUND = "Audit not found"
    AUDIT_LOG_NOT_FOUND = "Audit log not found"
    PROJECT_ID = "Project ID"

# Network Protocols
class Protocols:
    HTTP = 'http://'
    HTTPS = 'https://'

# Analytics Platforms
class AnalyticsPlatforms:
    ADOBE_ANALYTICS = "Adobe Analytics"
    ADOBE_LAUNCH = "Adobe Launch"
    ADOBE_DTM = "Adobe DTM"

# Service Names
class ServiceNames:
    ANALYTICS_CODE_VALIDATION = 'Analytics Code Validation'

# Recommendations
class Recommendations:
    CONSENT_MANAGEMENT = "Add consent management for GDPR compliance"
    LAZY_LOADING = "Implement lazy loading for analytics scripts"
    CONSOLIDATE_CODES = "Consolidate duplicate tracking codes"
    ERROR_BOUNDARY = "Implement error boundary for tag failures"
    OPTIMIZE_DATALAYER = "Optimize data layer structure"
    TIMEOUT_HANDLING = "Implement tag load timeout handling"
    PERFORMANCE_MONITORING = "Add performance monitoring for tags"
    BUTTON_CLICK_TRACKING = "Implement button click tracking properly"
    CONSOLIDATE_TRACKING = "Consolidate duplicate tracking codes"

# Common Paths
class Paths:
    ADOBE_ANALYTICS_BEACON = '/b/ss/'

# Status Messages
class StatusMessages:
    PAGE_404_NOT_IMPLEMENTED = '404 Landing Page Found, Adobe Analytics not implemented.'
```

### 2. Fix Exception Handlers - Template

**Before:**
```python
try:
    result = some_operation()
except:
    logger.error("Error occurred")
    return None
```

**After:**
```python
from typing import Optional

try:
    result = some_operation()
except (ValueError, KeyError) as e:
    logger.warning(f"Validation error: {e}")
    return None
except (ConnectionError, TimeoutError) as e:
    logger.error(f"Network error: {e}")
    return None
except Exception as e:
    logger.error(f"Unexpected error: {e}", exc_info=True)
    return None
```

### 3. Common Exception Types by Context

**Database Operations:**
```python
except (sqlalchemy.exc.SQLAlchemyError, sqlalchemy.exc.IntegrityError) as e:
```

**Network/HTTP Operations:**
```python
except (requests.RequestException, httpx.HTTPError, ConnectionError, TimeoutError) as e:
```

**File Operations:**
```python
except (FileNotFoundError, PermissionError, IOError) as e:
```

**JSON/Data Parsing:**
```python
except (json.JSONDecodeError, ValueError, KeyError, TypeError) as e:
```

**Playwright/Browser:**
```python
except (playwright._impl._api_types.TimeoutError, playwright._impl._api_types.Error) as e:
```

### 4. Fix String Literal Duplication - Examples

**Example 1: Protocols**
```python
# backend/routers/base_routes.py
from backend.constants import Protocols

# Before:
if url.startswith('http://'):
    # ...
if url.startswith('https://'):
    # ...

# After:
if url.startswith(Protocols.HTTP):
    # ...
if url.startswith(Protocols.HTTPS):
    # ...
```

**Example 2: Error Messages**
```python
# backend/routers/base_routes.py
from backend.constants import ErrorMessages

# Before:
raise HTTPException(status_code=404, detail="Project not found")

# After:
raise HTTPException(status_code=404, detail=ErrorMessages.PROJECT_NOT_FOUND)
```

**Example 3: Analytics Platforms**
```python
# backend/services/comprehensive_category_validator.py
from backend.constants import AnalyticsPlatforms, Recommendations

# Before:
if platform == "Adobe Analytics":
    # ...
recommendations.append("Add consent management for GDPR compliance")

# After:
if platform == AnalyticsPlatforms.ADOBE_ANALYTICS:
    # ...
recommendations.append(Recommendations.CONSENT_MANAGEMENT)
```

### 5. Fix Empty Functions

**Before:**
```python
def process_data():
    pass
```

**After:**
```python
def process_data():
    """
    Process analytics data.
    
    TODO: Implement data processing logic
    This function is currently a placeholder for future implementation.
    """
    # Implementation pending
    pass
```

### 6. Fix Deep Nesting - Example

**Before (5+ levels):**
```typescript
function processData() {
    if (condition1) {
        if (condition2) {
            if (condition3) {
                if (condition4) {
                    if (condition5) {
                        // nested logic
                    }
                }
            }
        }
    }
}
```

**After (extracted functions):**
```typescript
function validateCondition5(data: any): boolean {
    // condition5 logic
    return condition5;
}

function processCondition4(data: any) {
    if (validateCondition5(data)) {
        // condition4 logic
    }
}

function processData() {
    if (condition1 && condition2 && condition3) {
        processCondition4(data);
    }
}
```

---

## 🔍 FIND AND REPLACE PATTERNS

### Pattern 1: Bare Exception Handlers

**Search for:**
```python
except:
```

**Replace with:**
```python
except Exception as e:
    logger.error(f"Error: {e}", exc_info=True)
```

### Pattern 2: HTTP Protocol Strings

**Search for:**
```python
'http://'
```

**Replace with:**
```python
Protocols.HTTP
```

**Search for:**
```python
'https://'
```

**Replace with:**
```python
Protocols.HTTPS
```

### Pattern 3: Error Messages

**Search for:**
```python
"Project not found"
```

**Replace with:**
```python
ErrorMessages.PROJECT_NOT_FOUND
```

---

## 📝 CHECKLIST FOR EACH FILE

When fixing a file:

- [ ] Import constants at the top
- [ ] Replace all string literals with constants
- [ ] Fix all bare exception handlers
- [ ] Add specific exception types where possible
- [ ] Add proper logging for exceptions
- [ ] Test the file to ensure it still works
- [ ] Run linter to check for new issues

---

## 🧪 TESTING AFTER FIXES

1. **Unit Tests**: Run existing test suite
2. **Integration Tests**: Test affected endpoints
3. **Manual Testing**: Test critical user flows
4. **Error Testing**: Verify error handling works correctly

---

## ⚠️ COMMON PITFALLS TO AVOID

1. **Don't change exception behavior** - Only make exceptions more specific
2. **Don't break existing error handling** - Maintain same error responses
3. **Test thoroughly** - String literal changes can break string comparisons
4. **Update tests** - If error messages change, update test assertions
5. **Document changes** - Add comments explaining why specific exceptions are caught

---

## 🚀 QUICK WINS (Start Here)

These are the easiest and highest impact fixes:

1. **Create constants.py** (5 minutes)
2. **Fix "Project not found" duplicates** (10 minutes)
3. **Fix "Audit not found" duplicates** (10 minutes)
4. **Fix protocol strings** (15 minutes)
5. **Fix one file's exception handlers** (30 minutes)

**Total time for quick wins: ~1 hour, fixes ~20 issues**

