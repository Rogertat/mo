"use client"

import { useState, useEffect } from "react"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Progress } from "@/components/ui/progress"
import { 
  Globe, 
  Play, 
  CheckCircle, 
  XCircle, 
  AlertTriangle, 
  Info, 
  RefreshCw,
  Download,
  Eye,
  Trash2
} from "lucide-react"
import { 
  AuditApiService,
  primaryAuditRunSlot,
  AnalyticsPresenceScenario,
  formatAuditDate,
  getHealthScoreColor,
  getHealthScoreBadge,
  getStatusColor
} from "@/lib/audit-api"
import type { AnalyticsPresenceAudit } from "@/lib/audit-api"
import { saveActiveAuditSession } from "@/lib/active-audit-session"
import { auditWebSocket } from '@/services/audit-websocket';

// Types are now imported from audit-api.ts

type AnalyticsPresenceAuditProps = Readonly<{
  projectId: number
  projectName: string
}>

export function AnalyticsPresenceAudit({ projectId, projectName }: AnalyticsPresenceAuditProps) {
  const [audits, setAudits] = useState<AnalyticsPresenceAudit[]>([])
  const [selectedAudit, setSelectedAudit] = useState<AnalyticsPresenceAudit | null>(null)
  const [scenarios, setScenarios] = useState<AnalyticsPresenceScenario[]>([])
  const [loading, setLoading] = useState(false)
  const [runningAudit, setRunningAudit] = useState(false)
  const [newAuditUrl, setNewAuditUrl] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [realTimeStatus, setRealTimeStatus] = useState<{
    status: string;
    progress_percentage: number;
    current_activity: string;
    health_score?: number;
    total_scenarios?: number;
    passed_scenarios?: number;
    failed_scenarios?: number;
    warning_scenarios?: number;
  } | null>(null);

  // Load audits on component mount
  useEffect(() => {
    loadAudits()
  }, [projectId])

  const loadAudits = async () => {
    try {
      setLoading(true)
      setError(null)
      const data = await AuditApiService.getProjectAudits(projectId)
      setAudits(data.audits || [])
    } catch (err) {
      console.error("Error loading audits:", err)
      setError("Error loading audits. Please check your connection and try again.")
    } finally {
      setLoading(false)
    }
  }

  const runNewAudit = async () => {
    if (!newAuditUrl.trim()) {
      setError("Please enter a URL to audit")
      return
    }

    try {
      setRunningAudit(true)
      setError(null)

      const result = await AuditApiService.runAnalyticsPresenceAudit({
        project_id: projectId,
        url: newAuditUrl,
        enable_proxy_rotation: true,
        max_concurrent: 3,
        audit_types: ["launch"],
      })
      const primary = primaryAuditRunSlot(result)

      if (primary.audit_session_id) {
        saveActiveAuditSession({
          auditSessionId: primary.audit_session_id,
          auditId: primary.audit_id ?? null,
          projectId,
          auditDepth: "single",
          auditType: "launch",
        })
      }

      setNewAuditUrl("")
      
      // Reload audits to show the new one
      await loadAudits()
      
      // Auto-select the new audit and connect WebSocket
      if (primary.audit_id) {
        const newAudit = audits.find(a => a.id === primary.audit_id)
        if (newAudit) {
          setSelectedAudit(newAudit)
          loadScenarios(newAudit.id)
          
          // Automatically connect WebSocket for the new audit
          auditWebSocket.connect(newAudit.audit_session_id);
        }
      }
    } catch (err) {
      console.error("Error running audit:", err)
      setError("Error running audit. Please check your connection and try again.")
    } finally {
      setRunningAudit(false)
    }
  }

  const loadScenarios = async (auditId: number) => {
    try {
      const data = await AuditApiService.getAuditScenarios(auditId)
      setScenarios(data)
    } catch (err) {
      console.error("Error loading scenarios:", err)
    }
  }

  const handleAuditSelect = (audit: AnalyticsPresenceAudit) => {
    setSelectedAudit(audit)
    loadScenarios(audit.id)
  }

  const deleteAudit = async (auditId: number) => {
    if (!confirm("Are you sure you want to delete this audit?")) {
      return
    }

    try {
      await AuditApiService.deleteAudit(auditId)
      await loadAudits()
      if (selectedAudit?.id === auditId) {
        setSelectedAudit(null)
        setScenarios([])
      }
    } catch (err) {
      console.error("Error deleting audit:", err)
      setError("Error deleting audit. Please try again.")
    }
  }

  const getStatusIcon = (status: string) => {
    switch (status) {
      case "PASS":
        return <CheckCircle className="h-4 w-4 text-green-600" />
      case "FAIL":
        return <XCircle className="h-4 w-4 text-red-600" />
      case "WARN":
        return <AlertTriangle className="h-4 w-4 text-yellow-600" />
      case "INFO":
        return <Info className="h-4 w-4 text-blue-600" />
      default:
        return <Info className="h-4 w-4 text-gray-600" />
    }
  }

  // Status and health color functions are now imported from audit-api.ts

  const pollAuditStatus = async (auditSessionId: string) => {
    try {
      const status = await AuditApiService.getAuditStatus(auditSessionId);
      setRealTimeStatus(status);
      
      // Continue polling if not completed
      if (status.status !== 'COMPLETED') {
        setTimeout(() => pollAuditStatus(auditSessionId), 2000);
      }
    } catch (error) {
      console.error('Error polling audit status:', error);
    }
  };

  useEffect(() => {
    // WebSocket setup
    const handleStatusUpdate = (status: any) => {
      setRealTimeStatus(status);
    };

    const handleScenarioUpdate = (scenario: any) => {
      // Optional: Update scenario list or tracking
      console.log('Scenario Update:', scenario);
    };

    const handleAuditComplete = (finalResults: any) => {
      // Update final audit results
      setSelectedAudit(prevAudit => ({
        ...prevAudit,
        ...finalResults
      }));
      setRealTimeStatus(null);  // Clear real-time status
    };

    const handleWebSocketError = (error: any) => {
      console.error('WebSocket Error:', error);
      // Fallback to polling if WebSocket fails
      if (selectedAudit?.audit_session_id) {
        pollAuditStatus(selectedAudit.audit_session_id);
      }
    };

    // WebSocket event listeners
    auditWebSocket.onStatusUpdate(handleStatusUpdate);
    auditWebSocket.onScenarioUpdate(handleScenarioUpdate);
    auditWebSocket.onComplete(handleAuditComplete);
    auditWebSocket.onError(handleWebSocketError);

    // Connect to WebSocket when an audit is selected
    if (selectedAudit?.audit_session_id) {
      auditWebSocket.connect(selectedAudit.audit_session_id);
    }

    // Cleanup function
    return () => {
      auditWebSocket.disconnect();
    };
  }, [selectedAudit]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Analytics Presence Audit</h2>
          <p className="text-gray-600">Comprehensive analytics implementation validation</p>
        </div>
        <Button onClick={loadAudits} disabled={loading}>
          <RefreshCw className={`h-4 w-4 mr-2 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </div>

      {/* Error Alert */}
      {error && (
        <Alert variant="error">
          <AlertTriangle className="h-4 w-4" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {/* New Audit Form */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Play className="h-5 w-5" />
            Run New Audit
          </CardTitle>
          <CardDescription>
            Test analytics implementation for a specific URL
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex gap-4">
            <div className="flex-1">
              <Label htmlFor="audit-url">URL to Audit</Label>
              <Input
                id="audit-url"
                type="url"
                placeholder="https://example.com"
                value={newAuditUrl}
                onChange={(e) => setNewAuditUrl(e.target.value)}
                disabled={runningAudit}
              />
            </div>
            <div className="flex items-end">
              <Button 
                onClick={runNewAudit} 
                disabled={runningAudit || !newAuditUrl.trim()}
                className="min-w-[120px]"
              >
                {runningAudit ? (
                  <>
                    <RefreshCw className="h-4 w-4 mr-2 animate-spin" />
                    Running...
                  </>
                ) : (
                  <>
                    <Play className="h-4 w-4 mr-2" />
                    Run Audit
                  </>
                )}
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Audits List */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Globe className="h-5 w-5" />
            Audit History
          </CardTitle>
          <CardDescription>
            Previous analytics presence audits for {projectName}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {loading && (
            <div className="flex items-center justify-center py-8">
              <RefreshCw className="h-6 w-6 animate-spin mr-2" />
              Loading audits...
            </div>
          )}
          {!loading && audits.length === 0 && (
            <div className="text-center py-8 text-gray-500">
              No audits found. Run your first audit above.
            </div>
          )}
          {!loading && audits.length > 0 && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>URL</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Health Score</TableHead>
                  <TableHead>Scenarios</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead>Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {audits.map((audit) => (
                  <TableRow 
                    key={audit.id}
                    className={`cursor-pointer hover:bg-gray-50 ${
                      selectedAudit?.id === audit.id ? "bg-blue-50" : ""
                    }`}
                    onClick={() => handleAuditSelect(audit)}
                  >
                    <TableCell className="font-medium">
                      <div className="flex items-center gap-2">
                        <Globe className="h-4 w-4 text-gray-400" />
                        {audit.url}
                      </div>
                    </TableCell>
                    <TableCell>
                      <Badge className={getStatusColor(audit.overall_status)}>
                        {audit.overall_status}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      <div className="flex items-center gap-2">
                        <span className={`font-medium ${getHealthScoreColor(audit.health_score)}`}>
                          {audit.health_score}%
                        </span>
                        <Progress value={audit.health_score} className="w-16 h-2" />
                      </div>
                    </TableCell>
                    <TableCell>
                      <div className="text-sm">
                        <span className="text-green-600">{audit.passed_scenarios} passed</span>
                        {audit.failed_scenarios > 0 && (
                          <span className="text-red-600 ml-2">{audit.failed_scenarios} failed</span>
                        )}
                        {audit.warning_scenarios > 0 && (
                          <span className="text-yellow-600 ml-2">{audit.warning_scenarios} warnings</span>
                        )}
                      </div>
                    </TableCell>
                    <TableCell>
                      {formatAuditDate(audit.created_date)}
                    </TableCell>
                    <TableCell>
                      <div className="flex items-center gap-2">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={(e) => {
                            e.stopPropagation()
                            handleAuditSelect(audit)
                          }}
                        >
                          <Eye className="h-4 w-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={(e) => {
                            e.stopPropagation()
                            deleteAudit(audit.id)
                          }}
                        >
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {/* Selected Audit Details */}
      {selectedAudit && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              {getStatusIcon(selectedAudit.overall_status)}
              Audit Details: {selectedAudit.url}
            </CardTitle>
            <CardDescription>
              Detailed results for audit session {selectedAudit.audit_session_id}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            {/* Summary Stats */}
            <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
              <div className="text-center p-4 bg-gray-50 rounded-lg">
                <div className="text-2xl font-bold text-gray-900">{selectedAudit.health_score}%</div>
                <div className="text-sm text-gray-600">Health Score</div>
              </div>
              <div className="text-center p-4 bg-green-50 rounded-lg">
                <div className="text-2xl font-bold text-green-600">{selectedAudit.passed_scenarios}</div>
                <div className="text-sm text-gray-600">Passed</div>
              </div>
              <div className="text-center p-4 bg-red-50 rounded-lg">
                <div className="text-2xl font-bold text-red-600">{selectedAudit.failed_scenarios}</div>
                <div className="text-sm text-gray-600">Failed</div>
              </div>
              <div className="text-center p-4 bg-yellow-50 rounded-lg">
                <div className="text-2xl font-bold text-yellow-600">{selectedAudit.warning_scenarios}</div>
                <div className="text-sm text-gray-600">Warnings</div>
              </div>
            </div>

            {/* Recommendations */}
            {selectedAudit.recommendations && selectedAudit.recommendations.length > 0 && (
              <div>
                <h4 className="font-semibold mb-2">Recommendations</h4>
                <ul className="space-y-1">
                  {selectedAudit.recommendations.map((rec, index) => (
                    <li key={index} className="text-sm text-gray-600 flex items-start gap-2">
                      <span className="text-blue-600 mt-1">•</span>
                      {rec}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Scenarios */}
            {scenarios.length > 0 && (
              <div>
                <h4 className="font-semibold mb-4">Scenario Results</h4>
                <div className="space-y-3">
                  {scenarios.map((scenario) => (
                    <div key={scenario.id} className="border rounded-lg p-4">
                      <div className="flex items-center gap-3 mb-2">
                        {getStatusIcon(scenario.status)}
                        <h5 className="font-medium">{scenario.scenario_title}</h5>
                        <Badge className={getStatusColor(scenario.status)}>
                          {scenario.status}
                        </Badge>
                      </div>
                      <p className="text-sm text-gray-600 mb-2">{scenario.details}</p>
                      {scenario.evidence && scenario.evidence.length > 0 && (
                        <div className="mb-2">
                          <h6 className="text-sm font-medium text-gray-700">Evidence:</h6>
                          <ul className="text-sm text-gray-600 ml-4">
                            {scenario.evidence.map((evidence, index) => (
                              <li key={index} className="flex items-start gap-2">
                                <span className="text-gray-400 mt-1">•</span>
                                {evidence}
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                      {scenario.recommendation && (
                        <div className="text-sm">
                          <span className="font-medium text-gray-700">Recommendation: </span>
                          <span className="text-gray-600">{scenario.recommendation}</span>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
            {/* Real-Time Status */}
            {realTimeStatus && (
              <div className="bg-blue-50 rounded-lg p-4 mb-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h4 className="font-semibold text-blue-800">Real-Time Audit Status</h4>
                    <p className="text-sm text-blue-600">{realTimeStatus.current_activity}</p>
                  </div>
                  <div className="text-sm font-medium text-blue-700">
                    {realTimeStatus.status}
                  </div>
                </div>
                <div className="mt-2">
                  <Progress 
                    value={realTimeStatus.progress_percentage} 
                    className="h-2 bg-blue-200" 
                  />
                  <div className="flex justify-between text-xs text-blue-600 mt-1">
                    <span>Progress</span>
                    <span>{realTimeStatus.progress_percentage}%</span>
                  </div>
                </div>
                {realTimeStatus.health_score !== undefined && (
                  <div className="mt-2 text-sm">
                    <span className="font-medium">Health Score: </span>
                    <span className={getHealthScoreColor(realTimeStatus.health_score)}>
                      {realTimeStatus.health_score}%
                    </span>
                  </div>
                )}
                {realTimeStatus.total_scenarios !== undefined && (
                  <div className="mt-1 text-sm">
                    <span>Scenarios: </span>
                    <span className="text-green-600">{realTimeStatus.passed_scenarios || 0} Passed</span>
                    {realTimeStatus.failed_scenarios && realTimeStatus.failed_scenarios > 0 && (
                      <span className="text-red-600 ml-2">{realTimeStatus.failed_scenarios} Failed</span>
                    )}
                    {realTimeStatus.warning_scenarios && realTimeStatus.warning_scenarios > 0 && (
                      <span className="text-yellow-600 ml-2">{realTimeStatus.warning_scenarios} Warnings</span>
                    )}
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
