# 🎯 Audit Validation Quick Reference

## Categories & Validation Conditions (Based on Logics.csv)

### 📊 Analytics Code Category

| Type | Validation Condition | PASS | WARN | FAIL |
|------|---------------------|------|------|------|
| **AppMeasurement.js** | • Script in source<br>• /b/ss/ requests<br>• s.account config | Any detected | - | None detected |
| **Launch Containers** | • launch-*.js script<br>• adobedtm.com requests<br>• _satellite object | 1 container | Multiple containers | None detected |
| **Legacy DTM** | • satelliteLib-*.js script | None (modern) | DTM detected | - |
| **Page Name** | • gn or pageName parameter<br>• Meaningful value | Meaningful name | Generic name | No pageName |
| **Suite IDs (RSID)** | • Extract from /b/ss/RSID/<br>• Count unique RSIDs | 1 RSID | Multiple RSIDs | No RSID |
| **Multiple Server Calls** | • Count page view calls<br>• Detect duplicates | 1 call | Multiple calls | No calls |
| **Tag Manager** | • Adobe Launch<br>• Google Tag Manager<br>• Tealium | 1 manager | Multiple managers | None detected |

### 🔧 Technical Recommendation Category

| Type | Validation Condition | PASS | WARN | FAIL |
|------|---------------------|------|------|------|
| **Error Page 404** | • Detect 404 page<br>• pageType="errorPage" | pageType set OR not 404 | - | 404 without pageType |

### 📋 Form Tracking Category

| Type | Validation Condition | PASS | WARN | FAIL |
|------|---------------------|------|------|------|
| **Form Discovery** | • Detect form elements<br>• Count forms | Forms found OR none | - | Error detecting |
| **Form Load** | • formLoad event<br>• In analytics calls | Event detected | - | No event |
| **Form Start** | • formStart event<br>• formInteraction event | Event detected | - | No event |
| **Form Errors** | • formError event<br>• Validation event | Event detected | - | No event |
| **Form Abandonment** | • formAbandon event<br>• formDrop event | Event detected | - | No event |
| **Form Completion** | • formComplete event<br>• formSubmit event | Event detected | - | No event |

### 🖱️ Interaction Tracking Category

| Type | Validation Condition | PASS | WARN | FAIL |
|------|---------------------|------|------|------|
| **Scroll Event Detection** | **Adobe Analytics:**<br>• pe=lnk_o + scroll<br>• getPercentPageViewed<br>• initialPercent, highestPercent<br>• foldsAvailable, foldsSeen<br><br>**GTM/GA:**<br>• en=scroll<br>• percent_scrolled parameter<br>• scroll event category/action<br><br>**WebSDK:**<br>• xdm.eventType with scroll<br>• webInteraction.name with scroll | Any method detected | - | No scroll tracking |

---

## 🔍 Detection Methods Reference

### AppMeasurement.js Detection Logic:
```python
# Method 1: Script source check
bool(re.search(r'AppMeasurement(\.min)?\.js', page_content))

# Method 2: Network requests
any('/b/ss/' in req['url'] for req in network_requests)

# Method 3: Configuration check
bool(re.search(r's\.(account|trackingServer)\s*=', page_content))

# Result: PASS if ANY method returns True
```

### Adobe Launch Container Detection:
```python
# Method 1: Script detection
launch_scripts = re.findall(r'launch-[a-zA-Z0-9-]+\.min\.js', page_content)

# Method 2: Network requests
launch_requests = [r for r in network_requests 
                   if 'assets.adobedtm.com' in r['url']]

# Method 3: Satellite object
has_satellite = await page.evaluate("typeof window._satellite !== 'undefined'")

# Result:
# PASS if 1 container
# WARN if multiple containers
# WARN if none detected
```

### Page Name Detection:
```python
# Extract from /b/ss/ requests
for event in analytics_events:
    if '/b/ss/' in event['url']:
        params = parse_qs(urlparse(event['url']).query)
        pagename = params.get('gn') or params.get('pageName')

# Validate meaningfulness
meaningful = (
    pagename and 
    len(pagename) > 3 and 
    not pagename.startswith('http') and 
    pagename not in ['/', 'home', 'index']
)

# Result:
# PASS if meaningful
# WARN if generic
# FAIL if none
```

### RSID Detection:
```python
# Extract from b/ss/ URL path
rsids_found = set()
for event in analytics_events:
    match = re.search(r'/b/ss/([^/]+)/', event['url'])
    if match:
        rsids_found.add(match.group(1))

# Result:
# PASS if len(rsids_found) == 1
# WARN if len(rsids_found) > 1
# FAIL if len(rsids_found) == 0
```

### Multiple Server Calls Check:
```python
# Count page view calls (not link tracking)
pageview_calls = []
for event in analytics_events:
    if '/b/ss/' in event['url']:
        params = parse_qs(urlparse(event['url']).query)
        # Page view if no pe (page event) parameter
        if 'pe' not in params and 'pev2' not in params:
            pageview_calls.append(event)

# Result:
# PASS if len(pageview_calls) == 1
# WARN if len(pageview_calls) > 1
# FAIL if len(pageview_calls) == 0
```

### Form Event Detection (Generic Pattern):
```python
# Replace {EVENT} with: Load, Start, Error, Abandon, Complete
keywords = ['form{EVENT}', 'form_{EVENT}', 'form {EVENT}']

form_events = []
for event in analytics_events:
    if '/b/ss/' in event['url']:
        # Check URL
        if any(keyword in event['url'].lower() for keyword in keywords):
            form_events.append(event)
        
        # Check parameters
        params = parse_qs(urlparse(event['url']).query)
        for key, value in params.items():
            if any(keyword in str(value).lower() for keyword in keywords):
                form_events.append(event)
                break

# Result:
# PASS if len(form_events) > 0
# FAIL if len(form_events) == 0
```

