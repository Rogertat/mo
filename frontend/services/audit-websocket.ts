import { AuditApiService } from '@/lib/audit-api';
import { API_CONFIG } from '@/lib/api-config';
import { getApiKey } from '@/lib/auth'; // Assume this function exists to retrieve API key

export class AuditWebSocketService {
  private socket: WebSocket | null = null;
  private auditSessionId: string | null = null;
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 5;
  private reconnectTimer: any = null;
  private listeners: {
    onStatusUpdate?: (status: any) => void;
    onScenarioUpdate?: (scenario: any) => void;
    onComplete?: (finalResults: any) => void;
    onError?: (error: any) => void;
    onConnectionStatusChange?: (status: 'connected' | 'disconnected' | 'polling') => void;
  } = {};

  constructor() {}

  connect(auditSessionId: string) {
    if (this.socket) {
      this.disconnect();
    }

    this.auditSessionId = auditSessionId;
    
    // Retrieve API key for authentication
    const apiKey = getApiKey();
    if (!apiKey) {
      // No API key - immediately enable polling fallback instead of trying WebSocket
      console.debug('No API key found, using polling fallback for real-time updates');
      this.enablePollingFallback();
      return;
    }
    
    // Construct WebSocket URL with API key using env config
    const baseHttp = API_CONFIG.PYTHON_API_URL; // e.g., http://localhost:8000
    // Determine ws protocol based on current page protocol
    const isHttps = typeof window !== 'undefined' && window.location.protocol === 'https:';
    const wsBase = baseHttp.replace(/^http/, isHttps ? 'wss' : 'ws');
    const wsUrl = apiKey 
      ? `${wsBase}/ws/audit/${auditSessionId}?api_key=${encodeURIComponent(apiKey)}`
      : `${wsBase}/ws/audit/${auditSessionId}`;

    // Log connection attempt details for debugging (debug level only)
    console.debug('WebSocket connection attempt:', {
      wsUrl,
      auditSessionId,
      hasApiKey: !!apiKey
    });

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
      console.debug('WebSocket connection established');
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
      // Log error details for debugging (but not as error level)
      console.debug('WebSocket connection failed, enabling polling fallback:', {
        type: error?.type || 'unknown',
        url: this.socket?.url,
        readyState: this.socket?.readyState,
        auditSessionId: this.auditSessionId,
        timestamp: new Date().toISOString()
      });
      
      // Enable polling fallback when WebSocket fails
      this.enablePollingFallback();
      
      // Don't show error to user - polling fallback handles updates
      // This is expected behavior when WebSocket auth fails
    };

    this.socket.onclose = (event) => {
      console.debug('WebSocket connection closed:', {
        code: event.code,
        reason: event.reason,
        wasClean: event.wasClean,
        auditSessionId: this.auditSessionId
      });
      
      // Determine reason for closure
      if (event.code === 1008) {
        // Authentication or policy violation - this is expected, don't show error
        console.debug('WebSocket closed due to authentication failure - using polling fallback');
        this.enablePollingFallback();
        return;
      } else if (!event.wasClean) {
        // Unexpected closure - enable polling fallback
        console.debug('WebSocket closed unexpectedly - using polling fallback');
        this.enablePollingFallback();
        this.scheduleReconnect();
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
      default:
        console.warn('Unknown WebSocket message type:', data.type);
    }
  }

  disconnect() {
    if (this.socket) {
      this.socket.close();
      this.socket = null;
    }
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    // Clean up polling fallback
    this.disablePollingFallback();
    this.reconnectAttempts = 0;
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
      this.listeners.onError?.(error);
      throw error;
    }
  }

  // Enable polling fallback when WebSocket fails
  private enablePollingFallback() {
    if (!this.auditSessionId) {
      console.debug('Cannot enable polling fallback: no audit session ID');
      return;
    }
    
    // Don't log this as it's expected behavior
    this.listeners.onConnectionStatusChange?.('polling');
    
    // Clear any existing polling interval
    this.disablePollingFallback();
    
    // Start polling every 3 seconds as fallback
    const pollInterval = setInterval(async () => {
      if (!this.auditSessionId) {
        clearInterval(pollInterval);
        return;
      }

      try {
        const status = await AuditApiService.getAuditStatus(this.auditSessionId);
        this.listeners.onStatusUpdate?.(status);
        
        // If audit is completed, trigger completion and stop polling
        if (status?.status === 'COMPLETED') {
          this.listeners.onComplete?.(status);
          clearInterval(pollInterval);
          (this as any).pollingInterval = null;
        }
      } catch (error) {
        // Silently handle polling errors - don't log them
        // This prevents console spam when API is temporarily unavailable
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
