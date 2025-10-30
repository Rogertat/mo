# Concurrency Configuration Guide

## 📍 Where to Change Settings

**File**: `backend/services/comprehensive_audit_service.py`  
**Lines**: 28-35

```python
MAX_CONCURRENT_AUDITS = 5  # URLs processed in parallel batches (recommended: 3-10)
MAX_CONCURRENT_PAGES = 3   # Max concurrent browser pages (recommended: 2-5)
```

## ⚙️ What Each Setting Controls

### 1. MAX_CONCURRENT_AUDITS
**What it does**: Controls how many URLs are processed in parallel batches before moving to the next batch.

**Example**: 
- If you have 20 URLs and `MAX_CONCURRENT_AUDITS = 5`
- Processing: URLs 1-5 (parallel) → URLs 6-10 (parallel) → URLs 11-15 → etc.

**Recommended values**:
- **Low resource machines** (1-2 CPU cores): `3`
- **Medium machines** (4-6 CPU cores): `5` (default)
- **High-end machines** (8+ CPU cores): `8-10`

### 2. MAX_CONCURRENT_PAGES
**What it does**: Semaphore limit - controls how many browser pages can be open simultaneously within the shared browser instance.

**Why it matters**: Even with a shared browser, opening too many pages at once can overwhelm memory.

**Recommended values**:
- **Low memory** (< 8GB RAM): `2`
- **Medium memory** (8-16GB RAM): `3` (default)
- **High memory** (16GB+ RAM): `4-5`

## 🎯 Quick Tuning Guide

### For Maximum Speed (High-End Hardware)
```python
MAX_CONCURRENT_AUDITS = 10
MAX_CONCURRENT_PAGES = 5
```
**Trade-off**: Uses maximum CPU and RAM, may slow down other processes

### For Balanced Performance (Default)
```python
MAX_CONCURRENT_AUDITS = 5
MAX_CONCURRENT_PAGES = 3
```
**Trade-off**: Good balance of speed and resource usage

### For Minimum Resource Usage (Low-End Hardware)
```python
MAX_CONCURRENT_AUDITS = 2
MAX_CONCURRENT_PAGES = 2
```
**Trade-off**: Slower execution but minimal resource usage

### For Production Servers
```python
MAX_CONCURRENT_AUDITS = 3
MAX_CONCURRENT_PAGES = 2
```
**Trade-off**: Stable, predictable resource usage, prevents overload

## 🔍 How It Works Together

With current settings (`MAX_CONCURRENT_AUDITS = 5`, `MAX_CONCURRENT_PAGES = 3`):

1. **Batch 1**: URLs 1-5 are queued
2. **Within batch**: Max 3 pages open at once (semaphore)
3. **Completion**: After Batch 1 finishes, Batch 2 (URLs 6-10) starts
4. **Result**: Controlled parallel processing without resource spikes

## 📊 Performance Impact

| Setting | Execution Time | CPU Usage | Memory Usage |
|---------|---------------|-----------|--------------|
| 2/2 (Low) | Slowest | 20-30% | 500MB-1GB |
| 5/3 (Default) | Medium | 40-60% | 1-2GB |
| 10/5 (High) | Fastest | 70-90% | 2-4GB |

## ⚠️ Important Notes

1. **Shared browser**: All URLs now share ONE browser instance (major optimization!)
2. **Semaphore prevents overload**: Even if `MAX_CONCURRENT_AUDITS = 10`, only 3 pages open simultaneously
3. **Monitor your system**: Start with defaults, increase if system can handle it
4. **Watch for errors**: If you see memory errors, reduce `MAX_CONCURRENT_PAGES`

## 🧪 Testing Your Settings

1. Change the values in `comprehensive_audit_service.py`
2. Run a multi-URL audit (depth: 50+)
3. Monitor system resources (Task Manager / Activity Monitor)
4. Adjust based on performance vs. resource usage

## 💡 Pro Tips

- **Adjust `MAX_CONCURRENT_PAGES` first**: This has the biggest impact on memory
- **Keep `MAX_CONCURRENT_PAGES ≤ MAX_CONCURRENT_AUDITS`**: Otherwise semaphore doesn't help
- **Test incrementally**: Don't jump from 3 to 10 - try 5 first, then 7, then 10
- **Log monitoring**: Check audit logs for "Using semaphore limit of X concurrent pages"

---
**Current Defaults**: `MAX_CONCURRENT_AUDITS = 5`, `MAX_CONCURRENT_PAGES = 3`  
**Location**: `backend/services/comprehensive_audit_service.py` lines 34-35