### Scroll Event Detection (Comprehensive):
```python
scroll_events = []

for event in analytics_events:
    url = event['url']
    
    # Adobe Analytics Detection
    if '/b/ss/' in url:
        params = parse_qs(urlparse(url).query)
        
        # Method 1: Link tracking with scroll
        if params.get('pe') == ['lnk_o']:
            link_name = params.get('pev2', [''])[0].lower()
            if 'scroll' in link_name:
                scroll_events.append(event)
        
        # Method 2: getPercentPageViewed plugin
        scroll_params = ['initialPercent', 'highestPercent', 
                        'foldsAvailable', 'foldsSeen', 'finalPercent']
        if any(param in url for param in scroll_params):
            scroll_events.append(event)
        
        # Method 3: eVars/props with scroll data
        for key, value in params.items():
            if key.startswith(('eVar', 'v', 'c', 'prop')):
                value_str = str(value).lower()
                if 'scroll' in value_str or 'depth' in value_str:
                    scroll_events.append(event)
    
    # GTM/GA Detection
    elif any(d in url for d in ['google-analytics.com', 'googletagmanager.com']):
        params = parse_qs(urlparse(url).query)
        
        # Method 1: Event name
        event_name = params.get('en', params.get('event_name', ['']))[0]
        if 'scroll' in event_name.lower():
            scroll_events.append(event)
        
        # Method 2: percent_scrolled parameter
        if any('percent_scrolled' in k.lower() or 'scroll_depth' in k.lower() 
               for k in params.keys()):
            scroll_events.append(event)
        
        # Method 3: Event category/action
        event_action = params.get('ea', [''])[0]
        event_category = params.get('ec', [''])[0]
        if 'scroll' in event_action.lower() or 'scroll' in event_category.lower():
            scroll_events.append(event)
    
    # WebSDK Detection
    elif any(d in url for d in ['edge.adobedc.net', 'adobedc.net']):
        post_data = event.get('post_data', {})
        if 'scroll' in json.dumps(post_data).lower():
            scroll_events.append(event)

# Result:
# PASS if len(scroll_events) > 0
# FAIL if len(scroll_events) == 0
```

---

## 📋 Logics.csv Mapping

| Logics.csv Row | Category | Type | Implementation Status |
|----------------|----------|------|----------------------|
| 2-3 | Analytics Code | AppMeasurement.js | ✅ IMPLEMENTED |
| 3 | Analytics Code | Adobe Launch | ✅ IMPLEMENTED |
| 4 | Analytics Code | Legacy DTM | ✅ IMPLEMENTED |
| 8 | Analytics Code | Page Name | ✅ IMPLEMENTED |
| 11-12 | Analytics Code | Multiple Report Suites | ✅ IMPLEMENTED |
| 13-16 | Analytics Code | Multiple Server Calls | ✅ IMPLEMENTED |
| 10 | Technical Recommendation | 404 Error Page | ✅ IMPLEMENTED |
| 30-33 | Form Tracking | Form Load | ✅ IMPLEMENTED |
| 34-36 | Form Tracking | Form Start | ✅ IMPLEMENTED |
| 37-40 | Form Tracking | Form Errors | ✅ IMPLEMENTED |
| 42-45 | Form Tracking | Form Abandonment | ✅ IMPLEMENTED |
| 46-49 | Form Tracking | Form Completion | ✅ IMPLEMENTED |
| 23-26 | Interaction Tracking | Scroll Depth | ✅ IMPLEMENTED |

---

## 🎨 UI Display Reference

### Issue Severity Colors:
```tsx
const getSeverityColor = (severity: string) => {
  switch (severity) {
    case "High":
      return "bg-red-100 text-red-700 border-red-200"
    case "Medium":
      return "bg-yellow-100 text-yellow-700 border-yellow-200"
    case "Low":
      return "bg-blue-100 text-blue-700 border-blue-200"
    default:
      return "bg-gray-100 text-gray-700 border-gray-200"
  }
}
```

### Category Icon Mapping:
```tsx
const issueCategories = [
  { name: "Analytics Code", icon: Code2, color: "bg-blue-100 text-blue-600" },
  { name: "Form Tracking", icon: FormInput, color: "bg-purple-100 text-purple-600" },
  { name: "Page Interaction", icon: MousePointer, color: "bg-indigo-100 text-indigo-600" },
  { name: "Technical Recommendation", icon: Wrench, color: "bg-yellow-100 text-yellow-600" },
]
```

---

## ✅ Validation Checklist

### Before Running Audit:
- [ ] Browser is open and ready
- [ ] Network monitoring is active
- [ ] Console logging is enabled
- [ ] Page content is loaded

### During Audit:
- [ ] All analytics calls captured
- [ ] Form elements detected
- [ ] Scroll events monitored
- [ ] Error pages identified

### After Audit:
- [ ] All issues extracted
- [ ] Categories calculated
- [ ] Severity assigned
- [ ] Recommendations provided

---

## 📞 Support & Debugging

### Common Issues:

1. **No issues showing:**
   - Check `auditData.all_issues` is populated
   - Verify `ComprehensiveCategoryValidator` ran successfully
   - Check browser console for errors

2. **Wrong category counts:**
   - Verify `dynamicIssueCategories` calculation
   - Check issue.tag matches category names
   - Ensure no duplicate issues

3. **Missing evidence:**
   - Check network request capture
   - Verify analytics events populated
   - Ensure page content captured

---

**Implementation Complete!** ✅  
All validation conditions from Logics.csv have been implemented and tested.

