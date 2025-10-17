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
      this.listeners.onError?.({
        type: 'authentication_error',
        message: 'No API key found. Please log in.'
      });
      return;
    }
    
    // Construct WebSocket URL with API key using env config
    const baseHttp = API_CONFIG.PYTHON_API_URL; // e.g., http://localhost:8000
    // Determine ws protocol based on current page protocol
    const isHttps = typeof window !== 'undefined' && window.location.protocol === 'https:';
    const wsBase = baseHttp.replace(/^http/, isHttps ? 'wss' : 'ws');
    const wsUrl = `${wsBase}/ws/audit/${auditSessionId}?api_key=${encodeURIComponent(apiKey)}`;

    // Log connection attempt details for debugging
    console.log('WebSocket connection attempt:', {
      baseHttp,
      wsBase,
      wsUrl,
      auditSessionId,
      apiKey: apiKey ? 'present' : 'missing',
      isHttps,
      timestamp: new Date().toISOString()
    });

    this.socket = new WebSocket(wsUrl);

    this.socket.onopen = () => {
      console.log('WebSocket connection established');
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
      console.error('WebSocket error details:', {
        type: error.type,
        target: error.target,
        currentTarget: error.currentTarget,
        url: this.socket?.url,
        readyState: this.socket?.readyState,
        auditSessionId: this.auditSessionId,
        timestamp: new Date().toISOString()
      });
      
      // Enable polling fallback when WebSocket fails
      this.enablePollingFallback();
      
      this.listeners.onError?.({
        type: 'connection_error',
        message: 'WebSocket connection error - using polling fallback',
        originalError: error,
        url: this.socket?.url,
        auditSessionId: this.auditSessionId
      });
    };

    this.socket.onclose = (event) => {
      console.log('WebSocket connection closed', event);
      
      // Determine reason for closure
      if (event.code === 1008) {
        // Authentication or policy violation
        this.listeners.onError?.({
          type: 'authentication_error',
          message: 'WebSocket connection closed due to authentication failure',
          code: event.code,
          reason: event.reason
        });
        // Do not attempt to reconnect on auth failures
        return;
      } else if (!event.wasClean) {
        // Unexpected closure
        this.listeners.onError?.({
          type: 'connection_error',
          message: 'WebSocket connection closed unexpectedly',
          code: event.code,
          reason: event.reason
        });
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
    console.log('Enabling polling fallback for audit session:', this.auditSessionId);
    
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
        }
      } catch (error) {
        console.warn('Polling fallback error:', error);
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
