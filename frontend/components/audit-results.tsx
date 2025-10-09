"use client"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  CheckCircle,
  AlertTriangle,
  XCircle,
  ArrowLeft,
  FileDown,
  ScrollText,
  Code2,
  FormInput,
  Calculator,
  LogIn,
  Link2,
  MousePointer,
  Wrench,
  Activity,
  TrendingUp,
  Tag,
  ChevronUp,
  ChevronDown,
} from "lucide-react"
import { useState } from "react"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Progress } from "@/components/ui/progress"

interface AuditResultsProps {
  onBack: () => void
}

const pageData = [
  {
    url: "/",
    tagsFound: 3,
    issues: 0,
    score: 95,
    status: "Excellent",
    details: {
      tags: ["Google Analytics", "Facebook Pixel", "Hotjar"],
      tagPerformance: [
        { name: "Google Analytics", status: "Active", loadTime: "0.8s" },
        { name: "Facebook Pixel", status: "Active", loadTime: "1.2s" },
        { name: "Hotjar", status: "Active", loadTime: "0.9s" },
      ],
      issues: [],
      recommendations: ["Consider lazy loading Hotjar for better performance"],
    },
  },
  {
    url: "/products",
    tagsFound: 4,
    issues: 1,
    score: 88,
    status: "Excellent",
    details: {
      tags: ["Google Analytics", "Facebook Pixel", "LinkedIn Insight", "Google Tag Manager"],
      tagPerformance: [
        { name: "Google Analytics", status: "Active", loadTime: "0.7s" },
        { name: "Facebook Pixel", status: "Active", loadTime: "1.1s" },
        { name: "LinkedIn Insight", status: "Active", loadTime: "1.5s" },
        { name: "Google Tag Manager", status: "Active", loadTime: "0.9s" },
      ],
      issues: [{ type: "warning", message: "LinkedIn Insight has slow load time" }],
      recommendations: ["Optimize LinkedIn Insight tag loading"],
    },
  },
  {
    url: "/checkout",
    tagsFound: 5,
    issues: 2,
    score: 72,
    status: "Good",
    details: {
      tags: ["Google Analytics", "Facebook Pixel", "Google Ads", "Stripe", "Hotjar"],
      tagPerformance: [
        { name: "Google Analytics", status: "Duplicate", loadTime: "0.8s" },
        { name: "Facebook Pixel", status: "Duplicate", loadTime: "1.2s" },
        { name: "Google Ads", status: "Active", loadTime: "1.0s" },
        { name: "Stripe", status: "Active", loadTime: "0.6s" },
        { name: "Hotjar", status: "Active", loadTime: "0.9s" },
      ],
      issues: [
        { type: "error", message: "Duplicate Google Analytics tag detected" },
        { type: "error", message: "Duplicate Facebook Pixel tag detected" },
      ],
      recommendations: ["Remove duplicate tags", "Consolidate tracking implementation"],
    },
  },
  {
    url: "/about",
    tagsFound: 2,
    issues: 0,
    score: 92,
    status: "Excellent",
    details: {
      tags: ["Google Analytics", "Facebook Pixel"],
      tagPerformance: [
        { name: "Google Analytics", status: "Active", loadTime: "0.7s" },
        { name: "Facebook Pixel", status: "Active", loadTime: "1.0s" },
      ],
      issues: [],
      recommendations: ["Consider adding conversion tracking"],
    },
  },
  {
    url: "/contact",
    tagsFound: 1,
    issues: 3,
    score: 35,
    status: "Low",
    details: {
      tags: ["Google Analytics"],
      tagPerformance: [{ name: "Google Analytics", status: "Active", loadTime: "0.8s" }],
      issues: [
        { type: "error", message: "Missing Facebook Pixel" },
        { type: "error", message: "Missing form tracking" },
        { type: "warning", message: "No UTM parameters configured" },
      ],
      recommendations: [
        "Add Facebook Pixel for conversion tracking",
        "Implement form submission tracking",
        "Configure UTM parameters for campaign tracking",
      ],
    },
  },
  {
    url: "/blog",
    tagsFound: 3,
    issues: 1,
    score: 85,
    status: "Excellent",
    details: {
      tags: ["Google Analytics", "Facebook Pixel", "Twitter Pixel"],
      tagPerformance: [
        { name: "Google Analytics", status: "Active", loadTime: "0.7s" },
        { name: "Facebook Pixel", status: "Active", loadTime: "1.1s" },
        { name: "Twitter Pixel", status: "Active", loadTime: "1.3s" },
      ],
      issues: [{ type: "warning", message: "Twitter Pixel has slow load time" }],
      recommendations: ["Optimize Twitter Pixel loading"],
    },
  },
]

