'use client';

import React, { useState, useEffect } from 'react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { 
  startBackgroundExtensionCreation,
  getExtensionProgress,
  pollExtensionProgress,
  createExtensionsWithProgress,
  getStoredExtensionIds,
  clearExtensionSessionData,
  createAllExtensionsComprehensive,
  debugSessionStorage,
  testIndividualExtensions,
  type BackgroundExtensionRequest,
  type ExtensionProgressUpdate,
  type ComprehensiveExtensionRequest
} from '@/lib/api/adobe-extension-api';

interface ExtensionTestComponentProps {
  readonly projectId?: number;
  readonly initialPropertyId?: string;
  readonly initialCompanyId?: string;
}

export function ExtensionTestComponent({ 
  projectId, 
  initialPropertyId, 
  initialCompanyId 
}: ExtensionTestComponentProps) {
  // Form state
  const [formData, setFormData] = useState({
    property_id: initialPropertyId || '',
    access_token: '',
    client_id: '',
    organization_id: '',
    company_id: initialCompanyId || '',
    report_suite_dev: '',
    report_suite_staging: '',
    report_suite_prod: '',
    autotag_id: projectId || undefined
  });

  // Progress tracking state
  const [currentTaskId, setCurrentTaskId] = useState<string | null>(null);
  const [progress, setProgress] = useState<ExtensionProgressUpdate | null>(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Extension IDs state
  const [extensionIds, setExtensionIds] = useState({
    analytics_extension_id: '',
    plugins_extension_id: '',
    datalayer_extension_id: ''
  });

  // Load stored extension IDs on mount
  useEffect(() => {
    const storedIds = getStoredExtensionIds();
    setExtensionIds(storedIds as any);
    
    // Check if there's an ongoing task
    const taskId = sessionStorage.getItem('current_extension_task_id');
    if (taskId) {
      setCurrentTaskId(taskId);
      // Check the status of the ongoing task
      checkTaskStatus(taskId);
    }
  }, []);

  const handleInputChange = (field: string, value: string) => {
    setFormData(prev => ({
      ...prev,
      [field]: value
    }));
  };

  const checkTaskStatus = async (taskId: string) => {
    try {
      const progressData = await getExtensionProgress(taskId);
      setProgress(progressData);
      
      if (progressData.status === 'completed' || progressData.status === 'failed' || progressData.status === 'partial_success') {
        setIsProcessing(false);
        setCurrentTaskId(null);
        
        if (progressData.status === 'completed') {
          setSuccess('All extensions created successfully!');
          updateExtensionIds(progressData);
        } else if (progressData.status === 'failed') {
          setError(progressData.error_message || 'Extension creation failed');
        } else {
          setSuccess('Extension creation partially completed');
          updateExtensionIds(progressData);
        }
      }
    } catch (err) {
      console.error('Error checking task status:', err);
      setError(err instanceof Error ? err.message : 'Failed to check task status');
      setIsProcessing(false);
      setCurrentTaskId(null);
    }
  };

  const updateExtensionIds = (progressData: ExtensionProgressUpdate) => {
    setExtensionIds({
      analytics_extension_id: progressData.analytics_extension_id || '',
      plugins_extension_id: progressData.plugins_extension_id || '',
      datalayer_extension_id: progressData.datalayer_extension_id || ''
    });
  };

  const validateForm = (): string | null => {
    const required = ['property_id', 'access_token', 'client_id', 'organization_id', 'company_id'];
    for (const field of required) {
      if (!formData[field as keyof typeof formData]) {
        return `${field.replace('_', ' ')} is required`;
      }
    }
    return null;
  };

  const handleStartBackgroundProcess = async () => {
    const validationError = validateForm();
    if (validationError) {
      setError(validationError);
      return;
    }

    setError(null);
    setSuccess(null);
    setIsProcessing(true);

    try {
      console.log("🚀 Starting background extension creation process...");
      
      const response = await startBackgroundExtensionCreation(formData as BackgroundExtensionRequest);
      setCurrentTaskId(response.task_id);
      
      console.log("✅ Background task started:", response.task_id);
      
      // Start polling for progress
      const finalProgress = await pollExtensionProgress(
        response.task_id,
        (progressUpdate) => {
          console.log("📊 Progress update:", progressUpdate);
          setProgress(progressUpdate);
          updateExtensionIds(progressUpdate);
        },
        3000 // Poll every 3 seconds
      );
      
      setIsProcessing(false);
      setCurrentTaskId(null);
      
      if (finalProgress.status === 'completed') {
        setSuccess('🎉 All extensions created successfully!');
      } else if (finalProgress.status === 'partial_success') {
        setSuccess('⚠️ Extension creation partially completed');
      } else {
        setError(finalProgress.error_message || 'Extension creation failed');
      }
      
    } catch (err) {
      console.error("💥 Extension creation failed:", err);
      setError(err instanceof Error ? err.message : 'Extension creation failed');
      setIsProcessing(false);
      setCurrentTaskId(null);
    }
  };

  const handleComprehensiveCreation = async () => {
    const validationError = validateForm();
    if (validationError) {
      setError(validationError);
      return;
    }

    setError(null);
    setSuccess(null);
    setIsProcessing(true);

    try {
      console.log("🚀 Starting comprehensive extension creation...");
      
      const response = await createAllExtensionsComprehensive(formData as ComprehensiveExtensionRequest);
      
      setIsProcessing(false);
      
      if (response.successful_extensions === 3) {
        setSuccess(`🎉 All ${response.successful_extensions} extensions created successfully!`);
      } else {
        setSuccess(`⚠️ ${response.successful_extensions}/${response.total_extensions} extensions created successfully`);
      }
      
      // Update extension IDs from results
      const newIds = { ...extensionIds };
      response.results.forEach(result => {
        if (result.success && result.extension_id) {
          const fieldMap: { [key: string]: keyof typeof extensionIds } = {
            'adobe_analytics': 'analytics_extension_id',
            'common_analytics_plugins': 'plugins_extension_id',
            'adobe_client_data_layer': 'datalayer_extension_id'
          };
          const field = fieldMap[result.extension_type];
          if (field) {
            newIds[field] = result.extension_id;
          }
        }
      });
      setExtensionIds(newIds);
      
    } catch (err) {
      console.error("💥 Comprehensive extension creation failed:", err);
      setError(err instanceof Error ? err.message : 'Comprehensive extension creation failed');
      setIsProcessing(false);
    }
  };

  const handleTestIndividual = async () => {
    const validationError = validateForm();
    if (validationError) {
      setError(validationError);
      return;
    }

    setError(null);
    setSuccess(null);

    try {
      // Store credentials in session storage first
      sessionStorage.setItem('autotag_bearer_token', formData.access_token);
      sessionStorage.setItem('autotag_client_id', formData.client_id);
      sessionStorage.setItem('autotag_org_id', formData.organization_id);

      await testIndividualExtensions(
        formData.property_id,
        {
          production: formData.report_suite_prod,
          development: formData.report_suite_dev,
          staging: formData.report_suite_staging
        }
      );
      
      setSuccess('✅ Individual extension testing completed! Check console for details.');
      
    } catch (err) {
      console.error("💥 Individual extension testing failed:", err);
      setError(err instanceof Error ? err.message : 'Individual extension testing failed');
    }
  };

  const handleClearSession = () => {
    clearExtensionSessionData();
    setExtensionIds({
      analytics_extension_id: '',
      plugins_extension_id: '',
      datalayer_extension_id: ''
    });
    setProgress(null);
    setCurrentTaskId(null);
    setError(null);
    setSuccess(null);
    setSuccess('🧹 Session data cleared');
  };

  const handleDebugSession = () => {
    debugSessionStorage();
    setSuccess('🔍 Session debug info logged to console');
  };

  const getProgressPercentage = () => {
    if (!progress) return 0;
    return Math.round((progress.current_step / progress.total_steps) * 100);
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed': return 'bg-green-500';
      case 'failed': return 'bg-red-500';
      case 'partial_success': return 'bg-yellow-500';
      case 'creating': return 'bg-blue-500';
      default: return 'bg-gray-500';
    }
  };

  return (
    <div className="space-y-6 p-6">
      <Card>
        <CardHeader>
          <CardTitle>🔧 Adobe Extension Creation Test</CardTitle>
          <CardDescription>
            Test comprehensive Adobe Launch extension creation with real-time progress tracking
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* Form Fields */}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <Label htmlFor="property_id">Property ID *</Label>
              <Input
                id="property_id"
                value={formData.property_id}
                onChange={(e) => handleInputChange('property_id', e.target.value)}
                placeholder="PR..."
              />
            </div>
            <div>
              <Label htmlFor="company_id">Company ID *</Label>
              <Input
                id="company_id"
                value={formData.company_id}
                onChange={(e) => handleInputChange('company_id', e.target.value)}
                placeholder="CO..."
              />
            </div>
            <div>
              <Label htmlFor="access_token">Access Token *</Label>
              <Input
                id="access_token"
                type="password"
                value={formData.access_token}
                onChange={(e) => handleInputChange('access_token', e.target.value)}
                placeholder="Bearer token..."
              />
            </div>
            <div>
              <Label htmlFor="client_id">Client ID *</Label>
              <Input
                id="client_id"
                value={formData.client_id}
                onChange={(e) => handleInputChange('client_id', e.target.value)}
                placeholder="API Key..."
              />
            </div>
            <div>
              <Label htmlFor="organization_id">Organization ID *</Label>
              <Input
                id="organization_id"
                value={formData.organization_id}
                onChange={(e) => handleInputChange('organization_id', e.target.value)}
                placeholder="Org ID..."
              />
            </div>
            <div>
              <Label htmlFor="autotag_id">Autotag ID</Label>
              <Input
                id="autotag_id"
                type="number"
                value={formData.autotag_id || ''}
                onChange={(e) => handleInputChange('autotag_id', e.target.value)}
                placeholder="Optional autotag ID"
              />
            </div>
          </div>

          {/* Report Suites */}
          <div className="grid grid-cols-3 gap-4">
            <div>
              <Label htmlFor="report_suite_dev">Dev Report Suite</Label>
              <Input
                id="report_suite_dev"
                value={formData.report_suite_dev}
                onChange={(e) => handleInputChange('report_suite_dev', e.target.value)}
                placeholder="ageo1xxsincid7329"
              />
            </div>
            <div>
              <Label htmlFor="report_suite_staging">Staging Report Suite</Label>
              <Input
                id="report_suite_staging"
                value={formData.report_suite_staging}
                onChange={(e) => handleInputChange('report_suite_staging', e.target.value)}
                placeholder="ageo1xxsincid7329"
              />
            </div>
            <div>
              <Label htmlFor="report_suite_prod">Prod Report Suite</Label>
              <Input
                id="report_suite_prod"
                value={formData.report_suite_prod}
                onChange={(e) => handleInputChange('report_suite_prod', e.target.value)}
                placeholder="ageo1xxsincid7329"
              />
            </div>
          </div>

          {/* Action Buttons */}
          <div className="flex gap-4 flex-wrap">
            <Button 
              onClick={handleStartBackgroundProcess}
              disabled={isProcessing}
              className="bg-blue-600 hover:bg-blue-700"
            >
              {isProcessing ? '⏳ Processing...' : '🚀 Start Background Process'}
            </Button>
            
            <Button 
              onClick={handleComprehensiveCreation}
              disabled={isProcessing}
              variant="outline"
            >
              📋 Comprehensive Creation
            </Button>
            
            <Button 
              onClick={handleTestIndividual}
              disabled={isProcessing}
              variant="outline"
            >
              🧪 Test Individual
            </Button>
            
            <Button 
              onClick={handleDebugSession}
              variant="outline"
              size="sm"
            >
              🔍 Debug Session
            </Button>
            
            <Button 
              onClick={handleClearSession}
              variant="outline"
              size="sm"
              className="text-red-600"
            >
              🧹 Clear Session
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Progress Display */}
      {progress && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              📊 Progress Tracking
              <Badge className={getStatusColor(progress.status)}>
                {progress.status}
              </Badge>
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <div className="flex justify-between text-sm mb-2">
                <span>Step {progress.current_step}/{progress.total_steps}</span>
                <span>{getProgressPercentage()}%</span>
              </div>
              <Progress value={getProgressPercentage()} className="w-full" />
            </div>
            
            <div>
              <p className="text-sm text-gray-600">
                Current: {progress.current_extension}
              </p>
              {currentTaskId && (
                <p className="text-xs text-gray-500">
                  Task ID: {currentTaskId}
                </p>
              )}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Extension IDs Display */}
      {(extensionIds.analytics_extension_id || extensionIds.plugins_extension_id || extensionIds.datalayer_extension_id) && (
        <Card>
          <CardHeader>
            <CardTitle>🆔 Extension IDs</CardTitle>
            <CardDescription>Created extension identifiers</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {extensionIds.analytics_extension_id && (
              <div className="flex justify-between items-center p-2 bg-green-50 rounded">
                <span className="font-medium">Adobe Analytics:</span>
                <code className="text-sm bg-gray-100 px-2 py-1 rounded">
                  {extensionIds.analytics_extension_id}
                </code>
              </div>
            )}
            
            {extensionIds.plugins_extension_id && (
              <div className="flex justify-between items-center p-2 bg-blue-50 rounded">
                <span className="font-medium">Analytics Plugins:</span>
                <code className="text-sm bg-gray-100 px-2 py-1 rounded">
                  {extensionIds.plugins_extension_id}
                </code>
              </div>
            )}
            
            {extensionIds.datalayer_extension_id && (
              <div className="flex justify-between items-center p-2 bg-purple-50 rounded">
                <span className="font-medium">Data Layer:</span>
                <code className="text-sm bg-gray-100 px-2 py-1 rounded">
                  {extensionIds.datalayer_extension_id}
                </code>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Status Messages */}
      {error && (
        <Alert className="border-red-200 bg-red-50">
          <AlertDescription className="text-red-800">
            ❌ {error}
          </AlertDescription>
        </Alert>
      )}

      {success && (
        <Alert className="border-green-200 bg-green-50">
          <AlertDescription className="text-green-800">
            {success}
          </AlertDescription>
        </Alert>
      )}

      {/* Instructions */}
      <Card>
        <CardHeader>
          <CardTitle>📋 Instructions</CardTitle>
        </CardHeader>
        <CardContent className="text-sm space-y-2">
          <p><strong>🚀 Background Process:</strong> Creates all three extensions concurrently with real-time progress tracking</p>
          <p><strong>📋 Comprehensive:</strong> Creates extensions sequentially with detailed logging</p>
          <p><strong>🧪 Individual Test:</strong> Tests each extension separately (check console)</p>
          <p><strong>🔍 Debug Session:</strong> Logs all session storage data to console</p>
          <p><strong>🧹 Clear Session:</strong> Removes all extension-related session data</p>
        </CardContent>
      </Card>
    </div>
  );
} 