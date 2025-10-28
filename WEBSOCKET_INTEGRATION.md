# WebSocket Real-Time Audit Tracking

## Overview
WebSocket integration provides real-time, bidirectional communication for audit tracking, enabling instant updates and improved user experience.

## Architecture

### Backend Components
- **WebSocket Manager** (`websocket_manager.py`)
  - Manages active WebSocket connections
  - Broadcasts messages to specific audit sessions
  - Handles connection lifecycle

### Frontend Components
- **WebSocket Service** (`audit-websocket.ts`)
  - Manages WebSocket connection
  - Provides event-based updates
  - Fallback polling mechanism

## Message Types

### Audit Status Update
```json
{
  "type": "audit_status_update",
  "payload": {
    "status": "RUNNING",
    "progress_percentage": 65,
    "current_activity": "Analyzing form analytics...",
    "url": "https://example.com"
  }
}
```

### Scenario Update
```json
{
  "type": "scenario_update",
  "payload": {
    "scenario_id": "scenario_1",
    "scenario_title": "Default Analytics Code Presence Detection",
    "status": "PASS",
    "evidence": ["AppMeasurement.js detected"]
  }
}
```

### Audit Completed
```json
{
  "type": "audit_completed",
  "payload": {
    "audit_id": 123,
    "health_score": 85,
    "overall_status": "PASS",
    "total_scenarios": 10,
    "passed_scenarios": 8,
    "failed_scenarios": 2
  }
}
```

## Usage Example

### Frontend WebSocket Connection
```typescript
import { auditWebSocket } from '@/services/audit-websocket';

// Connect to WebSocket
auditWebSocket.connect(auditSessionId);

// Listen for updates
auditWebSocket.onStatusUpdate((status) => {
  updateProgressBar(status.progress_percentage);
  updateCurrentActivity(status.current_activity);
});

auditWebSocket.onScenarioUpdate((scenario) => {
  updateScenarioStatus(scenario);
});

auditWebSocket.onComplete((finalResults) => {
  displayFinalResults(finalResults);
});

auditWebSocket.onError((error) => {
  handleWebSocketError(error);
});
```

## Benefits
- Instant progress updates
- Real-time scenario tracking
- Reduced server load compared to constant polling
- Improved user experience
- Fallback mechanism for connection issues

## Next Steps
1. Implement more granular WebSocket events
2. Add authentication to WebSocket connections
3. Enhance error handling
4. Optimize WebSocket message payload

## Performance Considerations
- Lightweight message format
- Minimal payload size
- Efficient connection management
- Fallback to REST API if WebSocket fails
