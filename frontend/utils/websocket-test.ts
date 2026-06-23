// WebSocket connectivity test utility
import { API_CONFIG } from '@/lib/api-config';

// Helper to get default base URL dynamically
const getDefaultBaseUrl = (): string => {
  try {
    return API_CONFIG.PYTHON_API_URL || 'http://localhost:8000';
  } catch {
    // Check for explicit API URL first
    if (import.meta.env.VITE_API_URL) {
      const baseUrl = (import.meta.env.VITE_API_URL as string).replace(/\/api$/, '');
      return baseUrl;
    }
    
    // Fallback to port-based URL
    const port = import.meta.env.VITE_API_PORT || import.meta.env.VITE_BACKEND_PORT || '8000';
    return `http://localhost:${port}`;
  }
};

export class WebSocketTest {
  private socket: WebSocket | null = null;

  async testConnection(baseUrl: string = getDefaultBaseUrl()): Promise<{
    success: boolean;
    error?: string;
    details?: any;
  }> {
    return new Promise((resolve) => {
      try {
        const wsUrl = baseUrl.replace(/^https:\/\//, 'wss://').replace(/^http:\/\//, 'ws://') + '/ws/test';
        console.log('Testing WebSocket connection to:', wsUrl);
        
        this.socket = new WebSocket(wsUrl);
        
        const timeout = setTimeout(() => {
          this.socket?.close();
          resolve({
            success: false,
            error: 'Connection timeout after 5 seconds',
            details: { wsUrl, readyState: this.socket?.readyState }
          });
        }, 5000);

        this.socket.onopen = () => {
          clearTimeout(timeout);
          console.log('WebSocket test connection successful');
          resolve({
            success: true,
            details: { wsUrl, readyState: this.socket?.readyState }
          });
          this.socket?.close();
        };

        this.socket.onerror = (error) => {
          clearTimeout(timeout);
          console.error('WebSocket test connection failed:', error);
          resolve({
            success: false,
            error: 'WebSocket connection failed',
            details: {
              wsUrl,
              error: {
                type: error.type,
                target: error.target,
                currentTarget: error.currentTarget
              },
              readyState: this.socket?.readyState
            }
          });
        };

        this.socket.onmessage = (event) => {
          console.log('WebSocket test message received:', event.data);
        };

      } catch (error) {
        resolve({
          success: false,
          error: 'Failed to create WebSocket connection',
          details: { error: error instanceof Error ? error.message : String(error) }
        });
      }
    });
  }

  async testAuditWebSocket(auditSessionId: string, authToken: string, baseUrl: string = getDefaultBaseUrl()): Promise<{
    success: boolean;
    error?: string;
    details?: any;
  }> {
    return new Promise((resolve) => {
      try {
        const wsUrl = `${baseUrl.replace(/^https:\/\//, 'wss://').replace(/^http:\/\//, 'ws://')}/ws/audit/${auditSessionId}?token=${encodeURIComponent(authToken)}`;
        console.log('Testing audit WebSocket connection to:', wsUrl);
        
        this.socket = new WebSocket(wsUrl);
        
        const timeout = setTimeout(() => {
          this.socket?.close();
          resolve({
            success: false,
            error: 'Connection timeout after 5 seconds',
            details: { wsUrl, readyState: this.socket?.readyState }
          });
        }, 5000);

        this.socket.onopen = () => {
          clearTimeout(timeout);
          console.log('Audit WebSocket test connection successful');
          resolve({
            success: true,
            details: { wsUrl, readyState: this.socket?.readyState }
          });
          this.socket?.close();
        };

        this.socket.onerror = (error) => {
          clearTimeout(timeout);
          console.error('Audit WebSocket test connection failed:', error);
          resolve({
            success: false,
            error: 'Audit WebSocket connection failed',
            details: {
              wsUrl,
              error: {
                type: error.type,
                target: error.target,
                currentTarget: error.currentTarget
              },
              readyState: this.socket?.readyState,
              auditSessionId,
              authToken: authToken ? 'present' : 'missing'
            }
          });
        };

        this.socket.onmessage = (event) => {
          console.log('Audit WebSocket test message received:', event.data);
        };

      } catch (error) {
        resolve({
          success: false,
          error: 'Failed to create audit WebSocket connection',
          details: { error: error instanceof Error ? error.message : String(error) }
        });
      }
    });
  }
}

// Export singleton instance
export const websocketTest = new WebSocketTest();
