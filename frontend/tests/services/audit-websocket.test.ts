/**
 * Comprehensive tests for AuditWebSocketService
 * Includes unit tests, integration tests, edge cases, and negative test cases
 */
import { AuditWebSocketService, mapAuditProgressStage } from '@/services/audit-websocket';
import { AuditApiService } from '@/lib/audit-api';

// Mock dependencies
jest.mock('@/lib/audit-api', () => ({
  AuditApiService: {
    getAuditStatus: jest.fn(),
  },
}));
jest.mock('@/lib/api-config', () => ({
  API_CONFIG: {
    PYTHON_API_URL: 'http://localhost:8000',
  },
}));
jest.mock('@/lib/auth', () => ({
  getAuthToken: jest.fn(() => 'test-auth-token'),
}));

describe('AuditWebSocketService', () => {
  let service: AuditWebSocketService;
  let mockWebSocket: any;

  beforeEach(() => {
    service = new AuditWebSocketService();

    mockWebSocket = {
      readyState: WebSocket.CONNECTING,
      url: '',
      close: jest.fn(),
      send: jest.fn(),
      onopen: null,
      onmessage: null,
      onerror: null,
      onclose: null,
    };

    globalThis.WebSocket = jest.fn(() => mockWebSocket) as any;
  });

  afterEach(() => {
    service.disconnect();
    jest.clearAllMocks();
  });

  describe('Connection Management', () => {
    test('should connect to WebSocket with correct URL', () => {
      const auditSessionId = 'test-session-123';
      service.connect(auditSessionId);

      expect(globalThis.WebSocket).toHaveBeenCalledWith(
        expect.stringContaining(`/ws/audit/${auditSessionId}`)
      );
      expect(globalThis.WebSocket).toHaveBeenCalledWith(
        expect.stringContaining('token=test-auth-token')
      );
    });

    test('should connect without auth token if not available', () => {
      const { getAuthToken } = require('@/lib/auth');
      getAuthToken.mockReturnValueOnce(null);

      const auditSessionId = 'test-session-123';
      service.connect(auditSessionId);

      expect(globalThis.WebSocket).toHaveBeenCalledWith(
        expect.stringContaining(`/ws/audit/${auditSessionId}`)
      );
      expect(globalThis.WebSocket).toHaveBeenCalledWith(
        expect.not.stringContaining('token=')
      );
    });

    test('should reuse existing connection for the same session', () => {
      const disconnectSpy = jest.spyOn(service, 'disconnect');
      const auditSessionId = 'test-session-123';

      service.connect(auditSessionId);
      service.connect(auditSessionId);

      expect(globalThis.WebSocket).toHaveBeenCalledTimes(1);
      expect(disconnectSpy).not.toHaveBeenCalled();
    });

    test('should disconnect existing connection before connecting a different session', () => {
      const disconnectSpy = jest.spyOn(service, 'disconnect');

      service.connect('session-a');
      service.connect('session-b');

      expect(disconnectSpy).toHaveBeenCalled();
      expect(globalThis.WebSocket).toHaveBeenCalledTimes(2);
    });

    test('should handle WebSocket creation failure', () => {
      const consoleErrorSpy = jest.spyOn(console, 'error').mockImplementation();
      const onErrorCallback = jest.fn();
      service.onError(onErrorCallback);

      (globalThis.WebSocket as any).mockImplementation(() => {
        throw new Error('WebSocket creation failed');
      });

      service.connect('test-session');

      expect(consoleErrorSpy).toHaveBeenCalled();
      expect(onErrorCallback).toHaveBeenCalledWith(
        expect.objectContaining({
          type: 'connection_error',
        })
      );

      consoleErrorSpy.mockRestore();
    });
  });

  describe('Message Handling', () => {
    test('should handle audit_status_update message', () => {
      const onStatusUpdateCallback = jest.fn();
      service.onStatusUpdate(onStatusUpdateCallback);

      service.connect('test-session');
      const messageEvent = {
        data: JSON.stringify({
          type: 'audit_status_update',
          payload: { status: 'running', progress: 50 },
        }),
      };

      mockWebSocket.onmessage(messageEvent);

      expect(onStatusUpdateCallback).toHaveBeenCalledWith({
        status: 'running',
        progress: 50,
      });
    });

    test('should handle scenario_update message', () => {
      const onScenarioUpdateCallback = jest.fn();
      service.onScenarioUpdate(onScenarioUpdateCallback);

      service.connect('test-session');
      const messageEvent = {
        data: JSON.stringify({
          type: 'scenario_update',
          payload: { scenario: 'test-scenario' },
        }),
      };

      mockWebSocket.onmessage(messageEvent);

      expect(onScenarioUpdateCallback).toHaveBeenCalledWith({
        scenario: 'test-scenario',
      });
    });

    test('should handle audit_completed message', () => {
      const onCompleteCallback = jest.fn();
      service.onComplete(onCompleteCallback);

      service.connect('test-session');
      const messageEvent = {
        data: JSON.stringify({
          type: 'audit_completed',
          payload: { status: 'completed', results: {} },
        }),
      };

      mockWebSocket.onmessage(messageEvent);

      expect(onCompleteCallback).toHaveBeenCalledWith({
        status: 'completed',
        results: {},
      });
    });

    test('should normalize durable audit_progress messages', () => {
      const onStatusUpdateCallback = jest.fn();
      service.onStatusUpdate(onStatusUpdateCallback);

      service.connect('test-session');
      const messageEvent = {
        data: JSON.stringify({
          type: 'audit_progress',
          state: 'SCANNING_PAGES',
          page_ledger: { page_count: 12, completed: 7, failed: 1 },
        }),
      };

      mockWebSocket.onmessage(messageEvent);

      expect(onStatusUpdateCallback).toHaveBeenCalledWith(
        expect.objectContaining({
          current_stage: 'Checking pages',
          pages_found: 12,
          pages_checked: 7,
          pages_needing_retry: 1,
        })
      );
    });

    test('should handle invalid JSON message', () => {
      const consoleErrorSpy = jest.spyOn(console, 'error').mockImplementation();
      const onErrorCallback = jest.fn();
      service.onError(onErrorCallback);

      service.connect('test-session');
      const messageEvent = {
        data: 'invalid json{',
      };

      mockWebSocket.onmessage(messageEvent);

      expect(consoleErrorSpy).toHaveBeenCalled();
      expect(onErrorCallback).toHaveBeenCalledWith(
        expect.objectContaining({
          type: 'parsing_error',
        })
      );

      consoleErrorSpy.mockRestore();
    });

    test('should handle unknown message type', () => {
      const consoleWarnSpy = jest.spyOn(console, 'warn').mockImplementation();

      service.connect('test-session');
      const messageEvent = {
        data: JSON.stringify({
          type: 'unknown_type',
          payload: {},
        }),
      };

      mockWebSocket.onmessage(messageEvent);

      expect(consoleWarnSpy).toHaveBeenCalledWith(
        'Unknown WebSocket message type:',
        'unknown_type'
      );

      consoleWarnSpy.mockRestore();
    });
  });

  describe('Error Handling', () => {
    test('should handle WebSocket error event', () => {
      const consoleWarnSpy = jest.spyOn(console, 'warn').mockImplementation();
      const onErrorCallback = jest.fn();
      service.onError(onErrorCallback);

      service.connect('test-session');
      mockWebSocket.readyState = WebSocket.CLOSED;
      mockWebSocket.onerror(new Event('error'));

      expect(consoleWarnSpy).toHaveBeenCalled();
      // Polling fallback should be enabled
      expect(consoleWarnSpy).toHaveBeenCalledWith(
        expect.stringContaining('WebSocket connection failed')
      );

      consoleWarnSpy.mockRestore();
    });

    test('should handle authentication error (code 1008)', () => {
      const onErrorCallback = jest.fn();
      service.onError(onErrorCallback);

      service.connect('test-session');
      const closeEvent = {
        code: 1008,
        reason: 'Authentication failed',
        wasClean: false,
      };

      mockWebSocket.onclose(closeEvent);

      expect(onErrorCallback).toHaveBeenCalledWith(
        expect.objectContaining({
          type: 'authentication_error',
          code: 1008,
        })
      );
    });

    test('should handle abnormal closure (code 1006)', async () => {
      const consoleWarnSpy = jest.spyOn(console, 'warn').mockImplementation();
      const onErrorCallback = jest.fn();
      const onConnectionStatusChangeCallback = jest.fn();
      service.onError(onErrorCallback);
      service.onConnectionStatusChange(onConnectionStatusChangeCallback);

      (AuditApiService.getAuditStatus as jest.Mock).mockResolvedValue({
        status: 'RUNNING',
        progress_percentage: 50,
      });

      service.connect('test-session');
      const closeEvent = {
        code: 1006,
        reason: 'Connection lost',
        wasClean: false,
      };

      mockWebSocket.onclose(closeEvent);

      expect(consoleWarnSpy).toHaveBeenCalled();
      expect(onConnectionStatusChangeCallback).toHaveBeenCalledWith('polling');
      expect(onErrorCallback).not.toHaveBeenCalled();

      consoleWarnSpy.mockRestore();
    });

    test('should handle clean closure', () => {
      const onConnectionStatusChangeCallback = jest.fn();
      service.onConnectionStatusChange(onConnectionStatusChangeCallback);

      service.connect('test-session');
      const closeEvent = {
        code: 1000,
        reason: 'Normal closure',
        wasClean: true,
      };

      mockWebSocket.onclose(closeEvent);

      expect(onConnectionStatusChangeCallback).toHaveBeenCalledWith('disconnected');
    });
  });

  describe('Polling Fallback', () => {
    beforeEach(() => {
      jest.useFakeTimers();
    });

    afterEach(() => {
      jest.useRealTimers();
    });

    test('should enable polling fallback on WebSocket error', async () => {
      const mockGetAuditStatus = jest.fn().mockResolvedValue({
        status: 'running',
        progress_percentage: 50,
      });
      (AuditApiService.getAuditStatus as jest.Mock) = mockGetAuditStatus;

      const onStatusUpdateCallback = jest.fn();
      service.onStatusUpdate(onStatusUpdateCallback);

      service.connect('test-session');
      mockWebSocket.readyState = WebSocket.CLOSED;
      mockWebSocket.onerror(new Event('error'));

      // Wait for polling to start
      jest.advanceTimersByTime(3000);
      await Promise.resolve();

      expect(mockGetAuditStatus).toHaveBeenCalled();
      expect(onStatusUpdateCallback).toHaveBeenCalled();
    });

    test('should stop polling when audit is completed', async () => {
      const mockGetAuditStatus = jest.fn().mockResolvedValue({
        status: 'COMPLETED',
        progress_percentage: 100,
      });
      (AuditApiService.getAuditStatus as jest.Mock) = mockGetAuditStatus;

      const onCompleteCallback = jest.fn();
      service.onComplete(onCompleteCallback);

      service.connect('test-session');
      mockWebSocket.readyState = WebSocket.CLOSED;
      mockWebSocket.onerror(new Event('error'));

      // Wait for polling
      jest.advanceTimersByTime(3000);
      await Promise.resolve();

      expect(onCompleteCallback).toHaveBeenCalled();
      // Polling should stop after completion
    });

    test('should handle polling errors gracefully', async () => {
      const mockGetAuditStatus = jest.fn().mockRejectedValue(new Error('API error'));
      (AuditApiService.getAuditStatus as jest.Mock) = mockGetAuditStatus;

      const consoleWarnSpy = jest.spyOn(console, 'warn').mockImplementation();
      const onErrorCallback = jest.fn();
      service.onError(onErrorCallback);

      service.connect('test-session');
      mockWebSocket.readyState = WebSocket.CLOSED;
      mockWebSocket.onerror(new Event('error'));

      jest.advanceTimersByTime(3000);

      expect(consoleWarnSpy).toHaveBeenCalled();
      // Should continue polling despite errors

      consoleWarnSpy.mockRestore();
    });

    test('should not start polling without audit session ID', () => {
      const consoleWarnSpy = jest.spyOn(console, 'warn').mockImplementation();

      // Try to enable polling without session ID
      (service as any).enablePollingFallback();

      expect(consoleWarnSpy).toHaveBeenCalledWith(
        'Cannot enable polling fallback: no audit session ID'
      );

      consoleWarnSpy.mockRestore();
    });
  });

  describe('Reconnection Logic', () => {
    beforeEach(() => {
      jest.useFakeTimers();
    });

    afterEach(() => {
      jest.useRealTimers();
    });

    test('should schedule reconnection on unexpected closure', () => {
      const connectSpy = jest.spyOn(service, 'connect');

      service.connect('test-session');
      const closeEvent = {
        code: 1001,
        reason: 'Unexpected closure',
        wasClean: false,
      };

      mockWebSocket.onclose(closeEvent);

      // Advance timer for reconnection
      jest.advanceTimersByTime(1000);

      expect(connectSpy).toHaveBeenCalledTimes(2); // Initial + reconnect
    });

    test('should stop reconnecting after max attempts', () => {
      const onErrorCallback = jest.fn();
      service.onError(onErrorCallback);

      service.connect('test-session');

      // Trigger multiple reconnection attempts
      for (let i = 0; i < 6; i++) {
        const closeEvent = {
          code: 1001,
          reason: 'Unexpected closure',
          wasClean: false,
        };
        mockWebSocket.onclose(closeEvent);
        jest.advanceTimersByTime(30000);
      }

      expect(onErrorCallback).toHaveBeenCalledWith(
        expect.objectContaining({
          type: 'connection_error',
        })
      );
    });
  });

  describe('Disconnection', () => {
    test('should disconnect WebSocket connection', () => {
      service.connect('test-session');
      service.disconnect();

      expect(mockWebSocket.close).toHaveBeenCalled();
    });

    test('should clear reconnect timer on disconnect', () => {
      jest.useFakeTimers();

      service.connect('test-session');
      const closeEvent = {
        code: 1001,
        reason: 'Unexpected closure',
        wasClean: false,
      };
      mockWebSocket.onclose(closeEvent);

      service.disconnect();

      // Reconnect timer should be cleared
      jest.advanceTimersByTime(10000);
      expect(globalThis.WebSocket).toHaveBeenCalledTimes(1); // Only initial connection

      jest.useRealTimers();
    });

    test('should disable polling fallback on disconnect', () => {
      jest.useFakeTimers();

      service.connect('test-session');
      mockWebSocket.readyState = WebSocket.CLOSED;
      mockWebSocket.onerror(new Event('error'));

      service.disconnect();

      // Polling should be stopped
      jest.advanceTimersByTime(10000);
      expect(AuditApiService.getAuditStatus).not.toHaveBeenCalled();

      jest.useRealTimers();
    });
  });

  describe('Event Listeners', () => {
    test('should register onStatusUpdate callback', () => {
      const callback = jest.fn();
      service.onStatusUpdate(callback);

      service.connect('test-session');
      const messageEvent = {
        data: JSON.stringify({
          type: 'audit_status_update',
          payload: { status: 'running' },
        }),
      };

      mockWebSocket.onmessage(messageEvent);

      expect(callback).toHaveBeenCalled();
    });

    test('should register onScenarioUpdate callback', () => {
      const callback = jest.fn();
      service.onScenarioUpdate(callback);

      service.connect('test-session');
      const messageEvent = {
        data: JSON.stringify({
          type: 'scenario_update',
          payload: { scenario: 'test' },
        }),
      };

      mockWebSocket.onmessage(messageEvent);

      expect(callback).toHaveBeenCalled();
    });

    test('should register onComplete callback', () => {
      const callback = jest.fn();
      service.onComplete(callback);

      service.connect('test-session');
      const messageEvent = {
        data: JSON.stringify({
          type: 'audit_completed',
          payload: { status: 'completed' },
        }),
      };

      mockWebSocket.onmessage(messageEvent);

      expect(callback).toHaveBeenCalled();
    });

    test('should register onError callback', () => {
      const callback = jest.fn();
      service.onError(callback);

      service.connect('test-session');
      mockWebSocket.onerror(new Event('error'));

      expect(callback).not.toHaveBeenCalled();
    });

    test('should register onConnectionStatusChange callback', () => {
      const callback = jest.fn();
      service.onConnectionStatusChange(callback);

      service.connect('test-session');
      mockWebSocket.onopen();

      expect(callback).toHaveBeenCalledWith('connected');
    });
  });

  describe('Edge Cases', () => {
    test('maps progress stages to plain-language labels', () => {
      expect(mapAuditProgressStage('DISCOVERING')).toBe(
        "Site's open. Loading the page so we can check tracking."
      );
      expect(mapAuditProgressStage('VERIFYING')).toBe(
        'Pages checked. Building your tracking findings.'
      );
    });

    test('should handle multiple rapid connections', () => {
      service.connect('session1');
      service.connect('session2');
      service.connect('session3');

      // Should only have one active connection
      expect(globalThis.WebSocket).toHaveBeenCalled();
    });

    test('should handle disconnect when not connected', () => {
      // Should not throw error
      expect(() => service.disconnect()).not.toThrow();
    });

    test('should handle pollAuditStatus without session ID', async () => {
      await expect(service.pollAuditStatus()).rejects.toThrow('No active audit session');
    });

    test('should handle WebSocket URL with HTTPS', () => {
      const { API_CONFIG } = require('@/lib/api-config');
      API_CONFIG.PYTHON_API_URL = 'https://api.example.com';

      service.connect('test-session');

      expect(globalThis.WebSocket).toHaveBeenCalledWith(
        expect.stringContaining('wss://')
      );
    });

    test('should handle WebSocket URL with HTTP', () => {
      const { API_CONFIG } = require('@/lib/api-config');
      API_CONFIG.PYTHON_API_URL = 'http://localhost:8000';

      service.connect('test-session');

      expect(globalThis.WebSocket).toHaveBeenCalledWith(
        expect.stringContaining('ws://')
      );
    });
  });

  describe('Integration Tests', () => {
    beforeEach(() => {
      jest.useFakeTimers();
    });

    afterEach(() => {
      jest.useRealTimers();
    });

    test('should handle complete audit flow with WebSocket', () => {
      const onStatusUpdateCallback = jest.fn();
      const onCompleteCallback = jest.fn();
      service.onStatusUpdate(onStatusUpdateCallback);
      service.onComplete(onCompleteCallback);

      service.connect('test-session');
      mockWebSocket.onopen();

      // Simulate status updates
      mockWebSocket.onmessage({
        data: JSON.stringify({
          type: 'audit_status_update',
          payload: { status: 'running', progress: 25 },
        }),
      });

      mockWebSocket.onmessage({
        data: JSON.stringify({
          type: 'audit_status_update',
          payload: { status: 'running', progress: 50 },
        }),
      });

      mockWebSocket.onmessage({
        data: JSON.stringify({
          type: 'audit_status_update',
          payload: { status: 'running', progress: 75 },
        }),
      });

      mockWebSocket.onmessage({
        data: JSON.stringify({
          type: 'audit_completed',
          payload: { status: 'completed', results: {} },
        }),
      });

      expect(onStatusUpdateCallback).toHaveBeenCalledTimes(3);
      expect(onCompleteCallback).toHaveBeenCalledTimes(1);
    });

    test('should fallback to polling when WebSocket fails', async () => {
      const mockGetAuditStatus = jest.fn()
        .mockResolvedValueOnce({ status: 'running', progress_percentage: 50 })
        .mockResolvedValueOnce({ status: 'COMPLETED', progress_percentage: 100 });
      (AuditApiService.getAuditStatus as jest.Mock) = mockGetAuditStatus;

      const onStatusUpdateCallback = jest.fn();
      const onCompleteCallback = jest.fn();
      service.onStatusUpdate(onStatusUpdateCallback);
      service.onComplete(onCompleteCallback);

      service.connect('test-session');
      mockWebSocket.readyState = WebSocket.CLOSED;
      mockWebSocket.onerror(new Event('error'));

      // Wait for polling
      jest.advanceTimersByTime(3000);
      jest.advanceTimersByTime(3000);
      await Promise.resolve();

      expect(mockGetAuditStatus).toHaveBeenCalled();
      expect(onStatusUpdateCallback).toHaveBeenCalled();
      expect(onCompleteCallback).toHaveBeenCalled();
    });
  });
});

