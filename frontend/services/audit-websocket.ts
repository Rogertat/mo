import { AuditApiService } from '@/lib/audit-api';
import { API_CONFIG } from '@/lib/api-config';
import { getAuthToken } from '@/lib/auth';

export function mapAuditProgressStage(state: string): string {
  switch (String(state || "").toUpperCase()) {
    case "CREATED":
      return "You started an inspect — opening the site and preparing the site."
    case "DISCOVERING":
      return "Site's open. Loading the page so we can check tracking."
    case "QUEUING_PAGES":
    case "SCANNING_PAGES":
      return "Checking pages"
    case "AGGREGATING":
      return "Pages checked. Building your tracking findings."
    case "VERIFYING":
      return "Pages checked. Building your tracking findings."
    case "COMPLETED":
    case "PARTIAL":
    case "FAILED":
      return "Inspect complete. Open the findings."
    default:
      return "You started an inspect — opening the site and preparing the site."
  }
}

function mapAuditProgressPayload(data: any) {
  const ledger = data?.page_ledger || {}
  const completed = Number(ledger.completed || 0)
  const failed = Number(ledger.failed || 0)
  const total = Number(ledger.page_count || 0)
  const percent = total > 0 ? Math.min(99, Math.round(((completed + failed) / total) * 100)) : 0
  return {
    status: "RUNNING",
    progress_percentage: percent,
    current_stage: mapAuditProgressStage(data?.state),
    current_activity: mapAuditProgressStage(data?.state),
    pages_found: total,
    pages_checked: completed,
    pages_needing_retry: failed,
    page_ledger: ledger,
  }
}

export class AuditWebSocketService {
  private socket: WebSocket | null = null;
  private auditSessionId: string | null = null;
  private reconnectAttempts = 0;
  private readonly maxReconnectAttempts = 5;
  private reconnectTimer: any = null;
  private isPollingActive: boolean = false; // Track if polling fallback is active
  private readonly listeners: {
    onStatusUpdate?: (status: any) => void;
    onScenarioUpdate?: (scenario: any) => void;
    onComplete?: (finalResults: any) => void;
    onError?: (error: any) => void;
    onConnectionStatusChange?: (status: 'connected' | 'disconnected' | 'polling') => void;
  } = {};

  connect(auditSessionId: string) {
    // Same session already connecting/open — avoid close-during-CONNECTING races
    // that produce "WebSocket is closed before the connection is established".
    if (
      this.auditSessionId === auditSessionId &&
      this.socket &&
      (this.socket.readyState === WebSocket.CONNECTING ||
        this.socket.readyState === WebSocket.OPEN)
    ) {
      return;
    }

    if (this.socket) {
      this.disconnect({ preserveListeners: true });
    }

    this.auditSessionId = auditSessionId;
    
    const authToken = getAuthToken();
    if (!authToken) {
      console.warn('No auth token found for WebSocket connection, attempting without authentication');
    }

    const baseHttp = API_CONFIG.PYTHON_API_URL;
    const wsBase = baseHttp.replace(/^https:\/\//, 'wss://').replace(/^http:\/\//, 'ws://');
    const wsUrl = authToken
      ? `${wsBase}/ws/audit/${auditSessionId}?token=${encodeURIComponent(authToken)}`
      : `${wsBase}/ws/audit/${auditSessionId}`;

    try {
      this.socket = new WebSocket(wsUrl);
    } catch (error) {
      console.error('Failed to create WebSocket connection:', error);
      this.listeners.onError?.({
        type: 'connection_error',
        message: 'Failed to create WebSocket connection',
        originalError: error
      });
      return;
    }

    this.socket.onopen = () => {
      this.listeners.onConnectionStatusChange?.('connected');
    };

    this.socket.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        this.handleMessage(data);
      } catch (error) {
        console.error('Error parsing WebSocket message:', error);
        this.listeners.onError?.({
          type: 'parsing_error',
          message: 'Failed to parse WebSocket message',
          originalError: error
        });
      }
    };

