"use client"

import { ScanSearch, CheckCircle2, Loader2 } from "lucide-react"
import { useState, useEffect } from "react"

interface SmartScanStepProps {
  onComplete: () => void
}

export function SmartScanStep({ onComplete }: SmartScanStepProps) {
  const [scanProgress, setScanProgress] = useState(0)
  const [tasks, setTasks] = useState([
    { id: 1, name: "Checking analytics tracking codes....", status: "completed" },
    { id: 2, name: "Scanning for custom events", status: "completed" },
    { id: 3, name: "Scanning for .................", status: "scanning" },
  ])

  useEffect(() => {
    // Simulate scanning progress
    const interval = setInterval(() => {
      setScanProgress((prev) => {
        if (prev >= 100) {
          clearInterval(interval)
          // Mark all tasks as completed
          setTasks((prevTasks) =>
            prevTasks.map((task) => ({ ...task, status: "completed" }))
          )
          // Auto-advance to next step after completion
          setTimeout(() => {
            onComplete()
          }, 1000)
          return 100
        }
        return prev + 2
      })
    }, 100)

    return () => clearInterval(interval)
  }, [onComplete])

  return (
    <div className="flex-1 bg-white p-8 overflow-y-auto">
      <div className="max-w-2xl mx-auto">
        <div className="flex flex-col items-center mb-8">
          <div className="w-20 h-20 bg-green-100 rounded-lg flex items-center justify-center mb-6">
            <ScanSearch className="w-10 h-10 text-[#166534]" />
          </div>
          
          <div className="w-full mb-2">
            <div className="flex justify-between items-center mb-2">
              <span className="text-sm font-medium text-gray-700">
                {scanProgress}% Scanning...
              </span>
            </div>
            <div className="w-full bg-gray-200 rounded-full h-2">
              <div
                className="bg-[#22c55e] h-2 rounded-full transition-all duration-300"
                style={{ width: `${scanProgress}%` }}
              />
            </div>
          </div>
        </div>

        <div className="space-y-4">
          {tasks.map((task) => (
            <div
              key={task.id}
              className="flex items-center gap-4 p-4 bg-gray-50 rounded-lg border border-gray-200"
            >
              {task.status === "completed" ? (
                <CheckCircle2 className="w-5 h-5 text-[#22c55e] flex-shrink-0" />
              ) : task.status === "scanning" ? (
                <Loader2 className="w-5 h-5 text-[#22c55e] flex-shrink-0 animate-spin" />
              ) : (
                <div className="w-5 h-5 rounded-full border-2 border-gray-300 flex-shrink-0" />
              )}
              <span
                className={`text-sm ${
                  task.status === "completed"
                    ? "text-gray-600"
                    : task.status === "scanning"
                    ? "text-gray-900 font-medium"
                    : "text-gray-400"
                }`}
              >
                {task.name}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