const issueCategories = [
  { name: "Analytics Code", count: 5, icon: Code2, color: "bg-blue-100 text-blue-600" },
  { name: "Form Tracking", count: 3, icon: FormInput, color: "bg-purple-100 text-purple-600" },
  { name: "Calculator Tracking", count: 2, icon: Calculator, color: "bg-green-100 text-green-600" },
  { name: "Login Page", count: 1, icon: LogIn, color: "bg-orange-100 text-orange-600" },
  { name: "Internal Banners/Links", count: 4, icon: Link2, color: "bg-pink-100 text-pink-600" },
  { name: "Page Interaction", count: 6, icon: MousePointer, color: "bg-indigo-100 text-indigo-600" },
  { name: "Technical Recommendation", count: 8, icon: Wrench, color: "bg-yellow-100 text-yellow-600" },
]

const issuesData = [
  {
    tag: "Analytics Code",
    issue: "Missing Google Analytics on checkout page",
    severity: "High",
    page: "/checkout",
    status: "Open",
  },
  {
    tag: "Analytics Code",
    issue: "Duplicate Facebook Pixel firing",
    severity: "High",
    page: "/products",
    status: "Open",
  },
  {
    tag: "Analytics Code",
    issue: "GTM container not loading on mobile",
    severity: "Critical",
    page: "/",
    status: "Open",
  },
  {
    tag: "Analytics Code",
    issue: "Adobe Analytics tracking ID mismatch",
    severity: "Medium",
    page: "/about",
    status: "Resolved",
  },
  {
    tag: "Analytics Code",
    issue: "Missing UTM parameters on landing pages",
    severity: "Low",
    page: "/landing/*",
    status: "Open",
  },
  {
    tag: "Form Tracking",
    issue: "Contact form submission not tracked",
    severity: "High",
    page: "/contact",
    status: "Open",
  },
  {
    tag: "Form Tracking",
    issue: "Newsletter signup missing event tracking",
    severity: "Medium",
    page: "/",
    status: "Open",
  },
  {
    tag: "Form Tracking",
    issue: "Form validation errors not logged",
    severity: "Low",
    page: "/contact",
    status: "Open",
  },
  {
    tag: "Calculator Tracking",
    issue: "Loan calculator interactions not tracked",
    severity: "Medium",
    page: "/calculator",
    status: "Open",
  },
  {
    tag: "Calculator Tracking",
    issue: "Result submission missing analytics event",
    severity: "Medium",
    page: "/calculator",
    status: "Open",
  },
  {
    tag: "Login Page",
    issue: "Login success/failure events not tracked",
    severity: "High",
    page: "/login",
    status: "Open",
  },
  {
    tag: "Internal Banners/Links",
    issue: "Hero banner clicks not tracked",
    severity: "Medium",
    page: "/",
    status: "Open",
  },
  {
    tag: "Internal Banners/Links",
    issue: "Promotional banner missing click tracking",
    severity: "Low",
    page: "/products",
    status: "Open",
  },
  {
    tag: "Internal Banners/Links",
    issue: "Footer links not tracked",
    severity: "Low",
    page: "/*",
    status: "Open",
  },
  {
    tag: "Internal Banners/Links",
    issue: "CTA button clicks missing event data",
    severity: "Medium",
    page: "/",
    status: "Open",
  },
  {
    tag: "Page Interaction",
    issue: "Scroll depth not tracked",
    severity: "Medium",
    page: "/*",
    status: "Open",
  },
  {
    tag: "Page Interaction",
    issue: "Video play/pause events missing",
    severity: "High",
    page: "/about",
    status: "Open",
  },
  {
    tag: "Page Interaction",
    issue: "Tab switching not tracked",
    severity: "Low",
    page: "/products",
    status: "Open",
  },
  {
    tag: "Page Interaction",
    issue: "Accordion expand/collapse not logged",
    severity: "Low",
    page: "/faq",
    status: "Open",
  },
  {
    tag: "Page Interaction",
    issue: "Image carousel interactions missing",
    severity: "Medium",
    page: "/",
    status: "Open",
  },
  {
    tag: "Page Interaction",
    issue: "Search functionality not tracked",
    severity: "High",
    page: "/search",
    status: "Open",
  },
  {
    tag: "Technical Recommendation",
    issue: "Implement lazy loading for analytics scripts",
    severity: "Medium",
    page: "/*",
    status: "Open",
  },
  {
    tag: "Technical Recommendation",
    issue: "Use async loading for third-party tags",
    severity: "Medium",
    page: "/*",
    status: "Open",
  },
  {
    tag: "Technical Recommendation",
    issue: "Consolidate duplicate tracking codes",
    severity: "High",
    page: "/checkout",
    status: "Open",
  },
  {
    tag: "Technical Recommendation",
    issue: "Implement error boundary for tag failures",
    severity: "Low",
    page: "/*",
    status: "Open",
  },
  {
    tag: "Technical Recommendation",
    issue: "Add consent management for GDPR compliance",
    severity: "Critical",
    page: "/*",
    status: "Open",
  },
  {
    tag: "Technical Recommendation",
    issue: "Optimize data layer structure",
    severity: "Medium",
    page: "/*",
    status: "Open",
  },
  {
    tag: "Technical Recommendation",
    issue: "Implement tag load timeout handling",
    severity: "Low",
    page: "/*",
    status: "Open",
  },
  {
    tag: "Technical Recommendation",
    issue: "Add performance monitoring for tags",
    severity: "Medium",
    page: "/*",
    status: "Open",
  },
]