    this.socket.onerror = (error) => {
      // WebSocket error events don't provide detailed info, so we extract from readyState
      const readyState = this.socket?.readyState;
      
      // Helper function to extract nested ternary for readyStateText
      const getReadyStateText = (state: number | undefined): string => {
        if (state === WebSocket.CONNECTING) return 'CONNECTING';
        if (state === WebSocket.OPEN) return 'OPEN';
        if (state === WebSocket.CLOSING) return 'CLOSING';
        if (state === WebSocket.CLOSED) return 'CLOSED';
        return 'UNKNOWN';
      };
      
      // Helper function to extract nested ternary for likelyCause
      const getLikelyCause = (state: number | undefined): string => {
        if (state === WebSocket.CLOSED) {
          return 'Server unreachable, network issue, or connection refused';
        }
        if (state === WebSocket.CONNECTING) {
          return 'Connection timeout or server not responding';
        }
        return 'Unknown WebSocket error';
      };
      
      const readyStateText = getReadyStateText(readyState);
      const likelyCause = getLikelyCause(readyState);
      
      const errorInfo = {
        readyState: readyState,
        readyStateText: readyStateText,
        url: this.socket?.url,
        auditSessionId: this.auditSessionId,
        timestamp: new Date().toISOString(),
        // Common causes based on readyState
        likelyCause: likelyCause
      };
      
      // Use console.warn instead of console.error to avoid Next.js error interception
      // Since polling fallback handles this, it's not a critical error
      console.warn('WebSocket error details:', JSON.stringify(errorInfo, null, 2));
      
      // Enable polling fallback when WebSocket fails
      this.enablePollingFallback();
      
      // Don't show error to user if polling fallback is available
      // Just log it for debugging
      console.warn('WebSocket connection failed, using polling fallback for real-time updates');
      
      // Only show error if polling is also not available (no auditSessionId means no fallback)
      if (!this.auditSessionId) {
        this.listeners.onError?.({
          type: 'connection_error',
          message: 'WebSocket connection error - using polling fallback',
          details: errorInfo,
          url: this.socket?.url,
          auditSessionId: this.auditSessionId
        });
      }
    };

    this.socket.onclose = (event) => {
      const closeInfo = {
        code: event.code,
        reason: event.reason || 'No reason provided',
        wasClean: event.wasClean,
        timestamp: new Date().toISOString()
      };
      
      // Don't trigger error for clean closures or when polling fallback is active
      if (event.wasClean) {
        // Clean closure - no error needed
        this.listeners.onConnectionStatusChange?.('disconnected');
        return;
      }
      
      // Determine reason for closure
      if (event.code === 1008) {
        // Authentication or policy violation
        this.listeners.onError?.({
          type: 'authentication_error',
          message: 'WebSocket connection closed due to authentication failure',
          code: event.code,
          reason: event.reason,
          details: closeInfo
        });
        // Do not attempt to reconnect on auth failures
        return;
      } else if (event.code === 1006) {
        // Abnormal closure (connection lost) — expected during navigation; start polling.
        if (this.auditSessionId && !this.isPollingActive) {
          console.warn('WebSocket abnormal closure (code 1006) - starting polling fallback');
          this.enablePollingFallback();
        } else if (!this.auditSessionId) {
          // No fallback available, show error
          this.listeners.onError?.({
            type: 'connection_error',
            message: 'WebSocket connection closed unexpectedly - server may be unreachable',
            code: event.code,
            reason: event.reason || 'Connection lost (server may be unreachable)',
            details: closeInfo
          });
        }
        // Don't schedule reconnect if polling is active
        return;
      } else if (!event.wasClean) {
        // Other unexpected closures
        // Only show error if polling is not active
        if (!this.isPollingActive) {
          this.listeners.onError?.({
            type: 'connection_error',
            message: 'WebSocket connection closed unexpectedly',
            code: event.code,
            reason: event.reason,
            details: closeInfo
          });
          this.scheduleReconnect();
        }
      }
    };
  }

  private handleMessage(data: any) {
    switch (data.type) {
      case 'audit_status_update':
        this.listeners.onStatusUpdate?.(data.payload);
        break;
      case 'scenario_update':
        this.listeners.onScenarioUpdate?.(data.payload);
        break;
      case 'audit_completed':
        this.listeners.onComplete?.(data.payload);
        break;
      case 'audit_progress':
        this.listeners.onStatusUpdate?.(mapAuditProgressPayload(data));
        break;
      default:
        console.warn('Unknown WebSocket message type:', data.type);
    }
  }

  disconnect(options?: { preserveListeners?: boolean }) {
    if (this.socket) {
      const socket = this.socket;
      this.socket = null;
      // Drop handlers before close so a CONNECTING abort does not log as a failure.
      socket.onopen = null;
      socket.onmessage = null;
      socket.onerror = null;
      socket.onclose = null;
      try {
        if (
          socket.readyState === WebSocket.CONNECTING ||
          socket.readyState === WebSocket.OPEN
        ) {
          socket.close();
        }
      } catch {
        // Ignore close errors on already-dead sockets.
      }
    }
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    // Clean up polling fallback
    this.disablePollingFallback();
    this.reconnectAttempts = 0;
    this.isPollingActive = false;
    if (!options?.preserveListeners) {
      this.auditSessionId = null;
    }
    this.listeners.onConnectionStatusChange?.('disconnected');
  }

  // Fallback method if WebSocket fails
  async pollAuditStatus() {
    if (!this.auditSessionId) {
      throw new Error('No active audit session');
    }

    try {
      const status = await AuditApiService.getAuditStatus(this.auditSessionId);
      this.listeners.onStatusUpdate?.(status);
      return status;
    } catch (error) {
      console.error('Error polling audit status:', error);
      this.listeners.onError?.({
        type: 'polling_error',
        message: 'Error polling audit status',
        originalError: error,
        auditSessionId: this.auditSessionId
      });
      throw error;
    }
  }

  // Enable polling fallback when WebSocket fails
  private enablePollingFallback() {
    if (!this.auditSessionId) {
      console.warn('Cannot enable polling fallback: no audit session ID');
      return;
    }
    
    // Prevent duplicate polling setup
    if (this.isPollingActive) {
      return;
    }

    // Clear any prior interval without clearing the active flag we are about to set
    if ((this as any).pollingInterval) {
      clearInterval((this as any).pollingInterval);
      (this as any).pollingInterval = null;
    }

    this.isPollingActive = true;
    this.listeners.onConnectionStatusChange?.('polling');
    
    // Start polling every 3 seconds as fallback
    const pollInterval = setInterval(async () => {
      if (!this.auditSessionId) {
        clearInterval(pollInterval);
        this.isPollingActive = false;
        return;
      }

      try {
        const status = await AuditApiService.getAuditStatus(this.auditSessionId);
        this.listeners.onStatusUpdate?.(status);
        
        // Check for all completed statuses, not just 'COMPLETED'
        const completedStatuses = ["COMPLETED", "PASS", "WARN", "FAIL", "POOR", "EXCELLENT", "GOOD", "FAIR", "CRITICAL", "CANCELLED", "UNKNOWN"]
        const isCompleted = status?.status && completedStatuses.includes(status.status.toUpperCase())
        const isProgressComplete = status?.progress_percentage === 100 && status?.status !== 'RUNNING'
        
        // If audit is completed, trigger completion and stop polling
        if (isCompleted || isProgressComplete) {
          this.listeners.onComplete?.(status);
          clearInterval(pollInterval);
          (this as any).pollingInterval = null;
          this.isPollingActive = false;
        }
      } catch (error) {
        console.warn('Polling fallback error:', error);
        // Don't stop polling on individual errors, just log them
      }
    }, 3000);

    // Store interval ID for cleanup
    (this as any).pollingInterval = pollInterval;
  }

  // Disable polling fallback
  private disablePollingFallback() {
    if ((this as any).pollingInterval) {
      clearInterval((this as any).pollingInterval);
      (this as any).pollingInterval = null;
    }
    this.isPollingActive = false;
  }

  // Event listener registration methods
  onStatusUpdate(callback: (status: any) => void) {
    this.listeners.onStatusUpdate = callback;
  }

  onScenarioUpdate(callback: (scenario: any) => void) {
    this.listeners.onScenarioUpdate = callback;
  }

  onComplete(callback: (finalResults: any) => void) {
    this.listeners.onComplete = callback;
  }

  onError(callback: (error: any) => void) {
    this.listeners.onError = callback;
  }

  onConnectionStatusChange(callback: (status: 'connected' | 'disconnected' | 'polling') => void) {
    this.listeners.onConnectionStatusChange = callback;
  }

  private scheduleReconnect() {
    if (!this.auditSessionId) return;
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      this.listeners.onError?.({
        type: 'reconnect_failed',
        message: `Failed to reconnect after ${this.maxReconnectAttempts} attempts`
      });
      return;
    }
    const delay = Math.min(30000, 1000 * Math.pow(2, this.reconnectAttempts)); // 1s, 2s, 4s, ... up to 30s
    this.reconnectAttempts += 1;
    this.reconnectTimer = setTimeout(() => {
      if (this.auditSessionId) {
        this.connect(this.auditSessionId);
      }
    }, delay);
  }
}

// Singleton instance for easy access
export const auditWebSocket = new AuditWebSocketService();