export function AuditResults({ onBack }: AuditResultsProps) {
  const [showLogDialog, setShowLogDialog] = useState(false)
  const [viewMode, setViewMode] = useState<"overall" | "pagewise">("overall")
  const [expandedRows, setExpandedRows] = useState<Set<string>>(new Set())
  const [selectedCategory, setSelectedCategory] = useState<string>("All")

  const handleDownloadReport = () => {
    const reportData = {
      timestamp: new Date().toISOString(),
      overallScore: 87,
      totalIssues: issueCategories.reduce((sum, cat) => sum + cat.count, 0),
      issuesByCategory: issueCategories,
      detailedIssues: issuesData,
    }
    const blob = new Blob([JSON.stringify(reportData, null, 2)], { type: "application/json" })
    const url = URL.createObjectURL(blob)
    const a = document.createElement("a")
    a.href = url
    a.download = `audit-report-${new Date().toISOString().split("T")[0]}.json`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  const getScoreStatus = (score: number) => {
    if (score >= 80)
      return { label: "Excellent", color: "text-green-600", bgColor: "bg-green-100", textColor: "text-green-700" }
    if (score >= 40)
      return { label: "Good", color: "text-yellow-600", bgColor: "bg-yellow-100", textColor: "text-yellow-700" }
    return { label: "Low", color: "text-red-600", bgColor: "bg-red-100", textColor: "text-red-700" }
  }

  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case "Critical":
        return "bg-red-100 text-red-700 border-red-200"
      case "High":
        return "bg-orange-100 text-orange-700 border-orange-200"
      case "Medium":
        return "bg-yellow-100 text-yellow-700 border-yellow-200"
      case "Low":
        return "bg-blue-100 text-blue-700 border-blue-200"
      default:
        return "bg-gray-100 text-gray-700 border-gray-200"
    }
  }

  const toggleRow = (url: string) => {
    const newExpanded = new Set(expandedRows)
    if (newExpanded.has(url)) {
      newExpanded.delete(url)
    } else {
      newExpanded.add(url)
    }
    setExpandedRows(newExpanded)
  }

  const overallScore = 87
  const scoreStatus = getScoreStatus(overallScore)

  const getArcPath = (startAngle: number, endAngle: number) => {
    const startRad = (startAngle * Math.PI) / 180
    const endRad = (endAngle * Math.PI) / 180
    const radius = 100
    const centerX = 140
    const centerY = 140

    const startX = centerX + radius * Math.cos(startRad - Math.PI)
    const startY = centerY + radius * Math.sin(startRad - Math.PI)
    const endX = centerX + radius * Math.cos(endRad - Math.PI)
    const endY = centerY + radius * Math.sin(endRad - Math.PI)

    const largeArc = endAngle - startAngle > 180 ? 1 : 0

    return `M ${startX} ${startY} A ${radius} ${radius} 0 ${largeArc} 1 ${endX} ${endY}`
  }

  const scoreAngle = (overallScore / 100) * 180

  const filteredIssues =
    selectedCategory === "All" ? issuesData : issuesData.filter((issue) => issue.tag === selectedCategory)

  return (
    <div className="p-8">
      {/* Header */}
      <div className="mb-8">
        <Button variant="ghost" onClick={onBack} className="mb-4">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to Dashboard
        </Button>
        <div className="flex items-center justify-between">
          <div>
            <h1 className="mb-2 text-3xl font-bold text-gray-900">Audit Results</h1>
            <p className="text-gray-600">Complete analysis of your website's analytics implementation</p>
          </div>
          <div className="flex gap-3">
            <Button variant="outline" onClick={() => setShowLogDialog(true)}>
              <ScrollText className="mr-2 h-4 w-4" />
              View Log
            </Button>
            <Button onClick={handleDownloadReport} className="bg-green-600 hover:bg-green-700">
              <FileDown className="mr-2 h-4 w-4" />
              Download Report
            </Button>
          </div>
        </div>
      </div>

      <div className="grid gap-8 lg:grid-cols-[350px_1fr]">
        {/* Left Column - Summary Metrics */}
        <div className="space-y-6">
          {/* Overall Health Score Card */}
          <Card>
            <CardContent className="p-6">
              <div className="flex flex-col items-center">
                <h2 className="mb-6 text-xl font-bold text-gray-900">Overall Health Score</h2>

                <div className="relative mb-6">
                  <svg width="280" height="160" viewBox="0 0 280 160" className="overflow-visible">
                    {/* Background arc */}
                    <path d={getArcPath(0, 180)} fill="none" stroke="#e5e7eb" strokeWidth="24" strokeLinecap="round" />

                    {/* Active score arc with color based on score */}
                    <path
                      d={getArcPath(0, scoreAngle)}
                      fill="none"
                      stroke={overallScore >= 80 ? "#22c55e" : overallScore >= 40 ? "#eab308" : "#ef4444"}
                      strokeWidth="24"
                      strokeLinecap="round"
                    />

                    {/* Score text */}
                    <text x="140" y="120" textAnchor="middle" className="text-5xl font-bold" fill="#1f2937">
                      {overallScore}
                    </text>
                    <text x="140" y="145" textAnchor="middle" className="text-sm" fill="#6b7280">
                      out of 100
                    </text>
                  </svg>
                </div>

                <Badge className={`mb-6 ${scoreStatus.bgColor} ${scoreStatus.textColor}`}>{scoreStatus.label}</Badge>

                <div className="flex items-center gap-2 rounded-lg border border-gray-200 bg-gray-50 p-1">
                  <button
                    onClick={() => setViewMode("overall")}
                    className={`rounded-md px-6 py-2 text-sm font-medium transition-colors ${
                      viewMode === "overall" ? "bg-white text-gray-900 shadow-sm" : "text-gray-600 hover:text-gray-900"
                    }`}
                  >
                    Overall
                  </button>
                  <button
                    onClick={() => setViewMode("pagewise")}
                    className={`rounded-md px-6 py-2 text-sm font-medium transition-colors ${
                      viewMode === "pagewise" ? "bg-white text-gray-900 shadow-sm" : "text-gray-600 hover:text-gray-900"
                    }`}
                  >
                    Pagewise
                  </button>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-lg">Audit Summary</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Total Pages Scanned</span>
                <span className="text-lg font-bold text-gray-900">47</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Scanning Time</span>
                <span className="text-lg font-bold text-gray-900">2m 15s</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Total Issues Found</span>
                <span className="text-lg font-bold text-red-600">29</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Tags Detected</span>
                <span className="text-lg font-bold text-gray-900">18</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Active Tags</span>
                <span className="text-lg font-bold text-green-600">16</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Failed Tags</span>
                <span className="text-lg font-bold text-red-600">2</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Coverage Rate</span>
                <span className="text-lg font-bold text-green-600">93.6%</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-sm text-gray-600">Last Audit</span>
                <span className="text-sm font-medium text-gray-900">Oct 9, 2025</span>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-lg">Performance Metrics</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-sm text-gray-600">Data Quality</span>
                  <span className="text-sm font-semibold text-green-600">92%</span>
                </div>
                <Progress value={92} className="h-2" />
              </div>
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-sm text-gray-600">Tag Load Speed</span>
                  <span className="text-sm font-semibold text-yellow-600">2.3s avg</span>
                </div>
                <Progress value={65} className="h-2" />
              </div>
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-sm text-gray-600">Error Rate</span>
                  <span className="text-sm font-semibold text-green-600">0.8%</span>
                </div>
                <Progress value={8} className="h-2" />
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Right Column - Main Content */}
        <div className="space-y-8">
          {/* Issues by Category */}
          <div>
            <h2 className="mb-4 text-xl font-bold text-gray-900">Issues by Category</h2>
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {issueCategories.map((category) => {
                const Icon = category.icon
                return (
                  <Card key={category.name} className="cursor-pointer transition-shadow hover:shadow-md">
                    <CardContent className="p-6">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-3">
                          <div className={`flex h-10 w-10 items-center justify-center rounded-lg ${category.color}`}>
                            <Icon className="h-5 w-5" />
                          </div>
                          <div>
                            <p className="text-sm text-gray-600">{category.name}</p>
                            <p className="text-2xl font-bold text-gray-900">{category.count}</p>
                          </div>
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                )
              })}
            </div>
          </div>

          {/* Detailed Issues List */}
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle>Detailed Issues List</CardTitle>
                <div className="flex items-center gap-2">
                  <span className="text-sm text-gray-600">Filter by:</span>
                  <select
                    value={selectedCategory}
                    onChange={(e) => setSelectedCategory(e.target.value)}
                    className="rounded-md border border-gray-300 px-3 py-1.5 text-sm focus:border-green-500 focus:outline-none focus:ring-1 focus:ring-green-500"
                  >
                    <option value="All">All Categories</option>
                    {issueCategories.map((cat) => (
                      <option key={cat.name} value={cat.name}>
                        {cat.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="border-b border-gray-200">
                      <th className="pb-3 text-left text-sm font-medium text-gray-600">Tag</th>
                      <th className="pb-3 text-left text-sm font-medium text-gray-600">Issue</th>
                      <th className="pb-3 text-left text-sm font-medium text-gray-600">Severity</th>
                      <th className="pb-3 text-left text-sm font-medium text-gray-600">Page</th>
                      <th className="pb-3 text-left text-sm font-medium text-gray-600">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {filteredIssues.map((issue, idx) => (
                      <tr key={idx} className="hover:bg-gray-50">
                        <td className="py-3">
                          <Badge variant="outline" className="font-normal">
                            {issue.tag}
                          </Badge>
                        </td>
                        <td className="py-3 text-sm text-gray-900">{issue.issue}</td>
                        <td className="py-3">
                          <Badge className={getSeverityColor(issue.severity)}>{issue.severity}</Badge>
                        </td>
                        <td className="py-3 font-mono text-sm text-gray-600">{issue.page}</td>
                        <td className="py-3">
                          <Badge
                            className={
                              issue.status === "Open"
                                ? "bg-yellow-100 text-yellow-700 border-yellow-200"
                                : "bg-green-100 text-green-700 border-green-200"
                            }
                          >
                            {issue.status}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {filteredIssues.length === 0 && (
                  <div className="py-8 text-center text-gray-500">No issues found for the selected category.</div>
                )}
              </div>
            </CardContent>
          </Card>

          {/* Conditional Content Based on View Mode */}
          {viewMode === "overall" ? (
            // Two Column Layout - Overall View
            <div className="grid gap-8 lg:grid-cols-2">
              {/* Left Column */}
              <div className="space-y-6">
                {/* Log Data Analysis */}
                <Card>
                  <CardHeader>
                    <div className="flex items-center gap-3">
                      <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-100">
                        <Activity className="h-5 w-5 text-blue-600" />
                      </div>
                      <CardTitle>Log Data Analysis</CardTitle>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Total Events Tracked</span>
                      <span className="font-semibold text-gray-900">24,567</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Data Quality Score</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">92%</span>
                        <CheckCircle className="h-4 w-4 text-green-600" />
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Missing Parameters</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">3</span>
                        <AlertTriangle className="h-4 w-4 text-yellow-600" />
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Error Rate</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">0.8%</span>
                        <CheckCircle className="h-4 w-4 text-green-600" />
                      </div>
                    </div>
                  </CardContent>
                </Card>

                {/* Analytics Configuration */}
                <Card>
                  <CardHeader>
                    <div className="flex items-center gap-3">
                      <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-purple-100">
                        <TrendingUp className="h-5 w-5 text-purple-600" />
                      </div>
                      <CardTitle>Analytics Configuration</CardTitle>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Analytics Tool</span>
                      <Badge variant="outline">Adobe Analytics</Badge>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Tracking ID</span>
                      <span className="font-mono text-sm text-gray-900">UA-123456-1</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Data Layer</span>
                      <div className="flex items-center gap-2">
                        <span className="text-sm text-gray-900">Configured</span>
                        <CheckCircle className="h-4 w-4 text-green-600" />
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Custom Events</span>
                      <span className="font-semibold text-gray-900">12 Active</span>
                    </div>
                  </CardContent>
                </Card>

                {/* Issues Found */}
                <Card>
                  <CardHeader>
                    <CardTitle>Issues Found</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <div className="flex gap-3 rounded-lg border border-yellow-200 bg-yellow-50 p-3">
                      <AlertTriangle className="h-5 w-5 flex-shrink-0 text-yellow-600" />
                      <div>
                        <div className="font-medium text-yellow-900">Missing UTM Parameters</div>
                        <div className="text-sm text-yellow-700">3 pages missing campaign tracking</div>
                      </div>
                    </div>
                    <div className="flex gap-3 rounded-lg border border-yellow-200 bg-yellow-50 p-3">
                      <AlertTriangle className="h-5 w-5 flex-shrink-0 text-yellow-600" />
                      <div>
                        <div className="font-medium text-yellow-900">Slow Tag Load Time</div>
                        <div className="text-sm text-yellow-700">Average load time: 2.3s (recommended: &lt;1s)</div>
                      </div>
                    </div>
                    <div className="flex gap-3 rounded-lg border border-red-200 bg-red-50 p-3">
                      <XCircle className="h-5 w-5 flex-shrink-0 text-red-600" />
                      <div>
                        <div className="font-medium text-red-900">Duplicate Tags Detected</div>
                        <div className="text-sm text-red-700">2 tags firing multiple times on checkout page</div>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </div>

              {/* Right Column */}
              <div className="space-y-6">
                {/* Tag Integration Status */}
                <Card>
                  <CardHeader>
                    <div className="flex items-center gap-3">
                      <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-green-100">
                        <Tag className="h-5 w-5 text-green-600" />
                      </div>
                      <CardTitle>Tag Integration Status</CardTitle>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Total Tags</span>
                      <span className="font-semibold text-gray-900">18</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Active Tags</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">16</span>
                        <CheckCircle className="h-4 w-4 text-green-600" />
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Failed Tags</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">2</span>
                        <XCircle className="h-4 w-4 text-red-600" />
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Tag Manager</span>
                      <Badge variant="outline">Google Tag Manager</Badge>
                    </div>
                  </CardContent>
                </Card>

                {/* Tag Performance */}
                <Card>
                  <CardHeader>
                    <CardTitle>Tag Performance</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div>
                      <div className="mb-2 flex items-center justify-between">
                        <span className="text-sm text-gray-600">Google Analytics</span>
                        <span className="text-sm font-medium text-green-600">Excellent</span>
                      </div>
                      <Progress value={95} className="h-2" />
                    </div>
                    <div>
                      <div className="mb-2 flex items-center justify-between">
                        <span className="text-sm text-gray-600">Facebook Pixel</span>
                        <span className="text-sm font-medium text-green-600">Good</span>
                      </div>
                      <Progress value={88} className="h-2" />
                    </div>
                    <div>
                      <div className="mb-2 flex items-center justify-between">
                        <span className="text-sm text-gray-600">LinkedIn Insight</span>
                        <span className="text-sm font-medium text-yellow-600">Fair</span>
                      </div>
                      <Progress value={72} className="h-2" />
                    </div>
                    <div>
                      <div className="mb-2 flex items-center justify-between">
                        <span className="text-sm text-gray-600">Hotjar</span>
                        <span className="text-sm font-medium text-red-600">Poor</span>
                      </div>
                      <Progress value={45} className="h-2" />
                    </div>
                  </CardContent>
                </Card>

                {/* Recommendations */}
                <Card>
                  <CardHeader>
                    <CardTitle>Recommendations</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <div className="flex gap-3 rounded-lg border border-blue-200 bg-blue-50 p-3">
                      <CheckCircle className="h-5 w-5 flex-shrink-0 text-blue-600" />
                      <div>
                        <div className="font-medium text-blue-900">Optimize Tag Loading</div>
                        <div className="text-sm text-blue-700">Use async loading for non-critical tags</div>
                      </div>
                    </div>
                    <div className="flex gap-3 rounded-lg border border-blue-200 bg-blue-50 p-3">
                      <CheckCircle className="h-5 w-5 flex-shrink-0 text-blue-600" />
                      <div>
                        <div className="font-medium text-blue-900">Add UTM Parameters</div>
                        <div className="text-sm text-blue-700">Implement campaign tracking on all landing pages</div>
                      </div>
                    </div>
                    <div className="flex gap-3 rounded-lg border border-blue-200 bg-blue-50 p-3">
                      <CheckCircle className="h-5 w-5 flex-shrink-0 text-blue-600" />
                      <div>
                        <div className="font-medium text-blue-900">Remove Duplicate Tags</div>
                        <div className="text-sm text-blue-700">Consolidate duplicate tracking on checkout flow</div>
                      </div>
                    </div>
                  </CardContent>
                </Card>

                {/* Page Coverage */}
                <Card>
                  <CardHeader>
                    <CardTitle>Page Coverage</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Total Pages Scanned</span>
                      <span className="font-semibold text-gray-900">47</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Pages with Tags</span>
                      <span className="font-semibold text-gray-900">44</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Coverage Rate</span>
                      <span className="font-semibold text-green-600">93.6%</span>
                    </div>
                    <Progress value={93.6} className="mt-2" />
                  </CardContent>
                </Card>
              </div>
            </div>
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>Page-by-Page Analysis</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="overflow-x-auto">
                  <table className="w-full">
                    <thead>
                      <tr className="border-b border-gray-200">
                        <th className="w-8 pb-3"></th>
                        <th className="pb-3 text-left text-sm font-medium text-gray-600">Page URL</th>
                        <th className="pb-3 text-left text-sm font-medium text-gray-600">Tags Found</th>
                        <th className="pb-3 text-left text-sm font-medium text-gray-600">Issues</th>
                        <th className="pb-3 text-left text-sm font-medium text-gray-600">Score</th>
                        <th className="pb-3 text-left text-sm font-medium text-gray-600">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100">
                      {pageData.map((page) => {
                        const isExpanded = expandedRows.has(page.url)
                        const status = getScoreStatus(page.score)
                        return (
                          <>
                            <tr key={page.url} className="hover:bg-gray-50">
                              <td className="py-3">
                                <button
                                  onClick={() => toggleRow(page.url)}
                                  className="rounded p-1 hover:bg-gray-200"
                                  aria-label={isExpanded ? "Collapse details" : "Expand details"}
                                >
                                  {isExpanded ? (
                                    <ChevronUp className="h-4 w-4 text-gray-600" />
                                  ) : (
                                    <ChevronDown className="h-4 w-4 text-gray-600" />
                                  )}
                                </button>
                              </td>
                              <td className="py-3 text-sm font-medium text-gray-900">{page.url}</td>
                              <td className="py-3 text-sm text-gray-900">{page.tagsFound}</td>
                              <td className="py-3 text-sm text-gray-900">{page.issues}</td>
                              <td
                                className="py-3 text-sm font-semibold"
                                style={{ color: status.color.replace("text-", "") }}
                              >
                                {page.score}
                              </td>
                              <td className="py-3">
                                <Badge className={`${status.bgColor} ${status.textColor}`}>{page.status}</Badge>
                              </td>
                            </tr>
                            {isExpanded && (
                              <tr>
                                <td colSpan={6} className="bg-gray-50 p-6">
                                  <div className="grid gap-6 lg:grid-cols-2">
                                    {/* Tags Detected */}
                                    <div>
                                      <h4 className="mb-3 font-semibold text-gray-900">Tags Detected</h4>
                                      <div className="space-y-2">
                                        {page.details.tagPerformance.map((tag, idx) => (
                                          <div
                                            key={idx}
                                            className="flex items-center justify-between rounded-lg border border-gray-200 bg-white p-3"
                                          >
                                            <div className="flex items-center gap-2">
                                              <Tag className="h-4 w-4 text-gray-500" />
                                              <span className="text-sm font-medium text-gray-900">{tag.name}</span>
                                            </div>
                                            <div className="flex items-center gap-3">
                                              <span className="text-xs text-gray-500">{tag.loadTime}</span>
                                              <Badge
                                                variant="outline"
                                                className={
                                                  tag.status === "Active"
                                                    ? "border-green-200 bg-green-50 text-green-700"
                                                    : "border-red-200 bg-red-50 text-red-700"
                                                }
                                              >
                                                {tag.status}
                                              </Badge>
                                            </div>
                                          </div>
                                        ))}
                                      </div>
                                    </div>

                                    {/* Issues & Recommendations */}
                                    <div className="space-y-4">
                                      {/* Issues */}
                                      {page.details.issues.length > 0 && (
                                        <div>
                                          <h4 className="mb-3 font-semibold text-gray-900">Issues</h4>
                                          <div className="space-y-2">
                                            {page.details.issues.map((issue, idx) => (
                                              <div
                                                key={idx}
                                                className={`flex gap-2 rounded-lg border p-3 ${
                                                  issue.type === "error"
                                                    ? "border-red-200 bg-red-50"
                                                    : "border-yellow-200 bg-yellow-50"
                                                }`}
                                              >
                                                {issue.type === "error" ? (
                                                  <XCircle className="h-4 w-4 flex-shrink-0 text-red-600" />
                                                ) : (
                                                  <AlertTriangle className="h-4 w-4 flex-shrink-0 text-yellow-600" />
                                                )}
                                                <span
                                                  className={`text-sm ${
                                                    issue.type === "error" ? "text-red-700" : "text-yellow-700"
                                                  }`}
                                                >
                                                  {issue.message}
                                                </span>
                                              </div>
                                            ))}
                                          </div>
                                        </div>
                                      )}

                                      {/* Recommendations */}
                                      <div>
                                        <h4 className="mb-3 font-semibold text-gray-900">Recommendations</h4>
                                        <div className="space-y-2">
                                          {page.details.recommendations.map((rec, idx) => (
                                            <div
                                              key={idx}
                                              className="flex gap-2 rounded-lg border border-blue-200 bg-blue-50 p-3"
                                            >
                                              <CheckCircle className="h-4 w-4 flex-shrink-0 text-blue-600" />
                                              <span className="text-sm text-blue-700">{rec}</span>
                                            </div>
                                          ))}
                                        </div>
                                      </div>
                                    </div>
                                  </div>
                                </td>
                              </tr>
                            )}
                          </>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      <Dialog open={showLogDialog} onOpenChange={setShowLogDialog}>
        <DialogContent className="max-h-[80vh] max-w-3xl overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Audit Log</DialogTitle>
          </DialogHeader>
          <div className="space-y-2 font-mono text-sm">
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:23]</span> <span className="text-blue-600">INFO</span> Starting
              website audit...
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:24]</span> <span className="text-blue-600">INFO</span> Scanning
              homepage (1/47)
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:25]</span> <span className="text-green-600">SUCCESS</span> Found 3
              tags on homepage
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:26]</span> <span className="text-blue-600">INFO</span> Scanning
              /products (2/47)
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:27]</span> <span className="text-green-600">SUCCESS</span> Found 4
              tags on /products
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:28]</span> <span className="text-blue-600">INFO</span> Scanning
              /checkout (3/47)
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:29]</span> <span className="text-yellow-600">WARNING</span>{" "}
              Duplicate tag detected on /checkout
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:30]</span> <span className="text-blue-600">INFO</span> Analyzing
              data layer configuration...
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:32]</span> <span className="text-green-600">SUCCESS</span> Data
              layer properly configured
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:33]</span> <span className="text-blue-600">INFO</span> Validating
              tag integrations...
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:35]</span> <span className="text-green-600">SUCCESS</span> Google
              Analytics: Active
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:36]</span> <span className="text-green-600">SUCCESS</span> Facebook
              Pixel: Active
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:37]</span> <span className="text-red-600">ERROR</span> Hotjar:
              Failed to load
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:38]</span> <span className="text-blue-600">INFO</span> Calculating
              performance metrics...
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:40]</span> <span className="text-green-600">SUCCESS</span> Audit
              completed successfully
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:40]</span> <span className="text-blue-600">INFO</span> Overall
              Score: 87/100
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}
